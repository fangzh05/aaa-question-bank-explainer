from __future__ import annotations

import tempfile
from pathlib import Path

import provider_runtime as rt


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


def test_deepseek_thinking_payload_for_uncertain_questions() -> None:
    payload = rt.build_deepseek_payload("题目待核验", "deepseek-v4-flash", enable_thinking=True)
    assert payload["thinking"] == {"type": "enabled"}
    assert payload["reasoning_effort"] == "high"
    assert payload["stream"] is True
    assert rt.should_enable_thinking("本题需人工核验", "资料") is True
    assert rt.should_enable_thinking("普通稳定题", "资料") is False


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


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("mock tests passed")
