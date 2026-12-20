# 固定人工样本的进程与回收演练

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
