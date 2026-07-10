"""Provider-facing result and error types."""

from __future__ import annotations

from dataclasses import dataclass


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
