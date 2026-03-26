"""
config.py — Local AI Coding Assistant
Local stack: qwen3:8b (Ollama) + Mem0 OSS + Qdrant.

"""

# ── Ollama settings ──────────────────────────────────────────────────────────
OLLAMA_BASE_URL    = "http://127.0.0.1:11434"
OLLAMA_CHAT_MODEL  = "qwen3:8b"
OLLAMA_EMBED_MODEL = "nomic-embed-text"

# ── Default user ID ──────────────────────────────────────────────────────────
DEFAULT_USER_ID = "developer"

# ── Mem0 / Qdrant config ─────────────────────────────────────────────────────
MEM0_CONFIG = {
    "vector_store": {
        "provider": "qdrant",
        "config": {
            "collection_name": "coding_assistant",
            "host": "localhost",
            "port": 6333,
            "embedding_model_dims": 768,
        },
    },
    "llm": {
        "provider": "ollama",
        "config": {
            "model": OLLAMA_CHAT_MODEL,
            "temperature": 0,
            "max_tokens": 2000,
            "ollama_base_url": OLLAMA_BASE_URL,
        },
    },
    "embedder": {
        "provider": "ollama",
        "config": {
            "model": OLLAMA_EMBED_MODEL,
            "ollama_base_url": OLLAMA_BASE_URL,
        },
    },
}

# ── Memory settings ──────────────────────────────────────────────────────────
MEMORY_RETRIEVAL_LIMIT = 5

# ── System prompt for general chat ───────────────────────────────────────────
SYSTEM_PROMPT_TEMPLATE = """You are a local AI coding assistant with persistent memory.
You remember the user's preferences, past decisions, and coding style across sessions.

{memories}

Be concise and technical. Match code style to the user's known preferences."""

# ── Smart memory filter ───────────────────────────────────────────────────────
SMART_MEMORY_PROMPT = """Analyse this user message and decide if it contains information
worth remembering long-term: preferences, tools, project context, coding style, constraints.

User message: {user_message}

Respond with JSON only:
{{
  "worth_storing": true or false,
  "reason": "one sentence"
}}

HIGH-VALUE (worth_storing: true):
- "I prefer TypeScript over JavaScript"
- "I use pytest, never unittest"
- "I'm building a FastAPI service called Nebula"
- "Always use Google-style docstrings"

LOW-VALUE (worth_storing: false):
- "What does enumerate() do?"
- "Write a retry decorator"
- "Thanks"
"""

# ── Intent detection ──────────────────────────────────────────────────────────
INTENT_PROMPT = """You are an intent classifier for a coding assistant. Parse the user message and return JSON only.

Intents:
- create_file        → user wants to create a new empty file
- create_folder      → user wants to create a new folder/directory
- create_and_write   → user wants to create a file AND write code into it in one step
- write_code         → user wants code written or added to the current open file
- open_file          → user wants to open / view a specific file
- chat               → general question, preference, or anything else

Use create_and_write when the message mentions BOTH a filename AND what code to put in it.

Return JSON only — no prose, no markdown:
{{
  "intent": "<intent>",
  "params": {{
    "path": "<relative path, e.g. my_project/utils.py>",
    "foldername": "<folder name if create_folder>",
    "description": "<what code to write, if applicable>"
  }}
}}

Examples:
"create a file called utils.py"
→ {{"intent":"create_file","params":{{"path":"utils.py"}}}}

"make a folder called my_project"
→ {{"intent":"create_folder","params":{{"foldername":"my_project","path":"my_project"}}}}

"create auth.py inside my_project"
→ {{"intent":"create_file","params":{{"path":"my_project/auth.py"}}}}

"create code.py inside my_project and add a palindrome function"
→ {{"intent":"create_and_write","params":{{"path":"my_project/code.py","description":"palindrome function"}}}}

"make utils.py and write a retry decorator in it"
→ {{"intent":"create_and_write","params":{{"path":"utils.py","description":"retry decorator"}}}}

"write a retry decorator"
→ {{"intent":"write_code","params":{{"description":"retry decorator"}}}}

"add a function to validate email addresses"
→ {{"intent":"write_code","params":{{"description":"function to validate email addresses"}}}}

"open utils.py"
→ {{"intent":"open_file","params":{{"path":"utils.py"}}}}

"I prefer type hints in all my Python code"
→ {{"intent":"chat","params":{{}}}}

User message: {message}
"""

# ── Code generation system prompt ─────────────────────────────────────────────
CODE_GENERATION_SYSTEM = """You are an expert Python developer. Write ONLY Python code — no explanations, no markdown fences, no prose.

The user's coding preferences (follow these exactly):
{memory_context}

Current file content (do NOT repeat this, only add new code):
{current_content}

Write only the new code to append. Production-quality, clean, and matching the user's style."""
