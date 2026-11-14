# CLAUDE.md — Radar Predictive Maintenance Demo

Context for Claude Code. Read this before changing anything.

## What this is

A proof of concept for the Dell Pro Max GB10 workshop (Dec 8–9, 2026). It is built by
Michael Jenkins and Tyler Wilson, Federal FSI presales.

**Mission outcome (lead with this, not the hardware):**
"Detect failing radar subsystems early and give maintainers a plain-English diagnosis, likely
cause and draft work order, so radars are available when the mission needs them and repairs
are right the first time. Measured by unplanned downtime, time-to-diagnosis and first-time-fix rate."

**Demo (about 8 minutes per team; the core live story takes about 3):** six fictional radar units stream telemetry, and UNIT-03's coolant
pump slowly degrades. The AI flags it about 2.5 days before any legacy alarm. It collapses
several alerts into one root cause (coolant flow → coolant temp → transmitter temp → RF
output), explains the fault with manual citations, drafts a work order with parts checked
against inventory, and answers "what if we defer this repair?" with a forecast. Everything
runs on one box, offline.

## Hard rules

- **Synthetic data only.** No real systems, units, locations, part numbers, performance figures,
  CUI or PII. The radar is the fictional "FGR-100". The workshop network and coding assistants
  are connected and unclassified.
- **Maintenance and readiness only.** Nothing about radar performance, detection or targeting.
- **No cloud calls at runtime.** Every model runs locally through an OpenAI-compatible endpoint.

## Portability rules (Mac Studio now → GB10 in Fort Lauderdale)

The backend runs on the "AI box" (Mac Studio M1 Max 64 GB today, GB10 later). The Streamlit
dashboard runs on a MacBook Air and talks to it only over HTTP.

1. **All settings live in `.env`** (see `.env.example`). Never hard-code hosts, ports, model
   names or paths. `backend/app/config.py` is the only place that reads the environment.
2. **LLM access goes only through `backend/app/llm.py`**, which uses the OpenAI-compatible API.
   That covers Ollama on the Mac and Ollama, vLLM or NIM on the GB10. Don't import vendor SDKs
   elsewhere.
3. **The frontend never imports backend code.** It only knows `BACKEND_URL` and the JSON
   endpoints. Keep the endpoint contracts stable (`/fleet`, `/units/{id}/analysis`,
   `/units/{id}/telemetry`, `/units/{id}/explain`, `/units/{id}/workorder`, `/ask`,
   `/alerts`, `/system-stats`, `/playback`, `/health`, `/config`).
4. **GPU code must run on both machines.** For PyTorch, pick the device as `cuda` if available,
   else `mps`, else `cpu`. NVIDIA-only libraries (RAPIDS/cuML, TensorRT) are optional GB10
   extras behind a flag, with the CPU path kept as the fallback.
5. **Keep graceful fallbacks.** If the LLM is down, endpoints return computed facts and do not
   error. If embeddings are missing, retrieval falls back to TF-IDF. A demo must never crash
   on stage.
6. **The backend listens on port 8080**, because vLLM and NIM default to 8000 on the GB10.
   Always bind `0.0.0.0` so the Air can connect.

## Design principle: facts in code, words from the model

Numbers, root cause, forecast, parts and stock levels are computed deterministically in
Python and passed to the model as FACTS. The model explains and writes; it must not invent
part numbers, limits or procedures. After an LLM call, re-apply facts from code (see how
`/units/{id}/workorder` overwrites `parts`). Keep this pattern when adding features.

## Layout

```
data_gen/            synthetic data (python -m data_gen.generate_all → data/)
  telemetry.py       6 units, 5-min samples, 7 days; UNIT-03 pump fault from hour 60
  manual.py          fictional FGR-100 manual, "## x.y Title" sections = citable chunks
  records.py         maintenance history (with repeat visits) + parts inventory
backend/app/
  config.py          settings from .env
  data_store.py      loads data, demo playback clock, signal names/limits
  detection.py       per-unit baseline with day/night model → sustained z-score drift + Isolation Forest
  rootcause.py       dependency graph → one root cause + chain, maps to procedure and parts
  forecast.py        linear + quadratic trend band → hours to alarm, deferral what-if
  rag.py             manual retrieval (embeddings via LLM server, TF-IDF fallback)
  llm.py             OpenAI-compatible client, tokens/s stats, strips <think> tags
  prompts.py         prompt templates
  system_stats.py    nvidia-smi on GB10, psutil + Apple chip on Mac
  main.py            FastAPI endpoints
frontend/app.py      Streamlit dashboard (MacBook Air)
scripts/             check_setup.py, run_backend.sh, run_frontend.sh
docker/              Linux/ARM64 rehearsal of the backend
```

## Commands

```bash
python -m data_gen.generate_all                 # (re)build synthetic data
./scripts/setup_backend.sh [--pull|--start]     # one-command setup on a fresh box (GB10)
python scripts/check_setup.py                   # pre-flight: data, LLM, embeddings
./scripts/run_backend.sh                        # backend on 0.0.0.0:8080
./scripts/run_frontend.sh                       # dashboard (on the Air)
./scripts/run_backend_docker.sh [--gb10]        # backend in Docker (Linux ARM64); see README
curl -X POST localhost:8080/playback -H 'content-type: application/json' -d '{"action":"jump","hours":110}'
```

Useful playback hours: 48 = start (all healthy) · ~82 = UNIT-03 drift flagged ·
~110 = good moment to demo explain and work order · ~141 = legacy alarm finally trips (it latches once tripped).

## Roadmap (in order; keep each step demo-able)

1. Run end to end on the Mac Studio with Ollama, and reach the dashboard from the Air.
2. Tune prompts on the real model: explanation quality, citations, valid work-order JSON.
3. Polish the dashboard for the 8-minute demo slot, then record a backup video.
4. Stretch: a Chronos / TimesFM forecast behind the `forecast_crossing` interface (PyTorch with device auto-select).
5. Stretch: local voice (whisper speech-to-text + text-to-speech) for hands-busy technicians.
6. Stretch (GB10 only): RAPIDS/cuDF fleet-scale simulation with hundreds of units, and a bigger model.
7. Docker rehearsal (`docker/`) before travelling.

## Conventions

- Python 3.11+, type hints, small modules. No new heavy dependencies without a reason.
- Test against the running backend with `curl` or the dashboard after each change.
- Commit small and often so you can roll back.
