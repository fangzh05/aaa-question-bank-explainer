# AAA题库解析大师

Codex skill for generating Chinese study-style explanations for large medical question banks.

## Install

Copy this folder to:

```powershell
C:\Users\<you>\.codex\skills\question-bank-explainer-zh
```

Restart Codex after installation.

## Provider

If `DEEPSEEK_API_KEY` exists, the runtime uses DeepSeek first. Otherwise configure `OPENAI_API_KEY` or inject a real GPT client from the host. The runtime fails closed when no provider is configured; it never writes the prompt as explanation output.

```powershell
$env:DEEPSEEK_API_KEY="your-key"
$env:DEEPSEEK_MODEL="deepseek-v4-flash"
$env:OPENAI_API_KEY="your-key"
$env:OPENAI_MODEL="gpt-5-mini"
```

## Runtime

Default recoverable run:

```powershell
python scripts/provider_runtime.py --batch-size auto --micro-batch-size 10 --resume --cleanup
```

With no `--input`, the runtime reads `outputs/ledger/question_ledger.jsonl`, QA-checks extraction, processes only pending QIDs, promotes only QA-passed batches, merges the verified manifest, and runs final QA.

Use `--stream` only when you explicitly want provider chunks printed while still relying on checkpoints, progress files, and QA gates for reliability:

```powershell
python scripts/provider_runtime.py --batch-size auto --stream --resume --cleanup
```

Final QA gate:

```powershell
python scripts/qa_final.py --project-root . --input outputs/merged/verified_merged.md
```
