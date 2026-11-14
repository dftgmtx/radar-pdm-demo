#!/usr/bin/env bash
# Run on the MacBook Air. Reads BACKEND_URL from .env (or the sidebar).
# Uses the project's .venv when there is one, so you don't need to activate it first.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY="$(command -v python3 || command -v python)"; fi
exec "$PY" -m streamlit run frontend/app.py "$@"
