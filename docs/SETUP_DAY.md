# GB10 Setup Day Checklist

Fort Lauderdale workshop, Dec 8–9, 2026. Assumes SSH access and Wi-Fi for both the GB10 and the
MacBook Air.

**Time:** budget 2–3 hours. About 45 minutes is hands-on; the rest is the model download.

| | Time |
|---|---|
| Hands-on work | ~45 min |
| Model download (~20–25 GB; check with `ollama list` on the Studio) | ~35 min at 100 Mbps, 2+ hours at 25 Mbps |
| Rehearsal | 30 min |
| If a model server and model are already on the GB10 | about 1 hour in total |

Start the download first and do everything else while it runs.

---

## Before you travel (at home, ~30 min)

- [ ] On the Air: `git pull`, then run the dashboard against the Studio once to confirm it works.
- [ ] Ask the organizers:
  - [ ] the GB10 login (user, password or SSH key, IP address)
  - [ ] whether a model server is preinstalled (Ollama, vLLM, NIM) and which models are on it
  - [ ] whether you'll have `sudo`
  - [ ] whether laptops on the Wi-Fi can reach the GB10 directly
- [x] Record the backup video (done: `backup-video/radar-pdm-demo-backup-elevenlabs.mp4`).
- [ ] AirDrop the backup video to the Air and play it once with Wi-Fi off.
- [ ] Optional: copy the Ollama model files from the Studio (`~/.ollama/models`) to a USB SSD, in
      case conference Wi-Fi is too slow to download them. The files work on any computer.
- [ ] If the GB10 will use vLLM or NIM, make sure thinking can be turned off on that server
      (see "If the server is vLLM or NIM" below).

## On the day

Everything is typed on the **MacBook Air**. Some commands run on the Air itself; others run on the
GB10 through an SSH session that you open from the Air. Each step below says which.

**Use three terminal windows on the Air,** and keep each one for one job:

| Terminal | What it's for | Where its commands run | The prompt looks like |
|---|---|---|---|
| **A: GB10** | SSH session into the GB10 | 🟩 **GB10** | `user@gb10-name:~$` |
| **B: tunnel** | SSH tunnel for the dashboard | 💻 Air (just stays open) | (no prompt, it just sits there) |
| **C: Air** | Local commands and the dashboard | 💻 **Air** | `mjenkins@MacBook-Air ~ %` |

If you're unsure which machine a terminal is on, look at the prompt, or run `hostname`.

### 1. 💻 Air: join the Wi-Fi and copy the code (5 min)

- [ ] Join the Air to the same Wi-Fi as the GB10. Get the GB10's IP address and login from the organizers.
- [ ] In **Terminal C (Air)**, copy the project to the GB10. Copying avoids GitHub sign-in on the GB10.

```bash
rsync -a --exclude .venv --exclude data --exclude backup-video ~/Documents/radar-pdm-demo <user>@<gb10-ip>:~/
```

### 2. 💻 → 🟩 Log in to the GB10 (2 min)

- [ ] In **Terminal A**, connect. After this, everything typed in Terminal A runs on the GB10.

```bash
ssh <user>@<gb10-ip>
```

### 3. 🟩 GB10 (Terminal A): look around (2 min)

- [ ] Check the GPU: `nvidia-smi`
- [ ] Look for a model server already running:

```bash
curl -s localhost:11434/api/tags; curl -s localhost:8000/v1/models
```

JSON from the first command means Ollama is running. JSON from the second means vLLM or NIM is.
No output from either means no server, so do step 4.

### 4. 🟩 GB10 (Terminal A): install Ollama, only if step 3 found nothing (5 min, needs `sudo`)

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

### 5. 🟩 GB10 (Terminal A): run the setup inside tmux (~10 min, plus the download)

tmux keeps the download and the backend running on the GB10 even if the Wi-Fi or SSH drops.

```bash
tmux new -s demo
```
```bash
cd ~/radar-pdm-demo && ./scripts/setup_backend.sh --pull
```

- [ ] All steps show ✔. For any ✘, run the fix it prints, then run the script again.
- [ ] If disconnected: in Terminal A, `ssh <user>@<gb10-ip>` again, then `tmux attach -t demo`.

### 6. 🟩 GB10 (Terminal A): start the backend (1 min)

Still in tmux, press **Ctrl-B then C** to open a second tmux window, then run:

```bash
cd ~/radar-pdm-demo && ./scripts/run_backend.sh
```

- [ ] It prints `Uvicorn running on http://0.0.0.0:8080`. Leave it running.

### 7. 💻 Air (Terminal B): open the tunnel (1 min)

- [ ] Open a new terminal on the Air and run this. It shows nothing and keeps running; leave it open.
      It makes the GB10's backend appear on the Air as `localhost:8080`.

```bash
ssh -N -L 8080:localhost:8080 <user>@<gb10-ip>
```

### 8. 💻 Air (Terminal C): start the dashboard (2 min)

- [ ] Make sure the Air's `.env` says `BACKEND_URL=http://localhost:8080`.
- [ ] Start the dashboard. It opens in the Air's browser.

```bash
cd ~/Documents/radar-pdm-demo && ./scripts/run_frontend.sh
```

If the Wi-Fi allows direct connections, you can skip the tunnel and set `BACKEND_URL` to the address
the setup script printed in step 5.

### 9. 💻 Air (browser): warm up and check (10 min)

- [ ] Click **Explain** once. The first call loads the model into memory and is slow.
- [ ] The **Running locally** panel shows the GB10's name and its GPU stats.

### 10. 💻 Air (browser): rehearse the full story twice (30 min)

- [ ] **Reset** (hour 48): all six units are mission-ready.
- [ ] Jump to **hour 82**: UNIT-03 drift is flagged, with no legacy alarm.
- [ ] Jump to **hour 110**: one root cause and the forecast band. Run **Explain**, **Work order** and
      **Ask** ("What happens if we defer this repair until after the exercise?").
- [ ] Jump to **hour ~141–143**: UNIT-03 goes red as the legacy alarm trips, about 2.5 days after the AI flag.
- [ ] Second run-through, timed against the 8-minute slot.

### What must stay running during the demo

| Where | What |
|---|---|
| 🟩 GB10, in tmux | the backend (`run_backend.sh`) and the model server |
| 💻 Air, Terminal B | the tunnel |
| 💻 Air, Terminal C | the dashboard (`run_frontend.sh`) |

Closing Terminal A is fine; tmux keeps the backend running on the GB10.

---

## Notes

- **Model:** use `qwen3.5:35b`, the model the prompts were tuned on. The GB10 has 128 GB of memory and
  could run a bigger model, but try one only after the main demo works.
- **If the server is vLLM or NIM:** the model name changes (the setup script detects it), and
  embeddings are usually not on the same server, so manual search falls back to TF-IDF keyword
  matching. Citations still work. Turning off the model's thinking uses a different option
  (`enable_thinking: false` for Qwen) than Ollama's `reasoning_effort`. The setup script doesn't
  set that option yet. Without it, a thinking model can use its whole reply budget on thinking and
  return an empty answer.
- **If something breaks on stage:** switch to the backup video on the Air.
