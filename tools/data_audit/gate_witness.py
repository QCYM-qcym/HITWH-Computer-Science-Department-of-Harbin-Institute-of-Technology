"""Compare one third-party project's published metadata with historical records.

No upstream imports, network access or data files. Two documents describing
one measurement do not supply two independent checks or author certification.
"""
from datetime import date, datetime

from traffic_anomaly.release_minute_contract import _same

from . import gate_profile, gate_report, gate_supply

TABLE = '2026-12-21-external-manifest.json'
TABLE_SHA256 = '877518329df2917b0036af8df2f48341dbd85c4a4b9263622982d50557b7eda8'
REVIEWED_SHA256 = '6f2a0d0b3f0b57182932f15697449723d940bfd2303687886533834d091261aa'
_ERROR = 'GATE_WITNESS_UNAVAILABLE'
_REPOSITORY = 'UtshaBasak/Prohori'
_COMMIT = 'a7333e602bb615f5ea727d17cd3d0866cc014f6b'
_BLOBS = (
    ('src/prohori/ml/registry.py', 'a9fbe6614c753046a1313273cdc5eddf7d08f34c'),
    ('docs/DATASETS.md', 'b794202b265a0ca0f571a2f600a4588e7dd206cb'),
    ('scripts/download_datasets.py', '5df5cda83ba46b69fdee371295be4003c8121f9e'),
    ('LICENSE', '5a633f083788ff874e621efd6433e4707207d514'),
)


def read_fields():
    return gate_profile._read_pinned(TABLE, TABLE_SHA256)


def _bind(fields, old):
    base = f'https://github.com/{_REPOSITORY}/blob/{_COMMIT}/'
    expected = dict(scope='THIRD_PARTY_MAINTAINER_DECLARED_NOT_AUTHOR_CHECKSUM',
                    source=_REPOSITORY, commit=_COMMIT, checked='2026-10-30', access_date='2026-12-21',
                    files=[dict(path=k, sha=v, url=base + k) for k, v in _BLOBS],
                    registry_lines=[144, 195], manifest_lines=[95, 106], published_summary_lines=[219, 249])
    values = {'distributor_url', 'objects', 'rows', 'attempted_to_benign', 'nonfinite_cells', 'classes'}
    if (fields.keys() != expected.keys() | values or not _same({k: fields[k] for k in expected}, expected)
            or any(old[k] is not None for k in ('official_checksum', 'generator_commit_binding',
                                                'generator_configuration_binding'))):
        raise ValueError(_ERROR)
    acquired = datetime.fromisoformat(old['acquisition']['completed_at'])
    if (acquired.utcoffset() is None or acquired.utcoffset().total_seconds() != 0
            or acquired.date() != date(2026, 10, 23) or acquired.date() >= date.fromisoformat(fields['checked'])):
        raise ValueError(_ERROR)
    return acquired.date().isoformat()


def _report():
    from . import gate_witness_counts, gate_witness_files

    profile, evidence = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    old, _, audit, author = evidence
    fields = read_fields()
    acquired = _bind(fields, old)
    supply = gate_supply._summarize(audit)
    files = gate_witness_files.compare(fields, profile, evidence)
    counts = gate_witness_counts.compare(fields, profile, evidence)
    return dict(schema='G13U_EXTERNAL_MANIFEST_CHECK_V1', scope='THIRD_PARTY_RECORDED_METADATA_ONLY',
                source='Prohori', distinct_third_party_projects=1, commit=_COMMIT,
                checked_date=fields['checked'], acquisition_date=acquired, table_sha256_lf=TABLE_SHA256,
                profile_sha256=profile['profile_sha256'], supply_sha256=supply['source_sha256'],
                files=files, counts=counts, current_files_checked=False, upstream_text_read_at_runtime=False,
                official_checksum=old['official_checksum'], generator_commit_binding=old['generator_commit_binding'],
                generator_configuration_binding=old['generator_configuration_binding'],
                source_authentication=profile['source_authentication'], relabelled=False,
                gate=profile['gate'], execution_permitted=profile['execution_permitted'],
                model_common_valid_minutes=profile['model_common_valid_minutes'],
                model_execution=author['limitations']['model_execution'],
                formal_experiments=supply['formal_experiments'])


def load_report() -> dict:
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_WITNESS')


if __name__ == '__main__':
    raise SystemExit(main())
