# AAA题库解析大师

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-v0.3.0-blue.svg)](https://github.com/fangzh05/aaa-question-bank-explainer/releases)
![Codex Skill](https://img.shields.io/badge/Codex-Skill-black.svg)

一个面向中文医学与考试题库的 Codex Skill：将题目解析生产过程做成可恢复、可审计、带质量门禁的流水线。

它适合处理大量选择题，并输出紧凑的学习卡式解析：**答案 → 机制 → 干扰项辨析 → 一句话记忆**。项目不会把提示词或模型报错伪装成解析；当没有可用模型服务时会明确失败。

## 特性

- 以 `outputs/ledger/question_ledger.jsonl` 作为题目唯一账本，稳定 QID 可断点续跑。
- DeepSeek 优先；失败时仅在已真实配置 OpenAI/GPT 服务的情况下回退。
- 批次级 QA、已验证批次清单和最终 QA 门禁，未通过的内容不会进入最终合并。
- 保留处理身份、模型、回退状态与失败片段，方便复核和重跑。
- 支持 `--resume`、自动批次、微批次和可选的实时进度输出。
- 提供 Python 3.10–3.12 CI、Ruff 与 pytest 检查。

## 安装

### 作为 Codex Skill 使用

将整个目录（不要只复制 `SKILL.md`）放到：

```powershell
Copy-Item -Recurse . C:\Users\<you>\.codex\skills\question-bank-explainer-zh
```

重启 Codex 后即可调用。Skill 的详细工作约束见 [SKILL.md](SKILL.md)。

### 作为 Python 项目开发

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
```

## 配置模型

优先配置 DeepSeek；如 DeepSeek 请求失败，只有同时配置了 OpenAI 时才会使用 OpenAI 回退。

```powershell
$env:DEEPSEEK_API_KEY="your-deepseek-key"
$env:DEEPSEEK_MODEL="deepseek-v4-flash"

# 可选：DeepSeek 失败时的回退
$env:OPENAI_API_KEY="your-openai-key"
$env:OPENAI_MODEL="gpt-5-mini"
$env:OPENAI_BASE_URL="https://api.openai.com/v1"
```

可复制 [question_bank_config.example.json](question_bank_config.example.json) 作为项目配置记录模板。不要将真实密钥、患者信息、未授权题库或生成产物提交到仓库。

## 运行流程

1. 将已提取并核对的题目写入 `outputs/ledger/question_ledger.jsonl`。
2. 执行可恢复的生成任务：

   ```powershell
   python scripts/provider_runtime.py --project-root . --batch-size auto --micro-batch-size 10 --resume --cleanup
   ```

3. 仅当批次 QA 通过时，批次才进入 `outputs/manifest/verified_batches.jsonl`。
4. 最终交付前运行：

   ```powershell
   python scripts/qa_final.py --project-root . --input outputs/merged/verified_merged.md
   ```

如需显示模型的流式片段，可显式加上 `--stream`；可靠性仍依赖账本、检查点和 QA 门禁，而不是流式输出。

```powershell
python scripts/provider_runtime.py --project-root . --batch-size auto --micro-batch-size 10 --stream --resume --cleanup
```

## 输出目录

```text
outputs/
├── ledger/     # 当前题目账本及修订历史
├── partial/    # 可恢复的临时模型输出
├── batches/    # 仅存放 QA 通过的批次
├── manifest/   # 已验证批次与执行身份
├── merged/     # 合并中的 Markdown
├── final/      # 面向用户的最终产物
├── qa/         # 提取、批次和最终 QA 报告
└── archive/    # 已替换批次和历史片段
```

字段和状态约定见 [references/ledger-qa-contract.md](references/ledger-qa-contract.md)、[references/artifact-lifecycle.md](references/artifact-lifecycle.md) 与 [references/runtime-contract.md](references/runtime-contract.md)。

## 质量与安全

- 提取 QA 中的 `error` 或 `manual_review` 会阻止后续生成。
- 批次失败会保留片段并标为待修复，不会写入已验证清单。
- 最终 QA 结果必须是 `pass`，才应交付最终题库解析。
- 医学内容仅供学习辅助，不构成医疗建议；不确定或教材外信息应明确标注并人工复核。

## 开发与测试

```powershell
python -m ruff check scripts tests
python -m pytest
python -m compileall -q scripts
```

GitHub Actions 会在 Python 3.10、3.11 和 3.12 上运行以上检查。

## 贡献

欢迎 Bug 报告、文档改进和可验证的功能改动。请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)、[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) 与 [SECURITY.md](SECURITY.md)。

## 许可证

本项目采用 [MIT License](LICENSE)。

## 路线图

- 为不同题型提供更明确的结构化输出校验。
- 扩展可复现的来源与证据记录。
- 改进人工复核队列与最终交付格式。
