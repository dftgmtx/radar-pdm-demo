"""Generate the British-voice narration (macOS `say`, voice Daniel) timed to the captions.

Caption times match the Nov 14 take; re-check them if you re-record. Usage:
    python3 scripts/recording/voiceover.py /tmp/vo   # writes lineNN.aiff + lines.json
then mix the clips onto the video with ffmpeg (adelay each clip to its "t", amix).
"""
import json, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1]); VOICE = "Daniel"
# (caption appears at, next caption at, spoken text)
LINES = [
 (2.0, 7.8, "Radar Fleet Readiness. Local AI predictive maintenance, on one box, with no cloud."),
 (8.0, 13.8, "Six radar units stream telemetry. All six are mission ready."),
 (13.8, 35.2, "The timeline shows the simulated week. Let's let the clock run."),
 (35.2, 44.0, "Hour eighty-two. The AI flags unit zero three's coolant flow drifting. No legacy alarm has tripped."),
 (44.0, 51.8, "The orange line marks when the AI detected the drift. The red dashed line is the legacy alarm limit."),
 (51.8, 68.2, "Let's keep watching."),
 (68.2, 76.8, "Hour one hundred and ten. Separate alerts collapse into one root cause: the coolant pump assembly."),
 (76.8, 87.8, "Falling coolant flow is driving the rising coolant temperature. One fault, one procedure. The dashed orange band forecasts when the legacy alarm will trip."),
 (87.8, 104.8, "Ask the local model to explain the fault, with citations from the maintenance manual."),
 (105.0, 112.0, "A plain-English diagnosis, generated on this machine."),
 (112.0, 121.0, "The manual sections it drew on are listed, so a maintainer can check them."),
 (121.0, 133.4, "Next: draft the work order."),
 (133.4, 140.2, "Steps, parts and procedure. Part numbers and stock levels come from code, not the model."),
 (140.2, 150.8, "The pump isn't stocked at Site B, so it's a lateral transfer from Site A."),
 (150.8, 164.0, "What if we wait? Ask in plain English."),
 (164.0, 175.8, "A deferral forecast, using the computed trend and the forecast alarm window."),
 (175.8, 182.8, "Running locally: the host, the accelerator, the model, and tokens per second from the last call."),
 (182.8, 188.0, "Now jump ahead to see when the legacy alarm finally trips."),
 (188.0, 197.0, "Unit zero three goes red. The legacy alarm has tripped, about two and a half days after the AI first flagged it."),
 (197.3, 207.0, "Detected early. Diagnosed in plain English. Fixed right the first time. Everything ran locally, offline, on one box."),
]
def dur(f):
    return float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f],capture_output=True,text=True).stdout)
out = []
for i,(start,nxt,text) in enumerate(LINES):
    t0 = start + 0.3; room = nxt - t0 - 0.3
    for rate in (180, 195, 210, 225, 240):
        f = str(D/f"line{i:02d}.aiff")
        subprocess.run(["say","-v",VOICE,"-r",str(rate),"-o",f,text],check=True)
        d = dur(f)
        if d <= room: break
    flag = "" if d <= room else "  <-- OVERRUN"
    print(f"{i:2d} t={t0:6.1f} dur={d:4.1f} room={room:4.1f} rate={rate}{flag}")
    out.append({"file":f,"t":t0})
json.dump(out, open(D/"lines.json","w"))
