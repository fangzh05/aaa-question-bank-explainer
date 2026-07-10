"""Stable request identity and provider-attempt execution identity."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path


def _digest(value: dict) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_request_identity(*, input_sha256: str, qids: list[str], prompt_version: str,
                           schema_version: str, knowledge_base_hash: str,
                           canonical_records_sha256: str = "") -> dict:
    identity = {
        "input_sha256": input_sha256,
        "qids": list(qids),
        "prompt_version": prompt_version,
        "schema_version": schema_version,
        "knowledge_base_hash": knowledge_base_hash,
        "canonical_records_sha256": canonical_records_sha256,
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


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    tmp.write_text(text, encoding=encoding)
    tmp.replace(path)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, records: list[dict]) -> None:
    atomic_write_text(
        path,
        "".join(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n" for record in records),
    )
