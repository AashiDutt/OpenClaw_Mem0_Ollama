"""
main.py — Local AI Coding Assistant (core logic + CLI)
Called by OpenClaw via SKILL.md exec tool, or directly from the terminal.

  - detect_intent()        → LLM parses user message into structured intent
  - create_workspace_file()  → OpenClaw creates files named by the user
  - create_workspace_folder()→ OpenClaw creates folders named by the user
  - generate_code()        → Ollama generates code shaped by Mem0 preferences
  - write_workspace_file() → OpenClaw writes code to the file
  - list_workspace()       → returns the file tree for the UI
"""

import argparse
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

import ollama

sys.path.insert(0, str(Path(__file__).parent))

from config import (
    CODE_GENERATION_SYSTEM,
    DEFAULT_USER_ID,
    INTENT_PROMPT,
    OLLAMA_CHAT_MODEL,
    SYSTEM_PROMPT_TEMPLATE,
)
from memory_manager import SmartMemoryManager

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Workspace: local-ai-assistant/workspace/
WORKSPACE_DIR = Path(__file__).parent.parent / "workspace"


# ── Helpers ───────────────────────────────────────────────────────────────────

def strip_think_and_fences(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = re.sub(r"```(?:python|json|)?\n?", "", text)
    text = text.replace("```", "")
    return text.strip()


def extract_json(text: str) -> dict:
    # Pass 1: search raw text (catches JSON inside <think> blocks)
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    # Pass 2: strip think blocks / fences and try again
    clean = strip_think_and_fences(text)
    match = re.search(r"\{.*\}", clean, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    raise ValueError(f"No JSON found in: {text[:300]}")


def keyword_intent_fallback(message: str) -> dict:
    msg = message.lower().strip()

    # ── helpers ───────────────────────────────────────────────────────────────
    def _extract_path(text: str, lower: str) -> str:
        name_match = re.search(r"called\s+(\S+)", text) or \
                     re.search(r"named\s+(\S+)", text) or \
                     re.search(r"(?:create|make)\s+(\S+\.\w+)", text) or \
                     re.search(r"file\s+(\S+\.\w+)", text)
        path = name_match.group(1) if name_match else "untitled.py"
        folder_match = re.search(r"inside\s+(\S+)", text) or \
                       re.search(r"\bin\s+(\S+)\s+folder", text)
        if folder_match:
            path = f"{folder_match.group(1).rstrip('/')}/{Path(path).name}"
        return path

    # compound intent signal: message creates a file AND also asks for code
    # catches: "...and add code", "...and write X", "...with a function", "...in it"
    code_words = bool(
        re.search(r"\b(and|with|also)\b", msg) and (
            re.search(r"\b(add|write|include|put|generate|implement|find|check|validate|compute|calculate)\b", msg) or
            re.search(r"\b(a function|a class|a method|a decorator|some code|code to|code for)\b", msg)
        )
    ) or bool(re.search(r"\b(in it|into it|to it)\b", msg))

    # ── create_and_write — file + code in one message ─────────────────────────
    file_trigger = re.search(r"(create|make|new)\s+a?\s*(python\s+)?file", msg) or \
                   re.search(r"(create|make)\s+(\S+\.\w+)", msg)
    if file_trigger and code_words:
        path = _extract_path(message, msg)
        # everything after "and" / "with" / "add" is the description
        desc_match = re.search(
            r"(?:and|with|to|;)\s+(?:add|write|include|put|generate)?\s*(?:code\s+(?:to|for))?\s*(.+)",
            msg
        )
        description = desc_match.group(1).strip() if desc_match else message
        return {"intent": "create_and_write", "params": {"path": path, "description": description}}

    # ── create file ──────────────────────────────────────────────────────────
    if file_trigger:
        path = _extract_path(message, msg)
        return {"intent": "create_file", "params": {"path": path}}

    # ── create folder ────────────────────────────────────────────────────────
    if re.search(r"(create|make|new)\s+a?\s*(folder|directory|dir)", msg):
        name_match = re.search(r"called\s+(\S+)", message) or \
                     re.search(r"named\s+(\S+)", message)
        name = name_match.group(1) if name_match else "new_folder"
        return {"intent": "create_folder", "params": {"foldername": name, "path": name}}

    # ── write code ───────────────────────────────────────────────────────────
    # Catches: "write a fn", "add code", "add in python code", "implement X", etc.
    write_verb  = re.search(r"\b(write|add|implement|generate|create)\b", msg)
    code_noun   = re.search(r"\b(code|function|class|method|algorithm|def|test|decorator)\b", msg)
    if write_verb and code_noun:
        # Extract target file if mentioned ("inside code.py", "to utils.py", "in code.py")
        file_ref = re.search(r"(?:inside|into|in|to)\s+(\S+\.\w+)", message)
        params = {"description": message}
        if file_ref:
            params["target_file"] = file_ref.group(1)
        return {"intent": "write_code", "params": params}

    # ── open file ────────────────────────────────────────────────────────────
    if re.search(r"(open|show|view|load)\s+\S+\.\w+", msg):
        path_match = re.search(r"(\S+\.\w+)", message)
        path = path_match.group(1) if path_match else ""
        if path:
            return {"intent": "open_file", "params": {"path": path}}

    return {"intent": "chat", "params": {}}


# ── Intent detection (OpenClaw orchestration layer) ───────────────────────────

def detect_intent(message: str, model: str = OLLAMA_CHAT_MODEL) -> dict:
    prompt = INTENT_PROMPT.format(message=message)
    try:
        resp = ollama.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0, "num_predict": 1024},  # enough for think + JSON
        )
        raw = resp["message"]["content"]
        if not raw.strip():
            raise ValueError("empty response from model")
        data = extract_json(raw)
        logger.info(f"Intent detected: {data.get('intent')} | params: {data.get('params')}")
        return data
    except Exception as e:
        logger.warning(f"Intent detection LLM failed ({e}), using keyword fallback")
        result = keyword_intent_fallback(message)
        logger.info(f"Keyword fallback → {result.get('intent')} | {result.get('params')}")
        return result


# ── File operations (OpenClaw exec tool actions) ──────────────────────────────

def safe_path(rel_path: str, workspace: Path) -> Path:

    full = (workspace / rel_path).resolve()
    if not str(full).startswith(str(workspace.resolve())):
        raise ValueError(f"Path escapes workspace: {rel_path}")
    return full


def create_workspace_file(rel_path: str, workspace: Path = WORKSPACE_DIR) -> Path:

    target = safe_path(rel_path, workspace)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.touch()
    logger.info(f"OpenClaw → created file: {target.relative_to(workspace)}")
    return target


def create_workspace_folder(rel_path: str, workspace: Path = WORKSPACE_DIR) -> Path:

    target = safe_path(rel_path, workspace)
    target.mkdir(parents=True, exist_ok=True)
    logger.info(f"OpenClaw → created folder: {target.relative_to(workspace)}")
    return target


def read_workspace_file(rel_path: str, workspace: Path = WORKSPACE_DIR) -> str:

    target = safe_path(rel_path, workspace)
    if not target.exists():
        raise FileNotFoundError(f"{rel_path} not found in workspace")
    return target.read_text(encoding="utf-8")


def write_workspace_file(rel_path: str, content: str, workspace: Path = WORKSPACE_DIR) -> Path:

    target = safe_path(rel_path, workspace)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    logger.info(f"OpenClaw → wrote {len(content)} chars to: {target.relative_to(workspace)}")
    return target


def list_workspace(workspace: Path = WORKSPACE_DIR) -> list:

    workspace.mkdir(parents=True, exist_ok=True)

    def _walk(path: Path) -> dict:
        if path.is_file():
            return {"name": path.name, "type": "file", "path": str(path.relative_to(workspace))}
        children = sorted(
            [_walk(c) for c in path.iterdir() if not c.name.startswith(".")],
            key=lambda x: (x["type"] == "file", x["name"]),
        )
        return {
            "name": path.name,
            "type": "folder",
            "path": str(path.relative_to(workspace)),
            "children": children,
        }

    root = _walk(workspace)
    return root.get("children", [])


def find_file_in_workspace(filename: str, workspace: Path = WORKSPACE_DIR) -> str | None:

    for match in workspace.rglob(filename):
        return str(match.relative_to(workspace))
    return None


# ── Code generation (Ollama + Mem0) ──────────────────────────────────────────

def generate_code(
    description: str,
    current_content: str,
    memories: list,
    model: str = OLLAMA_CHAT_MODEL,
) -> str:

    from memory_manager import SmartMemoryManager
    mm = SmartMemoryManager.__new__(SmartMemoryManager)  # access formatter only
    mm.memory = None
    memory_context = SmartMemoryManager.format_for_prompt(mm, memories)

    system = CODE_GENERATION_SYSTEM.format(
        memory_context=memory_context,
        current_content=current_content or "(empty file)",
    )

    resp = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": system},
            # /no_think disables qwen3's thinking mode — we don't need reasoning
            # for code generation, and it wastes tokens that belong to the output
            {"role": "user", "content": f"Write: {description} /no_think"},
        ],
        options={"temperature": 0.4, "num_predict": 2048},
    )
    raw = resp["message"]["content"]
    code = _extract_code(raw)
    logger.info(f"Generated {len(code)} chars of code for: {description[:50]}")
    return code


def _extract_code(raw: str) -> str:
    # 1. Content after </think>
    after_think = re.split(r"</think>", raw, maxsplit=1, flags=re.DOTALL)
    if len(after_think) > 1:
        candidate = strip_think_and_fences(after_think[1])
        if candidate.strip():
            return candidate

    # 2. Explicit code fence anywhere (including inside <think>)
    fence_match = re.search(r"```(?:python)?\n(.*?)```", raw, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()

    # 3. Everything inside <think> (model ran out of tokens)
    think_match = re.search(r"<think>(.*?)</think>", raw, re.DOTALL)
    if think_match:
        inner = strip_think_and_fences(think_match.group(1))
        if inner.strip():
            logger.warning("Code was inside <think> block — qwen3 ran out of tokens outside think")
            return inner

    # 4. Plain stripped text
    return strip_think_and_fences(raw)


# ── Main assistant request handler ────────────────────────────────────────────

def handle_request(
    message: str,
    user_id: str = DEFAULT_USER_ID,
    model: str = OLLAMA_CHAT_MODEL,
    current_file: str = "",
    current_content: str = "",
) -> dict:

    t0 = time.time()
    memory = SmartMemoryManager()

    intent_data = detect_intent(message, model)
    intent = intent_data.get("intent", "chat")
    params = intent_data.get("params", {})

    result = {
        "intent": intent,
        "openclaw_action": None,
        "response": "",
        "file_path": None,
        "file_content": None,
        "refresh_tree": False,
        "stored": False,
        "memories_retrieved": [],
        "all_memories": [],
        "duration": 0,
    }

    # ── create_file ───────────────────────────────────────────────────────────
    if intent == "create_file":
        rel = params.get("path") or params.get("filename", "untitled.py")
        path = create_workspace_file(rel)
        result.update(
            openclaw_action=f"fs.write → created {rel}",
            response=f"Created `{rel}`. It's open in the editor — ask me to write something.",
            file_path=rel,
            file_content="",
            refresh_tree=True,
        )

    # ── create_and_write — create file then immediately fill it ──────────────
    elif intent == "create_and_write":
        rel = params.get("path", "untitled.py")
        desc = params.get("description", message)
        # Step 1: OpenClaw creates the file
        create_workspace_file(rel)
        # Step 2: Mem0 retrieves preferences
        memories = memory.search(message, user_id=user_id)
        # Step 3: Ollama generates code shaped by memory
        code = generate_code(desc, "", memories, model)
        # Step 4: OpenClaw writes code to the file
        write_workspace_file(rel, code)
        stored = memory.add_if_valuable(message, user_id=user_id)
        result.update(
            openclaw_action=f"fs.write → created + wrote {rel}",
            response=f"Created `{rel}` and wrote the code using your stored preferences.",
            file_path=rel,
            file_content=code,
            refresh_tree=True,
            stored=stored,
            memories_retrieved=memories,
        )

    # ── create_folder ─────────────────────────────────────────────────────────
    elif intent == "create_folder":
        rel = params.get("path") or params.get("foldername", "new_folder")
        create_workspace_folder(rel)
        result.update(
            openclaw_action=f"fs.mkdir → created {rel}/",
            response=f"Created folder `{rel}/`. You can now create files inside it.",
            refresh_tree=True,
        )

    # ── write_code ────────────────────────────────────────────────────────────
    elif intent == "write_code":
        # Resolve target file: (1) file open in editor, (2) mentioned in message, (3) error
        target = current_file or params.get("target_file", "")
        if not target:
            # Last resort: search workspace for any .py file mentioned in message
            file_mention = re.search(r"(\S+\.py)", message)
            if file_mention:
                target = find_file_in_workspace(file_mention.group(1)) or file_mention.group(1)
        if not target:
            result["response"] = "No file is open. Create or open a file first, then ask me to write code."
        else:
            desc = params.get("description", message)
            # Read current content if target differs from what editor sent
            if target != current_file:
                try:
                    current_content = read_workspace_file(target)
                except FileNotFoundError:
                    current_content = ""
            memories = memory.search(message, user_id=user_id)
            code = generate_code(desc, current_content, memories, model)
            separator = "\n\n" if current_content.strip() else ""
            new_content = current_content + separator + code
            write_workspace_file(target, new_content)
            stored = memory.add_if_valuable(message, user_id=user_id)
            result.update(
                openclaw_action=f"fs.write → {target}",
                response=f"Written to `{target}` using your stored preferences.",
                file_path=target,
                file_content=new_content,
                stored=stored,
                memories_retrieved=memories,
            )

    # ── open_file ─────────────────────────────────────────────────────────────
    elif intent == "open_file":
        rel = params.get("path") or params.get("filename", "")
        # Try exact path first, then search by name
        found = find_file_in_workspace(Path(rel).name) if rel else None
        try:
            actual = found or rel
            content = read_workspace_file(actual)
            result.update(
                openclaw_action=f"fs.read → {actual}",
                response=f"Opened `{actual}`.",
                file_path=actual,
                file_content=content,
            )
        except FileNotFoundError:
            result["response"] = f"Couldn't find `{rel}` in the workspace. Try creating it first."

    # ── chat ──────────────────────────────────────────────────────────────────
    else:
        memories = memory.search(message, user_id=user_id)
        memory_context = memory.format_for_prompt(memories)
        system = SYSTEM_PROMPT_TEMPLATE.format(memories=memory_context)
        resp = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": message},
            ],
            options={"temperature": 0.7, "num_predict": 1024},
        )
        reply = strip_think_and_fences(resp["message"]["content"])
        stored = memory.add_if_valuable(message, user_id=user_id)
        result.update(
            response=reply,
            stored=stored,
            memories_retrieved=memories,
        )

    # Give Qdrant a moment to make a freshly written vector queryable
    if result.get("stored"):
        time.sleep(0.4)
    result["all_memories"] = memory.get_all(user_id=user_id)
    result["duration"] = round(time.time() - t0, 1)
    return result


# ── CLI entry point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Local AI Coding Assistant")
    parser.add_argument("--message", "-m", required=True)
    parser.add_argument("--user-id", default=DEFAULT_USER_ID)
    parser.add_argument("--model", default=OLLAMA_CHAT_MODEL)
    parser.add_argument("--current-file", default="")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    result = handle_request(
        message=args.message,
        user_id=args.user_id,
        model=args.model,
        current_file=args.current_file,
    )

    ts = time.strftime("%Y%m%d_%H%M%S")
    out = Path(args.output_dir) if args.output_dir else (
        Path(__file__).parent.parent / "web_runs" / f"run_{ts}"
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "response.md").write_text(
        f"# Response\n\n**Message:** {args.message}\n\n---\n\n{result['response']}\n"
    )
    (out / "tool_trace.json").write_text(json.dumps(result, indent=2, default=str))

    print("\n" + "=" * 60)
    print(result["response"])
    print("=" * 60)
    if result.get("openclaw_action"):
        print(f"OpenClaw: {result['openclaw_action']}")


if __name__ == "__main__":
    main()
