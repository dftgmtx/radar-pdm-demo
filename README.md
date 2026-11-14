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
8. Jump to **hour ~141–143**: the legacy alarm finally trips (and stays on), about 2.5 days after the AI flagged it.

## 4. Moving to the GB10

For the full setup-day plan with timings, see [docs/SETUP_DAY.md](docs/SETUP_DAY.md).

1. Get the code onto the GB10 (DGX OS is ARM64 Ubuntu): `git clone` it, or copy it from the Air
   with `rsync -a --exclude .venv radar-pdm-demo <user>@<gb10-ip>:~/`.
2. Run the one-command setup. It checks Python, builds `.venv`, creates `.env`, finds the LLM server
   (Ollama on 11434, or vLLM / NIM on 8000), checks the models, generates the data, runs the
   pre-flight check and prints the `BACKEND_URL` for the Air. Every problem prints its exact fix.

   ```bash
   cd radar-pdm-demo
   ./scripts/setup_backend.sh                 # re-run after each fix; it's safe to repeat
   ./scripts/setup_backend.sh --pull          # Ollama: also download missing models
   ./scripts/setup_backend.sh --model NAME    # use a different (e.g. bigger) model
   ```

3. Start the backend: `./scripts/run_backend.sh` (or add `--start` to the setup command).
4. On the Air, set the `BACKEND_URL` line the setup printed, then `./scripts/run_frontend.sh`.
5. The "Running locally" panel switches to `nvidia-smi` stats automatically.

If Python on the GB10 is a problem, run the backend in Docker instead (below, with `--gb10`).

### Docker: rehearse on the Mac, backup on the GB10

Docker runs the backend in Ubuntu ARM64 Linux, the same OS and architecture as the GB10, so it
catches Mac-only assumptions before you travel. The LLM server stays outside the container
(Ollama on the Mac keeps its Metal GPU).

One-time setup on the Mac Studio (Colima is free; Docker Desktop needs a paid license at large companies):

```bash
brew install colima docker docker-compose
# let docker find the compose plugin
echo '{"cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"]}' > ~/.docker/config.json
colima start --cpu 4 --memory 6 --disk 30 --vm-type vz   # after a reboot: colima start
```

Rehearsal (stop `./scripts/run_backend.sh` first; both use port 8080):

```bash
./scripts/run_backend_docker.sh          # Ctrl-C stops it; the Air's dashboard works unchanged
./scripts/run_backend_docker.sh down     # remove the container
```

The "Running locally" panel says "CPU only" in this rehearsal; the container can't see the Mac GPU.
On the GB10, `./scripts/run_backend_docker.sh --gb10` passes the NVIDIA GPU through. If the GB10
serves the model with vLLM or NIM on port 8000, add `DOCKER_LLM_BASE_URL=http://host.docker.internal:8000/v1`
to `.env`.

## Project map

See `CLAUDE.md` for the architecture, portability rules and roadmap. Claude Code reads it
automatically.
