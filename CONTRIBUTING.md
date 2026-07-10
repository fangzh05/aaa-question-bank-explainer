# 贡献指南

感谢你愿意改进 AAA题库解析大师。提交前请确保改动保持题目账本、批次 QA 和最终 QA 的可追溯性。

## 开发流程

1. Fork 仓库并从 `main` 创建主题分支。
2. 保持变更聚焦；运行逻辑变更需要相应测试。
3. 本地运行：

   ```powershell
   python -m ruff check scripts tests
   python -m pytest
   python -m compileall -q scripts
   ```

4. 在 Pull Request 中说明动机、影响范围、验证结果，以及是否影响账本、QA 或模型调用行为。

## 内容与安全要求

- 不提交 API 密钥、个人信息、患者数据、版权受限的原始题库或生成产物。
- 不把模型报错、提示词或未验证文本当作题目解析。
- 对医学结论保留来源与不确定性标注；该项目不替代专业医疗判断。
- 大规模格式化或行为变化请先开 Issue 讨论。

参与即表示同意遵守 [行为准则](CODE_OF_CONDUCT.md)。
