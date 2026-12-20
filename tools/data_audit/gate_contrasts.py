"""Review saved G13U inputs against the proposed AE comparisons, without a model.

The two old release views describe public v1 input/configuration compatibility.
No source is admitted here, including the restricted artificial 492 fixture.
Only shared input eligibility is observed. No scores or thresholds are made.
"""
from __future__ import annotations

from dataclasses import asdict

import numpy as np

from traffic_anomaly import candidate_ae_profiles as profiles
from traffic_anomaly import release_ae_result_contract as contract
from traffic_anomaly import release_autoencoder as ae
from traffic_anomaly import release_inputs as inputs
from traffic_anomaly import release_model_inputs as pairing
from traffic_anomaly.release_minute_contract import ReleaseMinutePackage

from . import gate_design, gate_population

_ERROR = 'AE_CONTRAST_MISMATCH'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _inspect_model(name, item, summary):
    """Probe the v1 result validators, including the rejected capacity/current alias."""
    view, count_field = {
        'ae_current': ('current13', 'prepared_valid'),
        'ae_h15': ('h15_26', 'history_h15_valid'),
        'ae_h30': ('h30_26', 'history_h30_valid'),
        'ae_capacity': ('current13', 'prepared_valid'),
    }[name]
    cfg = item['configuration']
    history = {'ae_h15': 15, 'ae_h30': 30}.get(name)
    template = profiles.resolve_candidate_ae_configuration(
        'history_ae' if history else 'current_ae', history,
        model_profile_id=(profiles.CAPACITY492_MODEL_PROFILE_ID
                          if name == 'ae_capacity' else profiles.MODEL_PROFILE_ID))
    _require(profiles.strict_configuration_equal(cfg, template))
    _require(cfg['input_width'] == len(summary['feature_columns'][view]))
    rejection = {'ae_h15': 'INCOMPATIBLE_PACKAGE', 'ae_capacity': 'INCONSISTENT_PACKAGE'}.get(name)
    try:
        contract._view(view)
        contract._configuration(cfg, view)
    except contract.ReleaseAEResultPackageError as error:
        _require(rejection is not None and error.code == rejection)
        supported = False
    else:
        _require(rejection is None)
        supported = True
    _require(item['release_view'] == (view if supported else None))
    return dict(input_view=view, input_width=cfg['input_width'],
        input_valid_minutes=summary['minute_counts'][count_field],
        configuration_sha256=gate_design._digest(cfg), parameter_count=cfg['parameter_count'],
        release_view=item['release_view'], release_v1_supported=supported)


def _check_common_inputs(pair, prepared):
    """Restrict the H15 template to the same rows as current and H30."""
    pop = pair.population
    common = tuple(i for i, ok in enumerate(prepared.minutes.common_valid) if ok)
    _require(pair.joined_h15 == prepared.joined(15) and pair.joined_h30 == prepared.joined(30))
    _require(set(pop.train_indices).isdisjoint(pop.calibration_indices))
    _require(set(pop.train_indices).union(pop.calibration_indices).issubset(common))
    # _admit is the release numerical-input check. It never builds an estimator.
    # It checks both joined views, but materializes only the two supported ones.
    absent = ('NO_TRAINING_NORMAL' if not pop.train_indices else
              'NO_CALIBRATION_NORMAL' if not pop.calibration_indices else None)
    for view in ('current13', 'h30_26'):
        try:
            numeric = ae._admit(pair, view)
        except ae.ReleaseAEError as error:
            _require(absent is not None and error.code == absent)
        else:
            _require(absent is None and numeric.common_indices == common
                     and numeric.train_indices == pop.train_indices
                     and numeric.calibration_indices == pop.calibration_indices)
    for view in ('h15_26', 'current_ae13_capacity492'):
        try:
            ae._admit(pair, view)
        except ae.ReleaseAEError as error:
            _require(error.code == 'INVALID_AE_ARGUMENTS')
        else:
            raise ValueError(_ERROR)
    with np.errstate(over='ignore', invalid='ignore'):
        for rows in (prepared.minutes.current_values, pair.joined_h15, pair.joined_h30):
            _require(np.isfinite(np.asarray([rows[i] for i in common], dtype=np.float32)).all())


def _missing(qualification, validation_full):
    supply = dict(train_normal=qualification['train_full_history_normal'],
        validation_normal=validation_full, calibration_normal=qualification['calibration_full_history_normal'],
        test_normal=qualification['test_current_normal'], test_attack=qualification['test_current_attack'])
    return [name for name, count in supply.items() if not count]


def review_ae_contrasts(raw: ReleaseMinutePackage, prepared: inputs.ReleasePreparedInputs) -> dict:
    """Return one bounded, aggregate-only, proposal-bound input review."""
    try:
        replay = inputs.verify_release_input_derivation(raw, prepared)
        _require(replay.status == 'MATCHED' and replay.upstream_identity == raw.identity
                 and replay.input_identity == prepared.identity and replay.checks ==
                 inputs.ReleaseReplayChecks(*('MATCHED',) * 6, 'NOT_REESTIMATED', 'NOT_AUTHENTICATED'))
        design = gate_design.review()
        descriptor = design.copy()
        _require(descriptor.pop('design_sha256') == gate_design._digest(descriptor)
                 and design['status'] == 'PROPOSED_NOT_FROZEN' and design['decisions']['D4'] == 'PROPOSED'
                 and design['gate'] == 'BLOCKED' and design['execution_permitted'] is False
                 and design['unsupported_release_views'] == ['ae_h15', 'ae_capacity'])
        _require(prepared.context.configuration_sha256 == design['preparation_sha256'])
        pair = pairing.pair_release_model_inputs(raw, prepared)
        summary = pairing.summarize_release_model_inputs(pair)
        _require(summary['raw_identity'] == asdict(raw.identity)
                 and summary['prepared_identity'] == asdict(prepared.identity)
                 and summary['configuration_sha256'] == design['preparation_sha256']
                 and pair.population.policy == design['evaluation']['primary'] == 'P_U')
        _check_common_inputs(pair, prepared)
        models = {name: _inspect_model(name, design['models'][name], summary)
                  for name in ('ae_current', 'ae_h15', 'ae_h30', 'ae_capacity')}
        validation = gate_population.validation_full_history_normal(pair)
        policy = pair.population.policy
        missing = _missing(summary['qualification_counts'][policy], validation[policy])
        return dict(schema='G13U_AE_CONTRAST_REVIEW_V1',
            status='INSUFFICIENT_SUPPLY' if missing else 'INPUTS_REVIEWED', missing_supply=missing,
            scope='SAVED_INPUT_AND_TEMPLATE_REVIEW_ONLY', gate='BLOCKED', execution_permitted=False,
            model_execution='NOT_RUN', source_authentication='NOT_AUTHENTICATED',
            registered_source_check='NOT_PERFORMED', model_common_valid_minutes=None,
            replay_status=replay.status, fit_parameters=replay.checks.fit_parameters,
            design_sha256=design['design_sha256'], configuration_sha256=summary['configuration_sha256'],
            raw_identity=summary['raw_identity'], prepared_identity=summary['prepared_identity'],
            training_count=summary['model_population']['train_count'],
            calibration_count=summary['model_population']['calibration_count'],
            input_common_minutes=summary['minute_counts']['common_valid'],
            common_mask_sha256=inputs._mask_sha(prepared.minutes.common_valid),
            train_mask_sha256=inputs._mask_sha(pair.population.train_mask),
            calibration_mask_sha256=inputs._mask_sha(pair.population.calibration_mask),
            validation_full_history_normal=validation,
            qualification_counts=summary['qualification_counts'], models=models)
    except Exception:
        raise ValueError(_ERROR) from None
