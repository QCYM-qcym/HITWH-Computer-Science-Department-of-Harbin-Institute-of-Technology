# 反向总长度为零，能说明没有反向包吗？

2026-12-21，S2。**不能。** 五天的[外部字段汇总](2026-12-21-benchmark-summary.json)有 331,914 条记录反向总长度为零，只有 55,069 条反向包数为零。即使这 55,069 条全在前一组中，仍有至少 **276,845 条记录有反向包但反向总长度为零**。误用总长度会把它们计入“无反向包”。这一点只依赖同批记录的两列计数，无需假设生成器的版本。

G13U 当前输入第 13 维按分钟统计无反向包的记录条数。第 4、5 维分别累计正、反向源长度。头长不直接参加这三项计算。按原审计在逐行阶段排除 4,587 条，即使全部从上述差集中扣，仍至少有 272,258 条这样的合格记录。整分钟有效性和历史资格还要另算，不能把这组行数称为误报数。

[机读复核](2026-12-21-directional-inputs.json) · [复验步骤](../guides/data-gate-review.md) · [上批末包与释放的区别](2026-12-21-release-timing.md)

## 在三条人工记录上区分三个字段

| 记录 | 反向包数 | 反向总长度 | 反向头长 | 对第 13 维的贡献 |
|---|---:|---:|---:|---:|
| A | 1 | 0 | 0 | 0 |
| B | 1 | 0 | 20 | 0 |
| C | 0 | 0 | 0 | 1 |

若三条都在同一有效分钟，数总长度零会得到 3，数头长零会得到 2，按包数得到 1。[人工回归](../../tests/data_audit/test_gate_direction_features.py)对照[候选聚合](../../tools/data_audit/c17_g13u.py)与[分钟输入](../../src/core/traffic_anomaly/_release_minutes.py)两条代码路径。发布格式的[读取器](../../src/core/traffic_anomaly/_release_csv.py)仍检查整行。部分头长为负以及改值会改变判重的风险，见[前次统计](2026-12-21-benchmark-check.md)。本次未修补或删除来源行。

## 从头长零值推算第 13 维

以下采用固定的 [CICFlowMeter 历史实现](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc)作参考。要求分日统计与 [I1](2026-10-23-c17-i1-payload-audit.json)、[G13U](2026-10-24-c17-g13u-audit.json)对应同一批记录，字段含义、方向与有关计数保持不变。实际历史生成版本、参数和第三方检查脚本均未认证。特别是[公开脚本](https://github.com/pedro-fs-garcia/nids-xai-benchmark/blob/8aa2f61ccb1e4878cf349d9ff10c1c010419b221/scripts/inspecionar_cicids2017.py#L339-L345)与报告自述的摘要不同。

[IPv4 提取逻辑](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/PacketReader.java#L120-L163)对 TCP 和 UDP 读取头长与载荷长度。对走 DEFAULT 或 ICMP 分支的记录，推导假设其头长保留[初始值](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicPacketInfo.java#L13-L29)零。还假设一个方向完全没有包时相应的头长为零。以下整数和时间试算只回答指定条件下能推出什么。

- [第一次建流](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L196-L203)以当前包定方向。[非 TCP 超时重开](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L111-L132)及 [ICMP 特殊重开](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L174-L195)也按当前包设源端。[首包计入正向](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L161-L213)。因此字段为 0 或 1 的记录与正向包数为零的记录不相交。两类数量之和恰好等于每个文件的正向头长零值数。反向不能照搬这个等式。
- TCP 续接可能沿用旧方向。五日正向包数为零的 33 条记录，在该实现下只能出现在沿用方向且本段只有反向包的情形。不能把它们全算作超时。早期[选型说明](../project/CANDIDATE-DATA-DECISION-2026-10-23.md)中按首包确定方向的概括不宜直接套到这些续接段。
- 在一个文件内，反向头长零的条数减去反向包数零的条数，给出反向头长为零但有反向包的条数。其中可能包含其他协议。因此，源协议字段为 0 且有反向包的记录最多占这个差值。

| 测试日 | 差值 | 共同端点中含字段 0 的分钟 | 至少有一条字段 0 计入第 13 维的分钟下界 | 此前 15 分钟有此贡献的端点下界 | 此前 30 分钟有此贡献的端点下界 |
|---|---:|---:|---:|---:|---:|
| 周二 | 0 | 249 | 249 | 454 | 454 |
| 周三 | 5 | 264 | 259 | 475 | 475 |
| 周四 | 64 | 234 | 170 | 333 | 348 |
| 周五 | 33 | 240 | 207 | 397 | 412 |
| 合计 | 102 | 987 | 885 | 1,659 | 1,689 |

[当前分钟核算](../../tools/data_audit/gate_backward.py)把 102 条可能的例外全部扣给目标组，并允许每条单独占用一个分钟。于是至少 885 个不同的共同测试分钟有此贡献。根据[合格记录数的条件界](2026-12-21-zero-records.md)，四天共同资格内至少有 1,085 条字段 0 记录，再扣 102 条，至少有 983 条计入这一维。1,831 是共同输入资格数，实际模型共同分钟仍未知。

若还满足[上一批的提取与包时序前提](2026-12-21-release-timing.md)，四日可能留到文件尾的记录至多 45 条。扣除后至少 840 个共同测试分钟有一条这样的记录要等后续包触发。周二的差值为零，所以该日的至少两个跨分钟端点还可具体追到第 13 维。无法据此判定分数或报警发生了变化。

### 历史窗口里的同一条记录不能反复扣减

对每个共同端点 t，只看同一连续有效区间内的 [t−H, t)，不含当前分钟。给含字段 0 的分钟按时间编号，任一历史覆盖其中一段连续编号。即使没有逐行位置，也可以保守地让每条例外“占掉”一个完整的此类分钟。若整个历史内的所有此类分钟都被占掉，便无法保证它曾有字段 0 计入第 13 维。

[动态规划](../../tools/data_audit/gate_direction_history.py)用 r 个编号和至多 k 个例外计算最多能覆盖多少完整窗口。最优方案可以不取最后一个编号，或取长度为 x 的连续后缀，再与前 r−x 个编号的最优结果相加。枚举所有可能后缀，取最大值。窗口左右界单调，复用 [bisect](https://docs.python.org/3.14/library/bisect.html) 找出完整落入后缀的窗口数。[独立穷举](../../tests/data_audit/test_gate_direction_history.py)核对 2,240 组人工输入，包括重复窗口、缺口、空历史及恰好落在边界的命中。

正常候选中，P_U 与 P_A 的 27 个高完成流分钟分别按当前、H15、H30 计算，下界为 10、22、22。P_B 的 33 个下界为 10、24、26。各项独立计算，不能相加。这里回答的是这些记录是否参与原始计数，无法判断中位数、MAD 或报警会不会变。因此单独删去第 9 维仍可能保留未解析记录的影响。未做特征消融或指标估计。

## 两方向的包总长会不会在转整数时越界

[字段定义](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowFeature.java#L21-L24)和[输出](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L1168-L1171)把方向计数与方向总长度分开。[修订笔记本](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L61-L80)把包数和总长转成 int32，把两项头长转成 int16。两者范围不同。只把每天的包数最大值乘单包长度最大值，十个乘积全部大于 int32 正数上限 2,147,483,647，无法用这个粗界排除溢出。两项最大值也可能出自不同行。

### 用平均段长给同一条流的累计值设上限

以下推导要求载荷长度为非负整数、同一方向的统计与列表逐包同步成功、无中途替换，且发布和读取过程中跨过下述整数门槛的计数和商不会变成低于门槛的数。它不验证标签、生成环境或实际读写完整性。

1. [方向列表及摘要](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L130-L144)在[首包](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L180-L202)和[以后的包](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L216-L281)一起更新。[OpenJDK 参考实现](https://github.com/openjdk/jdk8u/blob/jdk8u412-b08/jdk/src/share/classes/java/util/ArrayList.java#L463-L466)的 ArrayList 成功追加时递增 int 长度，溢出时涉及[容量检查](https://github.com/openjdk/jdk8u/blob/jdk8u412-b08/jdk/src/share/classes/java/util/ArrayList.java#L232-L284)。这只能说明所查路径成功完成时的范围，不能绑定实际 JVM。
2. 提取器[依赖声明](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/pom.xml#L42-L44)指定 Commons Math 3.5。[SummaryStatistics](https://github.com/apache/commons-math/blob/b3c5dae8f253fcb4484e5cd3cc5662587803efc2/src/main/java/org/apache/commons/math3/stat/descriptive/SummaryStatistics.java#L149-L183)逐个更新[默认 Sum](https://github.com/apache/commons-math/blob/b3c5dae8f253fcb4484e5cd3cc5662587803efc2/src/main/java/org/apache/commons/math3/stat/descriptive/summary/Sum.java#L73-L94)。[方向平均段长](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L319-L329)以同一方向的和除以该方向列表长度，[写到第 62、63 项](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L1273-L1276)。这里用的是 Segment Size Avg，不能改用独立更新的 Packet Length Mean。
3. 对每个文件的每个方向，令 N 为包数最大值，K 为报告平均段长最大值下取整再加一。若某条流的真实方向总长 S 达到 N×K，非负整数的累计在达到这个可精确表示的小整数门槛前没有取整损失。达到后累计值不会变小。即使分母取 N，[商](https://docs.oracle.com/javase/specs/jls/se17/html/jls-15.html#jls-15.17.2)也至少为可精确表示的 K，与报告最大值冲突。空方向总长为零。故 `S ≤ N × K − 1`。例如周五正向 207,963 × 5,776 − 1 = 1,201,194,287 字节。

十组中的最大条件上界就是该值。若只约束包数不越过 300,000 的门槛、方向平均段长不越过 6,000 的门槛，则统一上界为 299,999 × 6,000 − 1 = 1,799,993,999 字节。两种界都在 [int32 范围](https://docs.oracle.com/javase/specs/jls/se17/html/jls-4.html#jls-4.2.1)内。若列表分母与同方向计数不同或读写未保持门槛，推导就不成立。[人工反例](../../tests/data_audit/test_gate_lengths.py)保留了这种情况。

### 分钟内相加

对于已发布的非负列，[按天复算](../../tools/data_audit/gate_lengths.py)以该列非零行数乘该列最大值，再对五日求和。以下是任意子集的宽松上限，单位分别为个和源字段字节。实际分钟峰值仍未知。

| 特征 | 正向 | 反向 |
|---|---:|---:|
| 包数和 | 435,998,505,561 | 571,411,398,957 |
| 总长度和 | 5,252,853,969,730 | 1,118,690,940,501,493 |

同类双向相加也小于 2 的 53 次方。这仅保证对应整数可以精确转换为 [binary64](https://numpy.org/doc/stable/reference/generated/numpy.finfo.html)。[磁盘聚合](../../src/core/traffic_anomaly/_release_disk.py)对这四项用整数累计，对时长分位点另用 [Fraction](https://docs.python.org/3.14/library/fractions.html)。不能把整数上限外推到浮点分位值、log1p、标准化、历史残差或模型的 float32 输入。

本批复用[固定报告核验](../../tools/data_audit/gate_report.py)，不下载或读取真实载荷、索引，不运行上游程序和真实模型。S2 Data Gate 保持 BLOCKED。

## 发布的正反方向能否代表实际发起方

2026-12-28仅补充[生成环境的版本细化与缺口](2026-12-21-gate-source-review.md)：Java依赖和native库路径分记，仍未绑定实际执行。端口0问题不等于协议0成因，未据此重判方向、删记录或更改以下条件推导。

不能直接等同。修订作者在[标注程序的讨论](https://github.com/GintsEngelen/CNS2022_Code/pull/3#issuecomment-1719036164)中指出，部分 TCP 连接的采集顺序异常，先看到 SYN-ACK，再看到 SYN。若按首包定方向，就可能把发起方与响应方对调。提取器在 [2023-09-06 的改动](https://github.com/GintsEngelen/CICFlowMeter/commit/e9a987559f0e5687628b6dc385d528048c4e2312)中处理了以 SYN-ACK 建流的情形。该改动晚于 [I1 记录](2026-10-23-c17-i1-payload-audit.json)中的 Last-Modified（2023-04-27）。修改时间不能充当生成版本。没有证据表明这项改动已用于手上的文件。也不能将[后来提出的去重方法](https://github.com/GintsEngelen/CNS2022_Code/pull/4)当作已实施步骤。

**如何判断这是否会影响本项目。** 复用[发布分钟包人工构造器](../../tests/core/release_minute_package_cases.py)，在同一分钟固定一条 UDP 记录和一条 TCP 记录。保留标签、时间和总量，**只交换 TCP 的两对方向字段**，再用既有编解码器往返验证。表中每组斜线前后为发布的正向和反向。

| 人工输入，交换之前 | 分钟包数，交换前 → 后 | 分钟长度，交换前 → 后 | 反向包数为零的记录数 |
|---|---|---|---|
| UDP 4/3、40/30，TCP 5/2、50/20 | 9/5 → 6/8 | 90/50 → 60/80 | 0 → 0 |
| UDP 同上，TCP 5/0、50/0 | 9/3 → 4/8 | 90/30 → 40/80 | 1 → 0 |

第二行的分钟始终有反向包。第 13 维逐条判断反向包数是否为零，再数符合条件的记录，因此仍会变化。初次试验假定 13 维都不变，两例均失败。[六种人工对照](../../tests/data_audit/test_direction_swap.py)还覆盖反向单侧、包数相同而长度不同、长度为零和完全对称等情形。四个方向和及第 13 维都可能变。其余八维、分钟资格和三种标签解释在这个受控对照中不变。

这个试验不涉及重建连接或重新标注。不能据此估计真实受影响行数、检测分数或报警变化。**只解释发布列的方向**，不擅自纠正、补包或按发起者归因。若要解释实际通信方向，需要可核实的提取版本及采集顺序证据。
