#!/usr/bin/env bash
# run.sh — CLI entry point for the Local AI Coding Assistant
# Called by OpenClaw via SKILL.md, or directly from the terminal.
#
# Usage:
#   bash run.sh "Write a function to parse JWT tokens"
#   bash run.sh "Write a function to parse JWT tokens" --user-id alice
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SRC="$ROOT/src"

# Pass all arguments straight through to main.py
python3 "$SRC/main.py" --message "$@"
