# CICIDS2017 修订版的版本与标签证据复核

核查日期为 2026-12-21，适用于 [C17-I1 既有离线审计](2026-10-23-c17-i1-payload-audit.md)中的五份发布 CSV。**作者保存的逐日标签频数与项目审计完全相符，且能区分修订前后的标注规则。** 同期提取器可以解释 91 列结构和正无穷流率。仍缺发行物到确切提取器、执行环境和参数的绑定，未改变 [D1–D6 的决定状态](2026-11-06-pilot-readiness-review.md)。Data Gate 保持 `BLOCKED`。

本轮仅查作者网站、开源代码与仓库中已有的脱敏聚合。没有获取数据载荷、重读真实文件、执行作者脚本或更改标签。真实预处理、模型拟合、评分、阈值校准和正式实验均为 `NOT_RUN`。复核输入见 [I1 聚合](2026-10-23-c17-i1-payload-audit.json)，独立摘录见 [作者频数及字段摘要](2026-12-21-gate-source-counts.json)。

## 1　哪一版标注更接近发布包

[CNS 2022 作者说明](https://intrusion-detection.distrinet-research.be/CNS2022/index.html)指向修订工具和标注仓库。[同期 README](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/README.md#L31-L48)指定离线提取后使用 `CICIDS2017_labelling_fixed_CICFlowMeter.ipynb`。我们读取其保存的输出，没有使用名字含 `original_version` 的对照脚本。

- [2023-04-27 的标注修复](https://github.com/GintsEngelen/CNS2022_Code/commit/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871)记录时间为 14:47:30 UTC。I1 原获取记录的 HTTP Last-Modified 为同日 14:41:35 UTC。两者相差 355 秒。服务器修改时间不等于生成时间，无法据此认证使用过哪次提交。
- [该提交的固定版 notebook](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb)与 [后续 f0ce502 快照](https://github.com/GintsEngelen/CNS2022_Code/blob/f0ce502818e59e6cd062720ab2286c5ff6f2bdec/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb)的文件 blob 都为 `f20f71174c2a7712a9a7dc916bd62820d8910814`。这一点解释了为什么晚于归档的代码快照也可用于复核作者当时保存的频数。
- 对照 [直接父提交 ba9046b](https://github.com/GintsEngelen/CNS2022_Code/blob/ba9046be2044b22fe880d5769c1431d8bb883507/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb)，文件 blob 为 `b75588ecdbee9e936f275b38f9a093bdf53ea73c`。两个版本的五日行数相同，只核对总量无法区分它们。

按 I1 的 `file_id_order` 将各日与 `release_record_profile.files` 对齐。作者输出所列预处理后行数、标签频数、Attempted 类别频数逐项核对。下表括号以外的计数均以流记录为单位，末列的两项是当天实际列出的标签数和类别码数。

| 文件 | 行数 | BENIGN | Attempted 类别码 0–6 合计 | 分项核对数（Label / Category） |
|---|---:|---:|---:|---:|
| 周一 | 371,624 | 371,624 | 0 | 1 / 1 |
| 周二 | 322,078 | 315,106 | 39 | 5 / 4 |
| 周三 | 496,641 | 319,120 | 5,876 | 10 / 6 |
| 周四 | 362,076 | 288,172 | 1,997 | 10 / 4 |
| 周五 | 547,557 | 288,544 | 4,067 | 5 / 2 |
| 合计 | 2,099,976 | 1,582,566 | 11,979 | 31 / 17 |

五天共核对 5 项行数、31 项分日标签频数、17 项分日类别频数，修订版与 I1 的差异均为零。合并相同键后得到 27 个标签原词和 8 个类别码，其总频数也逐键相符。作者输出只有两组边际频数，无法由此证明每行、标签和类别的配对、时间顺序或文件字节相同。

**有区分力的反例在周三。** [父提交的周三输出](https://github.com/GintsEngelen/CNS2022_Code/blob/ba9046be2044b22fe880d5769c1431d8bb883507/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L256-L297)与 [修复后的周三输出](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L256-L277)有四项差异。旧单元格重复打印了同一张表，仅取一次。旧表未列出类别 5，机读摘要保留 `null`。

| 项目 | 修订前 | 修订后 | I1 |
|---|---:|---:|---:|
| DoS Slowloris | 3,997 | 3,859 | 3,859 |
| DoS Slowloris - Attempted | 1,709 | 1,847 | 1,847 |
| 类别 −1 | 490,903 | 490,765 | 490,765 |
| 类别 5 | 未列出 | 138 | 138 |

[修复后的标注规则](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L288-L321)把一次错误启动单列为类别 5，并调整了正常启动时段。I1 自身的交叉频数中，这 138 条都属于 Slowloris 的 Attempted 标签。两组变化对应同一规模，不能相加或解读为 138 个攻击分钟。

## 2　提取器、时间和未解析协议

先查归档修改日期之前的 [CICFlowMeter 13a0615 快照](https://github.com/GintsEngelen/CICFlowMeter/commit/13a061520b862d605eea746c79ca4033b30d98fc)，再用更新的快照检验可区分性。这里只比较具体代码路径，没有认定当时运行的二进制。

| 核查点 | 直接证据 | 对本项目的影响 |
|---|---|---|
| 表头 | [枚举顺序](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowFeature.java#L13-L105)及 [表头生成](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowFeature.java#L156-L167)产生 89 个名称，blob 为 `fd57c78b582574c32210a8dd2331439398f77ced`。标注脚本启用行号并追加分类列 | 在表头首尾分别加 `id`、`Attempted Category` 后，91 项与 I1 同名同序。[另一快照](https://github.com/GintsEngelen/CICFlowMeter/blob/c769306bb302d13066ebb6a3519b2a987f862c87/src/main/java/cic/cs/unb/ca/jnetpcap/FlowFeature.java#L13-L105)也给出同样顺序，不能唯一定位版本 |
| 反例 | [4dd5319 的枚举](https://github.com/GintsEngelen/CICFlowMeter/blob/4dd5319ad36457010d7a406505790b17a5828108/src/main/java/cic/cs/unb/ca/jnetpcap/FlowFeature.java#L90-L111)实际共有 94 个名称，增加反向特征和重传项，末段 `Total TCP Flow Time` 换成 `Total Connection Flow Time` | 不按最新枚举重命名原列。[上游问题 #5](https://github.com/GintsEngelen/CNS2022_Code/issues/5)提出改名，未见作者据此修订本发行物 |
| 时间 | [作者文档](https://intrusion-detection.distrinet-research.be/CNS2022/Tools_Documentation.html)描述 UTC 微秒。[离线读取器](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/worker/ReadPcapFileWorker.java#L151-L155)启用 IPv4、关闭 IPv6。[IPv4 路径](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/PacketReader.java#L120-L134)读取微秒。[Ex 导出路径](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L1152-L1166)调用 [时间格式器](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/DateFormatter.java#L27-L40)，按微秒构成 Instant，再去掉文本中的 Z | 解释了无偏移文本如何与 UTC 解释相容。标注函数用纳秒表示规则边界，不能据此把 CSV 持续时间解释为纳秒。不能从文字精度证明采集硬件精度 |
| 时间可用性 | Ex 导出持续时间为最后观测时刻减开始时刻。[超时检查](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L80-L109)可由后续包触发。[文件读完后](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/worker/ReadPcapFileWorker.java#L196-L206)还会 [输出剩余流](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L299-L307) | 可用开始时间加持续时间作离线末包代理。实际导出延迟未知，120 秒配置不能替代每行的写出时刻 |
| 协议 0 | [协议字段](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicPacketInfo.java#L13-L17)初始为 [DEFAULT 0](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/ProtocolEnum.java#L3-L9)。[离线 IPv4 解析](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/PacketReader.java#L131-L192)识别 ICMP、TCP、UDP，其他分支可能保留初值。[建流](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L205-L214)从包对象取协议值 | 可解释双端口和长度均为 0 的未解析路径，不能确定物理协议。[G13U 已有审计](2026-10-24-c17-g13u-audit.md)中实际协议码只有 0、1、6、17。后续版本新增的 SCTP 和 IGMP 支持不用于追认早期记录 |

[周五 Portscan 标注调用](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L598-L606)按时段和端点筛选，没有附加协议或端口限制。[通用标注函数](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L93-L123)只在传入相应过滤条件时才检查端口。因此未解析记录也可能获得 Portscan 标签。原审计中 1,510 条协议 0 记录里有两条 Portscan，这些标签应保留。公开脚本还对一个特定方向的流标识做了单独归类。I1 正向精确匹配 0、反向线索 1,184，不能扩大匹配范围来推断真实身份。

### 时间说明的两处反例

[作者 2017 年分项说明](https://intrusion-detection.distrinet-research.be/CNS2022/CICIDS2017.html)同时给出可读钟面和 Unix 时间。将 Unix 秒整数部分按 UTC 转换，保留小数后与代码的纳秒整数对照，发现两处不能直接照抄的边界。

1. 第 5 节 Slowloris 的一处文字结束时间为 `2017-07-05 14:20:08.91578`，同处 Unix 秒 `1499260278.500956000` 对应 `13:11:18.500956`。后者与修订标注代码的上界相符。
2. 第 12 节 Botnet 的类别 1 起点写作 `2017-07-07 14:03:14.356593`，[代码起点](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L611-L619)为同日 `14:03:00`，相差 14.356593 秒。

标注函数比较流开始时刻与两端均包含的规则边界。项目据发布记录的名义完成时间划分左闭右开分钟桶，两者用途不同。保留发布标签，不用网页时段重新打标、推算时区或重选切分。上述差异对具体行和分钟的影响未核验。

### 为什么全列删除缺失值后仍会看到正无穷

I1 在五条持续时间为零的记录中发现两项正无穷流率。此前参照的较新导出器会写 −1。核查历史快照后，可以给出一条与发布数据相容的机制。

1. [早期 Ex 路径](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L1193-L1199)把总长度和包数分别除以持续秒数。按 [Java 浮点除法规则](https://docs.oracle.com/javase/specs/jls/se17/html/jls-15.html#jls-15.17.2)，正的有限数除以正零会得到正无穷。[2023 年 9 月的变更](https://github.com/GintsEngelen/CICFlowMeter/blob/9caefd056f93577128a676aa572ade8466a2c37b/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L1202-L1208)才在这一对比路径加入零时长返回 −1 的处理。
2. [作者预处理](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L39-L59)先读 CSV，再将字符串 `Infinity` 转缺失、做数值转换并全列 `dropna`。以 [pandas 1.5.3 的 C 解析器](https://github.com/pandas-dev/pandas/blob/v1.5.3/pandas/_libs/parsers.pyx#L1547-L1652) 为例，浮点列可能在读取时已将该文本解析成数值正无穷。此时[字符串精确替换](https://pandas.pydata.org/pandas-docs/version/1.5/reference/api/pandas.DataFrame.replace.html)不匹配，[默认缺失判定](https://pandas.pydata.org/pandas-docs/version/1.5/reference/api/pandas.DataFrame.isna.html)也不会将其视作缺失。

这条路径说明五条记录可以与脚本中的 `dropna` 并存。未取得作者 pandas 版本、实际列类型和运行参数，未重现其环境。仍无法推断上游丢弃的流量或从空桶认证正常。当前 G13U 不使用这两项流率，维持已有字段级有效性检查。

### 2026-12-28 增补：区分Java依赖、native库与实际生成记录

本次只细化公开版本史，没有取得既有ZIP到实际生成环境的绑定。提取器[PR10](https://github.com/GintsEngelen/CICFlowMeter/pull/10)于2022-07-25 20:30:07 UTC合并为[e3bb9ce](https://github.com/GintsEngelen/CICFlowMeter/commit/e3bb9ce18d349ffb274d3bea05bf80f37eabec46)，是[13a参考提交](https://github.com/GintsEngelen/CICFlowMeter/commit/13a061520b862d605eea746c79ca4033b30d98fc)的直接父提交。差异涉及命名为r1500的Windows/Linux native库，未读取或运行这些二进制。PR报告的源/目的端口0不能直接解释发布记录的协议字段0，不能据此删除或重新归类未解析记录。

固定Gradle的[Java依赖](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/build.gradle#L20)为1.4.r1425-1g，而execute/exeCMD及[native分发路径](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/build.gradle#L143-L150)指向r1500。两种声明须分记；源码和目录名不能证明实际加载的库，也不是二进制兼容性实测。

[PR11](https://github.com/GintsEngelen/CICFlowMeter/pull/11)于2022-10-20 19:23:12 UTC合并为13a，只为既有乱序处理结论补日期。[实际worker控制流](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/worker/ReadPcapFileWorker.java#L168-L214)仍处理乱序分支之外的addPacket并最终导出；成功导出不认证输入有序，CSV行倒退不证明PCAP包乱序。去重回退、固定notebook同blob仍是前文旧证据，不重复计为新发现。

以下只展开原有生成绑定缺口，不新增或降低Gate条件：

| 待绑定对象 | 当前可核内容 | 仍缺内容 |
| --- | --- | --- |
| 同一ZIP及五个成员 | 既有本地身份和公开旁证保留 | 作者校验或可对应同一发行物的生成回执 |
| 提取器与运行依赖 | 参考提交、Java/native声明可区分 | 实际提交、加载库、环境和启动入口 |
| 预处理及排序 | [固定README](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/README.md#L31-L45)要求pcapfix、reordercap并列默认超时 | 实际工具版本/完整命令、输入排序结果和超时配置 |
| 标注与导出 | 保存频数、固定代码和格式路径可对照 | 同一批输入的实际标注执行及逐行/导出时间绑定 |

本增补仅对应候选修订CSV人口，不将13/26维候选迁入134/268生产契约。没有访问数据链接、下载载荷、执行作者程序或运行模型；时区、采集覆盖、D1–D6及真实研究的未决/未批准状态保持，Data Gate仍BLOCKED。

## 3　可复用部分、许可与待定事项

| 依据 | 本次复用与限制 |
|---|---|
| [UNB 数据说明](https://www.unb.ca/cic/datasets/ids-2017.html)和[数据 FAQ](https://www.unb.ca/cic/datasets/) | FAQ 对其数据的使用及再分发提出数据集和相关论文引用要求。保留原数据出处。该说明不能单独证明修订作者新增标签的再分发许可 |
| [修订数据下载说明](https://intrusion-detection.distrinet-research.be/CNS2022/Dataset_Download.html) | 作者允许根据预处理决定如何合并 Attempted，有疑问时倾向并入良性，提醒勿将其当独立模型类别。项目 P_U 的未知是筛选评价分母的标志，不进入模型。P_B 接近作者建议。P_U、P_B、P_A 在 [D1 方案](2026-10-30-limited-pilot-proposal.md)中仍待决定 |
| [标注仓库](https://github.com/GintsEngelen/CNS2022_Code)及 [提取器许可](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/LICENSE.txt#L1-L23) | 前者要求引用，未核到允许移植整个 notebook 的明确软件许可。本次复用输出频数和字段定义。后者有独立软件许可和署名提示，不向数据、标签或另一仓库推定相同授权 |
| [去重修改讨论](https://github.com/GintsEngelen/CNS2022_Code/pull/1#issuecomment-1656495624)和[回退记录](https://github.com/GintsEngelen/CNS2022_Code/pull/2) | 讨论指出时间邻近的不同包可能被误删。该修改后来回退。既有全列精确重复核查仅覆盖发布 CSV，不能排除采集层重复。不移植包级去重脚本 |
| [本地标签判别](../../tools/data_audit/c17_payload.py)及 [G13U 审计器](../../tools/data_audit/c17_g13u.py) | 沿用原标签词表、类别冲突拒绝、未解析通道和三政策口径。无需重提取原网络包来核对已发布记录的频数。本轮未获得新的作者校验值、配置清单或端到端导出时间证据 |

**对 Gate 的影响。** 可以将“分日频数是否对应作者修订后输出”和“是否存在完全兼容的历史表头”两项记为已核对。D1 的研究端点、D2 有限样本代表性和 D3 切分与时间假设仍需单独决定。精确生成绑定、采集覆盖和导出延迟是当前证据的限制，不能据此否认已经完成的发布记录审计，也不能据此放行真实模型。

## 4　查询路径与离线复查

2026-12-21 从 [作者主页](https://intrusion-detection.distrinet-research.be/CNS2022/index.html)进入工具文档、分项说明和[目录](https://intrusion-detection.distrinet-research.be/CNS2022/Datasets/)。以 `"CICIDS2017_improved.zip" checksum sha256` 和 `"CICIDS2017_improved.zip" "license" "Engelen" CNS2022` 检索，复核 UNB 及作者站点、两个作者仓库的提交、问题、[标注仓库发布页](https://github.com/GintsEngelen/CNS2022_Code/releases)与[提取器发布页](https://github.com/GintsEngelen/CICFlowMeter/releases)。所见发布页为网页索引快照。未在所查材料找到同一 ZIP 的作者校验值或完整生成清单，不能据此断言其他渠道不存在。GitHub 普通网页的部分讨论加载失败，改用只读仓库接口核对评论和固定文件。

机读摘要的 `files` 来自修订后 notebook 五个工作日的已保存输出，键为标签原词和类别码字符串。`extractor.header` 来自历史枚举首参数。交叉核对使用 I1 聚合文件的 LF 规范化 SHA-256，和原 ZIP 的 SHA-256 分开记录。下列片段在仓库根目录使用 Python 标准库复查，仅读两个公开 JSON。它验证本地摘录与审计的关系，不在线认证上游。

```python
import hashlib
import json
from collections import Counter
from pathlib import Path

root = Path("docs/research")
ref = json.loads((root / "2026-12-21-gate-source-counts.json").read_bytes())
raw = (root / "2026-10-23-c17-i1-payload-audit.json").read_bytes()
assert hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() == ref["audit_sha256_lf"]
doc = json.loads(raw)
profile = doc["release_record_profile"]
assert ["id", *ref["extractor"]["header"], "Attempted Category"] == doc["header"]
assert doc["all_five_headers_identical"] and len(ref["files"]) == 5
for key in ("labels", "attempted_categories"):
    pooled = Counter()
    for a, b, day in zip(ref["files"], profile["files"], doc["file_id_order"], strict=True):
        assert day == a["day"] + ".csv" and a["file_id"] == b["file_id"]
        assert a[key] == b[key] and sum(a[key].values()) == a["rows"] == b["rows"]
        pooled.update(a[key])
    assert dict(pooled) == profile[key]
    print(key, len(pooled), sum(pooled.values()))
```

本次核对两组输出分别为 `labels 27 2099976`、`attempted_categories 8 2099976`。结果仅说明频数匹配。
