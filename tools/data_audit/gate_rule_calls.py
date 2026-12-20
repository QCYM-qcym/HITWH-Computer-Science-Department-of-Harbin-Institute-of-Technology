"""Read boundary literals from the two reviewed labelling notebook layouts.

The caller binds the published Git blobs and checks the projections. This
parser checks only the supported static call syntax. It does not evaluate
code, resolve selectors, establish runtime behavior or assign flow labels.
"""
from __future__ import annotations

import ast
from datetime import date, timedelta

from traffic_anomaly import _release_csv as csv


_ERROR = 'GATE_RULE_CALLS_MISMATCH'
_NAME = 'label_flows'
_DAYS = ('tuesday', 'wednesday', 'thursday', 'friday')
_PARAMS = ('df', 'label', 'attack_start_time_nanoseconds', 'attack_end_time_nanoseconds',
           'src_ip_list', 'dst_ip_list', 'src_port_list', 'dst_port_list',
           'additional_filters', 'attempted_category', 'payload_filter')
_DAY_NS = 86400 * 10**9


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _constant(node, kind):
    _require(isinstance(node, ast.Constant) and type(node.value) is kind)
    return node.value


def _defaults(definition):
    args = definition.args
    _require(not definition.decorator_list and not args.posonlyargs and not args.vararg
             and not args.kwonlyargs and not args.kwarg and tuple(x.arg for x in args.args) == _PARAMS
             and len(args.defaults) == 7)
    for default in args.defaults[:4]:
        _constant(default, type(None))
    filters, category, payload = args.defaults[4:]
    _require(isinstance(filters, ast.List) and not filters.elts
             and isinstance(category, ast.UnaryOp) and isinstance(category.op, ast.USub)
             and _constant(category.operand, int) == 1 and _constant(payload, bool) is False)


def _literal_list(node):
    # Opaque selector parameters. Inspect AST shape only, never their contents.
    _require(isinstance(node, ast.List) and node.elts and all(isinstance(x, ast.Constant) for x in node.elts))


def _field(node, frame):
    _require(isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
             and node.value.id == frame and isinstance(node.slice, ast.Constant))


def _predicate(node, frame):
    """Only a literal list of known predicate shapes can set the presence flag."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        _predicate(node.operand, frame)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr)):
        _predicate(node.left, frame)
        _predicate(node.right, frame)
    elif isinstance(node, ast.Compare):
        _require(len(node.ops) == 1 and isinstance(node.ops[0], (ast.Eq, ast.Lt, ast.LtE, ast.Gt, ast.GtE))
                 and isinstance(node.comparators[0], ast.Constant))
        _field(node.left, frame)
    else:
        _require(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and node.func.attr == 'isin' and len(node.args) == 1 and not node.keywords)
        _field(node.func.value, frame)
        _literal_list(node.args[0])


def _project(node, index):
    day = _DAYS[index]
    frame = day + '_df'
    _require(len(node.args) == 6 and isinstance(node.args[0], ast.Name) and node.args[0].id == frame)
    label = _constant(node.args[1], str)
    start, end = (_constant(x, int) for x in node.args[2:4])
    stamp = (date(2017, 7, 4) - date(1970, 1, 1)) + timedelta(days=index)
    _require(start <= end and start // _DAY_NS == end // _DAY_NS == stamp.days)
    for selector in node.args[4:]:
        _literal_list(selector)
    kw = {item.arg: item.value for item in node.keywords}
    _require(len(kw) == len(node.keywords) and kw.keys() <= set(_PARAMS[6:]))
    for key in ('src_port_list', 'dst_port_list'):
        if key in kw:
            _literal_list(kw[key])
            _require(all(type(x.value) is int for x in kw[key].elts))
    additional = 'additional_filters' in kw
    if additional:
        filters = kw['additional_filters']
        _require(isinstance(filters, ast.List) and len(filters.elts) == 1)
        _predicate(filters.elts[0], frame)
    category = _constant(kw['attempted_category'], int) if 'attempted_category' in kw else -1
    payload = _constant(kw['payload_filter'], bool) if 'payload_filter' in kw else False
    _, attempted, attack, error = csv._labels(label, str(category))
    _require(error is None and (attempted or attack) and payload == (category == 0)
             and payload == ('payload_filter' in kw))
    return [day, label, str(category), str(start), str(end), int(payload), int(additional)]


def _cell(cell, index):
    _require(type(cell) is dict and cell['cell_type'] == 'code')
    source = cell['source']
    _require(type(source) is list and len(source) <= 256 and all(type(s) is str for s in source)
             and sum(map(len, source)) <= 16384)
    tree = ast.parse(''.join(source), mode='exec')
    definitions = []
    direct = []
    for item in tree.body:
        if isinstance(item, ast.FunctionDef) and item.name == _NAME:
            definitions.append(item)
        if isinstance(item, ast.Expr) and isinstance(item.value, ast.Call):
            func = item.value.func
            if isinstance(func, ast.Name) and func.id == _NAME:
                direct.append(item.value)
    _require(len(definitions) == int(index == 1))
    if definitions:
        _defaults(definitions[0])
    # Reject nested calls, shadowing, aliases and qualified lookalikes, even if
    # the number of direct calls would otherwise satisfy the per-day checks.
    allowed = {call.func for call in direct}
    for item in ast.walk(tree):
        if isinstance(item, ast.Name) and item.id == _NAME:
            _require(item in allowed)
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and item.name == _NAME:
            _require(item in definitions)
        if isinstance(item, ast.Attribute):
            _require(item.attr != _NAME)
        if isinstance(item, ast.alias):
            _require(item.name != _NAME and item.asname != _NAME)
        if isinstance(item, ast.arg):
            _require(item.arg != _NAME)
    if 3 <= index <= 6:
        _require(len(direct) in ((6,), (19, 20), (18,), (7,))[index - 3])
    else:
        _require(not direct)
    return [_project(call, index - 3) for call in direct]


def extract(notebook) -> list[list]:
    """Return only day, label, category, decimal nanoseconds and two flags."""
    try:
        _require(type(notebook) is dict and type(notebook['nbformat']) is int and notebook['nbformat'] == 4
                 and type(notebook['cells']) is list and len(notebook['cells']) == 8)
        return [row for i, cell in enumerate(notebook['cells']) for row in _cell(cell, i)]
    except (SyntaxError, ValueError, KeyError, TypeError, IndexError, RecursionError, ArithmeticError):
        raise ValueError(_ERROR) from None
