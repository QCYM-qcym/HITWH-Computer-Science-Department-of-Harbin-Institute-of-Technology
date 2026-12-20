"""Frozen 144-minute synthetic source only. Fixed CPU arithmetic, no training."""
from dataclasses import replace
from pathlib import Path
import json
import subprocess
import sys

import numpy as np
import pytest

from tests.core.test_candidate_ae_capacity_artifacts import SOURCE, upstream


ROOT = Path(__file__).resolve().parents[2]


def test_only_predeclared_synthetic_source_can_reach_arithmetic(upstream):
    from traffic_anomaly.candidate_artifacts import load_verified_candidate_artifacts

    snapshot = _admitted(*upstream)
    assert snapshot.report['checks']['source_replay'] == 'VERIFIED'
    missing = load_verified_candidate_artifacts(*upstream)
    with pytest.raises(ValueError, match='^FIXED_SOURCE_REQUIRED$'):
        _require_binding(missing)
    fake = dict(sha256='b' * 64, byte_count=snapshot.report['source_fixture']['byte_count'])
    altered = replace(snapshot, report={**snapshot.report, 'source_fixture': fake},
                      provenance={**snapshot.provenance, 'source_fixture': fake})
    with pytest.raises(ValueError, match='^FIXED_SOURCE_REQUIRED$'):
        _require_binding(altered)


def test_candidate_controls_do_not_change_the_release_v1_boundary():
    from traffic_anomaly import candidate_ae_profiles as profiles
    from traffic_anomaly import release_ae_result_contract as release

    capacity = profiles.resolve_candidate_ae_configuration(
        'current_ae', model_profile_id=profiles.CAPACITY492_MODEL_PROFILE_ID)
    with pytest.raises(release.ReleaseAEResultPackageError, match='^INCOMPATIBLE_PACKAGE$'):
        release._view('h15_26')
    with pytest.raises(release.ReleaseAEResultPackageError, match='^INCONSISTENT_PACKAGE$'):
        release._configuration(capacity, 'current13')
    with pytest.raises(release.ReleaseAEResultPackageError, match='^INCONSISTENT_PACKAGE$'):
        release._configuration(profiles.resolve_candidate_ae_configuration('history_ae', 15), 'h30_26')


def test_all_four_networks_and_independent_q99_on_one_artificial_axis(upstream):
    # A fresh process keeps torch out of collection and out of the parent.
    prior = 'torch' in sys.modules
    command = ('from tests.data_audit.test_fixed_reconstruction import _check; '
               'import json, sys; print(json.dumps(_check(*sys.argv[1:]), allow_nan=False))')
    child = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', command, *map(str, upstream)],
                           cwd=ROOT, capture_output=True,
                           encoding='utf-8', timeout=90)
    assert ('torch' in sys.modules) == prior
    assert child.returncode == 0, child.stderr[-1200:]
    summary = json.loads(child.stdout)
    assert [item['parameters'] for item in summary] == [288, 492, 509, 509]
    assert summary[0]['threshold'] == summary[1]['threshold'] == pytest.approx(.411928230056688)
    assert summary[2]['threshold'] == summary[3]['threshold'] == pytest.approx(.369530740043052)
    assert all(item['calibration_count'] == 6 for item in summary)
    assert all(item['test_alarms'] == 0 for item in summary)


def _require_binding(snapshot):
    from traffic_anomaly.candidate_ae_profiles import capacity492_source_binding_matches

    if (snapshot.report['evidence_kind'] != 'SYNTHETIC_ONLY'
            or snapshot.report['selected_policy'] != 'P_U'
            or not capacity492_source_binding_matches(snapshot.report, snapshot.provenance)):
        raise ValueError('FIXED_SOURCE_REQUIRED')


def _admitted(records, inputs):
    from traffic_anomaly.candidate_artifacts import load_verified_candidate_artifacts

    # Resolve the repository root only. The loader still checks every
    # in-repository component of the fixed source, including the file itself.
    source = ROOT / 'tests' / 'fixtures' / SOURCE.name
    assert source.samefile(SOURCE)
    snapshot = load_verified_candidate_artifacts(records, inputs, source_fixture=source)
    _require_binding(snapshot)
    return snapshot


def _oracle(matrix, history):
    # Independent arithmetic on actual float32 inputs, promoted through Python
    # float before subtraction. Bias is exact binary and identical in both widths.
    from math import fsum

    current = np.array([fsum((float(x) - .25) ** 2 for x in row[:13]) / 13 for row in matrix])
    if not history:
        return current, current, np.full(len(matrix), np.nan)
    residual = np.array([fsum((float(x) + .5) ** 2 for x in row[13:]) / 13 for row in matrix])
    return (current + residual) / 2, current, residual


def _check(records, inputs):
    import random
    from unittest.mock import patch

    from traffic_anomaly import candidate_autoencoder as ae
    from traffic_anomaly import candidate_ae_profiles as profiles
    from traffic_anomaly import candidate_ae_weights as weights

    snapshot = _admitted(records, inputs)
    import torch

    expected = tuple(36 * segment + local for segment in range(4) for local in range(30, 36))
    assert [int(snapshot.histories[w].valid.sum()) for w in (15, 30)] == [84, 24]
    original_cpu = torch.random.get_rng_state().clone()
    original_python, original_numpy = random.getstate(), np.random.get_state()
    cases = (('current_ae', None, profiles.MODEL_PROFILE_ID),
             ('current_ae', None, profiles.CAPACITY492_MODEL_PROFILE_ID),
             ('history_ae', 15, profiles.MODEL_PROFILE_ID),
             ('history_ae', 30, profiles.MODEL_PROFILE_ID))
    results, observed = [], []
    with patch.object(ae, '_cpu_adam', side_effect=AssertionError('no optimizer')), \
            patch.object(ae, 'compute_synthetic_candidate_ae', side_effect=AssertionError('no training')), \
            patch.object(torch.Tensor, 'backward', side_effect=AssertionError('no backward')):
        for method, window, profile in cases:
            cfg = profiles.resolve_candidate_ae_configuration(method, window, model_profile_id=profile)
            batch, matrix, common, train, calibration = ae._inputs(snapshot, cfg)
            assert len(batch.timestamps) == 144
            assert tuple(np.flatnonzero(common)) == expected
            assert tuple(np.flatnonzero(train)) == expected[:6]
            assert tuple(np.flatnonzero(calibration)) == expected[12:18]
            assert tuple(np.flatnonzero(common & (batch.partitions == 'test'))) == expected[18:]
            network = weights.build_candidate_ae_network(cfg['input_width'], model_profile_id=profile)
            assert torch.equal(torch.random.get_rng_state(), original_cpu)
            with torch.no_grad():
                for parameter in network.parameters():
                    parameter.zero_()
                network[-1].bias[:13].fill_(.25)
                if window:
                    network[-1].bias[13:].fill_(-.5)
            ae._check_network(network, cfg, torch)
            selected = matrix[common]
            assert selected.dtype == np.float32 and selected.shape == (24, 26 if window else 13)
            np.testing.assert_array_equal(selected[:, :13], snapshot.current_values[common].astype(np.float32))
            if window:
                residual = snapshot.histories[window].residual[common].astype(np.float32)
                np.testing.assert_array_equal(selected[:, 13:], residual)
            computed = ae._reconstruction_scores(network, selected, method)
            assert not network.training and all(p.grad is None for p in network.parameters())
            hand, current, history = _oracle(selected, bool(window))
            for got, wanted in zip(computed, (hand, current, history), strict=True):
                assert got.dtype == np.float64
                np.testing.assert_allclose(got, wanted, rtol=2e-15, atol=0, equal_nan=True)
            full = np.full(144, np.nan)
            full[common] = computed[0]
            threshold, alarms, metadata = ae._calibrate(full, common, calibration)
            # At n=6, the zero-based position is 4.95. Derive from the
            # 5th and 6th order statistics on the *independent* channel oracle.
            lo, hi = sorted(hand[12:18])[-2:]
            assert threshold == pytest.approx(.05 * lo + .95 * hi, rel=2e-15, abs=0)
            assert metadata['sample_count'] == 6
            assert np.isnan(full[~common]).all() and not alarms[~common].any()
            assert lo == hi and metadata['equal_count'] == 2 and metadata['strictly_above_count'] == 0
            np.testing.assert_array_equal(alarms[common], hand > hi)
            # Every calibration score ties. Only the final test value is one ULP above it.
            tied = np.where(common, 4., np.nan)
            tied[expected[-1]] = np.nextafter(4., np.inf)
            t, flags, details = ae._calibrate(tied, common, calibration)
            assert t == 4. and details['equal_count'] == 6 and details['strictly_above_count'] == 0
            assert np.flatnonzero(flags).tolist() == [expected[-1]]
            observed.append(computed[0])
            results.append(dict(parameters=cfg['parameter_count'], threshold=threshold,
                                calibration_count=metadata['sample_count'],
                                test_alarms=int(alarms[expected[-6]:].sum())))
        np.testing.assert_array_equal(observed[0], observed[1])
        # This repeated artificial pattern cannot discriminate windows on
        # common minutes. Do not treat the two matching scores as a verdict.
        np.testing.assert_array_equal(snapshot.histories[15].residual[common],
                                      snapshot.histories[30].residual[common])
        np.testing.assert_array_equal(observed[2], observed[3])
        _check_failures(ae, weights, torch, selected, network, full, common, calibration)

    assert torch.equal(torch.random.get_rng_state(), original_cpu)
    assert random.getstate() == original_python
    np.testing.assert_equal(np.random.get_state(), original_numpy)
    return results


def _check_failures(ae, weights, torch, selected, network, full, common, calibration):
    from unittest.mock import patch

    invalid = selected.copy()
    invalid[0, 0] = np.inf
    with pytest.raises(ae.CandidateAEError, match='^NONFINITE_AE_INPUT$'):
        ae._reconstruction_scores(network, invalid, 'history_ae')
    changed = full.copy()
    changed[30] = np.nan
    with pytest.raises(ae.CandidateAEError, match='^NONFINITE_AE_SCORE$'):
        ae._calibrate(changed, common, calibration)
    with pytest.raises(ae.CandidateAEError, match='^NO_CALIBRATION_NORMAL$'):
        ae._calibrate(full, common, ~common)
    with patch.object(torch.nn, 'Linear', side_effect=RuntimeError('artificial constructor error')):
        with pytest.raises(weights.CandidateAEWeightsError, match='^MODEL_BUILD_ERROR$'):
            weights.build_candidate_ae_network(13)
