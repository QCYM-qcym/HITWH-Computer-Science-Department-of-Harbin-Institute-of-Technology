"""Projection of one fixed invented case, with no producer or runtime calls."""
from copy import deepcopy
from dataclasses import replace
import json

import pytest

from tests.data_audit.fixed_cases import fixed_case
from tools.data_audit import fixed_minutes, gate_fixed


@pytest.fixture(scope='module')
def source():
    case = fixed_case()
    slots = dict(if_current=case.package, ae_current=case.current, ae_h30=case.h30)
    report = gate_fixed.review_fixed_predictions(case.raw, case.prepared, slots)
    return case.raw, case.prepared, slots, report


def test_projection_is_detached_and_leaves_old_report_aggregate_only(source):
    raw, prepared, slots, report = source
    before = deepcopy(report)
    rows = fixed_minutes.project(raw, prepared, dict(reversed(slots.items())), report)
    assert len(rows) == 16 and rows[6]['index'] == 143
    assert rows[6]['methods']['ae_h30'] == dict(
        score=10., threshold=8., prediction=True, current_mse=9.5, history_mse=10.5,
        outcomes=dict(P_U='unknown', P_B='fp', P_A='tp'))
    assert rows[7]['methods']['if_current']['prediction'] is False
    encoded = json.dumps(rows, allow_nan=False)
    assert all(key not in encoded for key in ('2026-', 'timestamp', 'invented-', 'sha256', 'raw_values'))
    rows[6]['labels']['P_U'] = 'normal'
    assert fixed_minutes.project(*source)[6]['labels']['P_U'] == 'unknown'
    assert report == before and 'score' not in report


def _reject(*args):
    with pytest.raises(ValueError, match='^FIXED_MINUTES_MISMATCH$') as error:
        fixed_minutes.project(*args)
    assert error.value.__suppress_context__


def test_forged_components_keep_total_alarm_and_old_declared_identity(source):
    raw, prepared, slots, report = source
    packet = slots['ae_h30']
    result = packet.result
    a = list(result.current_reconstruction_mse)
    b = list(result.history_deviation_reconstruction_mse)
    a[143], b[143] = b[143], a[143]
    edit = replace(result, current_reconstruction_mse=tuple(a), history_deviation_reconstruction_mse=tuple(b))
    assert edit.scores == result.scores and edit.predictions == result.predictions
    _reject(raw, prepared, dict(slots, ae_h30=replace(packet, result=edit)), report)


@pytest.mark.parametrize('key,value', [
    ('if_current', float('nan')), ('ae_current', True), ('ae_h30', float('inf')),
    ('if_current', 5.9), ('ae_current', None), ('ae_h30', -1.),
])
def test_score_mutation_with_stale_identity(source, key, value):
    raw, prepared, slots, report = source
    packet = slots[key]
    scores = list(packet.result.scores)
    scores[143] = value
    edited = replace(packet, result=replace(packet.result, scores=tuple(scores)))
    _reject(raw, prepared, {**slots, key: edited}, report)


def test_same_declared_input_id_does_not_authorize_changed_package(source):
    raw, prepared, slots, report = source
    forged = deepcopy(prepared)
    object.__setattr__(forged.minutes, 'common_valid', (True,) * 185)
    _reject(raw, forged, slots, report)
    forged = deepcopy(raw)
    object.__setattr__(forged.minutes, 'source_valid', (False,) * 185)
    _reject(forged, prepared, slots, report)


@pytest.mark.parametrize('key,value', [('fp', 3), ('tn', 4.0)])
def test_inconsistent_aggregate_or_type_stays_private(source, key, value):
    raw, prepared, slots, report = source
    fake = deepcopy(report)
    fake['methods']['if_current']['policies']['P_U']['confusion_counts'][key] = value
    _reject(raw, prepared, slots, fake)
