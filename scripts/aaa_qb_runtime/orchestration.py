"""Executable orchestration for the resumable AAA题库解析大师 pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Callable, Iterable

from aaa_qb_runtime import cli as runtime_cli
from aaa_qb_runtime import pipeline as runtime_pipeline
from aaa_qb_runtime import providers as runtime_providers
from aaa_qb_runtime import qa as runtime_qa
from aaa_qb_runtime import schemas as runtime_schemas
from aaa_qb_runtime import storage as runtime_storage
from aaa_qb_runtime.providers import ProviderResult, ProviderUnavailable

DEFAULT_DEEPSEEK_MODEL = "deepseek-v4-flash"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_TEMPERATURE = 0.2
DEFAULT_TIMEOUT = 120
DEFAULT_MAX_RETRIES = 3
DEFAULT_CONTEXT_CHARS = 5000
PROMPT_VERSION = "4.0.0"
SCHEMA_VERSION = "3"
THINKING_EFFORT = "high"
LOG_ROTATE_BYTES = 5 * 1024 * 1024
PROGRESS_FIELDS = [
    "status",
    "stage",
    "current_batch",
    "current_qid",
    "completed",
    "total",
    "failed_reason",
    "next_action",
    "last_message",
    "updated_at",
]
EXTRACTION_ISSUE_FIELDS = [
    "qid",
    "issue_type",
    "severity",
    "source_file",
    "source_page",
    "original_number",
    "message",
    "repair_status",
    "repair_note",
    "created_at",
]
VERIFIED_BATCH_FIELDS = [
    "batch_id",
    "range_start",
    "range_end",
    "question_count",
    "batch_file",
    "qa_report",
    "status",
    "verified_at",
]
LEDGER_FIELDS = [
    "qid",
    "original_number",
    "source_file",
    "source_page",
    "type",
    "stem",
    "options",
    "provided_answer",
    "final_answer",
    "group_id",
    "group_role",
    "shared_options_id",
    "evidence_status",
    "evidence_level",
    "explanation_status",
    "qa_flags",
    "duplicate_of",
    "created_at",
    "updated_at",
]
QUESTION_TYPES = {
    "A1",
    "A2",
    "A3/A4",
    "B1",
    "判断题",
    "填空题",
    "名词解释",
    "简答题",
    "病例分析",
    "问答题",
    "其他",
}
EVIDENCE_STATUSES = {
    "not_started",
    "retrieved",
    "missing",
    "conflict",
    "external_needed",
    "verified",
    "manual_review",
}
EVIDENCE_LEVELS = {"A", "B", "C", "D", "E"}
EXPLANATION_STATUSES = {
    "not_started",
    "drafted",
    "qa_passed",
    "needs_repair",
    "manual_review",
}
FIXED_PROMPT_PREFIX = runtime_pipeline.build_prompt_prefix(None)


class AbortRequested(RuntimeError):
    pass


def _logs_dir(project_root: Path) -> Path:
    path = project_root / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_runtime_dirs(project_root: Path) -> None:
    for rel in [
        "logs",
        "logs/archive",
        "outputs",
        "outputs/ledger",
        "outputs/manifest",
        "outputs/qa",
        "outputs/partial",
        "outputs/batches",
        "outputs/merged",
        "outputs/final",
        "outputs/archive",
        "outputs/archive/partial_failed",
        "outputs/archive/partial_passed",
        "outputs/archive/batches_replaced",
    ]:
        (project_root / rel).mkdir(parents=True, exist_ok=True)


def _atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    runtime_storage.atomic_write_text(path, text, encoding)


def rotate_log(log_path: Path, max_archived_logs: int = 10) -> None:
    if not log_path.exists() or log_path.stat().st_size <= LOG_ROTATE_BYTES:
        return
    archive_dir = log_path.parent / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    stem = log_path.stem
    suffix = log_path.suffix or ".log"
    existing = sorted(archive_dir.glob(f"{stem}.*{suffix}"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in existing[max_archived_logs - 1 :]:
        old.unlink(missing_ok=True)
    next_index = 1
    used = {p.name for p in archive_dir.glob(f"{stem}.*{suffix}")}
    while f"{stem}.{next_index:03d}{suffix}" in used:
        next_index += 1
    shutil.move(str(log_path), archive_dir / f"{stem}.{next_index:03d}{suffix}")


def _append_log(project_root: Path, name: str, message: str, max_archived_logs: int = 10) -> None:
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    log_path = _logs_dir(project_root) / name
    rotate_log(log_path, max_archived_logs)
    log_path.open("a", encoding="utf-8").write(f"\n## {stamp}\n{message.strip()}\n")


def _checkpoint_path(project_root: Path) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "logs" / "checkpoint.json"


def write_checkpoint(project_root: Path, **updates: str) -> None:
    path = _checkpoint_path(project_root)
    data = {
        "mode": "",
        "last_completed_batch": "",
        "last_completed_question_id": "",
        "current_partial_file": "",
        "current_active_partial_file": "",
        "next_question_id": "",
        "updated_at": "",
        "status": "running",
    }
    if path.exists():
        try:
            raw = path.read_text(encoding="utf-8").strip()
            if raw:
                data.update(json.loads(raw))
        except json.JSONDecodeError as exc:
            _append_log(project_root, "provider_log.md", f"checkpoint ignored because JSON is corrupt: {exc}")
    data.update(updates)
    if updates.get("current_partial_file") and not updates.get("current_active_partial_file"):
        data["current_active_partial_file"] = updates["current_partial_file"]
    if updates.get("current_active_partial_file") and not updates.get("current_partial_file"):
        data["current_partial_file"] = updates["current_active_partial_file"]
    data["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    append_checkpoint_history(project_root, data)


def append_checkpoint_history(project_root: Path, data: dict) -> None:
    ensure_runtime_dirs(project_root)
    history = project_root / "logs" / "checkpoint_history.jsonl"
    history.open("a", encoding="utf-8").write(json.dumps(data, ensure_ascii=False) + "\n")


def read_checkpoint(project_root: Path) -> dict:
    path = _checkpoint_path(project_root)
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def write_progress_state(project_root: Path | str, **updates) -> dict:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    path = project_root / "logs" / "progress.json"
    data = {
        "status": "running",
        "stage": "",
        "current_batch": "",
        "current_qid": "",
        "completed": 0,
        "total": 0,
        "failed_reason": "",
        "next_action": "",
        "last_message": "",
        "updated_at": "",
    }
    if path.exists():
        raw = path.read_text(encoding="utf-8").strip()
        if raw:
            try:
                data.update(json.loads(raw))
            except json.JSONDecodeError:
                data["failed_reason"] = "previous progress.json was corrupt and was ignored"
    for key, value in updates.items():
        if key in data:
            data[key] = value
    data["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _atomic_write_text(path, json.dumps({field: data[field] for field in PROGRESS_FIELDS}, ensure_ascii=False, indent=2))
    md = "\n".join(
        [
            "# Progress",
            "",
            f"- status: {data['status']}",
            f"- stage: {data['stage']}",
            f"- current_batch: {data['current_batch']}",
            f"- current_qid: {data['current_qid']}",
            f"- completed: {data['completed']}/{data['total']}",
            f"- failed_reason: {data['failed_reason']}",
            f"- next_action: {data['next_action']}",
            f"- last_message: {data['last_message']}",
            f"- updated_at: {data['updated_at']}",
            "",
        ]
    )
    _atomic_write_text(project_root / "logs" / "progress.md", md)
    return data


def load_config(project_root: Path) -> dict:
    """Load the minimal local config. Defaults keep web search off."""
    config = {"enable_web_search": False, "keep_partial_after_success": False}
    json_path = project_root / "question_bank_config.json"
    yaml_path = project_root / "question_bank_config.yaml"
    if json_path.exists():
        loaded = json.loads(json_path.read_text(encoding="utf-8"))
        config.update(loaded)
    elif yaml_path.exists():
        for line in yaml_path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(enable_web_search|keep_partial_after_success)\s*:\s*(true|false)\s*$", line, re.I)
            if m:
                config[m.group(1)] = m.group(2).lower() == "true"
    return config


def default_partial_file(project_root: Path, batch_id: str) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "partial" / f"{batch_id}.partial.md"


def default_done_file(project_root: Path, batch_id: str) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "batches" / f"{batch_id}.done.md"


def question_ledger_file(project_root: Path) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "ledger" / "question_ledger.jsonl"


def question_ledger_history_file(project_root: Path) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "ledger" / "question_ledger_history.jsonl"


def question_ledger_schema_file(project_root: Path) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "ledger" / "schema.json"


def extraction_issues_file(project_root: Path) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "qa" / "extraction_issues.jsonl"


def verified_manifest_file(project_root: Path) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "manifest" / "verified_batches.jsonl"


def batch_identity_file(project_root: Path, batch_id: str) -> Path:
    ensure_runtime_dirs(project_root)
    return project_root / "outputs" / "manifest" / f"{batch_id}.identity.json"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def knowledge_base_hash(project_root: Path) -> str:
    kb_dir = project_root / "knowledge_base"
    digest = hashlib.sha256()
    if not kb_dir.exists():
        return digest.hexdigest()
    for path in sorted(p for p in kb_dir.rglob("*") if p.is_file() and p.suffix.lower() in {".md", ".txt"}):
        digest.update(path.relative_to(kb_dir).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def build_batch_identity(
    project_root: Path | str,
    batch_text: str,
    qids: list[str],
    provider: str,
    model: str,
    fallback_used: bool = False,
    records: list[dict] | None = None,
) -> dict:
    project_root = Path(project_root)
    prompt_fields = (
        "qid", "type", "stem", "options", "provided_answer", "final_answer",
        "group_id", "group_role", "shared_options_id",
    )
    canonical_records = [
        {field: clean[field] for field in prompt_fields}
        for clean in (validate_ledger_record(record) for record in (records or []))
    ]
    canonical_records_sha256 = _sha256_text(json.dumps(
        canonical_records, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ))
    request_identity = runtime_storage.build_request_identity(
        input_sha256=_sha256_text(batch_text),
        qids=qids,
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        knowledge_base_hash=knowledge_base_hash(project_root),
        canonical_records_sha256=canonical_records_sha256,
    )
    execution_identity = runtime_storage.build_execution_identity(
        request_identity, provider=provider, model=model, fallback_used=fallback_used
    )
    return {"request_identity": request_identity, "execution_identity": execution_identity}


def read_batch_identity(project_root: Path | str, batch_id: str) -> dict:
    path = batch_identity_file(Path(project_root), batch_id)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def batch_identity_matches(project_root: Path | str, batch_id: str, expected: dict) -> bool:
    stored = read_batch_identity(project_root, batch_id)
    return runtime_storage.request_identity_matches(stored, expected)


def validate_ledger_record(record: dict) -> dict:
    return runtime_schemas.validate_ledger_record(record)


def write_question_ledger(project_root: Path | str, records: list[dict]) -> Path:
    project_root = Path(project_root)
    seen: set[str] = set()
    clean_records: list[dict] = []
    for record in records:
        clean = validate_ledger_record(record)
        if clean["qid"] in seen:
            raise ValueError(f"duplicate qid in ledger: {clean['qid']}")
        seen.add(clean["qid"])
        clean_records.append(clean)
    path = question_ledger_file(project_root)
    runtime_storage.write_jsonl(path, clean_records)
    schema_path = question_ledger_schema_file(project_root)
    previous = {}
    if schema_path.exists():
        try:
            previous = json.loads(schema_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}
    metadata = {
        "schema_version": runtime_schemas.LEDGER_SCHEMA_VERSION,
        "migration_version": previous.get("migration_version"),
        "migration_history": previous.get("migration_history", []),
    }
    _atomic_write_text(schema_path, json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_question_ledger(project_root: Path | str) -> list[dict]:
    project_root = Path(project_root)
    path = question_ledger_file(project_root)
    if not path.exists():
        return []
    raw_records = runtime_storage.read_jsonl(path)
    records: list[dict] = []
    migrated_rows: list[tuple[dict, dict, list[str]]] = []
    for raw in raw_records:
        migrated, changes = runtime_schemas.migrate_ledger_record(raw)
        records.append(migrated)
        if changes:
            migrated_rows.append((raw, migrated, changes))
    qids = [record.get("qid") for record in records]
    if len(qids) != len(set(qids)):
        raise ValueError("duplicate qid in ledger file")
    clean = [validate_ledger_record(record) for record in records]
    if migrated_rows:
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        for before, after, changes in migrated_rows:
            append_question_ledger_history(
                project_root, after.get("qid", ""), before, after,
                reason=runtime_schemas.LEDGER_MIGRATION_VERSION,
                source_lookup=",".join(changes),
            )
        write_question_ledger(project_root, clean)
        schema_path = question_ledger_schema_file(project_root)
        metadata = json.loads(schema_path.read_text(encoding="utf-8"))
        history = metadata.get("migration_history", [])
        history.append({"version": runtime_schemas.LEDGER_MIGRATION_VERSION, "migrated_at": stamp,
                        "record_count": len(migrated_rows)})
        metadata.update({"migration_version": runtime_schemas.LEDGER_MIGRATION_VERSION,
                         "migration_history": history})
        _atomic_write_text(schema_path, json.dumps(metadata, ensure_ascii=False, indent=2))
    return clean


def detect_extraction_issues(records: list[dict]) -> list[dict]:
    issues: list[dict] = []
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    noise = re.compile(r"版权所有|examda|考试大|学习目标|内容精要|资料来源|<!--\s*page\s*-->|第三部分")
    unclear = re.compile(r"【OCR不清】|�|□|\?\?")
    marker_inside_stem = re.compile(r"\n\s*\d{1,5}[\.、\)]\s+")

    def add(record: dict, issue_type: str, severity: str, message: str) -> None:
        issues.append(
            {
                "qid": record.get("qid", ""),
                "issue_type": issue_type,
                "severity": severity,
                "source_file": record.get("source_file"),
                "source_page": record.get("source_page"),
                "original_number": record.get("original_number"),
                "message": message,
                "repair_status": "not_started",
                "repair_note": "",
                "created_at": now,
            }
        )

    seen_group_positions: dict[str, list[int]] = {}
    group_shared_ids: dict[str, set[str]] = {}
    for index, raw in enumerate(records):
        migrated, _ = runtime_schemas.migrate_ledger_record(raw)
        record = validate_ledger_record(migrated)
        key = runtime_pipeline.atomic_group_key(record)
        if not key.startswith("qid:"):
            seen_group_positions.setdefault(key, []).append(index)
        if record.get("group_id") and record.get("shared_options_id"):
            group_shared_ids.setdefault(record["group_id"], set()).add(record["shared_options_id"])

    broken_groups = {
        key for key, positions in seen_group_positions.items()
        if positions != list(range(min(positions), max(positions) + 1))
    }
    conflicting_groups = {key for key, values in group_shared_ids.items() if len(values) > 1}

    for raw in records:
        record = validate_ledger_record(raw)
        stem = record["stem"]
        options = record["options"]
        combined = stem + "\n" + "\n".join(str(v) for v in options.values())
        if record["type"] in {"A1", "A2", "A3/A4", "B1"}:
            if not options:
                add(record, "missing_options", "error", "choice question has no parsed options")
            elif record["type"] == "B1" and len(options) < 5:
                add(record, "b_type_shared_options_missing", "error", "B1 question should carry shared A-E options")
            elif set(options) - set("ABCDE"):
                add(record, "option_label_abnormal", "error", "option labels are outside A-E")
            elif len(options) not in {4, 5}:
                add(record, "option_count_abnormal", "warn", "choice question option count is not 4 or 5")
        if record["type"] in {"A3/A4", "B1"} and not (record.get("group_id") or record.get("shared_options_id")):
            add(record, "missing_group_id", "error", f"{record['type']} question has no group identifier")
        group_key = runtime_pipeline.atomic_group_key(record)
        if group_key in broken_groups:
            add(record, "non_contiguous_group", "error", f"group {group_key} is not contiguous in ledger")
        if record.get("group_id") in conflicting_groups:
            add(record, "conflicting_group_identifiers", "error",
                "group_id takes precedence, but members disagree on shared_options_id")
        answer = record.get("final_answer") or record.get("provided_answer") or ""
        answer_letter = re.match(r"\s*([A-E])", answer)
        if answer_letter and options and answer_letter.group(1) not in options:
            add(record, "answer_option_mismatch", "error", "answer letter does not exist in parsed options")
        if len(stem.strip()) < 6:
            add(record, "stem_too_short", "warn", "stem is suspiciously short")
        if len(stem) > 800:
            add(record, "stem_too_long", "warn", "stem is suspiciously long")
        if unclear.search(combined):
            add(record, "ocr_unclear", "manual_review", "OCR unclear marker or replacement glyph found")
        if noise.search(combined):
            add(record, "source_noise_mixed_in", "warn", "page header, learning objective, or source noise may be mixed in")
        if marker_inside_stem.search(stem):
            add(record, "possible_stem_option_mix", "error", "stem contains another question marker")
    return issues


def validate_extraction_issue(issue: dict) -> dict:
    missing = [field for field in EXTRACTION_ISSUE_FIELDS if field not in issue]
    if missing:
        raise ValueError(f"extraction issue missing fields: {', '.join(missing)}")
    if not isinstance(issue["qid"], str) or not issue["qid"]:
        raise ValueError("extraction issue qid must be a non-empty string")
    if issue["severity"] not in {"warn", "error", "manual_review"}:
        raise ValueError("extraction issue severity must be warn, error, or manual_review")
    return {field: issue[field] for field in EXTRACTION_ISSUE_FIELDS}


def write_extraction_issues(project_root: Path | str, issues: list[dict]) -> Path:
    project_root = Path(project_root)
    path = extraction_issues_file(project_root)
    clean = [validate_extraction_issue(issue) for issue in issues]
    runtime_storage.write_jsonl(path, clean)
    return path


def append_question_ledger_history(
    project_root: Path | str,
    qid: str,
    before: dict | None,
    after: dict | None,
    reason: str,
    source_lookup: str = "",
) -> Path:
    project_root = Path(project_root)
    path = question_ledger_history_file(project_root)
    record = {
        "qid": qid,
        "reason": reason,
        "source_lookup": source_lookup,
        "before": before,
        "after": after,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    path.open("a", encoding="utf-8").write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    return path


def validate_verified_batch_record(record: dict) -> dict:
    missing = [field for field in VERIFIED_BATCH_FIELDS if field not in record]
    if missing:
        raise ValueError(f"verified manifest record missing fields: {', '.join(missing)}")
    if record["status"] != "qa_passed":
        raise ValueError("verified manifest status must be qa_passed")
    if not isinstance(record["batch_id"], str) or not record["batch_id"]:
        raise ValueError("verified manifest batch_id must be a non-empty string")
    if not isinstance(record["question_count"], int) or record["question_count"] <= 0:
        raise ValueError("verified manifest question_count must be a positive integer")
    if not isinstance(record["batch_file"], str) or not record["batch_file"]:
        raise ValueError("verified manifest batch_file must be a non-empty string")
    return {field: record[field] for field in VERIFIED_BATCH_FIELDS}


def write_verified_manifest(project_root: Path | str, records: list[dict]) -> Path:
    project_root = Path(project_root)
    seen: set[str] = set()
    clean_records: list[dict] = []
    for record in records:
        clean = validate_verified_batch_record(record)
        if clean["batch_id"] in seen:
            raise ValueError(f"duplicate batch_id in verified manifest: {clean['batch_id']}")
        seen.add(clean["batch_id"])
        clean_records.append(clean)
    path = verified_manifest_file(project_root)
    runtime_storage.write_jsonl(path, clean_records)
    return path


def read_verified_manifest(project_root: Path | str) -> list[dict]:
    path = verified_manifest_file(Path(project_root))
    if not path.exists():
        return []
    records = runtime_storage.read_jsonl(path)
    return [validate_verified_batch_record(record) for record in records]


def verified_batch_files_for_merge(project_root: Path | str) -> list[Path]:
    project_root = Path(project_root)
    records = read_verified_manifest(project_root)
    if not records:
        raise ValueError("verified manifest is required for merge")
    files: list[Path] = []
    for record in records:
        path = Path(record["batch_file"])
        if not path.is_absolute():
            path = project_root / path
        if path.suffix != ".md" or not path.name.endswith(".done.md"):
            raise ValueError(f"verified batch file must be a .done.md file: {path}")
        if not path.exists():
            raise FileNotFoundError(path)
        files.append(path)
    return files


def merge_verified_batches(project_root: Path | str, output_file: Path | str | None = None) -> Path:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    files = verified_batch_files_for_merge(project_root)
    text = "\n\n".join(path.read_text(encoding="utf-8").rstrip() for path in files) + "\n"
    output = Path(output_file) if output_file else project_root / "outputs" / "merged" / "verified_merged.md"
    if not output.is_absolute():
        output = project_root / output
    _atomic_write_text(output, text, encoding="utf-8")
    return output


def run_final_qa(project_root: Path | str, final_text: str, expected_qids: list[str] | None = None) -> dict:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    blocks = _question_blocks(final_text)
    heading_ids = [qid for qid, _ in blocks]
    issues: list[dict] = []

    def add(issue_type: str, message: str, severity: str = "error") -> None:
        issues.append({"issue_type": issue_type, "severity": severity, "message": message})

    if not final_text.strip():
        add("empty_final_output", "final output is empty")
    if not blocks:
        add("no_question_blocks", "final output contains no `## QID` question blocks")
    duplicates = sorted({qid for qid in heading_ids if heading_ids.count(qid) > 1})
    if duplicates:
        add("duplicate_question_heading", "duplicated headings: " + ", ".join(duplicates))
    memory_count = sum(block.count("【一句话记忆】") for _, block in blocks)
    answer_count = 0
    for qid, block in blocks:
        answers = re.findall(r"(?m)^答案[:：]\s*([^\n]+)$", block)
        answer_count += len(answers)
    for pattern in [
        "属于干扰项",
        "需核对其适用条件",
        "本题其他选项要么",
        "不能同时解释题干关键词",
        "缺少对应的特异性线索",
        "examda",
        "考试大",
        "版权所有",
    ]:
        if pattern in final_text:
            add("template_or_source_residue", f"found residue: {pattern}")
    if re.search(r"(?m)^---\s*\n\s*---\s*$", final_text):
        add("repeated_separator", "repeated horizontal separators found")
    ledger_records = read_question_ledger(project_root)
    ledger_by_qid = {record["qid"]: record for record in ledger_records}
    if expected_qids is None:
        expected_qids = [record["qid"] for record in ledger_records]
    missing = [qid for qid in expected_qids if qid not in heading_ids]
    extra = [qid for qid in heading_ids if qid not in expected_qids] if expected_qids else []
    for qid in missing:
        add("missing_expected_qid", f"missing expected qid: {qid}")
    for qid in extra:
        add("unexpected_qid", f"unexpected qid: {qid}")
    if expected_qids and heading_ids != expected_qids:
        add("qid_order_or_range_mismatch", "actual QID sequence does not exactly match the ledger")

    for qid, block in blocks:
        record = ledger_by_qid.get(qid)
        issues.extend(runtime_qa.validate_question_block(qid, block, record))

    manifest = read_verified_manifest(project_root)
    if manifest:
        manifest_count = sum(record["question_count"] for record in manifest)
        if manifest_count != len(blocks):
            add("manifest_question_count_mismatch", f"manifest={manifest_count} actual={len(blocks)}")
        for record in manifest:
            qa_path = Path(record["qa_report"])
            if not qa_path.is_absolute():
                qa_path = project_root / qa_path
            if not qa_path.exists():
                add("missing_batch_qa_report", f"missing QA report for {record['batch_id']}")
                continue
            try:
                batch_report = json.loads(qa_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                add("invalid_batch_qa_report", f"invalid QA report for {record['batch_id']}")
                continue
            if batch_report.get("status") != "pass":
                add("batch_qa_not_passed", f"batch QA is not pass for {record['batch_id']}")

    report = {
        "status": "pass" if not issues else "fail",
        "question_headings": len(blocks),
        "answer_markers": answer_count,
        "memory_sentences": memory_count,
        "issues": issues,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _atomic_write_text(
        project_root / "outputs" / "qa" / "final_qa.json",
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def done_batch_files_for_merge(project_root: Path | str) -> list[Path]:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    return sorted((project_root / "outputs" / "batches").glob("*.done.md"))


def _batch_id_from_name(path: Path) -> str:
    name = path.name
    for suffix in (".partial.md", ".done.md"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return path.stem


def _archive_name(path: Path, reason: str = "") -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safe_reason = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+", "_", reason).strip("_")
    if safe_reason:
        return f"{path.stem}.{safe_reason}.{stamp}{path.suffix}"
    return f"{path.stem}.{stamp}{path.suffix}"


def archive_file(path: Path, archive_dir: Path, reason: str = "") -> Path:
    archive_dir.mkdir(parents=True, exist_ok=True)
    target = archive_dir / _archive_name(path, reason)
    counter = 1
    while target.exists():
        target = archive_dir / f"{target.stem}.{counter}{target.suffix}"
        counter += 1
    shutil.move(str(path), target)
    return target


def enforce_retention(directory: Path, keep: int) -> None:
    if keep < 0 or not directory.exists():
        return
    files = sorted((p for p in directory.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[keep:]:
        old.unlink(missing_ok=True)


def _best_partial(paths: list[Path]) -> Path:
    return sorted(paths, key=lambda p: (p.stat().st_size, p.stat().st_mtime), reverse=True)[0]


def cleanup_runtime_files(
    project_root: Path | str,
    keep_partial_after_success: bool = False,
    max_failed_partials: int = 5,
    max_replaced_batches: int = 3,
    max_archived_logs: int = 10,
    resume_all: bool = False,
) -> None:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    partial_dir = project_root / "outputs" / "partial"
    done_dir = project_root / "outputs" / "batches"
    partial_failed = project_root / "outputs" / "archive" / "partial_failed"
    partial_passed = project_root / "outputs" / "archive" / "partial_passed"
    batches_replaced = project_root / "outputs" / "archive" / "batches_replaced"

    for log_path in (project_root / "logs").glob("*.md"):
        rotate_log(log_path, max_archived_logs)

    partials_by_batch: dict[str, list[Path]] = {}
    for partial in sorted(partial_dir.glob("*.partial.md")):
        batch_id = _batch_id_from_name(partial)
        done = done_dir / f"{batch_id}.done.md"
        if done.exists():
            if keep_partial_after_success:
                archive_file(partial, partial_passed, "qa_passed")
            else:
                partial.unlink(missing_ok=True)
            continue
        partials_by_batch.setdefault(batch_id, []).append(partial)

    for batch_id, paths in partials_by_batch.items():
        if len(paths) <= 1:
            continue
        keep = _best_partial(paths)
        for path in paths:
            if path != keep:
                archive_file(path, partial_failed, "duplicate_partial")

    checkpoint = read_checkpoint(project_root)
    active = checkpoint.get("current_active_partial_file") or checkpoint.get("current_partial_file") or ""
    active_path = Path(active) if active else None
    if active_path and not active_path.is_absolute():
        active_path = project_root / active_path
    remaining_partials = sorted(partial_dir.glob("*.partial.md"))
    if active_path and not active_path.exists():
        completed = sorted(done_dir.glob("*.done.md"))
        last_completed = _batch_id_from_name(completed[-1]) if completed else ""
        write_checkpoint(
            project_root,
            last_completed_batch=last_completed,
            current_partial_file="",
            current_active_partial_file="",
            next_question_id="",
            status="running",
        )
    elif not resume_all and len({_batch_id_from_name(p) for p in remaining_partials}) > 1:
        preferred = active_path if active_path and active_path.exists() else _best_partial(remaining_partials)
        for partial in remaining_partials:
            if partial != preferred:
                archive_file(partial, partial_failed, "orphan_partial")

    enforce_retention(partial_failed, max_failed_partials)
    enforce_retention(batches_replaced, max_replaced_batches)
    enforce_retention(project_root / "logs" / "archive", max_archived_logs)


def _question_blocks(text: str) -> list[tuple[str, str]]:
    matches = list(re.finditer(r"(?m)^##\s+([A-Za-z][A-Za-z0-9_-]*-\d+|[A-Za-z]+-\d+)\s*$", text))
    blocks: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        blocks.append((match.group(1), text[match.start() : end].strip()))
    return blocks


def run_batch_qa(
    project_root: Path | str,
    batch_id: str,
    text: str,
    expected_records: list[dict] | None = None,
) -> dict:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    records = [validate_ledger_record(record) for record in (expected_records or [])]
    expected_qids = [record["qid"] for record in records]
    expected_by_qid = {record["qid"]: record for record in records}
    blocks = _question_blocks(text)
    actual_qids = [qid for qid, _ in blocks]
    issues: list[dict] = []

    def add(issue_type: str, message: str) -> None:
        issues.append({"issue_type": issue_type, "severity": "error", "message": message})

    if not text.strip():
        add("empty_output", "batch output is empty")
    if not blocks:
        add("missing_question_blocks", "no `## QID` question blocks found")
    if len(actual_qids) != len(set(actual_qids)):
        add("duplicate_qid", "batch output contains duplicate QID headings")
    if expected_qids and actual_qids != expected_qids:
        add("qid_mismatch", f"expected={expected_qids} actual={actual_qids}")

    for qid, block in blocks:
        record = expected_by_qid.get(qid)
        issues.extend(runtime_qa.validate_question_block(qid, block, record))

    for residue in ["我将继续处理下一批", "属于干扰项", "需核对其适用条件", "examda", "考试大", "版权所有"]:
        if residue in text:
            add("template_or_source_residue", f"found residue: {residue}")

    report = {
        "status": "pass" if not issues else "fail",
        "batch_id": batch_id,
        "expected_qids": expected_qids,
        "actual_qids": actual_qids,
        "question_count": len(blocks),
        "issues": issues,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _atomic_write_text(
        project_root / "outputs" / "qa" / f"{batch_id}.json",
        json.dumps(report, ensure_ascii=False, indent=2),
    )
    return report


def finalize_successful_batch(
    project_root: Path | str,
    batch_id: str,
    text: str,
    partial_file: Path | str | None = None,
    keep_partial_after_success: bool = False,
    max_replaced_batches: int = 3,
    expected_records: list[dict] | None = None,
    identity: dict | None = None,
) -> Path:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    qa_report = run_batch_qa(project_root, batch_id, text, expected_records=expected_records)
    if qa_report["status"] != "pass":
        write_checkpoint(project_root, status="needs_repair", current_partial_file=str(partial_file or ""))
        raise ValueError(f"batch QA failed for {batch_id}: {qa_report['issues']}")
    done = default_done_file(project_root, batch_id)
    if done.exists():
        archive_file(done, project_root / "outputs" / "archive" / "batches_replaced", "rerun_replaced")
    _atomic_write_text(done, text, encoding="utf-8")
    if identity:
        _atomic_write_text(
            batch_identity_file(project_root, batch_id),
            json.dumps(identity, ensure_ascii=False, indent=2),
        )
    if partial_file:
        partial = Path(partial_file)
        if partial.exists():
            if keep_partial_after_success:
                archive_file(partial, project_root / "outputs" / "archive" / "partial_passed", "qa_passed")
            else:
                partial.unlink(missing_ok=True)
    enforce_retention(project_root / "outputs" / "archive" / "batches_replaced", max_replaced_batches)
    write_checkpoint(
        project_root,
        last_completed_batch=batch_id,
        current_partial_file="",
        current_active_partial_file="",
        status="completed",
    )
    return done


def check_abort(abort_file: Path | None) -> None:
    if abort_file and abort_file.exists():
        raise AbortRequested(f"abort file exists: {abort_file}")


def choose_provider(env: dict | None = None) -> str:
    env = os.environ if env is None else env
    provider = "deepseek" if env.get("DEEPSEEK_API_KEY") else "gpt"
    print(f"Using provider: {provider}")
    return provider


def extract_keywords(text: str, limit: int = 30) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9_+\-/]{1,}|[\u4e00-\u9fff]{2,}", text)
    stop = {"答案", "解析", "原题", "下列", "关于", "正确", "不正确", "错误", "的是"}
    seen: dict[str, int] = {}
    for token in tokens:
        if token in stop or len(token) > 24:
            continue
        candidates = [token]
        if re.fullmatch(r"[\u4e00-\u9fff]+", token) and len(token) > 4:
            # ponytail: cheap Chinese segmentation; enough for textbook snippet lookup.
            candidates.extend(token[i : i + n] for n in (2, 3, 4) for i in range(0, len(token) - n + 1))
        for candidate in candidates:
            if candidate not in stop:
                seen[candidate] = seen.get(candidate, 0) + 1
    return [k for k, _ in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]


def _chunks(text: str, size: int = 900) -> Iterable[str]:
    for i in range(0, len(text), size):
        chunk = text[i : i + size].strip()
        if chunk:
            yield chunk


def retrieve_knowledge_context(
    batch_text: str,
    project_root: Path,
    limit_chars: int = DEFAULT_CONTEXT_CHARS,
) -> str:
    kb_dir = project_root / "knowledge_base"
    if not kb_dir.exists():
        context = "未检索到额外参考资料"
        _append_log(project_root, "retrieval_log.md", context)
        return context

    keywords = extract_keywords(batch_text)
    scored: list[tuple[int, str, str]] = []
    for file in sorted(kb_dir.rglob("*")):
        if file.suffix.lower() not in {".txt", ".md"}:
            continue
        text = file.read_text(encoding="utf-8", errors="ignore")
        for chunk in _chunks(text):
            score = sum(chunk.count(k) for k in keywords)
            if score:
                scored.append((score, file.relative_to(project_root).as_posix(), chunk))

    if not scored:
        context = "未检索到额外参考资料"
        _append_log(project_root, "retrieval_log.md", f"keywords: {', '.join(keywords)}\n{context}")
        return context

    out: list[str] = []
    used = 0
    for score, source, chunk in sorted(scored, key=lambda item: (-item[0], item[1])):
        snippet = f"来源：{source}\n{chunk}"
        if used + len(snippet) > limit_chars:
            break
        out.append(snippet)
        used += len(snippet)

    context = "\n\n---\n\n".join(out) or "未检索到额外参考资料"
    _append_log(
        project_root,
        "retrieval_log.md",
        f"keywords: {', '.join(keywords)}\nselected:\n"
        + "\n".join(line.splitlines()[0] for line in out),
    )
    return context


def build_prompt(
    batch_text: str,
    retrieved_context: str,
    batch_range: str = "",
    records: list[dict] | None = None,
) -> str:
    return runtime_pipeline.build_prompt_prefix(records) + "\n" + build_dynamic_payload(
        batch_text, retrieved_context, batch_range
    )


def build_dynamic_payload(batch_text: str, retrieved_context: str, batch_range: str = "") -> str:
    return f"""---DYNAMIC_BATCH_PAYLOAD_START---

【本批题目范围】
{batch_range or "未指定"}

【参考资料】
{retrieved_context}

【原题与原答案】
{batch_text}

【本批输出要求】
只输出本批题目的解析正文。不要重述系统规则。不要输出未请求的项目说明。
请优先依据参考资料和原题答案进行解析。
如果参考资料不足，再根据医学知识推理。
如果存在不确定或冲突，标注“需人工核验”。

---DYNAMIC_BATCH_PAYLOAD_END---
"""


def should_web_search(config: dict, retrieved_context: str, provider_uncertain: bool, batch_text: str) -> bool:
    if not config.get("enable_web_search", False):
        return False
    if retrieved_context == "未检索到额外参考资料" or provider_uncertain:
        return True
    volatile = "指南|药物|用法|剂量|诊疗标准|诊断标准|治疗标准|最新|更新|禁忌证|适应证"
    return re.search(volatile, batch_text) is not None


def should_enable_thinking(batch_text: str, retrieved_context: str) -> bool:
    if retrieved_context == "未检索到额外参考资料":
        return True
    risky = "拿不准|不确定|待核验|需人工核验|冲突|指南|药物|用法|剂量|诊疗标准|诊断标准|治疗标准|最新|更新"
    return re.search(risky, batch_text) is not None


def choose_batch_size(
    exam_mode: bool,
    high_risk: bool,
    previous_output_tokens: int = 0,
    previous_batch_failed_qa: bool = False,
    strict_reference_mode: bool = False,
) -> int:
    if high_risk:
        return 20
    if previous_batch_failed_qa:
        return 50
    if previous_output_tokens > 90_000:
        return 60
    if strict_reference_mode:
        return 50
    return 100 if exam_mode else 50


def split_micro_batches(batch_text: str, micro_batch_size: int = 10) -> list[str]:
    if micro_batch_size <= 0:
        return [batch_text]
    lines = batch_text.splitlines()
    questions: list[list[str]] = []
    current: list[str] = []
    heading = re.compile(r"^##\s+(?:[A-Za-z][A-Za-z0-9_-]*-\d+|[A-Za-z]+-\d+)\s*$")
    for line in lines:
        if heading.match(line) and current:
            questions.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        questions.append(current)
    if len(questions) <= 1:
        return [batch_text]

    batches: list[str] = []
    for start in range(0, len(questions), micro_batch_size):
        group = questions[start : start + micro_batch_size]
        batches.append("\n".join("\n".join(q).strip() for q in group if q).strip())
    return [b for b in batches if b]


def log_web_reference_decision(project_root: Path, allowed: bool, reason: str) -> None:
    _append_log(project_root, "web_reference_log.md", f"allowed: {allowed}\nreason: {reason}")


def emit_progress(
    project_root: Path,
    provider: str,
    model: str,
    question_range: str,
    completed: int,
    total: int,
    output_file: str,
    status: str = "running",
) -> str:
    line = (
        f"[{status}] provider={provider} model={model} "
        f"range={question_range} progress={completed}/{total} file={output_file}"
    )
    print(line, flush=True)
    write_progress_state(
        project_root,
        status=status,
        stage="generate_explanations",
        current_batch=question_range,
        completed=completed,
        total=total,
        next_action="continue" if status not in {"done", "failed", "interrupted"} else "",
        last_message=line,
    )
    return line


def build_deepseek_payload(
    prompt: str,
    model: str,
    enable_thinking: bool = False,
    stream: bool = True,
) -> dict:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": DEFAULT_TEMPERATURE,
        "stream": stream,
    }
    if enable_thinking:
        payload["thinking"] = {"type": "enabled"}
        payload["reasoning_effort"] = THINKING_EFFORT
    return payload


def _read_streaming_response(resp, partial_file: Path | None, abort_file: Path | None) -> str:
    text_parts: list[str] = []
    handle = None
    if partial_file:
        partial_file.parent.mkdir(parents=True, exist_ok=True)
        handle = partial_file.open("a", encoding="utf-8")
    try:
        for raw_line in resp:
            check_abort(abort_file)
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            body = json.loads(data)
            delta = body.get("choices", [{}])[0].get("delta", {})
            chunk = delta.get("content", "")
            if not chunk:
                continue
            print(chunk, end="", flush=True)
            text_parts.append(chunk)
            if handle:
                handle.write(chunk)
                handle.flush()
    finally:
        if handle:
            handle.close()
    return "".join(text_parts)


def _call_deepseek(
    prompt: str,
    env: dict | None = None,
    enable_thinking: bool = False,
    stream: bool = True,
    partial_file: Path | None = None,
    abort_file: Path | None = None,
) -> str:
    env = os.environ if env is None else env
    return runtime_providers.call_deepseek_http(
        prompt, api_key=env["DEEPSEEK_API_KEY"], model=env.get("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL),
        base_url=DEEPSEEK_BASE_URL, enable_thinking=enable_thinking, stream=stream,
        timeout=DEFAULT_TIMEOUT, max_retries=DEFAULT_MAX_RETRIES, temperature=DEFAULT_TEMPERATURE,
        reasoning_effort=THINKING_EFFORT,
        stream_reader=_read_streaming_response, partial_file=partial_file, abort_file=abort_file,
    )


def _call_openai(prompt: str, env: dict | None = None, partial_file: Path | None = None) -> str:
    env = os.environ if env is None else env
    api_key = env.get("OPENAI_API_KEY")
    if not api_key:
        raise ProviderUnavailable(
            "No GPT provider is configured. Inject gpt_client, set OPENAI_API_KEY, "
            "or run generation through a Codex host that supplies a client."
        )
    model = env.get("OPENAI_MODEL", "gpt-5-mini")
    base_url = env.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    text = runtime_providers.call_openai_http(
        prompt, api_key=api_key, model=model, base_url=base_url, timeout=DEFAULT_TIMEOUT
    )
    if partial_file:
        _atomic_write_text(partial_file, text)
    return text


def generate_batch_explanation(
    batch_text: str,
    project_root: Path | str = ".",
    env: dict | None = None,
    deepseek_client: Callable[[str], str] | None = None,
    gpt_client: Callable[[str], str] | None = None,
    stream: bool = True,
    batch_id: str = "batch",
    abort_file: Path | str | None = None,
    question_range: str | None = None,
    completed: int = 0,
    total: int = 1,
    emit_progress_line: bool = True,
    expected_records: list[dict] | None = None,
) -> ProviderResult:
    project_root = Path(project_root)
    env = os.environ if env is None else env
    ensure_runtime_dirs(project_root)
    retrieved = retrieve_knowledge_context(batch_text, project_root)
    progress_range = question_range or batch_id
    prompt = build_prompt(batch_text, retrieved, progress_range, records=expected_records)
    provider = choose_provider(env)
    enable_thinking = should_enable_thinking(batch_text, retrieved)
    qids = re.findall(r"(?m)^##\s+([A-Za-z][A-Za-z0-9_-]*-\d+|[A-Za-z]+-\d+)\s*$", batch_text)
    provider_model = (
        env.get("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL)
        if provider == "deepseek"
        else ("injected-gpt-client" if gpt_client else env.get("OPENAI_MODEL", "gpt-5-mini"))
    )
    identity = build_batch_identity(project_root, batch_text, qids, provider, provider_model,
                                    records=expected_records)
    partial_file = project_root / "outputs" / "partial" / f"{batch_id}.{provider}.attempt01.partial.md"
    if partial_file.exists():
        archive_file(partial_file, project_root / "outputs" / "archive" / "partial_failed", "previous_attempt")
    abort_path = Path(abort_file) if abort_file else project_root / "logs" / "abort.flag"
    write_checkpoint(project_root, current_partial_file=str(partial_file), mode="choice_exam", status="running")
    if emit_progress_line:
        emit_progress(project_root, provider, provider_model, progress_range, completed, total, str(partial_file), "start")

    if provider == "deepseek":
        try:
            text = (
                deepseek_client(prompt)
                if deepseek_client
                else _call_deepseek(prompt, env, enable_thinking, stream, partial_file, abort_path)
            )
            if enable_thinking:
                _append_log(project_root, "provider_log.md", "DeepSeek thinking enabled: reasoning_effort=high")
            if emit_progress_line:
                emit_progress(project_root, "deepseek", provider_model, progress_range, min(completed + 1, total), total, str(partial_file), "done")
            return ProviderResult("deepseek", text, prompt, retrieved, partial_file=str(partial_file), identity=identity)
        except (AbortRequested, KeyboardInterrupt) as exc:
            _append_log(project_root, "provider_log.md", f"Generation interrupted: {exc}")
            write_checkpoint(project_root, current_partial_file=str(partial_file), status="interrupted")
            raise
        except Exception as exc:  # Keep fallback explicit; never silently swallow.
            _append_log(project_root, "provider_log.md", f"DeepSeek error: {exc}")
            print("DeepSeek failed, fallback to GPT.")

    gpt_attempt = 2 if provider == "deepseek" else 1
    gpt_partial = project_root / "outputs" / "partial" / f"{batch_id}.gpt.attempt{gpt_attempt:02d}.partial.md"
    if gpt_partial != partial_file and gpt_partial.exists():
        archive_file(gpt_partial, project_root / "outputs" / "archive" / "partial_failed", "previous_attempt")
    text = gpt_client(prompt) if gpt_client else _call_openai(prompt, env, gpt_partial)
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("GPT provider returned empty explanation text")
    _atomic_write_text(gpt_partial, text, encoding="utf-8")
    gpt_model = env.get("OPENAI_MODEL", "gpt-5-mini") if not gpt_client else "injected-gpt-client"
    identity = build_batch_identity(
        project_root,
        batch_text,
        qids,
        "gpt",
        gpt_model,
        fallback_used=provider == "deepseek",
        records=expected_records,
    )
    if emit_progress_line:
        emit_progress(project_root, "gpt", gpt_model, progress_range, min(completed + 1, total), total, str(gpt_partial), "done")
    return ProviderResult("gpt", text, prompt, retrieved, fallback_used=(provider == "deepseek"), partial_file=str(gpt_partial), identity=identity)


def generate_segmented_non_streaming(
    batch_text: str,
    project_root: Path | str = ".",
    env: dict | None = None,
    deepseek_client: Callable[[str], str] | None = None,
    gpt_client: Callable[[str], str] | None = None,
    batch_id: str = "batch",
    micro_batch_size: int = 10,
    abort_file: Path | str | None = None,
    keep_partial_after_success: bool = False,
    max_replaced_batches: int = 3,
    expected_records: list[dict] | None = None,
) -> ProviderResult:
    project_root = Path(project_root)
    ensure_runtime_dirs(project_root)
    abort_path = Path(abort_file) if abort_file else project_root / "logs" / "abort.flag"
    expected_records = [validate_ledger_record(record) for record in (expected_records or [])]
    if expected_records:
        record_groups = runtime_pipeline.plan_group_atomic_micro_batches(expected_records, micro_batch_size)
        micro_batches = ["\n\n".join(render_ledger_record(record) for record in group) for group in record_groups]
    else:
        micro_batches = split_micro_batches(batch_text, micro_batch_size)
    logical_partial = default_partial_file(project_root, batch_id)
    completed_text: list[str] = []
    prompt_used = ""
    context_used = ""
    provider_used = "gpt"
    fallback_used = False
    expected_by_qid = {record["qid"]: record for record in expected_records}
    last_identity: dict | None = None

    for index, micro_text in enumerate(micro_batches, start=1):
        check_abort(abort_path)
        micro_id = f"{batch_id}_micro{index:03d}"
        micro_qids = re.findall(r"(?m)^##\s+([A-Za-z][A-Za-z0-9_-]*-\d+|[A-Za-z]+-\d+)\s*$", micro_text)
        micro_records = [expected_by_qid[qid] for qid in micro_qids if qid in expected_by_qid]
        next_micro_id = f"{batch_id}_micro{index + 1:03d}" if index < len(micro_batches) else ""
        write_checkpoint(
            project_root,
            current_partial_file=str(logical_partial),
            current_active_partial_file=str(logical_partial),
            next_question_id=micro_id,
            status="running",
        )
        micro_done = default_done_file(project_root, micro_id)
        selected_provider = "deepseek" if (os.environ if env is None else env).get("DEEPSEEK_API_KEY") else "gpt"
        selected_model = (
            (os.environ if env is None else env).get("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL)
            if selected_provider == "deepseek"
            else ("injected-gpt-client" if gpt_client else (os.environ if env is None else env).get("OPENAI_MODEL", "gpt-5-mini"))
        )
        expected_identity = build_batch_identity(project_root, micro_text, micro_qids, selected_provider,
                                                 selected_model, records=micro_records)
        if micro_done.exists() and batch_identity_matches(project_root, micro_id, expected_identity):
            completed_text.append(micro_done.read_text(encoding="utf-8"))
            write_checkpoint(
                project_root,
                last_completed_batch=micro_id,
                current_partial_file=str(logical_partial),
                current_active_partial_file=str(logical_partial),
                next_question_id=next_micro_id,
                status="running",
            )
            continue
        if micro_done.exists():
            archive_file(micro_done, project_root / "outputs" / "archive" / "batches_replaced", "stale_identity")

        result = generate_batch_explanation(
            micro_text,
            project_root,
            env=env,
            deepseek_client=deepseek_client,
            gpt_client=gpt_client,
            stream=False,
            batch_id=micro_id,
            abort_file=abort_path,
            question_range=micro_id,
            completed=index - 1,
            total=len(micro_batches),
            expected_records=micro_records,
        )
        provider_used = result.provider
        fallback_used = fallback_used or result.fallback_used
        last_identity = result.identity
        prompt_used = result.prompt
        context_used = result.used_context
        finalize_successful_batch(
            project_root,
            micro_id,
            result.text,
            partial_file=result.partial_file,
            keep_partial_after_success=keep_partial_after_success,
            max_replaced_batches=max_replaced_batches,
            expected_records=micro_records,
            identity=result.identity,
        )
        completed_text.append(result.text)
        logical_partial.write_text("\n\n".join(completed_text), encoding="utf-8")
        write_checkpoint(
            project_root,
            last_completed_batch=micro_id,
            current_partial_file=str(logical_partial),
            current_active_partial_file=str(logical_partial),
            next_question_id=next_micro_id,
            status="running",
        )

    text = "\n\n".join(completed_text)
    logical_qids = [record["qid"] for record in (expected_records or [])]
    logical_identity = build_batch_identity(
        project_root,
        batch_text,
        logical_qids,
        (last_identity or {}).get("execution_identity", {}).get("provider", provider_used),
        (last_identity or {}).get("execution_identity", {}).get("model", "unknown"),
        records=expected_records,
    )
    final_done = finalize_successful_batch(
        project_root,
        batch_id,
        text,
        partial_file=logical_partial,
        keep_partial_after_success=keep_partial_after_success,
        max_replaced_batches=max_replaced_batches,
        expected_records=expected_records,
        identity=logical_identity,
    )
    return ProviderResult(provider_used, text, prompt_used, context_used, fallback_used, partial_file=str(final_done), identity=logical_identity)


def render_ledger_record(record: dict) -> str:
    record = validate_ledger_record(record)
    options = "\n".join(f"{letter}. {text}" for letter, text in record["options"].items())
    provided = record.get("final_answer") or record.get("provided_answer") or "需人工核验"
    return (
        f"## {record['qid']}\n\n"
        f"【题型】\n{record['type']}\n\n"
        f"【组信息】\ngroup_id={record.get('group_id') or 'null'}; "
        f"group_role={record.get('group_role') or 'standalone'}; "
        f"shared_options_id={record.get('shared_options_id') or 'null'}\n\n"
        f"【原题】\n{record['stem']}\n"
        f"{options}\n\n"
        f"【台账答案】\n{provided}"
    ).strip()


def verified_qids(project_root: Path | str) -> set[str]:
    qids: set[str] = set()
    for path in verified_batch_files_for_merge(project_root) if read_verified_manifest(project_root) else []:
        qids.update(qid for qid, _ in _question_blocks(path.read_text(encoding="utf-8")))
    return qids


def _manifest_row_qids(project_root: Path, row: dict) -> list[str]:
    batch_file = Path(row["batch_file"])
    if not batch_file.is_absolute():
        batch_file = project_root / batch_file
    if not batch_file.exists():
        return []
    return [qid for qid, _ in _question_blocks(batch_file.read_text(encoding="utf-8"))]


def _archive_stale_batch_artifacts(project_root: Path, row: dict) -> None:
    batch_id = row["batch_id"]
    archive_dir = project_root / "outputs" / "archive" / "batches_replaced"
    paths = [batch_identity_file(project_root, batch_id)]
    for field in ("batch_file", "qa_report"):
        value = row.get(field)
        if value:
            path = Path(value)
            paths.append(path if path.is_absolute() else project_root / path)
    paths.extend((project_root / "outputs" / "batches").glob(f"{batch_id}_micro*.done.md"))
    paths.extend((project_root / "outputs" / "manifest").glob(f"{batch_id}_micro*.identity.json"))
    paths.extend((project_root / "outputs" / "qa").glob(f"{batch_id}_micro*.json"))
    for path in paths:
        if path.exists():
            archive_file(path, archive_dir, "stale_identity")


def reconcile_verified_manifest(project_root: Path, records: list[dict]) -> set[str]:
    """Keep only batches whose request identity still matches the current ledger and KB."""
    by_qid = {record["qid"]: record for record in records}
    retained: list[dict] = []
    stale: list[tuple[dict, list[str]]] = []
    completed: set[str] = set()
    for row in read_verified_manifest(project_root):
        qids = _manifest_row_qids(project_root, row)
        batch_records = [by_qid[qid] for qid in qids if qid in by_qid]
        if len(batch_records) != len(qids) or len(qids) != row["question_count"]:
            stale.append((row, qids))
            continue
        batch_text = "\n\n".join(render_ledger_record(record) for record in batch_records)
        expected = build_batch_identity(project_root, batch_text, qids, "identity-check", "identity-check",
                                        records=batch_records)
        if not batch_identity_matches(project_root, row["batch_id"], expected):
            stale.append((row, qids))
            continue
        retained.append(row)
        completed.update(qids)
    if stale:
        # The manifest replacement itself is atomic. Artifacts are archived only
        # after no manifest row can reference them.
        write_verified_manifest(project_root, retained)
        stale_qids = {qid for _, qids in stale for qid in qids}
        stale_group_keys = {
            runtime_pipeline.atomic_group_key(by_qid[qid]) for qid in stale_qids if qid in by_qid
        }
        for record in records:
            if runtime_pipeline.atomic_group_key(record) in stale_group_keys:
                record["explanation_status"] = "not_started"
                record["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
                completed.discard(record["qid"])
        write_question_ledger(project_root, records)
        for row, _ in stale:
            _archive_stale_batch_artifacts(project_root, row)
    return completed


def plan_ledger_batches(records: list[dict], completed_qids: set[str], batch_size: int) -> list[list[dict]]:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    records = [validate_ledger_record(record) for record in records]
    pending_qids = {
        record["qid"] for record in records
        if record["qid"] not in completed_qids or record["explanation_status"] != "qa_passed"
    }
    pending = runtime_pipeline.expand_pending_to_complete_groups(records, pending_qids)
    return runtime_pipeline.plan_group_atomic_batches(pending, batch_size)


def append_verified_batch(project_root: Path | str, record: dict) -> Path:
    project_root = Path(project_root)
    records = read_verified_manifest(project_root)
    records = [existing for existing in records if existing["batch_id"] != record["batch_id"]]
    records.append(record)
    return write_verified_manifest(project_root, records)


def run_ledger_pipeline(
    project_root: Path | str,
    batch_size: int,
    micro_batch_size: int = 10,
    env: dict | None = None,
    deepseek_client: Callable[[str], str] | None = None,
    gpt_client: Callable[[str], str] | None = None,
    abort_file: Path | str | None = None,
    keep_partial_after_success: bool = False,
    max_replaced_batches: int = 3,
) -> Path:
    project_root = Path(project_root)
    records = read_question_ledger(project_root)
    if not records:
        raise ValueError("question ledger is required and must not be empty")

    issues = detect_extraction_issues(records)
    write_extraction_issues(project_root, issues)
    blocking = [issue for issue in issues if issue["severity"] in {"error", "manual_review"}]
    if blocking:
        write_progress_state(
            project_root,
            status="blocked",
            stage="repair_from_source",
            failed_reason=f"{len(blocking)} blocking extraction issues",
            next_action="repair ledger from source, then resume",
            total=len(records),
        )
        raise ValueError("extraction QA failed; repair_from_source is required before generation")

    completed = reconcile_verified_manifest(project_root, records)
    batches = plan_ledger_batches(records, completed, batch_size)
    total = len(records)
    existing_batch_numbers = [
        int(match.group(1))
        for row in read_verified_manifest(project_root)
        if (match := re.match(r"batch(\d+)_", row["batch_id"]))
    ]
    manifest_index = max(existing_batch_numbers, default=0)
    for offset, batch_records in enumerate(batches, start=1):
        check_abort(Path(abort_file) if abort_file else project_root / "logs" / "abort.flag")
        first_qid = batch_records[0]["qid"]
        last_qid = batch_records[-1]["qid"]
        batch_id = f"batch{manifest_index + offset:04d}_{first_qid}_{last_qid}"
        batch_text = "\n\n".join(render_ledger_record(record) for record in batch_records)
        write_progress_state(
            project_root,
            stage="generate_explanations",
            current_batch=batch_id,
            current_qid=first_qid,
            completed=len(completed),
            total=total,
            next_action="generate and batch QA",
        )
        result = generate_segmented_non_streaming(
            batch_text,
            project_root,
            env=env,
            deepseek_client=deepseek_client,
            gpt_client=gpt_client,
            batch_id=batch_id,
            micro_batch_size=micro_batch_size,
            abort_file=abort_file,
            keep_partial_after_success=keep_partial_after_success,
            max_replaced_batches=max_replaced_batches,
            expected_records=batch_records,
        )
        batch_file = default_done_file(project_root, batch_id)
        qa_report = project_root / "outputs" / "qa" / f"{batch_id}.json"
        append_verified_batch(
            project_root,
            {
                "batch_id": batch_id,
                "range_start": first_qid,
                "range_end": last_qid,
                "question_count": len(batch_records),
                "batch_file": batch_file.relative_to(project_root).as_posix(),
                "qa_report": qa_report.relative_to(project_root).as_posix(),
                "status": "qa_passed",
                "verified_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            },
        )
        completed.update(record["qid"] for record in batch_records)
        for record in records:
            if record["qid"] in completed:
                record["explanation_status"] = "qa_passed"
                record["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        write_question_ledger(project_root, records)
        _append_log(project_root, "provider_log.md", f"verified {batch_id} with provider={result.provider}")

    merged = merge_verified_batches(project_root)
    report = run_final_qa(project_root, merged.read_text(encoding="utf-8"), expected_qids=None)
    if report["status"] != "pass":
        raise ValueError(f"final QA failed: {report['issues']}")
    write_progress_state(
        project_root,
        status="completed",
        stage="qa_final",
        completed=total,
        total=total,
        next_action="deliver verified merged output",
    )
    return merged


def build_arg_parser() -> argparse.ArgumentParser:
    return runtime_cli.build_arg_parser()


def _main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    root = Path(args.project_root)
    ensure_runtime_dirs(root)
    config = load_config(root)
    keep_partial_after_success = args.keep_partial_after_success or bool(
        config.get("keep_partial_after_success", False)
    )
    if args.cleanup:
        cleanup_runtime_files(
            root,
            keep_partial_after_success=keep_partial_after_success,
            max_failed_partials=args.max_failed_partials,
            max_replaced_batches=args.max_replaced_batches,
            max_archived_logs=args.max_archived_logs,
            resume_all=args.resume_all,
        )
    if args.batch_size == "auto":
        size = choose_batch_size(args.exam_mode, high_risk=False)
        _append_log(root, "provider_log.md", f"auto batch size: {size}")
    else:
        try:
            size = int(args.batch_size)
        except ValueError:
            parser.error("--batch-size must be `auto` or a positive integer")
        if size <= 0:
            parser.error("--batch-size must be positive")
    runtime_cli.note_legacy_resume_flag(args.resume)
    _append_log(root, "provider_log.md", f"automatic resume checkpoint: {read_checkpoint(root)}")

    abort_file = Path(args.abort_file)
    if not abort_file.is_absolute():
        abort_file = root / abort_file
    try:
        if not args.input and question_ledger_file(root).exists():
            run_ledger_pipeline(
                root,
                batch_size=size,
                micro_batch_size=args.micro_batch_size,
                abort_file=abort_file,
                keep_partial_after_success=keep_partial_after_success,
                max_replaced_batches=args.max_replaced_batches,
            )
            return 0

        batch_text = Path(args.input).read_text(encoding="utf-8") if args.input else sys.stdin.read()
        if not batch_text.strip():
            raise ValueError("input is empty and no question ledger was found")
        if args.stream:
            result = generate_batch_explanation(
                batch_text,
                root,
                stream=True,
                batch_id=args.batch_id,
                abort_file=abort_file,
            )
            finalize_successful_batch(
                root,
                args.batch_id,
                result.text,
                partial_file=result.partial_file,
                keep_partial_after_success=keep_partial_after_success,
                max_replaced_batches=args.max_replaced_batches,
            )
        else:
            _append_log(root, "provider_log.md", f"segmented non-streaming fallback: micro_batch_size={args.micro_batch_size}")
            generate_segmented_non_streaming(
                batch_text,
                root,
                batch_id=args.batch_id,
                micro_batch_size=args.micro_batch_size,
                abort_file=abort_file,
                keep_partial_after_success=keep_partial_after_success,
                max_replaced_batches=args.max_replaced_batches,
            )
        return 0
    except (AbortRequested, KeyboardInterrupt) as exc:
        _append_log(root, "provider_log.md", f"aborted: {exc}")
        write_checkpoint(root, status="interrupted")
        return 130
    except (ProviderUnavailable, RuntimeError, ValueError, FileNotFoundError) as exc:
        _append_log(root, "provider_log.md", f"failed: {exc}")
        write_checkpoint(root, status="failed")
        write_progress_state(root, status="failed", failed_reason=str(exc), next_action="inspect logs and repair")
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(_main())
