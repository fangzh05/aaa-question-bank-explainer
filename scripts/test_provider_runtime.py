from __future__ import annotations

import contextlib
import io
import os
import re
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
        "group_id": None,
        "group_role": "standalone",
        "shared_options_id": None,
        "evidence_status": "not_started",
        "evidence_level": "E",
        "explanation_status": "not_started",
        "qa_flags": [],
        "duplicate_of": None,
        "created_at": "2026-07-01T00:00:00+08:00",
        "updated_at": "2026-07-01T00:00:00+08:00",
    }


def explanation_for_prompt(prompt: str) -> str:
    qids = re.findall(r"(?m)^##\s+(IM-\d+)\s*$", prompt)
    return "\n\n".join(
        f"## {qid}\n\n【原题】\n下列哪项正确？\nA. 甲\nB. 乙\n\n答案：A. 甲\n\n解析正文。"
        f"\n\n【选项分析】\nA：甲符合题干的核心判断。\nB：乙缺少题干要求的条件。"
        f"\n\n【一句话记忆】\n记住甲。"
        for qid in qids
    )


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


def test_no_provider_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as td:
        try:
            rt.generate_batch_explanation("## IM-0001\n题目", td, env={})
        except rt.ProviderUnavailable as exc:
            assert "No GPT provider is configured" in str(exc)
        else:
            raise AssertionError("missing provider incorrectly returned prompt text")


def test_cli_fails_closed_without_provider() -> None:
    saved = {key: os.environ.pop(key, None) for key in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY")}
    try:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "input.md"
            source.write_text("## IM-0001\n题目", encoding="utf-8")
            assert rt._main(["--project-root", str(root), "--input", str(source), "--batch-id", "test"]) == 2
            assert not list((root / "outputs" / "batches").glob("*.done.md"))
    finally:
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value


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
    assert parser.parse_args(["--resume"]).resume is True


def test_fixed_prefix_and_dynamic_payload() -> None:
    prompt = rt.build_prompt("Q1", "CTX", "IM-0001-0010")
    assert prompt.startswith(rt.FIXED_PROMPT_PREFIX)
    assert "---DYNAMIC_BATCH_PAYLOAD_START---" in prompt
    assert "【参考资料】\nCTX" in prompt
    assert "【原题与原答案】\nQ1" in prompt
    assert "【本批题目范围】\nIM-0001-0010" in prompt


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
        first_text = explanation_for_prompt("## IM-0001")
        first = rt.finalize_successful_batch(root, "batch001", first_text, partial_file=partial)
        assert first.read_text(encoding="utf-8") == first_text
        assert not partial.exists()

        second_text = first_text.replace("解析正文。", "新版解析正文。")
        rt.finalize_successful_batch(root, "batch001", second_text)
        assert first.read_text(encoding="utf-8") == second_text
        archived = list((root / "outputs" / "archive" / "batches_replaced").glob("*.md"))
        assert len(archived) == 1
        assert archived[0].read_text(encoding="utf-8") == first_text


def test_keep_successful_partial_after_success() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        rt.ensure_runtime_dirs(root)
        partial = rt.default_partial_file(root, "batch002")
        partial.write_text("partial", encoding="utf-8")
        rt.finalize_successful_batch(
            root,
            "batch002",
            explanation_for_prompt("## IM-0002"),
            partial_file=partial,
            keep_partial_after_success=True,
        )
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
            return explanation_for_prompt(prompt)

        try:
            rt.generate_segmented_non_streaming(
                "## IM-0001\n第一题\n\n## IM-0002\n第二题",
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
        assert "## IM-0001" in first_done.read_text(encoding="utf-8")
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
        record["group_id"] = "b1-group-1"
        record["group_role"] = "subquestion"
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


def test_final_qa_rejects_empty_output() -> None:
    with tempfile.TemporaryDirectory() as td:
        report = rt.run_final_qa(td, "", expected_qids=[])
        assert report["status"] == "fail"
        issue_types = {issue["issue_type"] for issue in report["issues"]}
        assert "empty_final_output" in issue_types
        assert "no_question_blocks" in issue_types


def test_batch_qa_gate_refuses_bad_done_file() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        partial = rt.default_partial_file(root, "badbatch")
        partial.write_text("bad partial", encoding="utf-8")
        try:
            rt.finalize_successful_batch(root, "badbatch", "prompt text", partial_file=partial)
        except ValueError as exc:
            assert "batch QA failed" in str(exc)
        else:
            raise AssertionError("invalid output was promoted to done")
        assert partial.exists()
        assert not rt.default_done_file(root, "badbatch").exists()


def test_changed_input_invalidates_completed_micro_batch() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        calls = {"count": 0}

        def client(prompt: str) -> str:
            calls["count"] += 1
            return explanation_for_prompt(prompt)

        record = sample_ledger_record("IM-0001")
        first = rt.render_ledger_record(record)
        rt.generate_segmented_non_streaming(
            first,
            root,
            env={},
            gpt_client=client,
            batch_id="batch001",
            micro_batch_size=1,
            expected_records=[record],
        )
        changed = dict(record)
        changed["stem"] = "下列哪项最正确？"
        rt.generate_segmented_non_streaming(
            rt.render_ledger_record(changed),
            root,
            env={},
            gpt_client=client,
            batch_id="batch001",
            micro_batch_size=1,
            expected_records=[changed],
        )
        assert calls["count"] == 2
        assert list((root / "outputs" / "archive" / "batches_replaced").glob("*.md"))


def test_ledger_pipeline_batch_size_change_only_processes_pending_qids() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        records = [sample_ledger_record("IM-0001"), sample_ledger_record("IM-0002")]
        rt.write_question_ledger(root, records)
        calls = {"count": 0}

        def client(prompt: str) -> str:
            calls["count"] += 1
            return explanation_for_prompt(prompt)

        merged = rt.run_ledger_pipeline(root, batch_size=1, micro_batch_size=1, env={}, gpt_client=client)
        assert [row["question_count"] for row in rt.read_verified_manifest(root)] == [1, 1]
        assert calls["count"] == 2
        assert rt.run_final_qa(root, merged.read_text(encoding="utf-8"))["status"] == "pass"

        updated = rt.read_question_ledger(root)
        updated.append(sample_ledger_record("IM-0003"))
        rt.write_question_ledger(root, updated)
        rt.run_ledger_pipeline(root, batch_size=100, micro_batch_size=10, env={}, gpt_client=client)
        assert [row["question_count"] for row in rt.read_verified_manifest(root)] == [1, 1, 1]
        assert calls["count"] == 3


def test_type_aware_prompt_and_qa_allow_non_choice_without_letter_or_memory() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        record = sample_ledger_record("IM-0100")
        record.update({"type": "简答题", "options": {}, "provided_answer": None})
        prompt = rt.build_prompt(rt.render_ledger_record(record), "资料", records=[record])
        assert "不得强制答案字母" in prompt
        text = "## IM-0100\n\n【原题】\n简述处理原则。\n\n【参考答案】\n先评估，再处理。"
        assert rt.run_batch_qa(root, "nonchoice", text, [record])["status"] == "pass"
        rt.write_question_ledger(root, [record])
        assert rt.run_final_qa(root, text)["status"] == "pass"


def test_a3_b1_groups_are_atomic_in_batch_and_micro_batch_plans() -> None:
    records = []
    for qid, group_id, qtype in [
        ("IM-0001", None, "A1"),
        ("IM-0002", "case-1", "A3/A4"),
        ("IM-0003", "case-1", "A3/A4"),
        ("IM-0004", None, "A1"),
    ]:
        record = sample_ledger_record(qid)
        record.update({"type": qtype, "group_id": group_id, "group_role": "subquestion" if group_id else "standalone"})
        records.append(record)
    batches = rt.plan_ledger_batches(records, set(), batch_size=2)
    assert [[r["qid"] for r in batch] for batch in batches] == [
        ["IM-0001"], ["IM-0002", "IM-0003"], ["IM-0004"]
    ]
    micros = rt.runtime_pipeline.plan_group_atomic_micro_batches(records, 2)
    assert any([r["qid"] for r in micro] == ["IM-0002", "IM-0003"] for micro in micros)


def test_request_identity_reuses_deepseek_to_gpt_fallback_output() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        deepseek = rt.build_batch_identity(root, "same", ["IM-0001"], "deepseek", "deepseek-v4")
        fallback = rt.build_batch_identity(root, "same", ["IM-0001"], "gpt", "gpt-5")
        assert deepseek["request_identity"] == fallback["request_identity"]
        assert deepseek["execution_identity"] != fallback["execution_identity"]
        rt.ensure_runtime_dirs(root)
        rt._atomic_write_text(rt.batch_identity_file(root, "batch001"), __import__("json").dumps(fallback))
        assert rt.batch_identity_matches(root, "batch001", deepseek)


def test_fallback_result_is_reused_without_calling_provider_again() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        record = sample_ledger_record()
        text = rt.render_ledger_record(record)
        calls = {"deepseek": 0, "gpt": 0}

        def deepseek(_prompt: str) -> str:
            calls["deepseek"] += 1
            raise RuntimeError("temporary failure")

        def gpt(prompt: str) -> str:
            calls["gpt"] += 1
            return explanation_for_prompt(prompt)

        kwargs = {
            "env": {"DEEPSEEK_API_KEY": "test"},
            "deepseek_client": deepseek,
            "gpt_client": gpt,
            "batch_id": "batch001",
            "micro_batch_size": 1,
            "expected_records": [record],
        }
        rt.generate_segmented_non_streaming(text, root, **kwargs)
        rt.generate_segmented_non_streaming(text, root, **kwargs)
        assert calls == {"deepseek": 1, "gpt": 1}
        identity = rt.read_batch_identity(root, "batch001_micro001")
        assert identity["execution_identity"]["fallback_used"] is True


def test_choice_qa_requires_concrete_analysis_for_every_actual_option() -> None:
    with tempfile.TemporaryDirectory() as td:
        record = sample_ledger_record()
        bad = "## IM-0001\n【原题】\n题目\n答案：A. 甲\n【选项分析】\nA：正确。\n【一句话记忆】\n记忆。"
        report = rt.run_batch_qa(td, "choice", bad, [record])
        kinds = {issue["issue_type"] for issue in report["issues"]}
        assert "missing_option_specific_analysis" in kinds
        assert any("option B" in issue["message"] for issue in report["issues"])


def test_v2_ledger_is_migrated_with_history_and_schema_metadata() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        record = sample_ledger_record()
        for field in ("group_id", "group_role", "shared_options_id"):
            record.pop(field)
        path = root / "outputs" / "ledger" / "question_ledger.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text(__import__("json").dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
        loaded = rt.read_question_ledger(root)
        assert loaded[0]["group_id"] is None
        assert loaded[0]["shared_options_id"] is None
        assert loaded[0]["group_role"] == "standalone"
        metadata = jsonish(root / "outputs" / "ledger" / "schema.json")
        assert metadata["schema_version"] == 3
        assert metadata["migration_version"] == "v2-to-v3-group-fields"
        assert metadata["migration_history"][0]["record_count"] == 1
        assert "v2-to-v3-group-fields" in (root / "outputs" / "ledger" / "question_ledger_history.jsonl").read_text(
            encoding="utf-8"
        )


def test_broken_choice_record_enters_ledger_then_is_blocked_by_extraction_qa() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        record = sample_ledger_record()
        record.update({"type": "A3/A4", "options": {}, "group_id": None, "shared_options_id": None})
        rt.write_question_ledger(root, [record])
        issues = rt.detect_extraction_issues(rt.read_question_ledger(root))
        assert {issue["issue_type"] for issue in issues} >= {"missing_options", "missing_group_id"}
        try:
            rt.run_ledger_pipeline(root, 10, env={}, gpt_client=lambda _: "unused")
        except ValueError as exc:
            assert "repair_from_source" in str(exc)
        else:
            raise AssertionError("broken extraction was allowed into generation")


def test_non_contiguous_group_is_reported_without_reordering() -> None:
    records = [sample_ledger_record(f"IM-000{i}") for i in range(1, 4)]
    records[0].update({"type": "A3/A4", "group_id": "case-1", "group_role": "case_stem"})
    records[2].update({"type": "A3/A4", "group_id": "case-1", "group_role": "subquestion"})
    issues = rt.detect_extraction_issues(records)
    assert "non_contiguous_group" in {issue["issue_type"] for issue in issues}
    try:
        rt.runtime_pipeline.group_records(records)
    except ValueError as exc:
        assert "non-contiguous" in str(exc)
    else:
        raise AssertionError("non-contiguous group was silently reordered")


def test_group_resume_selects_all_members_when_one_member_is_pending() -> None:
    records = [sample_ledger_record("IM-0001"), sample_ledger_record("IM-0002")]
    for record in records:
        record.update({"type": "A3/A4", "group_id": "case-1", "group_role": "subquestion",
                       "explanation_status": "qa_passed"})
    records[1]["explanation_status"] = "not_started"
    batches = rt.plan_ledger_batches(records, {"IM-0001"}, 1)
    assert [[record["qid"] for record in batch] for batch in batches] == [["IM-0001", "IM-0002"]]


def test_non_choice_qa_rejects_empty_and_placeholder_but_accepts_substantive_answer() -> None:
    record = sample_ledger_record("IM-0100")
    record.update({"type": "简答题", "options": {}, "provided_answer": None})
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        empty = "## IM-0100\n【原题】\n简述处理原则。\n【参考答案】\n"
        placeholder = "## IM-0100\n【原题】\n简述处理原则。\n【作答要点】\n需人工核验"
        valid = "## IM-0100\n【原题】\n简述处理原则。\n【参考答案】\n先评估病情，再分层处理。"
        assert rt.run_batch_qa(root, "empty", empty, [record])["status"] == "fail"
        assert rt.run_batch_qa(root, "placeholder", placeholder, [record])["status"] == "fail"
        assert rt.run_batch_qa(root, "valid", valid, [record])["status"] == "pass"


def test_request_identity_changes_when_question_type_changes() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        record = sample_ledger_record()
        changed = dict(record)
        changed.update({"type": "简答题", "options": {}, "provided_answer": None})
        first_text = rt.render_ledger_record(record)
        changed_text = rt.render_ledger_record(changed)
        first = rt.build_batch_identity(root, first_text, [record["qid"]], "gpt", "model", records=[record])
        second = rt.build_batch_identity(root, changed_text, [changed["qid"]], "gpt", "model", records=[changed])
        assert first["request_identity"] != second["request_identity"]


def test_ledger_pipeline_regenerates_stale_batch_for_kb_type_stem_and_prompt_changes() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        record = sample_ledger_record()
        rt.write_question_ledger(root, [record])
        calls = {"count": 0}

        def client(prompt: str) -> str:
            calls["count"] += 1
            if "【题型】\n简答题" in prompt:
                return "## IM-0001\n【原题】\n简述处理原则。\n【参考答案】\n先评估病情，再分层处理。"
            return explanation_for_prompt(prompt)

        def run() -> None:
            rt.run_ledger_pipeline(root, batch_size=10, micro_batch_size=10, env={}, gpt_client=client)

        run()
        (root / "knowledge_base").mkdir()
        (root / "knowledge_base" / "kb.md").write_text("new evidence", encoding="utf-8")
        run()
        changed = rt.read_question_ledger(root)[0]
        changed.update({"type": "简答题", "options": {}, "provided_answer": None, "final_answer": None})
        rt.write_question_ledger(root, [changed])
        run()
        changed = rt.read_question_ledger(root)[0]
        changed["stem"] = "简述更新后的处理原则。"
        rt.write_question_ledger(root, [changed])
        run()
        old_version = rt.PROMPT_VERSION
        try:
            rt.PROMPT_VERSION = "999.0-test"
            run()
        finally:
            rt.PROMPT_VERSION = old_version
        assert calls["count"] == 5
        assert len(rt.read_verified_manifest(root)) == 1
        archived = list((root / "outputs" / "archive" / "batches_replaced").iterdir())
        assert any(path.suffix == ".md" for path in archived)
        assert any(path.suffix == ".json" for path in archived)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("mock tests passed")
