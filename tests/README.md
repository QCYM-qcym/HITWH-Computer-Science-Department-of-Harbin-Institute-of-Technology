# 测试

修订2026-10-11。当前可运行的是仓库维护工具测试，运行`python -X utf8 -m unittest discover -s tests/repository -p "test_*.py"`。这些测试覆盖进度生成、证据校验及暂存区契约，不能计入研究/模型/系统验收；这里的命令仅覆盖 main 的维护工具。

后续重点覆盖时间切分、当前分钟先评分再更新、窗口断点、标签隔离、训练/校准/测试边界、模型重载和页面/命令行结果一致性。工程分支已完成[合成联调测试](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/project/W0-SYNTHETIC-INTEGRATION-2026-10-21.md)，真实数据综合验收仍未运行。
