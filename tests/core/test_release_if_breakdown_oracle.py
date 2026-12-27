"""SYNTHETIC_ONLY regression oracles for saved IF breakdown, no estimator.

The existing 91-field in-memory builder seals invented rows. The expected
calendar, predictions and attack runs below are hand enumerated, independent
of the product's segmentation, score and confusion implementations.
"""
from datetime import datetime, timedelta
import json
from types import SimpleNamespace

import numpy as np
import pytest

from tests.core.release_input_cases import make_config
from tests.core.release_minute_package_cases import make_result


def multi_day_case(*, history_failure=False, saved_prepared=None):
    """Three test segments, one crossing midnight and two sharing a boundary."""
    from traffic_anomaly._release_minutes import ReleaseSegment
    from traffic_anomaly.release_if_result_contract import make_release_if_result_package
    from traffic_anomaly.release_iforest import ReleaseIFConfiguration, ReleaseIFResult
    from traffic_anomaly.release_inputs import prepare_release_inputs
    from traffic_anomaly.release_minute_contract import decode_release_minute_package, encode_release_minute_package
    from traffic_anomaly.release_model_inputs import pair_release_model_inputs

    minute = timedelta(minutes=1)
    segments, rows, alarms = [], [], set()
    # N normal, A definite attack, T Attempted only, M both in one minute.
    train = 'NNNN' + 'A' + 'N' * 36
    first = 'NA' + 'N' * 27 + 'A' * 5 + 'NNTMNA'
    second = 'A' + 'N' * 28 + 'AANNATN'
    specs = (
        ('train', datetime(2026, 1, 1), train, {35}),
        ('validation', datetime(2026, 1, 1, 1), 'N' * 31, {30}),
        ('calibration', datetime(2026, 1, 1, 2), 'N' * 35, set()),
        ('test', datetime(2026, 1, 2, 23, 27), first, {31, 34, 36, 39}),
        ('test', datetime(2026, 1, 3, 0, 7), second, {31, 34}),
        ('test', datetime(2026, 1, 4), 'AN', set()),
    )
    # Train 30..34 are individually normal with full input history, but
    # attack 4 is still in that history. They must not inflate the Q90.
    train_counts = {k: 9 for k in range(28, 35)}
    train_counts.update(enumerate((1, 2, 3, 4, 5, 7), 35))
    counts = (train_counts, {30: 10}, {34: 10}, {34: 6, 35: 7, 36: 7, 37: 2},
              {31: 7, 32: 6, 34: 6, 35: 6}, {})
    config = make_config()
    if history_failure:
        # Deliberately provoke a numerical history failure on the training
        # spike after 30 constant counts. Use ordinary calibration inputs.
        counts = ({40: 7}, {}, {}, {}, {}, {})
        config = make_config(epsilon=1e-310)
    offset = 0
    for j, (role, start, labels, positive) in enumerate(specs):
        segments.append(ReleaseSegment(f'invented-{j}', role, start, start + minute * len(labels)))
        alarms.update(offset + k for k in positive)
        offset += len(labels)
        for k, kind in enumerate(labels):
            stamp = (start + minute * k).strftime('%Y-%m-%d %H:%M:%S.%f')
            for n in range(counts[j].get(k, 1)):
                row = {'id': str(len(rows)), 'Timestamp': stamp}
                if kind == 'A' or (kind == 'M' and n == 0):
                    row['Label'] = 'Portscan'
                elif kind in ('T', 'M'):
                    row.update({'Label': 'Botnet - Attempted', 'Attempted Category': '0'})
                rows.append(row)

    segments = tuple(segments)
    minutes = make_result((tuple(rows),), segments)
    raw = decode_release_minute_package(dict(encode_release_minute_package(minutes, segments)))
    prepared = prepare_release_inputs(raw, config) if saved_prepared is None else saved_prepared
    pair = pair_release_model_inputs(raw, prepared)
    pop = pair.population
    assert pop.train_indices == tuple(range(35, 40 if history_failure else 41))
    assert pop.calibration_indices == tuple(range(102, 107))
    # Hand-authored saved scores. Values tied with the threshold do not alarm.
    calibration = (1., 2., 3., 4., 6.)
    threshold = float(np.quantile(calibration, .99, method='linear'))
    saved = dict(zip(pop.calibration_indices, calibration, strict=True))
    valid = pair.prepared_minutes.common_valid
    scores = tuple(saved.get(i, 7. if i in alarms else threshold) if ok else None
                   for i, ok in enumerate(valid))
    predictions = tuple(None if s is None else s > threshold for s in scores)
    result = ReleaseIFResult(
        'c17-release-iforest-engineering-v1', 'current13', pair.raw_identity,
        pair.prepared_identity, pair.configuration_sha256, scores, predictions, valid,
        threshold, pop.train_indices, pop.calibration_indices, pop.preprocessing_fit_indices,
        ReleaseIFConfiguration(13, 16, len(pop.train_indices), 1., False, 'auto', 42, 1))
    return SimpleNamespace(raw=raw, prepared=prepared, pair=pair,
                           package=make_release_if_result_package(pair, result))


@pytest.fixture(scope='module')
def audited():
    from traffic_anomaly.release_if_breakdown import evaluate_release_if_breakdown

    case = multi_day_case()
    return case, json.loads(evaluate_release_if_breakdown(case.package, case.pair))


def test_training_history_and_raw_counts_only(audited):
    case, report = audited
    pair = case.pair
    assert all(pair.prepared_minutes.common_valid[30:41])
    counts = [pair.raw_values[i][0] for i in pair.population.train_indices]
    assert counts == [1., 2., 3., 4., 5., 7.]
    # The .90 position is 4.5 between 5 and 7. A count of 6 is ordinary.
    grouping = report['grouping']
    assert grouping['feature'] == 'completed_source_record_count'
    assert grouping['training_count'] == 6
    assert grouping['comparison'] == 'STRICT_GREATER'
    assert grouping['threshold'] == np.quantile(counts, .90, method='linear') == 6.
    for policy, (high, ordinary) in {
        'P_U': ((1, 2), (1, 4)), 'P_B': ((2, 3), (2, 5)), 'P_A': ((1, 2), (1, 4)),
    }.items():
        groups = report['policies'][policy]['overall']['normal_groups']
        for key, (fp, n) in [('high', high), ('ordinary', ordinary)]:
            assert groups[key] == dict(n=n, fp=fp, fpr=fp / n, undefined_reason=None)


def test_q99_is_separate_from_normal_grouping(audited):
    _, report = audited
    assert report['calibration'] == dict(
        quantile=.99, method='linear', sample_count=5, lower_rank=4, upper_rank=5,
        upper_weight=pytest.approx(.96), lower_score=4., upper_score=6.,
        threshold=pytest.approx(5.92), equal_count=0, strictly_above_count=1)


def test_q90_excludes_preprocessing_rows_without_common_history():
    from traffic_anomaly.release_if_breakdown import evaluate_release_if_breakdown

    case = multi_day_case(history_failure=True)
    pair = case.pair
    fit = pair.population.preprocessing_fit_indices
    assert fit == tuple(range(35, 41))
    assert all(h.invalid_reason[40] == 'nonfinite_history' for h in pair.prepared_minutes.histories)
    assert not pair.prepared_minutes.common_valid[40]
    assert pair.population.train_indices == fit[:-1]
    assert np.quantile([pair.raw_values[i][0] for i in fit], .9, method='linear') == 4.
    grouping = json.loads(evaluate_release_if_breakdown(case.package, pair))['grouping']
    assert grouping['training_count'] == 5
    assert grouping['threshold'] == 1.


@pytest.mark.parametrize(('policy', 'replacement'), [
    ('P_U', {'T': '?', 'M': '?'}),
    ('P_B', {'T': 'N', 'M': 'A'}),
    ('P_A', {'T': 'A', 'M': 'A'}),
])
def test_calendar_and_confusion_with_sklearn(audited, policy, replacement):
    from sklearn.metrics import confusion_matrix

    _, report = audited
    row = report['policies'][policy]
    days = row['days']
    assert [d['day'] for d in days] == ['2026-01-02', '2026-01-03', '2026-01-04']
    # Hand-written calendar slices and *the same* saved alarms for every policy.
    # Day 2 has only attacks scored. Day 4 was entirely warming up.
    scored = ('AAA', 'ANNTMNAANNATN', '')
    alarms = ('010', '0101001010010', '')
    missing = ('N' * 28 + 'AA', 'N' * 28 + 'AA', 'AN')
    for item, truth, flags, skipped in [
        *zip(days, scored, alarms, missing, strict=True),
        (row['overall'], ''.join(scored), ''.join(alarms), ''.join(missing)),
    ]:
        truth = truth.translate(str.maketrans(replacement))
        assert item['calendar_test_minutes'] == len(skipped) + len(truth)
        assert item['scored_test_minutes'] == len(truth)
        assert item['excluded_unscored_test_minutes'] == len(skipped)
        for bucket, text in [('scored', truth), ('unscored', skipped), ('calendar', truth + skipped)]:
            assert item[bucket + '_by_kind'] == dict(
                normal=text.count('N'), attack=text.count('A'), unknown=text.count('?'))
        # sklearn row = truth, column = prediction. Fix the binary axes even
        # on days with only attacks. Unknown never becomes TN.
        observed, predicted = [], []
        for kind, flag in zip(truth, flags, strict=True):
            if kind != '?':
                observed.append(int(kind == 'A'))
                predicted.append(int(flag))
        if observed:
            tn, fp, fn, tp = confusion_matrix(observed, predicted, labels=[0, 1]).ravel().tolist()
        else:
            # sklearn rejects an empty input. All four counts are zero by
            # construction, and all five rates must be explicitly undefined.
            tn = fp = fn = tp = 0
        assert item['confusion_counts'] == dict(tn=tn, fp=fp, fn=fn, tp=tp)
        fractions = dict(precision=(tp, tp + fp), recall=(tp, tp + fn),
                         f1=(2 * tp, 2 * tp + fp + fn), fpr=(fp, fp + tn), fnr=(fn, fn + tp))
        for metric, (num, den) in fractions.items():
            if den:
                assert item['metrics'][metric] == pytest.approx(num / den)
                assert metric not in item['undefined_reasons']
            else:
                assert item['metrics'][metric] is None and item['undefined_reasons'][metric]
        groups = item['normal_groups']
        assert sum(g['n'] for g in groups.values()) == tn + fp
        assert sum(g['fp'] for g in groups.values()) == fp
    for day in (days[0], days[2]):
        for group in day['normal_groups'].values():
            assert group == dict(n=0, fp=0, fpr=None, undefined_reason='NO_SCORED_TEST_NORMAL_IN_GROUP')


@pytest.mark.parametrize(('policy', 'detected', 'silent'), [
    ('P_U', 1, 1), ('P_B', 1, 2), ('P_A', 3, 0),
])
def test_episodes_respect_segments_not_midnight_or_score_mask(audited, policy, detected, silent):
    _, report = audited
    # Partly scored: 23:56 .. 00:00 (one alarm), second test 29..30 (none).
    # Wholly unscored: first test 1, second test 0 and final test 0. The first
    # segment ends in attack; the next begins in attack but starts a new run.
    # P_A joins Attempted to the silent final scored attack, changing the
    # episode outcome without moving that attack minute out of the FN count.
    row = report['policies'][policy]
    assert row['episodes'] == dict(
        total=detected + silent + 5,
        fully_scored=dict(total=detected + silent, detected=detected, no_alarm=silent),
        partly_scored=dict(total=2, detected=1, no_alarm=1), unscored=3)
    assert row['overall']['confusion_counts']['fn'] == (5 if policy == 'P_U' else 6)
