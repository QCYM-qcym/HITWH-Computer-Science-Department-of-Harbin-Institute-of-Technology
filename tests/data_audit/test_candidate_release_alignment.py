"""One fixed artificial source rendered two ways. No cross-format admission."""
from datetime import datetime, timedelta
import hashlib
from itertools import groupby
import json

import numpy as np
import pytest

from tests.core.release_input_cases import make_config
from tests.core.release_minute_package_cases import make_result
from tests.core.test_candidate_ae_capacity_artifacts import SOURCE, upstream
from tests.core.test_candidate_records import minute_specs, record
from tests.data_audit.test_fixed_reconstruction import _admitted
from tools.data_audit.gate_contrasts import review_ae_contrasts
from traffic_anomaly import candidate_ae_profiles as profiles
from traffic_anomaly import release_inputs as inputs, release_minute_contract as codec
from traffic_anomaly._release_minutes import ReleaseSegment
from traffic_anomaly.candidate_records import adapt_synthetic_records
from traffic_anomaly.release_model_inputs import pair_release_model_inputs


def _source():
    payload = SOURCE.read_bytes()
    identity = dict(sha256=hashlib.sha256(payload).hexdigest(), byte_count=len(payload))
    assert profiles.capacity492_source_identity_matches(identity)
    doc = json.loads(payload)
    assert doc['evidence_kind'] == 'SYNTHETIC_ONLY'
    assert len(doc['minutes']) == 144 and len(doc['records']) == 576
    return doc


def _full91(doc):
    segments = []
    for role, group in groupby(doc['minutes'], key=lambda m: m['partition']):
        items = list(group)
        assert len(items) == 36 and all(m['coverage'] == 'observed' for m in items)
        segments.append(ReleaseSegment(role, role, datetime.fromisoformat(items[0]['timestamp']),
            datetime.fromisoformat(items[-1]['timestamp']) + timedelta(minutes=1)))
    # The fixed source has no capture gaps or duplicate identities. Use a
    # separate segment name per role so full91 resets at the same boundaries.
    assert len({r['record_key'] for r in doc['records']}) == 576
    rows = tuple({
        'id': str(i), 'Timestamp': r['start'].replace('T', ' '),
        'Flow Duration': str(r['duration_us']), 'Protocol': str(r['protocol']),
        'Total Fwd Packet': str(r['fwd_packets']), 'Total Bwd packets': str(r['bwd_packets']),
        'Total Length of Fwd Packet': str(r['fwd_length']), 'Total Length of Bwd Packet': str(r['bwd_length']),
        'Label': r['label'], 'Attempted Category': r['attempted_category'],
    } for i, r in enumerate(doc['records']))
    segments = tuple(segments)
    minutes = make_result((rows,), segments)
    raw = codec.decode_release_minute_package(dict(codec.encode_release_minute_package(minutes, segments)))
    prepared = inputs.prepare_release_inputs(raw, make_config())
    return raw, prepared


def test_same_artificial_rows_match_all_raw_features_and_labels():
    doc = _source()
    candidate = adapt_synthetic_records(doc['minutes'], doc['records'])
    raw, prepared = _full91(doc)
    pair = pair_release_model_inputs(raw, prepared)
    np.testing.assert_array_equal(candidate.batch.values, np.asarray(pair.raw_values), strict=True)
    # Mapping iteration order is not the positional order of saved labels.
    for i, policy in enumerate(pair.labels.saved.policies):
        assert candidate.labels[policy] == tuple(row[i] for row in pair.labels.saved.label_kinds)
    assert raw.minutes.source_sha256[0] not in {x[0] for x in profiles.CAPACITY492_SOURCE_IDENTITIES}


def test_replayed_common_inputs_have_separate_source_identities(upstream):
    saved = _admitted(*upstream)
    assert profiles.capacity492_source_binding_matches(saved.report, saved.provenance)
    raw, prepared = _full91(_source())
    report = review_ae_contrasts(raw, prepared)
    pair = pair_release_model_inputs(raw, prepared)
    assert report['execution_permitted'] is False and report['model_common_valid_minutes'] is None
    assert not report['models']['ae_h15']['release_v1_supported']
    assert not report['models']['ae_capacity']['release_v1_supported']
    assert tuple(saved.partitions) == pair.roles
    assert np.array_equal(saved.timestamps, np.array(pair.prepared_minutes.timestamps, dtype='datetime64[us]'))
    np.testing.assert_array_equal(saved.current_values, np.asarray(pair.prepared_minutes.current_values), strict=True)
    common = [36 * j + i for j in range(4) for i in range(30, 36)]
    assert np.flatnonzero(saved.common_valid).tolist() == common
    assert np.flatnonzero(saved.training_normal).tolist() == list(pair.population.train_indices) == common[:6]
    assert np.flatnonzero(saved.calibration_normal).tolist() == list(pair.population.calibration_indices) == common[12:18]
    np.testing.assert_array_equal(saved.common_valid, pair.prepared_minutes.common_valid)
    for window, joined in ((15, pair.joined_h15), (30, pair.joined_h30)):
        history = saved.histories[window]
        assert int(history.valid.sum()) == 4 * (36 - window)
        np.testing.assert_array_equal(history.joined, np.asarray(joined, dtype=np.float64), strict=True)
    # A period-three fixture gives identical residuals at both windows.
    # Window discrimination needs the nonperiodic test in test_gate_contrasts.
    np.testing.assert_array_equal(saved.histories[15].joined[common], saved.histories[30].joined[common])


@pytest.mark.parametrize('durations,median,p95', [
    ([1, 3], 2e-6, 2.9e-6), ([0, 1], 5e-7, 9.5e-7), ([2], 2e-6, 2e-6),
    ([4_000_000, 2_000_000, 1_000_000, 3_000_000], 2.5, 3.85),
])
def test_candidate_uses_integer_microseconds_until_conversion(durations, median, p95):
    records = [record('row' + str(i), duration_us=x) for i, x in enumerate(durations)]
    values = adapt_synthetic_records(minute_specs(1), records).batch.values
    assert tuple(values[0, 9:12]) == (max(durations) / 1_000_000, median, p95)


def test_previous_roundoff_artifact_replays_without_mixing_generations(upstream, tmp_path, monkeypatch):
    from traffic_anomaly import candidate_records
    from traffic_anomaly.candidate_artifacts import CandidateArtifactError
    from traffic_anomaly.candidate_record_cli import _run as records_run
    from traffic_anomaly.candidate_cli import _run as inputs_run

    previous = tmp_path / 'old-records', tmp_path / 'old-inputs'
    # On this specific fixture the former float-first P95 landed one
    # representable value below 3.85. Recreate its bytes in a separate tree.
    with monkeypatch.context() as patch:
        patch.setattr(candidate_records, '_duration_seconds', lambda good: (4., 2.5, 3.8499999999999996))
        records_run(SOURCE, 'P_U', previous[0])
    inputs_run(previous[0] / 'minute-fixture.json', previous[1])
    before, after = (_admitted(*paths) for paths in (previous, upstream))
    assert before.provenance['source_fixture'] == after.provenance['source_fixture']
    assert before.provenance['minute_fixture'] != after.provenance['minute_fixture']
    np.testing.assert_array_equal(before.common_valid, after.common_valid)
    np.testing.assert_array_equal(before.training_normal, after.training_normal)
    np.testing.assert_array_equal(before.calibration_normal, after.calibration_normal)
    # Different log1p kernels may round by one ULP. On this source the
    # duration channel is constant, so compare only its prepared output.
    np.testing.assert_allclose(before.current_values, after.current_values, rtol=0, atol=1e-15)
    for width in (15, 30):
        np.testing.assert_allclose(before.histories[width].joined, after.histories[width].joined,
                                   rtol=0, atol=1e-15, equal_nan=True)
    with pytest.raises(CandidateArtifactError, match='^INTEGRITY_MISMATCH$'):
        _admitted(previous[0], upstream[1])
    with pytest.raises(CandidateArtifactError, match='^INTEGRITY_MISMATCH$'):
        _admitted(upstream[0], previous[1])
