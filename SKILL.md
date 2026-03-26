---
name: local-ai-assistant
description: >
  Local AI Coding Assistant with persistent memory. Remembers your coding
  preferences, project context, and past decisions across sessions using
  Mem0 + Qdrant. Fully local — no API keys. Powered by qwen3:8b via Ollama.
user-invocable: true
command-dispatch: tool
command-tool: exec
command-arg-mode: raw
---

/local-ai-assistant <message>

bash "$(dirname "$0")/../local-ai-assistant/run.sh" "<message>"
