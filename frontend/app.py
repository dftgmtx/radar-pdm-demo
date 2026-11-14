"""Radar fleet readiness dashboard (runs on the MacBook Air).

It only talks to the backend over HTTP, so the backend can live on the Mac
Studio today and the GB10 in Fort Lauderdale. Set BACKEND_URL in .env or in
the sidebar.

Run:  streamlit run frontend/app.py
"""

from __future__ import annotations

import os
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

st.set_page_config(page_title="Radar Fleet Readiness", page_icon="📡", layout="wide")

STATUS = {
    "normal": ("#2e9e5b", "Mission ready"),
    "watch": ("#d4a017", "Watch"),
    "alert": ("#e8772e", "AI alert"),
    "alarm": ("#d93838", "Legacy alarm"),
    "no_data": ("#777777", "No data"),
}
CHART_SIGNALS = ["coolant_flow_lpm", "coolant_temp_c", "transmitter_temp_c", "rf_power_pct"]

st.markdown(
    """
<style>
.block-container {padding-top: 1.2rem;}
.unit-card {border-radius: 10px; padding: 10px 12px; border: 1px solid #2a3a40; background: #121c20;}
.unit-card h4 {margin: 0; font-size: 1.0rem;}
.unit-card .st {font-size: 0.8rem; font-weight: 600;}
.unit-card .rc {font-size: 0.75rem; color: #9fb3b8; min-height: 2.2em;}
.banner {font-size: 0.75rem; color: #9fb3b8; letter-spacing: .04em;}
</style>
""",
    unsafe_allow_html=True,
)

# ---------- backend connection ----------

if "backend" not in st.session_state:
    st.session_state.backend = os.getenv("BACKEND_URL", "http://localhost:8080").rstrip("/")

with st.sidebar:
    st.subheader("Connection")
    st.session_state.backend = st.text_input("Backend URL", st.session_state.backend).rstrip("/")


def api(method: str, path: str, timeout: float = 10, **kw):
    try:
        r = requests.request(method, st.session_state.backend + path, timeout=timeout, **kw)
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        st.session_state.last_error = str(e)
        return None


cfg = api("GET", "/config")
if not cfg:
    st.error(
        f"Can't reach the backend at **{st.session_state.backend}**. "
        "Check it's running with `--host 0.0.0.0`, and that BACKEND_URL points at the Mac Studio (or GB10)."
    )
    st.stop()
LABELS, THRESH = cfg["labels"], cfg["thresholds"]

# ---------- header ----------

st.markdown('<div class="banner">FICTIONAL DATA · DEMO ONLY · RUNS FULLY OFFLINE</div>', unsafe_allow_html=True)
st.title("📡 Radar Fleet Readiness — Predictive Maintenance")

with st.sidebar:
    st.subheader("Demo playback")
    c1, c2 = st.columns(2)
    # Playback actions rerun the whole page so `pb` (and the refresh setting below) is current.
    if c1.button("⏮ Reset", use_container_width=True):
        api("POST", "/playback", json={"action": "reset"})
        st.rerun()
    pb = api("GET", "/playback") or {}
    if pb.get("paused"):
        if c2.button("▶ Resume", use_container_width=True):
            api("POST", "/playback", json={"action": "resume"})
            st.rerun()
    elif c2.button("⏸ Pause", use_container_width=True):
        api("POST", "/playback", json={"action": "pause"})
        st.rerun()
    speed = st.select_slider("Sim hours per second", [0.1, 0.25, 0.5, 1.0, 2.0, 4.0], value=pb.get("speed_hours_per_second", 0.5))
    if pb and speed != pb.get("speed_hours_per_second"):
        api("POST", "/playback", json={"action": "speed", "speed": speed})
    jump = st.slider("Jump to hour", 0, int(pb.get("hours_total", 168)), int(pb.get("hours_elapsed", 48)), step=2)
    if st.button("Jump", use_container_width=True):
        api("POST", "/playback", json={"action": "jump", "hours": jump})
        st.rerun()

    # Redrawing rebuilds the charts and drops any hover, so only refresh while the clock runs.
    live_refresh = not (pb.get("paused") or pb.get("at_end"))
    if not live_refresh:
        st.caption("Paused: charts are still, so you can hover over them.")



# Its own fragment, called inside the sidebar: older Streamlit versions don't let a fragment
# in the main area write to the sidebar. It refreshes on its own, so it never touches the charts.
@st.fragment(run_every="5s")
def system_panel():
    st.subheader("Running locally")
    s = api("GET", "/system-stats", timeout=5)
    if not s:
        st.caption("System stats unavailable.")
        return
    mem = f"{s['mem_used_gb']}/{s['mem_total_gb']} GB"
    gpu = f" · GPU {s['gpu_util_pct']:.0f}%" if s.get("gpu_util_pct") is not None else ""
    last = s.get("last_llm_call") or {}
    tps = f"{last['tokens_per_s']} tok/s" if last.get("tokens_per_s") else "—"
    st.markdown(
        f"**{s['host']}** ({s['arch']})  \n{s['accelerator']}{gpu}  \nMemory {mem}  \n"
        f"Model `{s['llm_model']}`  \nLast LLM call: {tps}  \n_{s['network_note']}_"
    )


with st.sidebar:
    system_panel()


# ---------- timeline bar: the simulated week, "now", and when failures happen ----------

def timeline(units: list[dict], now: pd.Timestamp, start: pd.Timestamp, end: pd.Timestamp) -> None:
    day = int((now - start).total_seconds() // 86400) + 1
    total_days = int(round((end - start).total_seconds() / 86400))
    st.markdown(f"**🕒 {now:%A %d %b · %H:%M}** &nbsp;·&nbsp; day {day} of {total_days}")

    iso = lambda t: pd.Timestamp(t).isoformat()  # noqa: E731
    # Pixel positions inside the plot (top = 0). Streamlit counts the day-label axis (on top)
    # inside TL_HEIGHT, so the plot is ~20 px shorter. Marks need explicit y or they have no height.
    TL_HEIGHT = 96
    BAR_TOP, BAR_BOTTOM = alt.value(18), alt.value(44)
    LINE_TOP, LINE_BOTTOM = alt.value(12), alt.value(50)
    span = pd.DataFrame([{"a": iso(start), "b": iso(end)}])
    done = pd.DataFrame([{"a": iso(start), "b": iso(now)}])
    x = alt.X("a:T", title=None, scale=alt.Scale(domain=[iso(start), iso(end)]),
              axis=alt.Axis(format="%a %d %b", tickCount="day", grid=True, labelColor="#9fb3b8", orient="top"))
    layers = [
        alt.Chart(span).mark_rect(color="#1d2a2f", cornerRadius=4).encode(x=x, x2="b:T", y=BAR_TOP, y2=BAR_BOTTOM),
        alt.Chart(done).mark_rect(color="#3fb8c9", opacity=0.3, cornerRadius=4).encode(x=x, x2="b:T", y=BAR_TOP, y2=BAR_BOTTOM),
    ]

    windows, events = [], []
    for u in units:
        name = u["unit_id"]
        if u.get("ai_flagged_at"):
            events.append({"a": u["ai_flagged_at"], "label": f"{name} AI flag", "color": "#e8772e"})
        if u.get("legacy_alarm_first"):
            events.append({"a": u["legacy_alarm_first"], "label": f"{name} legacy alarm", "color": "#d93838"})
        elif u.get("alarm_eta_earliest"):
            # Forecast window for when the legacy alarm will trip. At least 1 h wide so it's visible.
            a = pd.Timestamp(u["alarm_eta_earliest"])
            b = max(pd.Timestamp(u.get("alarm_eta_latest") or a), a + pd.Timedelta(hours=1))
            windows.append({"a": iso(min(a, end)), "b": iso(min(b, end)),
                            "label": f"{name} forecast alarm", "tip": f"{a:%a %H:%M} – {b:%a %H:%M}"})
    if windows:
        w = pd.DataFrame(windows)
        layers += [
            alt.Chart(w).mark_rect(color="#d93838", opacity=0.45).encode(
                x=x, x2="b:T", y=BAR_TOP, y2=BAR_BOTTOM, tooltip=[alt.Tooltip("label:N", title="Window"), alt.Tooltip("tip:N", title="Forecast")]),
            alt.Chart(w).mark_text(color="#ff8a80", fontSize=11, align="left", dx=3, y=5).encode(x=x, text="label:N"),
        ]
    if events:
        e = pd.DataFrame(events)
        layers += [
            alt.Chart(e).mark_rule(strokeWidth=3).encode(x=x, y=LINE_TOP, y2=LINE_BOTTOM, color=alt.Color("color:N", scale=None),
                                                         tooltip=[alt.Tooltip("label:N", title="Event"), alt.Tooltip("a:T", title="Time", format="%a %d %b %H:%M")]),
            alt.Chart(e).mark_text(fontSize=11, align="left", dx=4, y=5).encode(x=x, text="label:N", color=alt.Color("color:N", scale=None)),
        ]
    nowdf = pd.DataFrame([{"a": iso(now), "label": f"now {now:%a %H:%M}"}])
    late = now > start + (end - start) * 0.85  # keep the label on screen near the right edge
    layers += [
        alt.Chart(nowdf).mark_rule(color="white", strokeWidth=2).encode(x=x, y=LINE_TOP, y2=LINE_BOTTOM),
        alt.Chart(nowdf).mark_text(color="white", fontSize=11, align="right" if late else "left",
                                   dx=-4 if late else 4, y=62).encode(x=x, text="label:N"),
    ]
    st.altair_chart(alt.layer(*layers).properties(height=TL_HEIGHT), use_container_width=True)


# ---------- live section (auto-refreshes while playback runs) ----------

@st.fragment(run_every="2s" if live_refresh else None)
def live():
    fleet = api("GET", "/fleet")
    if not fleet:
        st.warning("Backend not responding…")
        return
    units = fleet["units"]
    now = pd.Timestamp(fleet["sim_now"])

    ready = sum(u["status"] in ("normal", "watch") for u in units)
    ai_alerts = sum(u["status"] == "alert" for u in units)
    legacy = sum(u["status"] == "alarm" for u in units)
    etas = [u["hours_to_alarm"] for u in units if u["hours_to_alarm"] is not None]
    warn = [u["warning_hours_so_far"] for u in units if u["warning_hours_so_far"]]

    k = st.columns(5)
    k[0].metric("Simulated time", now.strftime("%a %H:%M"))
    k[1].metric("Units mission-ready", f"{ready}/{len(units)}")
    k[2].metric("AI early warnings", ai_alerts)
    k[3].metric("Legacy alarms", legacy)
    k[4].metric("Soonest forecast alarm", ("Now" if min(etas) == 0 else f"{min(etas):.0f} h") if etas else "—",
                help="Forecast hours until a fixed alarm limit trips, earliest case")
    if pb.get("start") and pb.get("end"):
        timeline(units, now, pd.Timestamp(pb["start"]), pd.Timestamp(pb["end"]))
    if warn:
        st.success(f"AI flagged the fault **{max(warn):.0f} hours ago**" +
                   (" — before any legacy alarm." if legacy == 0 else "."))

    cols = st.columns(len(units))
    for c, u in zip(cols, units):
        color, label = STATUS.get(u["status"], STATUS["no_data"])
        c.markdown(
            f"""<div class="unit-card" style="border-left: 6px solid {color}">
            <h4>{u['unit_id']}</h4><div class="rc">{u['site']}</div>
            <div class="st" style="color:{color}">● {label}</div>
            <div class="rc">{u['root_cause'] or 'All signals nominal'}</div></div>""",
            unsafe_allow_html=True,
        )

    # Default to the worst unit unless the user picked one.
    order = {"alarm": 0, "alert": 1, "watch": 2, "normal": 3}
    worst = sorted(units, key=lambda u: order.get(u["status"], 9))[0]["unit_id"]
    if "unit" not in st.session_state or st.session_state.get("unit_auto", True):
        st.session_state.unit = worst
    unit = st.session_state.unit

    a = api("GET", f"/units/{unit}/analysis")
    tel = api("GET", f"/units/{unit}/telemetry", params={"hours": 72})
    if not a or not tel:
        return
    df = pd.DataFrame(tel["rows"])
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    st.markdown(f"#### {unit} · {a['site']} · {STATUS[a['status']][1]}")
    rc = a.get("root_cause")
    if rc:
        chain = " → ".join(LABELS[s] for s in rc["chain"])
        st.info(f"**Root cause: {rc['component']}** ({rc['alerts_collapsed']})  \n{chain}  \nProcedure: {rc['procedure']}")
    fc = a.get("forecast")
    onsets = {an["signal"]: pd.Timestamp(an["onset"]) for an in a.get("anomalies", [])}

    grid = st.columns(2)
    for i, sig in enumerate(CHART_SIGNALS):
        base = alt.Chart(df).mark_line(color="#3fb8c9", strokeWidth=1.2).encode(
            x=alt.X("timestamp:T", title=None), y=alt.Y(f"{sig}:Q", title=LABELS[sig], scale=alt.Scale(zero=False))
        )
        layers = [base]
        if sig in THRESH:
            layers.append(alt.Chart(pd.DataFrame({"y": [THRESH[sig]["limit"]]})).mark_rule(color="#d93838", strokeDash=[6, 4]).encode(y="y:Q"))
        if sig in onsets:
            layers.append(alt.Chart(pd.DataFrame({"x": [onsets[sig]]})).mark_rule(color="#e8772e").encode(x="x:T"))
        if fc and fc["signal"] == sig:
            proj = pd.DataFrame(fc["projection"])
            proj["timestamp"] = pd.to_datetime(proj["timestamp"])
            p = proj.melt("timestamp", var_name="model", value_name="v")
            layers.append(alt.Chart(p).mark_line(strokeDash=[3, 3], color="#e8772e").encode(x="timestamp:T", y="v:Q", detail="model:N"))
        grid[i % 2].altair_chart(alt.layer(*layers).properties(height=190), use_container_width=True)
    if fc and fc.get("hours_to_alarm_earliest") == 0:
        st.caption(f"{LABELS[fc['signal']]} is at its legacy alarm limit now. Red dashed line = alarm limit. "
                   "Orange vertical line = when the AI first detected the drift.")
    elif fc and fc.get("hours_to_alarm_earliest") is not None:
        rng = f"{fc['hours_to_alarm_earliest']:.0f}–{fc['hours_to_alarm_latest']:.0f}" if fc.get("hours_to_alarm_latest") else f"{fc['hours_to_alarm_earliest']:.0f}+"
        st.caption(f"Forecast: {LABELS[fc['signal']]} reaches its alarm limit in about **{rng} hours** (dashed orange). "
                   "Red dashed line = legacy alarm limit. Orange vertical line = AI detection.")


live()

# ---------- unit picker + AI actions (not auto-refreshed) ----------

units_list = [u["unit_id"] for u in cfg["units"]]
with st.sidebar:
    st.subheader("Unit")
    auto = st.toggle("Follow the worst unit", value=st.session_state.get("unit_auto", True))
    st.session_state.unit_auto = auto
    if not auto:
        st.session_state.unit = st.selectbox("Unit", units_list, index=units_list.index(st.session_state.get("unit", units_list[0])))

unit = st.session_state.get("unit", units_list[0])
t1, t2, t3, t4 = st.tabs(["🩺 Diagnosis", "🧾 Work order", "💬 Ask", "📋 Alert log"])


def show_sources(res):
    if res.get("sources"):
        with st.expander("Manual sections used"):
            for s_ in res["sources"]:
                st.markdown(f"**§{s_['section']}** — {s_['title']}  \n{s_['text'][:600]}")
    if res.get("llm_stats", {}).get("tokens_per_s"):
        ls = res["llm_stats"]
        st.caption(f"{ls['model']} · {ls['latency_s']} s · {ls['tokens_per_s']} tokens/s · on this host")


with t1:
    if st.button(f"Explain {unit}", type="primary"):
        with st.spinner("Local model is reading the telemetry and the manual…"):
            st.session_state[f"explain_{unit}"] = api("POST", f"/units/{unit}/explain", timeout=240)
    res = st.session_state.get(f"explain_{unit}")
    if res:
        st.markdown(res["text"])
        show_sources(res)

with t2:
    if st.button(f"Draft work order for {unit}", type="primary"):
        with st.spinner("Drafting work order…"):
            st.session_state[f"wo_{unit}"] = api("POST", f"/units/{unit}/workorder", timeout=240)
    res = st.session_state.get(f"wo_{unit}")
    if res is None and f"wo_{unit}" in st.session_state:
        st.warning("No active fault on this unit, or the backend returned an error.")
    if res:
        wo = res["work_order"]
        st.markdown(f"### {wo.get('title', '')}")
        c = st.columns(4)
        c[0].markdown(f"Work order  \n**`{wo['wo_number']}`**")
        c[1].metric("Priority", wo.get("priority", "—"))
        c[2].metric("Procedure", wo.get("fault_isolation_procedure", "—"))
        c[3].metric("Est. labor (h)", wo.get("estimated_labor_hours") or "—")
        st.caption(wo["status"])
        st.markdown(wo.get("summary", ""))
        st.markdown("**Steps**  \n" + "\n".join(f"{i+1}. {s_}" for i, s_ in enumerate(wo.get("steps", []))))
        st.markdown("**Parts** (checked against inventory)")
        st.dataframe(pd.DataFrame(wo["parts"]), hide_index=True, use_container_width=True)
        if wo.get("safety_notes"):
            st.markdown("**Safety**  \n" + "\n".join(f"- {s_}" for s_ in wo["safety_notes"]))
        st.markdown(f"**Deferral risk:** {wo.get('deferral_risk', '')}")
        show_sources(res)

with t3:
    st.caption('Try: "What happens if we defer this repair until after the exercise?"')
    st.session_state.setdefault("chat", [])
    for m in st.session_state.chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
    q = st.chat_input("Ask about the fleet, a unit, or a repair decision")
    if q:
        st.session_state.chat.append({"role": "user", "content": q})
        with st.spinner("Thinking locally…"):
            res = api("POST", "/ask", json={"question": q, "unit_id": unit}, timeout=240)
        st.session_state.chat.append({"role": "assistant", "content": res["answer"] if res else "Backend error."})
        st.rerun()

with t4:
    log = api("GET", "/alerts") or []
    if log:
        st.dataframe(pd.DataFrame(log), hide_index=True, use_container_width=True)
    else:
        st.write("No alerts yet.")
