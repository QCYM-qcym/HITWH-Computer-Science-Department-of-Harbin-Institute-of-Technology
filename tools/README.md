# 工具

- C17 结构审计、G12、G13U 共用整数分位数与时长单位转换。复现历史记录时请先核[新旧工具身份和边界](../docs/research/2026-12-21-audit-precision.md)。

- [固定预测复核](../docs/research/2026-12-21-fixed-roster.md)使用 `gate_fixed.review_fixed_predictions` 核对输入和结果，`fixed_view.render` 生成中文离线页。[复现步骤](../docs/guides/data-gate-review.md)仅用人工样例。

- `python -m tools.data_audit.gate_supervisor` 在可信本地临时目录执行[固定 176 行人工演练](../docs/research/2026-12-21-artificial-rehearsal.md)。不接受输入路径、命令或配置，不执行检测器。

- [资源证据与预算](../docs/research/2026-12-21-pilot-budget.md)使用 `python -m tools.data_audit.gate_resources` 核对既有人工压测，`python -m tools.data_audit.gate_budget` 复查候选预算。`gate_contrasts.review_ae_contrasts` 仅审查保存输入和模板，不执行模型。

- [五源回执与保存结果核对](../docs/research/2026-12-21-gate-binding.md)复用单遍读取、分钟编解码和预处理重放。`gate_receipts`、`gate_population` 与 `gate_binding` 是独立的只读检查函数，不提供真实运行命令。

- [试点参数核查与固定预测复核](../docs/guides/data-gate-review.md)提供 `gate_design` 和 `if_breakdown_cli`。前者复核工程模板，后者对人工保存包输出分日 JSON 或离线 HTML。

- [Data Gate 复核](../docs/guides/data-gate-review.md)复用公开聚合证据。`python -m tools.data_audit.gate_supply` 查看历史和标签分母，`gate_profile` 核对现有核心适配器，`gate_view --output gate-review.html` 生成独立查看页。后两项沿用相同模块前缀。

- `repository/update_progress.py --write`：从docs/project/status.json生成README标记内的进度，保留外部正文。
- `repository/update_progress.py --check`：验证状态、验收分母、仓库证据、阶段图/表一致；`--staged`读取Git索引并要求本次提交更新进度区。

使用`python -X utf8`在Windows显式设置UTF-8；Python3.10+标准库即可。测试命令见[tests](../tests/README.md)。阶段完成条件的证据内容仍需维护者审阅，工具仅验证结构/路径和状态一致性，不自动认定研究结论。

- `repository/check_repository.py`：检查公开分区或Git索引，不输出敏感匹配值。
- `data_audit/c18_prefix.py`：仅离线核查获准C18-S前缀，拒绝大于4MiB的单文件，复核获取清单及片段SHA256，输出字段、时间钟面和标签汇总；没有下载或模型入口。用法与实际结果见[结构样本记录](../docs/research/2026-10-23-c18-structure-sample.md)。
- `data_audit/c17_improved.py`：隔离人工契约审计与有界ZIP中央目录检查；不解压、不联网、不训练。原逐流对象实现不用于百万流载荷扫描。
- `data_audit/c17_payload.py`：实际发布CSV的两遍流式审计，使用限额SQLite指纹索引，分开报告严格覆盖未知与条件性发布记录供应；不改变生产契约、不生成模型分数。见[实际证据](../docs/research/2026-10-23-c17-i1-payload-audit.md)和[显式审计配置](../docs/research/2026-10-23-c17-i1-audit-config.json)。
- `data_audit/c17_g13u.py`：独立G13U源记录供应复算，旧索引只读；Protocol0进入未解析通道，其他未知码拒绝，原边界/历史/标签对照规则保留。见[实际结果](../docs/research/2026-10-24-c17-g13u-audit.md)与[运行/完整续接](../docs/guides/c17-g13u-supply.md)。不修改原G12工具、生产契约或模型。
- `documentation/export_office_text.py`：用Python标准库从Office原稿抽取脱敏Markdown文本。它不处理图像，也不声称原Office文件已脱敏。

示例：

```bash
python tools/documentation/export_office_text.py 本地原稿.docx docs/reports/公开报告.md --redactions privacy.local.json
python tools/repository/check_repository.py --worktree
```

本地配置包含 `deny_terms` 数组或 `replacements` 字典，可填写需要去除的姓名、标识及文本。该配置必须保留在本地。导出后人工审阅并运行仓库检查，再使用GitHub Desktop提交。

