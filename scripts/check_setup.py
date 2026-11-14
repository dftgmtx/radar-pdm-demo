"""Pre-flight check. Run on the backend machine (Mac Studio now, GB10 later).

    python scripts/check_setup.py               # checks data + LLM + embeddings
    python scripts/check_setup.py --backend URL # also checks a running backend

Exit code is non-zero if anything required is missing.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OK, BAD, WARN = "\033[32m✔\033[0m", "\033[31m✘\033[0m", "\033[33m!\033[0m"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", help="e.g. http://localhost:8080")
    args = ap.parse_args()
    failed = False

    env = ROOT / ".env"
    print(f"{OK if env.exists() else WARN} .env {'found' if env.exists() else 'missing — using defaults (copy .env.example)'}")

    from backend.app.config import settings

    for f in ["telemetry.csv", "maintenance_history.csv", "parts_inventory.csv", "manual/fgr100_manual.md"]:
        p = settings.data_dir / f
        if p.exists():
            print(f"{OK} data/{f}")
        else:
            print(f"{BAD} data/{f} missing — run: python -m data_gen.generate_all")
            failed = True

    from backend.app import llm

    h = llm.health()
    if not h["reachable"]:
        print(f"{BAD} LLM server not reachable at {settings.llm_base_url}: {h.get('error')}")
        print("   Is Ollama running? (`ollama serve` or the menu-bar app)")
        return 1
    print(f"{OK} LLM server reachable at {settings.llm_base_url}")
    if h["model_available"]:
        print(f"{OK} model {settings.llm_model} available")
    else:
        print(f"{BAD} model {settings.llm_model} not found. Run: ollama pull {settings.llm_model}")
        print(f"   Models on server: {', '.join(h['models_on_server'][:10])}")
        failed = True
    if h["embed_model_available"]:
        print(f"{OK} embedding model {settings.embed_model} available")
    else:
        print(f"{WARN} embedding model {settings.embed_model} not found (keyword search fallback). "
              f"Run: ollama pull {settings.embed_model}")

    if h["model_available"]:
        t = time.perf_counter()
        try:
            out = llm.chat([{"role": "user", "content": "Reply with exactly: ready"}], max_tokens=10)
            s = llm.last_stats
            print(f"{OK} test completion in {time.perf_counter() - t:.1f}s → {out!r} ({s.get('tokens_per_s')} tok/s)")
        except Exception as e:
            print(f"{BAD} test completion failed: {e}")
            failed = True

    if args.backend:
        import requests

        try:
            r = requests.get(args.backend.rstrip("/") + "/health", timeout=10).json()
            print(f"{OK} backend at {args.backend} is up (retrieval: {r['retrieval']})")
        except Exception as e:
            print(f"{BAD} backend at {args.backend} not reachable: {e}")
            failed = True

    print("\nAll good." if not failed else "\nFix the ✘ items above.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
