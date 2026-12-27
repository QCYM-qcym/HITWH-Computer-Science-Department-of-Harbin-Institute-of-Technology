# 程序源码

当前分支保留文档入口。请从[工程快照](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/tree/df11af00e3abb5a3ff3fa2d385987e8eae21755c/src)查看代码，按[合成联调指南](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/blob/df11af00e3abb5a3ff3fa2d385987e8eae21755c/docs/guides/quickstart.md)运行。

- `core/`：数据适配、特征处理、检测器、时间窗口、评分及评价；共享于命令行与服务。
- `backend/`：任务管理、结果查询和API契约。
- `frontend/`：任务提交、方法比较、报警回放与字段展示。

每个模块建立入口、依赖和最小运行说明。先完成数据审计和最小检测闭环，再接入页面。
