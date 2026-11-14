# Radar Fleet Readiness — Predictive Maintenance Demo

Local AI that catches a failing radar cooling pump days before the alarm trips. It explains
the fault in plain English with manual citations and drafts the work order. It runs entirely
on one box with no cloud connection. **All data is synthetic and fictional.**

```
MacBook Air (dashboard)  ── HTTP ──►  Mac Studio today / GB10 in Fort Lauderdale
streamlit run frontend/app.py         FastAPI backend :8080 ──► Ollama / vLLM / NIM
```

---

## 1. Set up the Mac Studio (backend)

```bash
# Python environment (uv is fastest; plain venv also works)
brew install uv
cd radar-pdm-demo
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r backend/requirements.txt

# Models (64 GB M1 Max: qwen3.5:35b is a fast mixture-of-experts model)
ollama pull qwen3.5:35b
ollama pull nomic-embed-text

# Config + data
cp .env.example .env
python -m data_gen.generate_all

# Pre-flight, then run
python scripts/check_setup.py
./scripts/run_backend.sh
```

Open http://localhost:8080/docs on the Studio to try the API directly.

If macOS asks whether Python may accept incoming connections, choose **Allow**. Get the Studio's
address for the Air with `scutil --get LocalHostName` (then use `<name>.local`) or
`ipconfig getifaddr en0`.

## 2. Set up the MacBook Air (dashboard)

```bash
cd radar-pdm-demo
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r frontend/requirements.txt
cp .env.example .env      # set BACKEND_URL=http://<studio-name>.local:8080
./scripts/run_frontend.sh
```

You can also change the backend URL in the dashboard's sidebar.

## 3. Run the demo story

1. **Reset** (hour 48): all six units are mission-ready.
2. Let it play, or **Jump to hour 82**. UNIT-03 turns orange: coolant flow is drifting, and no
   legacy alarm has tripped.
3. Around **hour 110**, point out that multiple alerts collapse into one root cause, and show
   the forecast band.
4. **Diagnosis → Explain**: a plain-English explanation with manual citations, generated locally.
5. **Work order → Draft**: steps and parts, and the pump isn't stocked at Site B, so it's a
   lateral transfer from Site A.
6. **Ask**: "What happens if we defer this repair until after the exercise?"
7. Point at **Running locally**: the host, the accelerator, and tokens/s from the last call.
8. Jump to **hour ~142–145**: the legacy alarm finally trips, about 2.5 days after the AI flagged it.

## 4. Moving to the GB10

1. `git clone` the repo onto the GB10 (DGX OS is ARM64 Ubuntu), then create the venv and run
   `uv pip install -r backend/requirements.txt`.
2. Start an LLM server: `ollama pull qwen3.5:35b` (or a bigger model), or use vLLM / NIM
   if they're pre-installed.
3. Edit `.env` on the GB10: `LLM_BASE_URL`, `LLM_MODEL` (vLLM and NIM use port 8000, which is why
   the backend uses 8080).
4. Run `python scripts/check_setup.py`, then `./scripts/run_backend.sh`.
5. On the Air, set `BACKEND_URL=http://<gb10-ip>:8080`.
6. The "Running locally" panel switches to `nvidia-smi` stats automatically.

**Rehearse before you travel:** `docker compose -f docker/docker-compose.yml up --build` runs the
backend in ARM64 Linux on the Mac, the same OS and architecture as the GB10. Keep Ollama running
natively on the Mac.

## Project map

See `CLAUDE.md` for the architecture, portability rules and roadmap. Claude Code reads it
automatically.
