"""Match only published metadata. No network requests or dataset files."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path

import pytest

from tools.data_audit import gate_profile, gate_witness, gate_witness_files as witness

_NAME = '2026-12-21-external-manifest.json'
_DIGEST = '877518329df2917b0036af8df2f48341dbd85c4a4b9263622982d50557b7eda8'
_ERROR = '^GATE_WITNESS_FILES_MISMATCH$'


@pytest.fixture(scope='module')
def pinned():
    return (gate_profile._read_pinned(_NAME, _DIGEST), *gate_profile.report_and_evidence())


@pytest.fixture
def case(pinned):
    return deepcopy(pinned)


def test_exact_six_objects_even_though_extraction_has_a_different_order(case):
    fields, profile, evidence = case
    snapshot = deepcopy(case)
    members = evidence[0]['extraction']['members']
    assert [i['name'] for i in members] != [i['name'] for i in fields['objects'][1:]]
    expected = dict(matched=6, archive_bytes=343549013, member_bytes=1152270765)
    assert witness.compare(fields, profile, evidence) == expected
    assert case == snapshot
    members.reverse()
    assert witness.compare(*case) == expected


def _reject(case):
    with pytest.raises(ValueError, match=_ERROR) as error:
        witness.compare(*case)
    assert error.value.__suppress_context__


def test_rewriting_all_three_documents_cannot_supply_the_pinned_archive_digest(pinned, monkeypatch):
    # Simulate matching fabricated values in memory. The report pins its
    # documents separately, even when the projected triples still agree.
    fields, _, _ = pinned
    original = fields['objects'][0]['sha256'].encode('ascii')
    replacement = b'0' * len(original)
    read = Path.open
    changed = {}

    def modify(path, mode='r', *args, **kwargs):
        assert mode == 'rb' and path.parent == gate_profile.ROOT
        with read(path, mode, *args, **kwargs) as f:
            content = f.read()
        changed[path.name] = content.count(original)
        return BytesIO(content.replace(original, replacement))

    monkeypatch.setattr(Path, 'open', modify)
    with pytest.raises(ValueError, match='^CHANGED_EVIDENCE$'):
        gate_witness.read_fields()
    for filename in ('2026-10-23-c17-i1-payload-audit.json', '2026-10-24-c17-g13u-audit.json'):
        with pytest.raises(ValueError, match='^CHANGED_EVIDENCE$'):
            gate_profile._read_pinned(filename, gate_profile.PINS[filename])
    assert len(changed) == 3 and min(changed.values()) >= 1
    assert changed['2026-10-23-c17-i1-payload-audit.json'] >= 2


@pytest.mark.parametrize('field', ['path', 'name', 'order', 'member_type', 'archive_type'])
def test_strict_historical_lists_and_case_sensitive_object_names(case, field):
    _, _, (old, cfg, audit, _) = case
    protected = audit['protected_baseline_files']
    members = old['extraction']['members']
    if field == 'path':
        item = next(x for x in protected if x['path'].endswith('.zip'))
        protected.insert(0, dict(item, path=item['path'].replace('/', chr(92))))
    elif field == 'name':
        members[0]['name'] = members[0]['name'].upper()
    elif field == 'order':
        cfg['expected_input_order'] = list(reversed(cfg['expected_input_order']))
    elif field == 'member_type':
        old['extraction']['members'] = tuple(members)
    else:
        audit['protected_baseline_files'] = tuple(protected)
    _reject(case)


@pytest.mark.parametrize('index', range(6))
@pytest.mark.parametrize('field', ['name', 'bytes', 'sha256'])
def test_objects_must_match_one_by_one_at_unchanged_totals(case, index, field):
    objects = case[0]['objects']
    first, second = objects[index], objects[(index + 1) % 6]
    first[field], second[field] = second[field], first[field]
    _reject(case)


@pytest.mark.parametrize('kind', [
    'missing', 'duplicate', 'extra', 'reorder', 'tuple', 'bool', 'float', 'missing_key',
    'extra_key', 'uppercase', 'path_alias', 'url', 'size_shift', 'wrong_checksum',
])
def test_external_list_has_exact_spelling_order_and_types(case, kind):
    fields = case[0]
    objects = fields['objects']
    if kind == 'missing':
        objects.pop()
    elif kind == 'duplicate':
        objects[1] = objects[2]
    elif kind == 'extra':
        objects.append(objects[1])
    elif kind == 'reorder':
        objects[2], objects[3] = objects[3], objects[2]
    elif kind == 'tuple':
        fields['objects'] = tuple(objects)
    elif kind == 'bool':
        objects[0]['bytes'] = True
    elif kind == 'float':
        objects[3]['bytes'] *= 1.0
    elif kind == 'missing_key':
        del objects[2]['sha256']
    elif kind == 'extra_key':
        objects[2]['url'] = fields['distributor_url']
    elif kind == 'uppercase':
        objects[5]['sha256'] = objects[5]['sha256'].upper()
    elif kind == 'path_alias':
        objects[1]['name'] = '../monday.csv'
    elif kind == 'url':
        fields['distributor_url'] += '?secret'
    elif kind == 'size_shift':
        objects[3]['bytes'] -= 1
        objects[4]['bytes'] += 1
    else:
        objects[0]['sha256'] = '0' * 64
    _reject(case)


@pytest.mark.parametrize('kind', [
    'stream', 'archive_sum', 'archive_members', 'measured_bytes', 'wrong_header', 'wrong_get',
    'zip_hash', 'zip_size', 'protected_shadow', 'protected_member', 'protected_flag',
    'sha_shift', 'member_sum', 'crc', 'missing_member', 'member_alias', 'equal_float',
    'index_order', 'config', 'profile', 'scan_order', 'minute_order', 'file_profile',
])
def test_disagreement_across_historical_sources(case, kind):
    fields, profile, (old, cfg, audit, _) = case
    get = old['acquisition']
    records = old['extraction']['members']
    protected = audit['protected_baseline_files']
    zip_log = next(r for r in protected if r['path'].endswith('.zip'))
    if kind == 'stream':
        get['stream_sha256'] = '0' * 64
    elif kind == 'archive_sum':
        old['archive_check']['total_uncompressed_bytes'] -= 1
    elif kind == 'archive_members':
        old['archive_check']['members'] = False
    elif kind == 'measured_bytes':
        get['actual_body_bytes'] = float(get['actual_body_bytes'])
    elif kind == 'wrong_header':
        get['head']['headers']['Content-Length'] = fields['objects'][0]['bytes']
    elif kind == 'wrong_get':
        get['get']['url'] += '?secret'
    elif kind == 'zip_hash':
        zip_log['sha256'] = '0' * 64
    elif kind == 'zip_size':
        zip_log['bytes'] -= 1
    elif kind == 'protected_shadow':
        protected.insert(0, dict(zip_log, path='shadow/' + fields['objects'][0]['name']))
    elif kind == 'protected_member':
        next(r for r in protected if r['path'].endswith('friday.csv'))['bytes'] *= 1.
    elif kind == 'protected_flag':
        audit['all_protected_bytes_and_hashes_unchanged'] = 1
    elif kind == 'sha_shift':
        records[1]['sha256'], records[2]['sha256'] = records[2]['sha256'], records[1]['sha256']
    elif kind == 'member_sum':
        old['extraction']['total_bytes'] *= 1.
    elif kind == 'crc':
        records[0]['crc_read_verified'] = 1
    elif kind == 'missing_member':
        records.pop()
    elif kind == 'member_alias':
        records[1]['name'] = records[0]['name']
    elif kind == 'equal_float':
        records[4]['bytes'] *= 1.
    elif kind == 'index_order':
        old['file_id_order'].reverse()
    elif kind == 'config':
        cfg['expected_inputs'][1]['bytes'] *= 1.
    elif kind == 'profile':
        profile['resources'].reverse()
    elif kind == 'scan_order':
        old['time_only_label_blind_profile']['files'].reverse()
    elif kind == 'minute_order':
        old['minute_audit']['files'].reverse()
    elif kind == 'file_profile':
        old['release_record_profile']['files'][1]['file_id'] = 'input_1'
    _reject(case)
