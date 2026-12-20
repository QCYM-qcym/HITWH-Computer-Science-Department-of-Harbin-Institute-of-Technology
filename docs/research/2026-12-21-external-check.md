# 修订版文件能否与外部公开清单相互印证

2026-12-21，S2-C1。**Prohori 维护者公布的六组名称、字节数和 SHA-256，全部与本项目 10 月 23 日留存的记录一致。** 这增加了当时所用发行物的外部旁证。两份第三方文件来自同一项目。在已查材料中仍未找到数据集作者公布的校验值，也无法核实对方实际取得文件的过程。

## 1　证据从何而来

[开题报告](../reports/开题报告-V0.40-公开文本.md)要比较历史信息对误报、漏报的影响。只有先明确对照的是哪份数据，读者才有可能复现相同的流量统计。前期[核对作者输出](2026-12-21-gate-source-review.md)比的是分日频数，这次追查其他项目是否公布了同一发行物的文件标识。

- 本项目在 2026-10-23 记录 [I1 获取和成员清单](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/6f30dfc768d3909bec1850787917b2041d67f2bd/docs/research/2026-10-23-c17-i1-payload-audit.json)。[原提交检查](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/39980178476/job/120505119622)有当日取回该提交的日志。I1 的 Git 文件对象从该提交到本次复核均为 `f6e849db06e86d3b54862d1b6fb5867ecaa74fed`。
- 检索 `CICIDS2017_improved.zip` 与 `SHA256`、文件字节数及开源项目说明，沿项目 Wiki 回到 [Prohori 合并请求 17](https://github.com/UtshaBasak/Prohori/pull/17)。该请求于 2026-10-30 合并。[维护者说明](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/docs/DATASETS.md#L95-L106)写明测量日期为 10 月 30 日，比本项目取得文件晚 7 个日历日。注册表与说明的数字只计为一次外部记录。日期先后不能证明两次测量相互独立。
- 固定合并提交 `a7333e602bb615f5ea727d17cd3d0866cc014f6b`。对照[注册表](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/src/prohori/ml/registry.py#L144-L195)中的分发地址、文件名、字节数和摘要，再对照[同版文档](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/docs/DATASETS.md#L219-L249)的全包计数。原始资料来自 [CNS 2022 修订版下载说明](https://intrusion-detection.distrinet-research.be/CNS2022/Dataset_Download.html)，原始采集见 [UNB 说明](https://www.unb.ca/cic/datasets/ids-2017.html)。没有从第三方获取流量文件。

## 2　核了哪些数字

| 对象 | 字节数 | 与 I1 对照 |
|---|---:|---|
| `CICIDS2017_improved.zip` | 343,549,013 | 名称、大小、SHA-256 一致 |
| `monday.csv` | 207,875,155 | 名称、大小、SHA-256 一致 |
| `tuesday.csv` | 178,397,720 | 名称、大小、SHA-256 一致 |
| `wednesday.csv` | 291,290,505 | 名称、大小、SHA-256 一致 |
| `thursday.csv` | 189,519,159 | 名称、大小、SHA-256 一致 |
| `friday.csv` | 285,188,226 | 名称、大小、SHA-256 一致 |

五个成员合计 **1,152,270,765 字节**。[摘录](2026-12-21-external-manifest.json)保留完整值。I1 提取日志第一项是周五文件，研究配置第一项是周一文件。[文件检查](../../tools/data_audit/gate_witness_files.py)对提取日志先核同名冲突，再按准确文件名对齐。研究配置仍要求原有周一到周五的顺序。除核对 I1 接收和流式校验记录外，还与 [G13U 审计](2026-10-24-c17-g13u-audit.json)当时保护的文件清单逐项比较。此处没有重新打开 ZIP 或 CSV。

| 量 | 本项目历史汇总 | 对照方式 |
|---|---:|---|
| 文件总行数 | 2,099,976 | 和对方清洗前的总行数相等 |
| 尝试标签 | 11,979 | 周一至周五依次为 0、39、5,876、1,997、4,067，合计与对方归并行数相等 |
| 正常标签加尝试标签 | 1,594,545 | 仅为复核对方表格而计算 1,582,566 + 11,979 |
| 明确攻击 | 505,431 | 其余 15 类逐项比较，一致 |
| 非有限流率 | 10 个单元格 | [五条记录](2026-12-21-unused-rates.md)各有两列受影响。对方公布 10 个无穷值 |

[分组复核](../../tools/data_audit/gate_witness_counts.py)从本项目观察到的 27 种标签出发，与对方清洗前的 **16 组**总数一致。词表允许的两种尝试标签在登记的文件中未出现，不填入观测表。外部文档只提供整包汇总。复核结果中的逐日行数和异常流率位置来自本项目已有证据，不能由第三方整包数字推断出每条记录相同。

## 3　借鉴哪些做法

复用该项目的公开清单以及[登记和复验分开](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/scripts/download_datasets.py#L78-L107)的思路。没有引入下载器或执行对方脚本。本项目沿用固定 JSON 摘要、五文件身份检查、类别配对统计和流率核验。命令见[复查指南](../guides/data-gate-review.md)，输出见[固定报告](2026-12-21-external-check.json)。

对方[先归并尝试标签](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/src/prohori/ml/cleaning.py#L117-L131)，再删去部分标识列后[按特征与类别去重](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/src/prohori/ml/cleaning.py#L151-L176)，使用[分层切分](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/docs/DATASETS.md#L148-L154)。这样会改变同一分钟的流记录数或时间顺序，直接移植会影响历史窗口、独立校准和测试分母。例如，对方公布 384,648 条去重记录，而本项目对发布表做全列精确比较时重复组为 0。两种比较使用的列不同。这里保留所有研究口径和原有时间划分，不以对方清洗后的数量评价本项目。

[代码许可](https://github.com/UtshaBasak/Prohori/blob/a7333e602bb615f5ea727d17cd3d0866cc014f6b/LICENSE)适用于其软件。引用这份清单不能替代原始数据与修订标签的使用条件，也不能证明作者的提取器版本、精确配置或采集完整性。

## 4　如何复核来源文字

日常离线命令只读仓库内五份聚合和摘录。若另行核对上游文字，可将上述固定提交的 `src/prohori/ml/registry.py` 与 `docs/DATASETS.md` 的原始 Git 文件字节，按顺序传入[静态核对函数](../../tools/data_audit/gate_witness_text.py) `verify(registry_bytes, documentation_bytes)`。两份文本分别为 9,289 和 16,184 字节。先匹配原始 SHA-256，再用 [Python AST](https://docs.python.org/3.14/library/ast.html#ast.parse)读取字面量，并核对 Markdown 第 101–106、224、225、228、234–249 行。这里的行号保留空行。上游文本不进入日常复验依赖，本轮静态比对已通过。

**Data Gate 仍为 BLOCKED。** 此次只核历史元信息，当前本地文件状态未经复读。作者校验、生成提交和生成配置仍为空。C1、C2、C3 待解决，C4 保持。真实模型和正式比较均为 `NOT_RUN`。
