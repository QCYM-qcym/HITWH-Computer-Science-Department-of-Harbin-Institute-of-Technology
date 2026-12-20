# 离线复查 Data Gate

2026-12-21。适用对象为已发布的 [C17-I1 审计](../research/2026-10-23-c17-i1-payload-audit.json)、[G13U 审计和配置](../research/2026-10-24-c17-g13u-audit.md)及[作者输出核对](../research/2026-12-21-gate-source-review.md)。研究解释和条件见[研究准入复核](../research/2026-12-21-gate-readiness.md)。以下命令不需要数据集、模型、服务器或网络。

## 快速查看

在仓库根目录用已安装本项目核心包和开发依赖的 Python 3.14 环境执行。前两条命令的输出是 JSON。最后一条命令在现有的可信本地目录写一个新文件。文件已存在时换一个未用名称，目标路径不要经过目录联接。

```bash
python -m tools.data_audit.gate_supply
python -m tools.data_audit.gate_profile
python -m tools.data_audit.gate_view --output gate-review.html
```

双击生成的 HTML。先看训练、验证、独立校准、测试四段的可用分钟，再切换 P_U、P_B、P_A 检查各日和三种口径的合计。键盘可以用 Tab 聚焦和方向键切换。打印时保留三套分日表。页面只消费固定的审计汇总，切换口径不重新生成标签、模型或阈值。生成的 HTML 与本地检查输出无须提交。

| 入口 | 应看到什么 | 失败时检查什么 |
|---|---|---|
| [供应核查](../../tools/data_audit/gate_supply.py) | `gate=BLOCKED`，模型共同分钟为空。高组、逐日覆盖、遗漏一天后的分母、H15 至 H30 的损失及校准秩 | 校验固定聚合文件，检查日期分段、区间、排除原因和三政策的加总关系 |
| [适配核查](../../tools/data_audit/gate_profile.py) | 5 份源文件的历史身份、7 段源钟面、39 种标签和类别组合、13 个字段顺序。`execution_permitted=false` | 文件被换版、时间、字段、标注、配置和三套轴不一致均要查明。不得只为通过而重写固定摘要 |
| [离线页](../../tools/data_audit/gate_view.py) | 一份独立 HTML，无外部脚本、字体或数据请求 | 检查固定证据、同目录样式表、输出名、位置、现有文件及写权限。失败不作有效交付 |

返回码 0 仅说明相应命令完成。输入证据或输出路径被拒绝时，这几个检查工具返回 2。`gate_profile` 的 `profile_sha256` 是对输出对象去除该字段后按键排序，紧凑 JSON 编码为 UTF-8 再计算的摘要。四份文本证据只把 CRLF 规范化成 LF。五个 CSV 与 ZIP 的历史摘要仍按原始字节解释，不能当作作者签名。

## 实现复用了哪些代码

- [Frictionless Data Resource](https://datapackage.org/standard/data-resource/) 提供记录资源大小和摘要的参考。直接核对已有清单，保留项目的有序身份和具体版本，不引入新数据目录或通用格式转换。
- 先查阅 [scikit-learn TimeSeriesSplit](https://scikit-learn.org/1.9/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) 的切分语义。这里已经登记七段日期、四种用途和缺口，直接复用 [聚合时间轴](../../src/core/traffic_anomaly/_release_minutes.py)、[原始包](../../src/core/traffic_anomaly/release_minute_contract.py)和[准备包时间轴与历史资格](../../src/core/traffic_anomaly/release_inputs.py)。使用 [标准库 datetime](https://docs.python.org/3.14/library/datetime.html#datetime.datetime.fromisoformat) 前先限制为整分钟文本，避免把非零精度截掉。
- 供应核查复用 [G13U 规则](../../tools/data_audit/c17_g13u.py)及其时间区间解析，使用 [Fraction](https://docs.python.org/3.14/library/fractions.html) 独立计算秩并用 [NumPy 线性分位数](https://numpy.org/doc/stable/reference/generated/numpy.quantile.html)交叉验证。按日扣减只看分母变化，未进行交叉验证或重训。
- 页面复用供应接口、已有结果页的版式与表格经验。参考 [ECharts 堆叠条形图](https://echarts.apache.org/handbook/en/how-to/chart-types/bar/stacked-bar/)及 [W3C 表头设计](https://www.w3.org/WAI/tutorials/tables/two-headers/)。采用内嵌样式和原生控件，避免引入构建系统或浏览器时区转换，未搬入外部源码。

## 复查计算和失败记录

```bash
python -m pytest -q tests/data_audit tests/core/test_release_seven_segment_bridge.py
```

[七段人工测试](../../tests/core/test_release_seven_segment_bridge.py)从五个临时文件读取 91 列人工数据，核对磁盘和内存聚合，依次保存和重开分钟包、准备包，再复算和配对。每段 40 分钟，七段共 280 分钟，单缺口样例保留 279 个有效分钟，H15 有 166 个，H30 和共同资格均为 61 个。跨段流及多缺口变体保留 54 个共同分钟。替换测试标签后核对两个历史输入不变，拿错上游包必须拒绝。只拟合人工预处理统计并检查模型接收条件，没有拟合检测器。

开发时先出现缺模块、缺窗口损失键和遗漏一致性校验等失败，补实现后复核。检测点包括字段前后向互换、时间精度或认证声明被改变、来源文件顺序、控制数字段类型、混用预处理包、错误模板、重定向输出和重复写入。标签、阈值和切分未为改善结果而改动。

[原型接口](release-iforest-engineering.md)尚不支持把 H15 作为已有模型的 `h30_26` 输入。容量接近的旧人工 AE、真实 CSV、正式实验的入口和含义不能互换。需要检查独立的真实执行条件时，回到[试点复核](../research/2026-12-21-gate-readiness.md)。
