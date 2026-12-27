# 流量观测台：界面开发与验收记录

日期：2026-12-28。状态：**首轮已发布；R2修复及界面整合本地通过，待Desktop发布与新CI**。范围：Vue前端五页、固定人工身份、历史区间辅助校验及相关过程记录。

依据：[开题报告V0.40](../reports/开题报告-V0.40-公开文本.md)、[当前需求](../requirements/current-requirements.md)、[公共契约](../design/contracts-v1.md)。本轮按用户认可的概念图落地，沿用开发分支codex/candidate-flow-adapter的df11af00基线。概念图已人工查看，原图保留本地，不作为运行截图发布。

## R2：固定身份、历史区间与界面收尾

首轮26文件已由Desktop发布为[9207c6c](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/9207c6c0a0eba174dd6cc99eb4eb4b80ac96fa72)。[文档](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52152986303)与[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52152986241)成功，[合成集成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52152986249)前端成功、Python失败：24 failed、8150 passed、91 skipped、384 subtests passed，565.70秒。旧失败保留；后文首轮发布前记录作为历史，不代表当前远端状态。

- W1修复历史区间辅助校验：先核完整规范分钟轴与history整数，再逐连续段裁预热，拒绝重复、相邻假拆分、重叠和倒序。真实缺口仍重置。四份公开聚合输出保持原身份，没有发现或宣称旧人口误算。
- W2复现不同NumPy CPU派发改变82格变换值末位，现场重做人工预处理导致固定包身份变化，共同掩码不变。默认Linux可过，未核远端硬件，不能笼统归因为Linux。修复加载[原已登记人工准备包](../../tests/fixtures/fixed-demo-prepared-v1/README.md)，保留五身份/审核摘要、严格codec、raw配对、派生复核与1e-12容差，不刷新golden值。
- 准备包为5个JSON及README，含人工输入、标签与六个样本的保存预处理状态，无源数据或IF/AE权重。现有JSON/Markdown的LF属性足够；工作区与Git归一化blob、成员摘要和COMPLETE绑定一致。保存的人工状态不能写成真实拟合证据。
- W3补状态步骤图和内页层级，failed不推断所有步骤成功，混淆矩阵直接显示API原值。WebGL实际探测处理空实现/异常/丢失；隐藏或离屏停止调度，最多30Hz，修正DPR重复缩放。粒子上限8460降为4224；这是实现约束，不是硬件性能达标。

| 本轮实际执行方与范围 | 结果 |
| --- | --- |
| W0独立整合前端 | 392项/13文件，12.62秒；类型、构建、契约检查通过 |
| W0历史辅助及相关回归 | 83项和24个子项，4.70秒；含新29项 |
| W0独立前驱集合对照 | 690人工例；四份完整canonical聚合身份保持 |
| W0固定身份相关十文件 | 132项，21.61秒；此前两文件23项不累加 |
| W2隔离Linux禁派发 | 原失败四文件含新回归53项通过；完整相关126通过、6项因缺torch失败，交新CI验证，不删跳测试 |
| W1交叉审阅 | 固定身份、调用链与授权范围无阻断；只读审查不算模型执行 |
| W0仓库维护 | 13项通过，1.936秒；976文件隐私/作者检查0问题，进度和差异检查通过，保留换行提示 |
| W3实际浏览器 | 1366×768首屏任务完整，390宽五页无横向溢出；人工任务、分析/预热、比较、失败案例可操作；W0本轮未另跑浏览器 |

构建JS898.44KB、gzip298.47KB，仍有大于500KB提示，未称首屏拆包或加载性能达标。第三方声明构建副本与public原件22445字节一致，依赖及锁未改。W3参考[Linear设计说明](https://linear.app/now/behind-the-latest-design-refresh)及[Geist颜色](https://vercel.com/geist/colors)组织层级与中性表面，只借鉴原则，不复制品牌、字体或素材。COBE沿用已锁发行物；外部live/放大观察超时与本地验收分列。

本批不含后续R3。新版真实HTTP/CLI联调、冷安装、硬件性能及修复后远端CI未预先通过。Data Gate仍BLOCKED，真实数据访问、训练、评分、校准、正式实验均NOT_RUN；不改标签政策、分段、窗口、分位点或134/268生产契约。新发布按准确提交另行核对。

## 首轮设计与发布前记录（历史保留）

### 设计来源及落实范围

采用参考图的深色背景、浅色文字、细分隔线、青绿色曲线和橙色报警提示，保留侧栏与顶部工作区。概览上部使用自转COBE点阵地球与流动粒子，下方展示摘要、24小时合成趋势和近期任务。其余四页沿用同一套导航、间距、表格、空态和状态颜色。

图上的1,440、1,386、12和03为概念示例，不能直接当成后端统计。地球、粒子和装饰点位不表示真实采集地点、IP归属或网络连接。首版一次执行一个真实检测任务的限制不因概念图中的任务数量而改变。

| 页面 | 本轮实现目标 | 验收时核对 |
| --- | --- | --- |
| 概览 | 独立24小时合成示意、地球与粒子、摘要和任务入口 | 明示合成；曲线完整且来源独立；任务信息取现有记录，不混用示意数字 |
| 数据查看 | 统一登记信息、有效性与空态样式 | 保留原数据身份和选择行为，不接收任意服务器路径 |
| 检测任务 | 统一任务创建、状态和错误反馈 | 沿用方法及请求字段，单worker冲突与失败仍由后端决定 |
| 异常分析 | 统一ECharts曲线、报警和解释展示 | 无效/预热保留空值，缺通道不填0，分页不重算完整评价 |
| 实验对比 | 统一计数、指标、原因和导出入口 | 保留null及原因，不根据展示排序自动判优 |

24小时趋势单独构造合成示意，不扩展或插值既有短回放来冒充一天采集，也不影响任务分数、阈值、标签、导出或研究分母。示意量的单位由页面说明，不冒称真实带宽或真实检测结果。既有数据源钟面和HTTP契约时间语义分别保留；界面改版不认证UTC、调整时区或移动分钟。

## 开源复用与本项目工作

| 组件 | 已观察到的依赖声明 | 本次取舍及适配 |
| --- | --- | --- |
| COBE | cobe 2.2.1 | 直接调用地球绘制库；本项目负责Vue挂载、尺寸、动画和释放，以及不支持WebGL时的回退 |
| Lucide | @lucide/vue 1.96.0 | 使用统一线性图标；本项目提供中文标签、按钮名称和状态含义，不用图标替代可访问名称 |
| Apache ECharts | echarts 6.1.0，已有依赖 | 继续复用折线和散点等能力；本项目维护合成/保存结果的适配、空值、单位和选择行为 |

上述版本在本轮读取的声明、锁文件与本地安装包元数据中一致；安装和构建是否通过仍按W3实际记录判断。2026-12-28已核本地发行声明并对照官方版本：

- [COBE 2.2.1](https://github.com/shuding/cobe/blob/2.2.1/LICENSE)为MIT，分发时保留完整版权、许可与免责。
- [Lucide 1.96.0](https://github.com/lucide-icons/lucide/blob/1.96.0/LICENSE)随包既含ISC，也含指定Feather派生图标的MIT；保留完整文件及图标名单，不能只记为ISC。
- [ECharts 6.1.0](https://github.com/apache/echarts/blob/6.1.0/LICENSE)为Apache-2.0，并有[NOTICE](https://github.com/apache/echarts/blob/6.1.0/NOTICE)及[d3的BSD声明](https://github.com/apache/echarts/blob/6.1.0/licenses/LICENSE-d3)，对应文件须随适用分发保留。

已新增[前端第三方声明](../../src/frontend/public/third-party-notices.txt)，原样收录三项组件的许可，以及ECharts的NOTICE/d3声明、zrender 6.1.0的BSD许可和tslib 2.3.0两份声明，共8份原始文本。tslib声明是为完整留痕主动保留，不把0BSD写成强制署名条件。Lucide的既有Vue peer不在此次依赖树扩审范围。
W3收尾完成后，W0独立复跑构建并核对dist.local中的第三方声明与public原件逐字节一致：22445字节，8份原始文本全部保留。W0只新增获准的notice源文件，没有改动其他前端源码。本次不是完整前端依赖树审计，也不将代码许可当作地图、地理数据或流量数据许可。实现选择分别参考[COBE用法](https://github.com/shuding/cobe/blob/2.2.1/README.md)、[Lucide Vue接口](https://lucide.dev/guide/vue)和[ECharts按需引入](https://echarts.apache.org/handbook/en/basics/import/)。本轮不复制第三方产品页面或引入新的界面框架。概念图是用户认可的布局来源，组件实现和数据绑定由本项目完成。

地球动画、粒子和图表须在组件卸载时释放，尺寸变化不能重复叠加实例；减少动态效果偏好、窄屏、键盘操作及WebGL不可用均列入验收。程序性粒子不新增远端图片、字体或网络数据源。

## 分工和当前状态

| 工作 | 独占范围 | 当前状态 |
| --- | --- | --- |
| W0 | docs/project、根README、知识库记录；后续整合与唯一Desktop操作 | 本轮维护材料已建立，初次独立检查通过；最终整合待通知 |
| W1 | 数据口径核查 | 规划进程已交接口径审阅完成；待最终整合核对 |
| W2 | 接口核查 | 规划进程已交接18项人工fixture/FakeExecutor定向API测试通过，未训练 |
| W3 | src/frontend全部实现及其README | 最终交接完成；W0整合复跑387项前端测试、类型、构建和契约检查均通过 |
| 规划进程 | 读取各会话成果并通知整合 | 已在短轴修复后明确通知最终通过并授权Desktop发布 |

W1/W2以上状态来自规划进程交接摘要，W0没有将其记作自己独立重跑。18项定向API检查不能替代真实模型、完整HTTP/网页联调或研究效果验收。
Desktop最初显示其他文档工作树，选择操作两次被客户端拒绝。重新读取窗口并直接使用最新返回的state.window后已成功选中codex/candidate-flow-adapter；两份旧未跟踪材料已在Desktop取消纳入。不得从其他分支提交本批。当前尚未点击Commit，实际发布与新CI另记，不预填提交号。

保留已有未提交前端工作和两份旧未跟踪材料。本轮不改模型、后端、原始数据或公共契约。W0不提前暂存、提交或推送，也不通过CLI或API代替GitHub Desktop。

## 本次发现与最终验证范围

前一版本384项通过后，独立验收发现四分钟样例的X轴标签重复，曾暂停提交。W3修复并增加3项实际ECharts SVG回归；最终387项通过，四个刻度为00:00、00:01、00:02、00:03，合成样例仍为4分钟/3有效/1报警。两次测试范围不相加，原问题保留。

无任务的模拟首页展示1,440分钟/1,386有效/12报警及三条示意记录；打开会话任务后改用当前结果页和会话记录。HTTP模式没有任务时保持空态；未知flow_count不补波形，真实0值保留。24小时示意不进入store任务、HTTP、评价或导出。以上界面语义由W1/W2审阅、W3测试及整合检查分别支持。

W0实际执行：
~~~text
npm --prefix src/frontend test -- --run
npm --prefix src/frontend run typecheck
npm --prefix src/frontend run build
npm --prefix src/frontend run contracts:check
~~~

发布前再次执行仓库维护13项、进度及工作区966文件隐私/作者检查，均通过；保留换行提示。源分支仍为codex/candidate-flow-adapter，两份旧材料未修改并取消纳入。

构建仍提示入口chunk大于500KB（约895.35KB，gzip297.39KB），保留为优化项；未据本轮结果宣称性能指标达标。真实HTTP模型链、训练、GPU及正式比较未运行。Desktop最初的客户端错误已恢复，不删除早期失败回执。

## 验证记录

| 类别 | 本轮状态 | 说明 |
| --- | --- | --- |
| 基线、参考图、旧研究状态 | 已核对 | df11af00开发分支；概念图已看；S2仍BLOCKED |
| W0进度、维护测试、隐私、作者及差异 | 初次检查通过 | 进度一致；维护13项；初次960文件零隐私/作者问题；差异无空白错误，保留换行提示；定向36项、667个本地链接与22个新增Wiki链接通过。最终整合仍需重验 |
| 新前端测试、类型、构建、契约检查 | W0独立整合复跑通过 | 387项/12文件，9.92秒；Node24.18.0/npm11.16.0；类型、构建、契约检查均exit0 |
| 桌面、390px、动画及短轴 | 规划进程独立观察通过 | 两区域随时间变化；减弱动画后均静止；390px的scrollWidth=390；五页可切换；四分钟刻度及4/3/1已复核。W0未冒称自行浏览器验收 |
| 本批Desktop提交、推送、远端CI | NOT_RUN | 已获整合发布通知，等待实际执行；不得预填提交号 |
| 真实数据、模型和正式效果实验 | NOT_RUN | 本轮没有相应执行范围 |

概念图、代码、合成示例、维护检查和浏览器验收分别记录。界面或合成检查通过不会增加研究验收计数；Data Gate仍BLOCKED，研究后续任务见[路线图](ROADMAP.md)及[准入记录](DATA-GATE-2026-10-21.md)。最终Attempted标签政策、主数据采用、试点与生产契约迁移仍按既有决定处理。
