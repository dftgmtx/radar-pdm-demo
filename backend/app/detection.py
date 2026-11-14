"""Anomaly detection: catch slow drift long before fixed alarm limits trip.

Two layers, both cheap enough to recompute on every request:
1. Per-signal drift: each unit learns its own healthy baseline, including the
   normal day/night cycle (an hour-of-day profile). The 2-hour rolling mean is
   compared against that profile; a sustained deviation raises an alert.
2. Multivariate: an Isolation Forest trained on healthy windows from the whole
   fleet scores how unusual each unit's current combination of readings is.

Runs on CPU with scikit-learn on both the Mac and the GB10. A GPU version
(cuML / RAPIDS) is an optional GB10-only upgrade — keep this as the fallback.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from .config import settings
from .data_store import SIGNALS, THRESHOLDS

ROLL = 24  # 2 hours of 5-minute samples
WATCH_Z = 4.5
WATCH_SUSTAIN = 24  # 2 hours
SD_INFLATE = 1.5  # safety margin on the healthy noise estimate


def _rolling(df: pd.DataFrame) -> pd.DataFrame:
    r = df[SIGNALS].rolling(ROLL, min_periods=ROLL // 2).mean()
    r["timestamp"] = df["timestamp"].values
    return r


def _design(ts: pd.Series) -> np.ndarray:
    """Intercept + 24-hour sine/cosine: a smooth model of the day/night cycle."""
    h = (ts.dt.hour + ts.dt.minute / 60).values * 2 * np.pi / 24
    return np.column_stack([np.ones_like(h), np.sin(h), np.cos(h)])


def _sustained(mask: pd.Series, n: int) -> pd.Series:
    return mask.astype(int).rolling(n).sum() >= n


class Detector:
    def __init__(self, telemetry: pd.DataFrame) -> None:
        self.profile: dict[str, dict[str, np.ndarray]] = {}
        self.sd: dict[str, dict[str, float]] = {}
        self.mean: dict[str, dict[str, float]] = {}
        cutoff = telemetry.timestamp.min() + pd.Timedelta(hours=settings.baseline_hours)
        healthy = []
        for unit, df in telemetry.groupby("unit_id"):
            raw = df[df.timestamp <= cutoff]
            base = _rolling(raw).dropna()
            A = _design(base.timestamp)
            self.profile[unit], self.sd[unit], self.mean[unit] = {}, {}, {}
            for s in SIGNALS:
                coef, *_ = np.linalg.lstsq(A, base[s].values, rcond=None)
                resid = base[s].values - A @ coef
                # Noise of a 2-hour mean, estimated from sample-to-sample jitter
                jitter = raw[s].diff().std() / np.sqrt(2) / np.sqrt(ROLL)
                self.profile[unit][s] = coef
                self.sd[unit][s] = float(max(resid.std(), jitter, 1e-3) * SD_INFLATE)
                self.mean[unit][s] = float(base[s].mean())
            healthy.append(self._zframe(unit, base))
        X = pd.concat(healthy)[SIGNALS].values
        self.iforest = IsolationForest(n_estimators=200, random_state=0).fit(X)
        scores = self.iforest.score_samples(X)
        # Conservative cut: noticeably below anything seen while healthy.
        self.iforest_cut = float(scores.min() - 0.02)

    def _zframe(self, unit: str, rolled: pd.DataFrame) -> pd.DataFrame:
        z = rolled.copy()
        A = _design(rolled.timestamp)
        for s in SIGNALS:
            z[s] = (rolled[s].values - A @ self.profile[unit][s]) / self.sd[unit][s]
        return z

    def analyze_unit(self, unit: str, df: pd.DataFrame) -> dict:
        """Analyze one unit's telemetry up to 'now'. df must be time-sorted."""
        if df.empty:
            return {"unit_id": unit, "status": "no_data", "anomalies": []}
        df = df.reset_index(drop=True)
        rolled = _rolling(df)
        z = self._zframe(unit, rolled)
        latest = df.iloc[-1]
        anomalies, watching = [], []
        for s in SIGNALS:
            alert = _sustained(z[s].abs() > settings.z_threshold, settings.sustain_samples)
            watch = _sustained(z[s].abs() > WATCH_Z, WATCH_SUSTAIN)
            if bool(alert.iloc[-1]):
                onset_idx = alert.idxmax()
                anomalies.append(
                    {
                        "signal": s,
                        "onset": z.loc[onset_idx, "timestamp"].isoformat(),
                        "z_score": round(float(z[s].iloc[-1]), 1),
                        "direction": "up" if z[s].iloc[-1] > 0 else "down",
                        "current": round(float(latest[s]), 2),
                        "current_avg_2h": round(float(rolled[s].iloc[-1]), 2),
                        "baseline_mean": round(self.mean[unit][s], 2),
                        "pct_change": round(
                            100 * (rolled[s].iloc[-1] - self.mean[unit][s]) / self.mean[unit][s], 1
                        )
                        if self.mean[unit][s]
                        else None,
                    }
                )
            elif bool(watch.iloc[-1]):
                watching.append(s)
        anomalies.sort(key=lambda a: a["onset"])

        # Legacy alarms latch once tripped, like a real alarm panel. Checking only the latest
        # sample made the alarm flicker while a noisy signal hovered at its limit.
        legacy = []
        for s, (kind, limit) in THRESHOLDS.items():
            crossed = df[s] < limit if kind == "low" else df[s] > limit
            if crossed.any():
                legacy.append({"signal": s, "value": round(float(latest[s]), 2), "limit": limit, "kind": kind,
                               "since": df.loc[crossed.idxmax(), "timestamp"].isoformat()})

        zlast = z[SIGNALS].iloc[-WATCH_SUSTAIN:].fillna(0).values
        if_scores = self.iforest.score_samples(zlast)
        multivariate_unusual = bool((if_scores < self.iforest_cut).all())

        if legacy:
            status = "alarm"
        elif anomalies:
            status = "alert"
        elif watching or multivariate_unusual:
            status = "watch"
        else:
            status = "normal"

        return {
            "unit_id": unit,
            "status": status,
            "as_of": latest["timestamp"].isoformat(),
            "latest": {s: round(float(latest[s]), 2) for s in SIGNALS},
            "anomalies": anomalies,
            "watching": watching,
            "legacy_alarms": legacy,
            "multivariate_score": round(float(if_scores[-1]), 3),
            "multivariate_unusual": multivariate_unusual,
        }
