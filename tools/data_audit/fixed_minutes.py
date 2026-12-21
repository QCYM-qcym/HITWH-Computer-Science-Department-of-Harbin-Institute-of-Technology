"""Detailed rows for a single registered set of invented predictions only.

The existing fixed review remains aggregate-only. A different valid input,
re-sealed result or unavailable method keeps that summary without detail.
"""
from dataclasses import asdict

from traffic_anomaly import release_ae_result_contract as ae
from traffic_anomaly import release_if_result_contract as forest
from traffic_anomaly import release_inputs as inputs

from .gate_design import _digest

_ERROR = 'FIXED_MINUTES_MISMATCH'
_METHODS = ('if_current', 'ae_current', 'ae_h30')
# Canonical digest of the five complete identities, in raw, prepared, IF,
# current AE and H30 AE order. Do not infer identity from counts or scores.
_IDENTITIES = '9265061c97d9d2b66a59544cdd4935b6c36d5c55fe1d1d58268ad54510093bab'
_REVIEW = '2af7b6dd512e68cff3198d97059beb5f5889ef33bfee587157fe317cd33f6a69'
_OUTCOME = {'attack': ('fn', 'tp'), 'normal': ('tn', 'fp'), 'unknown': ('unknown', 'unknown')}


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _registered(raw, prepared, slots, report):
    _require(type(slots) is dict and set(slots) == set(_METHODS))
    observed = [asdict(raw.identity), asdict(prepared.identity)]
    declared = [report['raw_identity'], report['prepared_identity']]
    for name in _METHODS:
        package = slots[name]
        method = report['methods'][name]
        missing = type(package) is str
        _require(method['status'] == (package if missing else 'VERIFIED'))
        observed.append(None if missing else asdict(package.identity))
        declared.append(method['result_identity'])
    digest = _digest(observed)
    _require(digest == _digest(declared))
    return digest == _IDENTITIES


def _cell(name, result, i, labels):
    alarm = result.predictions[i]
    current = history = None
    if name != 'if_current':
        current = result.current_reconstruction_mse[i]
        history = result.history_deviation_reconstruction_mse[i]
    return dict(score=result.scores[i], threshold=result.threshold, prediction=alarm,
                current_mse=current, history_mse=history,
                outcomes={p: _OUTCOME[label][alarm] for p, label in labels.items()})


def project(raw, prepared, slots, report) -> list[dict]:
    """Project an already reviewed tuple. No file access or model execution."""
    try:
        if not _registered(raw, prepared, slots, report):
            return []
        _require(_digest(report) == _REVIEW)
        # Revalidate content against the pinned identities. The codecs also
        # enforce finite scores, strict alarms, Q99 and the AE channel means.
        inputs._bind_upstream(raw)
        inputs.encode_release_input_package(prepared)
        forest.encode_release_if_result_package(slots['if_current'])
        for name in ('ae_current', 'ae_h30'):
            ae.encode_release_ae_result_package(slots[name])

        minutes = prepared.minutes
        labels = prepared.labels
        rows = []
        for i, ordinal in enumerate(minutes.segment_ordinals):
            if prepared.context.segments[ordinal].role != 'test' or not minutes.common_valid[i]:
                continue
            kinds = dict(zip(labels.policies, labels.label_kinds[i], strict=True))
            methods = {name: _cell(name, slots[name].result, i, kinds) for name in _METHODS}
            rows.append(dict(index=i, labels=kinds, methods=methods))
        _require(len(rows) == report['input_test_minutes'] == 16)
        return rows
    except Exception:
        raise ValueError(_ERROR) from None
