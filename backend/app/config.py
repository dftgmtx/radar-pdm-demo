"""All runtime settings come from environment variables / the repo's .env file.

Moving from the Mac Studio to the GB10 should only mean editing .env.
Never hard-code hosts, model names or paths anywhere else.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    data_dir: Path = REPO_ROOT / os.getenv("DATA_DIR", "data")

    # Any OpenAI-compatible server: Ollama (Mac), vLLM / NIM / Ollama (GB10).
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "ollama")
    llm_model: str = os.getenv("LLM_MODEL", "qwen3.5:35b")
    llm_timeout_s: float = _f("LLM_TIMEOUT_S", 180)
    # Sent as `reasoning_effort` when set. "none" turns off thinking on reasoning models in
    # Ollama (e.g. qwen3.5); leave empty for servers that don't accept the parameter.
    llm_reasoning_effort: str = os.getenv("LLM_REASONING_EFFORT", "")
    embed_base_url: str = os.getenv("EMBED_BASE_URL", os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"))
    embed_model: str = os.getenv("EMBED_MODEL", "nomic-embed-text")

    # Demo playback: how many simulated hours pass per real second.
    playback_hours_per_second: float = _f("PLAYBACK_HOURS_PER_SECOND", 0.5)
    playback_start_hours: float = _f("PLAYBACK_START_HOURS", 48)

    # Detection
    baseline_hours: float = _f("BASELINE_HOURS", 48)
    z_threshold: float = _f("Z_THRESHOLD", 6.0)
    sustain_samples: int = int(_f("SUSTAIN_SAMPLES", 6))

    # Assumed length of a deferral when the question doesn't say ("after the exercise").
    default_deferral_hours: float = _f("DEFAULT_DEFERRAL_HOURS", 72)


settings = Settings()
