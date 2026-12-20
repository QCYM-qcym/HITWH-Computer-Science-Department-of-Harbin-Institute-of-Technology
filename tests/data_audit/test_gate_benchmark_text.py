"""Tiny artificial reports only. No external document in the repository."""
from hashlib import sha256
import json

import pytest

from tools.data_audit import gate_benchmark as check, gate_benchmark_text as audit


def _documents(monkeypatch):
    script = b'raise RuntimeError("Never execute this program")'
    raw = b'{"script_sha256":"reported","input_directory":"private"}'
    note = b'Recorded digest reported'
    monkeypatch.setattr(check, '_SOURCES', [(str(i), len(b), '', sha256(b).hexdigest())
                                           for i, b in enumerate([script, raw, note])])
    monkeypatch.setattr(check, 'read_fields', lambda: dict(reported_script_sha256='reported'))
    monkeypatch.setattr(check, '_bind', lambda facts: False)
    return script, raw, note


def test_documents_are_only_compared_as_bytes_and_json(monkeypatch):
    documents = _documents(monkeypatch)
    seen = []
    monkeypatch.setattr(audit, '_compare', lambda data, facts: seen.append(data['script_sha256']))
    assert audit.verify(*documents) is None and seen == ['reported']


@pytest.mark.parametrize('i', [0, 1, 2])
def test_digests_checked_before_parse(monkeypatch, i):
    docs = list(_documents(monkeypatch))
    docs[i] = bytes(len(docs[i]))
    monkeypatch.setattr(json, 'loads', lambda _: pytest.fail('must check all three before parsing'))
    with pytest.raises(ValueError, match='^GATE_BENCHMARK_TEXT_MISMATCH$'):
        audit.verify(*docs)


def test_allow_only_exact_byte_inputs(monkeypatch):
    docs = list(_documents(monkeypatch))
    docs[2] = bytearray(docs[2])
    with pytest.raises(ValueError, match='^GATE_BENCHMARK_TEXT_MISMATCH$'):
        audit.verify(*docs)


def test_sparse_and_detail_checks_do_not_include_examples():
    facts = check.read_fields()
    day = facts['daily'][0]
    columns = facts['numeric_columns']
    exceptions = facts['exception_columns']
    stats = {k: dict.fromkeys(exceptions, 0) for k in columns}
    for k, v in day['fields'].items():
        stats[k].update(v, examples=['private'])
    source = {k: day[k] for k in day if k not in ('fields', 'exceptions')}
    source['numeric'] = stats
    # The excerpt records some exact whole extrema without the trailing .0.
    stats['Protocol']['min'] = 0.0
    audit._day(source, day, columns, exceptions)
    stats['Protocol']['min'] = False
    with pytest.raises(ValueError):
        audit._day(source, day, columns, exceptions)
    stats['Protocol']['min'] = 0.5
    with pytest.raises(ValueError):
        audit._day(source, day, columns, exceptions)
    stats['Protocol']['min'] = 0
    audit._day(source, day, columns, exceptions)
    stats['id']['missing'] = 1
    with pytest.raises(ValueError):
        audit._day(source, day, columns, exceptions)
    stats['id']['missing'] = 0
    stats['Fwd Header Length']['max'] += 1
    with pytest.raises(ValueError):
        audit._day(source, day, columns, exceptions)
