#!/usr/bin/env bash
# One-command backend setup for the GB10 (or any fresh Linux/Mac box). Safe to re-run.
#
#   ./scripts/setup_backend.sh                 # set up and check everything
#   ./scripts/setup_backend.sh --pull          # also download missing Ollama models
#   ./scripts/setup_backend.sh --start         # start the backend when everything passes
#   ./scripts/setup_backend.sh --model NAME    # use this LLM (written to .env)
#
# Steps: Python 3.11+ → .venv + packages → .env → find the LLM server → models →
# synthetic data → pre-flight check → the URL to put in the MacBook Air's .env.
# Each problem prints the exact fix. It never uses sudo itself.
set -uo pipefail
cd "$(dirname "$0")/.."

PULL=0; START=0; MODEL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --pull) PULL=1 ;;
    --start) START=1 ;;
    --model) MODEL="${2:?--model needs a name}"; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)"; exit 2 ;;
  esac
  shift
done

if [ -t 1 ]; then G=$'\e[32m'; R=$'\e[31m'; Y=$'\e[33m'; B=$'\e[1m'; N=$'\e[0m'; else G=; R=; Y=; B=; N=; fi
ok()   { echo "  ${G}✔${N} $*"; }
warn() { echo "  ${Y}!${N} $*"; }
fail() { echo "  ${R}✘${N} $*"; }
fix()  { echo "      fix: $*"; }
step() { echo; echo "${B}$*${N}"; }
die()  { echo; echo "${R}Setup stopped.${N} Fix the ✘ above and run this script again."; exit 1; }

# Read or set a KEY=value line in .env (keeps comments and order).
env_get() { grep -E "^$1=" .env 2>/dev/null | tail -1 | cut -d= -f2- ; }
env_set() {
  if grep -qE "^$1=" .env; then
    awk -v k="$1" -v v="$2" 'BEGIN{FS=OFS="="} $1==k{print k "=" v; next} {print}' .env > .env.tmp && mv .env.tmp .env
  else
    echo "$1=$2" >> .env
  fi
}
# List model ids from an OpenAI-compatible server, one per line (empty if unreachable).
list_models() {
  curl -s -m 4 "$1/models" 2>/dev/null | "$PY" -c \
    'import json,sys; print("\n".join(m["id"] for m in json.load(sys.stdin).get("data",[])))' 2>/dev/null
}

# ---------------------------------------------------------------- 1. machine
step "1. This machine"
OS="$(uname -s)"; ARCH="$(uname -m)"
ok "$OS $ARCH, host $(hostname -s)"
if command -v nvidia-smi >/dev/null 2>&1; then
  GPU="$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1)"
  [ -n "$GPU" ] && ok "NVIDIA GPU: $GPU" || warn "nvidia-smi is installed but returned nothing (driver issue?)"
elif [ "$OS" = Darwin ]; then
  ok "Apple Silicon Mac (GPU via Ollama/Metal)"
else
  warn "No nvidia-smi found. The demo still runs; the GPU stats panel will say \"CPU only\"."
fi
command -v curl >/dev/null 2>&1 || { fail "curl is missing"; fix "sudo apt install -y curl"; die; }

# ---------------------------------------------------------------- 2. python
step "2. Python 3.11 or newer"
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  fail "No Python 3.11+ found"
  [ "$OS" = Linux ] && fix "sudo apt install -y python3 python3-venv   (Ubuntu 24.04 ships 3.12)"
  [ "$OS" = Darwin ] && fix "brew install python@3.12"
  echo "      or skip Python entirely: ./scripts/run_backend_docker.sh --gb10"
  die
fi
ok "$("$PY" --version) at $PY"

# ---------------------------------------------------------------- 3. venv + packages
step "3. Python environment (.venv) and packages"
# A usable .venv has Python 3.11+ and pip. A failed earlier attempt can leave one without pip.
if [ -x .venv/bin/python ] && .venv/bin/python -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
   && .venv/bin/python -m pip --version >/dev/null 2>&1; then
  ok ".venv exists ($(.venv/bin/python --version))"
else
  [ -d .venv ] && warn "existing .venv is incomplete or too old; recreating it"
  rm -rf .venv
  if ! "$PY" -m venv .venv >/tmp/radar_venv.log 2>&1; then
    rm -rf .venv
    fail "Could not create .venv"
    if grep -qi "ensurepip\|venv" /tmp/radar_venv.log; then
      fix "sudo apt install -y python3-venv   (Ubuntu leaves venv support out of the base install)"
    else
      sed 's/^/      /' /tmp/radar_venv.log | tail -5
    fi
    echo "      or skip Python entirely: ./scripts/run_backend_docker.sh --gb10"
    die
  fi
  ok "created .venv"
fi
PY="$PWD/.venv/bin/python"
if "$PY" -c 'import fastapi, uvicorn, pandas, sklearn, openai, dotenv, psutil' 2>/dev/null; then
  ok "packages already installed"
else
  echo "    installing packages (needs internet to pypi.org, ~1–2 min)…"
  if { "$PY" -m pip install -q --upgrade pip && "$PY" -m pip install -q -r backend/requirements.txt; } >/tmp/radar_pip.log 2>&1; then
    ok "packages installed"
  else
    fail "pip install failed"; tail -5 /tmp/radar_pip.log | sed 's/^/      /'
    fix "check internet access (curl -I https://pypi.org) or a proxy (export HTTPS_PROXY=…)"
    die
  fi
fi

# ---------------------------------------------------------------- 4. .env
step "4. Settings (.env)"
NEW_ENV=0
if [ -f .env ]; then ok ".env exists (kept)"; else cp .env.example .env; NEW_ENV=1; ok "created .env from .env.example"; fi

# ---------------------------------------------------------------- 5. LLM server
step "5. LLM server (OpenAI-compatible)"
CUR="$(env_get LLM_BASE_URL)"; CUR="${CUR:-http://localhost:11434/v1}"
FOUND=""; FOUND_KIND=""
probe() {  # url kind
  local models; models="$(list_models "$1")"
  if [ -n "$models" ]; then echo "$models" > /tmp/radar_models.txt; FOUND="$1"; FOUND_KIND="$2"; return 0; fi
  return 1
}
if probe "$CUR" "configured"; then
  ok "reachable at $CUR"
else
  warn "nothing answering at $CUR (from .env); looking for other servers…"
  for cand in "http://localhost:11434/v1|Ollama" "http://localhost:8000/v1|vLLM or NIM" "http://localhost:8001/v1|NIM"; do
    probe "${cand%%|*}" "${cand##*|}" && break
  done
  if [ -n "$FOUND" ]; then
    env_set LLM_BASE_URL "$FOUND"
    ok "found $FOUND_KIND at $FOUND → saved as LLM_BASE_URL in .env"
    if [ "$FOUND_KIND" != Ollama ]; then
      # vLLM/NIM may reject reasoning_effort=none; the pre-flight test below confirms either way.
      env_set LLM_REASONING_EFFORT ""
      warn "cleared LLM_REASONING_EFFORT for $FOUND_KIND (set it back to none if the model rambles with <think>)"
    fi
  else
    fail "no LLM server found on ports 11434, 8000 or 8001"
    if command -v ollama >/dev/null 2>&1; then
      fix "start Ollama:  ollama serve &   (or: sudo systemctl start ollama)"
    else
      fix "install Ollama:  curl -fsSL https://ollama.com/install.sh | sh"
      echo "      or, if vLLM/NIM is already running elsewhere, set LLM_BASE_URL in .env"
    fi
    die
  fi
fi
BASE="$(env_get LLM_BASE_URL)"; BASE="${BASE:-$CUR}"
IS_OLLAMA=0; curl -s -m 3 "${BASE%/v1}/api/version" >/dev/null 2>&1 && IS_OLLAMA=1

# ---------------------------------------------------------------- 6. models
step "6. Models"
[ -n "$MODEL" ] && { env_set LLM_MODEL "$MODEL"; ok "LLM_MODEL set to $MODEL"; }
WANT="$(env_get LLM_MODEL)"; EMB="$(env_get EMBED_MODEL)"; EMB="${EMB:-nomic-embed-text}"
has_model() { grep -qxF "$1" /tmp/radar_models.txt || grep -qxF "$1:latest" /tmp/radar_models.txt; }
echo "    on the server: $(tr '\n' ' ' < /tmp/radar_models.txt | cut -c1-200)"

if has_model "$WANT"; then
  ok "LLM model $WANT is available"
elif [ $IS_OLLAMA = 1 ] && [ $PULL = 1 ]; then
  echo "    downloading $WANT (can be 20+ GB)…"
  ollama pull "$WANT" && ok "pulled $WANT" || { fail "ollama pull $WANT failed"; die; }
elif [ $IS_OLLAMA = 0 ] && [ "$(wc -l < /tmp/radar_models.txt | tr -d ' ')" = 1 ]; then
  ONLY="$(head -1 /tmp/radar_models.txt)"
  env_set LLM_MODEL "$ONLY"; WANT="$ONLY"
  ok "the server serves one model, $ONLY → saved as LLM_MODEL in .env"
else
  fail "LLM model \"$WANT\" is not on the server"
  if [ $IS_OLLAMA = 1 ]; then
    fix "ollama pull $WANT        (or re-run with --pull, or --model <one listed above>)"
  else
    fix "re-run with --model <one of the models listed above>"
  fi
  die
fi

if has_model "$EMB"; then
  ok "embedding model $EMB is available"
elif [ $IS_OLLAMA = 1 ] && [ $PULL = 1 ]; then
  ollama pull "$EMB" && ok "pulled $EMB" || warn "could not pull $EMB (manual search falls back to keywords)"
else
  warn "embedding model $EMB not found: manual search will use keyword matching (works fine)"
  [ $IS_OLLAMA = 1 ] && fix "ollama pull $EMB   (small, ~300 MB)"
fi

# ---------------------------------------------------------------- 7. data
step "7. Synthetic data"
if [ -f data/telemetry.csv ] && [ -f data/manual/fgr100_manual.md ]; then
  ok "data/ already generated"
else
  "$PY" -m data_gen.generate_all >/tmp/radar_data.log 2>&1 && ok "generated data/ (fictional FGR-100 fleet)" \
    || { fail "data generation failed"; tail -5 /tmp/radar_data.log | sed 's/^/      /'; die; }
fi

# ---------------------------------------------------------------- 8. pre-flight
step "8. Pre-flight check (includes a test call to the model)"
if ! "$PY" scripts/check_setup.py | sed 's/^/  /'; then
  if [ "$(env_get LLM_REASONING_EFFORT)" = none ]; then
    fix "if the test call failed with a 400 error, clear LLM_REASONING_EFFORT in .env and re-run"
  fi
  die
fi

# ---------------------------------------------------------------- 9. how to connect
step "9. Connect the MacBook Air"
PORT="${BACKEND_PORT:-8080}"
if [ "$OS" = Darwin ]; then IPS="$(ipconfig getifaddr en0 2>/dev/null; ipconfig getifaddr en1 2>/dev/null)"
else IPS="$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9]+\.' | grep -v '^172\.17\.')"; fi
for ip in $IPS; do echo "    BACKEND_URL=http://$ip:$PORT"; done
[ -z "$IPS" ] && warn "couldn't find this machine's IP address (try: ip addr)"
echo "    put one of these lines in the Air's .env (or the dashboard sidebar), then: ./scripts/run_frontend.sh"
if [ "$OS" = Linux ] && command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  warn "the ufw firewall is on; if the Air can't connect: sudo ufw allow $PORT/tcp"
fi

echo; echo "${G}${B}Setup complete.${N} Start the backend with: ./scripts/run_backend.sh"
if [ $START = 1 ]; then
  echo; exec env PATH="$PWD/.venv/bin:$PATH" ./scripts/run_backend.sh
fi
