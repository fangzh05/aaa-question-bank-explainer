# AAA题库解析大师

Codex skill for generating Chinese study-style explanations for large medical question banks.

## Install

Copy this folder to:

```powershell
C:\Users\<you>\.codex\skills\question-bank-explainer-zh
```

Restart Codex after installation.

## Provider

If `DEEPSEEK_API_KEY` exists, the runtime uses DeepSeek first. Otherwise it falls back to the current GPT/Codex flow.

```powershell
$env:DEEPSEEK_API_KEY="your-key"
$env:DEEPSEEK_MODEL="deepseek-v4-flash"
```

## Runtime

Default recoverable run:

```powershell
python scripts/provider_runtime.py --batch-size auto --micro-batch-size 10 --resume --cleanup
```

Use `--stream` only when you explicitly want provider chunks printed while still relying on checkpoints, progress files, and QA gates for reliability:

```powershell
python scripts/provider_runtime.py --batch-size auto --stream --resume --cleanup
```

Final QA gate:

```powershell
python scripts/qa_final.py --project-root . --input outputs/merged/verified_merged.md
```
