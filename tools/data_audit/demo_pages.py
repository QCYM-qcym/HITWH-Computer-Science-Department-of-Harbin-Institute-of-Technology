"""Assemble an offline, read-only guide to the published audit and fixed demo."""
import base64
from hashlib import sha256
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from traffic_anomaly.release_model_inputs import pair_release_model_inputs

from . import fixed_view, gate_view, if_breakdown_view

_STYLE = """
main { max-width: 920px }
h2 { line-height: 1.5 }
a { color: var(--blue); text-underline-offset: 4px }
a:focus-visible { outline: 3px solid #bd7733; outline-offset: 4px }
details { font-size: .84rem; margin-top: 12px; color: var(--muted) }
summary { cursor: pointer }
code { overflow-wrap: anywhere }
footer { color: var(--muted); font-size: .9rem }
@media print { section { break-inside: avoid } }
"""


def _card(name, content, heading, explanation):
    return f"""<section>
<h2><span>{name[:2]}</span><a href="{name}">{heading}</a></h2>
{explanation}
<details><summary>核对页面文件</summary><p>{name}</p><code>SHA-256　{sha256(content).hexdigest()}</code></details>
</section>"""


def _index(cards):
    css = gate_view._stylesheet() + _STYLE
    digest = base64.b64encode(sha256(css.encode()).digest()).decode('ascii')
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>数据准入与人工回放</title><style>{css}</style></head>
<body><main>
<header>
<div class="mast"><b>流量异常检测</b><span>S2　·　离线复核</span></div>
<div class="headline"><h1>数据准入与人工回放</h1><strong class="status">Data Gate　BLOCKED</strong></div>
<p>先看第 1 页已有数据能回答什么。第 2、3 页换用同一批人工样例，检查计算和展示。两批数字不能合并。</p>
<p>点击标题进入，使用浏览器返回键回到这里。</p>
</header>
{cards}
<footer>本轮未训练真实模型，未评分或校准真实数据，正式对照尚未开展。请将四份 HTML 放在同一目录。</footer>
</main></body></html>
""".encode()


def build(raw, prepared, forest, current, history) -> bytes:
    """No file writes, network access or user-supplied paths. Return four fixed pages."""
    slots = dict(if_current=forest, ae_current=current, ae_h30=history)
    comparison = fixed_view.render(raw, prepared, slots, require_demo=True)
    source = gate_view.render().encode()
    days = if_breakdown_view.render(forest, pair_release_model_inputs(raw, prepared)).encode()
    pages = {
        '01-source.html': source,
        '02-days.html': days,
        '03-compare.html': comparison.encode(),
    }
    cards = [
        _card('01-source.html', source, '为什么有 1,831 个测试分钟，还不能算误报率？', """
<p><b>已审数据的汇总</b>　七个区段覆盖训练、验证、独立校准与四天测试。P_U 口径下有 1,128 个正常候选、266 个攻击和 437 个未知。它们具备连续历史，尚无真实模型预测。</p>
<p>在第 7 节展开周五 14:24，查看不同口径如何解释前 7 分钟出现的尝试记录。不能按测试标签删除历史。</p>"""),
        _card('02-days.html', days, '没有能评分的正常候选时，误报率怎么写？', """
<p><b>人工孤立森林预测</b>　查看逐日分母和跨午夜片段。分母为零时显示“不可评价”。命中片段中的一分钟，不给其余分钟补记命中。</p>
<p>第 2、3 页共用 78 个测试分钟，其中 62 个未评分，留下 16 个。P_U 下 3 个标签未知，误报和漏报分母分别为 6 和 7。</p>"""),
        _card('03-compare.html', pages['03-compare.html'], '同一次报警为什么可以是误报，也可以是命中？', """
<p><b>人工孤立森林与两种自编码器预测</b>　在第 3 节看下标 137，分数恰好等于阈值时不报警。再看下标 143，保持预测不动，按三种口径核对同一报警。</p>
<p>这些分数均为人工给定。H15 和容量对照尚缺发布接口，不能据此为五组方法排名。</p>"""),
    ]
    output = BytesIO()
    with ZipFile(output, 'w') as archive:
        for name, content in {'index.html': _index('\n'.join(cards)), **pages}.items():
            entry = ZipInfo(name)
            entry.create_system = 3
            archive.writestr(entry, content, compress_type=ZIP_DEFLATED)
    return output.getvalue()
