# 按末包归入一个分钟，届时能拿到完整流吗？

2026-12-21，S2 离线审计。**只凭末包不能保证。** 按下列生成条件推算，四个测试日的 1,831 个共同有效输入分钟中，至少 14 个分钟有流的末包落在本分钟，而提取器最早也要处理到下一分钟的包时间才能释放这条记录。周二至周五的下界分别为 2、4、3、5。

这里的“释放”指提取器把一条流交给输出流程。14 是基于汇总的下界，实际受影响的分钟及其标签、写入时刻、分数变化均未知。历史离线输入仍按原规则归桶。**不能据此报告分钟结束时的在线检测效果。** Data Gate 保持 BLOCKED。

## 一条人工流怎样跨过分钟边界

设超时为 120 秒，同一双向键有三个包，第一包开流。第二包仍属这条流。第三包距第一包严格超过 120 秒，取出前一条流，同时开启下一条流。下表按包时钟计时，分钟区间左闭右开。

| 情形 | 首包 | 末包 | 触发下一条流的包 | 前一条流来得及在末包所在分钟释放吗 |
|---|---|---|---|---|
| 整分钟开流 | 12:00:00 | 12:01:59 | 12:02:00.000001 | 否，已进入下一分钟 |
| 所有包后移两秒 | 12:00:02 | 12:02:01 | 12:02:02.000001 | 两包在同一分钟，实际写出时刻未知 |

两例的流时长都是 119 秒。若第三包与首包恰好相隔 120 秒，该版本的超时条件仍不成立。120 秒是可编辑的默认参数，不能设定为每条流的延迟。

## 从公开实现核对时间含义

先看作者的[离线生成步骤](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/README.md#L31-L48)。下表固定参考 CICFlowMeter 提交 `13a061520b862d605eea746c79ca4033b30d98fc`，仅复核实现和调用关系。没有执行上游程序，也没有证据把当前发行物精确绑定到这个提交或某次界面设置。

| 环节 | 可核事实 | 影响 |
|---|---|---|
| 输入 | [界面默认值](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/flow/ui/FlowOfflinePane.java#L249-L259)经[参数读取](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/flow/ui/FlowOfflinePane.java#L346-L355)传给工作线程。[每文件新建生成器](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/worker/ReadPcapFileWorker.java#L151-L206)并启用 IPv4，检测到乱序仍会处理 | 逐日重置是条件。CSV 相邻行的时间倒退不能证明输入包乱序 |
| 时间 | [IPv4 取时](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/PacketReader.java#L120-L134)用微秒。[首包](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L173-L179)、[后续包](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L281-L286)记录首个及最后处理的包时刻。[导出](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicFlow.java#L1152-L1166)以两者之差为流时长 | 名义完成等于开始加流时长。乱序时最后处理的包未必有最大时间戳。不可换成累计 TCP 连接时长 |
| 解析 | [时间格式化](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/DateFormatter.java#L27-L40)从纪元时刻生成文本，再去掉 UTC 标志。[标注脚本](https://github.com/GintsEngelen/CNS2022_Code/blob/7f862bf6f9dcd5b327dfeaff0d68ff29256fb871/Labelling/CICIDS2017_labelling_fixed_CICFlowMeter.ipynb#L61-L80)有数值窄化步骤 | UTC 与微秒解释有依据，发布链条仍缺实际版本、参数与逐项保真证明 |
| 键与触发 | [正反向查键](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/BasicPacketInfo.java#L75-L82)和[严格超时分支](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L71-L133)仅在处理同键包时比较它与首包的时差。[后续分支](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L144-L202)另含 TCP 标志和 ICMP 条件 | 本推导只针对协议字段为 0 且走 [DEFAULT](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/ProtocolEnum.java#L3-L9) 的记录。该值无法说明实际物理协议 |
| 写出 | [监听回调](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/worker/ReadPcapFileWorker.java#L244-L245)经 [Swing 异步通知](https://docs.oracle.com/javase/8/docs/api/javax/swing/SwingWorker.html#firePropertyChange-java.lang.String-java.lang.Object-java.lang.Object-)交给[界面](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/flow/ui/FlowOfflinePane.java#L391-L403)和[单线程队列](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/flow/ui/FlowOfflinePane.java#L60-L64)。[文件尾](https://github.com/GintsEngelen/CICFlowMeter/blob/13a061520b862d605eea746c79ca4033b30d98fc/src/main/java/cic/cs/unb/ca/jnetpcap/FlowGenerator.java#L280-L307)另行写出剩余流 | [串行队列](https://docs.oracle.com/javase/8/docs/api/java/util/concurrent/Executors.html#newSingleThreadExecutor--)不能给出写出时延。不能从行顺序、末包时间或读包结束推定何时已取得完整文件 |

## 推算的前提

五日各有一个按包时间排序的输入文件，各用一个不中途重置的生成器。协议字段为 0 的记录走上表分支。原同向标识与双向键的对应保持不变，计数无碰撞。每条生成的流至多写出一次，允许部分记录未保留。开始与时长精确保留整数微秒，窄化没有改值，五日使用同一个整数超时参数 T，登记区间与完成桶不变。若分批重开、重复输出、时间或标识改写，这些下界需要重审。

复核只读取[固定清单](../../tools/data_audit/gate_profile.py)中的四份聚合与配置。主要使用 [I1](2026-10-23-c17-i1-payload-audit.json) 的逐日起点、时长和标识计数，以及 [G13U](2026-10-24-c17-g13u-audit.json) 的协议字段为 0 的占用分钟、段外数和有效区间。复用[占用核对](../../tools/data_audit/gate_unresolved.py)，没有读取流量记录或索引。

### 等后续包才能释放的行

同一文件内，一个双向键在文件尾至多有一条未释放记录。不同方向的标识可能对应同一个双向键，所以同向标识数给出文件尾记录数的上界。不能把五天的标识去重后只扣一次。

| 日 | 字段为 0 的行 | 文件尾至多 | 至少等到后续同键包 | 同一反向参考标识出现次数 |
|---|---:|---:|---:|---:|
| 周一 | 305 | 11 | 294 | 235 |
| 周二 | 311 | 10 | 301 | 235 |
| 周三 | 318 | 10 | 308 | 246 |
| 周四 | 281 | 13 | 268 | 235 |
| 周五 | 295 | 12 | 283 | 233 |
| 总计 | 1,510 | 56 | 1,454 | 1,184 |

四个测试日共 987 个共同输入分钟包含字段为 0 的记录。即便 45 条可能的文件尾记录各占一个分钟，仍有至少 942 个分钟含后续包触发的流。每个共同端点此前 30 分钟里，每日最少有 14 个分钟含此类字段。扣除每日文件尾上限，仍分别至少有 4、4、1、2 个历史分钟包含后续触发的流。**后续触发既可能在同一分钟，也可能在后一时间段。** 不能推断计算历史偏离时仍缺记录。

### 从同键起点约束 T

相同反向参考标识在一天出现 n 次。相邻开流至少隔 T+1 微秒。令 S 为当日最早起点到最晚可能起点的跨度，后者取全日最大起点与字段 0 最后占用分钟右界减 1 微秒两者的较小值。于是 `T ≤ floor(S / (n−1)) − 1`。同时每条已保留流的时长都不超过 T。

周三有 246 次。只按全日开流跨度算，上界为 124,295,806 微秒。引入最后占用分钟后，S 至多为 30,377,915,627 微秒，上界收紧至 123,991,491。合并五日最大时长，下界为 119,999,998 微秒。**必要区间包含 120 秒，无法唯一确定 T。** 见[时间约束程序](../../tools/data_audit/gate_timeout.py)。

每日按起点排序的相邻参考行共 1,179 对。用最小间隔 119,999,999 微秒计算，首尾间额外开流至多 `floor(S / 119999999) + 1 − n` 次，逐日为 8、9、8、8、9。因而至少 1,137 对中，后一条的首包直接触发前一条释放。该界不约束其他键或两端之外的删失。

### 至少有多少个分钟来不及取得全部记录

只计算四个测试日。逐日取最后一段连续有效区间，去掉前 30 个预热分钟，得到共同端点范围。记最早开流为 F，最小间隔为 g，最大时长为 D。枚举落在目标范围之前的参考末包数 p。若有 p 条，其开流也必在左界前，首个目标内触发不早于 F+(p+1)g。对每个含字段 0 的目标分钟，放宽为只要有空位就允许安排一次同键触发。

1. 该分钟起点为 m。触发不能早于 m+g−D，也不能早于上次已安排触发加 g。两者及首个限制取最大值。若仍小于该分钟右界，就占用这个最早位置。将某次选择提前不会压缩后续可行位置，跳过的触发和未保留行只会让这个估计更宽。
2. 对每个 p 求“p 加同分钟触发容量”的最大值。所有段外行都先扣给右侧。文件尾不早于当天最大名义完成时刻，已到达或越过目标右界，无法把范围内的行提前释放。
3. 余数给出跨分钟记录数下界。一条流跨分钟才释放时，下次同键开流也已经离开该分钟，因此这些记录分属不同末包分钟。

| 日 | 共同端点 | 含字段 0 | 同键次数 | 最大和处的 p | 同分钟容量 | 右侧至多 | 跨分钟下界 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 周二 | 454 | 249 | 235 | 17 | 215 | 1 | 2 |
| 周三 | 475 | 264 | 246 | 17 | 225 | 0 | 4 |
| 周四 | 452 | 234 | 235 | 17 | 213 | 2 | 3 |
| 周五 | 450 | 240 | 233 | 17 | 210 | 1 | 5 |

例如周三至少有 246 − 17 − 225 − 0 = 4 个。按当前、H15、H30 分别复算，下界依次为 16、15、14。当前视图保守忽略两个早期孤立端点。三个集合重叠，不能相加。

[主算法](../../tools/data_audit/gate_crossing.py)按触发时刻贪心安排。[独立测试](../../tests/data_audit/test_gate_timing.py)复用 [bisect_left](https://docs.python.org/3/library/bisect.html#bisect.bisect_left) 定位可行桶，用动态规划按代价保留最早下一起点，分别代入必要下界与默认超时。两种实现均逐日核对三组结果。另有[微型时间轴穷举](../../tests/data_audit/test_gate_crossing.py)和[重置、缺失反例](../../tests/data_audit/test_gate_timeout.py)。[复验命令](../guides/data-gate-review.md) · [机读结果](2026-12-21-release-timing.json)

**放宽一个前提。** 若其他条件保持，只允许每天单独设定 T，则用各日最大保留时长加 1 微秒代替 g。两种算法在 H30 上均得 0、4、0、0，合计至少 4 个分钟。周三仍取到五日共同下界。其他三日的 0 仅说明按这些约束暂时推不出正下界，不表示没有跨分钟的记录。这项敏感性检查仅衡量假设的影响。

## 准入还缺什么

若研究限定为离线回顾，仍需明确批准末包代理的用途、标注政策和切分。若要回答实时可用性问题，还需有来源依据的生成版本、运行参数、输入顺序与流释放或接收时刻。当前证据无法决定应把哪些记录移到另一分钟。未平移桶、改变标签、删除记录、训练模型或计算正式误报与漏报。
