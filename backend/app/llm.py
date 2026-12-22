"""Thin client for the local Ollama server. Inference stays on this machine."""
from __future__ import annotations

import httpx

from . import config


class LLMUnavailable(RuntimeError):
    """Ollama is not reachable or the model is not pulled."""


def _post(path: str, payload: dict, timeout: float) -> dict:
    try:
        r = httpx.post(f"{config.OLLAMA_URL}{path}", json=payload, timeout=timeout)
    except httpx.HTTPError as e:
        raise LLMUnavailable(f"Cannot reach Ollama at {config.OLLAMA_URL} ({type(e).__name__})") from e
    if r.status_code == 404:
        raise LLMUnavailable("Model not found in Ollama. Run: ollama pull " + payload.get("model", ""))
    if r.status_code >= 400:
        raise LLMUnavailable(f"Ollama error {r.status_code}: {r.text[:200]}")
    return r.json()


def embed(text: str, kind: str = "query") -> list[float]:
    """nomic-embed-text expects a task prefix."""
    prefix = "search_query: " if kind == "query" else "search_document: "
    data = _post("/api/embed", {"model": config.EMBED_MODEL, "input": prefix + text}, timeout=120)
    return data["embeddings"][0]


def chat(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0) -> dict:
    payload: dict = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": "30m",
        "think": False,  # reasoning traces make CPU replies far slower; tools do the thinking
        "options": {"temperature": temperature, "num_ctx": 4096},
    }
    if tools:
        payload["tools"] = tools
    return _post("/api/chat", payload, timeout=600)["message"]


def status() -> dict:
    """Used by /health. Never raises."""
    try:
        r = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=3)
        names = [m["name"] for m in r.json().get("models", [])]
    except Exception:  # noqa: BLE001
        return {"ollama": False, "llm_model": config.LLM_MODEL, "llm_ready": False, "embed_ready": False}

    def has(tag: str) -> bool:
        # "nomic-embed-text" matches "nomic-embed-text:latest"; "llama3.1:8b" must match exactly.
        return any(n == tag or (":" not in tag and n.split(":")[0] == tag) for n in names)

    return {"ollama": True, "llm_model": config.LLM_MODEL, "llm_ready": has(config.LLM_MODEL),
            "embed_ready": has(config.EMBED_MODEL)}
