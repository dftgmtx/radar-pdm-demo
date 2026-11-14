"""Host + accelerator stats for the 'it's all running locally' panel.

GB10 / any NVIDIA box: reads nvidia-smi.
Mac: reports the Apple chip and unified memory via psutil (GPU utilization
isn't available without sudo, so it's left blank rather than faked).
"""

from __future__ import annotations

import platform
import shutil
import socket
import subprocess

import psutil


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:
        return ""


def _num(x: str):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None  # e.g. "[N/A]" on unified-memory systems


def gpu_info() -> dict:
    if shutil.which("nvidia-smi"):
        out = _run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                "--format=csv,noheader,nounits",
            ]
        )
        if out:
            f = [x.strip() for x in out.splitlines()[0].split(",")]
            return {
                "accelerator": f[0],
                "backend": "cuda",
                "gpu_util_pct": _num(f[1]),
                "gpu_mem_used_mb": _num(f[2]),
                "gpu_mem_total_mb": _num(f[3]),
                "gpu_temp_c": _num(f[4]),
                "gpu_power_w": _num(f[5]),
            }
    if platform.system() == "Darwin":
        chip = _run(["sysctl", "-n", "machdep.cpu.brand_string"]) or "Apple Silicon"
        return {"accelerator": f"{chip} GPU (Metal)", "backend": "mps", "gpu_util_pct": None}
    return {"accelerator": "CPU only", "backend": "cpu", "gpu_util_pct": None}


def system_stats() -> dict:
    vm = psutil.virtual_memory()
    return {
        "host": socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine(),
        "cpu_util_pct": psutil.cpu_percent(interval=None),
        "mem_used_gb": round(vm.used / 1e9, 1),
        "mem_total_gb": round(vm.total / 1e9, 1),
        "mem_util_pct": vm.percent,
        "network_note": "All inference runs on this host. No cloud calls.",
        **gpu_info(),
    }
