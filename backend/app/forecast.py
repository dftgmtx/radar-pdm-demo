"""Remaining-useful-life style forecast: when will a signal cross its alarm limit?

Simple and honest: fit a linear and a quadratic trend to the recent rolling
mean. The two fits bracket the answer (quadratic assumes the wear keeps
accelerating, linear assumes it doesn't), so we report both as a band.

Stretch goal: swap in a time-series foundation model (Chronos / TimesFM)
behind the same `forecast_crossing` interface.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data_store import THRESHOLDS

FIT_HOURS = 36
HORIZON_HOURS = 24 * 14


def _fit(t: np.ndarray, y: np.ndarray, deg: int):
    return np.poly1d(np.polyfit(t, y, deg))


def forecast_crossing(df: pd.DataFrame, signal: str, deferral_hours: float | None = None) -> dict | None:
    if signal not in THRESHOLDS or df.empty:
        return None
    kind, limit = THRESHOLDS[signal]
    now = df.timestamp.iloc[-1]
    recent = df[df.timestamp > now - pd.Timedelta(hours=FIT_HOURS)]
    if len(recent) < 24:
        return None
    y = recent[signal].rolling(12, min_periods=6).mean().bfill().values
    # Single noisy readings trip a fixed alarm before the trend does, so aim
    # the crossing at the limit pulled in by two noise standard deviations.
    noise = float((recent[signal].values - y).std())
    trip = limit + 2 * noise if kind == "low" else limit - 2 * noise
    t = ((recent.timestamp - now).dt.total_seconds() / 3600).values

    future = np.linspace(0, HORIZON_HOURS, HORIZON_HOURS * 4 + 1)
    results = {}
    for name, deg in (("linear", 1), ("accelerating", 2)):
        f = _fit(t, y, deg)
        vals = f(future)
        crossed = vals < trip if kind == "low" else vals > trip
        hrs = float(future[np.argmax(crossed)]) if crossed.any() else None
        results[name] = {"hours_to_alarm": hrs, "fn": f}

    hours = [r["hours_to_alarm"] for r in results.values() if r["hours_to_alarm"] is not None]
    out = {
        "signal": signal,
        "alarm_limit": limit,
        "limit_kind": kind,
        "now": now.isoformat(),
        "current_trend_value": round(float(y[-1]), 2),
        "hours_to_alarm_earliest": round(min(hours), 1) if hours else None,
        "hours_to_alarm_latest": round(max(hours), 1) if len(hours) == 2 else None,
        "method": "linear + quadratic trend band (stretch: Chronos)",
    }
    if out["hours_to_alarm_earliest"] is not None:
        out["alarm_eta_earliest"] = (now + pd.Timedelta(hours=out["hours_to_alarm_earliest"])).isoformat()
    # Projected curve for charting (next 36 h)
    proj_t = np.linspace(0, 36, 37)
    out["projection"] = [
        {
            "timestamp": (now + pd.Timedelta(hours=float(h))).isoformat(),
            "linear": round(float(results["linear"]["fn"](h)), 2),
            "accelerating": round(float(results["accelerating"]["fn"](h)), 2),
        }
        for h in proj_t
    ]
    if deferral_hours is not None:
        h = float(deferral_hours)
        lin, acc = float(results["linear"]["fn"](h)), float(results["accelerating"]["fn"](h))
        worst = min(lin, acc) if kind == "low" else max(lin, acc)
        breach = worst < limit if kind == "low" else worst > limit
        out["deferral"] = {
            "hours": h,
            "projected_value_range": sorted([round(lin, 2), round(acc, 2)]),
            "worst_case_breaches_alarm": bool(breach),
            "margin_to_limit_worst_case": round(worst - limit if kind == "low" else limit - worst, 2),
        }
    return out
