# Artifact Lifecycle

## Current State

Use one atomic current-state file for each purpose:

```text
logs/checkpoint.json
logs/progress.json
logs/progress.md
```

Keep append-only history separate from current state.

## Partial And Attempt Files

Store active work under `outputs/partial/`. Keep provider attempts separate. A partial is resumable temporary state, never a merge input. Preserve failed attempts for diagnosis; remove or archive successful partials according to configuration.

## Done Files

Store only QA-passed output under `outputs/batches/*.done.md`. Atomically replace the target after QA. Archive an older version before replacing it. Store batch identity under `outputs/manifest/{batch_id}.identity.json`.

## Merge And Delivery

Read merge inputs only from `outputs/manifest/verified_batches.jsonl`. Store intermediate merged Markdown under `outputs/merged/` and user-facing artifacts under `outputs/final/`.

## Cleanup

- Remove a partial after its matching output passes QA unless retention is requested.
- Archive stale-identity and replaced done files.
- Bound failed partial, replaced batch, and rotated log retention.
- Never delete the canonical ledger, ledger history, QA reports, manifest, or current verified output during routine cleanup.
- Never use archived files, old partials, or checkpoint history as prompt input unless explicitly diagnosing a failure.
