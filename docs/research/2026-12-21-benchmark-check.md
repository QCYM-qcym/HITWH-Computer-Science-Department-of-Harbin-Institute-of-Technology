# 第二份公开统计能核到哪些标签和字段

2026-12-21，S2。**五天共 43 个“标签 × 尝试类别”非零计数，与两份项目审计逐个吻合。** [外部报告](https://github.com/pedro-fs-garcia/nids-xai-benchmark/blob/8aa2f61ccb1e4878cf349d9ff10c1c010419b221/relatorios/inspecao-cicids2017.md)记录的程序摘要与同一提交的脚本摘要不同。可以复核发表的数字，仍不能认证实际执行的程序、逐条标签或数据集生成流程。Data Gate 保持 BLOCKED。

## 为什么要查交叉表

[作者保存的输出](2026-12-21-gate-source-counts.json)可供核对 31 个分日标签频数和 17 个分日类别频数。[Prohori 清单](2026-12-21-external-check.md)另有归并后的 16 类计数。三个数字都只反映部分信息。例子取自周三的两种尝试标签，右边是假造的改动。

| 标签 | 登记类别 0 | 登记类别 4 | 改动类别 0 | 改动类别 4 |
|---|---:|---:|---:|---:|
| DoS Hulk - Attempted | 579 | 2 | 580 | 1 |
| DoS Slowhttptest - Attempted | 563 | 1 | 562 | 2 |

行和、列和、非零位置和归并结果都不变。若只知道哪些格子非零、上述作者边际和 Prohori 的 16 组总数，[枚举](../../tests/data_audit/test_gate_benchmark_counts.py)得到 **1,182 种**正整数计数表。逐日消去只有一个格子的行或列后，周三有 3 种分配，周四有 394 种，其他三日各一种。周四把类别 2 剩余的 18 条分给四行，四行都必须留一条给类别 0。只有总数为 5 的一行构成额外限制，所以共有 C(17,3) − C(13,3) 种分配。这个算例没有使用已知的整包联合频数。它描述汇总表的不确定性，不能解释为可疑样本数。

从 [nids-xai-benchmark 的统计表](https://github.com/pedro-fs-garcia/nids-xai-benchmark/blob/8aa2f61ccb1e4878cf349d9ff10c1c010419b221/relatorios/inspecao-cicids2017.json)摘出分日交叉表后，[离线核对](../../tools/data_audit/gate_benchmark_counts.py)可以直接发现上述更改。五天的结果如下，合并重复的正常组合后有 39 种标签和类别组合，涉及 27 种原标签、8 种类别编码。11,979 条尝试记录仍保持原标签。

| 文件日 | 行数 | 联合计数项 | 正向头长负数 | 反向头长负数 |
|---|---:|---:|---:|---:|
| 周一 | 371,624 | 1 | 46 | 85 |
| 周二 | 322,078 | 6 | 60 | 82 |
| 周三 | 496,641 | 16 | 64 | 88 |
| 周四 | 362,076 | 15 | 99 | 128 |
| 周五 | 547,557 | 5 | 40 | 89 |
| 合计 | 2,099,976 | 43 | 309 | 472 |

## 哪些字段需要保留原样

[字段核对](../../tools/data_audit/gate_benchmark_fields.py)覆盖 91 列表头、分日开始钟面与时长极值，以及 86 个数值字段的五日统计。430 个字段日逐一比较缺失、不可解析、NaN、正无穷和负无穷，非有限例外仍是[五条记录上的十个正无穷](2026-12-21-unused-rates.md)。18 列还保留了分日明细，共 90 个字段日。其中头长负数和部分极值来自外部报告，本项目没有据此补写历史实测值。

两方向负头长可能出现在同一行。逐日取较大值求和得到下界 472，逐日取两列之和再以当天行数为上限，合计上界 781。[历史提取器](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L1238-L1239)输出两项头长，[修订笔记本](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L61-L80)将两列转为 int16。参见 [pandas 类型转换](https://pandas.pydata.org/pandas-docs/version/1.5/reference/api/pandas.Series.astype.html)和 [NumPy 定长整数](https://numpy.org/doc/stable/user/basics.types.html)。在人工例里，32,772 和 98,308 从 int64 变成 int16 后都是 −32,764。不能由一个负数推回唯一的原值，也没有证据证明真实负数全由这一过程产生。

[人工 91 列回归](../../tests/data_audit/test_gate_benchmark_fields.py)展示两种影响。只改一条记录的头长，G13U 特征保持一致。若两条记录仅此处不同，把负值改为零可能使两行完全相同，导致整个分钟失效。真实历史清单记录全行重复为零，外部的全行统计相符。没有以此改值、删行或改动重复处理。直接参与输入的包总长度若为负，人工样本仍被拒绝。

## 能核实哪些文件，不能核实哪些步骤

从[公开问题](https://github.com/pedro-fs-garcia/nids-xai-benchmark/issues/1)追到[固定提交](https://github.com/pedro-fs-garcia/nids-xai-benchmark/commit/8aa2f61ccb1e4878cf349d9ff10c1c010419b221)。对方登记的检查时间为 2026-10-28，早于该提交，检查前后清单相同。比对 [I1 历史清单](2026-10-23-c17-i1-payload-audit.json)时按准确文件名核对，6 个文件的字节数及 SHA-256 相符，5 个 CSV 的 CRC32 也相符。外层 ZIP 的 CRC32 无对应的历史对照值。两个公开项目均非数据作者校验，不能据两份报告主张独立采集或跨网络验证。

[检查脚本](https://github.com/pedro-fs-garcia/nids-xai-benchmark/blob/8aa2f61ccb1e4878cf349d9ff10c1c010419b221/scripts/inspecionar_cicids2017.py#L339-L345)用 [hashlib](https://docs.python.org/3/library/hashlib.html) 对脚本自身字节计算摘要。两种 SHA-256 如下。

- 报告声明运行的脚本为 `cac17aa240f7140d91e62a988f88a848506ead5bedda2b4e11a4ce253f4a0061`。
- 固定提交内的脚本为 `6ae0c140b208617ed768cb6dc14ff60b1ffec3a2155b36b110151d213a23c35b`。

尝试对照原始字节、CRLF、去尾换行、加换行和添加 UTF-8 BOM，均未匹配。差异只涉及脚本身份，不能据此判定流量文件不同。

## 复核和使用界限

[命令](../guides/data-gate-review.md)仅消费六份固定文本汇总。[摘录](2026-12-21-benchmark-summary.json)中仅对 numeric_columns 内字段省略五个例外数全为零的条目。对照上游时发现 112 处整值极值在摘录中省略小数点后的零。[可选的原文核对](../../tools/data_audit/gate_benchmark_text.py)先按字节长度及 SHA-256 固定三份原文，随后仅在这些极值数值为整数且绝对值小于 2 的 53 次方时接受这种写法。计数、布尔值和有小数的极值仍严格区分。三份上游文本已实际比对，未运行对方程序，未纳入原文、本机路径或样例行。

[复验结果](2026-12-21-benchmark-check.json)和离线页第 6 节仅补充 S2-C1、C2 的证据。未核现在的本地文件，没有认证绝对时区、采集完整性、许可、生成配置或尝试标签的研究含义。未读取流量载荷，未审批任何研究选择，未做真实训练、评分、校准或正式对比。
