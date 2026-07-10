"""Ledger schema and question-type rules."""

from __future__ import annotations

CHOICE_TYPES = {"A1", "A2", "A3/A4", "B1", "判断题"}
QUESTION_TYPES = CHOICE_TYPES | {"填空题", "名词解释", "简答题", "病例分析", "问答题", "其他"}
EVIDENCE_STATUSES = {
    "not_started", "retrieved", "missing", "conflict", "external_needed",
    "verified", "manual_review",
}
EVIDENCE_LEVELS = {"A", "B", "C", "D", "E"}
EXPLANATION_STATUSES = {"not_started", "drafted", "qa_passed", "needs_repair", "manual_review"}
GROUP_ROLES = {None, "standalone", "shared_options", "case_stem", "subquestion"}
LEDGER_FIELDS = [
    "qid", "original_number", "source_file", "source_page", "type", "stem", "options",
    "provided_answer", "final_answer", "group_id", "group_role", "shared_options_id",
    "evidence_status", "evidence_level", "explanation_status", "qa_flags", "duplicate_of",
    "created_at", "updated_at",
]
LEDGER_SCHEMA_VERSION = 3
LEDGER_MIGRATION_VERSION = "v2-to-v3-group-fields"


def is_choice_record(record: dict) -> bool:
    return record.get("type") in CHOICE_TYPES


def validate_ledger_record(record: dict) -> dict:
    missing = [field for field in LEDGER_FIELDS if field not in record]
    if missing:
        raise ValueError(f"ledger record missing fields: {', '.join(missing)}")
    extra = [field for field in record if field not in LEDGER_FIELDS]
    if extra:
        raise ValueError(f"ledger record has unknown fields: {', '.join(extra)}")
    if not isinstance(record["qid"], str) or not record["qid"].strip():
        raise ValueError("ledger qid must be a non-empty string")
    if record["type"] not in QUESTION_TYPES:
        raise ValueError(f"ledger type must be one of: {', '.join(sorted(QUESTION_TYPES))}")
    if not isinstance(record["stem"], str):
        raise ValueError("ledger stem must be a string")
    if not isinstance(record["options"], dict):
        raise ValueError("ledger options must be an object")
    for field in ("original_number", "source_file", "provided_answer", "final_answer", "duplicate_of"):
        if record[field] is not None and not isinstance(record[field], str):
            raise ValueError(f"ledger {field} must be string or null")
    if record["source_page"] is not None and not isinstance(record["source_page"], int):
        raise ValueError("ledger source_page must be integer or null")
    for field in ("group_id", "shared_options_id"):
        if record[field] is not None and not isinstance(record[field], str):
            raise ValueError(f"ledger {field} must be string or null")
    if record["group_role"] not in GROUP_ROLES:
        raise ValueError("ledger group_role is invalid")
    if record["evidence_status"] not in EVIDENCE_STATUSES:
        raise ValueError("ledger evidence_status is invalid")
    if record["evidence_level"] not in EVIDENCE_LEVELS:
        raise ValueError("ledger evidence_level must be one of: A, B, C, D, E")
    if record["explanation_status"] not in EXPLANATION_STATUSES:
        raise ValueError("ledger explanation_status is invalid")
    if not isinstance(record["qa_flags"], list) or not all(isinstance(x, str) for x in record["qa_flags"]):
        raise ValueError("ledger qa_flags must be an array of strings")
    if not isinstance(record["created_at"], str) or not isinstance(record["updated_at"], str):
        raise ValueError("ledger timestamps must be strings")
    return {field: record[field] for field in LEDGER_FIELDS}


def migrate_ledger_record(record: dict) -> tuple[dict, list[str]]:
    """Upgrade accepted historical ledger rows before strict field/type validation."""
    migrated = dict(record)
    changes: list[str] = []
    defaults = {"group_id": None, "shared_options_id": None, "group_role": "standalone"}
    for field, default in defaults.items():
        if field not in migrated:
            migrated[field] = default
            changes.append(f"add_{field}")
    return migrated, changes
