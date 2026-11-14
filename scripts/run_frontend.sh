#!/usr/bin/env bash
# Run on the MacBook Air. Reads BACKEND_URL from .env (or the sidebar).
set -euo pipefail
cd "$(dirname "$0")/.."
exec python -m streamlit run frontend/app.py "$@"
