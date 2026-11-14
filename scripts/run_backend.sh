#!/usr/bin/env bash
# Run on the backend machine (Mac Studio now, GB10 later). Listens on all interfaces
# so the MacBook Air can reach it.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f data/telemetry.csv ] || python -m data_gen.generate_all
exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "${BACKEND_PORT:-8080}" "$@"
