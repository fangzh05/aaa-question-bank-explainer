"""Type-aware deterministic checks shared by batch and final QA."""

from __future__ import annotations

import re

from .schemas import is_choice_record


def validate_question_block(qid: str, block: str, record: dict | None) -> list[dict]:
    issues: list[dict] = []

    def add(kind: str, message: str) -> None:
        issues.append({"issue_type": kind, "severity": "error", "message": message})

    if "【原题】" not in block:
        add("missing_original_question", f"{qid} is missing 【原题】")
    answer_lines = re.findall(r"(?m)^答案[:：]\s*([^\n]+)$", block)
    choice = record is None or is_choice_record(record)
    if choice:
        if len(answer_lines) != 1:
            add("answer_field_count", f"{qid} choice question must contain exactly one answer field")
        if block.count("【一句话记忆】") != 1:
            add("memory_field_count", f"{qid} choice question must contain exactly one memory sentence")
        if "【选项分析】" not in block:
            add("missing_option_analysis", f"{qid} is missing 【选项分析】")
        options = (record or {}).get("options", {})
        analysis = block.split("【选项分析】", 1)[1] if "【选项分析】" in block else ""
        if "【一句话记忆】" in analysis:
            analysis = analysis.split("【一句话记忆】", 1)[0]
        for letter in options:
            match = re.search(rf"(?m)^{re.escape(letter)}[：:]\s*(.+)$", analysis)
            if not match or len(match.group(1).strip()) < 4:
                add("missing_option_specific_analysis", f"{qid} option {letter} lacks concrete analysis")
        if answer_lines and record:
            expected = record.get("final_answer") or record.get("provided_answer") or ""
            expected_match = re.match(r"\s*([A-Z])", expected)
            actual_match = re.match(r"\s*([A-Z])(?:[.、\s]|$)", answer_lines[0])
            if expected_match and (not actual_match or actual_match.group(1) != expected_match.group(1)):
                add("answer_ledger_mismatch", f"{qid} answer does not match ledger")
            if actual_match:
                option_text = str(record.get("options", {}).get(actual_match.group(1), "")).strip()
                if option_text and option_text not in answer_lines[0]:
                    add("answer_option_text_missing", f"{qid} answer omits option text")
    else:
        if len(answer_lines) > 1:
            add("answer_field_count", f"{qid} non-choice question may contain at most one answer field")
    return issues
