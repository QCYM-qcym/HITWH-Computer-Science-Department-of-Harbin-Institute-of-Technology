# 离线复查 Data Gate

## 先打开这四页

在仓库根目录的 Python 3.14 核心测试环境中执行。运行时只用仓库的脱敏汇总、既有样式和测试构造器，生成一个新文件。若同名文件存在，请换新名称。完整解压到本地同一目录后打开 `index.html`，三处入口依次对应下面的 1、2、3。

```bash
python -c "from tests.data_audit.fixed_cases import fixed_case; from tools.data_audit.demo_pages import build; c=fixed_case(); data=build(c.raw,c.prepared,c.package,c.current,c.h30); f=open('gate-demo.zip','xb'); f.write(data); f.close()"
python -m pytest -q tests/data_audit/test_demo_pages.py tests/data_audit/test_direction_swap.py tests/data_audit/test_fixed_minutes.py tests/data_audit/test_fixed_minute_ledger.py tests/data_audit/test_fixed_view.py
```

1. **已有数据。** 先读[准入复核](../research/2026-12-21-gate-readiness.md)的七段供应与六项待决事项。看第 7 节周五 14:24，解释即便当前正常，前 30 分钟也可能出现攻击相关活动。页面里的 1,831 个端点仅具备历史资格。正反向特征[按发布字段解释](../research/2026-12-21-directional-inputs.md)。
2. **人工分日。** 对一个固定的孤立森林结果按天核对。78 个测试分钟中有 62 个未评分。分母为零时，页面显示“不可评价”。
3. **同一人工样例。** 在第 3 节展开[下标 137 和 143](../research/2026-12-21-fixed-roster.md)。先比较分数与各自阈值，再换标签含义。同一报警可以不计、计为误报或计为命中。这里没有真实模型结果。

[打包函数](../../tools/data_audit/demo_pages.py)拒绝套用不同的样例。归档只含四份 HTML。可按导航所列 SHA-256 核对三页内容，摘要只检查本份演示中的页面是否一致。压缩器版本可能影响 ZIP 字节。

## 用同一分钟对照三种标签口径

在仓库根目录的已配置环境中复算[高组案例](../research/2026-12-21-high-history.md)。程序只读已固定的公开汇总，不接受输入路径。交叉测试复用项目依赖里的 NumPy。

```bash
python -m tools.data_audit.gate_high_history
python -m pytest -q tests/data_audit/test_gate_friday.py tests/data_audit/test_gate_thursday.py tests/data_audit/test_gate_high_history.py tests/data_audit/test_gate_view.py
```

对照[固定输出](../research/2026-12-21-high-history.json)的 `example`。周五 14:17 与 14:24 是同一段上的两个高组端点。最近明确攻击相距 20 至 29 分钟这一项需要额外假设，字段列在 `conditional_fields`。离线页第 7 节展开查看。无真实评分，不应把其中任何一项当成误报率。

## 用历史计数核查规则与记录的相对时钟

在已配置项目核心包与测试依赖的 Python 环境中，从仓库根目录运行。复算仅接受内置的脱敏汇总，命令不接受额外参数。

```bash
python -m tools.data_audit.gate_alignment
python -m pytest -q tests/data_audit/test_c17_payload.py tests/data_audit/test_c17_g13u.py tests/data_audit/test_gate_prefix.py tests/data_audit/test_gate_shift.py tests/data_audit/test_gate_alignment.py tests/data_audit/test_gate_view.py
```

对照[报告](../research/2026-12-21-relative-clock.md)和[固定输出](../research/2026-12-21-relative-clock.json)。`history` 中周五下标 32 是 P_U 首个非正常端点。`shift_us` 的两个闭区间需要额外假设。两项均不调整输入。`actual_shift_us` 和 `absolute_timezone` 均为空。离线页第 7 节可以展开查看依据。另见[CSV 解析与复读一致性反例](../research/2026-12-21-audit-precision.md)。

## 固定人工输入的数值与窗口

在仓库根目录、已有 Python 3.14 和项目锁定的核心及测试依赖环境运行。跨库对照需要 SciPy 与 scikit-learn。演练命令无参数，只生成和清理本次人工样本。

```bash
python -m tools.data_audit.gate_supervisor
python -m pytest -q tests/data_audit/test_gate_trial_projection.py tests/data_audit/test_gate_projection_binding.py tests/data_audit/test_gate_projection_matrices.py tests/data_audit/test_gate_projection_windows.py
```

对照[核查范围和反例](../research/2026-12-21-artificial-rehearsal.md)。回执应为 `ARTIFICIAL_REHEARSAL_COMPLETE`、`input_common_minutes=56`、`cleanup=CLEANED`。测试核对 2,184 个 float32 数值、单格偏移、子父两端拦截和两种可区分窗口的人工变化。演练回执不新增逐行数值。模型共同资格仍为 null，真实执行状态保持 NOT_RUN。

## 复核第 13 维及两方向累计

在仓库根目录使用既有核心和开发环境，运行以下命令。第一条只读已登记的七份配置或统计，不接受文件参数。第二条含三条人工记录的跨实现测试。

```bash
python -m tools.data_audit.gate_direction
python -m pytest -q tests/data_audit/test_gate_direction.py tests/data_audit/test_gate_direction_features.py tests/data_audit/test_gate_direction_history.py tests/data_audit/test_gate_backward.py tests/data_audit/test_gate_lengths.py tests/data_audit/test_gate_view.py
```

对照[结果](../research/2026-12-21-directional-inputs.json)及[假设和计算](../research/2026-12-21-directional-inputs.md)。展开离线页第 5 节，核对至少 276,845 条有反向包但反向总长度为零的记录。885 是条件下界，不能写成实际报警数。

## 核对哪些记录可能来不及进入本分钟

在项目核心和测试依赖已就绪的仓库根目录执行。第一条不接收外部输入。第二条另用小型人工时钟、独立动态规划和离线页面进行验证。

```bash
python -m tools.data_audit.gate_timing
python -m pytest -q tests/data_audit/test_gate_timeout.py tests/data_audit/test_gate_crossing.py tests/data_audit/test_gate_timing.py tests/data_audit/test_gate_view.py
```

对照[机读结果](../research/2026-12-21-release-timing.json)与[假设及计算](../research/2026-12-21-release-timing.md)。同一超时前提下，`crossing.daily_h30_min` 为 2、4、3、5。`export_delay_us` 和 `score_changes` 必须为空。单独放宽为每日可用不同超时的测试结果不写回报告。离线页第 6 节展开人工示例可查看两个相差 2 秒的时间线。

## 人工训练窗口与父端回执复核

使用装有核心、开发依赖和项目锁定版 scikit-learn 的 Python 3.14 环境，在仓库根目录执行。第一条命令不接受参数，只运行固定的 176 条人工记录。第二条命令也会用真实的子进程跑一次人工样本。

```bash
python -m tools.data_audit.gate_supervisor
python -m pytest -q tests/data_audit/test_gate_trial.py tests/data_audit/test_gate_trial_statistics.py tests/data_audit/test_gate_trial_isolation.py tests/data_audit/test_gate_observer.py tests/data_audit/test_gate_supervisor.py tests/data_audit/test_gate_supervisor_integration.py
```

[本次修复](../research/2026-12-21-artificial-rehearsal.md)保留原回执格式。检查 56 个共同输入、18 个训练分钟、10 个校准分钟、两包摘要及清理状态。独立参考只检查人工预处理统计，保存参数回放仍不重估。

## 第二份外部统计与逐日交叉表

使用下文的核心环境在仓库根目录执行。最后一个文件名须尚未使用。

```bash
python -m tools.data_audit.gate_benchmark
python -m pytest -q tests/data_audit/test_gate_benchmark.py tests/data_audit/test_gate_benchmark_text.py tests/data_audit/test_gate_benchmark_counts.py tests/data_audit/test_gate_benchmark_fields.py tests/data_audit/test_gate_view.py
python -m tools.data_audit.gate_view --output gate-benchmark.html
```

对照[复验结果](../research/2026-12-21-benchmark-check.json)与[计算方法](../research/2026-12-21-benchmark-check.md)。预期 `script_matches_report=false` 和 `gate=BLOCKED`。离线检查只读登记的汇总。若另行核对来源，[原文核对函数](../../tools/data_audit/gate_benchmark_text.py)按[摘录](../research/2026-12-21-benchmark-summary.json)的 sources 顺序接收脚本、JSON 和说明三个固定 Git 原文字节串，不读路径，不导入对方程序。不能传入 ZIP 或 CSV。

## 逐桶标签、分时和占比复核

从仓库根目录使用下文的核心 Python 环境。第一条是无参数离线检查。最后一条需要尚不存在的文件名。

```bash
python -m tools.data_audit.gate_zero
python -m pytest -q tests/data_audit/test_gate_zero.py tests/data_audit/test_gate_zero_bounds.py tests/data_audit/test_gate_population_zero.py tests/data_audit/test_gate_population_fractions.py tests/data_audit/test_gate_population_checks.py tests/data_audit/test_gate_view.py
python -m tools.data_audit.gate_view --output gate-records.html
```

核对[固定报告](../research/2026-12-21-zero-records.json)和[计算方法](../research/2026-12-21-zero-records.md)。`bounds.test_common` 统计共同测试端点内的协议 0 记录，`bounds.eligible_in_invalid` 统计七段内逐行合格但落在无效桶的协议 0 记录。`conditions` 列出历史前提，`minute_assignments` 保持空值。离线页第 4 节展示周五新增高组的构成，第 5 节分别给出含协议 0 的分钟数与协议 0 的记录范围。没有访问真实文件、重标或重新训练的命令。

## 第三方文件清单与分组复核

从仓库根目录在下文的核心 Python 环境中执行。第一条命令只接受固定聚合和摘录，不接受额外参数。离线页面使用尚不存在的输出路径。

```bash
python -m tools.data_audit.gate_witness
python -m pytest -q --tb=short tests/data_audit/test_gate_witness.py tests/data_audit/test_gate_witness_text.py tests/data_audit/test_gate_witness_counts.py tests/data_audit/test_gate_witness_files.py
python -m tools.data_audit.gate_view --output gate-sources.html
```

按[第三方清单对照](../research/2026-12-21-external-check.md)核对[固定结果](../research/2026-12-21-external-check.json)。`files.matched` 是文件个数，`counts.matched_groups` 是清洗前的分组个数，`counts.daily` 是内部逐日复验。第 6 节只列外部文件核对和限度。另行核对上游文字只需两个固定版本的文字文件，不能把数据包作为输入。

## 原始分钟包的人工复验

在下文的核心 Python 环境中，从仓库根目录执行。无需数据文件。首条检查两个计数反例和校验顺序，第二条检查已有回执和保存前的关联约束。

```bash
python -m pytest -q tests/data_audit/test_gate_population_checks.py tests/data_audit/test_gate_population_mixed.py tests/data_audit/test_gate_population_cross.py
python -m pytest -q tests/data_audit/test_gate_receipts.py tests/data_audit/test_gate_population.py tests/data_audit/test_gate_binding.py tests/data_audit/test_gate_binding_integration.py
```

[分钟包复核](../research/2026-12-21-minute-compatibility.md)列出反例发生的条件、合格行计数和逐日预热约束。入口顺序测试用替身隔离固定来源，正式入口依旧拒绝人工来源。该组测试不验证真实分钟包，不允许据此启动模型。

## 复验两次审计的共同测试分钟

在下文的核心 Python 环境执行。第一条用固定证据和首次配置做交叉核算，不接收路径。第二条检查分日预热组合、跨日计数、周五新增高组和离线页。第三条须使用尚不存在的输出文件。

```bash
python -m tools.data_audit.gate_cross
python -m pytest -q tests/data_audit/test_gate_cross.py tests/data_audit/test_gate_cross_days.py tests/data_audit/test_gate_cross_warm.py tests/data_audit/test_gate_cross_high.py tests/data_audit/test_gate_view.py
python -m tools.data_audit.gate_view --output gate-cross.html
```

按[复核说明](../research/2026-12-21-joint-minute-counts.md)核对[已核结果](../research/2026-12-21-joint-minute-counts.json)。`pu_pairs` 每行按 P_U 攻击、未知顺序表示**当前含协议 0** 的共同分钟数，两列不能独立取值。`view` 是当前正常候选的历史分组。`high.friday` 是六个新增高组分钟的合计边界。离线页第 4、5、7 节已采用这些结果。下文原有 `gate_history`、`gate_unresolved` 分别只用部分约束，保留各自的快照和当时的范围。

## 复核逐日联合类别、网页与两版程序

在仓库根目录使用下文的核心 Python 环境。以下入口不接收文件参数，不执行上游代码，也无需网络或数据集。仅使用已经登记的五份公开 JSON。

```bash
python -m tools.data_audit.gate_rules
python -m pytest -q tests/data_audit/test_gate_rules.py tests/data_audit/test_gate_rule_calls.py tests/data_audit/test_gate_rule_pairs.py tests/data_audit/test_gate_rule_clocks.py
```

输出与[快照](../research/2026-12-21-rule-compatibility.json)核对。`published.days` 的行数对应整日文件，`common` 对应共同测试端点。`current.sections` 的序号指[网页摘录](../research/2026-12-21-author-rule-fields.json)中从 1 开始的行。`previous` 使用直接父版。读取证据成功不代表研究获准。查看[核查方法及限制](../research/2026-12-21-rule-compatibility.md)可独立复查这两版公开代码。

## 未用流率和分钟标记

在仓库根目录使用下文的核心 Python 环境。第一条只读四份已登记的公开 JSON，不接收参数。将输出与[已核快照](../research/2026-12-21-unused-rates.json)比对。第二条同时覆盖受污染桶、原始标记错位、人工分位数与离线页目录。

```bash
python -m tools.data_audit.gate_rate_windows
python -m pytest -q tests/data_audit/test_gate_rate_evidence.py tests/data_audit/test_gate_population_rates.py tests/data_audit/test_gate_rate_windows.py tests/data_audit/test_gate_view.py
```

先在 `segments` 看校准和四段测试的 `current`、`h15`、`h30`。后两项都包含当前分钟。`past30_unmarked` 仅统计当前没有标记的历史相交项。`calibration_indices` 从 0 起，`calibration_ranks` 的秩从 1 起。[人工对照](../research/2026-12-21-unused-rates.md)区分涉及范围和残差变化。离线页顶端可用 Tab 和 Enter 直达七节，第三节用方向键切换政策，打印隐藏目录。

## 当前正常与此前 30 分钟的标签

第一条读取固定的四份历史汇总，不接收用户输入或数据路径。输出与[机读记录](../research/2026-12-21-test-label-history.json)相同。第二条同时核对人工分钟包、完整窗口构造和离线第七节。

```bash
python -m tools.data_audit.gate_history
python -m pytest -q tests/data_audit/test_gate_history.py tests/data_audit/test_gate_history_bounds.py tests/data_audit/test_gate_history_replay.py tests/data_audit/test_gate_view.py
```

先看 `view` 中当前正常数与整窗正常数之差，再按[同一批分钟的推导](../research/2026-12-21-test-label-history.md)核明细。P_U 的 336 个端点中，近组和较早组可以是 231 与 105，或 232 与 104。`days` 内 `short_only` 是尚未获得 H30 输入的 H15 全正常窗数。周四可行的两政策组合见 `thursday_short_only_pairs`。程序不生成分数，不依据历史标签删去测试分钟。

## 文件记录怎样对应到共同端点

在仓库根目录沿用下述已配置的核心 Python 环境，执行下列命令。第一条不接受参数，仅读固定的四份公开 JSON，输出与[已核结果](../research/2026-12-21-daily-lineage.json)一致。第二条含人工混合标签调换、日期错位和早期时间记录核对。

```bash
python -m tools.data_audit.gate_lineage
python -m pytest -q tests/data_audit/test_gate_days.py tests/data_audit/test_gate_lineage.py tests/data_audit/test_gate_population.py tests/data_audit/test_gate_view.py
```

参照[五日计数和时间边界](../research/2026-12-21-daily-lineage.md)或离线页第六节。先核对 2,099,976 减去 4,133 再减 454 得到 2,095,389 条逐行合格记录。再单独核查 2,439 个日历分钟扣除 10 个跨界无效桶后，2,429 个输入有效分钟中有 2,217 个共同端点。程序成功只表示历史聚合可复核。

## 当前不含未解析记录，历史是否也不含

在仓库根目录运行下列命令。不接受数据路径或额外参数。第一条只读登记的公开汇总，成功时输出[机读报告](../research/2026-12-21-unresolved-occupancy.json)，退出码 0 仅说明复查成功。第二条含人工错位、无效段首、窗口及显示测试。

```bash
python -m tools.data_audit.gate_unresolved
python -m pytest -q tests/data_audit/test_gate_occupancy.py tests/data_audit/test_gate_unresolved.py tests/data_audit/test_gate_population.py tests/data_audit/test_gate_view.py
```

离线页第五节与[历史交叉核查](../research/2026-12-21-unresolved-occupancy.md)使用同一份投影。核对共同测试端点 1,831、当前含码 0 的 987，以及 P_U 高组中当前不含 0 的 9 个分钟。9 个的历史中都含 0。`report_sha256` 校验去掉该字段后按键排序、无空格的紧凑 JSON，文件换行和缩进不参与。P_U 中含 0 的明确攻击与未知各自确数仍为空。

## 验证段的两个 88

查看离线页第二节和[40 个位置的复现说明](../research/2026-12-21-validation-supply.md)。源记录汇总和试点草案要求验证窗口内 31 个标签均正常。发布包的 `validation_current_normal` 只查当前标签。审查回执的 `validation_full_history_normal` 按三种政策另给出整窗正常数。对照时先确认来源和是否共同有效，再核两个计数。

```bash
python -m pytest -q tests/data_audit/test_validation_supply.py tests/data_audit/test_gate_binding.py tests/data_audit/test_gate_binding_integration.py tests/data_audit/test_gate_population.py tests/data_audit/test_gate_trial.py tests/data_audit/test_gate_fixed.py tests/data_audit/test_gate_view.py
```

在七段样例中，验证段下标 9 至 37 的 29 种单点扰动都会让 P_U 整窗正常数为零。人工审查应报告 `validation_normal` 缺项。下标 6 是原有缺口。上述命令不需要真实文件。

## 核对人工时间轴、两个窗口与容量组

在装有核心测试依赖和 CPU PyTorch 的仓库物理根目录执行。若工作树有联接点，使用其实际根目录，保留源文件加载器的保护。以下测试仅用登记的人工源和内存构造样本，输出写入隔离测试目录。

```bash
python -m pytest -q tests/data_audit/test_candidate_release_alignment.py tests/data_audit/test_fixed_reconstruction.py tests/data_audit/test_channel_oracle.py tests/data_audit/test_gate_contrasts.py tests/data_audit/test_gate_population.py
```

先核对[逐值结果和手算例](../research/2026-12-21-candidate-alignment.md)。144 分钟周期样本上两种窗口恰好一致，须结合 185 分钟非周期样本和单点扰动检查。仅在测试进程内做固定权重前向运算，未训练、未增加发布结果包。

## 核对微秒边界和高组门槛

[精度差异及历史版本](../research/2026-12-21-audit-precision.md)列出输入、预期和摘要。下面只运行人工回归。先看 999,999 微秒与 1,000,000 微秒能否正确落在分段点两边，再核对训练门槛为 2 时，恰好等于 2 的测试分钟是否留在普通组。

```bash
python -m pytest -q tests/data_audit/test_c17_improved.py tests/data_audit/test_c17_payload.py tests/data_audit/test_c17_g13u.py tests/data_audit/test_precision_alignment.py
```

## 三种人工结果如何在同一批分钟上核对

先看[五组方法的状态和分母](../research/2026-12-21-fixed-roster.md)。准备仓库的核心测试环境，在根目录执行。第二条命令只向本地当前目录独占写入一份 HTML。若同名文件已存在，保留原文件，换一个新名称。

```bash
python -m pytest -q tests/data_audit/test_ae_binding.py tests/data_audit/test_fixed_oracle.py tests/data_audit/test_gate_fixed.py tests/data_audit/test_fixed_view.py
python -c "from tests.data_audit.fixed_cases import fixed_case; from tools.data_audit.fixed_view import render; c=fixed_case(); p=render(c.raw,c.prepared,dict(if_current=c.package,ae_current=c.current,ae_h30=c.h30)); f=open('demo-fixed.html','xb'); f.write(p.encode('utf8')); f.close()"
```

三份手工分数的页面为 23,076 字节，SHA-256 为 `a6dacd6094398e76489dbc8e5dce1ab619b99457451452eaf4588cb0c2701fc9`。切换 P_U、P_B 和 P_A，核对已评分测试分钟始终是 16，未知数分别是 3、0、0。把上述 `ae_current=c.current` 改为 `ae_current='TIMEOUT'` 并换新输出名，查看缺包原因。其余包的分母不变。两项未支持的状态不可直接覆盖。演示页中所有数字都只用于检查计算。

## 在独立子进程中复验人工链路

在仓库根目录用 Python 3.14 和核心依赖执行 `python -m tools.data_audit.gate_supervisor`。使用系统的可信本地临时目录。不得传入参数。命令只处理既有生成器产生的 176 行人工记录，输出一份有界回执，回收直接子进程，清理自行创建的临时目录。先核对 `pid_matched`、`reaped`、`cleanup` 和 `registered_source_check`。最后一项应为 REJECTED_AS_EXPECTED，说明人工文件不能充当真实来源。详见[独立验算与异常检查](../research/2026-12-21-artificial-rehearsal.md)。

## 从页面读出还差什么

在安装项目核心依赖的 Python 3.14 环境中执行 `python -m tools.data_audit.gate_view --output gate-decisions.html`。页面读取固定聚合、已发布的设计 JSON 和 `gate_design.review()`。基准漂移时拒绝生成。顶部列出研究端点、离线范围、输入、配置、执行和迁移六项待决事项。四阶段源历史共同资格 2,217 分钟，其中测试 1,831。P_U 可判定 1,394 分钟，含 1,128 个正常和 266 个攻击。该示例固定为 P_U，下方切换只改变三口径分日明细。真实模型共同分钟仍为“尚未运行”。

[单次 IF 资源建议和 AE 输入检查](../research/2026-12-21-pilot-budget.md)分开说明历史人工测量、拟议资源限制、接收能力和缺口。程序未强制设置系统配额，单次预算并未批准。

## 检查同一批文件与已保存输出

[五源和分钟包核对说明](../research/2026-12-21-gate-binding.md)给出了人工测试命令和预期结果。先看每个来源的读取回执、时间轴和政策分母，再核保存后的数值派生。缺少原始单遍回执不能用另一份文件或重造的记录补齐。当前没有启用真实任务入口。

## 复查参数草案与分日固定预测

[试点设置、开源依据、分组和三日人工算例](../research/2026-12-21-pilot-design.md)对应第二批工具。运行 `python -m tools.data_audit.gate_design` 仅核对模板、已审聚合和[草案摘要](../research/2026-12-21-pilot-design.json)。输出 PROPOSED_NOT_FROZEN 与 BLOCKED，真实运行和正式结论仍为 NOT_RUN。

复现本轮只需仓库的人工用例。在根目录执行以下命令。第二条只生成三日人工演示页，在可信本地目录独占创建文件，已有同名文件时不会覆盖。

```bash
python -m pytest -q tests/core/test_release_if_breakdown.py tests/core/test_release_if_breakdown_oracle.py tests/data_audit/test_gate_design.py tests/data_audit/test_if_breakdown_cli.py tests/data_audit/test_if_breakdown_view.py
python -c "from tests.core.test_release_if_breakdown_oracle import multi_day_case as sample; from tools.data_audit.if_breakdown_view import render; c=sample(); html=render(c.package,c.pair); f=open('demo-three-days.html','x',encoding='utf8',newline='\n'); f.write(html); f.close()"
```

已有人工分钟包、准备包和 IF 结果包时，可使用 [if_breakdown_cli](../../tools/data_audit/if_breakdown_cli.py)。与旧评价共用绝对目录校验和加载器，额外用保存的预处理参数复算数值、历史、掩码，再核对绑定。不会重新估计训练统计或执行模型。以下两个命令分别向标准输出写 UTF-8 JSON 和 HTML，均不接受输出路径。将大写占位替换为独立人工包的本机绝对目录，路径有空格时加引号。

```bash
python -m tools.data_audit.if_breakdown_cli json --raw-package RAW_DIR --prepared-package PREPARED_DIR --result-package RESULT_DIR
python -m tools.data_audit.if_breakdown_cli html --raw-package RAW_DIR --prepared-package PREPARED_DIR --result-package RESULT_DIR
```

先检查退出码。成功为 0，JSON 上限 131,072 字节，HTML 上限 524,288 字节。用页面底部字节数与摘要核对 JSON 中的 `evaluation_byte_count` 和 `evaluation_sha256`，两者指向同一份原版 v1 评价。不能用扩展 JSON 或 HTML 自身的哈希替代。失败为 2，不使用残缺输出。错配时先核对输入来源，关闭输出管道的异常只保留安全错误码。

请勿向这些命令提供真实载荷或未获准处理的产物。完整回放仅说明保存的上游输入、参数和派生值相符，无法认证原始数据或实际模型执行。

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
