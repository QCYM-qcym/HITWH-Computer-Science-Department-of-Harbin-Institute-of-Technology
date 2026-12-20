"""Reproduce the review-only pilot proposal from pinned public evidence.

No input package, dataset location, trainer, model runtime, approvals or CLI
options. This receipt describes engineering templates and missing comparisons.
Neither a successful check nor the digest is an authorization to execute.
"""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import json
import sys

from traffic_anomaly import candidate_ae_profiles as profiles
from traffic_anomaly import release_autoencoder as ae
from traffic_anomaly import release_if_evaluation_cli as base
from traffic_anomaly import release_iforest as forest
from traffic_anomaly import release_inputs as prep

from . import gate_profile

_PROFILE = 'c1d3714917aebac45a7dac1df164e667b71f95b95d713786d040c42cb5645f87'


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode('utf-8')).hexdigest()


def _require(condition):
    if not condition:
        raise ValueError('REVIEW_REQUIRED')


def _models():
    # Use the same parameter resolvers as the repository. No network is built.
    baseline = asdict(forest._configuration(13, 150))
    models = {'if_current': dict(release_view='current13', configuration=baseline,
                                 score_rule='NEGATIVE_SCORE_SAMPLES')}
    current = ae._configuration('current13')[0]
    history = ae._configuration('h30_26')[0]
    short = profiles.resolve_candidate_ae_configuration('history_ae', 15)
    wide = profiles.resolve_candidate_ae_configuration(
        'current_ae', model_profile_id=profiles.CAPACITY492_MODEL_PROFILE_ID)
    _require(profiles.strict_configuration_equal(short, dict(history, history_window=15)))
    _require(profiles.strict_configuration_equal(wide, dict(current,
        model_profile_id=profiles.CAPACITY492_MODEL_PROFILE_ID,
        architecture=[13, 14, 3, 14, 13], parameter_count=492)))
    for key, cfg, view in (('ae_current', current, 'current13'), ('ae_h15', short, None),
                           ('ae_h30', history, 'h30_26'), ('ae_capacity', wide, None)):
        layers = cfg['architecture']
        _require(sum((x + 1) * y for x, y in zip(layers, layers[1:])) == cfg['parameter_count'])
        models[key] = dict(release_view=view, configuration=cfg)
    return models


def review():
    base = gate_profile.report().copy()
    _require(base.pop('profile_sha256') == _digest(base) == _PROFILE)
    _require(base['gate'] == 'BLOCKED' and base['execution_permitted'] is False
             and base['model_common_valid_minutes'] is None)
    config = prep.ReleasePreparationConfig(
        1, 'c17-release-log1p-mad-input-rules-v1', tuple(base['feature_order']),
        (15, 30), 30, 1e-6, 'P_U', 'AUDIT_ONLY')
    prep._config(config)
    descriptor = dict(
        schema_version=1, status='PROPOSED_NOT_FROZEN', gate=base['gate'],
        execution_permitted=False, profile_sha256=_PROFILE,
        decisions=dict(D1='PROPOSED', D2='PROPOSED', D3='PROPOSED', D4='PROPOSED',
                       D5='NOT_APPROVED', D6='NOT_APPROVED'),
        source_authentication=base['source_authentication'], time_basis=base['time_basis'],
        segments=base['segments'], interval='LEFT_CLOSED_RIGHT_OPEN',
        model_common_valid_minutes=None, operations=base['operations'],
        preparation=prep._plain(config), preparation_sha256=prep._config_sha(config),
        input_rule='LOG1P_TRAIN_POPULATION_STD_CONSTANT_SCALE_ONE_PRIOR_WINDOW_MEDIAN_MAD',
        template_scope='ENGINEERING_TEMPLATES_ONLY', models=_models(),
        unsupported_release_views=['ae_h15', 'ae_capacity'],
        selection='FIXED_NO_SEARCH', pilot_first='if_current',
        calibration=dict(scope='SEPARATE_NORMAL_COMMON_PER_METHOD', quantile=.99,
                         method='linear', alarm='STRICT_GREATER'),
        evaluation=dict(primary='P_U', sensitivity=['P_B', 'P_A'], point_adjust=False,
                        predictions='FIXED_WITHIN_METHOD', unit='minute',
                        comparison='INTERSECTION_OF_REGISTERED_METHODS',
                        high_group='TRAIN_NORMAL_COMMON_COMPLETIONS_LINEAR_Q90_STRICT_GREATER'),
        real_execution_budget=None,
    )
    digest = _digest(descriptor)
    # A changed default must never silently rewrite this dated proposal.
    _require(digest == 'ad6f8431e61935a888783ac4eb527484ce5ec31774f96d742b96e2fb6e954799')
    return dict(descriptor, design_sha256=digest)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        print('BLOCKED: no arguments accepted', file=sys.stderr)
        return 2
    try:
        output = json.dumps(review(), sort_keys=True, indent=2, allow_nan=False)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError,
            RuntimeError, ArithmeticError, RecursionError):
        print('BLOCKED: evidence or engineering configuration changed', file=sys.stderr)
        return 2
    try:
        base._write(sys.stdout, (output + '\n').encode('utf-8'))
    except base._CLIError:
        return base._error('OUTPUT_ERROR')
    except KeyboardInterrupt:
        return base._error('INTERRUPTED')
    return 0


if __name__ == '__main__':
    raise SystemExit(base._finish_process(main()))
