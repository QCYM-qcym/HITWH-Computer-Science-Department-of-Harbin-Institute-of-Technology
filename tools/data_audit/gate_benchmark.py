"""Cross-check historical aggregate tables, never the dataset or remote code."""
from traffic_anomaly.release_minute_contract import _same

from . import gate_profile, gate_report, gate_witness

TABLE = '2026-12-21-benchmark-summary.json'
TABLE_SHA256 = '20802010d29ecf567baa4b890d640d2b74964ebd1a4444e0a8be67698f2e0f28'
REVIEWED_SHA256 = 'cba00405cd869063c4a0bcf529725a2df067551de7235318ed85cb6aceedd42d'
_ERROR = 'GATE_BENCHMARK_UNAVAILABLE'
_COMMIT = '8aa2f61ccb1e4878cf349d9ff10c1c010419b221'
_BASE = f'https://github.com/pedro-fs-garcia/nids-xai-benchmark/blob/{_COMMIT}/'
_SOURCES = (
    ('scripts/inspecionar_cicids2017.py', 26351, '2c66740f0f98cddd7293b973909d00eaa53ec1fc',
     '6ae0c140b208617ed768cb6dc14ff60b1ffec3a2155b36b110151d213a23c35b'),
    ('relatorios/inspecao-cicids2017.json', 192305, '46211eca1167737ca41964312f3172f2d339b791',
     '71f928964e8842f2e2266403b975ba4e6ace85caf4f9f40fb00cf95c6e8e9d10'),
    ('relatorios/inspecao-cicids2017.md', 21793, '64f674e12f9b8b12f535c8118f3574a0c9eff6c7',
     'b595862095e4501a2194a0007f1c3e4f5b198eb61f1cf3172388fad5b850e5a2'),
)


def read_fields():
    return gate_profile._read_pinned(TABLE, TABLE_SHA256)


def _bind(facts):
    # Retain both values. Do not substitute the published script for the run.
    expected = dict(scope='THIRD_PARTY_STATISTICS_ONLY_NO_GENERATOR_BINDING',
                    source_commit=_COMMIT, generated_at_utc='2026-10-28T12:10:09.634056+00:00',
                    sources=[dict(url=_BASE + name, bytes=size, git_blob=blob, sha256=digest)
                             for name, size, blob, digest in _SOURCES],
                    reported_script_sha256='cac17aa240f7140d91e62a988f88a848506ead5bedda2b4e11a4ce253f4a0061')
    data_keys = {'script_matches_report', 'archive_entries', 'integrity_equal', 'integrity',
                 'header', 'complete_groups', 'complete_excess', 'daily', 'numeric_columns', 'exception_columns'}
    if facts.keys() != expected.keys() | data_keys or not _same({k: facts[k] for k in expected}, expected):
        raise ValueError(_ERROR)
    matches = facts['sources'][0]['sha256'] == facts['reported_script_sha256']
    if facts['script_matches_report'] is not matches or matches:
        raise ValueError(_ERROR)
    return matches


def _index(entries, key, count):
    indexed = {entry[key]: entry for entry in entries}
    if type(entries) is not list or len(entries) != count or len(indexed) != count:
        raise ValueError(_ERROR)
    return indexed


def compare_files(facts, old):
    """Bind each exact name once. There is no I1 CRC for the outer archive."""
    acquisition = old['acquisition']
    name = 'CICIDS2017_improved.zip'
    local = _index(old['extraction']['members'], 'name', 5)
    entries = _index(facts['archive_entries'], 'file', 5)
    objects = _index(facts['integrity'], 'name', 6)
    if (facts['integrity_equal'] is not True or entries.keys() != local.keys()
            or objects.keys() != local.keys() | {name}):
        raise ValueError(_ERROR)
    archive = objects[name].copy()
    archive.pop('crc32')  # Reported only. The summary itself is content-pinned.
    if not _same(archive, dict(name=name, bytes=acquisition['actual_body_bytes'], sha256=acquisition['sha256'])):
        raise ValueError(_ERROR)
    for filename, record in local.items():
        identity = dict(bytes=record['bytes'], crc32=record['crc32'])
        if (record['crc_read_verified'] is not True
                or not _same(entries[filename], dict(file=filename, matches=True, **identity))
                or not _same(objects[filename], dict(name=filename, sha256=record['sha256'], **identity))):
            raise ValueError(_ERROR)
    return len(objects), len(entries)


def _report():
    facts = read_fields()
    matches = _bind(facts)
    old = gate_profile.read_evidence()[0]
    files, crcs = compare_files(facts, old)
    full_rows = old['release_record_profile']['duplicates']
    if (not _same(facts['complete_groups'], full_rows['unique_rows'])
            or not _same(facts['complete_excess'], full_rows['rows_in_groups'] - full_rows['groups'])):
        raise ValueError(_ERROR)

    from . import gate_benchmark_counts, gate_benchmark_fields

    previous = gate_witness.load_report()
    counts = gate_benchmark_counts.compare_counts(facts)
    fields = gate_benchmark_fields.compare_fields(facts)
    shared = ('profile_sha256', 'supply_sha256', 'official_checksum', 'generator_commit_binding',
              'generator_configuration_binding', 'source_authentication', 'gate', 'execution_permitted',
              'model_common_valid_minutes', 'model_execution', 'formal_experiments')
    return dict(schema='G13U_BENCHMARK_CHECK_V1', scope='PUBLISHED_AGGREGATES_ONLY',
                source='nids-xai-benchmark', commit=_COMMIT, table_sha256_lf=TABLE_SHA256,
                previous_manifest_sha256=previous['report_sha256'], project_independence='UNKNOWN',
                generated_at_utc=facts['generated_at_utc'], script_matches_report=matches,
                reported_script_sha256=facts['reported_script_sha256'],
                published_script_sha256=facts['sources'][0]['sha256'],
                matched_files=files, matched_member_crcs=crcs, archive_crc_checked=False,
                complete_groups=facts['complete_groups'], complete_excess=facts['complete_excess'],
                counts=counts, fields=fields, current_files_checked=False, relabelled=False,
                upstream_text_read_at_runtime=False, **{key: previous[key] for key in shared})


def load_report() -> dict:
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_BENCHMARK')


if __name__ == '__main__':
    raise SystemExit(main())
