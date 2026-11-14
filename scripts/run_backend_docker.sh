#!/usr/bin/env bash
# Run the backend in Docker (Linux ARM64). Mac Studio: a rehearsal of the GB10. GB10: the backup
# to running it directly with ./scripts/run_backend.sh.
#
#   ./scripts/run_backend_docker.sh           # build and run in the foreground (Ctrl-C stops it)
#   ./scripts/run_backend_docker.sh --gb10    # also give the container the NVIDIA GPU
#   ./scripts/run_backend_docker.sh down      # stop and remove the container
#
# Only one backend can use port 8080: stop ./scripts/run_backend.sh first, or set BACKEND_PORT.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "No .env — run: cp .env.example .env"; exit 1; }

files=(-f docker/docker-compose.yml)
if [ "${1:-}" = "--gb10" ]; then
  files+=(-f docker/docker-compose.gb10.yml)
  shift
fi

export BACKEND_HOSTNAME="${BACKEND_HOSTNAME:-$(hostname -s)-docker}"
compose=(docker compose --env-file .env "${files[@]}")

if [ "${1:-}" = "down" ]; then
  exec "${compose[@]}" down
fi
exec "${compose[@]}" up --build "$@"
