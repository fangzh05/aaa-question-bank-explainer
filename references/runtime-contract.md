# Runtime Contract

## Contents

- Pipeline ownership
- Provider lifecycle
- Ledger-driven batching
- Interrupt and resume
- Progress visibility
- Exit behavior

## Pipeline Ownership

Use `scripts/provider_runtime.py` as the executable boundary for full-project runs. It must connect ledger selection, generation, batch QA, manifest updates, merge, and final QA. Do not add helpers that the main path never calls.

Default pipeline:

```text
read ledger -> extraction QA -> block for source repair when needed
-> select pending QIDs -> plan batches -> generate recoverable units
-> batch QA -> promote done -> append verified manifest
-> update ledger -> merge verified -> final QA
```

## Provider Lifecycle

Select providers in this order:

1. Use DeepSeek when `DEEPSEEK_API_KEY` exists.
2. Fall back to an injected GPT client or configured OpenAI API only after logging the DeepSeek failure.
3. Use GPT directly when DeepSeek is unavailable and a real GPT provider exists.
4. Raise a provider-unavailable error when no provider exists.

Never return prompt text as model output. Reject empty provider responses.

Write separate attempt files, for example:

```text
batch001.deepseek.attempt01.partial.md
batch001.gpt.attempt02.partial.md
```

Do not overwrite one provider's partial with another provider's attempt.

## Ledger-Driven Batching

Use ledger records as the internal question structure. Render Markdown only at the provider boundary. Never split questions on generic markers such as `【原题】` or `【答案】`.

When `--batch-size auto` is used, choose a real integer and partition pending records with it. When the user changes batch size, preserve all manifest-listed ranges and apply the new size from the first pending QID.

Use smaller units for OCR noise, answer conflicts, diagnostic standards, dosages, guidelines, operations, imaging, and A3/A4 cases. Use 100 only for clean, stable choice banks.

## Batch Identity

Store request identity separately from execution identity. Request identity controls reuse:

```json
{
  "input_sha256": "...",
  "qids": ["IM-0001", "IM-0002"],
  "prompt_version": "3.0.0",
  "schema_version": "2",
  "knowledge_base_hash": "...",
  "request_identity_sha256": "..."
}
```

Store provider, model, fallback status, and execution hash under `execution_identity`. Reuse a completed unit when request identity matches, even when a normal DeepSeek failure caused GPT fallback. Archive and regenerate only when input, QIDs, prompt, schema, or knowledge-base identity changes.

## Interrupt And Resume

Ledger pipelines resume automatically on every invocation. Keep `--resume` only as a deprecated no-op for old command compatibility; do not require it for recovery.

Write checkpoint and progress atomically. On abort, timeout, Ctrl+C, provider failure without fallback, or `logs/abort.flag`:

- keep attempt and logical partial files;
- set checkpoint status to `interrupted` or `failed`;
- preserve already QA-passed units;
- identify the next unfinished QID or unit;
- do not start another batch.

Do not use shared non-atomic checkpoint writes across concurrent runtimes. Run one writer per project root unless storage locking is implemented.

## Progress Visibility

Streaming is optional visibility, not the recovery mechanism. Always maintain stable current-state files:

```text
logs/progress.json
logs/progress.md
logs/checkpoint.json
```

Include stage, batch, current QID, completed, total, failure reason, and next action. Print one concise line per unit. Use `Get-Content -Wait logs\progress.md` for human monitoring.

## Exit Behavior

- Exit `0` only after the requested pipeline stage passes.
- Exit `1` from final QA on deterministic QA failure.
- Exit `2` from runtime on provider/configuration/pipeline failure.
- Exit `130` on user interrupt or abort flag.
