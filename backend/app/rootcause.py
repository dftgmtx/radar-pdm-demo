"""Cross-sensor root cause: turn several alerts into one cause.

The physical dependency graph says which signal can drive which. Among the
signals currently anomalous, the root cause is the one with no anomalous
upstream signal (ties broken by earliest onset). The chain is what it drives.
"""

from __future__ import annotations

# upstream -> downstream
GRAPH = {
    "coolant_flow_lpm": ["coolant_temp_c"],
    "coolant_temp_c": ["transmitter_temp_c"],
    "transmitter_temp_c": ["rf_power_pct", "bit_error_count"],
    "psu_voltage_v": ["rf_power_pct"],
}

# What a root signal most likely means, and where the manual covers it.
CAUSES = {
    "coolant_flow_lpm": {
        "component": "Coolant pump assembly (cooling loop)",
        "subsystem": "cooling",
        "procedure": "FI-201",
        "parts": [("FX-CP-210", 1), ("FX-SK-211", 1), ("FX-CL-001", 1)],
        "search": "declining coolant flow pump degradation fault isolation replace coolant pump",
    },
    "coolant_temp_c": {
        "component": "Cooling loop heat rejection (heat exchanger / fans)",
        "subsystem": "cooling",
        "procedure": "FI-310",
        "parts": [("FX-FN-220", 1)],
        "search": "coolant temperature high heat exchanger fans",
    },
    "transmitter_temp_c": {
        "component": "Transmitter thermal path (thermal pads)",
        "subsystem": "transmitter",
        "procedure": "FI-310",
        "parts": [("FX-TP-312", 1)],
        "search": "high transmitter temperature thermal pads",
    },
    "rf_power_pct": {
        "component": "Transmitter module",
        "subsystem": "transmitter",
        "procedure": "FI-301",
        "parts": [("FX-TM-330", 1)],
        "search": "low RF output transmitter module BIT",
    },
    "psu_voltage_v": {
        "component": "Power supply module",
        "subsystem": "power",
        "procedure": "Section 4.1",
        "parts": [("FX-PS-410", 1)],
        "search": "bus voltage low power supply module",
    },
    "bit_error_count": {
        "component": "Thermal stress on transmitter electronics",
        "subsystem": "transmitter",
        "procedure": "FI-310",
        "parts": [],
        "search": "BIT error count rising thermal stress",
    },
}


def _ancestors(sig: str) -> set[str]:
    out = set()
    for up, downs in GRAPH.items():
        if sig in downs:
            out |= {up} | _ancestors(up)
    return out


def _descendants(sig: str) -> list[str]:
    out = []
    for d in GRAPH.get(sig, []):
        out.append(d)
        out += _descendants(d)
    return out


def find_root_cause(anomalies: list[dict]) -> dict | None:
    if not anomalies:
        return None
    anomalous = {a["signal"]: a for a in anomalies}
    roots = [s for s in anomalous if not (_ancestors(s) & anomalous.keys())]
    roots.sort(key=lambda s: anomalous[s]["onset"])
    root = roots[0]
    chain = [root] + [d for d in dict.fromkeys(_descendants(root)) if d in anomalous]
    symptoms = [s for s in anomalous if s != root]
    explained = [s for s in symptoms if s in chain]
    info = CAUSES[root]
    return {
        "root_signal": root,
        "chain": chain,
        "explained_symptoms": explained,
        "unexplained": [s for s in symptoms if s not in chain],
        "alerts_collapsed": f"{len(anomalous)} alerts → 1 root cause" if len(anomalous) > 1 else "1 alert",
        **{k: v for k, v in info.items() if k != "search"},
        "search_query": info["search"],
    }
