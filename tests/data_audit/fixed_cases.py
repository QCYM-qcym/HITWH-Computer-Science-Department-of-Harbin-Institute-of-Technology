"""SYNTHETIC_ONLY saved results on the three-day artificial IF calendar.

All scores, loss histories and runtime declarations are invented. No estimator,
weights, source data, or real model execution is needed to exercise the codecs.
"""
from pathlib import Path
from types import SimpleNamespace


def _ae(pair, view):
    from traffic_anomaly import release_ae_result_contract as codec
    from traffic_anomaly import release_autoencoder as ae

    if view == 'current13':
        calibration = (1., 2., 3., 4., 4.)
        alarms = {35, 71, 137, 140, 141, 142, 144, 146, 177, 179}
        distance = 1.
    elif view == 'h30_26':
        calibration = (1., 3., 8., 8., 8.)
        alarms = {36, 71, 138, 139, 143, 145, 146, 179, 180, 181}
        distance = 2.
    else:
        raise ValueError('unknown_artificial_view')

    pop, config = pair.population, pair.configuration
    valid = pair.prepared_minutes.common_valid
    saved = dict(zip(pop.calibration_indices, calibration, strict=True))
    threshold = calibration[-1]
    scores = tuple(saved.get(i, threshold + distance if i in alarms else threshold) if ok else None
                   for i, ok in enumerate(valid))
    predictions = tuple(None if s is None else s > threshold for s in scores)
    columns = tuple('current:' + name for name in config.feature_names)
    current = scores
    past = (None,) * len(scores)
    if view == 'h30_26':
        columns += tuple('residual_h30:' + name for name in config.feature_names)
        current = tuple(None if s is None else s - .5 for s in scores)
        past = tuple(None if s is None else s + .5 for s in scores)
    result = ae.ReleaseAEResult(
        'c17-release-ae-engineering-v1', 'IN_MEMORY_ENGINEERING_NUMERICAL_RESULT_ONLY', view,
        pair.raw_identity, pair.prepared_identity, pair.configuration_sha256,
        columns, scores, predictions, valid, current, past, threshold,
        pop.train_indices, pop.calibration_indices, pop.preprocessing_fit_indices,
        (.5, .4, .3, .2, .1), ae._configuration(view)[1],
        ae.ReleaseAECalibration(.99, 'linear', 'STRICT_GREATER', len(calibration), calibration.count(threshold), 0),
        ae.ReleaseAERuntime('3.14.0', '2.5.4', '2.14.1+cpu', 'cpu', 2, 3))
    declarations = codec.ReleaseAEResultDeclarations(
        pair.raw_identity, pair.prepared_identity, pair.configuration_sha256,
        pair.source_schema_id, pair.source_authentication, pair.time_basis,
        config.policy_status, config.audit_fit_policy, pair.segments, len(valid))
    package = codec.make_release_ae_result_package(result, declarations)
    return codec.decode_release_ae_result_package(dict(codec.encode_release_ae_result_package(package)))


def fixed_case(history_failure=False):
    from tests.core.test_release_if_breakdown_oracle import multi_day_case
    from traffic_anomaly import release_if_result_contract as codec
    from traffic_anomaly.release_inputs import decode_release_input_package

    # Keep the exact registered artificial input bytes. Re-preparing with
    # another NumPy CPU dispatch can change float bits and hence every result
    # identity, even though the existing derivation check accepts the values.
    prepared = None
    if not history_failure:
        folder = Path(__file__).resolve().parents[1] / 'fixtures' / 'fixed-demo-prepared-v1'
        prepared = decode_release_input_package({p.name: p.read_bytes() for p in folder.glob('*.json')})
    source = multi_day_case(history_failure=history_failure, saved_prepared=prepared)
    package = codec.decode_release_if_result_package(dict(codec.encode_release_if_result_package(source.package)))
    return SimpleNamespace(raw=source.raw, prepared=source.prepared, pair=source.pair,
                           package=package, current=_ae(source.pair, 'current13'), h30=_ae(source.pair, 'h30_26'))
