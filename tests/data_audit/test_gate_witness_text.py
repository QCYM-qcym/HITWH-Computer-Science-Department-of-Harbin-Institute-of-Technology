"""Small invented metadata fixtures, never upstream code or real inputs."""
from hashlib import sha256

import pytest

from tools.data_audit import gate_witness_text as excerpt


_REGISTRY = """
_CICIDS_DAYS = (
    DataFile('a.csv', size=1_200, sha256='first'),
    DataFile('b.csv', size=25, sha256='second'),
)
CICIDS2017 = Dataset(
    files=_CICIDS_DAYS,
    archive=Archive(url='local',name='x.zip',size=300,sha256='top'),
    checked='2026-10-30')
raise AssertionError("Never execute any code from a document")
"""


def test_registry_reads_only_literals_and_preserves_member_order():
    assert excerpt._registry(_REGISTRY) == (
        'local', '2026-10-30', [
            dict(name='x.zip', bytes=300, sha256='top'),
            dict(name='a.csv', bytes=1200, sha256='first'),
            dict(name='b.csv', bytes=25, sha256='second')])


@pytest.mark.parametrize('old,new', [
    ('size=25', 'size=True'), ('size=25', 'size=25.0'), ('size=25', 'size=25,size=25'),
    ('size=25', 'size=5*5'), ('size=25', 'size=int("25")'), ('size=25', 'size=n'),
    ('DataFile(', 'alt.DataFile('), ('name=', 'other='), ('files=_CICIDS_DAYS', 'files=another'),
    ('_CICIDS_DAYS =', '_CICIDS_DAYS = ()\n_CICIDS_DAYS ='),
])
def test_unexpected_constructors_and_indirect_values_fail(old, new):
    with pytest.raises(ValueError):
        excerpt._registry(_REGISTRY.replace(old, new))


@pytest.mark.parametrize('item', ['1,0', '１', '0.5', '-1', 'True', '2,000.0', '1,234,56', '1_000'])
def test_markdown_counts_must_be_ascii_grouped_integers(item):
    with pytest.raises(ValueError):
        excerpt._number(item)


@pytest.mark.parametrize('bad', [b'', b'untrusted', None, 'not bytes', b'x' * 65537],
                         ids=('empty', 'unregistered', 'null', 'str', 'oversize'))
def test_bytes_checked_before_parsing_either_source(bad, monkeypatch):
    def stop(*args):
        pytest.fail('unverified text reached the parser')

    monkeypatch.setattr(excerpt, '_registry', stop)
    with pytest.raises(ValueError, match='^GATE_WITNESS_TEXT_MISMATCH$'):
        excerpt.verify(bad, b'untrusted')


def test_wrong_document_rejected_before_valid_registry_is_parsed(monkeypatch):
    raw = _REGISTRY.encode()
    monkeypatch.setattr(excerpt, '_REGISTRY', sha256(raw).hexdigest())
    monkeypatch.setattr(excerpt, '_registry', lambda text: pytest.fail('unexpected parse'))
    with pytest.raises(ValueError, match='^GATE_WITNESS_TEXT_MISMATCH$'):
        excerpt.verify(raw, b'invalid')


@pytest.mark.parametrize('mismatch', [None, 'size', 'duplicate', 'class', 'attempts', 'cells'])
def test_markdown_uses_original_column_counts_not_cleaned_values(mismatch):
    lines = [''] * 249
    lines[95] = 'measured on 2001-01-01'
    objects = []
    for i in range(6):
        lines[100+i] = f'| file-{i} | 1,200 | hex-{i} |'
        objects.append(dict(name=f'file-{i}', bytes=1200, sha256=f'hex-{i}'))
    lines[223], lines[224], lines[227] = '| All | 16 |', '| Attempts | 3 |', '| Replaced | 2 values |'
    labels = ['BENIGN_WITH_ATTEMPTED', *(f'kind-{i}' for i in range(15))]
    for i, label in enumerate(labels):
        name = label if i else 'Benign (incl. relabelled "Attempted")'
        lines[233+i] = f'| {name} | 1 | 0 |'
    fields = dict(checked='2001-01-01', objects=objects, classes=dict.fromkeys(labels, 1),
                  rows=16, attempted_to_benign=3, nonfinite_cells=2)
    if mismatch is None:
        excerpt._documentation('\n'.join(lines), fields)
        return
    if mismatch == 'size':
        objects[-1]['bytes'] = 1500
    elif mismatch == 'duplicate':
        lines[-1] = lines[-2]
    elif mismatch == 'class':
        lines[-1] = '| kind-14 | 2 | 0 |'
    elif mismatch == 'attempts':
        fields['attempted_to_benign'] = 4
    else:
        fields['nonfinite_cells'] = 3
    with pytest.raises(ValueError):
        excerpt._documentation('\n'.join(lines), fields)


def test_metadata_extraction_is_a_separate_check():
    value = b'fictional\n'
    assert excerpt._decode(value, sha256(value).hexdigest()) == 'fictional\n'
    with pytest.raises(ValueError):
        excerpt._decode(value.replace(b'\n', b'\r\n'), sha256(value).hexdigest())
