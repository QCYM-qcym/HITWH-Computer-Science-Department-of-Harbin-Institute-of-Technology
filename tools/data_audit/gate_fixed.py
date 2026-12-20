"""Review fixed saved predictions against all five proposed positions.

There is no v1 codec for H15 or the capacity control. Never present the three
supported positions as a complete comparison. No repository of models, fitting,
path, online execution, or decision about the real data is part of this tool.
"""
from __future__ import annotations

from dataclasses import asdict
import json

import numpy as np

from traffic_anomaly import release_ae_result_contract as ae
from traffic_anomaly import release_if_evaluation as evaluation
from traffic_anomaly import release_if_result_contract as forest
from traffic_anomaly.release_model_inputs import pair_release_model_inputs

from .ae_binding import verify_ae_binding
from .gate_contrasts import review_ae_contrasts
from .gate_design import _digest

_ROSTER = ('if_current', 'ae_current', 'ae_h15', 'ae_h30', 'ae_capacity')
_VIEWS = {'if_current': 'current13', 'ae_current': 'current13', 'ae_h30': 'h30_26'}
_STATES = ('NOT_RUN', 'FAILED', 'TIMEOUT', 'RESOURCE_LIMIT')
_ERROR = 'FIXED_REVIEW_MISMATCH'


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _missing(state):
    return dict(status=state, result_identity=None, policies=None)


def _entry(key, package, pair, audit, calendar, common):
    if type(package) is str:
        _require(package in _STATES)
        return _missing(package)
    if key == 'if_current':
        _require(type(package) is forest.ReleaseIFResultPackage)
        forest.verify_release_if_result_pair(package, pair)
    else:
        _require(type(package) is ae.ReleaseAEResultPackage)
        verify_ae_binding(package, pair)
        _require(_digest(asdict(package.result.configuration)) == audit['models'][key]['configuration_sha256'])
    result = package.result
    _require(result.view == _VIEWS[key])
    scored = np.asarray(result.scored_mask, dtype=np.bool_)
    _require(np.array_equal(scored, common))
    # Both codecs check every non-missing prediction against that method's
    # own saved scores and threshold. Null predictions remain unscored.
    alarms = np.asarray([v is True for v in result.predictions], dtype=np.bool_)
    labels = pair.labels.saved.label_kinds
    policies = {}
    for column, name in enumerate(evaluation._POLICIES):
        normal = np.asarray([row[column] == 'normal' for row in labels], dtype=np.bool_)
        attack = np.asarray([row[column] == 'attack' for row in labels], dtype=np.bool_)
        policies[name] = evaluation._policy_report(
            normal, attack, calendar & common, alarms, calendar, scored, calendar & ~common)
    return dict(status='VERIFIED', result_identity=asdict(package.identity), policies=policies)


def review_fixed_predictions(raw, prepared, slots) -> dict:
    """Explicitly declare all three supported slots as saved packages or states.

    A state is a caller declaration, not evidence a run took place. Invalid
    packages abort the whole review. The two unsupported slots are immutable.
    A small artificial example can be inspected below the IF proposal minimum
    but must carry its actual count and must not claim proposal acceptance.
    """
    try:
        _require(type(slots) is dict and len(slots) == len(_VIEWS)
                 and all(type(k) is str for k in slots) and slots.keys() == _VIEWS.keys())
        supplied = slots.copy()
        audit = review_ae_contrasts(raw, prepared)
        pair = pair_release_model_inputs(raw, prepared)
        calendar = np.asarray([role == 'test' for role in pair.roles], dtype=np.bool_)
        common = np.asarray(pair.prepared_minutes.common_valid, dtype=np.bool_)
        _require(common.shape == calendar.shape and audit['input_common_minutes'] == int(common.sum()))
        methods = {}
        for name in _ROSTER:
            if name not in _VIEWS:
                _require(audit['models'][name]['release_v1_supported'] is False)
                methods[name] = _missing('UNSUPPORTED_V1')
            else:
                methods[name] = _entry(name, supplied[name], pair, audit, calendar, common)
        missing = [k for k, item in methods.items() if item['status'] != 'VERIFIED']
        _require('ae_h15' in missing and 'ae_capacity' in missing)
        report = {k: audit[k] for k in (
            'gate', 'execution_permitted', 'model_common_valid_minutes', 'source_authentication',
            'design_sha256', 'configuration_sha256', 'raw_identity', 'prepared_identity',
            'training_count', 'calibration_count', 'input_common_minutes', 'common_mask_sha256',
            'train_mask_sha256', 'calibration_mask_sha256', 'missing_supply')}
        report.update(schema='G13U_FIXED_REVIEW_V1', scope='FIXED_PACKAGE_REVIEW_ONLY',
            status='INCOMPLETE_ROSTER', model_execution='NOT_AUTHENTICATED',
            state_basis='CALLER_DECLARED_WHEN_NO_PACKAGE', input_test_minutes=int((common & calendar).sum()),
            missing_methods=missing, methods=methods, if_template_minimum=32,
            if_template_met=audit['training_count'] >= 32)
        _require(len(json.dumps(report, allow_nan=False).encode('utf-8')) <= 32768)
        return report
    except Exception:
        raise ValueError(_ERROR) from None
