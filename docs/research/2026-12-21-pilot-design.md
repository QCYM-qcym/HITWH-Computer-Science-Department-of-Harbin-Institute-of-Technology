# 有限试点参数草案和固定预测复核

2026-12-21，S2，Data Gate **BLOCKED**。本文对照[开题报告 V0.40](../reports/开题报告-V0.40-公开文本.md)的隔离森林基线、当前与历史输入比较、同宽与近参数量对照，补齐[有限试点草案 §5](2026-10-30-limited-pilot-proposal.md)的待议数值和人工验算。**只有工程模板和人工算例。** D1–D4 仍待决定，D5–D6 未获批准，尚无真实模型共同分钟或误报漏报结果。

## 先确定可比较的人口

1. 采用[已复核的七段时间轴](2026-12-21-gate-readiness.md)作为候选。左闭右开，按源钟面、完成时间代理聚合，保留未解析协议通道。三种标签解释只改变同一批预测的评价口径，建议 P_U 作主口径，P_B 和 P_A 全报。禁止按测试效果选口径。
2. 在同段连续、含当前及此前 30 个分钟全为拟合政策正常的训练资格上，按列 log1p 后拟合均值和总体标准差，常数列缩放为 1。历史特征使用此前 15 或 30 个输入的中位数和 MAD，分母另加 0.000001。当前不进自己的历史，段界、缺口或无效输入重置。该常数沿用人工模板，尚无真实数值稳定性证据。
3. 训练、校准分别在各自的完整正常历史和共同数值资格上进行。所有对照共享最终可比较分钟，并另报方法失败和损失。原始资格 150/88/148/1,831 仅为四段供应。不同模型各用独立校准段正常分数的线性 Q99，严格大于才报警。验证段无攻击，不用它或测试预测搜索参数。
4. 预处理拟合资格与模型训练资格可能不同。在[人工溢出反例](../../tests/core/test_release_if_breakdown_oracle.py)中，前者有 6 项，后者有 5 项。把前者当成后者会把正常分组 Q90 从 1 改为 4。若资格改变，须报告差异，不得用 150 代替模型的实际训练分钟数。

## 拟议固定配置

[机器可读清单](2026-12-21-pilot-design.json)由[只读检查](../../tools/data_audit/gate_design.py)直接调用项目现有参数解析器。下面列出可复用的模板和仍缺的路径。沿用小规模工程配置便于先复查实现，不能据此声称参数最优或足以收敛。此清单不接受输入路径，不向运行器传参。

| 拟议对照 | 输入和设置 | 已保存输入的现状 |
|---|---|---|
| 隔离森林 | 当前 13 维，16 棵树，拟议每树 32 个训练分钟，全部特征，无放回，单作业，种子 42 | 可核对 current13。工程函数按 min(32, N) 取样，若真实训练不足 32 应停下重审，不默改计划 |
| 当前 AE | 13 → 8 → 3 → 8 → 13，288 个参数 | 有 current13 工程接口 |
| 历史 AE | 26 → 8 → 3 → 8 → 26，509 个参数 | H30 有 h30_26。H15 有输入和人工模板，当前发布模型接口缺失 |
| 当前 AE 容量对照 | 13 → 14 → 3 → 14 → 13，492 个参数 | 旧版仅限指定人工数据。与 509 相差 17，不能认定学习能力相等 |

隔离森林直接沿用 [scikit-learn IsolationForest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html) 的负 score_samples 方向，contamination 为 auto，最终报警门槛仍由独立 Q99 决定。AE 隐层用 ReLU，输出为线性层，在 CPU 上以 float32 全批量训练 5 轮，不打乱，种子 42。按 [PyTorch Linear](https://docs.pytorch.org/docs/2.16/generated/torch.nn.Linear.html) 的权重与偏置计数，使用 [Adam](https://docs.pytorch.org/docs/2.16/generated/torch.optim.Adam.html)，学习率 0.001，两个衰减系数为 0.9、0.999，优化器 epsilon 为 1e-8，权重衰减为零，关闭 AMSGrad。按通道等权计算 float64 重构均方误差。

运行 `python -m tools.data_audit.gate_design` 可复核清单。检查先核对来源摘要，再复用[预处理](../../src/core/traffic_anomaly/release_inputs.py)、[隔离森林](../../src/core/traffic_anomaly/release_iforest.py)、[AE](../../src/core/traffic_anomaly/release_autoencoder.py)和[旧人工模板](../../src/core/traffic_anomaly/candidate_ae_profiles.py)。摘要覆盖除 design_sha256 自身外的完整 JSON，键排序、紧凑分隔、UTF-8 编码。工程默认漂移必须报错，后续调整另开版本。真实执行预算为 null，不能用工程上限顶替研究决定。

## 对一个已保存结果的复核

[复查指南](../guides/data-gate-review.md)给出运行方法。先验证原 v1 评价和三份包的身份，沿用原混淆计数、分母与空值规则。按源日期核对未评分、未知、正常、攻击四组计数。分日比率不可直接平均。把正常候选按训练共同正常分钟的原始完成记录数分组，严格大于 Q90 才进高组。Q90 分组和 Q99 报警各用各的样本。

- [Python statistics.quantiles](https://docs.python.org/3.14/library/statistics.html#statistics.quantiles) 的 inclusive 线性十分位与原审计对照了 1,616 组人工整数向量。独立验算复用 [NumPy quantile](https://numpy.org/doc/stable/reference/generated/numpy.quantile.html) 和 [scikit-learn confusion_matrix](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.confusion_matrix.html)，空日单独校验全零计数和不可评价原因。
- 复用 [episodes](../../src/core/traffic_anomaly/evaluation/episodes.py) 在各段内合并连续攻击，非攻击、未知、分钟缺口和段界断开。午夜本身不截断片段。按全评分、部分评分、全未评分分别计数，部分评分时只描述可见部分。单个报警不改写其他分钟。现有输入只保存政策标签，无法从中还原原始攻击类别。
- 三日人工样例共有 78 个测试分钟，16 个有预测，62 个无预测。P_U 有 6 个正常、7 个攻击和 3 个未知。人为设置的报警给出 2 个误报和 5 个漏报。7 个攻击片段中，2 个完整评分、2 个部分评分、3 个未评分。前两组各有 1 个未报警。**这是手填分数的核算例，不能写入论文实验结果。**

## 仍须解决

本轮只验一份已保存的隔离森林格式结果，不能证明实际运行过模型。分组、片段、尾部已有人工验算，攻击原类、真实五源逐文件行数与产物的贯通、跨模型最终共同资格、H15 和近参数量发布接口仍缺独立验证。下一步先比对单遍读取记录与已审五份来源，再做版本隔离的工程验证。真实操作按[研究决定表](2026-12-21-gate-readiness.md)逐项判定。
