"""Pluggable LLM provider.

DocuFlow AI never requires an API key. When a provider is configured and
reachable, script/SEO/research quality improves; when it is not, the
deterministic engines take over. Nothing here is allowed to raise: every
failure returns None so callers can fall back cleanly.
"""
from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ..core.db import get_setting
from ..core.logging import get_logger

log = get_logger(__name__)

DEFAULT_TIMEOUT = 60.0


def provider_state() -> dict[str, Any]:
    provider = str(get_setting("llm_provider", "none") or "none").lower()
    return {
        "provider": provider,
        "model": get_setting("llm_model", ""),
        "base_url": get_setting("llm_base_url", ""),
        "enabled": provider in ("ollama", "openai", "openai-compatible", "lmstudio"),
    }


def _api_key() -> str | None:
    import os

    return os.getenv("DOCUFLOW_LLM_API_KEY") or os.getenv("OPENAI_API_KEY")


def chat(prompt: str, system: str | None = None, temperature: float = 0.7,
         max_tokens: int = 2048) -> str | None:
    """Single-shot completion. Returns text or None when unavailable."""
    state = provider_state()
    if not state["enabled"]:
        return None

    base = str(state["base_url"] or "").rstrip("/")
    if not base:
        return None
    url = f"{base}/chat/completions"

    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    headers = {"Content-Type": "application/json"}
    key = _api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"

    payload = {
        "model": state["model"] or "llama3.2",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    try:
        with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001 - optional feature, never fatal
        log.warning("LLM call failed (%s): %s", state["provider"], exc)
        return None


def extract_json(text: str | None) -> Any | None:
    """Pull the first JSON object/array out of an LLM answer."""
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    candidate = fenced.group(1) if fenced else text
    for pattern in (r"\{.*\}", r"\[.*\]"):
        match = re.search(pattern, candidate, re.S)
        if not match:
            continue
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
    return None


def health() -> dict[str, Any]:
    """Cheap reachability probe used by the Settings screen."""
    state = provider_state()
    if not state["enabled"]:
        return {**state, "reachable": False, "detail": "No LLM provider configured"}
    base = str(state["base_url"] or "").rstrip("/")
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{base}/models")
        return {**state, "reachable": resp.status_code < 500,
                "detail": f"HTTP {resp.status_code}"}
    except Exception as exc:  # noqa: BLE001
        return {**state, "reachable": False, "detail": str(exc)[:160]}
