"""Thin wrapper over any OpenAI-compatible endpoint.

Mac Studio: Ollama at http://localhost:11434/v1
GB10:       Ollama, vLLM or NVIDIA NIM — only LLM_BASE_URL / LLM_MODEL change.

Every call records latency and tokens/sec so the dashboard can show that the
model is running locally and how fast.
"""

from __future__ import annotations

import json
import re
import time

from openai import OpenAI

from .config import settings

_client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key, timeout=settings.llm_timeout_s)
_embed_client = OpenAI(base_url=settings.embed_base_url, api_key=settings.llm_api_key, timeout=60)

last_stats: dict = {}


class LLMUnavailable(RuntimeError):
    pass


def _strip_think(text: str) -> str:
    # Some reasoning models (e.g. Qwen3) emit <think>…</think>; hide it from users.
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def chat(messages: list[dict], json_mode: bool = False, temperature: float = 0.2, max_tokens: int = 900) -> str:
    kwargs = {"model": settings.llm_model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    if settings.llm_reasoning_effort:
        kwargs["reasoning_effort"] = settings.llm_reasoning_effort
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    t = time.perf_counter()
    try:
        resp = _client.chat.completions.create(**kwargs)
    except Exception as e:  # connection refused, model missing, timeout…
        raise LLMUnavailable(str(e)) from e
    dt = time.perf_counter() - t
    usage = getattr(resp, "usage", None)
    out_tokens = getattr(usage, "completion_tokens", None) or 0
    last_stats.update(
        {
            "model": settings.llm_model,
            "latency_s": round(dt, 2),
            "completion_tokens": out_tokens,
            "tokens_per_s": round(out_tokens / dt, 1) if out_tokens and dt else None,
            "at": time.strftime("%H:%M:%S"),
        }
    )
    return _strip_think(resp.choices[0].message.content)


def chat_json(messages: list[dict], **kw) -> dict:
    text = chat(messages, json_mode=True, **kw)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise


def embed(texts: list[str]) -> list[list[float]]:
    resp = _embed_client.embeddings.create(model=settings.embed_model, input=texts)
    return [d.embedding for d in resp.data]


def health() -> dict:
    try:
        models = [m.id for m in _client.models.list().data]
    except Exception as e:
        return {"reachable": False, "base_url": settings.llm_base_url, "error": str(e)[:200]}
    def present(name: str) -> bool:
        return any(m == name or m.split(":")[0] == name.split(":")[0] and name in m for m in models) or name in models
    return {
        "reachable": True,
        "base_url": settings.llm_base_url,
        "model": settings.llm_model,
        "model_available": settings.llm_model in models or present(settings.llm_model),
        "embed_model": settings.embed_model,
        "embed_model_available": any(m.startswith(settings.embed_model) for m in models),
        "models_on_server": models[:30],
    }
