# 时间感知网络流量异常检测

**本科毕业设计 · 面向动态网络环境的时间感知流量异常检测方法研究**

网络流量突然升高时，怎样区分正常的业务高峰和攻击？本项目把流记录按分钟聚合，比较只看当前分钟与同时参考近期历史的检测方法，关注误报、攻击召回和计算开销。

[![文档与发布检查](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/workflows/repository-check.yml/badge.svg?branch=main)](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/workflows/repository-check.yml)　[工程源码 · df11af0](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c)　[运行指南](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/quickstart.md)　[开题报告 V0.40](docs/reports/开题报告-V0.40-公开文本.md)　[20 篇文献与实验建议](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/41785d37ca97e99c581163d801507c2981e14e98/docs/research/2026-12-28-temporal-traffic-review.md)　[查看验收进度](#项目当前进度)

**已能演示**　合成流量从提交任务到网页回放、结果导出已经联调。**研究进度**　真实数据准入仍有阻塞，尚无真实模型效果结论。此页在 `main` 汇总公开材料，运行代码请使用上方固定版本。

![四分钟人工回放，预热后分数依次为 1.00、1.50、0.25，只有 00:02 报警，事后判为误报](docs/figures/minute-replay.svg)

图中数值来自[前端共用的四分钟手工样例](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/tests/fixtures/contracts-v1.json)。分数必须**严格大于**阈值才报警。00:01 与阈值相等，错过了标为攻击的分钟。00:02 有 30 条流记录，分数达到 1.50，却是正常分钟。标签只在事后评价时使用。

## 项目验收速览

| 验收对象 | 复核结果 | 证据 |
|---|---|---|
| 前端与后端 | 已有合成任务、网页回放和导出联调记录 | [按任务编号核对](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/project/W0-SYNTHETIC-INTEGRATION-2026-10-21.md) |
| Windows 离线演示 | 5 个文件共 56 项定向检查通过，4 页与存档一致 | [12 月 28 日复核](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/6c539b10e3790a68f8be3147eba3615614c4a499/docs/research/2026-12-28-defense-trace.md) |
| Ubuntu 工程快照 | **合成集成检查有 24 项失败**，跨平台复现待解决 | [失败日志](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/50721389141/job/156514235700) |
| 真实数据研究 | 数据审计阻塞，训练、评分与正式比较未运行 | [分钟筛选与限制](#数据审计到了哪一步) |

## 从页面到检测核心

```mermaid
flowchart LR
  A["流量观测台<br/>Vue 3 · ECharts"] -->|提交任务| B["FastAPI<br/>登记任务编号"]
  B --> C["SQLite<br/>排队与状态"]
  C --> D["后台工作线程"]
  D --> E["Python 检测核心<br/>按分钟评分"]
  E --> F["Parquet 分数<br/>JSON 评价与配置"]
  F -->|校验后读取| B
  B -->|按编号回放| A
  classDef ui fill:#D9E8FB,stroke:#527A9B,color:#202329
  classDef api fill:#E2D5E7,stroke:#877293,color:#202329
  classDef core fill:#F3FEF6,stroke:#528373,color:#202329
  class A ui
  class B,C,D api
  class E,F core
```

| 在观测台操作 | 后端如何响应 | 验收时看什么 |
|---|---|---|
| [数据查看](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/frontend/src/views/DataView.vue) | `GET /api/v1/datasets` 列出已登记数据 | 时间范围、字段数、合成数据标识 |
| [检测任务](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/frontend/src/views/TasksView.vue) | `POST /api/v1/runs` 返回任务编号，按编号查询状态 | 排队、执行、成功或失败。重提失败任务会生成新编号 |
| [异常分析](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/frontend/src/views/AnalysisView.vue) | 查询分钟序列、报警和字段详情 | 预热保留空值，点击报警可查当分钟特征 |
| [实验对比](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/frontend/src/views/ComparisonView.vue) | 按任务读取完整评价，提供导出接口 | 缩小回放范围不改变整次任务的评价分母 |

<details>
<summary><strong>本地验收 ①　打开四分钟页面，复查一次误报</strong></summary>

下载并解压[工程快照](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/archive/df11af00e3abb5a3ff3fa2d385987e8eae21755c.zip)，进入含 `src` 的根目录。使用 Node.js 24.18.x，在默认 mock 模式下执行以下命令。

```powershell
npm --prefix src/frontend ci
npm --prefix src/frontend run dev
```

打开 `http://127.0.0.1:5173/`，进入“异常分析”，点“载入统一合成样例”。对照上图查看 00:02，再切换“标签缺失”，检查评价缺失时的提示。这个入口直接读取样例，无需后端或真实数据。

</details>

<details>
<summary><strong>本地验收 ②　沿同一个任务编号核对接口、回放和导出</strong></summary>

按[完整联调指南](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/quickstart.md)准备 Python 3.14 与合成工作区，启动挂接核心的服务及 HTTP 模式网页。核对数据集 `synthetic-w1`。以下是独立的[接口契约样例](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/design/contracts-v1.md)，使用手工样例登记号 `synthetic-v1`。

```http
POST /api/v1/runs HTTP/1.1
Content-Type: application/json

{"dataset_id":"synthetic-v1","split_id":"split-v1","method":"iforest","config_id":"smoke-v1"}
```

样例返回 HTTP 202 和 `{"run_id":"synthetic-run","status":"queued"}`。实际联调使用服务返回的编号，经 `GET /api/v1/runs/{run_id}` 查询到成功后，对照 `/series`、`/evaluation` 与导出文件。任务失败时保留原因，不能当作无报警。

[合成联调记录](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/project/W0-SYNTHETIC-INTEGRATION-2026-10-21.md)中有一次 40 分钟测试，3 分钟预热、37 分钟有效。报警数为零，却漏掉了连续 5 个攻击分钟。可在回放中复核 UTC 02:15 至 02:20（右端不含）的漏报片段。

</details>

<details>
<summary><strong>方法验收 ③　对照有无历史输入，并检查标签口径</strong></summary>

[检测核心](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src/core)由命令行与服务共享。训练、验证、阈值校准、测试按时间分开。历史方法先用过去的观测计算当前偏离并评分，再更新窗口。测试集不参与选窗或调参。

[候选演示](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/candidate-demo.md)用 13 维当前输入或 26 维增强输入查看孤立森林、当前自编码器和两种历史窗口。它与前面的 134/268 维合成联调使用不同的数据格式。

[离线复核页](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/data-gate-review.md)提供另一组手工预测。第 143 号分钟的孤立森林分数为 7，超过阈值 5.92。保持报警不变，分别把有争议的记录计为未知、正常或攻击，评价变成不计入、误报或命中。[查看三组预测的逐项计算](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-fixed-roster.md)。

</details>

<!-- PROJECT-PROGRESS:START -->
## 项目当前进度

最近更新：**2026-12-28**。当前阶段：**数据审计**。本轮主题为汇总前后端合成联调、分钟回放与数据准入证据。

```mermaid
flowchart TB
  subgraph G0["范围与基础"]
    direction LR
    S0["需求与研究问题<br/>进行中"]:::active
    S1["文献与方案<br/>进行中"]:::active
    S2["数据审计<br/>阻塞"]:::blocked
    S3["最小基线<br/>未运行 NOT_RUN"]:::notrun
    S0 --> S1 --> S2 --> S3
  end
  subgraph G1["方法与展示"]
    direction LR
    S4["时间感知方法<br/>未运行 NOT_RUN"]:::notrun
    S5["对比与消融<br/>未运行 NOT_RUN"]:::notrun
    S6["展示原型<br/>未运行 NOT_RUN"]:::notrun
    S4 --> S5 --> S6
  end
  subgraph G2["验收与交付"]
    direction LR
    S7["综合测试<br/>未运行 NOT_RUN"]:::notrun
    S8["论文与答辩<br/>待开始"]:::planned
    S9["归档与维护<br/>待开始"]:::planned
    S7 --> S8 --> S9
  end
  G0 --> G1 --> G2
  classDef done fill:#d8efdf,stroke:#555,color:#111
  classDef active fill:#dceafb,stroke:#555,color:#111
  classDef planned fill:#eeeeee,stroke:#555,color:#111
  classDef blocked fill:#ffe1d6,stroke:#555,color:#111
  classDef notrun fill:#f2e7fa,stroke:#555,color:#111
```

图表按正式研究和交付条件计数。工程演示可以提前联调，真实数据验收单独记录。

| 阶段 | 状态 | 已完成/总验收项 | 证据入口 | 下一步 |
|---|---|---|---|---|
| 需求与研究问题 | 进行中 | 1/3 | [核对依据](<docs/project/ROADMAP.md>) | 确认主数据与表示方案 |
| 文献与方案 | 进行中 | 1/3 | [核对依据](<docs/README.md>) | 核对相近方法和研究差异 |
| 数据审计 | 阻塞 | 1/4 | [核对依据](<docs/project/ROADMAP.md>) | 确定标签政策与试点范围 |
| 最小基线 | 未运行 NOT_RUN | 0/4 | [核对依据](<docs/project/ROADMAP.md>) | 准入通过后验证真实基线 |
| 时间感知方法 | 未运行 NOT_RUN | 0/4 | [核对依据](<docs/project/ROADMAP.md>) | 复核历史窗口与断点 |
| 对比与消融 | 未运行 NOT_RUN | 0/4 | [核对依据](<docs/project/ROADMAP.md>) | 统一时间划分和评价口径 |
| 展示原型 | 未运行 NOT_RUN | 0/4 | [核对依据](<docs/project/ROADMAP.md>) | 合成已联调，待真实输入验收 |
| 综合测试 | 未运行 NOT_RUN | 0/3 | [核对依据](<docs/project/ROADMAP.md>) | 复核目标环境与恢复流程 |
| 论文与答辩 | 待开始 | 0/3 | [核对依据](<docs/README.md>) | 依据实验记录撰写论文 |
| 归档与维护 | 待开始 | 0/3 | [核对依据](<docs/project/ROADMAP.md>) | 核对版本、清单与复现步骤 |

计数口径：按阶段清单 v1 统计正式验收项，合成联调单列，分母未变。各项条件与证据见[状态源](docs/project/status.json)；各阶段独立统计。

**本次完成事项**

- 按已发布的工程版本补充四分钟回放图和任务接口示例。
- 对照 12 月 21 日审计记录，补记可复跑的审计项，数据准入仍阻塞。
- 将页面演示、联调和研究评价分开，保留开题材料及历史版本。

**当前阻塞或待验证事项**

- 尝试性攻击的标签规则、试点范围和校准条件尚未确定。
- Ubuntu 合成集成检查仍有失败。Windows 定向检查范围有限，不能代替跨平台复现。

**接下来最重要的三项任务**

1. [C-I5](<docs/project/ROADMAP.md>)：确定标签口径、试点分钟和七段时间边界。
2. [QA-01](<docs/project/ROADMAP.md>)：对比 Windows 与 Ubuntu 的人工包及首个失败用例，复核相同版本。
3. [C-I7](<docs/project/ROADMAP.md>)：待研究范围获准后，分项验证有限试点和主数据采用条件。

**最新成果入口**

- [工程快照、运行指南与审计证据](<docs/project/ROADMAP.md>)
- [开题报告V0.40公开文本（15页、完整10图）](<docs/reports/开题报告-V0.40-公开文本.md>)
- [答辩V0.24与讲稿、答疑（16页主讲）](<docs/reports/开题答辩-V0.24-公开文本.md>)

本次提交前 CI 待远端检查，最新运行结果见页首徽章。
<!-- PROJECT-PROGRESS:END -->

## 数据审计到了哪一步

下图按[五日发布记录审计](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/research/2026-12-21-gate-readiness.md)中的四个测试区段汇总。每一步只计算剩余分钟数。

```mermaid
flowchart LR
  A["测试范围<br/>1,959 分钟"] -->|"6 分钟无效"| B["输入有效<br/>1,953 分钟"]
  B -->|"62 分钟历史不足"| C["具备 15 分钟历史<br/>1,891 分钟"]
  C -->|"再排除 60 分钟"| D["同时具备两种历史<br/>1,831 分钟"]
  classDef input fill:#D9E8FB,stroke:#527A9B,color:#202329
  classDef pending fill:#FFF5C4,stroke:#9B824C,color:#202329
  class A,B,C input
  class D pending
```

**1,831 分钟只说明能够构造历史窗口。** 仍要确定含有尝试性攻击记录的分钟如何标注，以及哪些分钟可进入评价。独立校准段仅有 148 个共同正常候选分钟，99% 分位阈值的稳定性待验证。真实训练、校准、评分和正式对比均未运行。

[工程验收与后续计划](docs/project/ROADMAP.md) · [文档与答辩材料](docs/README.md) · [图形源文件](docs/figures/README.md) · [变更记录](CHANGELOG.md) · [贡献与复核](CONTRIBUTING.md) · [发布与隐私](docs/project/PRIVACY.md)
