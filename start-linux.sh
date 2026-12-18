#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if ! command -v python3 >/dev/null; then
    echo "Install Python 3.10+ (Ubuntu: sudo apt install python3 python3-venv)." >&2
    exit 1
fi
exec python3 -X utf8 run.py "$@"
