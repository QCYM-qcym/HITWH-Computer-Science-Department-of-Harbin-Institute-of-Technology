"""Independent scalar check for the fixed artificial preparation only.

This checks agreement with the declared rows. It cannot observe which rows
a producer accessed, or distinguish substitutions with identical statistics.
Original saved-state replay remains a separate check on the transformations.
"""
import math

from traffic_anomaly import release_inputs as inputs

RAW_MANIFEST_SHA = 'e96cc05ff014d1ea50c90a87f35d684391e0715b293e440957ab713ab4f11dbb'
_FIT = tuple(range(30, 48))
_MASK = tuple(30 <= i < 48 for i in range(176))
_ERROR = 'ARTIFICIAL_STATISTICS_MISMATCH'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _bind(raw, prepared):
    # Screen unrelated packages cheaply, then verify rather than trusting
    # the declared identities (including a copied artificial manifest).
    _require(type(raw) is inputs.ReleaseMinutePackage
             and raw.identity.manifest_sha256 == RAW_MANIFEST_SHA
             and len(raw.minutes.values) == len(_MASK)
             and type(prepared) is inputs.ReleasePreparedInputs
             and type(prepared.context) is inputs.ReleaseInputContext
             and inputs._same(prepared.context.upstream, raw.identity)
             and inputs._same(prepared.context.minute_count, len(_MASK)))
    # Re-encode both packages. The codecs check strict scalar types, finite
    # values, 13-column rows, labels, valid masks and configuration identity.
    inputs._bind_upstream(raw)
    inputs.encode_release_input_package(prepared)
    context, state, labels = prepared.context, prepared.preprocessing, prepared.labels
    _require(inputs._same(context.segments, raw.segments)
             and inputs._same(prepared.minutes.raw_valid, raw.minutes.source_valid)
             and inputs._same(labels.label_kinds, raw.minutes.label_kinds))
    # Only the policy and epsilon vary within the validated input rules.
    config = context.configuration
    _require(config.audit_fit_policy == 'P_U' and config.epsilon == 1e-6)
    _require(labels.fit_indices == _FIT and labels.fit_mask == _MASK
             and state.n_samples_seen == len(_FIT)
             and state.fit_rows_sha256 == inputs._rows_sha(raw.minutes, _FIT))


def _check_column(values, saved_mean, saved_scale):
    logged = tuple(math.log1p(x) for x in values)
    if min(logged) == max(logged):
        _require(saved_scale == 1.0)
        mean = logged[0]
    else:
        mean = math.fsum(logged) / len(logged)
        # Population variance, with denominator 18.
        variance = math.fsum((x - mean) ** 2 for x in logged) / len(logged)
        _require(inputs._close(saved_scale, math.sqrt(variance)))
    _require(inputs._close(saved_mean, mean))


def verify_statistics(raw, prepared) -> None:
    """Validate the fixed artificial fit without invoking the producer's estimator."""
    try:
        _bind(raw, prepared)
        state = prepared.preprocessing
        columns = zip(*(raw.minutes.values[i] for i in _FIT), strict=True)
        for values, mean, scale in zip(columns, state.mean, state.scale, strict=True):
            _check_column(values, mean, scale)
    except (ValueError, TypeError, AttributeError, ArithmeticError, LookupError, RuntimeError):
        raise ValueError(_ERROR) from None
