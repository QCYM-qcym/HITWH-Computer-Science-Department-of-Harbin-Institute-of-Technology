# 固定人工样本的进程与回收演练

## 更新　回放通过，模型看到的数就一定相同吗？

2026-12-21，第二十三批。**仍有例外。** 对固定的 176 条人工记录，把一个原为零的输入改成 5×10⁻¹³，更新清单和摘要。旧的保存参数回放及独立拟合核查都通过了，数值转成 float32 后却已非零。原回放按约定的容差检查，适合复核派生关系。现在人工演练另查一件事，即同一配方在共同端点上产生的 float32 数值是否一致。

这个例子由测试主动制造。没有发现未修改的人工样本出现这种偏差，也没有观察过真实输入或评分变化。Data Gate 仍为 BLOCKED。

### 具体检查哪些输入

| 人工区段 | 共同下标，从零计，左闭右开 | 分钟数 |
|---|---|---:|
| 训练 | [30, 48) | 18 |
| 验证 | [78, 88) | 10 |
| 独立校准 | [118, 128) | 10 |
| 测试 | [158, 176) | 18 |

[固定配方检查](../../tools/data_audit/gate_trial_statistics.py)先核两包的身份、配置、拟合行与共同端点。仍从训练段下标 30 至 47 独立核对 13 列的均值和尺度。然后用这组独立计算值标准化原始人工分钟。在每个端点 t 上，分别取同段的 [t−15, t) 和 [t−30, t)，用 [statistics.median](https://docs.python.org/3.14/library/statistics.html#statistics.median) 计算中位数和绝对偏差的中位数 MAD。残差为（当前值减历史中位数）除以（MAD 加 10⁻⁶）。当前值不进自身历史。

每个端点有当前特征、H15 残差和 H30 残差各 13 格。合计 **56 × 13 × 3 = 2,184 格**。三组各有 728 格，零值分别有 280、558、558 格。历史输入中重复拼接的当前特征只数一次。预热值可参与后续历史计算，未单独列入这批比较。

- [标准库 struct](https://docs.python.org/3.14/library/struct.html#format-characters) 的 f 格式执行 binary32 转换。每格要求转换值有限且数值相同。正负零相等，两个不同的原值也可能舍到相同结果。原有 v1 回放仍单独检查，未改容差或协议。
- [子任务](../../tools/data_audit/gate_trial.py)在写入准备包前检查，[父任务](../../tools/data_audit/gate_supervisor.py)在子任务退出、重新打开两包之后再检查。没有增加对人工 CSV 内容的读取次数。两项核查都只接纳登记过的固定配方，不能用于批准真实数据。
- [跨库回归](../../tests/data_audit/test_gate_projection_matrices.py)直接复用 [scikit-learn StandardScaler](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html)、[NumPy 滑窗](https://numpy.org/doc/stable/reference/generated/numpy.lib.stride_tricks.sliding_window_view.html)和 [SciPy median_abs_deviation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.median_abs_deviation.html)。五个常量列按项目原规则用训练首值居中。MAD 用原尺度 1。测试核对 H15 与 H30 的拼接顺序，再验证[隔离森林](../../src/core/traffic_anomaly/release_iforest.py)与[自编码器](../../src/core/traffic_anomaly/release_autoencoder.py)共享的数值入口，只核两种已支持的矩阵 current13 与 h30_26。H15 仅作输入投影，没有新增模型入口。这里未拟合检测器。

### 先注入偏差，再查拦截位置

[边界回归](../../tests/data_audit/test_gate_trial_projection.py)分别修改四段首尾共同端点的三组输入，每次只改一个零值，得到 24 例。原有回放及均值检查都能通过，新检查全部拒绝。另有一例连均值和整列一起改，能通过原有复核，新的独立计算仍能识别。原始包和准备包的摘要只能标识各自内容，不能替代对两者数值关系的验证。

[重封与清理回归](../../tests/data_audit/test_gate_projection_binding.py)分别对训练当前值、校准 H15 残差和测试 H30 残差作同类改动。补上检查前，子端三个样例都能保存，父端三个样例都能返回成功。现在子端在创建准备包之前停止。父端测试模拟进程通信，使用实际磁盘读写和与改动相符的回执，三例均返回错误并清理临时目录，未改动的对照正常通过。

另在验证段第 78 行测试零附近的舍入边界。2⁻¹⁵⁰ 恰好处于零和最小正 binary32 次正规数中间，按最近偶数舍入到零。取比该值大的下一个 binary64 数，则转为最小正 binary32 次正规数。前者通过，后者被拒绝。此处检验转换后数值，不能据此认定原始字节一致或跨平台计算无误。

### 如何发现程序错用了历史窗口

原 176 分钟样例的 H15、H30 各有 116、56 个有效端点，但在共同的 56 个端点上，两个窗口的残差全部相等。若误用另一组残差，只看原例的数值发现不了这一点。[窗口反例](../../tests/data_audit/test_gate_projection_windows.py)另用独立的[标量计算](../../tests/core/release_input_reference.py)核对每个窗口。下表改动均作用于人工分钟中的正向包数，训练统计与共同下标不变。

| 人工改动 | 共同端点上 H15 与 H30 的差别 |
|---|---|
| 第 174 分钟由 2 改为 3 | 仅第 175 分钟这一列不同。H15 残差为 0，H30 约为 0.999999 |
| 第 128 至 133 分钟共六个值改为 2,048 | 仍无法区分两个窗口 |
| 增加第 134 分钟，共七个值改为 2,048 | 仅第 158 分钟这一列不同。H15 约为 −1.409419，H30 约为 −3.818834 |

第 174 分钟的当前值改变后，两种残差在该分钟一起变化。到第 175 分钟时，它才成为历史。后一组七格改动只落入第 158 分钟的长窗。另一份 185 分钟人工样本的 33 个共同端点上有 24 格不同，均在训练第 37 至 40 分钟。上述变体和另一份样本均由固定演练入口拒绝，单独用于窗口测试。

[复验命令](../guides/data-gate-review.md)使用项目已锁定的依赖。此次 Windows 环境为 NumPy 2.5.4、SciPy 1.18.1、scikit-learn 1.9.1。连续三次启动独立子进程，原始包和准备包的清单摘要均与下文初版一致，清理前均为 227,790 字节，三次清理成功。耗时约 1.03 至 1.47 秒，子进程工作集峰值 73,367,552 至 74,633,216 字节。仅为本地过程观测，未测真实资源开销。

## 更新　如何识别错误拟合与失真的回执

2026-12-21，第二十批。**此前回执能确认两个包之间的换算关系，无法单靠这一点判断均值和尺度取自哪些行。** 在 176 条人工记录上故意把统计输入换成全部分钟，或从应该参与的 18 个分钟中漏掉第一个，旧流程都能完成。两次故障都会使 13 列中 8 列的参数出现差异，现已在保存准备包前拒绝。故障由测试注入，正常路径没有观察到这两种错误。研究仍在 S2，Data Gate 为 BLOCKED。

### 拟合统计和已保存参数回放各检查什么

| 检查 | 如何复核 | 适用范围 |
|---|---|---|
| 独立核对拟合统计 | [固定配方检查](../../tools/data_audit/gate_trial_statistics.py)先绑定原包、两包身份和关联关系、指定配置及拟合行，再逐列核均值和尺度 | 仅限 176 条人工记录。子任务在保存准备包之前检查，父任务在重新打开两包后检查 |
| 已保存参数回放 | [原始 v1 回放](../../src/core/traffic_anomaly/release_inputs.py)检查掩码、已有变换、历史及标签派生 | 仍为 `NOT_REESTIMATED`，不把独立参考值写回包 |
| 内部声明 | [人工演练入口](../../tools/data_audit/gate_trial.py)检查来源、操作、人数和三个资格掩码的摘要 | 登记来源核验应拒绝人工例。派生与对照两份内部结果本身均未执行来源核验 |
| 父进程复核 | [监督程序](../../tools/data_audit/gate_supervisor.py)等直接子任务退出，清理前打开两包核对身份、派生及逻辑总字节 | 只读受控人工目录。额外的空文件也拒绝，原 CSV 保持单次内容读取 |

人工训练段有 48 个分钟。前 30 个用于预热，按从零起算的下标取 30 到 47。每列先取 [log1p](https://numpy.org/doc/stable/reference/generated/numpy.log1p.html)，用 [math.fsum](https://docs.python.org/3.14/library/math.html#math.fsum) 汇总，方差分母为 18，尺度取平方根。5 个常量列的尺度必须恰好等于 1。其余数值误差要求不超过 `1e-12 + 1e-12 × |参考值|`。另用 [scikit-learn 的 StandardScaler](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html) 直接复核同一训练切片的全部 13 个均值和 13 个尺度，结果相符。该库只用于[测试](../../tests/data_audit/test_gate_trial_statistics.py)，原有复核工具不新增模型依赖。

**统计相符仍有局限。** 这组人工记录存在周期性，前 18 个预热向量恰好与指定训练向量逐项相同。若实际换成等值行却保留原声明，参数和准备包身份都可能相同。若把声明也换成预热行，固定下标核对可以发现。为验证实际送入统计函数的数组，[隔离回归](../../tests/data_audit/test_gate_trial_isolation.py)另用可区分的人工数据，在预热、训练、验证、校准与测试边界分别作 11 次单点扰动。只有训练下标 30 和 47 改变了拟合参数。这些测试不能证明任意输入都不会发生泄漏。

### 原来会放过哪些异常

[父端集成测试](../../tests/data_audit/test_gate_supervisor_integration.py)模拟子进程正常退出，分别等长改写两包的清单、增加空文件、缩短 CSV 一个字节、报告过时摘要、更改最后一个输入并重建包、用全 176 个分钟计算统计。这七种情形在旧版本均被接受，现均拒绝。合法对照仍通过。命令回执没有增加路径、PID、原始均值、逐行数据或模型参数。

- 复用 [recv_bytes 的长度限制](https://docs.python.org/3.14/library/multiprocessing.html#multiprocessing.connection.Connection.recv_bytes)，回执正文限 2,048 字节。Python 的 [JSON 默认行为](https://docs.python.org/3.14/library/json.html#repeated-names-within-an-object)会使用重名键的最后一个值。改用项目已有的重复键检查，同时拒绝非有限值和不符平台的峰值单位。未知峰值仍用空值。
- 父端把保存包和 CSV 的长度相加，对照整个目录的观测值。两包分别重载并核验，CSV 只看名称、属性和大小。此处不能独立发现观察前对 CSV 作的等长替换。两次元数据观察无法保证并发原子性，也不能替代峰值配额。
- 本轮在 Windows 上连续运行三次固定命令。两包清单摘要都与下文初版记录相同，清理前均为 227,790 字节，三个临时目录均已清理。父端耗时约 0.85 至 0.86 秒，直接子进程报告峰值为 73,465,856 至 74,125,312 字节。仅是这三次本地观测，不作为跨平台基准。未启动检测器或访问真实流量。

复验使用下文的无参数命令。新增[统计与隔离测试入口](../guides/data-gate-review.md)。下文保留修复前首次演练的观察方式与数据。

## 初版演练记录

2026-12-21，S2，Data Gate **BLOCKED**。[试点预算建议](2026-12-21-pilot-budget.md)提出需要核对实际子进程、结束状态和临时文件。先在已有[人工示例](../guides/release-example.md)上验证这三件事。本次不接收外部数据路径、输出目录、配置参数或其他命令。没有打开真实载荷，也没有调用检测器。

## 执行顺序

1. [父进程](../../tools/data_audit/gate_supervisor.py)新建一次性临时目录，用 [Python multiprocessing 的 spawn](https://docs.python.org/3.14/library/multiprocessing.html#contexts-and-start-methods) 启动固定子任务。曾有启动器与受测进程身份不同的问题，因此父端记录启动句柄的 PID，子端返回自身 PID，核对后只保留一致性标志。回执为有长度上限的 JSON，未把模型、行数据、绝对路径或 PID 数字写入公开结果。
2. [固定人工任务](../../tools/data_audit/gate_trial.py)调用原生成器创建唯一 CSV，独占写入，拒绝复用已有目录。通过原磁盘适配器单次读取，核对来源字节、摘要、4 段及原始分钟身份。人工来源交给[登记来源检查](2026-12-21-gate-binding.md)时应被拒绝。只有固定人工例继续独立测试，真实入口未接通。
3. 将分钟包保存、重开，按拟议 P_U 配置拟合人工预处理统计，准备包也保存、重开。复用两套核查，分别重放当前特征和历史输入，核对 AE 接口可用性及共同资格。训练资格有 18 分钟、独立校准资格有 10 分钟。这些是输入数量，没有拟合检测器，也没有计算分数或报警阈值。
4. [资源观察](../../tools/data_audit/gate_observer.py)在子端读取当前进程生命周期至该时刻的工作集峰值。[Windows](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters)按原生字节记录，[Linux](https://man7.org/linux/man-pages/man2/getrusage.2.html)的 KiB 换为字节，macOS 依 [XNU 说明](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/man/man2/getrusage.2)按字节处理。无法取得则记录空值和 UNAVAILABLE。
5. 父进程等待直接子进程退出并回收，核对返回码、受控目录文件大小和消息白名单，最后再确认[临时目录](https://docs.python.org/3.14/library/tempfile.html#tempfile.TemporaryDirectory)已清理。仅当目录稳定时测量两次元数据，不打开文件内容。拒绝重解析点、软链接、多硬链接、特殊文件或重复观测不一致的目录。演练使用可信本地临时根，普通文件属性不能证明 POSIX 路径背后的挂载一定在本机。

## 复现与观察

在可信本地临时目录可用、项目核心和开发依赖已经安装的 Python 3.14 环境，从仓库根目录运行。

```bash
python -m tools.data_audit.gate_supervisor
python -m pytest -q -rs tests/data_audit/test_gate_trial.py tests/data_audit/test_gate_observer.py tests/data_audit/test_gate_supervisor.py tests/data_audit/test_gate_supervisor_integration.py
```

命令不带参数。成功只输出一条人工演练回执。错误返回 2，不输出内部路径。不接受其他来源和运行选项。下面是一次 Windows 留存回执的观测值，时间和峰值不作为跨机相等断言。

| 项目 | 本次观测 |
|---|---|
| 人工 CSV | 47,631 字节、91 列、176 行，4 段，单次内容读取 |
| 输入共同资格 | 56 分钟，按训练、验证、校准、测试为 18、10、10、18 |
| 原始分钟包 manifest SHA-256 | `e96cc05ff014d1ea50c90a87f35d684391e0715b293e440957ab713ab4f11dbb` |
| 准备包 manifest SHA-256 | `d69dd939cc19ef4094e146644050977f407e5079de2790864be084131421c92c` |
| 父端自启动准备至清理完成 | 约 0.624 秒 |
| 子端累计工作集峰值 | 73,134,080 字节 |
| 回收后的目录文件逻辑字节数 | 227,790 字节，临时根清理前采样。不是运行期间峰值 |
| 身份与回收 | PID 相符，直接子进程已退出并回收，临时根已清理 |
| 研究状态 | 登记来源检查按预期拒绝人工例。真实模型共同分钟为空，模型执行 NOT_RUN |

[独立验算](../../tests/data_audit/test_gate_supervisor_integration.py)通过内存解析同一配方，再生成两份包摘要和合计字节，与真实子进程输出及清理结果核对。没有使用两份包的预置摘要替代独立计算。另行对工作函数执行 Python 审计事件检查，未观察到额外网络连接、浏览器或模型框架调用，范围仅限这次函数调用。

## 失败记录和限制

- 初始缺少子任务与监督模块，先登记失败再完成代码。反例包含已有目录、重新执行、同计数异值、标签错配、错误 PID、过长或非法回执、异常退出与观察失败。参数错误在启动子进程前拒绝。
- 用单独的空闲测试子进程验证超时退出与直接回收，不给演练命令增加任意任务或等待参数。演练的父端目标时限为 60 秒，到期后尝试终止、必要时强制结束，分别最多再等待 5 秒。启动与文件系统调用本身不能由该等待时限强制抢占。未开启进程树或系统级配额。
- 工作集超过 1 GiB 或结束时目录超过 64 MiB 将拒绝本次回执。这是事后检查，不能阻止瞬时峰值。目录按每次最多 256 项、向下 8 层核对。仅检查本次创建的临时目录，保留外部现有文件。
- 该例是 1 份人工源、4 段。五源七段人工边界另见[重放检查](2026-12-21-gate-binding.md)。完整五日真实资源、来源身份、研究决定和正式对照仍未满足。不得把人工资格换写为检出率、实际运行能力或研究效果。
