"""Check source and saved-parameter agreement without any execution path.

No I/O on source rows or saved directories. The public aggregate checks are
independent. A matched receipt is neither source authentication nor approval.
"""
from __future__ import annotations

from dataclasses import asdict

from traffic_anomaly._release_disk import ReleaseDiskResult
from traffic_anomaly.release_inputs import (
    ReleasePreparedInputs, verify_release_input_derivation,
)
from traffic_anomaly.release_minute_contract import (
    ReleaseMinutePackage, ReleaseMinutePackageIdentity, encode_release_minute_package,
)
from traffic_anomaly.release_model_inputs import (
    pair_release_model_inputs, summarize_release_model_inputs,
)

from . import gate_design, gate_population, gate_profile, gate_receipts


def _require(ok):
    if not ok:
        raise ValueError('GATE_BINDING_MISMATCH')


def _status():
    return dict(gate='BLOCKED', execution_permitted=False,
                source_authentication='NOT_AUTHENTICATED', model_common_valid_minutes=None,
                operations={k: 'NOT_RUN' for k in gate_profile._NOT_RUN})


def _agree(source, population):
    for check in (source, population):
        _require(check['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
                 and check['gate'] == 'BLOCKED' and check['execution_permitted'] is False)
        for key, expected in _status().items():
            if key in check:
                _require(type(check[key]) is type(expected) and check[key] == expected)
        try:
            ReleaseMinutePackageIdentity(**check['raw_identity'])
        except (TypeError, ValueError):
            raise ValueError('GATE_BINDING_MISMATCH') from None
    _require(source['source_authentication'] == 'NOT_AUTHENTICATED'
             and population['model_common_valid_minutes'] is None
             and population['status'] == 'MATCHED'
             and population['scope'] == 'PUBLISHED_AGGREGATES_ONLY'
             and source['raw_identity'] == population['raw_identity'])


def verify_before_save(disk_result, segments):
    """Match the same disk aggregate to both public reference checks before storage."""
    try:
        _require(type(disk_result) is ReleaseDiskResult and type(segments) is tuple)
        source = gate_receipts.verify_receipts(disk_result, segments)
        population = gate_population.verify_population(disk_result.minutes, segments)
        _agree(source, population)
        return dict(_status(), scope='REGISTERED_AGGREGATE_AGREEMENT_ONLY',
                    raw_identity=source['raw_identity'], profile_sha256=source['profile_sha256'],
                    receipts=source, population=population)
    except Exception:
        raise ValueError('GATE_BINDING_MISMATCH') from None


def verify_derivation(disk_result, segments, raw, prepared):
    """Internal equivalence only. Artificial examples are valid for this check.

    No comparison to registered records, no estimation of preprocessing
    statistics, and no assertion about training or external identities.
    """
    try:
        _require(type(disk_result) is ReleaseDiskResult and type(segments) is tuple
                 and type(raw) is ReleaseMinutePackage and type(prepared) is ReleasePreparedInputs)
        # Canonical bytes retain sign bits and type differences that == may erase.
        _require(encode_release_minute_package(disk_result.minutes, segments) ==
                 encode_release_minute_package(raw.minutes, raw.segments))
        replay = verify_release_input_derivation(raw, prepared)
        checks = asdict(replay.checks)
        _require(replay.status == 'MATCHED' and replay.upstream_identity == raw.identity
                 and replay.input_identity == prepared.identity
                 and checks.pop('fit_parameters') == 'NOT_REESTIMATED'
                 and checks.pop('source_authentication') == 'NOT_AUTHENTICATED'
                 and len(checks) == 6 and all(item == 'MATCHED' for item in checks.values()))
        pair = pair_release_model_inputs(raw, prepared)
        saved = summarize_release_model_inputs(pair)
        _require(pair.source_authentication == 'NOT_AUTHENTICATED'
                 and saved['preprocessing_fit']['count'] == replay.fit_count
                 and saved['minute_counts']['total'] == replay.minute_count)
        return dict(_status(), scope='SAVED_PARAMETER_DERIVATION_ONLY',
                    registered_source_check='NOT_PERFORMED',
                    raw_identity=saved['raw_identity'], prepared_identity=saved['prepared_identity'],
                    replay_status=replay.status, fit_parameters=replay.checks.fit_parameters,
                    configuration_sha256=saved['configuration_sha256'],
                    input_common_minutes=saved['minute_counts']['common_valid'],
                    preprocessing_count=replay.fit_count,
                    training_count=saved['model_population']['train_count'],
                    calibration_count=saved['model_population']['calibration_count'],
                    validation_full_history_normal=gate_population.validation_full_history_normal(pair),
                    qualifications=saved['qualification_counts'])
    except Exception:
        raise ValueError('DERIVATION_MISMATCH') from None


def _compare_counts(policies, qualifications, validation_full):
    _require(set(policies) == set(qualifications) == set(validation_full) == {'P_U', 'P_B', 'P_A'})
    for key, expected in policies.items():
        observed = qualifications[key]
        targets = dict(train_full_history_normal=expected['train_normal'],
                       calibration_full_history_normal=expected['calibration_normal'])
        for role in ('validation', 'test'):
            labels, common = expected[role + '_labels'], expected[role + '_common']
            _require(set(labels) == {'normal', 'attack', 'unknown'} and type(common) is int
                     and all(type(n) is int and n >= 0 for n in labels.values()) and sum(labels.values()) == common)
            targets.update({role + '_current_' + kind: n for kind, n in labels.items()})
        _require(type(validation_full[key]) is int and type(expected['validation_normal']) is int
                 and 0 <= validation_full[key] == expected['validation_normal'] <= targets['validation_current_normal']
                 and all(type(v) is int and v >= 0 for v in targets.values())
                 and all(type(v) is int and v >= 0 for v in observed.values())
                 and targets == observed)


def _require_design_match(before, after, proposal):
    _require(proposal['execution_permitted'] is False and proposal['gate'] == 'BLOCKED'
             and proposal['status'] == 'PROPOSED_NOT_FROZEN'
             and before['raw_identity'] == after['raw_identity']
             and before['profile_sha256'] == proposal['profile_sha256']
             and after['configuration_sha256'] == proposal['preparation_sha256'])
    policies = before['population']['policies']
    _compare_counts(policies, after['qualifications'], after['validation_full_history_normal'])
    # The registered audit has no non-normal validation windows. Do not
    # silently relax this pinned check when accepting mixed synthetic cases.
    validation = sum(s['h30'] for s in proposal['segments'] if s['role'] == 'validation')
    _require(all(p['validation_normal'] == p['validation_common'] == validation for p in policies.values()))
    base = policies[proposal['preparation']['audit_fit_policy']]
    for key, value in (('preprocessing_count', base['train_normal']),
                       ('training_count', base['train_normal']),
                       ('calibration_count', base['calibration_normal']),
                       ('input_common_minutes', sum(s['h30'] for s in proposal['segments']))):
        _require(type(after[key]) is int and after[key] == value)


def verify_chain(disk_result, segments, raw, prepared):
    """Review a complete candidate chain. Refuse silent numerical population loss."""
    try:
        before = verify_before_save(disk_result, segments)
        after = verify_derivation(disk_result, segments, raw, prepared)
        proposal = gate_design.review()
        _require_design_match(before, after, proposal)
        return dict(_status(), scope='PUBLIC_AGGREGATES_AND_SAVED_PARAMETER_CONSISTENCY_ONLY',
                    design_sha256=proposal['design_sha256'], pre_save=before, derivation=after)
    except Exception:
        raise ValueError('GATE_BINDING_MISMATCH') from None
