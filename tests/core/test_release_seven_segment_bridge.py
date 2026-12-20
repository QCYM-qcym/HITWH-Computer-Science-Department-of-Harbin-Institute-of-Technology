"""SYNTHETIC_ONLY: from five generated CSVs to seven-segment model admission.

Exercise the actual disk aggregate and both disk codecs. Fit only artificial
preprocessing statistics. No source data, estimators, scores or calibration.
"""
from datetime import timedelta
from statistics import median

import numpy as np
import pytest

from tests.core.release_input_cases import make_config
from tests.core.test_release_disk import MINUTE, T, execute, row, segment


_ROLES = ('train', 'validation', 'calibration', 'test', 'test', 'test', 'test')
_SIZE = 40
_TEST_START = 3 * _SIZE


def _sources(directory, *, attempted, extra_gaps=False, missing_role=None):
    """Three adjacent development segments and four separated test days."""
    sources = [[] for _ in range(5)]
    segments = []
    for j, role in enumerate(_ROLES):
        start = T + (j * _SIZE * MINUTE if j < 3 else timedelta(days=j - 2))
        segments.append(segment(f'invented-{j}', role, start, _SIZE))
        rows = sources[max(0, j - 2)]
        for k in range(_SIZE):
            if (j == 4 and k == 8) or (role == missing_role and k == 20):
                continue
            if extra_gaps and j == 6 and k == 5:
                continue
            stamp = start + k * MINUTE
            values = {'Timestamp': stamp.strftime('%Y-%m-%d %H:%M:%S.%f'),
                      'Protocol': '0' if k == 31 else '6', 'Total Fwd Packet': str(k + 1),
                      'Label': 'BENIGN', 'Attempted Category': '-1'}
            if j == 6 and k == 31:
                # The extra definite attack is identical in the two worlds.
                rows.append(row(10000, **(values | {'Label': 'Portscan'})))
            if attempted and role == 'test' and k == 31:
                values.update({'Label': 'Botnet - Attempted', 'Attempted Category': '0'})
            rows.append(row(_SIZE * j + k, **values))
        if extra_gaps and role == 'validation':
            # Starts at the end of train and completes at validation minute 0.
            prior = start - timedelta(microseconds=1)
            rows.append(row(10001, Timestamp=prior.strftime('%Y-%m-%d %H:%M:%S.%f'),
                            **{'Flow Duration': '1'}))
    # Existing helper compares the five on-disk CSVs with the in-memory parser.
    result = execute(directory, sources, tuple(segments), max_rows=300)
    return result.minutes, tuple(segments)


def _reload(directory, **options):
    from traffic_anomaly import release_input_package, release_inputs, release_minute_package
    from traffic_anomaly.release_model_inputs import pair_release_model_inputs

    minutes, segments = _sources(directory, **options)
    raw_id = release_minute_package.save_release_minute_package(minutes, segments, directory / 'raw')
    raw = release_minute_package.load_release_minute_package(directory / 'raw')
    assert raw.identity == raw_id and raw.minutes == minutes
    saved = release_inputs.prepare_release_inputs(raw, make_config(policy='P_U'))
    saved_id = release_input_package.save_release_input_package(saved, directory / 'prepared')
    loaded = release_input_package.load_release_input_package(directory / 'prepared')
    assert loaded.identity == saved_id == saved.identity
    replay = release_inputs.verify_release_input_derivation(raw, loaded)
    assert replay.status == 'MATCHED' and replay.checks.fit_parameters == 'NOT_REESTIMATED'
    pair = pair_release_model_inputs(raw, loaded)
    assert pair.raw_identity == raw_id and pair.prepared_identity == saved_id
    assert pair.source_authentication == 'NOT_AUTHENTICATED'
    return raw, loaded, pair


@pytest.fixture(scope='module')
def variants(tmp_path_factory):
    return tuple(_reload(tmp_path_factory.mktemp('seven'), attempted=flag) for flag in (False, True))


def _counts(pair):
    return {q.policy: (sum(q.test_current_normal), sum(q.test_current_attack), sum(q.test_current_unknown))
            for q in pair.labels.saved.qualification_masks}


def test_label_change_survives_two_reloads_without_changing_model_inputs(variants):
    (raw, saved, plain), (other, altered, mixed) = variants
    assert len(raw.minutes.source_bytes) == 5 and len(plain.segments) == 7
    assert raw.identity != other.identity and saved.identity != altered.identity
    assert saved.preprocessing == altered.preprocessing
    assert plain.prepared_minutes == mixed.prepared_minutes
    assert plain.joined_h15 == mixed.joined_h15 and plain.joined_h30 == mixed.joined_h30
    assert plain.population == mixed.population
    assert plain.population.preprocessing_fit_indices == plain.population.train_indices == tuple(range(30, 40))
    assert plain.population.calibration_indices == tuple(range(110, 120))
    assert _counts(plain) == {key: (30, 1, 0) for key in ('P_U', 'P_B', 'P_A')}
    # Four changes on the test side. The second one is still warming up.
    assert _counts(mixed) == {'P_U': (28, 0, 3), 'P_B': (30, 1, 0), 'P_A': (28, 3, 0)}
    final_mixed = 6 * _SIZE + 31
    assert mixed.labels.definite_attack_present[final_mixed]
    assert mixed.labels.saved.label_kinds[final_mixed] == ('unknown', 'attack', 'attack')
    # Both protocol-0 records were preserved. Later normal endpoints remain
    # eligible even with a mixed/unknown minute in the preceding history.
    assert mixed.raw_values[final_mixed][8] == 2
    assert all(q.test_current_normal[final_mixed + 1] for q in mixed.labels.saved.qualification_masks)


def test_crossed_package_identities_are_rejected_before_use(variants):
    from traffic_anomaly import release_inputs as inputs, release_model_inputs as models

    (raw, _, _), (_, altered, _) = variants
    with pytest.raises(inputs.ReleaseInputPreparationError, match='^UPSTREAM_IDENTITY_MISMATCH$'):
        inputs.verify_release_input_derivation(raw, altered)
    with pytest.raises(models.ReleaseModelInputPairError, match='^UPSTREAM_IDENTITY_MISMATCH$'):
        models.pair_release_model_inputs(raw, altered)


def test_unequal_windows_steer_only_the_shared_mask_at_model_admission(variants):
    from traffic_anomaly import release_autoencoder as ae, release_iforest as forest

    _, saved, pair = variants[1]
    h15, h30 = saved.minutes.histories
    # Six 40-minute runs plus one 8-minute run and one 31-minute run.
    assert len(saved.minutes.raw_valid) == 280 and sum(saved.minutes.raw_valid) == 279
    assert (sum(h15.valid), sum(h30.valid), sum(saved.minutes.common_valid)) == (166, 61, 61)
    assert saved.minutes.common_valid == h30.valid
    for view, width in (('current13', 13), ('h30_26', 26)):
        accepted = forest._validated_inputs(pair, view)
        checked = ae._admit(pair, view)
        assert accepted.matrix.shape == (280, width) and not accepted.matrix.flags.writeable
        assert accepted.common_indices == tuple(i for i, ok in enumerate(h30.valid) if ok)
        assert len([i for i in accepted.common_indices if i >= _TEST_START]) == 31
        assert accepted.common_indices == checked.common_indices
        np.testing.assert_array_equal(accepted.matrix, checked.matrix)
        assert np.isnan(accepted.matrix[15:30]).all() and np.isfinite(accepted.matrix[30]).all()
    # A joined H15 representation exists. Current release model profiles
    # deliberately do not admit it, or the separate synthetic capacity control.
    assert pair.joined_h15[15][0] is not None and pair.joined_h30[15] == (None,) * 26
    for unsupported in ('h15_26', 'current_ae13_capacity492'):
        with pytest.raises(forest.ReleaseIFError, match='^INVALID_IF_ARGUMENTS$'):
            forest._validated_inputs(pair, unsupported)
        with pytest.raises(ae.ReleaseAEError, match='^INVALID_AE_ARGUMENTS$'):
            ae._admit(pair, unsupported)


def test_multiple_gaps_and_cross_partition_reset_both_histories(tmp_path):
    raw, saved, pair = _reload(tmp_path, attempted=True, extra_gaps=True)
    # Validation starts immediately after train. Test days have clock gaps.
    # A cross-partition row spoils completion minute 40, not its start minute.
    invalid = {40, 4 * _SIZE + 8, 6 * _SIZE + 5}
    assert {i for i, valid in enumerate(saved.minutes.raw_valid) if not valid} == invalid
    assert dict(raw.minutes.bucket_counts[40].reason_counts)['cross_partition'] == 1
    assert saved.minutes.raw_valid[39]
    # Derive expectations from the prescribed artificial boundaries, independently
    # of saved ordinals, history masks and any label.
    for window, history, joined in zip((15, 30), saved.minutes.histories, (pair.joined_h15, pair.joined_h30)):
        expected = tuple(i % _SIZE >= window and invalid.isdisjoint(range(i - window, i + 1))
                         for i in range(7 * _SIZE))
        assert history.valid == expected
        for i, valid in enumerate(expected):
            if not valid:
                assert joined[i] == (None,) * 26
                continue
            current = saved.minutes.current_values
            assert joined[i][:13] == current[i]
            # Forward packet count varies within each run. Verify the sign,
            # prior-only median/MAD and window order after the disk round trip.
            values = [row[1] for row in current[i - window:i]]
            center = median(values)
            mad = median(abs(value - center) for value in values)
            assert joined[i][14] == pytest.approx((current[i][1] - center) / (mad + 1e-6))
    assert sum(saved.minutes.common_valid) == 54
    assert pair.population.train_indices == tuple(range(30, 40))


@pytest.mark.parametrize('role', ['train', 'calibration'])
def test_a_broken_development_window_cannot_borrow_from_an_adjacent_segment(tmp_path, role):
    from traffic_anomaly import release_autoencoder as ae, release_iforest as forest, release_inputs as inputs

    # With an empty minute at k=20 neither remaining run is long enough for H30.
    if role == 'train':
        with pytest.raises(inputs.ReleaseInputPreparationError, match='^NO_TRAINING_NORMAL_MINUTES$'):
            _reload(tmp_path, attempted=False, missing_role=role)
        assert not (tmp_path / 'prepared').exists()
    else:
        _, _, pair = _reload(tmp_path, attempted=False, missing_role=role)
        assert pair.population.calibration_indices == ()
        with pytest.raises(forest.ReleaseIFError, match='^NO_CALIBRATION_NORMAL$'):
            forest._validated_inputs(pair, 'current13')
        with pytest.raises(ae.ReleaseAEError, match='^NO_CALIBRATION_NORMAL$'):
            ae._admit(pair, 'h30_26')
