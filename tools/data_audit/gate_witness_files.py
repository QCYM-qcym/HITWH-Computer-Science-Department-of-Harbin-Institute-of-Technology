"""Compare one third-party manifest with historical I1 and G13U metadata.

No file locations are resolved here. A match describes six recorded objects,
not authorship, independence, availability, generation or permission.
"""
import re

from traffic_anomaly.release_minute_contract import _same

from . import gate_profile

_ERROR = 'GATE_WITNESS_FILES_MISMATCH'
_ARCHIVE = 'CICIDS2017_improved.zip'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _identity(item):
    size, digest = item['bytes'], item['sha256']
    _require(type(size) is int and size > 0 and type(digest) is str
             and re.fullmatch('[0-9a-f]{64}', digest))
    return dict(bytes=size, sha256=digest)


def _protected(audit, objects):
    # The audit also names unrelated logs and source files. Never let a
    # second path with the same basename overwrite one of these six entries.
    _require(audit['all_protected_bytes_and_hashes_unchanged'] is True
             and type(audit['protected_baseline_files']) is list)
    wanted = {obj['name']: _identity(obj) for obj in objects}
    seen = {}
    for record in audit['protected_baseline_files']:
        path = record['path']
        _require(type(path) is str and '\\' not in path)
        name = path.rsplit('/', 1)[-1]
        if name in wanted:
            _require(name not in seen)
            seen[name] = _identity(record)
    _require(len(wanted) == 6 and _same(seen, wanted))


def _archive(top, url, old):
    received = old['acquisition']
    central = old['archive_check']
    size = top['bytes']
    _require(type(url) is str and url == received['url'] and url.endswith('/' + _ARCHIVE))
    _require(_same(top, dict(name=_ARCHIVE, bytes=received['actual_body_bytes'],
                             sha256=received['sha256'])))
    _require(top['sha256'] == received['stream_sha256'] and _same(size, central['archive_bytes'])
             and _same(central['members'], 5))
    for key in ('head', 'get'):
        reply = received[key]
        _require(reply['url'] == url and _same(reply['status'], 200)
                 and reply['headers']['Content-Length'] == str(size))
    return size


def _members(members, profile, old, config, audit):
    # The pinned profile binds the registered order and the resources helper
    # checks scan metadata, extraction totals and the release configuration.
    resources = gate_profile._resources(old, config, audit)
    _require(_same(resources, profile['resources']))
    _require(_same(members, [dict(name=r['name'], **_identity(r)) for r in resources]))
    # Extraction entries are not in Monday to Friday order. Join by exact
    # name and check uniqueness before using any member as a lookup key.
    raw = old['extraction']['members']
    by_name = {entry['name']: entry for entry in raw}
    _require(type(raw) is list and len(raw) == len(by_name) == len(members) == 5)
    for i, (obj, expected, record, scan, minute) in enumerate(zip(
            members, config['expected_inputs'], old['release_record_profile']['files'],
            old['time_only_label_blind_profile']['files'], old['minute_audit']['files'], strict=True), 1):
        entry = by_name[obj['name']]
        key = _identity(obj)
        _require(entry['crc_read_verified'] is True and _same(_identity(entry), key)
                 and _same(expected, key) and _same(_identity(record), key)
                 and _same(dict(bytes=scan['bytes'], sha256=scan['sha256_from_controlled_extraction_log']), key)
                 and record['file_id'] == minute['file_id'] == f'input_{i}')
    total = sum(m['bytes'] for m in members)
    _require(_same(total, old['extraction']['total_bytes'])
             and _same(total, old['archive_check']['total_uncompressed_bytes'])
             and _same(total, profile['source_bytes']))
    return total


def compare(fields, profile, evidence):
    """Compare the caller's pinned JSON records only. No acquisition or file I/O."""
    try:
        gate_profile.require_reviewed(profile)
        old, config, audit, _ = evidence
        objects = fields['objects']
        _require(type(objects) is list and len(objects) == 6)
        _protected(audit, objects)
        archive = _archive(objects[0], fields['distributor_url'], old)
        total = _members(objects[1:], profile, old, config, audit)
        return dict(matched=len(objects), archive_bytes=archive, member_bytes=total)
    except (ValueError, LookupError, AttributeError, TypeError, ArithmeticError):
        raise ValueError(_ERROR) from None
