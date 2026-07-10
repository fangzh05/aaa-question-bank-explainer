"""Question-aware prompting and group-atomic batching."""

from __future__ import annotations

from .schemas import is_choice_record, validate_ledger_record

CHOICE_OUTPUT_RULES = """选择题要求：答案写为 `答案：字母. 选项原文`；包含 `【选项分析】`，并逐行写 `A：...` 等每个实际选项的具体分析；最后包含 `【一句话记忆】`。"""
NON_CHOICE_OUTPUT_RULES = """非选择题要求：给出评分导向的参考答案与要点；不得强制答案字母；`【一句话记忆】`可省略。"""


def build_prompt_prefix(records: list[dict] | None) -> str:
    records = [validate_ledger_record(record) for record in (records or [])]
    has_choice = not records or any(is_choice_record(record) for record in records)
    has_non_choice = any(not is_choice_record(record) for record in records)
    rules = []
    if has_choice:
        rules.append(CHOICE_OUTPUT_RULES)
    if has_non_choice:
        rules.append(NON_CHOICE_OUTPUT_RULES)
    return "\n".join([
        "你是医学考试题库解析助手。",
        "严格按输入 QID 输出，每个 QID 恰好出现一次，不得输出范围外题目。",
        "每题必须包含 `## QID` 和 `【原题】`。根据 ledger type 使用对应格式。",
        *rules,
        "不要写‘作为AI’，不要编造来源；不确定或冲突时标注‘需人工核验’。",
    ])


def atomic_group_key(record: dict) -> str:
    # group_id defines case membership; shared_options_id is only the fallback
    # for B1-style groups that do not have an explicit group_id.
    return record.get("group_id") or record.get("shared_options_id") or f"qid:{record['qid']}"


def group_records(records: list[dict]) -> list[list[dict]]:
    groups: list[list[dict]] = []
    closed: set[str] = set()
    previous_key: str | None = None
    for raw in records:
        record = validate_ledger_record(raw)
        key = atomic_group_key(record)
        if key != previous_key:
            if key in closed:
                raise ValueError(f"non-contiguous ledger group: {key}")
            if previous_key is not None:
                closed.add(previous_key)
            groups.append([])
        groups[-1].append(record)
        previous_key = key
    return groups


def expand_pending_to_complete_groups(records: list[dict], pending_qids: set[str]) -> list[dict]:
    selected: list[dict] = []
    for group in group_records(records):
        if any(record["qid"] in pending_qids for record in group):
            selected.extend(group)
    return selected


def plan_group_atomic_batches(records: list[dict], batch_size: int) -> list[list[dict]]:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    batches: list[list[dict]] = []
    current: list[dict] = []
    for group in group_records(records):
        if current and len(current) + len(group) > batch_size:
            batches.append(current)
            current = []
        current.extend(group)
    if current:
        batches.append(current)
    return batches


def plan_group_atomic_micro_batches(records: list[dict], micro_batch_size: int) -> list[list[dict]]:
    return [records] if micro_batch_size <= 0 else plan_group_atomic_batches(records, micro_batch_size)
