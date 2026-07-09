from __future__ import annotations

import contextlib
import io
import tempfile
from pathlib import Path

import provider_runtime as rt


def sample_ledger_record(qid: str = "IM-0001") -> dict:
    return {
        "qid": qid,
        "original_number": "1",
        "source_file": "bank.md",
        "source_page": 1,
        "type": "A1",
        "stem": "下列哪项正确？",
        "options": {"A": "甲", "B": "乙"},
        "provided_answer": "A",
        "final_answer": None,
        "evidence_status": "not_started",
        "evidence_level": "E",
        "explanation_status": "not_started",
        "qa_flags": [],
        "duplicate_of": None,
        "created_at": "2026-07-01T00:00:00+08:00",
        "updated_at": "2026-07-01T00:00:00+08:00",
    }


def test_no_key_uses_gpt() -> None:
    with tempfile.TemporaryDirectory() as td:
        result = rt.generate_batch_explanation(
            "关于瑞芬太尼的题目",
            td,
            env={},
            gpt_client=lambda prompt: "GPT:" + prompt,
        )
        assert result.provider == "gpt"
        assert "未检索到额外参考资料" in result.prompt


def test_key_uses_deepseek() -> None:
    with tempfile.TemporaryDirectory() as td:
        result = rt.generate_batch_explanation(
            "瑞芬太尼作用机制",
            td,
            env={"DEEPSEEK_API_KEY": "test"},
            deepseek_client=lambda prompt: "DS:" + prompt,
        )
        assert result.provider == "deepseek"
        assert result.text.startswith("DS:")


def test_deepseek_failure_falls_back() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        result = rt.generate_batch_explanation(
            "芬太尼题目",
            root,
            env={"DEEPSEEK_API_KEY": "test"},
            deepseek_client=lambda prompt: (_ for _ in ()).throw(RuntimeError("boom")),
            gpt_client=lambda prompt: "GPT-FALLBACK",
        )
        assert result.provider == "gpt"
        assert result.fallback_used is True
        assert "DeepSeek error: boom" in (root / "logs" / "provider_log.md").read_text(encoding="utf-8")


def test_knowledge_base_retrieval_and_prompt() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        kb = root / "knowledge_base"
        kb.mkdir()
        (kb / "opioid.md").write_text("瑞芬太尼由非特异性酯酶水解，停药后恢复快。", encoding="utf-8")
        result = rt.generate_batch_explanation(
            "瑞芬太尼作用时效最短的原因",
            root,
            env={},
            gpt_client=lambda prompt: prompt,
        )
        assert "非特异性酯酶" in result.prompt
        assert (root / "logs" / "retrieval_log.md").exists()


def test_web_search_gate() -> None:
    assert rt.should_web_search({"enable_web_search": False}, "未检索到额外参考资料", True, "最新指南") is False
    assert rt.should_web_search({"enable_web_search": True}, "未检索到额外参考资料", False, "普通题") is True
    assert rt.should_web_search({"enable_web_search": True}, "资料", False, "药物剂量最新指南") is True


def test_emit_progress_logs_short_line() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        line = rt.emit_progress(root, "deepseek", "deepseek-v4-flash", "IM-0001-0010", 10, 100, "out.md")
        assert "provider=deepseek" in line
        assert "progress=10/100" in (root / "logs" / "progress.md").read_text(encoding="utf-8")


def test_deepseek_thinking_payload_for_uncertain_questions() -> None:
    payload = rt.build_deepseek_payload("题目待核验", "deepseek-v4-flash", enable_thinking=True)
    assert payload["thinking"] == {"type": "enabled"}
    assert payload["reasoning_effort"] == "high"
    assert payload["stream"] is True
    assert rt.should_enable_thinking("本题需人工核验", "资料") is True
    assert rt.should_enable_thinking("普通稳定题", "资料") is False


def test_streaming_response_writes_answer_chunks_only() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        partial = root / "partial.md"
        resp = [
            b'data: {"choices":[{"delta":{"reasoning_content":"internal reasoning"}}]}\n\n',
            'data: {"choices":[{"delta":{"content":"答案："}}]}\n\n'.encode("utf-8"),
            'data: {"choices":[{"delta":{"content":"E"}}]}\n\n'.encode("utf-8"),
            b"data: [DONE]\n\n",
        ]
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            text = rt._read_streaming_response(resp, partial, root / "abort.flag")
        assert text == "答案：E"
        assert capture.getvalue() == "答案：E"
        assert partial.read_text(encoding="utf-8") == "答案：E"


def test_cli_defaults_to_segmented_and_can_enable_stream() -> None:
    parser = rt.build_arg_parser()
    assert parser.parse_args([]).stream is False
    assert parser.parse_args(["--stream"]).stream is True
    assert parser.parse_args(["--no-stream"]).stream is False


def test_fixed_prefix_and_dynamic_payload() -> None:
    prompt = rt.build_prompt("Q1", "CTX")
    assert prompt.startswith(rt.FIXED_PROMPT_PREFIX)
    assert "---DYNAMIC_BATCH_PAYLOAD_START---" in prompt
    assert "【参考资料】\nCTX" in prompt
    assert "【原题与原答案】\nQ1" in prompt


def test_partial_checkpoint_and_abort_helpers() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        rt.write_checkpoint(root, mode="choice_exam", next_question_id="IM-0002")
        assert rt.read_checkpoint(root)["next_question_id"] == "IM-0002"
        assert rt.read_checkpoint(root)["current_active_partial_file"] == ""
        assert (root / "logs" / "checkpoint_history.jsonl").exists()
        assert (root / "outputs" / "partial").exists()
        abort_file = root / "logs" / "abort.flag"
        abort_file.write_text("stop", encoding="utf-8")
        try:
            rt.check_abort(abort_file)
        except rt.AbortRequested:
            pass
        else:
            raise AssertionError("abort flag did not abort")


def test_auto_batch_size() -> None:
    assert rt.choose_batch_size(exam_mode=True, high_risk=False) == 100
    assert rt.choose_batch_size(exam_mode=True, high_risk=True) == 20
    assert rt.choose_batch_size(exam_mode=True, high_risk=False, previous_output_tokens=100_000) == 60
    assert rt.choose_batch_size(exam_mode=True, high_risk=False, previous_batch_failed_qa=True) == 50
    assert rt.choose_batch_size(exam_mode=False, high_risk=False, strict_reference_mode=True) == 50


def test_cleanup_removes_successful_partial() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        partial = rt.default_partial_file(root, "批次001_IM-0001-0100")
        done = rt.default_done_file(root, "批次001_IM-0001-0100")
        partial.write_text("partial", encoding="utf-8")
        done.write_text("done", encoding="utf-8")
        rt.cleanup_runtime_files(root)
        assert not partial.exists()
        assert done.exists()


def test_finalize_archives_replaced_done_and_cleans_partial() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        partial = rt.default_partial_file(root, "batch001")
        partial.write_text("partial", encoding="utf-8")
        first = rt.finalize_successful_batch(root, "batch001", "done-v1", partial_file=partial)
        assert first.read_text(encoding="utf-8") == "done-v1"
        assert not partial.exists()

        rt.finalize_successful_batch(root, "batch001", "done-v2")
        assert first.read_text(encoding="utf-8") == "done-v2"
        archived = list((root / "outputs" / "archive" / "batches_replaced").glob("*.md"))
        assert len(archived) == 1
        assert archived[0].read_text(encoding="utf-8") == "done-v1"


def test_keep_successful_partial_after_success() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        partial = rt.default_partial_file(root, "batch002")
        partial.write_text("partial", encoding="utf-8")
        rt.finalize_successful_batch(root, "batch002", "done", partial_file=partial, keep_partial_after_success=True)
        assert not partial.exists()
        archived = list((root / "outputs" / "archive" / "partial_passed").glob("*.md"))
        assert len(archived) == 1
        assert archived[0].read_text(encoding="utf-8") == "partial"


def test_log_rotation_keeps_archived_logs() -> None:
    old_limit = rt.LOG_ROTATE_BYTES
    try:
        rt.LOG_ROTATE_BYTES = 10
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rt.ensure_runtime_dirs(root)
            log = root / "logs" / "provider_log.md"
            log.write_text("x" * 20, encoding="utf-8")
            rt._append_log(root, "provider_log.md", "next", max_archived_logs=10)
            assert log.exists()
            assert list((root / "logs" / "archive").glob("provider_log.*.md"))
    finally:
        rt.LOG_ROTATE_BYTES = old_limit


def test_question_ledger_schema_jsonl() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        path = rt.write_question_ledger(root, [sample_ledger_record()])
        assert path == root / "outputs" / "ledger" / "question_ledger.jsonl"
        text = path.read_text(encoding="utf-8")
        assert text.count("\n") == 1
        assert "| qid |" not in text
        loaded = rt.read_question_ledger(root)
        assert loaded[0]["qid"] == "IM-0001"
        assert list(loaded[0].keys()) == rt.LEDGER_FIELDS


def test_question_ledger_rejects_duplicate_qid() -> None:
    with tempfile.TemporaryDirectory() as td:
        try:
            rt.write_question_ledger(td, [sample_ledger_record("IM-0001"), sample_ledger_record("IM-0001")])
        except ValueError as exc:
            assert "duplicate qid" in str(exc)
        else:
            raise AssertionError("duplicate qid was accepted")


def test_question_ledger_rejects_bad_evidence_level() -> None:
    record = sample_ledger_record()
    record["evidence_level"] = "Z"
    try:
        rt.validate_ledger_record(record)
    except ValueError as exc:
        assert "evidence_level" in str(exc)
    else:
        raise AssertionError("bad evidence_level was accepted")


def test_merge_reads_done_only() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        rt.default_done_file(root, "batch001").write_text("done", encoding="utf-8")
        rt.default_partial_file(root, "batch002").write_text("partial", encoding="utf-8")
        files = rt.done_batch_files_for_merge(root)
        assert [file.name for file in files] == ["batch001.done.md"]


def test_resume_interrupt_preserves_completed_micro_batch() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        calls = {"count": 0}

        def client(prompt: str) -> str:
            calls["count"] += 1
            if calls["count"] == 2:
                raise KeyboardInterrupt("stop")
            return f"micro-{calls['count']}"

        try:
            rt.generate_segmented_non_streaming(
                "1. 第一题\n答案：A\n2. 第二题\n答案：B",
                root,
                env={},
                gpt_client=client,
                batch_id="batch001",
                micro_batch_size=1,
            )
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("interrupt was not raised")

        first_done = rt.default_done_file(root, "batch001_micro001")
        second_done = rt.default_done_file(root, "batch001_micro002")
        assert first_done.read_text(encoding="utf-8") == "micro-1"
        assert not second_done.exists()
        checkpoint = rt.read_checkpoint(root)
        assert checkpoint["last_completed_batch"] == "batch001_micro001"
        assert checkpoint["next_question_id"] == "batch001_micro002"


def test_checkpoint_and_progress_are_stable_json() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        checkpoint = root / "logs" / "checkpoint.json"
        checkpoint.write_text("", encoding="utf-8")
        rt.write_checkpoint(root, next_question_id="IM-0101")
        assert rt.read_checkpoint(root)["next_question_id"] == "IM-0101"

        progress = rt.write_progress_state(
            root,
            stage="qa_extraction",
            current_batch="IM-0001-0100",
            completed=10,
            total=100,
            next_action="repair_from_source",
        )
        assert progress["stage"] == "qa_extraction"
        assert jsonish(root / "logs" / "progress.json")["next_action"] == "repair_from_source"
        assert "IM-0001-0100" in (root / "logs" / "progress.md").read_text(encoding="utf-8")


def jsonish(path: Path) -> dict:
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def test_extraction_qa_writes_issues_and_history() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        record = sample_ledger_record("IM-0002")
        record["type"] = "B1"
        record["options"] = {"A": "甲"}
        record["stem"] = "1. 糊在一起的题干\n2. 第二题"
        issues = rt.detect_extraction_issues([record])
        issue_types = {issue["issue_type"] for issue in issues}
        assert "b_type_shared_options_missing" in issue_types
        assert "possible_stem_option_mix" in issue_types

        path = rt.write_extraction_issues(root, issues)
        assert path == root / "outputs" / "qa" / "extraction_issues.jsonl"
        assert "repair_status" in path.read_text(encoding="utf-8")

        repaired = dict(record)
        repaired["stem"] = "修复后的题干"
        history = rt.append_question_ledger_history(
            root,
            "IM-0002",
            before=record,
            after=repaired,
            reason="repair_from_source",
            source_lookup="source_page=12",
        )
        assert "repair_from_source" in history.read_text(encoding="utf-8")


def test_verified_manifest_merge_ignores_unlisted_done_and_partial() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        listed = rt.default_done_file(root, "batch001")
        listed.write_text("good", encoding="utf-8")
        rt.default_done_file(root, "old_bad_batch").write_text("bad", encoding="utf-8")
        rt.default_partial_file(root, "batch002").write_text("partial", encoding="utf-8")
        rt.write_verified_manifest(
            root,
            [
                {
                    "batch_id": "batch001",
                    "range_start": "IM-0001",
                    "range_end": "IM-0100",
                    "question_count": 100,
                    "batch_file": listed.relative_to(root).as_posix(),
                    "qa_report": "outputs/qa/batch001.json",
                    "status": "qa_passed",
                    "verified_at": "2026-07-09T00:00:00+08:00",
                }
            ],
        )
        merged = rt.merge_verified_batches(root)
        text = merged.read_text(encoding="utf-8")
        assert "good" in text
        assert "bad" not in text
        assert "partial" not in text


def test_verified_manifest_required_for_merge() -> None:
    with tempfile.TemporaryDirectory() as td:
        try:
            rt.merge_verified_batches(td)
        except ValueError as exc:
            assert "verified manifest is required" in str(exc)
        else:
            raise AssertionError("merge without verified manifest was accepted")


def test_run_final_qa_report_catches_residue_and_missing_qid() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        report = rt.run_final_qa(
            root,
            "## IM-0001\n答案：A\n【一句话记忆】x\n\n## IM-0001\n答案：A\n属于干扰项",
            expected_qids=["IM-0001", "IM-0002"],
        )
        assert report["status"] == "fail"
        issue_types = {issue["issue_type"] for issue in report["issues"]}
        assert "duplicate_question_heading" in issue_types
        assert "template_or_source_residue" in issue_types
        assert "missing_expected_qid" in issue_types
        assert (root / "outputs" / "qa" / "final_qa.json").exists()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("mock tests passed")
