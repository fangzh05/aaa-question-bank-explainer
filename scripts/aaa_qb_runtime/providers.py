"""Provider-facing result and error types."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass
class ProviderResult:
    provider: str
    text: str
    prompt: str
    used_context: str
    fallback_used: bool = False
    partial_file: str = ""
    identity: dict | None = None


class ProviderUnavailable(RuntimeError):
    pass


def call_deepseek_http(
    prompt: str,
    *,
    api_key: str,
    model: str,
    base_url: str,
    enable_thinking: bool,
    stream: bool,
    timeout: int,
    max_retries: int,
    temperature: float,
    reasoning_effort: str = "high",
    stream_reader: Callable | None = None,
    partial_file: Path | None = None,
    abort_file: Path | None = None,
) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "stream": stream,
    }
    if enable_thinking:
        payload["thinking"] = {"type": "enabled"}
        payload["reasoning_effort"] = reasoning_effort
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    last_error = None
    for _ in range(max_retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if stream:
                    if stream_reader is None:
                        raise RuntimeError("stream_reader is required for streaming requests")
                    return stream_reader(resp, partial_file, abort_file)
                body = json.loads(resp.read().decode("utf-8"))
                text = body["choices"][0]["message"]["content"]
                if partial_file:
                    partial_file.parent.mkdir(parents=True, exist_ok=True)
                    partial_file.write_text(text, encoding="utf-8")
                return text
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
            last_error = exc
    raise RuntimeError(f"DeepSeek request failed: {last_error}")


def call_openai_http(prompt: str, *, api_key: str, model: str, base_url: str, timeout: int) -> str:
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            text = body["choices"][0]["message"]["content"]
    except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"OpenAI request failed: {exc}") from exc
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("OpenAI returned empty explanation text")
    return text
