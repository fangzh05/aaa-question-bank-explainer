---
name: question-bank-explainer-zh
description: AAA题库解析大师. Create and maintain Chinese medical or exam question-bank answer books from PDFs, Word files, Markdown, OCR, screenshots, and textbooks. Use for preserving original questions, repairing extraction errors from source, producing concise answer-mechanism-distractor-memory explanations, running large resumable batches, validating answers against a canonical ledger, merging only QA-passed batches, and delivering study-ready Markdown, Docx, or PDF.
---

# AAA题库解析大师

Turn question banks and source materials into reliable Chinese study references. Optimize for answer quality and recoverability, not maximum text volume.

## Choose The Mode

- Use direct mode for 1-20 recognized questions unless the user requests files, PDF, continuation, or full-project tracking.
- Usually use direct mode for 21-30 clean questions.
- Use full-project mode for more than 30 questions, multiple files, OCR/scanned input, requested PDF, or requests containing `题库`, `整本`, `全部`, `全量`, `批量`, or `参考答案书`.
- Keep the user-requested subset exact. Do not expand `全选择题` into other files or question types.

In direct mode, answer in chat and do not create runtime directories. In full-project mode, announce the mode briefly and use the state machine below.

## Run The State Machine

Execute these stages in order:

```text
extract_questions
-> qa_extraction
-> repair_from_source
-> generate_explanations
-> normalize_batches
-> merge_verified
-> qa_final
-> resume_status
```

Treat every stage as idempotent. Resume unfinished work without rewriting QA-passed ranges.

Hard rules:

- Keep `outputs/ledger/question_ledger.jsonl` canonical.
- Run extraction QA before explanation generation.
- Repair unclear questions from their source before explaining them; preserve repair history.
- Generate large jobs in recoverable batches or micro-batches. Use streaming only for visibility.
- Apply a changed batch size only to the pending range. Preserve mixed historical batch sizes.
- Promote output to `.done.md` only after deterministic batch QA passes.
- Reuse completed output when request identity (input, QIDs, prompt, schema, and knowledge base) matches. Track provider, model, and fallback separately as execution identity.
- Merge only manifest-listed `qa_passed` batches. Never scan old `.done.md` files as a substitute for the manifest.
- Reject empty output, missing QIDs, duplicate QIDs, range drift, ledger-answer conflicts, missing answer fields, and missing required memory lines.
- Keep partial, attempt, micro, stale, failed, and replaced files out of final merge.

For implementation details, read the relevant reference before acting:

- Read [references/runtime-contract.md](references/runtime-contract.md) for full-project orchestration, provider behavior, progress, interrupts, and resume.
- Read [references/ledger-qa-contract.md](references/ledger-qa-contract.md) for ledger fields, extraction repair, batch QA, manifest, and final QA.
- Read [references/output-contract.md](references/output-contract.md) for answer style, evidence labels, question-type formats, indexes, and PDF delivery.
- Read [references/artifact-lifecycle.md](references/artifact-lifecycle.md) when cleaning, archiving, replacing, merging, or troubleshooting runtime files.

## Preserve Evidence Integrity

Prefer uploaded textbooks and user materials over model memory. Never invent page numbers, chapters, standards, dosages, thresholds, mechanisms, or source names.

When uploaded sources do not support a claim, write:

`上传教科书中未检索到明确对应内容，本解析根据医学通用教材知识补充，建议人工核对。`

Use authoritative external sources only when local evidence is insufficient and browsing is available. Prefer official guidelines, regulators, professional societies, drug labels, systematic reviews, and peer-reviewed papers. Label them `教材外补充` or `指南补充`. If reliable evidence remains unavailable or conflicts, write `需人工核验`.

Never treat model-generated prose as evidence. Keep source retrieval separate from explanation generation.

## Write Useful Explanations

Default to a compact study-guide answer card:

```markdown
## IM-0001

【原题】
完整题干和全部选项

答案：E. 选项原文

一句话先说明正确答案和核心判断。

用 2-4 个短段落解释题干线索、正确项机制，并自然比较每个干扰项。

【一句话记忆】
所以这题不是只背 X，而是记 Y。
```

- Preserve the complete original question and option text.
- Put the answer first and include both letter and option text.
- Explain the mechanism or rule that makes the answer true.
- Name every distractor and state its concrete mismatch or applicable context.
- Explicitly identify reverse wording such as `不正确`, `错误`, `除外`, or `不是`.
- Keep most clean choice explanations around 300-600 Chinese characters; expand only when risk or complexity requires it.
- Do not use vague filler such as `与题干不符`, `属于干扰项`, or repeated option templates without the exact reason.
- Mark OCR uncertainty exactly where it occurs with `【OCR不清】`; do not silently guess.

## Use The Runtime

For full-project generation, prefer the bundled scripts over ad hoc file logic:

```powershell
python scripts/provider_runtime.py --project-root . --batch-size auto --micro-batch-size 10
python scripts/qa_final.py --project-root . --input outputs/merged/verified_merged.md
```

The runtime reads the ledger automatically when `--input` is omitted and resumes verified matching work by default. `--resume` remains accepted only for old CLI compatibility. `--batch-size` must partition pending ledger records without splitting A3/A4 or B1 groups.

Provider policy:

- Use DeepSeek when `DEEPSEEK_API_KEY` is configured.
- Otherwise use an explicitly injected GPT client or `OPENAI_API_KEY`.
- If no real provider exists, fail closed. Never write the prompt itself as generated output.
- On DeepSeek failure, log the attempt and use GPT only when GPT is genuinely configured.
- Keep each provider attempt in a separate partial file so fallback cannot overwrite earlier partial text.

For visible status, maintain `logs/progress.json` and `logs/progress.md`. Tell the user to monitor with a real command such as:

```powershell
Get-Content -Wait logs\progress.md
```

Do not claim that Codex chat automatically tails files.

## Complete The Delivery

Before delivery:

1. Confirm extraction QA ran and unresolved issues are listed.
2. Confirm all expected QIDs appear exactly once in ledger order.
3. Confirm every batch in the merge has a passing QA report and manifest row.
4. Run `scripts/qa_final.py` and require a passing `outputs/qa/final_qa.json`.
5. Confirm no partial, micro, stale, replaced, or unverified file entered the merge.
6. Render and inspect Docx/PDF when requested; preserve verified Markdown if rendering fails.
7. Report question count, completed range, provider usage, manual-review count, and final artifact paths concisely.

Do not report completion when only a batch finished. Complete the full requested range or state the genuine blocker and exact resumable status.
