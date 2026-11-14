"""Radar predictive-maintenance demo backend.

Run (from repo root):  uvicorn backend.app.main:app --host 0.0.0.0 --port 8080
The dashboard (on the MacBook Air) talks to this over HTTP via BACKEND_URL.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import llm, prompts
from .config import settings
from .data_store import SIGNAL_LABELS, SIGNALS, THRESHOLDS, DataStore
from .detection import Detector
from .forecast import forecast_crossing
from .rag import ManualIndex
from .rootcause import find_root_cause
from .system_stats import system_stats

app = FastAPI(title="Radar PdM Demo (fictional data)", version="0.1")

store = DataStore()
detector = Detector(store.telemetry)
manual = ManualIndex(settings.data_dir / "manual")


# ---------- core analysis (cached per simulated timestamp) ----------

@lru_cache(maxsize=256)
def _analyze_cached(unit_id: str, sim_now: pd.Timestamp) -> dict:
    df = store.telemetry[(store.telemetry.unit_id == unit_id) & (store.telemetry.timestamp <= sim_now)]
    result = detector.analyze_unit(unit_id, df)
    result["site"] = store.site_of(unit_id)
    rc = find_root_cause(result.get("anomalies", []))
    result["root_cause"] = rc
    result["forecast"] = forecast_crossing(df, rc["root_signal"]) if rc else None
    # How much warning the AI gave versus the legacy alarms (so far).
    if result.get("anomalies"):
        first = pd.Timestamp(result["anomalies"][0]["onset"])
        result["warning_hours_so_far"] = round((sim_now - first).total_seconds() / 3600, 1)
    result["legacy_alarm_first"] = _first_legacy_alarm(df)
    return result


def _first_legacy_alarm(df: pd.DataFrame) -> str | None:
    """When a fixed legacy threshold first tripped, using only data up to now (or None)."""
    if not len(df):
        return None
    tripped = pd.Series(False, index=df.index)
    for s, (kind, limit) in THRESHOLDS.items():
        tripped |= (df[s] < limit) if kind == "low" else (df[s] > limit)
    return df.timestamp[tripped].min().isoformat() if tripped.any() else None


def _eta(fc: dict | None, key: str) -> str | None:
    """Forecast alarm time (now + hours) for the timeline, or None."""
    if not fc or fc.get(key) is None:
        return None
    return (pd.Timestamp(fc["now"]) + pd.Timedelta(hours=fc[key])).isoformat()


def analyze(unit_id: str) -> dict:
    if unit_id not in {u["unit_id"] for u in store.units}:
        raise HTTPException(404, f"Unknown unit {unit_id}")
    now = store.playback.sim_now().floor("5min")
    return _analyze_cached(unit_id, now)


def _parts_with_stock(rc: dict, site: str) -> list[dict]:
    inv = store.inventory
    out = []
    for part_no, qty in rc.get("parts", []):
        rows = inv[inv.part_no == part_no]
        here = rows[rows.site == site]
        on_hand = int(here.qty_on_hand.iloc[0]) if len(here) else 0
        others = rows[(rows.site != site) & (rows.qty_on_hand >= qty)]
        source = site if on_hand >= qty else (others.sort_values("qty_on_hand", ascending=False).site.iloc[0] if len(others) else "New order")
        out.append(
            {
                "part_no": part_no,
                "description": rows.description.iloc[0] if len(rows) else "",
                "qty": qty,
                "on_hand_at_site": on_hand,
                "source": source,
                "note": "In stock locally"
                if source == site
                else (f"Lateral transfer from {source} (1–2 days)" if source != "New order" else
                      f"Order new, lead time {int(rows.new_order_lead_time_days.iloc[0])} days"),
            }
        )
    return out


def _facts(a: dict) -> str:
    lines = [f"Unit {a['unit_id']} at {a['site']}, status: {a['status'].upper()}"]
    for an in a.get("anomalies", []):
        lines.append(
            f"- {SIGNAL_LABELS[an['signal']]}: now {an['current_avg_2h']} (healthy baseline {an['baseline_mean']}, "
            f"{an['pct_change']}% change), drifting {an['direction']} since {an['onset']}"
        )
    for la in a.get("legacy_alarms", []):
        lines.append(f"- LEGACY ALARM ACTIVE: {SIGNAL_LABELS[la['signal']]} = {la['value']} (limit {la['limit']})")
    if not a.get("legacy_alarms"):
        lines.append("- No legacy threshold alarm has tripped yet.")
    rc = a.get("root_cause")
    if rc:
        chain = " → ".join(SIGNAL_LABELS[s] for s in rc["chain"])
        lines.append(f"- Root-cause analysis: {rc['component']} (procedure {rc['procedure']}). Propagation chain: {chain}. {rc['alerts_collapsed']}.")
    fc = a.get("forecast")
    if fc and fc.get("hours_to_alarm_earliest") is not None:
        rng = f"{fc['hours_to_alarm_earliest']}–{fc['hours_to_alarm_latest']}" if fc.get("hours_to_alarm_latest") else f"≥{fc['hours_to_alarm_earliest']}"
        lines.append(f"- Forecast: {SIGNAL_LABELS[fc['signal']]} reaches its alarm limit ({fc['alarm_limit']}) in about {rng} hours.")
    if fc and fc.get("deferral"):
        d = fc["deferral"]
        lines.append(
            f"- If repair is deferred {d['hours']:.0f} h: projected {SIGNAL_LABELS[fc['signal']]} {d['projected_value_range']}, "
            f"worst case {'BREACHES' if d['worst_case_breaches_alarm'] else 'stays within'} the alarm limit (margin {d['margin_to_limit_worst_case']})."
        )
    return "\n".join(lines)


def _manual_text(chunks: list[dict]) -> str:
    return "\n\n".join(f"[§{c['section']}] {c['text']}" for c in chunks)


def _history_text(subsystem: str, n: int = 6) -> str:
    h = store.history[store.history.subsystem == subsystem]
    repeats = h[h.repeat_visit]
    lines = [f"{len(h)} {subsystem} work orders in the last year; {len(repeats)} were repeat visits."]
    sample = pd.concat([repeats.tail(3), h.tail(n)]).drop_duplicates("wo_id").sort_values("date").tail(n)
    for _, r in sample.iterrows():
        lines.append(f"- {r.date} {r.unit_id}: {r.symptom} → {r.action} (downtime {r.downtime_hours} h)")
    return "\n".join(lines)


def _sources(chunks: list[dict]) -> list[dict]:
    return [{"section": c["section"], "title": c["title"], "score": c["score"], "text": c["text"]} for c in chunks]


# ---------- endpoints ----------

@app.get("/health")
def health():
    return {
        "backend": "ok",
        "llm": llm.health(),
        "retrieval": manual.method,
        "playback": store.playback.state(),
        "data_note": "All data is synthetic and fictional.",
    }


@app.get("/config")
def config():
    return {
        "signals": SIGNALS,
        "labels": SIGNAL_LABELS,
        "thresholds": {k: {"kind": v[0], "limit": v[1]} for k, v in THRESHOLDS.items()},
        "units": store.units,
        "llm_model": settings.llm_model,
    }


@app.get("/playback")
def playback_state():
    return store.playback.state()


class PlaybackCmd(BaseModel):
    action: str  # reset | pause | resume | jump | speed
    hours: float | None = None
    speed: float | None = None


@app.post("/playback")
def playback_cmd(cmd: PlaybackCmd):
    p = store.playback
    if cmd.action == "reset":
        p.reset()
    elif cmd.action == "pause":
        p.pause()
    elif cmd.action == "resume":
        p.resume()
    elif cmd.action == "jump" and cmd.hours is not None:
        p.jump(cmd.hours)
    elif cmd.action == "speed" and cmd.speed is not None:
        p.set_speed(cmd.speed)
    else:
        raise HTTPException(400, "Unknown action or missing value")
    return p.state()


@app.get("/fleet")
def fleet():
    units = []
    for u in store.units:
        a = analyze(u["unit_id"])
        rc = a.get("root_cause")
        units.append(
            {
                "unit_id": a["unit_id"],
                "site": a["site"],
                "status": a["status"],
                "latest": a.get("latest", {}),
                "n_anomalies": len(a.get("anomalies", [])),
                "root_cause": rc["component"] if rc else None,
                "hours_to_alarm": (a.get("forecast") or {}).get("hours_to_alarm_earliest"),
                "warning_hours_so_far": a.get("warning_hours_so_far"),
                # Event times for the dashboard's timeline.
                "ai_flagged_at": a["anomalies"][0]["onset"] if a.get("anomalies") else None,
                "alarm_eta_earliest": _eta(a.get("forecast"), "hours_to_alarm_earliest"),
                "alarm_eta_latest": _eta(a.get("forecast"), "hours_to_alarm_latest"),
                "legacy_alarm_first": a.get("legacy_alarm_first"),
            }
        )
    return {"sim_now": store.playback.sim_now().isoformat(), "units": units}


@app.get("/units/{unit_id}/telemetry")
def unit_telemetry(unit_id: str, hours: float = 72):
    df = store.upto_now(unit_id)
    df = df[df.timestamp > df.timestamp.max() - pd.Timedelta(hours=hours)] if len(df) else df
    out = df[["timestamp"] + SIGNALS].copy()
    out["timestamp"] = out.timestamp.dt.strftime("%Y-%m-%dT%H:%M:%S")
    return {"unit_id": unit_id, "rows": out.to_dict("records")}


@app.get("/units/{unit_id}/analysis")
def unit_analysis(unit_id: str):
    return analyze(unit_id)


@app.get("/alerts")
def alerts():
    events = []
    for u in store.units:
        a = analyze(u["unit_id"])
        for an in a.get("anomalies", []):
            events.append({"time": an["onset"], "unit_id": a["unit_id"], "site": a["site"], "type": "AI drift alert",
                           "detail": f"{SIGNAL_LABELS[an['signal']]} drifting {an['direction']} ({an['pct_change']}%)"})
        for la in a.get("legacy_alarms", []):
            events.append({"time": a["as_of"], "unit_id": a["unit_id"], "site": a["site"], "type": "Legacy alarm",
                           "detail": f"{SIGNAL_LABELS[la['signal']]} = {la['value']} (limit {la['limit']})"})
    return sorted(events, key=lambda e: e["time"], reverse=True)


@app.post("/units/{unit_id}/explain")
def explain(unit_id: str):
    a = analyze(unit_id)
    rc = a.get("root_cause")
    if not rc:
        return {"unit_id": unit_id, "text": f"{unit_id} looks healthy: no sustained drift on any signal.", "sources": [], "llm_used": False}
    chunks = manual.search(rc["search_query"], k=4)
    msg = prompts.EXPLAIN.format(
        unit_id=unit_id, site=a["site"], now=a["as_of"], facts=_facts(a),
        manual=_manual_text(chunks), history=_history_text(rc["subsystem"]),
    )
    try:
        text = llm.chat([{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": msg}])
        used = True
    except llm.LLMUnavailable as e:
        text = f"**LLM unavailable ({str(e)[:80]}). Showing the computed facts instead.**\n\n" + _facts(a)
        used = False
    return {"unit_id": unit_id, "text": text, "sources": _sources(chunks), "llm_used": used, "llm_stats": dict(llm.last_stats)}


@app.post("/units/{unit_id}/workorder")
def work_order(unit_id: str):
    a = analyze(unit_id)
    rc = a.get("root_cause")
    if not rc:
        raise HTTPException(409, f"{unit_id} has no active fault to write a work order for.")
    parts = _parts_with_stock(rc, a["site"])
    chunks = manual.search(rc["search_query"] + " replacement procedure", k=4)
    msg = prompts.WORK_ORDER.format(
        unit_id=unit_id, site=a["site"], facts=_facts(a),
        parts=json.dumps(parts, indent=1), manual=_manual_text(chunks),
    )
    try:
        wo = llm.chat_json([{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": msg}], max_tokens=1200)
        used = True
    except Exception as e:
        wo = {"title": f"{rc['component']} — {unit_id}", "priority": "Priority",
              "summary": f"LLM unavailable ({str(e)[:60]}). Auto-filled from analysis.",
              "suspected_root_cause": rc["component"], "fault_isolation_procedure": rc["procedure"],
              "steps": [f"Perform {rc['procedure']}"], "estimated_labor_hours": None,
              "safety_notes": ["Place unit in MAINTENANCE STANDBY before opening cabinets."],
              "deferral_risk": "See forecast.", "citations": [f"§{c['section']}" for c in chunks[:2]]}
        used = False
    # Facts the model must not change are re-applied from code.
    wo.update({"wo_number": f"WO-DRAFT-{unit_id[-2:]}{pd.Timestamp(a['as_of']).strftime('%m%d%H%M')}",
               "unit_id": unit_id, "site": a["site"], "parts": parts, "created": a["as_of"],
               "status": "DRAFT — requires supervisor approval"})
    return {"work_order": wo, "sources": _sources(chunks), "llm_used": used, "llm_stats": dict(llm.last_stats)}


class AskReq(BaseModel):
    question: str
    unit_id: str | None = None
    role: str = "maintenance supervisor"


def _parse_deferral_hours(q: str) -> tuple[float | None, bool]:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(hour|hr|h\b|day|week)", q, flags=re.I)
    if m:
        n, unit = float(m.group(1)), m.group(2).lower()
        return n * (24 if unit.startswith("day") else 168 if unit.startswith("week") else 1), False
    if re.search(r"defer|delay|postpone|wait|hold off|after the", q, flags=re.I):
        return settings.default_deferral_hours, True
    return None, False


@app.post("/ask")
def ask(req: AskReq):
    unit = req.unit_id
    m = re.search(r"unit[\s-]*0?(\d)", req.question, flags=re.I)
    if m:
        unit = f"UNIT-0{m.group(1)}"
    fl = fleet()
    fleet_txt = "\n".join(
        f"- {u['unit_id']} ({u['site']}): {u['status']}" + (f", suspected {u['root_cause']}" if u["root_cause"] else "")
        for u in fl["units"]
    )
    if not unit:  # default to the worst unit
        worst = [u for u in fl["units"] if u["status"] in ("alarm", "alert")]
        unit = worst[0]["unit_id"] if worst else None
    unit_block, query = "", req.question
    deferral_h, assumed = _parse_deferral_hours(req.question)
    if unit:
        a = dict(analyze(unit))
        rc = a.get("root_cause")
        if rc and deferral_h is not None:
            df = store.upto_now(unit)
            a["forecast"] = forecast_crossing(df, rc["root_signal"], deferral_hours=deferral_h)
        unit_block = f"DETAIL FOR {unit}:\n{_facts(a)}"
        if assumed:
            unit_block += f"\n- Assumption: deferral length not stated; assumed {deferral_h:.0f} hours."
        if rc:
            unit_block += f"\n\nPARTS:\n{json.dumps(_parts_with_stock(rc, a['site']))}"
            query = f"{req.question} {rc['search_query']}"
    if deferral_h is not None:
        query += " deferring maintenance risk spare parts policy"
    chunks = manual.search(query, k=4)
    msg = prompts.ASK.format(role=req.role, question=req.question, now=fl["sim_now"], fleet=fleet_txt,
                             unit_block=unit_block, manual=_manual_text(chunks))
    try:
        text = llm.chat([{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": msg}])
        used = True
    except llm.LLMUnavailable as e:
        text = f"**LLM unavailable ({str(e)[:80]}).** Facts:\n\n{unit_block or fleet_txt}"
        used = False
    return {"answer": text, "unit_id": unit, "sources": _sources(chunks), "llm_used": used, "llm_stats": dict(llm.last_stats)}


@app.get("/system-stats")
def stats():
    return {**system_stats(), "llm_base_url": settings.llm_base_url, "llm_model": settings.llm_model,
            "last_llm_call": dict(llm.last_stats)}
