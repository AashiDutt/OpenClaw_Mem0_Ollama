"""
memory_manager.py — Smart Memory Layer
Wraps Mem0 OSS with a classifier that only stores high-value context.
"""

import json
import logging
import re
from typing import Optional

import ollama
from mem0 import Memory

_orig_ollama_chat = ollama.chat

def _no_think_chat(*args, **kwargs):
    opts = kwargs.get("options") or {}
    if isinstance(opts, dict):
        opts.setdefault("think", False)
        kwargs["options"] = opts
    return _orig_ollama_chat(*args, **kwargs)

ollama.chat = _no_think_chat
# ─────────────────────────────────────────────────────────────────────────────

from config import (
    DEFAULT_USER_ID,
    MEMORY_RETRIEVAL_LIMIT,
    MEM0_CONFIG,
    OLLAMA_CHAT_MODEL,
    SMART_MEMORY_PROMPT,
)

logger = logging.getLogger(__name__)


class SmartMemoryManager:

    def __init__(self, config: dict = MEM0_CONFIG):
        self.memory = Memory.from_config(config)
        logger.info("Memory layer initialised  (Qdrant + Ollama embeddings)")

    # ── Public API ────────────────────────────────────────────────────────────

    def search(self, query: str, user_id: str = DEFAULT_USER_ID) -> list[dict]:
        try:
            results = self.memory.search(
                query=query,
                user_id=user_id,
                limit=MEMORY_RETRIEVAL_LIMIT,
            )
            # Mem0 returns {"results": [...]} in newer versions
            if isinstance(results, dict):
                return results.get("results", [])
            return results or []
        except Exception as e:
            logger.warning(f"Memory search failed: {e}")
            return []

    def add_if_valuable(
        self,
        user_message: str,
        user_id: str = DEFAULT_USER_ID,
    ) -> bool:

        if not self._is_worth_storing(user_message):
            logger.debug("Smart filter: low-value — skipping")
            return False

        try:
            self.memory.add(
                [{"role": "user", "content": user_message}],
                user_id=user_id,
            )
            logger.info(f"Memory stored for user '{user_id}'")
            return True
        except Exception as e:
            logger.warning(f"Memory add failed: {e}")
            return False

    def get_all(self, user_id: str = DEFAULT_USER_ID) -> list[dict]:

        try:
            results = self.memory.get_all(user_id=user_id)
            if isinstance(results, dict):
                return results.get("results", [])
            return results or []
        except Exception as e:
            logger.warning(f"Memory get_all failed: {e}")
            return []

    def format_for_prompt(self, memories: list[dict]) -> str:
       
        if not memories:
            return "No previous context on file for this user."

        lines = ["## What I know about you:"]
        for i, mem in enumerate(memories, 1):
            text = mem.get("memory", mem.get("text", str(mem)))
            lines.append(f"  {i}. {text}")
        return "\n".join(lines)

    # ── Private helpers ───────────────────────────────────────────────────────

    def _is_worth_storing(self, user_message: str) -> bool:

        prompt = SMART_MEMORY_PROMPT.format(user_message=user_message)
        try:
            response = ollama.chat(
                model=OLLAMA_CHAT_MODEL,
                messages=[{"role": "user", "content": prompt}],
                options={"temperature": 0, "num_predict": 512},
            )
            raw = response["message"]["content"].strip()

            # Multi-pass extraction handles: plain JSON, ```json fences, <think> blocks
            data = self._extract_json_robust(raw)
            worth = data.get("worth_storing", False)
            reason = data.get("reason", "")
            logger.debug(f"Smart filter → {worth} | {reason}")
            return bool(worth)

        except Exception as e:
            # On classification failure, default to storing (safer)
            logger.warning(f"Smart filter error — defaulting to store: {e}")
            return True

    @staticmethod
    def _extract_json_robust(text: str) -> dict:
 
        # Pass 1: raw text (handles JSON after </think>)
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except json.JSONDecodeError:
                pass

        # Pass 2: strip <think> blocks and code fences
        clean = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
        clean = re.sub(r"```(?:json)?\n?", "", clean).replace("```", "").strip()
        m = re.search(r"\{.*\}", clean, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except json.JSONDecodeError:
                pass

        raise ValueError(f"No JSON found in smart-filter response: {text[:200]}")
