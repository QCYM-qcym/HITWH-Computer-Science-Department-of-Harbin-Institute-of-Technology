# 加入近期历史，能让网络流量报警更准吗？

**本科毕设文献综述与复用建议 · 2026-12-28**　对应[开题报告 V0.40](../reports/开题报告-V0.40-公开文本.md)和[后续数据审计](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-gate-readiness.md)。下文的实验安排是建议，真实数据训练和正式比较尚未开展。

**最值得做的是把两种方法的报警逐分钟对齐。** 看看原来错报的高峰有多少恢复正常，再检查原来能发现的攻击有多少反而漏掉了。两项变化放在一起，才能判断参考历史是否值得。现有自编码器和隔离森林就能支撑这个问题。

## 时间有限，先看这四篇

| 先读哪一处 | 读完能做什么 |
|---|---|
| [第 1 篇](https://www.giovanniapruzzese.com/files/papers/ares21/ares21.pdf) Corsini 等，摘要和两套数据的比较 | 解释为什么要保留只看当前的模型，为什么结果有可能持平。 |
| [第 14 篇](https://intrusion-detection.distrinet-research.be/CNS2022/index.html) Liu 等，[修订版逐类说明](https://intrusion-detection.distrinet-research.be/CNS2022/CICIDS2017.html) | 解释“攻击尝试”和明确攻击混在一分钟里时，标签为什么难定。 |
| [第 12 篇](https://www.mdpi.com/2306-5729/10/3/33) Camacho 与 Rodríguez-Gómez，图 11–13 | 学习从一段高分曲线找到变化字段，再判断证据够不够。可用于设计回放页。 |
| [第 17 篇](https://arxiv.org/abs/2109.05257) Kim 等，摘要及逐点调整实验 | 解释为什么攻击持续十分钟，只报过一次，不能写成十分钟全检出。 |

## 相关研究怎么串起来

### 相同的流量数值，放进不同的历史中意味着什么

假设某项计数现在是 500。它之前一直在 480 到 520 之间波动，和它之前一直在 50 附近波动，这两种情况值得区别对待。第二种变化更突然，但突然增加也可能来自正常业务。模型能否用好这条线索，需要用有标签的数据检验。

梁昇等用滑动窗口更新正常流量基线 [3]。Kitsune 进一步把不同时间尺度的统计量交给自编码器处理 [5]。USAD 保留以当前时刻结尾的连续窗口 [6]。三者的区别在于给模型保留了多少过去的信息。保留整段序列能看到先后顺序，压缩成近期水平和波动大小更省输入空间，却可能分不清逐渐上升和逐渐下降。比如 1、2、3 与 3、2、1 的中位数和 MAD 都相同。

本课题可以把每个字段当前的值和它偏离近期水平的程度一起输入。中位数表示近期常见水平，MAD 表示通常偏离这个水平有多远。Hochenbaum 等在云监控中使用过这两种统计量 [4]。这里借用的是抵抗少量极端值的思路。若一个端口过去一直没有流量，MAD 可能为零，微小变化也可能被放大。持续攻击还可能逐渐抬高参考值。两种情况都值得在回放时检查。

### 为什么有的研究效果明显，有的却差别不大

Corsini 等在提取出的网络流场景中比较序列模型与静态模型，两者在 CICIDS2017 上接近，在 CTU13 上序列模型占优 [1]。Luay 等给网络流补入细粒度时刻和到达间隔，发现时间规律明显的攻击获益更突出 [2]。两篇研究改变的东西不同，前者比较模型，后者研究额外时间特征。它们都使用流级分类任务，无法直接回答本课题的分钟级异常检测问题。

这给本科实验留下了一个具体问题。固定数据和报警规则后，保留近期偏离，究竟能减少哪些误报，又会增加哪些漏报？一分钟里有多少条流结束，与这些流在一分钟内如何排列，是两种不同的信息。本项目最多能从现有分钟统计回答前一种变化对判断有没有帮助。

### 数据版本和标签，可能比模型更早改变答案

UGR’16 的价值在于长时间背景和周期变化 [11]。[作者发布的分钟特征](https://github.com/josecamachop/UGR16_FeatureData)对应开题中的 134 维输入。Camacho 等比较了四种版本，还从高分的背景片段追查到遗漏的异常标注 [12]。复用这项工作的关键是保留原标签，展示“哪里不一致”。如果只有分钟统计，就把它记作待核查的误报，不能凭分数改标签。

CICIDS2017 的两项复查研究沿着流生成和标注过程定位了错误 [13–14]。后续项目检查的是 Liu 等团队发布的修订包。其 Attempted 覆盖的情况并不单一。把含这类记录的分钟全部排除，也会连带排除同一分钟内已有明确攻击的样本。

**项目里已经有一个可用于论文的数据例子。** 根据[已归档的七段审计](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-gate-readiness.md)，1,831 个测试分钟满足共同历史要求。按“明确攻击优先”统计有 410 个攻击分钟，按“含尝试即标未知”统计剩 266 个。差的 144 分钟是评价范围发生了变化，不能算作模型漏报。这些数量来自输入审计，最终可评分的分钟数还要另核。主数据与标签规则尚未确定，不能把开题的 134/268 维与[候选工程的 13/26 维](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/release-autoencoder.md)混写成同一实验。

### 让老师看清楚报警为什么变了

张晓青等让后续自编码器继续学习前一层难以还原的正常样本 [8]。Zhou 等按特征分组建模 [9]。本科阶段可以先借用两篇论文的分析办法。挑出误报集中的正常候选，检查哪些组的还原误差较大，暂缓多模型集成。再保留隔离森林 [10] 作简单参照，观察复杂模型多花的运行时间换来了什么。

Garg 等发现，把模型误差转成异常分数的方法也会影响表现 [7]。所以应分别记录当前组和历史组的重构误差。一个字段比最近高很多，模型也可能准确还原它。回放页可分两栏显示“最近变化最大的字段”和“模型还原最差的字段”。前者保留涨跌方向，后者表示评分贡献，两栏都只能提供排查线索。

### 检出一次和持续检出，要分开报告

安全机器学习和时序基准研究强调，输入必须在判断时可得，各方法也要有可比的评价条件 [15–16]。Kim 等发现，整段补判能把很弱的分数包装成很好的结果 [17]。Tatbul 等把命中与区间覆盖分开看 [18]。Puccetti 和 Ceccarelli 则追问第一次报警等了多久 [19]。类别比例变化还会影响报警中真异常的占比 [20]。

例如连续十个攻击分钟都可评价，模型只在第八分钟报警。按分钟是 1/10，按片段是命中一次，首次报警比片段起点晚 7 分钟。这是说明算法的假设例子。项目以记录的名义完成时刻聚合时，只能解释离线时间轴上的位置差，无法由此推算真实网络的响应延迟。

## 毕设可以直接用的实验和图表

**主对照只需要两种输入。** 第一种让小型自编码器只看当前分钟，第二种再加入此前连续 H 分钟算出的偏离。隔离森林给出参照。先固定一个历史长度，候选工程已有 H30 人工流程可供检查。额外的 H15 或参数量相近的当前模型留作补充。输入变宽会改变参数量和评分组成，缺少容量对照时，论文应把差异归于两套方案整体。

- **按时间准备数据。** 训练、验证、独立校准与测试分别积累历史。遇到缺口重新积累，先给当前分钟打分再更新参考。测试标签只供独立评价，不能拿来清洗历史。
- **按同一规则报警。** 各模型用共同校准分钟上自己的分数定报警线。若沿用第 99 百分位，候选审计的 148 个校准分钟只有极少数点决定尾部。测试误报率未必是 1%。比较时固定报警线，保留未能评分的原因。
- **按相同分钟核对。** 先列各自覆盖量，再在共同可评分且标签明确的分钟上算误报率、精确率、召回率和 F1，另记运行时间。分母为零时记为无法计算。若比较标签口径，冻结同一份预测再重算，不能从结果中挑口径。

### 最值得加的一张表

按每分钟两种模型是否报警计数。下表为待填模板，横向看“改对”和“改错”，不用再训练新模型。

| 同一批分钟 | 仅当前模型报 | 仅历史增强模型报 | 两者都报 | 两者都没报 |
|---|---|---|---|---|
| 正常候选 | 消除的误报 | 新增误报 | 共同误报 | 共同判对 |
| 明确攻击 | 新增漏报 | 补回的检出 | 共同检出 | 共同漏报 |

正常行第一格减第二格，是净减少的误报数。攻击行第二格减第一格，是净增加的检出数。若两个数一正一负，就把取舍写清楚。高完成流记录数的正常候选可再列一行。当前审计的一种口径下仅有 27 分钟，一次报警就相差约 3.7 个百分点，宜写“次数/总数”，且不能把记录数直接解释成带宽。

### 最值得画的一张图

选取预先规定的片段，例如按时间取首个消除误报的片段和首个新增漏报的片段。某类没有案例就如实说明。用同一条时间轴分三行画出代表字段与过去参考线、两种模型各自的分数与报警线、独立标签与实际报警。时间缺口和未知标签留出标记，不能连成正常段。整段未报警单列，起点缺失或中途无法评分的片段单列，不混入首次报警时间统计。

**工作量取舍。** 优先完成共同分钟表和回放图。如果有余力，检查长攻击开始与后半段的差别。完整 USAD、多自编码器集成、Transformer 和在线更新都可以放到展望。若历史增强没有净收益，报告两类错误的转移和运行代价，依然能回答研究问题。

## 20 篇论文逐篇对照

按研究问题选取，有直接网络证据，也保留少量跨领域方法参考。检索覆盖中英文期刊、会议原文、作者稿和配套资料，关键词包括 temporal NetFlow、sequential NIDS、CICIDS2017 Attempted、UGR’16 data quality、滑动窗口、分层自编码器、point adjustment 和 detection latency。优先选能落到数据处理、对照或回放的研究。下列“借用”均为本项目建议。部分依据摘要或特定章节，未逐篇复现。编号只在本综述内使用。

### 时间信息与检测方法

**[1] 为什么历史不一定有用**

Andrea Corsini, Shanchieh Jay Yang, Giovanni Apruzzese. [On the Evaluation of Sequential Machine Learning for Network Intrusion Detection](https://www.giovanniapruzzese.com/files/papers/ares21/ares21.pdf). ARES 2021. [DOI](https://doi.org/10.1145/3465481.3470065)　核对范围为原文摘要、序列构造。

用同一任务比较时序与静态网络。两者在 CICIDS2017 上接近，在 CTU13 上 LSTM 更好。 **借用建议**　只改输入，再看同一分钟的判断有没有改变。原文按攻击场景抽取流序列，本项目不能据测试标签抽窗口。

**[2] 哪些攻击可能更受益**

Majed Luay, Siamak Layeghy, Seyedeh Fa'ezeh Hosseini Noorbin et al.. [Time Matters: Temporal NetFlow Features for ML-Based Network Intrusion Detection](https://ieeexplore.ieee.org/document/11498288/). IEEE Access 14, 66899–66913 (2026). [DOI](https://doi.org/10.1109/ACCESS.2026.3688204)　核对范围为IEEE 摘要与 DBLP 书目。

NF3 增加细粒度时间和到达间隔统计，时间规律突出的攻击类别获益较明显。 **借用建议**　按攻击类型列出新增检出与新增漏报。分钟计数无法还原包间隔，论文分类增幅不能套用。

**[3] 历史参考线怎么讲**

梁昇, 肖宗水, 许艳美. [基于统计的网络流量异常检测模型](https://www.ecice06.com/CN/Y2005/V31/I24/133). 计算机工程 31(24), 133–135 (2005).　核对范围为期刊摘要。

从可观测的流量建立正常基线，利用滑动窗口更新参考，并以假设检验判断异常。 **借用建议**　回放时叠加近期参考线，方便看出突变。本文不能替项目选定窗口长度。

**[4] 怎样表示偏离**

Jordan Hochenbaum, Owen S. Vallis, Arun Kejariwal. [Automatic Anomaly Detection in the Cloud Via Statistical Learning](https://arxiv.org/abs/1704.07706). arXiv:1704.07706，预印本 (2017).　核对范围为作者稿第 3 页、摘要。

云监控序列先处理趋势与季节变化，再用中位数和绝对中位差（MAD）抵抗极端值。 **借用建议**　借用稳健参照，检查长期不变的字段及 MAD 为零的情况。短窗做法是项目改写，不移植整段分解。

**[5] 为什么用自编码器**

Yisroel Mirsky, Tomer Doitshman, Yuval Elovici et al.. [Kitsune: An Ensemble of Autoencoders for Online Network Intrusion Detection](https://www.ndss-symposium.org/wp-content/uploads/2018/02/ndss2018_03A-3_Mirsky_paper.pdf). NDSS 2018. [DOI](https://doi.org/10.14722/ndss.2018.23204)　核对范围为原文特征提取与检测流程。

从包流更新多时间尺度的统计量，再让一组自编码器给出异常分数。 **借用建议**　沿用统计特征到重构评分的思路。使用已有分钟数据和小型模型，不承诺在线吞吐量。

**[6] 整段输入还是压缩历史**

Julien Audibert, Pietro Michiardi, Frédéric Guyard et al.. [USAD: UnSupervised Anomaly Detection on Multivariate Time Series](https://www.eurecom.fr/publication/6271/download/data-publi-6271_1.pdf). KDD 2020, 3395–3404. [DOI](https://doi.org/10.1145/3394486.3403392)　核对范围为原文式（1）、图 1。

把截至当前的连续观测组成一个窗口，用共享编码器和两个解码器学习重构。 **借用建议**　借窗口终点对齐分数。项目用前 H 分钟生成参考，另保留当前值，完整双解码器仅作可选对照。

**[7] 怎么分清模型和评分的影响**

Astha Garg, Wenyu Zhang, Jules Samaran et al.. [An Evaluation of Anomaly Detection and Diagnosis in Multivariate Time Series](https://pubmed.ncbi.nlm.nih.gov/34464278/). IEEE TNNLS 33(6), 2508–2517 (2022). [DOI](https://doi.org/10.1109/TNNLS.2021.3105827)　核对范围为期刊摘要、作者稿摘要。

在信息物理系统数据上交叉比较十种模型和四种评分方式，发现评分方式对结果影响很大。 **借用建议**　同轮先固定打分与校准规则，分开保存当前和历史两组误差。动态评分只能另做实验。

**[8] 正常数据也可能难还原**

张晓青, 谷勇浩, 田甜. [基于分层自编码器的异常网络流量检测](https://www.zte.com.cn/content/dam/zte-site/res-www-zte-com-cn/mediares/magazine/publication/com_cn/article/202405/12.pdf). 中兴通讯技术 30(5), 81–86 (2024). [DOI](https://doi.org/10.12142/ZTETJ.202405012)　核对范围为原文第 81 页及方法介绍。

后续自编码器重点学习前一层还原不好的样本，关注正常流量内部的差别。 **借用建议**　先看误报是否集中在某类正常候选上。不要把测试误报拿回去训练新一层。

**[9] 如何解释高分字段**

Yang Zhou, Haoyang Zeng, Zhourong Zheng et al.. [Network traffic anomaly detection model based on feature grouping and multi-autoencoders integration](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/ell2.70103). Electronics Letters 60, e70103 (2024). [DOI](https://doi.org/10.1049/ell2.70103)　核对范围为期刊摘要与方法简介。

将不同特征分组，分别学习正常流量的组内关系，再集成多个模型。 **借用建议**　先按字段用途展示各组平均误差，避免字段多的组仅凭数量排在前面。暂不训练多个子模型。

**[10] 简单方法够不够用**

Fei Tony Liu, Kai Ming Ting, Zhi-Hua Zhou. [Isolation Forest](https://cs.nju.edu.cn/zhouzh/zhouzh.files/publication/icdm08b.pdf). IEEE ICDM 2008. [DOI](https://doi.org/10.1109/ICDM.2008.17)　核对范围为原文摘要与隔离原理。

用随机划分隔离样本，较容易被单独分出来的点更可疑。 **借用建议**　保留只看当前的隔离森林作简单参照。与自编码器分别校准，分数大小不能横比。

### 数据来源与实验可信度

**[11] 长周期和短期历史**

Gabriel Maciá-Fernández, José Camacho, Roberto Magán-Carrión et al.. [UGR’16: A New Dataset for the Evaluation of Cyclostationarity-Based Network IDSs](https://www.sciencedirect.com/science/article/pii/S0167404817302353). Computers & Security 73, 411–424 (2018). [DOI](https://doi.org/10.1016/j.cose.2017.11.004)　核对范围为出版页、作者数据说明。

长时间采集的运营商背景与注入攻击可用于研究网络流量的周期性。 **借用建议**　介绍开题数据为什么适合讨论时间变化。周期性背景与最近半小时的变化是两个问题。

**[12] 高分但标签正常怎么办**

José Camacho, Rafael A. Rodríguez-Gómez. [Data Quality Tools to Enhance a Network Anomaly Detection Benchmark](https://www.mdpi.com/2306-5729/10/3/33). Data 10(3), 33 (2025). [DOI](https://doi.org/10.3390/data10030033)　核对范围为原文 §2.3、§3.4、图 11–13。

比较四种 UGR’16 版本，并回查异常分数高的背景片段，在原始流中发现遗漏标注。 **借用建议**　保留标签与预测的分歧，列出变化字段。仅凭分钟统计无法证明错标，不能自行改答案。

**[13] 公开数据为什么还要检查**

Gints Engelen, Vera Rimmer, Wouter Joosen. [Troubleshooting an Intrusion Detection Dataset: The CICIDS2017 Case Study](https://lirias.kuleuven.be/retrieve/2a74aeb2-61cf-452e-ba5b-8ddaf88f0ed8). IEEE Security and Privacy Workshops 2021, 7–12. [DOI](https://doi.org/10.1109/SPW53761.2021.00009)　核对范围为原文及作者工具说明。

按攻击生成、流构造、特征提取与标签的顺序排查 CICIDS2017 的问题。 **借用建议**　在数据章节列文件版本、时间单位和流何时计入一分钟。不能把所有修订版合称一个版本。

**[14] 怎样处理攻击尝试**

Lisa Liu, Gints Engelen, Timothy Lynar et al.. [Error Prevalence in NIDS Datasets: A Case Study on CIC-IDS-2017 and CSE-CIC-IDS-2018](https://intrusion-detection.distrinet-research.be/CNS2022/index.html). IEEE CNS 2022. [DOI](https://doi.org/10.1109/CNS56114.2022.9947235)　核对范围为论文摘要、作者 CIC-IDS 2017 逐类说明。

两套数据的构造与标注存在多种问题。修订说明按类别解释了不同原因的 Attempted 记录。 **借用建议**　另列含尝试的混合分钟。先写清哪些进入评价，再使用同一批预测核对其他口径。分钟政策由本项目定义。

**[15] 如何避免提前看到答案**

Daniel Arp, Erwin Quiring, Feargus Pendlebury et al.. [Dos and Don'ts of Machine Learning in Computer Security](https://www.usenix.org/conference/usenixsecurity22/presentation/arp). USENIX Security 2022.　核对范围为原文 §2.2 P3、会议页。

梳理安全机器学习的常见偏差，指出使用实际判断时不可获得的信息会误导评价。 **借用建议**　做一次时间检查。只用训练段拟合预处理，测试时不能根据标签删除历史分钟。

**[16] 怎么让对照公平**

Qinghua Liu, John Paparrizos. [The Elephant in the Room: Towards A Reliable Time-Series Anomaly Detection Benchmark](https://papers.neurips.cc/paper_files/paper/2024/hash/c3f3c690b7a99fba16d0efd35cb83b2c-Abstract-Datasets_and_Benchmarks_Track.html). NeurIPS 2024 Datasets and Benchmarks. [DOI](https://doi.org/10.52202/079017-3437)　核对范围为会议页及原文摘要。

TSB-AD 将数据质量、指标可靠性与统一实验设置放在一起研究。 **借用建议**　每行结果都附可用分钟数和排除条件。保留统一设置即可，无需照搬整个平台。

### 漏报、片段和报警时间

**[17] 防止虚高的 F1**

Siwon Kim, Kukjin Choi, Hyun-Soo Choi et al.. [Towards a Rigorous Evaluation of Time-Series Anomaly Detection](https://arxiv.org/abs/2109.05257). AAAI 36(7), 7194–7201 (2022). [DOI](https://doi.org/10.1609/aaai.v36i7.20680)　核对范围为作者稿摘要。

理论和实验表明，一次命中就把整段改判为命中的做法，甚至可能让随机分数取得很高成绩。 **借用建议**　保留原始逐分钟报警。片段是否报过另列，不能把其余分钟补成命中。

**[18] 如何看持续攻击**

Nesime Tatbul, Tae Jun Lee, Stan Zdonik et al.. [Precision and Recall for Time Series](https://papers.nips.cc/paper_files/paper/2018/file/8f468c873a32bb0619eaeb2050ba45d1-Paper.pdf). NeurIPS 2018.　核对范围为原文区间召回定义。

区分异常段是否被碰到、覆盖了多少、命中发生在什么位置。 **借用建议**　回放上列出每段可评价分钟数与命中数。简化统计不能称为复现原文的区间指标。

**[19] 报警来得早还是晚**

Tommaso Puccetti, Andrea Ceccarelli. [On Detection Latencies of Network Intrusion Detectors – Discussion and Application](https://link.springer.com/article/10.1007/s10664-025-10766-3). Empirical Software Engineering 31, 23 (2026). [DOI](https://doi.org/10.1007/s10664-025-10766-3)　核对范围为出版摘要、首次检出定义及表 9 讨论。

区分是否检测到和何时检测到，讨论流结束后才能获得完整特征带来的等待。 **借用建议**　连续、完整可评的攻击段再算首次报警相距几分钟。未报单列，源记录的名义完成时刻不能代表真实接收时刻。

**[20] 报警中有多少是真的**

Takaya Saito, Marc Rehmsmeier. [The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0118432). PLOS ONE 10(3), e0118432 (2015). [DOI](https://doi.org/10.1371/journal.pone.0118432)　核对范围为期刊原文与摘要。

类别不平衡时，精确率能直接反映报警中有多少属于正类，PR 图提供与 ROC 不同的信息。 **借用建议**　报告精确率、召回率及攻击占比，保留误报率。改变正类定义后，不能直接比较两个精确率。
