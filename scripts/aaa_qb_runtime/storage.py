"""Stable request identity and provider-attempt execution identity."""

from __future__ import annotations

import hashlib
import json


def _digest(value: dict) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_request_identity(*, input_sha256: str, qids: list[str], prompt_version: str,
                           schema_version: str, knowledge_base_hash: str) -> dict:
    identity = {
        "input_sha256": input_sha256,
        "qids": list(qids),
        "prompt_version": prompt_version,
        "schema_version": schema_version,
        "knowledge_base_hash": knowledge_base_hash,
    }
    identity["request_identity_sha256"] = _digest(identity)
    return identity


def build_execution_identity(request_identity: dict, *, provider: str, model: str,
                             fallback_used: bool = False) -> dict:
    identity = {
        "request_identity_sha256": request_identity["request_identity_sha256"],
        "provider": provider,
        "model": model,
        "fallback_used": bool(fallback_used),
    }
    identity["execution_identity_sha256"] = _digest(identity)
    return identity


def request_identity_matches(stored: dict, expected: dict) -> bool:
    stored_request = stored.get("request_identity", stored)
    expected_request = expected.get("request_identity", expected)
    return bool(stored_request) and stored_request.get("request_identity_sha256") == expected_request.get(
        "request_identity_sha256"
    )
