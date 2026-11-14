"""Loads the synthetic datasets once and replays telemetry on a demo clock.

The replay makes a static CSV look like a live feed: the "simulated now"
advances while the demo runs, and every endpoint only sees data up to it.
"""

from __future__ import annotations

import threading
import time

import pandas as pd

from .config import settings

SIGNALS = [
    "coolant_flow_lpm",
    "coolant_temp_c",
    "transmitter_temp_c",
    "rf_power_pct",
    "psu_voltage_v",
    "bit_error_count",
]

# Legacy fixed-limit alarms (what the customer has today).
THRESHOLDS = {
    "coolant_flow_lpm": ("low", 30.0),
    "coolant_temp_c": ("high", 44.0),
    "transmitter_temp_c": ("high", 74.0),
    "rf_power_pct": ("low", 92.0),
    "psu_voltage_v": ("low", 46.5),
}

SIGNAL_LABELS = {
    "coolant_flow_lpm": "Coolant flow (L/min)",
    "coolant_temp_c": "Coolant temp (°C)",
    "transmitter_temp_c": "Transmitter temp (°C)",
    "rf_power_pct": "RF output (% nominal)",
    "psu_voltage_v": "Bus voltage (V)",
    "bit_error_count": "BIT errors / 5 min",
}


class DataStore:
    def __init__(self) -> None:
        d = settings.data_dir
        missing = [p for p in ["telemetry.csv", "maintenance_history.csv", "parts_inventory.csv"] if not (d / p).exists()]
        if missing:
            raise FileNotFoundError(
                f"Missing {missing} in {d}. Run `python -m data_gen.generate_all` from the repo root first."
            )
        tel = pd.read_csv(d / "telemetry.csv", parse_dates=["timestamp"])
        # Ground-truth columns are kept separately so the detector can't see them.
        self.ground_truth = tel[["timestamp", "unit_id", "fault_active", "fault_component"]].copy()
        self.telemetry = tel.drop(columns=["fault_active", "fault_component"]).sort_values(["unit_id", "timestamp"])
        self.history = pd.read_csv(d / "maintenance_history.csv")
        self.inventory = pd.read_csv(d / "parts_inventory.csv")
        self.units = (
            self.telemetry[["unit_id", "site"]].drop_duplicates().sort_values("unit_id").to_dict("records")
        )
        self.t0 = self.telemetry.timestamp.min()
        self.t_end = self.telemetry.timestamp.max()
        self.playback = Playback(self.t0, self.t_end)

    def site_of(self, unit_id: str) -> str:
        for u in self.units:
            if u["unit_id"] == unit_id:
                return u["site"]
        raise KeyError(unit_id)

    def upto_now(self, unit_id: str | None = None) -> pd.DataFrame:
        now = self.playback.sim_now()
        df = self.telemetry[self.telemetry.timestamp <= now]
        if unit_id:
            df = df[df.unit_id == unit_id]
        return df


class Playback:
    def __init__(self, t0: pd.Timestamp, t_end: pd.Timestamp) -> None:
        self.t0, self.t_end = t0, t_end
        self._lock = threading.Lock()
        self.speed = settings.playback_hours_per_second
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._offset_h = settings.playback_start_hours
            self._wall = time.monotonic()
            self.paused = False

    def _hours(self) -> float:
        h = self._offset_h + (0 if self.paused else (time.monotonic() - self._wall) * self.speed)
        return min(h, (self.t_end - self.t0).total_seconds() / 3600)

    def sim_now(self) -> pd.Timestamp:
        with self._lock:
            return self.t0 + pd.Timedelta(hours=self._hours())

    def jump(self, hours: float) -> None:
        with self._lock:
            self._offset_h = max(0.0, hours)
            self._wall = time.monotonic()

    def pause(self) -> None:
        with self._lock:
            self._offset_h = self._hours()
            self.paused = True

    def resume(self) -> None:
        with self._lock:
            self._wall = time.monotonic()
            self.paused = False

    def set_speed(self, hours_per_second: float) -> None:
        with self._lock:
            self._offset_h = self._hours()
            self._wall = time.monotonic()
            self.speed = max(0.0, hours_per_second)

    def state(self) -> dict:
        now = self.sim_now()
        total = (self.t_end - self.t0).total_seconds() / 3600
        return {
            "sim_now": now.isoformat(),
            "start": self.t0.isoformat(),
            "end": self.t_end.isoformat(),
            "hours_elapsed": round((now - self.t0).total_seconds() / 3600, 2),
            "hours_total": round(total, 2),
            "speed_hours_per_second": self.speed,
            "paused": self.paused,
            "at_end": now >= self.t_end,
        }
