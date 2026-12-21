# 一微秒能否改变样本分段

2026-12-21，S2。**可以。** 人工样本表明，十进制计算精度被调用方调低时，旧审计器可能把一条记录挪入下一分钟。若这个时刻恰好是分段点，记录会被判为跨段。新代码统一处理时间和整数计数的精度。Data Gate 仍为 BLOCKED。

## 先保留反例

| 测试输入 | 旧实现的现象 | 修复后和对应证据 |
|---|---|---|
| 00:39:59 开始，持续 999,999 微秒，00:40 换段 | 在三位十进制有效数字下，乘 1 也可能舍入为 1,000,000。开启非精确运算异常时还会误拒 | 最后一个微秒仍属于前段。另一个持续 1,000,000 微秒的样例确实跨段。[源值和分段回归](../../tests/data_audit/test_c17_payload.py) |
| 边界带第七位非零小数，或携带不足一秒的时区偏移 | 通用 ISO 解析可能截短或将小数偏移归为零 | ISO 入口明确拒绝超过六位小数和带小数的时区偏移。兼容既有源钟面、Z 和整零偏移。[时钟与单位测试](../../tests/data_audit/test_c17_improved.py) |
| 训练有效记录数为九个 1 和一个 11，测试记录数为 2、3 | 旧 G12 及早期结构工具按二进制小数插值得 1.9999999999999964，错误地把 2 也归入高组。G13U 旧路径在默认十进制精度下可算对，但会受调用方精度影响 | 三条人口核查路径都得到 2，只有 3 严格超过门槛。计数为 2 时归普通组。无训练资格仍为空 |
| 人工桶时长为 1、3 微秒，另一桶为 0、1 微秒 | 先换成浮点秒再插值，中位数与 P95 可能和发布路径相差一个浮点间隔 | 先在整数微秒上插值，再换单位。两例分别得 0.000002 秒和 0.00000095 秒。[13 项特征与 Q90 交叉核对](../../tests/data_audit/test_precision_alignment.py) |

早期结构工具允许能精确表示为整数微秒的小数秒。G12 和 G13U 的已登记源值要求在原单位上就是整数。这两个入口各自保留原先的输入约束。极大指数先检查范围，避免扩展成巨型整数。微秒以下的非整值拒绝。所有测试数据由本地人工生成。

## 直接复用了什么

- [Python Decimal](https://docs.python.org/3.14/library/decimal.html) 的十进制元组可以保留原始数字与指数。转换单位只移动指数，微秒原值直接保留。源值检查中用局部上下文隔离无效输入的标志。
- [Python Fraction](https://docs.python.org/3.14/library/fractions.html) 使用分位数的十进制字符串构造精确比值。共用[一个整数插值函数](../../tools/data_audit/c17_improved.py)，沿用[发布实现](../../src/core/traffic_anomaly/_release_minutes.py)的先插值后换单位次序。独立的 [IF 高组功能](../../src/core/traffic_anomaly/release_if_breakdown.py)继续使用标准库 inclusive 十分位作为对照。
- [datetime 的 ISO 解析](https://docs.python.org/3.14/library/datetime.html#datetime.datetime.fromisoformat)支持的范围较宽。本项目的审计精度最多到微秒，先检查原文精度再调用解析器。该检查不能认证真实时区、采集精度或可用时间。

## 历史能否照用

原 [G13U 结果](2026-10-24-c17-g13u-audit.json)和[配置](2026-10-24-c17-g13u-config.json)保留原样。配置为整数微秒和显式六位时间格式，七个候选分段通过新解析检查。历史 G13U 供给审计没有生成时长特征矩阵。无法由人工反例认定历史真实结果受影响，也没有在新版本上重跑真实载荷，故不声称新旧真实结果完全一致。

在[修复前提交](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/e7418cf3a86f4fb096a9bbcf86aacb0b0d4d4c05)可找到原工具。逐文件的 LF 规范化 SHA-256 与旧审计清单相符。今后复查应记录工具版本，避免拿新版输出替代旧快照。

| 工具 | 历史版本 SHA-256 | 本次修复版 SHA-256 |
|---|---|---|
| c17_improved.py | `fa0dd43da38d6e8f91830985557798bad2bab3c125daf3385d101bfefba78b17` | `2e215df80a1011f58aaee017a20ac9bc93f794cb8afb41bbc2432a03c23ff319` |
| c17_payload.py | `6c8271c9de91b96a8cc6779a53a09c3412e86ea15435cfaaf3a9f795573d8f6d` | `c3f3d0772e21cb39d030ad06e516bdbf93aa5483a5a319f27e8e43fdf76028f9` |
| c17_g13u.py | `2ec9afe5aaf0ddc8c53d819d293d83541d94b702a10d59f63d3d0be429b845c9` | `7cdc3350e193348ad47a584878a91cd34fe0e9bc97500c32ee7bd56035224275` |

## 来源与许可还查了哪里

[KU Leuven 的论文档案](https://lirias.kuleuven.be/3966612)列明论文 DOI 10.1109/CNS56114.2022.9947235，所见记录未提供与本 ZIP 绑定的生成清单。按论文关联标识符查 DataCite、按 ZIP 全名查 Zenodo，未找到能据此确认 ZIP 校验值和修订标签许可的记录。[作者名下查到的海报](https://zenodo.org/records/7068716)不能替代对应数据工件。[出版商页面](https://ieeexplore.ieee.org/document/9947235)受脚本验证限制，机构数据仓库接口返回 HTML，Crossref 超时。这些渠道均不能据此判断不存在相关工件。

[前次核对](2026-12-21-gate-source-review.md)的版本匹配、标注频数和使用范围仍适用。未获取新载荷或联系作者。修复只增强分段、字段和计数的一致性。缺少生成绑定、最终标签方案及研究切分等条件仍按[分项准入](../project/DATA-GATE-2026-10-21.md)处理。

## 复查时发现的 CSV 解析与文件身份差异

2026-12-21 在[合成数据回归](../../tests/data_audit/test_c17_payload.py)中观察到一次等长标签改写漏检。原工具按文件大小、时间戳和文件标识检查前后变化，再从路径计算最终 SHA-256。如果 CSV 解析结束后、计算摘要前，内容等长改写且文件时间保持不变，旧标签统计可能配上新字节摘要。将旧时间显式写回的人工用例可稳定复现。

[首遍读取](../../tools/data_audit/c17_payload.py)现在沿用[发布读入器](../../src/core/traffic_anomaly/_release_file_reader.py)在解码前逐块更新摘要的处理方式，复用标准库 [FileIO.readinto](https://docs.python.org/3.14/library/io.html#io.FileIO.readinto)、缓冲读取与文本解码。已解析字节的摘要还必须与原有最终复读的摘要相等。保留 BOM、CRLF、中文和带引号换行的跨缓冲区测试。没有增加文件遍历次数。

在[两种分钟审计的人工用例](../../tests/data_audit/test_c17_g13u.py)中，分别模拟前后复读结果相同、解析时却读到另一个等长字节流的情形。用文件里已有的一行替换另一行，单查每行是否在索引里无法识别。修复前两条路径都接受。现在 G12 与 [G13U](../../tools/data_audit/c17_g13u.py) 都要比对实际解析的字节摘要和首遍登记摘要。两条路径均拒绝该反例。文件静态检查和原有复读仍然保留。

| 2026-12-21 解析一致性修订 | LF 规范化 SHA-256 |
|---|---|
| c17_payload.py | `11d9e3e6b5548dd17b5c9a7c0010a7a3c6e3fe829935e829945accdc55a807ec` |
| c17_g13u.py | `8bbe843dcb9a030f0374fa90cc3fd3541ab3a0499955d898376ca65dd2528072` |

这一检查约束已读到的字节，不能证明整个执行期间文件从未改变。本次没有重新读取真实 CSV 或索引，无法判断旧审计是否遇到过同样的情况。原记录与研究状态保持不变。
