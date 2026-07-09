---
name: question-bank-explainer-zh
description: AAA题库解析大师. Create Chinese reference-answer books for large medical or exam question banks from uploaded question banks, screenshots, PDFs, Word files, images, and textbooks. Use when Codex must preserve original questions, determine answers, write concise but detailed per-question explanations in a natural study-guide style, analyze every option, cite uploaded textbook sources or authoritative guideline supplements, build knowledge indexes, summarize high-frequency and confusing points, and deliver a structured PDF or study-ready Markdown/Docx.
---

# AAA题库解析大师

Use this skill to turn a large question bank plus source textbooks into a Chinese study reference with original questions, answers, detailed reasoning, option-by-option analysis, knowledge indexes, and a final PDF when requested.

The job is not to produce a long answer set. The job is to make each explanation useful for review: what the question tests, how the stem points to the answer, why the correct answer is true, why each distractor fails, where the textbook supports it, and how to recognize the same pattern next time.

## Automatic Startup Mode

Choose lightweight direct mode or full-project mode by question count and deliverable requirements. Do not wait for the user to say `100题100题写`, `继续写`, or `循环到写完` when full-project mode is clearly needed.

On every invocation:

1. Decide whether the task is lightweight or a large question-bank project.
   - 1-20 recognized questions: use Lightweight Direct Mode by default.
   - 21-30 recognized questions: use direct output unless the user requests PDF, all-file processing, future continuation, or batch processing.
   - More than 30 questions, multiple input files, OCR/scanned sources, a requested PDF, a request to preserve all original questions, or wording like `题库`, `整本`, `全部`, `全量`, `批量`, `参考答案书`: activate full-project mode.
   - If it is large, automatically activate Large Batch Anti-Degradation Protocol, Continuous Batch and Merge Mode, and Batch QA Checks.

2. Start/maintain a full deliverable goal when the environment supports goal or task tracking.
   - Goal should cover the whole output, for example: `完成全量题库原题、答案、解析、合并文件、QA 和最终交付`.
   - Batch completion is progress, not completion.
   - Do not mark the goal complete until the final merged output/PDF and final QA are done, or until a genuine blocker is reported.

3. Announce the working mode briefly.
   - Example: `已自动进入大型题库连续批处理模式：先建题目台账，再按批生成、自检、合并。`
   - Do not ask the user to restate these requirements.

4. If the corpus is small, still use the answer-card style and source-checking rules, but the batch/merge machinery may be skipped.

## Full Project State Machine

大型题库不是一次长请求，而是可恢复状态机。默认顺序：

```text
extract_questions
qa_extraction
repair_from_source
generate_explanations
normalize_batches
merge_verified
qa_final
resume_status
```

Rules:

- `extract_questions`: build or update `outputs/ledger/question_ledger.jsonl` from the question source. Do not generate explanations before the ledger exists.
- `qa_extraction`: run structural checks on the ledger and write `outputs/qa/extraction_issues.jsonl`.
- `repair_from_source`: for extraction issues, locate the original source by `source_page`, chapter, original question number, and keywords; update the ledger only after recording the previous and repaired rows in `outputs/ledger/question_ledger_history.jsonl`.
- `generate_explanations`: use small recoverable batches or micro-batches. Streaming may make progress visible, but it is not the reliability mechanism.
- `normalize_batches`: turn only QA-passed batch output into `outputs/batches/{batch_id}.done.md`; keep partial, micro, failed, and stale files out of final merge.
- `merge_verified`: merge only batches listed in `outputs/manifest/verified_batches.jsonl`; never scan every old `.done.md` to guess the final book.
- `qa_final`: run deterministic final QA before delivery, including question continuity, duplicate headings, answer and memory-line counts, template residue, source-noise residue, and missing expected IDs.
- `resume_status`: maintain `logs/progress.json`, `logs/progress.md`, and `logs/checkpoint.json` so the next run knows the current stage, current range, completed count, failed reason, and next action.

Every stage must be idempotent: rerunning it should continue or repair the unfinished range, not reshuffle completed work.

## Lightweight Direct Mode

Use this mode when the recognized question count is 20 or fewer, unless the user explicitly requests PDF, file output, full ledger, batch processing, or future continuation.

Rules:

- Do not create `logs/`, `outputs/`, `checkpoint.json`, batch files, or merge files.
- Do not enter Continuous Batch and Merge Mode.
- Answer directly in chat using the Default Answer Style.
- Still preserve original questions, answers, option analysis, and uncertainty markers.
- For 21-30 questions, still prefer direct output unless the user asks for PDF, all-file processing, or continuation.

## Rule Priority and Conflict Resolution

When rules conflict, follow this order:

1. Explicit user request, unless it violates source, safety, or reliability rules.
2. Core Rule, source reliability, uncertainty marking, and no-fake-citation rules.
3. Provider/runtime requirement: when explanation text must be generated or repaired and `DEEPSEEK_API_KEY` exists, try DeepSeek first for weak/missing explanations, then allow logged fallback to GPT/current-model if DeepSeek fails. Source extraction is evidence retrieval, not provider generation.
4. Deliverable requirement: PDF/Docx/Markdown/file output.
5. Full-project mode and resume/ledger/merge requirements.
6. Choice Exam Mode compression rules.
7. Real-time visibility/open-artifact requirement when requested by the user.
8. Default Answer Style.

If the user requests both Choice Exam Mode and PDF/reference-heavy output, use Choice Exam Mode for per-question explanation density, but keep PDF structure, ledger, source markers, QA, and final review tables.

## Answer Book vs Review Book Mode

Default mode is `answer_book_mode`: original questions + answers + explanations + indexes.

Use `review_book_mode` only when the user explicitly requests systematic review material, textbook-replacement notes, chapter-based explanation, or deep knowledge reconstruction. In review mode, still keep the original question ledger and per-question answer trace; do not let review notes replace answer verification.

## Choice Exam Mode

Enter Choice Exam Mode when the user says `考试只考选择题`, `只要选择题解析`, `刷题用`, `考前用`, or equivalent. Also enter it when the input is mostly A1/A2/B1 choice exam items.

Goal: help score choice-question exams quickly and reliably. This mode does not replace textbooks; it gives high-density exam explanations.

Rules:

- Preserve original question, options, answer, key explanation, wrong-option analysis, and one memory sentence.
- Default length per question: about 300-600 Chinese characters; complex questions may be longer.
- Use the existing study-guide answer-card style. Do not force the nine-label structure unless the question is complex or the user requests it.
- Do not write encyclopedia-style expansions or paste large textbook passages for every item.
- Only add mechanisms, differentials, traps, and memory points that directly help answer this question.
- Every option should be named at least once; wrong-option analysis may be merged naturally in prose.
- If references are insufficient, keep the Core Rule marker: `上传教科书中未检索到明确对应内容，本解析根据医学通用教材知识补充，建议人工核对。`

Default structure:

```text
【原题】
题干和选项

答案：X. 选项原文

第 N 题：一句话指出本题正确答案和核心判断。

1-3 段解释题干关键词、正确项机制、错误选项排除和一句话记忆。
```

## Core Rule

Prefer uploaded textbooks and user-provided materials over model memory. If a claim cannot be tied to an uploaded source or a clearly named authoritative supplement, label it:

`上传教科书中未检索到明确对应内容，本解析根据医学通用教材知识补充，建议人工核对。`

Never invent page numbers, chapters, standards, dosages, thresholds, mechanisms, or source names.

Do not treat ChatGPT/GPT web answers as evidence. The current Codex model may draft explanations, but final answers must be checked against uploaded textbooks or authoritative sources. If the user explicitly asks to use a logged-in web ChatGPT session and browser tools are available, use it only as a drafting aid; re-check every medical claim against sources before delivery.

## Provider Preference and Source Extraction Boundary

Source extraction and provider generation are separate steps.

- Extracting original questions, original answers, textbook passages, or original `试题分析` from uploaded/OCR materials counts only as evidence retrieval.
- A question is not complete if its explanation is missing, only a bare answer, a placeholder such as `原书 OCR 中未定位到展开的试题分析`, or a generic memory sentence.
- If a question already has a real, source-backed explanation from uploaded/OCR materials, it can be delivered without DeepSeek rewriting.
- If a question lacks a real explanation after source retrieval and `DEEPSEEK_API_KEY` exists, try DeepSeek first to generate or repair that explanation.
- If DeepSeek fails, do not silently hide it. Log the error, print `DeepSeek failed, fallback to GPT.`, then fall back to GPT/current-model unless the user explicitly requested DeepSeek-only.
- Final outputs must report provider usage counts, for example: `原书解析 N 题，DeepSeek 补充 M 题，GPT fallback F 题，人工核对 K 题`.

## Real-Time Visibility and Open Artifacts

When the user asks for `实时展示`, `实时输出`, `打开`, `边跑边看`, or similar:

- Do not run long generation silently, but prefer PowerShell/terminal progress and file logs over repeated Codex chat messages.
- Before each batch or micro-batch, print one terse PowerShell/console line with provider, model, batch/range, completed/total count, and output file being updated.
- Keep Codex chat updates sparse: announce start, meaningful milestones, blockers, and final paths. Do not stream every question or every progress line into chat.
- Do not rely on Codex chat to automatically tail files. If the user wants to watch the run, give a real command such as `Get-Content -Wait logs\progress.md` or `Get-Content -Wait logs\provider_log.md`.
- Maintain stable status files: `logs/progress.json` for machine-readable state and `logs/progress.md` for human-readable status. They must show stage, current batch, current question when known, completed/total, failed reason, and next action.
- Streaming provider text is only a visibility feature. The reliable main path for large projects is recoverable micro-batch generation with checkpoint, ledger, QA, and manifest updates after each completed unit.
- Prefer segmented fallback for long jobs and show progress after every completed micro-batch. Use `--stream` only when chunk output is verified and does not weaken recoverability.
- Flush partial Markdown/JSONL/log output to disk after each completed micro-batch. Never wait until the full book is finished to create the first readable artifact.
- Maintain a visible progress log such as `logs/provider_log.md` or `logs/progress.md` with timestamps, provider name, model, question range, status, and saved file path.
- If the user wants to monitor progress, point them to the terminal/log file instead of pasting long progress into the conversation.
- If the user explicitly asks to open the result, open or display the generated artifact with the available app/browser/file-viewing tool after it is created, and still provide clickable final paths.
- If opening a GUI/file viewer requires approval or is unavailable, state that clearly and provide the exact artifact path plus the latest verified status.
## Provider Runtime

When code execution is part of the workflow, use `scripts/provider_runtime.py` as the minimal provider boundary for generating batch explanation text. Do not rewrite the pipeline around it.

If `scripts/provider_runtime.py` does not exist, create the smallest compatible runtime that supports the documented CLI flags, provider selection, segmented fallback, checkpoint update, ledger helpers, and cleanup. If it already exists, patch it minimally and preserve existing public behavior.

Provider choice:

- If `DEEPSEEK_API_KEY` exists, print `Using provider: deepseek` and use DeepSeek for the explanation body.
- If `DEEPSEEK_API_KEY` is missing, print `Using provider: gpt` and keep the existing GPT/current-model flow.
- Read `DEEPSEEK_MODEL` from the environment; default to `deepseek-v4-flash`.
- DeepSeek uses OpenAI-compatible `base_url = "https://api.deepseek.com"`, `temperature = 0.2`, `timeout = 120`, and `max_retries = 3`.
- Never hard-code API keys.
- If DeepSeek fails, log the error to `logs/provider_log.md`, print `DeepSeek failed, fallback to GPT.`, and continue with GPT/current-model flow.
- For uncertain or high-risk questions, enable DeepSeek thinking mode before the final answer: add `{"thinking": {"type": "enabled"}}` and `{"reasoning_effort": "high"}` to the OpenAI-compatible request.
- Treat a question or batch as high-risk when it contains `待核验`, `需人工核验`, `不确定`, source conflict, missing local references, guideline/drug/dosage/diagnostic-standard wording, or likely changing clinical standards.
- Use thinking mode to improve the final answer, but do not paste raw chain-of-thought into the delivered study material. Deliver the final explanation, source notes, and uncertainty markers only.

Local knowledge base:

- If the project has `knowledge_base/`, retrieve relevant `.txt` and `.md` snippets for each batch before generating explanations.
- Do not load the whole directory into context.
- Extract keywords from the current batch, choose high-overlap snippets, and keep the default total reference length around 3000-6000 Chinese characters.
- Write retrieval details to `logs/retrieval_log.md`.
- Add the retrieved text to the generation prompt under:

```text
【参考资料】
{retrieved_context}

请优先依据参考资料和原题答案进行解析。
如果参考资料不足，再根据医学知识推理。
如果存在不确定或冲突，标注“需人工核验”。
```

- If nothing relevant is found, use `未检索到额外参考资料` and continue.
- If original answers conflict with retrieved context, mark `需人工核验`; do not force certainty or invent textbook sources.

Web search gate:

- Default config is `enable_web_search: false`.
- The minimal config file is `question_bank_config.json` with `{"enable_web_search": true}` or `question_bank_config.yaml` with `enable_web_search: true`.
- Only consider web search when enabled and when local knowledge is missing, the provider is uncertain, or the question involves potentially changing guidelines, drug use, dosage, diagnosis, or treatment standards.
- Do not web-search every question.
- Log web-search decisions or results to `logs/web_reference_log.md`.
- If web search fails, continue and mark uncertain items `需人工核验`.

## Provider Capability Fallback

Runtime should use capability detection instead of assuming full streaming support.

Reliable path:

- For large projects, default to segmented non-streaming generation: split logical batches into micro-batches, save each completed micro-batch, update checkpoint/progress, then continue.
- This path is the source of recoverability. If a request stalls, the next run resumes from the first unfinished micro-batch or question instead of restarting verified work.
- Streaming may be enabled with `--stream` for visible chunks, but only when streaming has passed tests and the partial file, checkpoint, progress file, and abort handling still work.

Streaming visibility path:

- If streaming requires a major rewrite or has not been verified, do not use it for production generation.
- If streaming is used, it must print chunks in real time, flush partial output, respect `logs/abort.flag`, and never mark a batch complete until deterministic QA passes.
- If streaming stalls, falls behind, or hides errors, switch to segmented non-streaming and log the reason.

Do not claim full streaming support unless it is actually implemented and tested.

## Interrupt and Resume Runtime

When using `scripts/provider_runtime.py` to generate batch explanation text:

- Support `--resume`, `--batch-size auto`, `--micro-batch-size 10`, `--exam-mode`, and `--abort-file logs/abort.flag`.
- Default to segmented recoverable generation. `--stream` is explicit and only for visible chunk output.
- Keep `--no-stream` as an explicit spelling of the default recoverable path.
- In segmented mode, write each completed micro-batch to disk before starting the next micro-batch.
- Never delete partial files after failure, timeout, or interruption.
- Save QA-passed batches to `outputs/batches/{batch_id}.done.md`.
- Create missing runtime directories: `logs/`, `outputs/`, `outputs/ledger/`, `outputs/qa/`, `outputs/manifest/`, `outputs/partial/`, `outputs/batches/`, `outputs/merged/`, `outputs/final/`.
- Maintain `logs/checkpoint.json` with at least `mode`, `last_completed_batch`, `last_completed_question_id`, `current_active_partial_file`, `next_question_id`, `updated_at`, and `status`. Write it atomically so a concurrent or interrupted run does not leave an empty JSON file.
- Maintain `logs/progress.json` and `logs/progress.md` with stage, current batch, current question when known, completed/total, failed reason, and next action.
- `updated_at` belongs only in checkpoint/log files; never insert it into the prompt fixed prefix.
- If thinking mode and streaming conflict for a provider, use segmented non-streaming fallback and log the reason.

## Abort Control

Stop safely on Ctrl+C, `KeyboardInterrupt`, SIGINT, provider timeout, network error, DeepSeek API failure when no safe fallback is available, `ABORT_GENERATION`, or `logs/abort.flag`.

On abort:

1. Stop current stream.
2. Keep the partial file.
3. Update checkpoint/ledger so the batch is `中断可续跑`.
4. Log the reason in `logs/provider_log.md`.
5. Report the last complete question ID when known.
6. Do not mark the batch complete.
7. Do not start the next batch.

## Resume Control

At startup, inspect the question ledger, `outputs/manifest/verified_batches.jsonl`, `outputs/partial/`, `logs/checkpoint.json`, and the latest verified merge file.

- Skip `.done.md` batches that passed QA.
- If `.partial.md` exists, scan for the last complete question ID and continue from the next unfinished item.
- If a partial file is broken, preserve it and regenerate only the unfinished remainder.
- Do not rewrite QA-passed old batches.
- If the user changes batch size, apply the new size only to the unfinished range. Do not repartition, rename, regenerate, or drop already verified batches.
- Mixed batch history is valid: a project may contain early 20-question batches and later 100-question batches.
- Interpret `100题一批` during a resumed project as `from the current next pending question, continue in 100-question batches`, not as permission to restart the previous range.
- Merge only from the verified manifest or the latest verified merge file; do not rebuild from raw old batches and reintroduce repaired errors.

## Question Ledger JSONL Schema

The canonical question ledger is always JSONL, not Markdown, CSV, XLSX, or a prose table.

- Fixed path: `outputs/ledger/question_ledger.jsonl`
- Encoding: UTF-8
- Shape: one JSON object per line, one current record per question.
- Key uniqueness: `qid` must be unique. Do not keep multiple current rows for the same `qid`.
- Historical changes, if needed, go to `outputs/ledger/question_ledger_history.jsonl`; history does not drive resume, merge, QA, or statistics.
- Review tables in the PDF/Markdown are derived from the JSONL ledger; they are not the canonical ledger.
- Do not put the whole ledger into the prompt fixed prefix. For a batch prompt, include only the relevant batch rows in the dynamic payload when needed.

Required fields and types:

```json
{
  "qid": "string, stable non-empty id such as IM-0001",
  "original_number": "string|null",
  "source_file": "string|null",
  "source_page": "integer|null",
  "type": "A1|A2|A3/A4|B1|判断题|填空题|名词解释|简答题|病例分析|问答题|其他",
  "stem": "string",
  "options": {"A": "string"},
  "provided_answer": "string|null",
  "final_answer": "string|null",
  "evidence_status": "not_started|retrieved|missing|conflict|external_needed|verified|manual_review",
  "evidence_level": "A|B|C|D|E",
  "explanation_status": "not_started|drafted|qa_passed|needs_repair|manual_review",
  "qa_flags": ["string"],
  "duplicate_of": "string|null",
  "created_at": "ISO-8601 string",
  "updated_at": "ISO-8601 string"
}
```

Rules:

- `options` is an object keyed by option letter for choice questions, for example `{"A":"...","B":"..."}`. For non-choice questions, use `{}`.
- `provided_answer` records the uploaded/original answer when present; `final_answer` records the checked answer after evidence review.
- `evidence_level`: A = uploaded textbook exact support; B = uploaded courseware/exam scope support; C = authoritative guideline or official external source; D = general medical knowledge inference; E = conflict, OCR unclear, or insufficient evidence. D/E items must appear in the manual-review list.
- If a question is duplicated, keep its own row, set `duplicate_of` to the first complete `qid`, and keep `explanation_status` as `manual_review` or `qa_passed` only after the duplicate relationship is checked.
- `qa_flags` must use short machine-checkable strings such as `ocr_unclear`, `answer_conflict`, `source_missing`, `needs_guideline_check`, `duplicate`, `similar_question`, `mixed_subject`.
- Resume, merge, QA, and statistics must read `question_ledger.jsonl`; a Markdown overview table is only a rendered report.

## Extraction QA and Source Repair

Do not wait until explanation QA to discover that the question bank itself is broken. Full-project mode must run this loop before generation:

```text
extract_questions -> qa_extraction -> repair_from_source -> update_ledger -> generate_explanations
```

Extraction QA checks:

- Choice options are structurally complete and keyed by option letter. For standard medical A/B/C/D/E questions, missing option letters are issues.
- The provided or final answer letter maps to an existing option.
- B1/B-type questions carry the shared option set into every subquestion.
- The stem does not contain the next question, the previous answer, a page header, learning objective, content summary, watermark, or source-site noise.
- The stem is not suspiciously short, suspiciously long, or dominated by OCR artifacts.
- OCR-unclear characters, replacement glyphs, unreadable units, and broken option labels are preserved as uncertainty markers instead of guessed.
- Original chapter, original question number, `source_file`, and `source_page` are retained whenever available so repairs can go back to the source.

Write extraction issues to:

```text
outputs/qa/extraction_issues.jsonl
```

Each issue should include `qid`, `issue_type`, `severity`, `source_file`, `source_page`, `original_number`, `message`, `repair_status`, `repair_note`, and `created_at`.

Repair rules:

- For PDF sources, locate the issue using `source_page`, nearby page range, bookmark/chapter, original question number, and keywords from the stem/options.
- For DOCX/Markdown/TXT sources, locate by chapter heading, original question number, and unique keywords.
- If the source can repair the row, update `question_ledger.jsonl` and append the before/after repair record to `outputs/ledger/question_ledger_history.jsonl`.
- If the source cannot resolve the issue, keep the row, set appropriate `qa_flags`, and mark answer/evidence/explanation status for manual review. Do not hide the uncertainty by producing a confident explanation.

## Resume File Lifecycle and Cleanup

断点续跑文件必须有明确生命周期，不能无限累积。

### Partial Files

`partial` 文件只代表正在生成或中断后可恢复的临时 batch。

- 保存位置：`outputs/partial/`
- 命名示例：`outputs/partial/批次023_IM-1901-2000.partial.md`
- 同一个 batch 同一时间只能有一个 active partial 文件。
- 重试同一个 batch 时，复用同名 partial，不能反复创建多个副本。
- 如果需要保留旧 partial，移动到 `outputs/archive/partial_failed/`，并在文件名中加入失败原因或时间戳。
- QA 通过并生成对应 `.done.md` 后，默认删除该 batch 的 partial。
- 只有用户配置 `keep_partial_after_success=true` 或使用 `--keep-partial-after-success` 时，才把成功 partial 归档到 `outputs/archive/partial_passed/`。
- `outputs/partial/` 只应保留当前未完成、可续跑的 batch partial，不作为历史仓库。

### Done Batch Files

`.done.md` 是 QA 通过后的长期资产。

- 保存位置：`outputs/batches/`
- 命名示例：`outputs/batches/批次023_IM-1901-2000.done.md`
- 只有 QA 通过的 batch 才能写入 `.done.md`。
- `.done.md` 不应被 partial 覆盖。
- 如果重跑同一 batch，旧 `.done.md` 必须先移动到 `outputs/archive/batches_replaced/`，不能直接覆盖。
- 合并文件只能读取 `.done.md`，不能读取 `.partial.md`。

### Verified Manifest

Final merge is driven by a manifest, not directory scanning.

- Fixed path: `outputs/manifest/verified_batches.jsonl`.
- Add one row only after batch QA passes.
- Minimum fields:

```json
{
  "batch_id": "批次023_IM-1901-2000",
  "range_start": "IM-1901",
  "range_end": "IM-2000",
  "question_count": 100,
  "batch_file": "outputs/batches/批次023_IM-1901-2000.done.md",
  "qa_report": "outputs/qa/批次023_IM-1901-2000.json",
  "status": "qa_passed",
  "verified_at": "ISO-8601 string"
}
```

Rules:

- `merge_verified` reads only manifest rows with `status: qa_passed`.
- Listed `batch_file` must be a `.done.md` file and must exist.
- Do not include `.partial.md`, micro-batch fragments, old replaced batches, failed batches, or unverified `.done.md` files.
- The manifest order is the merge order. Do not infer order from filenames when the manifest exists.
- Final delivery is based on verified range, not on whatever files happen to be present under `outputs/batches/`.

### Checkpoint Files

Checkpoint 使用单文件覆盖更新，不要创建多个 checkpoint 文件。

- 固定路径：`logs/checkpoint.json`
- 最少字段：

```json
{
  "last_completed_batch": "",
  "last_completed_question_id": "",
  "current_active_partial_file": "",
  "next_question_id": "",
  "updated_at": "",
  "status": "running|interrupted|completed|failed"
}
```

- 每完成一道题或一个 batch 后更新 `logs/checkpoint.json`。
- `checkpoint.json` 只保留当前最新状态。
- 如需历史记录，写入 `logs/checkpoint_history.jsonl`，每行一条 JSON，便于排查。
- `checkpoint_history.jsonl` 不参与续跑判定，也不参与 prompt 构建。

### Logs

`logs/` 可以增长，但必须可控。

- 建议日志：`logs/progress.json`、`logs/progress.md`、`logs/provider_log.md`、`logs/retrieval_log.md`、`logs/web_reference_log.md`、`logs/qa_log.md`、`logs/checkpoint.json`、`logs/checkpoint_history.jsonl`。
- `logs/progress.json` and `logs/progress.md` are current status files, not append-only history. They may be overwritten atomically on each state update.
- 日志只写运行信息，不要写入 prompt fixed prefix。
- 单个 `.md` 日志超过 5MB 时自动轮转，例如 `logs/provider_log.md` -> `logs/archive/provider_log.001.md`。
- `logs/archive/` 默认保留最近 10 个轮转文件。
- 旧日志不参与生成 prompt，除非用户明确要求排查问题。

### Archive Directories

需要归档时自动创建：

- `outputs/archive/`
- `outputs/archive/partial_failed/`
- `outputs/archive/partial_passed/`
- `outputs/archive/batches_replaced/`
- `logs/archive/`

默认清理策略：

- QA 通过后的 partial：删除。
- 失败 partial：保留最近 5 个，其余删除或压缩。
- 被替换的 done batch：保留最近 3 个版本。
- `checkpoint.json`：永远只保留一个当前文件。
- `checkpoint_history.jsonl`：可保留，但不参与续跑判定。
- `logs/archive/`：默认保留最近 10 个轮转日志。

### Startup Cleanup

每次启动 `scripts/provider_runtime.py` 时先执行轻量 cleanup：

1. 扫描 `outputs/partial/`。
2. 如果某个 partial 已经有对应 `.done.md`，删除该 partial。
3. 如果同一个 batch 有多个 partial，只保留最新且最完整的一个，其余移动到 `outputs/archive/partial_failed/`。
4. 如果 `checkpoint.json` 指向的 partial 不存在，则根据 `outputs/batches/` 和 ledger 重新计算 `next_question_id`。
5. 如果 `outputs/partial/` 中存在多个不同 batch 的 active partial，优先恢复 checkpoint 指向的 batch，其余标记为 orphan partial 并移动到 archive，除非用户指定 `--resume-all`。

### CLI Flags

`scripts/provider_runtime.py` 支持：

- `--cleanup`
- `--micro-batch-size 10`
- `--keep-partial-after-success`
- `--max-failed-partials 5`
- `--max-replaced-batches 3`
- `--max-archived-logs 10`

默认运行时自动 cleanup，不需要用户手动清理。

Default command, using recoverable segmented generation:

```powershell
python scripts/provider_runtime.py --batch-size auto --micro-batch-size 10 --resume --cleanup
```

Equivalent explicit non-streaming command:

```powershell
python scripts/provider_runtime.py --batch-size auto --micro-batch-size 10 --no-stream --resume --cleanup
```

Optional visible chunk command when streaming is verified:

```powershell
python scripts/provider_runtime.py --batch-size auto --stream --resume --cleanup
```

Final QA command:

```powershell
python scripts/qa_final.py --project-root . --input outputs/merged/verified_merged.md
```

Key principle: `outputs/partial/` is temporary resumable state, `logs/checkpoint.json` and `logs/progress.json` are current state, `outputs/qa/` is machine QA evidence, `outputs/manifest/verified_batches.jsonl` is the merge whitelist, `outputs/batches/` is QA-passed stable output, `outputs/merged/` is merged output, and `outputs/final/` is final delivery. Do not put `partial` files, `checkpoint_history`, `logs/archive`, or unverified old batches into prompts.

## Staged Acceptance Levels

If a `tests/` directory does not exist, create minimal pytest-compatible tests under `tests/`. Do not only document test names. Acceptance levels are valid only when the tests exist and pass.

Level 1 minimal acceptable implementation is accepted only when these checks pass:

- `quick_validate.py` passes for the skill directory.
- `test_auto_batch_size` passes, proving Adaptive Batch Sizing is executable logic or explicitly documented.
- `test_fixed_prefix_and_dynamic_payload` passes, proving Prompt Cache Maximization keeps fixed prefix separate from dynamic batch payload.
- `Lightweight Direct Mode`, `Full Project State Machine`, `Provider Capability Fallback`, `Question Ledger JSONL Schema`, and `Extraction QA and Source Repair` exist in `SKILL.md`.
- `test_cli_defaults_to_segmented_and_can_enable_stream` passes, proving long jobs default to recoverable segmented generation and `--stream` is explicit.
- `test_resume_interrupt_preserves_completed_micro_batch` passes, proving an interrupted segmented non-streaming run does not delete or overwrite the completed micro-batch and leaves `checkpoint.next_question_id` pointing at the first unfinished micro-batch.
- A Ctrl+C or `KeyboardInterrupt` test must show completed micro-batch `.done.md` files remain on disk.

Level 2 improved implementation is accepted only when Level 1 passes plus:

- `test_partial_checkpoint_and_abort_helpers` passes, proving `logs/checkpoint.json` is a single current state file and `checkpoint_history.jsonl` is separate history.
- `test_cleanup_removes_successful_partial` passes, proving `outputs/partial/` does not retain a partial after its matching `.done.md` exists.
- `test_finalize_archives_replaced_done_and_cleans_partial` passes, proving a rerun does not overwrite an old `.done.md` without archiving it first.
- `test_keep_successful_partial_after_success` passes, proving successful partial retention is controlled by explicit configuration.
- `test_question_ledger_schema_jsonl` passes, proving `outputs/ledger/question_ledger.jsonl` is JSONL with the fixed field order and not a Markdown table.
- `test_question_ledger_rejects_duplicate_qid` passes, proving the canonical ledger cannot contain duplicate current `qid` rows.
- `test_merge_reads_done_only` passes, proving merge inputs come only from `outputs/batches/*.done.md`, never from `.partial.md`.
- `test_checkpoint_and_progress_are_stable_json` passes, proving checkpoint/progress state survives empty JSON and writes stable `progress.json` / `progress.md`.
- `test_extraction_qa_writes_issues_and_history` passes, proving extraction QA issues and ledger repair history are recorded before generation.
- `test_verified_manifest_merge_ignores_unlisted_done_and_partial` and `test_verified_manifest_required_for_merge` pass, proving final merge uses the verified manifest instead of scanning old `.done.md`.
- `test_run_final_qa_report_catches_residue_and_missing_qid` passes, proving `qa_final` catches duplicate headings, template residue, and missing expected IDs.
- `test_log_rotation_keeps_archived_logs` passes, proving archived logs are bounded.

Level 3 full implementation is accepted only when Level 1 and Level 2 pass plus all streaming-specific tests exist and pass:

- A real provider or mocked HTTP streaming test proves `stream=true` is sent to the provider and chunks are printed in real time.
- A chunk-flush test proves partial output is flushed to disk every 1-3 seconds or every received chunk, whichever is easier to verify.
- An abort-flag streaming test proves `logs/abort.flag` stops generation without deleting already flushed partial text.
- Deterministic runtime QA stream tests cover repeated heading, outside-assigned-range output, and non-answer-text hard failure.
- A provider capability test proves the runtime falls back to segmented non-streaming when streaming is unavailable or unverified.

Do not report Level 3 support unless it is genuinely implemented and tested.

## Prompt Cache Maximization Protocol

Split prompts into two layers.

Layer 1: cacheable fixed prefix. Keep it byte-stable unless the skill version changes. It may contain role definition, answer style, output schema, anti-slop rules, QA requirements, fixed few-shot examples, uncertainty rules, and source rules. It must not contain current time, file paths, batch ID, question count, ledger state, retrieval logs, project summaries, OCR filenames, random IDs, or previous-batch summaries.

Layer 2: dynamic batch payload. Put all changing content after the fixed prefix in this exact order:

```text
---DYNAMIC_BATCH_PAYLOAD_START---

【本批题目范围】
{batch_id_or_question_range}

【参考资料】
{retrieved_context_or_未检索到额外参考资料}

【原题与原答案】
{batch_questions}

【本批输出要求】
只输出本批题目的解析正文。不要重述系统规则。不要输出未请求的项目说明。

---DYNAMIC_BATCH_PAYLOAD_END---
```

Retry with the same fixed prefix and dynamic payload. If a retry needs correction, append that correction to the dynamic payload, not the fixed prefix. Keep knowledge retrieval deterministic and sorted; do not depend on filesystem traversal order. Do not load the whole knowledge base. Default retrieved context for clean choice batches: 1500-3000 Chinese characters; high-risk or conflicted batches may use 3000-6000.

## Runtime QA During Generation

Runtime QA should use simple deterministic or heuristic checks, not an AI self-judgment loop.

Allowed checks:

- Expected question heading appears.
- Question IDs are in the assigned range.
- No duplicated heading.
- Output language remains mostly Chinese.
- Each completed question contains an answer marker such as `答案：`.
- Each completed question contains the original question marker or preserved stem.
- Completed output does not contain obvious project commentary like `我将继续处理下一批`.
- Output does not start explaining a question outside the assigned range.

Do not require semantic drift detection unless a separate judge model is implemented.

Abort only on hard failures:

- Repeated same question heading.
- Model starts writing outside assigned range.
- Output is clearly not the requested answer text.
- API/network failure.
- User interrupt.
- Abort flag exists.

For softer issues such as weak option analysis or vague explanation, do not abort during streaming or segmented fallback. Let the batch finish, then catch it in normal Batch QA Checks and repair afterward.

After each completed micro-batch or streamed question, append to partial output, update checkpoint metadata, record the last complete unit when practical, and run only the deterministic checks above.

## External Authority Fallback

If uploaded textbooks and course materials do not contain enough evidence for a question, search for authoritative medical sources when search/browser tools are available.

Source priority:

1. Official or society guidelines/consensus: national health authorities, 中华医学会/专业学会, ASA, ESAIC, AHA, ACC, ESC, NICE, WHO, CDC, IDSA, NCCN, ESMO, or equivalent specialty bodies.
2. Drug labels, pharmacopeias, official prescribing information, or regulatory agency material.
3. Peer-reviewed reviews, systematic reviews, clinical trials, or PubMed-indexed papers.
4. Reputable textbooks or medical reference works when primary guideline evidence is absent.

Rules:

- Do not use random blogs, exam-site answer dumps, unsourced forum posts, or SEO medical pages as authority.
- Name the external source in the answer: organization/title/year or webpage title, plus link when available.
- Mark external material as `教材外补充` or `指南补充`.
- If external sources disagree, state the disagreement and choose the source closest to the exam context.
- If no reliable source is found, write `未检索到可靠来源，建议人工核对` rather than forcing an answer.

## Quality Priority

Do not save effort by weakening the answer. Concise means dense and useful, not cheap.

- Do not skip textbook retrieval because the answer "looks obvious".
- Do not skip option analysis because the correct answer is known.
- Do not replace reasoning with a generic memory sentence.
- Do not batch many questions into shallow explanations just to finish faster.
- Do not hide uncertainty. If evidence is missing, OCR is unclear, or two sources conflict, mark it for manual review.
- Spend the needed work on source checking, mechanism explanation, distractor comparison, and final QA before delivering.

## Large Batch Anti-Degradation Protocol

Use this protocol for large question banks, especially when there are more than 30 questions, mixed file sources, OCR input, or a requested PDF.

1. Start with a question ledger, not direct final writing.
   - Use the fixed JSONL ledger at `outputs/ledger/question_ledger.jsonl`.
   - Track every question with the exact fields and status enums from Question Ledger JSONL Schema.
   - Do not let any question disappear because the batch is large.

2. Do a style calibration pass.
   - Fully write 2-3 representative questions first.
   - Match the default answer-card style: answer first, mechanism next, distractors compared naturally, one memory sentence.
   - Use that calibrated style for the rest of the batch.

3. Process in small batches.
   - Default batch size: 10-20 straightforward choice questions.
   - Use 5-10 questions when sources are hard, OCR is noisy, or questions are cases/operations/drugs.
   - After each batch, update the ledger before continuing.

4. Do not compress unfinished work into shallow answers.
   - If context, time, source access, or tool limits are running low, finish the current batch cleanly and leave the rest as `未处理`.
   - Never turn the remaining questions into one-line answers just to claim the full set is done.
   - It is better to deliver `已完成 40/120，剩余 80 未处理` than to deliver 120 weak explanations.

5. A question is complete only if it has all required parts.
   - Original question preserved.
   - Correct answer or explicit uncertainty marker.
   - Mechanism/rule explaining why the answer is true.
   - Every distractor named at least once, with a concrete reason or a natural grouped comparison.
   - Source marker: textbook source, guideline supplement, or manual-review flag.
   - One concise memory/exam judgment sentence unless the question type makes it inappropriate.

6. Run a batch audit before moving on.
   - Spot-check at least 2 questions per batch.
   - Check for repeated template sentences, missing distractors, unsupported textbook sources, and vague phrases like `与题干不符` without the exact mismatch.
   - If one sampled answer fails, repair the whole batch pattern before continuing.

## Adaptive Batch Sizing

Do not use a fixed 100-question batch for every scenario. Choose batch size by mode, risk, previous output size, and QA stability.

- Choice Exam Mode with clean, regular A1/A2/B1 questions and existing answers: default 100 questions.
- If the previous batch output exceeds 90k tokens: next batch 60 questions.
- If the previous batch has format drift, missing questions, repeated templates, or missing option analysis: next batch 40-60 questions.
- If questions include `待核验`, `需人工核验`, uncertainty, drug dosage, diagnostic standards, guidelines, numerical thresholds, case contamination, or OCR noise: 10-20 questions.
- Reference-heavy answer-book mode with stricter citations: default 40-60 questions.
- Complex A3/A4, case analysis, operations, imaging, or drug-mechanism questions: default 10-20 questions.
- Target dynamic input per batch: 15k-40k tokens.
- Target Choice Exam Mode output per batch: 40k-90k tokens.
- Hard stop before expected output exceeds 110k tokens.
- If token estimation is not available, adjust by previous actual output length.

## Continuous Batch and Merge Mode

Enter this mode automatically for large question-bank projects. Also enter it when the user says `继续写`, `100题100题写`, `写完自检然后下一批`, `每次合并之前内容`, `循环到写完`, or similar.

1. Establish the full range and progress before writing.
   - Confirm total question count and stable IDs such as `IM-0001` to `IM-2153`.
   - Track the current completed range, pending range, duplicate/similar count, and `待核验` count.
   - Do not write only the current batch while losing the global progress state.

2. Use batch files and verified merge files.
   - Use Adaptive Batch Sizing; 100-question batches are only for clean Choice Exam Mode.
   - A batch-size change affects only the pending range after the current verified manifest. Do not reorder or regenerate QA-passed batches.
   - Merge scripts must not filter by the current batch size. A valid final project may mix 20-question, 40-question, and 100-question verified batches.
   - Save each batch as a separate file such as `批次023_IM-1901-2000.md`.
   - After batch QA passes, save it as `.done.md`, add it to `outputs/manifest/verified_batches.jsonl`, and append it to the previous verified merge file, such as `合并_IM-0001-1900.md` -> `合并_IM-0001-2000.md`.
   - Always merge from the manifest/latest verified merge file, not by rebuilding from raw old batches, so corrected old errors do not return.
   - Never let old partial files, micro fragments, replaced batches, or unlisted `.done.md` files enter the final merge.
   - Final full output should be named clearly, such as `全量_IM-0001-2153.md`.

3. Continue automatically after a clean batch.
   - If the user requested continuous processing, do not ask after every batch.
   - Stop only for a real blocker: missing source file, unreadable OCR preventing extraction, irreconcilable answer source conflict, write/merge failure, or explicit user pause.

4. Preserve out-of-scope or mixed-subject questions.
   - Do not delete obstetrics, pediatrics, pathology, biochemistry, surgery, public-health, or other mixed-in questions just because the main bank has another subject title.
   - Mark `本批混入其他科目` when relevant, but still preserve and explain the question.

## Batch QA Checks

Before merging any batch, run deterministic checks where possible and repair failures before proceeding.

Hard checks:

- Question count: heading count such as `^## IM-` equals the expected batch size, or the known final remainder.
- Memory sentence count: `【一句话记忆】` count equals the batch question count unless a non-choice format explicitly omits it.
- Original question count: every question has non-empty `【原题】` content, allowing old formats where the stem starts on the next line.
- Answer format: final answer must not be a bare letter like `【正确答案】C`; use `C. 选项原文`, or `待核验（原题标答：C）` when the option cannot be restored.
- Answer consistency: `答案：X. 选项原文`, the final summary sentence, and ledger `final_answer` must match.
- Reverse-question detection: questions containing `不正确`, `错误`, `不包括`, `除外`, `不是`, or equivalent wording must explicitly state the reverse-question logic and identify the false/excluded option.
- If ledger `provided_answer` differs from `final_answer`, the explanation must contain `原标答`, `改判理由`, and `需人工核验` unless a reliable source fully resolves the conflict.
- Template residue count is zero for phrases such as `属于干扰项`, `需核对其适用条件`, `本题其他选项要么`, `不能同时解释题干关键词`, `本题按题干关键线索`, `缺少对应的特异性线索`.
- Watermark/source-noise residue count is zero for strings such as `版权所有`, `傲视`, `examda`, `考试大`, `资料来源`, and stray section headers like `第三部分`, `填空题`, `多选题`, `单选题`, `名词解释`, `病例分析` unless they are genuine preserved original-question text.

Sampling checks:

- Inspect all high-risk questions in the batch: `待核验`, OCR-symbol noise, suspected串题, answer conflicts, numerical thresholds, dosages, staging, diagnostic standards.
- For each sampled question, verify: answer mechanism, reverse-question error point, distractor comparison, source marker, and no fake certainty.
- If a sampled problem reveals a pattern, repair the whole batch generation rule and scan the full batch; do not only patch that one question.

Merged-file checks:

- Total question count equals the merged range.
- `【一句话记忆】` count equals total completed questions unless justified.
- Template residue and watermark/source-noise residue are zero.
- First question, current batch first question, and current batch final question can all be found.
- Final full output reports total recognized questions, completed questions, duplicate/similar questions, `待核验` questions, and any unreadable/OCR-blocked questions.
- Before final delivery, run `scripts/qa_final.py` or the equivalent deterministic QA helper and save `outputs/qa/final_qa.json`.

Core rule for continuous work: better to leave a question as `待核验` or `未处理` than to package an unreliable answer as certain.

## Default Answer Style

Default to a compact "study-guide answer card" style. Make it feel like a good teacher explaining the question after class: direct, concrete, and mechanism-first. Do not make every question look like a form with nine labels unless the user explicitly requests that format.

For choice questions, prefer this shape:

```markdown
【17-A1-8】【A1】下列麻醉性镇痛药中，作用时效最短的是 A. 羟考酮 B. 阿芬太尼 C. 芬太尼 D. 舒芬太尼 E. 瑞芬太尼
答案：E. 瑞芬太尼

第8题：作用时效最短的麻醉性镇痛药是 E 瑞芬太尼。

瑞芬太尼的特殊点是被血浆和组织中的非特异性酯酶快速水解，不主要靠肝肾清除，所以起效快、消退快、几乎不蓄积。持续泵注很久，停药后也能较快恢复，适合短小手术、精细控制刺激反应、TCI/TIVA 维持。

阿芬太尼也是短效，但仍不如瑞芬太尼短；芬太尼、舒芬太尼脂溶性高，组织再分布明显，作用持续更久；羟考酮主要用于术后镇痛和内脏痛，不是“最短效”那个。

所以这题不是单纯背“瑞芬太尼短”，而是记机制：瑞芬太尼 = 酯酶水解 = 停药快醒 = 最短效阿片。
```

Keep the feel:

- Start with the answer in one sentence. No long setup.
- Use 2-4 short paragraphs after the answer.
- Explain the mechanism that makes the answer true.
- Compare distractors in natural prose when a full A/B/C/D/E list would be repetitive.
- Still name every distractor at least once unless the question has no distractors.
- End with a sharp memory sentence: `所以这题不是背 X，而是记 Y。`
- Put textbook source nearby when making a sourced PDF: `教材来源：上传教科书《书名》第 X 章/节，页码或小节。`

Use the fully labeled structure below only when:

- the user asks for strict template output;
- the question is complex enough that paragraphs would hide the reasoning;
- building a formal PDF where source, index, and review tables must be machine-checkable.

## OCR Normalization Rules

For OCR-derived question banks, normalize before answering:

- If the original question number is missing, generate a stable `qid` and keep `original_number: null`.
- Restore options into the ledger `options` object keyed by option letter. Do not leave A/B/C/D/E as one unparsed paragraph when options can be separated.
- If a character, number, unit, option label, or stem fragment cannot be confirmed, write `【OCR不清】` at that exact location rather than guessing.
- Remove obvious page headers, footers, watermarks, and repeated source-site noise unless they are part of the original question.
- If option text is broken across lines, merge only when the option label and continuation are clear.
- If the previous question's answer or explanation appears mixed into the next question, do not silently repair it. Add `qa_flags: ["ocr_unclear", "possible_stem_option_mix"]`.
- If A/B/C/D/E labels are lost or ambiguous, preserve the text, set `qa_flags: ["ocr_unclear", "option_label_unclear"]`, and mark the affected answer `需人工核验`.
- Do not "correct" medical terms from OCR by intuition alone; use uploaded textbook/source evidence or mark `【OCR不清】`.

## Workflow

1. Build a source map.
   - List all question-bank files, screenshots, PDFs, Word documents, images, textbooks, courseware, and exam-scope files.
   - Identify which files are question sources and which are knowledge sources.
   - For scanned PDFs or images, OCR first, then preserve uncertainty as `原题此处不清晰，需人工核对`.

2. Build a question ledger before writing explanations.
   - Assign stable IDs when original numbers are missing.
   - Keep original question order.
   - Write the canonical ledger to `outputs/ledger/question_ledger.jsonl` with the exact JSONL schema above.
   - Detect repeated or near-repeated questions. Keep the first complete version and mark later ones as `重复题` or `相似题`.

3. QA and repair the extracted questions.
   - Run extraction QA and write `outputs/qa/extraction_issues.jsonl`.
   - Try source repair before generating explanations.
   - Record ledger before/after repair rows in `outputs/ledger/question_ledger_history.jsonl`.
   - Leave unresolved extraction issues as explicit `qa_flags` and manual-review statuses.

4. Retrieve textbook evidence per question.
   - Search by disease/procedure/drug/indicator names, synonyms, abbreviations, numerical thresholds, and core mechanisms.
   - Prefer exact textbook passages over broad chapter matches.
   - Cite the closest available location: book title, chapter, section, heading, page when reliable.
   - Do not paste irrelevant surrounding textbook text as evidence.

5. Answer and explain each question.
   - Use the formats below.
   - For large batches, use the Large Batch Anti-Degradation Protocol.
   - For large or continuous projects, automatically use Continuous Batch and Merge Mode plus Batch QA Checks.
   - When the answer is uncertain, write `拟选` and give the reason plus what needs manual checking.

6. Build review sections after per-question work.
   - Question overview table.
   - Question-knowledge mapping.
   - High-frequency points.
   - Easy-confusion comparisons.
   - Exam-before-memory list.

7. Deliver the requested artifact.
   - If the user requested PDF, create a clean PDF with cover, table of contents when feasible, page numbers, readable tables, and no giant blank gaps.
   - Also provide a short completion note: question count, covered chapters/modules, high-frequency points, and items needing manual review.

## Structured Choice Question Format

Use this exact structure only when the user asks for a formal template or when the question needs explicit sectioning:

```markdown
【题号】

【原题】
完整题干和全部选项。不要改写题干，不要省略选项。

【正确答案】
选项字母 + 选项原文。

【题目考点】
写到具体判断点。不要只写章节名。

【教材来源】
来源：上传教科书《书名》第 X 章/节/小节，页码或标题。若无法定位，按 Core Rule 标注。

【解题思路】
题干关键词 -> 关键词提示的机制/诊断/操作原则 -> 排除路径 -> 最终答案。

【为什么选这个】
用机制、定义、标准或临床逻辑解释。不要只写“教材规定”。

【为什么不选其他选项】
A. 具体说明本项对/错在哪里；若是错误项，说明适用于什么情况或与题干哪里不匹配。
B. ...

【相关知识点】
只补充与本题直接相关、能帮助复习的内容。按疾病/操作/药物/影像/机制选合适角度。

【一句话记忆】
一句准确、短、有判断价值的话。
```

For reverse questions such as `描述不正确的是`, say this explicitly in `解题思路`, then point out the actual false statement. Do not write generic lines like `反向题要找错误项` without naming the concrete error.

## Non-choice Question Format

```markdown
【题号】

【原题】

【参考答案】
分点作答，符合考试答题规范。

【答题要点】
核心得分点；补充得分点。

【教材来源】
来源位置或 Core Rule 标注。

【知识点讲解】
解释概念、机制、临床意义。

【如何在考试中作答】
答题顺序、关键词、容易漏写点。

【易错点】
常见错答、漏答、概念混淆。
```

## Explanation Standards

Every explanation must pass these checks:

- The `题目考点` is a specific testable point, not a vague chapter label.
- The `教材来源` supports the actual answer, not merely the same chapter.
- `解题思路` follows the stem, not the option order alone.
- `为什么选这个` gives the mechanism or rule that makes the answer true.
- Every wrong option has its own concrete reason. Do not reuse the same template sentence across options.
- Short answers are allowed only when every needed judgment is still covered.
- Numerical items include units, comparison symbols, and applicable population/context.
- Mechanism questions use a causal chain: trigger -> pathophysiology -> manifestation/monitoring result -> treatment or answer.
- Operation questions include indications, contraindications, anatomy/positioning, key steps, success signs, complications when relevant.
- Drug questions include class, mechanism, indications, contraindications, adverse effects, and comparison when relevant.
- Imaging questions include typical signs, differential points, and clinical meaning when relevant.

## Anti-slop Rules

Avoid the failure pattern where the answer is long but empty.

Do not write:

- `该选项属于概念或事实判断` unless that classification directly explains the answer.
- `与题干限定条件不同` without naming the exact mismatch.
- `本项仍可归入相关合理内容` as a substitute for explaining the option.
- Generic high-level supplements unrelated to the question.
- Repeated paragraph skeletons for A/B/C/D/E.
- Irrelevant textbook excerpts.
- Made-up certainty when OCR or source evidence is unclear.
- Skipping hard questions, weak-source questions, or long option comparisons to reduce work.

Prefer:

- `B 错在“糖原贮备充足”。教材写明脑组织糖原贮备极少，脑氧需求主要依赖脑血流供氧。`
- `C 不选：20% 是教材给出的脑耗氧量占全身氧供比例，数值和对象都正确。`
- `D 不选：25% 对应脑葡萄糖摄取量占全身用量，不是糖原贮备。`

## Tables and Indexes

For large outputs, include only tables that help review. Useful tables:

- 题目总览表：题号、题型、章节、核心考点、难度、高频、易错、复习优先级。
- 题目-知识点对应表。
- 高频考点统计表。
- 易混淆选项对比表。
- 疾病鉴别表。
- 药物对比表。
- 操作步骤表。
- 适应证与禁忌证表。
- 考前速记表。

Keep table cells short. Put long explanations in the per-question sections, not inside the table.

## PDF Structure

When producing a full PDF, use this structure:

1. 封面：题库原题与详细解析参考答案；副标题：基于上传题库与上传教科书整理。
2. 目录。
3. 使用说明：刷题前、订正时、考前复习如何使用。
4. 题目总览与知识点索引。
5. 按章节或知识模块整理的原题与详细解析。
6. 高频考点总结。
7. 易混淆知识点对比。
8. 考前速记清单。
9. 人工核对清单：OCR 不清、答案不确定、教材来源不足、疑似重复题。

If PDF generation fails, still deliver the latest verified Markdown and/or Docx from `outputs/final/`, record the PDF error in `logs/pdf_log.md` or `logs/provider_log.md`, and state the fallback artifact path. Do not discard completed Markdown because PDF rendering failed.

## Figures

Use figures only when they clarify anatomy, procedures, mechanisms, imaging, diagnostic paths, or treatment decisions.

Priority:

1. Figures from uploaded textbooks.
2. Figures from uploaded courseware.
3. Redrawn diagrams based on uploaded textbook content.
4. External authoritative figures only when necessary, with source named.

Each figure needs a title and a caption explaining what it helps the reader understand.

## Final Quality Gate

Before final delivery, check:

- Extraction QA has run; unresolved extraction issues are listed in `outputs/qa/extraction_issues.jsonl` and manual-review tables.
- All recognized questions are present or listed as unreadable.
- Every question has an answer or an uncertainty marker.
- Every choice question has option-by-option analysis.
- Core claims cite uploaded textbook material when available.
- Mechanism, case, operation, drug, and imaging questions use the right explanation depth.
- Large batches have a ledger with completed, pending, duplicate, similar, and manual-review counts.
- Large batches have `outputs/manifest/verified_batches.jsonl`; final merge used that manifest and did not scan old `.done.md` files.
- `outputs/qa/final_qa.json` exists and passes, or any failures are explicitly reported as blockers/manual-review items.
- No unfinished questions were compressed into shallow one-line answers.
- Repeated questions are marked.
- Tables do not overflow and do not replace real explanations.
- The final PDF opens and is readable on phone/tablet/desktop when possible.

Final response to the user should be short: state the saved PDF path, total question count, main modules, high-frequency points, and manual-review items.
