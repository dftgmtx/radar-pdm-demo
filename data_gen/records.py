"""Synthetic maintenance history and spare-parts inventory (all FICTIONAL)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .telemetry import FAULT_UNIT, UNITS

PARTS = [
    # part_no, description, subsystem
    ("FX-CP-210", "Coolant pump assembly", "cooling"),
    ("FX-SK-211", "Coolant pump seal kit", "cooling"),
    ("FX-FS-115", "Coolant flow sensor", "cooling"),
    ("FX-ST-040", "Coolant inlet strainer", "cooling"),
    ("FX-CL-001", "Coolant, 4 L", "cooling"),
    ("FX-FN-220", "Heat exchanger fan", "cooling"),
    ("FX-TM-330", "Transmitter module", "transmitter"),
    ("FX-TP-312", "Cold-plate thermal pad set", "transmitter"),
    ("FX-PS-410", "Power supply module", "power"),
    ("FX-FU-405", "Power distribution fuse kit", "power"),
]

LEAD_TIME_DAYS = {"FX-CP-210": 45, "FX-TM-330": 60, "FX-PS-410": 40}

# Deliberate story detail: Site B (where the faulty unit lives) has no spare pump.
STOCK_OVERRIDES = {("FX-CP-210", "Site B"): 0, ("FX-CP-210", "Site A"): 2, ("FX-CP-210", "Site C"): 1}

HISTORY_TEMPLATES = [
    # subsystem, symptom, action, parts, labor_hours, downtime_hours
    ("cooling", "Low coolant flow alarm", "Replaced coolant pump assembly and seal kit", "FX-CP-210;FX-SK-211", 4.5, 30),
    ("cooling", "Low coolant flow alarm", "Replaced flow sensor; alarm returned within 2 days", "FX-FS-115", 1.5, 18),
    ("cooling", "Coolant temp high", "Cleaned inlet strainer, topped up coolant", "FX-ST-040;FX-CL-001", 1.0, 3),
    ("cooling", "Heat exchanger fan noise", "Replaced heat exchanger fan", "FX-FN-220", 1.2, 2),
    ("transmitter", "Low RF output", "Replaced transmitter module; root cause later traced to cooling", "FX-TM-330", 3.0, 22),
    ("transmitter", "Transmitter temp high", "Replaced thermal pad set", "FX-TP-312", 2.0, 5),
    ("power", "Bus voltage low", "Replaced power supply module", "FX-PS-410", 2.5, 8),
    ("power", "Intermittent power fault", "Replaced fuse kit", "FX-FU-405", 0.8, 1),
    ("general", "Scheduled preventive maintenance", "Inspected all subsystems; no faults", "", 3.0, 4),
]


def generate_history(end: str = "2026-11-01", n: int = 220, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    end_ts = pd.Timestamp(end)
    weights = np.array([6, 3, 6, 3, 2, 3, 3, 3, 14], dtype=float)
    weights /= weights.sum()
    rows = []
    for k in range(n):
        unit, site = UNITS[rng.integers(len(UNITS))]
        t = HISTORY_TEMPLATES[rng.choice(len(HISTORY_TEMPLATES), p=weights)]
        if unit == FAULT_UNIT and t[0] == "cooling":
            # Keep the story clean: the faulty unit's pump is original and unserviced.
            unit, site = UNITS[0]
        date = end_ts - pd.Timedelta(days=int(rng.integers(1, 365)))
        repeat = "flow sensor" in t[2] or "later traced" in t[2]
        rows.append(
            {
                "wo_id": f"WO-{25000 + k}",
                "date": date.date().isoformat(),
                "unit_id": unit,
                "site": site,
                "subsystem": t[0],
                "symptom": t[1],
                "action": t[2],
                "parts_used": t[3],
                "labor_hours": round(t[4] * rng.uniform(0.8, 1.3), 1),
                "downtime_hours": round(t[5] * rng.uniform(0.7, 1.4), 1),
                "repeat_visit": repeat,
            }
        )
    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)


def generate_inventory(seed: int = 5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    sites = sorted({s for _, s in UNITS})
    rows = []
    for part_no, desc, subsystem in PARTS:
        for site in sites:
            qty = STOCK_OVERRIDES.get((part_no, site), int(rng.integers(1, 6)))
            rows.append(
                {
                    "part_no": part_no,
                    "description": desc,
                    "subsystem": subsystem,
                    "site": site,
                    "qty_on_hand": qty,
                    "reorder_point": 1 if part_no in LEAD_TIME_DAYS else 2,
                    "new_order_lead_time_days": LEAD_TIME_DAYS.get(part_no, 14),
                }
            )
    return pd.DataFrame(rows)
