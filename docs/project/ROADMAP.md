# 滚动项目路线图

## 2026-12-28 公开展示与验收入口

本页汇总 [12 月 21 日工程快照](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c)，适用于从默认分支查看项目。工程版本以提交 [df11af0](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/df11af00e3abb5a3ff3fa2d385987e8eae21755c) 为准。下文 10 月的日程与选型保留为历史。原 UGR16v3 方案仍有阻塞，当前复核 CICIDS2017 修订记录的候选表示，主数据选择待确认。

| 要核验的内容 | 已有证据 | 限制 |
|---|---|---|
| 需求与方案 | [报告 V0.40](../reports/开题报告-V0.40-公开文本.md)与[方案差异](DECISIONS.md) | 报告中的参数属于开题设计 |
| 数据审计 S2-C4 | [审计记录](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/project/DATA-GATE-2026-10-21.md) · [复跑步骤](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/data-gate-review.md) · [分段与失败记录](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-gate-readiness.md) | 按[工程状态清单](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/project/status.json)仅 C4 满足，C1 至 C3 待确认 |
| 检测核心及历史输入 | [核心](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/core) · [候选人工演示](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/candidate-demo.md) · [同分钟对照](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-fixed-roster.md) | 人工数据与手工分数不能支持真实效果或方法排名 |
| 后端与任务状态 | [后端](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/backend) · [接口契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/design/contracts-v1.md) · [导出校验](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/export-byte-consistency.md) | 验收时分别记录模拟执行与挂接核心的服务 |
| 前端与综合测试 | [前端](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/frontend) · [合成运行指南](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/quickstart.md) · [联调记录](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/project/W0-SYNTHETIC-INTEGRATION-2026-10-21.md) · [集成测试](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c/tests/integration) | 合成命令行、接口和页面可对照。真实联调、目标环境验收待开展 |

## 近期两周与后续依赖

复核窗口为 2026-12-28 至 2027-01-10，任务优先级均为 P0。窗口用于复核进展，各任务截止日期待确定。

| 任务 | 依赖和交付 | 验收方式与现状 |
|---|---|---|
| C-I5 | 依据[准入复核](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-gate-readiness.md)登记试点协议 | 分别列出历史不足、未评分和标签排除，固定七段边界与校准规则。待决定 |
| QA-01 | 对照[12 月 28 日复核](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/6c539b10e3790a68f8be3147eba3615614c4a499/docs/research/2026-12-28-defense-trace.md)与[工程 CI](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/50721389141/job/156514235700)，登记环境和人工包差异 | 同版本复现首个失败并复查全套集成结果。Windows 56 项定向通过，Ubuntu 24 项失败，仍待解决 |
| ENG-G26 | 对照[分方向输入](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-directional-inputs.md)更新接口差异表 | 检查方向定义和版本适用条件，列出 H15 和容量对照接口缺口。待复核 |
| C-I7 | 依赖 C-I5、输入核查和明确授权，分项登记试点、正式采用、迁移决定 | 各项独立附证据。真实拟合、校准、评分及比较均为 NOT_RUN |

未来一至两个月优先核对审计和最小基线的进入条件。若准入仍阻塞，保留原因和负结果。准入通过并获准后再复核模型重载、评分一致性和资源记录。随后依次推进历史方法、对比消融、真实联调、论文与归档。最终答辩日期待确定。

## 历史规划 · 2026 年 10 月

用途：长期研究与工程的任务、依赖和验收入口。版本v1.2；修订2026-10-13；状态草稿，待审阅。范围：P0时间感知检测、统一实验与单机展示；P1漂移/在线更新、P2大模型应用仍为扩展。依据：报告V0.21、既有设计/实验基线及本轮维护要求。

项目预计持续半年以上，路线延伸至交付后的维护。时间窗口表示滚动细化粒度，不是固定工期承诺。最新通知明确任务期为2026-10-15至2027-05-31；每周投入和预算待确定，旧W1—W24仅是相对顺序。已知开题送审节点为2026-10-15前，开题答辩为2026-10-17；最终答辩日期待确定。

当前事实：报告V0.21、答辩文本/讲稿V0.6已有草稿；旧内部需求基线记录保留，最新提案未完成对齐和评审。文献资料已整理，个人精读证据未登记，LITERATURE_READY未通过。数据、训练、实验、原型均NOT_RUN。[首页](../../README.md)与[状态源](status.json)共用验收清单，不能凭文件数量升级阶段。

## 近期两周：2026-10-11至2026-10-25滚动窗口

P0为本阶段必需，P1为后续支持。“完成”只指该任务交付，各研究Gate另按全部验收项核对。本人或评审者需提供的记录保持待提供。

| 编号/优先级 | 任务与依赖 | 交付文件或入口 | 完成条件与验证方式 | 当前状态/节点 |
|---|---|---|---|---|
| MNT-01/P0 | 长期路线与真实进度；现有材料核查 | 本文件、[状态源](status.json)、[维护日志](MAINTENANCE_LOG.md)、[工具](../../tools/README.md) | 状态/证据/首页一致；工具契约、隐私检查与Desktop远端同步可核对 | 本地验收通过；提交前远端待核对 |
| REV-01/P0 | 登记实际送审及反馈；无开发依赖 | [决策与差异](DECISIONS.md)、[报告入口](../README.md) | 用户提供实际发送/反馈；公开摘要逐条注明采纳及影响 | 待登记；送审2026-10-15前 |
| DEF-01/P0 | 理解、计时与开题准备；当前报告/PPT | [讲稿V0.6](../reports/开题答辩讲稿-V0.6.md)与后续排练记录 | 本人解释输入→因果历史→评分→校准→评价；实际时长、现场兼容与问题有记录 | 材料已更新；实际排练待登记；2026-10-17 08:20前到场并完成拷贝 |
| REQ-01/P0 | 旧SRS/HLD/RTM与新提案对齐；冻结依赖REV-01 | [差异表](DECISIONS.md)，后续docs/requirements当前需求/追踪 | 17FR/8NFR逐项保留、替代、延期有理由；RQ、接口、实验、测试同步；确认后才称基线 | 已登记差异；对齐未完成；截止待确定 |
| LIT-01/P0 | 本人精读证据；已有调研资料 | [研究入口](../README.md)，后续精读与方法证据记录 | 原文来源、设计理由、相近方法差异和限制可独立解释；助手核验不替代本人阅读 | 待开始；截止待确定 |
| DATA-01/P0 | 审计计划；REQ-01候选边界；执行另需授权 | [data](../../data/README.md)，后续data/AUDIT_PLAN.md | 来源/许可、Schema、校验、标签、时间、划分、正常样本及失败条件可验收 | 待开始；不下载；截止待确定 |
| RES-01/P1 | 投入与复现约束；无训练依赖 | [风险记录](RISKS.md)，后续docs/guides环境说明 | 每周投入、资源与展示环境有实际记录；历史设备规格不当运行证明 | 待确定 |

下一次会话优先REV-01→REQ-01→DATA-01，同时处理开题排练。没有反馈时可细化检查清单，不能代替关键确认；维护授权不自动启动数据获取、训练或业务实现。

## 中期一至两个月：2026-10-26至2026-12-11关注窗口

这些是主要依赖与里程碑候选，不承诺窗口内完成。确认投入和数据可用性后再拆成两周任务。

| 编号/优先级 | 目标与依赖 | 交付位置 | 完成条件/验证 | 当前状态与下一步 |
|---|---|---|---|---|
| DESIGN-01/P0 | 当前需求/概要/接口；REQ-01、REV-01、LIT-01 | docs/requirements、docs/design（有实际材料时建立）；[旧HLD](../baseline/03-系统概要设计/03-系统概要设计-HLD-V0.2.md)保留 | 输入输出、共享核心、错误/产物契约与确认记录一致 | 待开始；先处理差异 |
| DATA-02/P0 | Data Gate；DATA-01、范围确认、阶段授权 | data脚本/审计报告、configs数据配置 | S2-C1—C4满足；实际审计与泄漏报告可复跑 | NOT_RUN；版本/可用性待验证 |
| BASE-01/P0 | 最小基线；DATA-02、DESIGN-01、实现授权 | src/core、configs、tests/core、experiments、docs/guides运行说明 | S3-C1—C4满足；保存/重载/评分一致与资源实测 | NOT_RUN；不创建空模块 |
| EXP-01/P0 | 统一评价协议；DATA-02/LIT-01；最小实现由BASE-01支撑 | experiments/PROTOCOL.md、运行索引 | 训练/验证/校准/测试、指标、种子、失败/资源记录明确；测试不调参 | NOT_RUN；依数据证据修订候选比例 |
| TEMP-01/P0 | 时间方法；BASE-01、EXP-01、方法授权 | src/core、tests/core、experiments窗口与边界记录 | S4-C1—C4满足；先评分后更新，缺测/污染可复核 | NOT_RUN；依基线安排 |

## 远期：半年以上的滚动研究与交付

条件满足时才拆成近期任务。文档与测试设计允许交叉。各节点截止待确定，不按时间流逝判断完成。S编号是首页阶段；旧PHASE/Gate编号在历史材料中继续保留。

| 阶段/任务/优先级 | 目标与依赖 | 交付文件与当前入口 | 完成条件/验证方式 | 状态/风险与下一步 |
|---|---|---|---|---|
| S0 REQ-01/P0 | 需求与RQ；评审当前范围 | [报告](../reports/开题报告-V0.21-公开文本.md)、[旧RTM](../baseline/02-需求分析/D02A-需求追踪矩阵-V0.2.md) | S0-C1—C3；确认及逐项追踪 | 进行中；R-01/02；登记反馈 |
| S1 LIT-01/P0 | 文献与方法；资料/个人精读 | [研究入口](../README.md)、后续证据记录 | S1-C1—C3；来源、阅读、解释分开登记 | 进行中；R-03；精读/对照 |
| S2 DATA-02/P0 | 数据审计；DATA-01及授权 | [data](../../data/README.md) | S2-C1—C4；审计与复跑 | NOT_RUN；R-04；计划/许可 |
| S3 BASE-01/P0 | 最小闭环；DATA-02/DESIGN-01 | [src](../../src/README.md)、configs/tests/运行指南 | S3-C1—C4；重载、标签与资源检查 | NOT_RUN；R-05；获准后实现 |
| S4 TEMP-01/P0 | 时间方法；BASE-01/EXP-01 | [src](../../src/README.md)、实验记录 | S4-C1—C4；手算边界与因果测试 | NOT_RUN；R-06；窗口/断点 |
| S5 EVAL-01/P0 | 对比消融；TEMP-01/EXP-01；USAD适配范围待确认 | [experiments](../../experiments/README.md)、分数摘要/校验索引 | S5-C1—C4；同协议、复算、负结果/不确定性 | NOT_RUN；R-06；不先写性能优势 |
| S6 DEMO-01/P0 | 原型；BASE-01产物契约；页面需授权 | [src](../../src/README.md)、docs/design接口、docs/guides演示 | S6-C1—C4；任务、回放、页面/CLI一致 | NOT_RUN；R-05；核心契约 |
| S7 QA-01/P0 | 综合测试/复现；BASE-01/TEMP-01/DEMO-01/EVAL-01 | [tests](../../tests/README.md)、缺陷、docs/guides/REPRODUCIBILITY.md | S7-C1—C3；恢复环境、故障与风险契约 | NOT_RUN；R-07；依实现细化 |
| S8 FINAL-01/P0 | 论文/最终答辩；EVAL-01/QA-01 | docs/reports正式稿、docs/figures源/图号、演练 | S8-C1—C3；结论证据、版式/脱敏、实际演练 | 待开始；R-08；开题不计论文完成 |
| S9 ARCH-01/P0 | 归档/维护；FINAL-01 | docs/guides复现、版本清单、公开产物索引/发布说明 | S9-C1—C3；文档/程序/实验版本分开，实际复现 | 待开始；R-07/08；交付后复核 |

不创建未获准的业务骨架；进入实现先定义数据到评分闭环，再分离core/backend/frontend。候选技术不写成已采用依赖；接口或Schema改变须登记兼容性和迁移，测试围绕实际风险。

## 状态、范围与维护节奏

- 阶段：COMPLETED、IN_PROGRESS、NOT_STARTED、BLOCKED、NOT_RUN；运行失败FAILED。文档：草稿、待审阅、已确认基线、已被替代；确认须有记录，两套状态不互相替代。
- [状态源](status.json)保存验收及证据，首页展示摘要。分母v1：S0/S1各3项，S2—S6各4项，S7—S9各3项；这是阶段清单，不是旧25项FR/NFR完成率。增删项先登记原因及旧/新分母，不合并总体百分比。
- 2026-10-11范围修订：七阶段细分为十个展示阶段，单列文献、综合测试、归档；补齐任务粒度，未改变研究或授权。原规划由Git已有提交93201ca保存；历史六阶段和PHASE保留于baseline。
- 每次：上下文→Desktop Fetch→任务/依赖/授权→修改→状态/首页/日志→检查→Desktop Commit/Push→远端/CI核对；阶段未推进也更新摘要。
- 每周首次相关工作复核两周任务、证据、阻塞与文档一致性；每月首次或阶段末复核范围、数据/实验复现、链接/分区、技术债与远期依赖。首次复核2026-10-11，见[日志](MAINTENANCE_LOG.md)。仅在相关会话触发，不建立无人值守任务。
- 重要交付：分别标识文档/程序/实验版本；实际恢复环境并运行关键流程，登记成功或失败；核对图形源、引用、私有原稿边界与演示恢复。未满足验收不得称完成。

相关：[风险](RISKS.md) · [方案差异及决策](DECISIONS.md) · [仓库分区](REPOSITORY_LAYOUT.md) · [维护规范](../../CONTRIBUTING.md)。


## 2026-10-13 通知与答辩计划更新

依据用户提供的组内通知：任务从2026-10-15至2027-05-31。V0.6按10—11月数据文献、12—1月模型、2—3月对照实验、4月系统联调、5月论文交付展示工作量；这些为拟定安排，仍受研究Gate约束。最终答辩具体日期未提供。

开题报告V0.21本轮未改，其旧相对周次计划与当前明确任务期的对应需下次报告修订处理；不把PPT日程更新当作报告已同步。

## 2026-10-13 报告日程已对齐

V0.22采用2026-10-15至2027-05-31任务期及五阶段日历范围。保留图中的24个有效工作周作为工作量分配，明确其不等同连续日历周。旧报告待更新差异在本轮解决；实际每周投入仍待确定。
