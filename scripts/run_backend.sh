#!/usr/bin/env bash
# Run on the backend machine (Mac Studio now, GB10 later). Listens on all interfaces
# so the MacBook Air can reach it. Uses the project's .venv when there is one, so you
# don't need to activate it first (Ubuntu has no plain `python` command).
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY="$(command -v python3 || command -v python)"; fi
[ -f data/telemetry.csv ] || "$PY" -m data_gen.generate_all
exec "$PY" -m uvicorn backend.app.main:app --host 0.0.0.0 --port "${BACKEND_PORT:-8080}" "$@"
