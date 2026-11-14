"""Generate every synthetic dataset the demo uses.

Run from the repo root:   python -m data_gen.generate_all
Outputs go to ./data (or $DATA_DIR). Deterministic: same seed, same data.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from . import manual, records, telemetry


def main() -> None:
    load_dotenv()
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    data_dir.mkdir(parents=True, exist_ok=True)

    tel = telemetry.generate()
    tel.to_csv(data_dir / "telemetry.csv", index=False)

    hist = records.generate_history()
    hist.to_csv(data_dir / "maintenance_history.csv", index=False)

    inv = records.generate_inventory()
    inv.to_csv(data_dir / "parts_inventory.csv", index=False)

    manual.write_manual(data_dir / "manual" / "fgr100_manual.md")

    fault = tel[tel.unit_id == telemetry.FAULT_UNIT]
    onset = fault.loc[fault.fault_active, "timestamp"].min()
    print(f"telemetry.csv            {len(tel):>6} rows, {tel.unit_id.nunique()} units")
    print(f"maintenance_history.csv  {len(hist):>6} rows")
    print(f"parts_inventory.csv      {len(inv):>6} rows")
    print(f"manual/fgr100_manual.md  written")
    print(f"Injected fault: {telemetry.FAULT_UNIT} coolant pump, onset {onset}")
    for sig, (kind, limit) in telemetry.THRESHOLDS.items():
        bad = fault[fault[sig] < limit] if kind == "low" else fault[fault[sig] > limit]
        first = bad.timestamp.min() if len(bad) else "never"
        print(f"  first legacy {sig:<20} alarm ({kind} {limit}): {first}")


if __name__ == "__main__":
    main()
