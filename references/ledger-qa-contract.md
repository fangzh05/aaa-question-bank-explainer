# Ledger And QA Contract

## Contents

- Canonical ledger
- Extraction QA and repair
- Batch QA
- Verified manifest
- Final QA

## Canonical Ledger

Store one current record per line in `outputs/ledger/question_ledger.jsonl`. Require unique stable QIDs and these fields in order:

```text
qid, original_number, source_file, source_page, type, stem, options,
provided_answer, final_answer, group_id, group_role, shared_options_id, evidence_status, evidence_level,
explanation_status, qa_flags, duplicate_of, created_at, updated_at
```

Keep options as an object keyed by option letter. Preserve duplicates in the ledger with `duplicate_of`; do not silently delete recognized questions.

## Extraction QA And Repair

Before generation, detect:

- missing or abnormal A-E options;
- answer letters absent from options;
- missing B1 shared options;
- probable question concatenation;
- page headers, learning objectives, summaries, watermarks, and source-site noise;
- suspiciously short or long stems;
- OCR replacement glyphs and `【OCR不清】` markers.

Write issues to `outputs/qa/extraction_issues.jsonl`. Treat `error` and `manual_review` as blockers for explanation generation.

Locate the original by source file, PDF page, bookmark/chapter, original number, and keywords. Write every before/after repair to `outputs/ledger/question_ledger_history.jsonl`. Keep unresolved uncertainty in `qa_flags` and the final manual-review list.

## Batch QA

Run deterministic QA before creating `.done.md`. Require:

- non-empty output;
- exact expected QID sequence and count;
- one `## QID` block per record;
- one non-empty `【原题】` section;
- exactly one `答案：` line per block;
- answer letter matching ledger and option text present;
- choice questions contain `【选项分析】` with one concrete `字母：分析` row for every actual option;
- exactly one `【一句话记忆】` for choice questions; non-choice questions do not require an answer letter or memory sentence;
- no duplicate or range-external QID;
- no known template or source residue.

Write `outputs/qa/{batch_id}.json`. On failure, keep the partial, set status `needs_repair`, and do not create `.done.md` or manifest entries.

## Verified Manifest

Write `outputs/manifest/verified_batches.jsonl`. Add a row only after batch QA passes:

```json
{
  "batch_id": "batch0001_IM-0001_IM-0100",
  "range_start": "IM-0001",
  "range_end": "IM-0100",
  "question_count": 100,
  "batch_file": "outputs/batches/batch0001_IM-0001_IM-0100.done.md",
  "qa_report": "outputs/qa/batch0001_IM-0001_IM-0100.json",
  "status": "qa_passed",
  "verified_at": "ISO-8601"
}
```

Use manifest order as merge order. Do not infer merge inputs from filenames or the current batch size.

## Final QA

Load expected QIDs automatically from the ledger when the CLI does not receive explicit QIDs. Require:

- output contains at least one question block;
- actual QIDs equal expected QIDs exactly in order;
- no missing, duplicate, unexpected, or out-of-range QID;
- each choice block has exactly one answer, one memory field, and complete option analysis; non-choice blocks require only the original question and substantive response;
- manifest question count equals parsed block count;
- no repeated separators, template residue, or source noise.

Write `outputs/qa/final_qa.json` and fail delivery when status is not `pass`.
