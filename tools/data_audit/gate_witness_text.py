"""Optional static check of two specific upstream texts. No network or code execution.

Call verify(registry_bytes, documentation_bytes) on unmodified UTF-8 Git blob
contents. Neither the offline summary nor its renderer needs these texts.
"""
import ast
from hashlib import sha256
import re

from traffic_anomaly.release_minute_contract import _same

from . import gate_witness
from .gate_rule_calls import _constant

_REGISTRY = 'f7f0d1a360111c087e026561013f287753962790b9b0c0975c075a88e3c97f4d'
_DOCUMENT = '4b49b51ee7d2a2b05a6255a126c89cfe3f2a8cb5de20e94f9d4c3b6eaa3ea4cc'
_ERROR = 'GATE_WITNESS_TEXT_MISMATCH'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _decode(content, digest):
    _require(type(content) is bytes and 0 < len(content) <= 65536 and sha256(content).hexdigest() == digest)
    return content.decode('utf8')


def _keyword(call, key):
    matches = [item.value for item in call.keywords if item.arg == key]
    _require(len(matches) == 1)
    return matches[0]


def _record(call, kind):
    _require(isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == kind)
    _require(len(call.args) == int(kind == 'DataFile'))
    name = _keyword(call, 'name') if kind == 'Archive' else call.args[0]
    return dict(name=_constant(name, str), bytes=_constant(_keyword(call, 'size'), int),
                sha256=_constant(_keyword(call, 'sha256'), str))


def _registry(text):
    tree = ast.parse(text)

    def target(name):
        matches = [s.value for s in tree.body if isinstance(s, ast.Assign) and len(s.targets) == 1
                   and isinstance(s.targets[0], ast.Name) and s.targets[0].id == name]
        _require(len(matches) == 1)
        return matches[0]

    dataset, days = target('CICIDS2017'), target('_CICIDS_DAYS')
    _require(isinstance(dataset, ast.Call) and isinstance(dataset.func, ast.Name)
             and dataset.func.id == 'Dataset' and isinstance(days, ast.Tuple))
    files = _keyword(dataset, 'files')
    _require(isinstance(files, ast.Name) and files.id == '_CICIDS_DAYS')
    archive = _keyword(dataset, 'archive')
    records = [_record(archive, 'Archive')] + [_record(day, 'DataFile') for day in days.elts]
    return _constant(_keyword(archive, 'url'), str), _constant(_keyword(dataset, 'checked'), str), records


def _number(text):
    _require(re.fullmatch('[0-9]{1,3}(,[0-9]{3})*', text))
    return int(text.replace(',', ''))


def _documentation(text, fields):
    lines = text.splitlines()

    def row(number):
        return [s.strip() for s in lines[number-1].strip('|').split('|')]

    objects = []
    for i in range(101, 107):
        name, size, digest = row(i)
        objects.append(dict(name=name.strip('`'), bytes=_number(size), sha256=digest.strip('`')))
    _require(fields['checked'] in lines[95] and _same(objects, fields['objects']))
    for i, key in ((224, 'rows'), (225, 'attempted_to_benign'), (228, 'nonfinite_cells')):
        _require(_same(_number(row(i)[1].split()[0]), fields[key]))
    classes = {}
    for i in range(234, 250):
        label, before, _ = row(i)
        if label == 'Benign (incl. relabelled "Attempted")':
            label = 'BENIGN_WITH_ATTEMPTED'
        _require(label not in classes)
        classes[label] = _number(before)
    _require(_same(classes, fields['classes']))


def verify(registry_bytes, documentation_bytes):
    """Compare the pinned excerpts only. File paths and data objects are not inputs."""
    try:
        registry = _decode(registry_bytes, _REGISTRY)
        document = _decode(documentation_bytes, _DOCUMENT)
        fields = gate_witness.read_fields()
        url, checked, records = _registry(registry)
        _require(url == fields['distributor_url'] and checked == fields['checked']
                 and _same(records, fields['objects']))
        _documentation(document, fields)
    except (OSError, TypeError, ValueError, SyntaxError, LookupError, AttributeError, RecursionError):
        raise ValueError(_ERROR) from None
