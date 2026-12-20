"""Inspect source-minute label histories without fitting, scoring or modifying inputs.

Counts are exact for the supplied package only. Codec validity establishes
neither source authenticity nor eligibility for model execution.
"""
from __future__ import annotations

from traffic_anomaly import release_inputs, release_minute_contract as codec
from traffic_anomaly._release_minutes import POLICIES, ReleaseMinuteResult, ReleaseSegment


def measure(minutes: ReleaseMinuteResult, segments: tuple[ReleaseSegment, ...]) -> dict:
    """Partition current normal test minutes by past labels on the common H30 axis.

    A non-normal label in both halves contributes to near only. Unknown and
    attack labels remain in place. Neither short history nor a gap is a label.
    """
    try:
        package = codec.decode_release_minute_package(dict(codec.encode_release_minute_package(minutes, segments)))
        source = package.minutes
        times, ordinals, roles = release_inputs._axis(package.segments)
        valid = source.source_valid
        common = release_inputs._eligible(times, ordinals, valid, (True,) * len(times), 30)
        tests = {j: [] for j, s in enumerate(package.segments) if s.role == 'test'}
        for i, ok in enumerate(common):
            if ok and roles[i] == 'test':
                tests[ordinals[i]].append(i)

        result = {}
        for column, policy in enumerate(POLICIES):
            normal = tuple(labels[column] == 'normal' for labels in source.label_kinds)
            clean15 = release_inputs._eligible(times, ordinals, valid, normal, 15)
            clean30 = release_inputs._eligible(times, ordinals, valid, normal, 30)
            rows = []
            for j, endpoints in tests.items():
                current = sum(normal[i] for i in endpoints)
                full = sum(clean30[i] for i in endpoints)
                near = sum(normal[i] and not clean15[i] for i in endpoints)
                far_only = sum(clean15[i] and not clean30[i] for i in endpoints)
                rows.append(dict(id=package.segments[j].id, current=current, full=full,
                                 affected=current - full, near=near, far_only=far_only))
            result[policy] = rows
        return result
    except Exception:
        raise ValueError('HISTORY_REPLAY_MISMATCH') from None
