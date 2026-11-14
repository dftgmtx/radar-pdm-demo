"""Synthetic telemetry for a fleet of FICTIONAL ground radar units.

Everything here is invented. Values are generic engineering units or
"percent of nominal" so nothing resembles a real system's performance.

One unit (FAULT_UNIT) gets a slowly degrading cooling pump. The fault
propagates physically:  coolant flow -> coolant temp -> transmitter temp
-> RF power (thermal foldback) and BIT error counts. Ground-truth labels
are included so detection can be scored.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

UNITS = [
    ("UNIT-01", "Site A"),
    ("UNIT-02", "Site A"),
    ("UNIT-03", "Site B"),
    ("UNIT-04", "Site B"),
    ("UNIT-05", "Site C"),
    ("UNIT-06", "Site C"),
]
FAULT_UNIT = "UNIT-03"

SAMPLE_MINUTES = 5
DAYS = 7
FAULT_START_HOURS = 60  # fault begins 2.5 days in

# Nominal values (fictional)
FLOW_NOMINAL_LPM = 42.0
PSU_NOMINAL_V = 48.0

# Fixed alarm limits used by the "legacy" threshold alarms the demo beats.
THRESHOLDS = {
    "coolant_flow_lpm": ("low", 30.0),
    "coolant_temp_c": ("high", 44.0),
    "transmitter_temp_c": ("high", 74.0),
    "rf_power_pct": ("low", 92.0),
    "psu_voltage_v": ("low", 46.5),
}

SIGNALS = list(THRESHOLDS.keys()) + ["bit_error_count"]


def _degradation(hours: np.ndarray, total_hours: float) -> np.ndarray:
    """0 before the fault, rising smoothly (accelerating) to 1 at the end."""
    frac = np.clip((hours - FAULT_START_HOURS) / (total_hours - FAULT_START_HOURS), 0, 1)
    return frac**1.6


def generate(start: str = "2026-11-02 00:00", seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n = DAYS * 24 * 60 // SAMPLE_MINUTES
    times = pd.date_range(start, periods=n, freq=f"{SAMPLE_MINUTES}min")
    hours = np.arange(n) * SAMPLE_MINUTES / 60.0
    total_hours = hours[-1]

    frames = []
    for i, (unit, site) in enumerate(UNITS):
        # Each unit has slightly different baselines.
        flow_base = FLOW_NOMINAL_LPM + rng.normal(0, 0.8)
        ambient_phase = rng.uniform(0, 2 * np.pi)
        ambient = 3.0 * np.sin(2 * np.pi * hours / 24 + ambient_phase)  # day/night
        load = 1.5 * np.sin(2 * np.pi * hours / 8 + i) + rng.normal(0, 0.4, n)  # duty cycle

        degr = _degradation(hours, total_hours) if unit == FAULT_UNIT else np.zeros(n)

        flow = flow_base * (1 - 0.40 * degr) + rng.normal(0, 0.6, n)
        deficit = np.clip(flow_base - flow, 0, None)

        coolant_temp = 31.0 + ambient + 0.55 * deficit + rng.normal(0, 0.35, n)
        tx_temp = coolant_temp + 22.0 + load + 0.035 * deficit**2 + rng.normal(0, 0.5, n)

        # Thermal foldback: transmitter backs off power when hot.
        foldback = np.clip(tx_temp - 66.0, 0, None) * 1.3
        rf_power = 100.0 - foldback + rng.normal(0, 0.45, n)

        psu = PSU_NOMINAL_V + rng.normal(0, 0.12, n)

        err_rate = 0.15 + np.clip(tx_temp - 64.0, 0, None) * 0.35
        errors = rng.poisson(err_rate)

        frames.append(
            pd.DataFrame(
                {
                    "timestamp": times,
                    "unit_id": unit,
                    "site": site,
                    "coolant_flow_lpm": flow.round(2),
                    "coolant_temp_c": coolant_temp.round(2),
                    "transmitter_temp_c": tx_temp.round(2),
                    "rf_power_pct": rf_power.round(2),
                    "psu_voltage_v": psu.round(3),
                    "bit_error_count": errors,
                    # Ground truth (never shown to the detector)
                    "fault_active": degr > 0,
                    "fault_component": np.where(degr > 0, "coolant_pump", ""),
                }
            )
        )

    return pd.concat(frames, ignore_index=True).sort_values(["timestamp", "unit_id"])
