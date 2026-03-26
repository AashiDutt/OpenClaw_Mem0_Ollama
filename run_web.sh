#!/usr/bin/env bash
# run_web.sh — Start the Local AI Coding Assistant web interface
# Opens the chat UI at http://127.0.0.1:8765
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

echo "Installing dependencies..."
pip install -r "$ROOT/requirements.txt" -q

echo "Starting web assistant..."
python3 "$ROOT/src/web_assistant.py"
