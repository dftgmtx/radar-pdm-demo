"""Record the backup demo video: drives the dashboard through the story with captions.

Needs the backend on :8080 and a dashboard on :8510, plus Playwright (uses your installed Chrome):
    python3 -m venv /tmp/recvenv && /tmp/recvenv/bin/pip install playwright
    /tmp/recvenv/bin/playwright install ffmpeg
    .venv/bin/python -m streamlit run frontend/app.py --server.port 8510 &
    /tmp/recvenv/bin/python scripts/recording/record_demo.py /tmp/rec
    ffmpeg -i /tmp/rec/*.webm -c:v libx264 -crf 20 -pix_fmt yuv420p backup-video/radar-pdm-demo-backup.mp4
It moves the shared demo clock, so any other open dashboard will jump too.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

DASH = "http://localhost:8510"
API = "http://localhost:8080"
OUT = Path(sys.argv[1])
W, H = 1600, 1000


def api(method, path, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def hours():
    return api("GET", "/playback")["hours_elapsed"]


CAPTION_JS = """
(t) => {
  let d = document.getElementById('demo-cap');
  if (!d) {
    d = document.createElement('div'); d.id = 'demo-cap';
    Object.assign(d.style, {position:'fixed', left:'50%', bottom:'28px', transform:'translateX(-50%)',
      maxWidth:'1100px', padding:'14px 26px', background:'rgba(8,14,17,0.92)', color:'#f2f7f8',
      border:'1px solid #3fb8c9', borderRadius:'12px', font:'600 22px/1.35 -apple-system,Helvetica,Arial',
      textAlign:'center', zIndex:999999, boxShadow:'0 6px 30px rgba(0,0,0,.5)', transition:'opacity .4s'});
    document.body.appendChild(d);
  }
  d.innerHTML = t; d.style.opacity = t ? '1' : '0';
}
"""

CARD_JS = """
([title, sub]) => {
  let c = document.getElementById('demo-card');
  if (!title) { if (c) c.remove(); return; }
  if (!c) { c = document.createElement('div'); c.id = 'demo-card'; document.body.appendChild(c); }
  Object.assign(c.style, {position:'fixed', inset:'0', background:'#0b1215', color:'#e6eef0', zIndex:1000000,
    display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center',
    font:'600 46px/1.3 -apple-system,Helvetica,Arial', textAlign:'center'});
  c.innerHTML = `<div>${title}</div><div style="font-size:24px;font-weight:400;color:#9fb3b8;margin-top:22px;max-width:1100px">${sub}</div>`;
}
"""


def main():
    # Start state: speed set before the page loads so the speed widget keeps it.
    api("POST", "/playback", {"action": "jump", "hours": 48})
    api("POST", "/playback", {"action": "speed", "speed": 2.0})
    api("POST", "/playback", {"action": "pause"})

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": W, "height": H}, color_scheme="dark",
                                  record_video_dir=str(OUT), record_video_size={"width": W, "height": H})
        page = ctx.new_page()
        page.set_default_timeout(300_000)

        def cap(t, hold=0):
            page.evaluate(CAPTION_JS, t)
            if hold:
                page.wait_for_timeout(hold * 1000)

        def card(title, sub="", hold=0):
            page.evaluate(CARD_JS, [title, sub])
            if hold:
                page.wait_for_timeout(hold * 1000)

        def scroll(dy, steps=20, pause=60):
            page.mouse.move(W * 0.6, H * 0.5)
            for _ in range(steps):
                page.mouse.wheel(0, dy / steps)
                page.wait_for_timeout(pause)

        def scroll_top():
            scroll(-6000, steps=12, pause=30)

        def click_btn(name):
            page.get_by_role("button", name=name).first.click()

        def play_until(h):
            click_btn("▶ Resume")
            while hours() < h:
                time.sleep(0.25)
            click_btn("⏸ Pause")
            page.wait_for_timeout(2500)

        page.goto(DASH)
        page.get_by_text("Units mission-ready").wait_for()
        page.wait_for_timeout(1500)
        card("Radar Fleet Readiness",
             "Local AI predictive maintenance for the fictional FGR-100 radar fleet<br>"
             "Running entirely on one box · no cloud · all data synthetic", hold=6)
        card(None)

        cap("Six radar units stream telemetry. All six are mission-ready.", hold=6)
        cap("The timeline shows the simulated week. Let's let the clock run.")
        page.wait_for_timeout(1500)
        play_until(82)

        cap("Hour 82: the AI flags UNIT-03's coolant flow drifting.<br>No legacy alarm has tripped.", hold=7)
        scroll(700)
        cap("The orange line marks when the AI detected the drift. The red dashed line is the legacy alarm limit.", hold=7)
        scroll_top()
        cap("Let's keep watching.")
        play_until(110)

        cap("Hour 110: separate alerts collapse into one root cause, the coolant pump assembly.", hold=7)
        scroll(450)
        cap("Falling coolant flow is driving the rising coolant temperature. One fault, one procedure.<br>"
            "The dashed orange band forecasts when the legacy alarm will trip.", hold=8)
        scroll_top()

        # Diagnosis
        cap("Ask the local model to explain the fault, with citations from the maintenance manual.")
        scroll(1100)
        click_btn("Explain UNIT-03")
        page.get_by_text("Manual sections used").first.wait_for()
        cap("A plain-English diagnosis, generated on this machine.")
        scroll(600, steps=30, pause=120)
        page.wait_for_timeout(3000)
        page.get_by_text("Manual sections used").first.click()
        cap("The manual sections it drew on are listed, so a maintainer can check them.")
        scroll(500, steps=25, pause=120)
        page.wait_for_timeout(3000)

        # Work order
        scroll_top()
        scroll(1100)
        page.get_by_role("tab", name="Work order").click()
        cap("Next: draft the work order.")
        page.wait_for_timeout(1500)
        click_btn("Draft work order for UNIT-03")
        page.get_by_text("checked against inventory").first.wait_for()
        cap("Steps, parts and procedure. Part numbers and stock levels come from code, not the model.")
        scroll(500, steps=30, pause=120)
        page.wait_for_timeout(3000)
        cap("The pump isn't stocked at Site B, so it's a lateral transfer from Site A.")
        scroll(400, steps=25, pause=120)
        page.wait_for_timeout(5000)

        # Ask
        scroll_top()
        scroll(1100)
        page.get_by_role("tab", name="Ask").click()
        cap("What if we wait? Ask in plain English.")
        page.wait_for_timeout(1500)
        box = page.get_by_placeholder("Ask about the fleet, a unit, or a repair decision")
        box.click()
        box.press_sequentially("What happens if we defer this repair until after the exercise?", delay=45)
        page.wait_for_timeout(800)
        box.press("Enter")
        page.locator('[data-testid="stChatMessage"]').nth(1).wait_for()
        page.wait_for_timeout(1500)
        cap("A deferral forecast, using the computed trend and the forecast alarm window.")
        scroll(500, steps=30, pause=140)
        page.wait_for_timeout(5000)

        # Running locally
        scroll_top()
        cap("Running locally: the host, the accelerator, the model, and tokens per second from the last call.", hold=7)

        # Legacy alarm
        api("POST", "/playback", {"action": "jump", "hours": 138})
        cap("Now jump ahead to see when the legacy alarm finally trips.")
        play_until(143)
        cap("UNIT-03 goes red: the legacy alarm has tripped, about 2.5 days after the AI first flagged it.", hold=9)
        cap("")

        card("Detected early. Diagnosed in plain English. Fixed right the first time.",
             "Measured by unplanned downtime, time-to-diagnosis and first-time-fix rate.<br>"
             "Everything ran locally, offline, on one box.", hold=7)

        video = page.video
        ctx.close()
        browser.close()
        print(video.path())


if __name__ == "__main__":
    main()
