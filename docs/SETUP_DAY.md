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
- [ ] Record the backup video of the full demo from the Studio.
- [ ] Optional: copy the Ollama model files from the Studio (`~/.ollama/models`) to a USB SSD, in
      case conference Wi-Fi is too slow to download them. The files work on any computer.
- [ ] If the GB10 will use vLLM or NIM, make sure thinking can be turned off on that server
      (see "If the server is vLLM or NIM" below).

## On the day

### 1. Connect (5 min)

- [ ] Join the Air to the same Wi-Fi as the GB10, and get the GB10's IP address.
- [ ] `ssh <user>@<gb10-ip>`
- [ ] Check the GPU: `nvidia-smi`
- [ ] Look for a model server:
      `curl -s localhost:11434/api/tags; curl -s localhost:8000/v1/models`

### 2. Copy the code from the Air (2 min)

Run this **on the Air**. Copying avoids GitHub sign-in on the GB10, which a clone of the private repo
would need.

```bash
rsync -a --exclude .venv --exclude data ~/Documents/radar-pdm-demo <user>@<gb10-ip>:~/
```

- [ ] Code copied

### 3. Install Ollama, only if no model server was found (5 min, needs `sudo`)

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

- [ ] Ollama installed, or skipped because a server is already running

### 4. Run the setup inside tmux (~10 min, plus the download)

tmux keeps the download running if the Wi-Fi or SSH drops.

```bash
tmux new -s demo
cd ~/radar-pdm-demo && ./scripts/setup_backend.sh --pull
```

- [ ] All steps show ✔. For any ✘, run the fix it prints, then run the script again.
- [ ] If disconnected: SSH back in and run `tmux attach -t demo`.

### 5. Start the backend (1 min)

In tmux, press **Ctrl-B then C** to open a new window, then run:

```bash
cd ~/radar-pdm-demo && ./scripts/run_backend.sh
```

- [ ] Backend running

### 6. Connect the Air (5 min)

The SSH tunnel is the most reliable option. Conference Wi-Fi often blocks one device from reaching
another, but if SSH works, the tunnel works too. In a new terminal **on the Air**, leave this running:

```bash
ssh -N -L 8080:localhost:8080 <user>@<gb10-ip>
```

- [ ] `BACKEND_URL=http://localhost:8080` in the Air's `.env` (or in the dashboard's sidebar)
- [ ] `./scripts/run_frontend.sh`
- [ ] Alternative if the Wi-Fi allows direct connections: use the `BACKEND_URL` the setup script
      printed, and skip the tunnel.

### 7. Warm up and check (10 min)

- [ ] Click **Explain** once. The first call loads the model into memory and is slow.
- [ ] The **Running locally** panel shows the GB10 and its GPU stats.

### 8. Rehearse the full story twice (30 min)

- [ ] **Reset** (hour 48): all six units are mission-ready.
- [ ] Jump to **hour 82**: UNIT-03 drift is flagged, with no legacy alarm.
- [ ] Jump to **hour 110**: one root cause and the forecast band. Run **Explain**, **Work order** and
      **Ask** ("What happens if we defer this repair until after the exercise?").
- [ ] Jump to **hour ~145**: the legacy alarm trips, about 2.5 days after the AI flag.
- [ ] Second run-through, timed against the 8-minute slot.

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
- **If something breaks on stage:** switch to the backup video.
