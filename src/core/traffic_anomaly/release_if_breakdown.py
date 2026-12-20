"""Aggregates of fixed saved predictions under the three release label policies.

This projection binds the v1 report. It does not authenticate source records,
model execution or the clock. Episodes describe coverage without relabelling
minutes or filling predictions. No original attack categories survive the pair.
"""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
from itertools import groupby
import json
from statistics import quantiles
from types import SimpleNamespace

import numpy as np

from . import release_if_evaluation as evaluation
from .evaluation.episodes import episodes
from .release_if_evaluation import ReleaseIFEvaluationError
from .release_if_result_contract import ReleaseIFResultPackage
from .release_inputs import _close, _rows_sha
from .release_minute_contract import _MAX_RECORDS
from .release_model_inputs import ReleaseModelInputPair

BREAKDOWN_PROFILE_ID = 'c17-release-iforest-fixed-prediction-breakdown-v1'
BREAKDOWN_BYTE_LIMIT = 131072
_COUNT_FEATURE = 'completed_source_record_count'


def _validate_count(condition):
    if not condition:
        raise ReleaseIFEvaluationError('INVALID_EVALUATION_INPUT') from None


def _count_q90(counts):
    # Inclusive deciles use integer interpolation weights on integer counts.
    # Matches the G13U linear Q90 even for exact integer ties.
    return float(quantiles(counts, n=10, method='inclusive')[-1])


def _grouping(pair):
    """Check the grouping feature against available evidence, not a source replay."""
    minutes, state, population = pair.prepared_minutes, pair.preprocessing, pair.population
    _validate_count(pair.configuration.feature_names[0] == _COUNT_FEATURE)
    raw = SimpleNamespace(timestamps=minutes.timestamps, values=pair.raw_values)
    _validate_count(_rows_sha(raw, population.preprocessing_fit_indices) == state.fit_rows_sha256)
    counts = np.zeros(len(raw.values), dtype=np.int64)
    for i, row in enumerate(raw.values):
        if not minutes.raw_valid[i]:
            continue
        count = row[0]
        _validate_count(0 < count <= _MAX_RECORDS and count.is_integer()
            and all(value.is_integer() for value in row[5:9]) and sum(row[5:9]) == count
            and row[12].is_integer() and row[12] <= count)
        counts[i] = int(count)
    _validate_count(counts.sum() <= _MAX_RECORDS)
    valid = np.asarray(minutes.prepared_valid, dtype=np.bool_)
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        projected = (np.log1p(counts[valid].astype(np.float64)) - state.mean[0]) / state.scale[0]
    _validate_count(all(_close(minutes.current_values[i][0], float(value))
                        for i, value in zip(np.flatnonzero(valid), projected)))
    train = [int(counts[i]) for i in population.train_indices]
    threshold = _count_q90(train)
    return counts > threshold, dict(feature=_COUNT_FEATURE, quantile=.9, method='linear',
        comparison='STRICT_GREATER', training_count=len(train), threshold=threshold)


def _calibration(result):
    # Explain the already verified threshold. Rank numbers start at one.
    scores = sorted(result.scores[i] for i in result.calibration_indices)
    quantile = Fraction(99, 100)
    position = quantile * (len(scores) - 1)
    low = int(position)
    high = low + int(position != low)
    return dict(quantile=float(quantile), method='linear', sample_count=len(scores),
        lower_rank=low + 1, upper_rank=high + 1, upper_weight=float(position - low),
        lower_score=scores[low], upper_score=scores[high], threshold=result.threshold,
        equal_count=scores.count(result.threshold),
        strictly_above_count=sum(value > result.threshold for value in scores))


def _with_groups(report, selected, alarms, high):
    groups = {}
    for name, mask in (('high', selected & high), ('ordinary', selected & ~high)):
        n = evaluation._count(mask)
        fp = evaluation._count(mask & alarms)
        groups[name] = dict(fp=fp, n=n, fpr=fp / n if n else None,
            undefined_reason=None if n else 'NO_SCORED_TEST_NORMAL_IN_GROUP')
    evaluation._require(sum(group['n'] for group in groups.values()) == report['scored_by_kind']['normal'])
    evaluation._require(sum(group['fp'] for group in groups.values()) == report['confusion_counts']['fp'])
    return dict(report, normal_groups=groups)


def _episode_summary(minutes, selected, scored, alarms):
    # Keep unscored attack minutes on the calendar to measure coverage.
    result = dict(total=0, unscored=0, fully_scored=dict(total=0, detected=0, no_alarm=0),
                  partly_scored=dict(total=0, detected=0, no_alarm=0))
    times = np.asarray(minutes.timestamps, dtype='datetime64[us]')
    ordinals = minutes.segment_ordinals
    for _, indices in groupby(range(len(times)), key=ordinals.__getitem__):
        run = list(indices)
        start, stop = run[0], run[-1] + 1
        for left, right in episodes(times[start:stop], selected[start:stop]):
            window = slice(start + left, start + right)
            available = scored[window]
            result['total'] += 1
            if not available.any():
                result['unscored'] += 1
                continue
            bucket = result['fully_scored' if available.all() else 'partly_scored']
            bucket['total'] += 1
            bucket['detected' if (available & alarms[window]).any() else 'no_alarm'] += 1
    return result


def _breakdown(pair, result, originals, high):
    minutes = pair.prepared_minutes
    calendar = np.asarray(pair.roles) == 'test'
    scored = np.asarray(result.scored_mask, dtype=np.bool_)
    alarms = np.asarray([prediction is True for prediction in result.predictions], dtype=np.bool_)
    dates = np.asarray([stamp.date().isoformat() for stamp in minutes.timestamps])
    days = [(day, calendar & (dates == day)) for day in sorted(set(dates[calendar].tolist()))]
    labels = np.asarray(pair.labels.saved.label_kinds)
    policies = {}
    for column, policy in enumerate(evaluation._POLICIES):
        normal, attack = labels[:, column] == 'normal', labels[:, column] == 'attack'
        overall = _with_groups(originals[policy], calendar & scored & normal, alarms, high)
        daily = []
        for day, mask in days:
            valid = mask & scored
            report = evaluation._policy_report(normal, attack, valid, alarms, mask, scored, mask & ~scored)
            daily.append(dict(_with_groups(report, valid & normal, alarms, high), day=day))
        policies[policy] = dict(overall=overall, days=daily,
            episodes=_episode_summary(minutes, calendar & attack, scored, alarms))
    return policies


def evaluate_release_if_breakdown(package: ReleaseIFResultPackage, pair: ReleaseModelInputPair) -> bytes:
    """Verify through the original v1 evaluator, then project a bounded aggregate."""
    original = evaluation.evaluate_release_if_result(package, pair)
    try:
        report = json.loads(original)
        high, grouping = _grouping(pair)
        report.update(profile_id=BREAKDOWN_PROFILE_ID, status='SAVED_PREDICTION_BREAKDOWN',
            evaluation_sha256=sha256(original).hexdigest(), evaluation_byte_count=len(original),
            grouping=grouping, calibration=_calibration(package.result),
            attack_categories='NOT_AVAILABLE_IN_SAVED_INPUTS',
            policies=_breakdown(pair, package.result, report['policies'], high))
        payload = (json.dumps(report, ensure_ascii=False, allow_nan=False, sort_keys=True,
                              separators=(',', ':')) + '\n').encode('utf-8')
    except ReleaseIFEvaluationError:
        raise
    except Exception:
        raise ReleaseIFEvaluationError('EVALUATION_ERROR') from None
    if len(payload) > BREAKDOWN_BYTE_LIMIT:
        raise ReleaseIFEvaluationError('RESOURCE_LIMIT') from None
    return payload
