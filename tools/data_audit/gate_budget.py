"""D5 resource proposal and offline observation checks; never launches a job.

The only intended scope is one proposed current13 IF trial. A finding-free
observation says nothing about unobserved peaks or authorization.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import sys

from traffic_anomaly import _release_disk as disk
from traffic_anomaly import release_if_evaluation as evaluation
from traffic_anomaly import release_if_evaluation_cli as base
from traffic_anomaly import release_if_result_contract as result
from traffic_anomaly import release_inputs as inputs
from traffic_anomaly import release_minute_contract as raw

from . import gate_design, gate_profile, gate_resources, if_breakdown_cli

_MIB = 2**20
_SOURCE = dict(source_count=5, source_bytes=1_152_270_765, logical_rows=2_099_976, calendar_minutes=2439)
_LIMITS = dict(database_bytes=512*_MIB, working_set_bytes=1024*_MIB,
               task_bytes=768*_MIB, logged_bytes=4*_MIB, read_seconds=900,
               elapsed_seconds=1790, recovery_seconds=10, attempts=1)
_OUTPUT = dict(raw=raw.PACKAGE_TOTAL_BYTE_LIMIT, prepared=inputs.PACKAGE_TOTAL_BYTE_LIMIT,
               result=result.PACKAGE_TOTAL_BYTE_LIMIT, original=evaluation.EVALUATION_BYTE_LIMIT,
               breakdown=if_breakdown_cli.BREAKDOWN_BYTE_LIMIT, html=if_breakdown_cli.HTML_BYTE_LIMIT)


@dataclass(frozen=True, slots=True)
class Observation:
    """Aggregate, path-free end observation for a single attempt."""
    source_count: int
    source_bytes: int
    logical_rows: int
    calendar_minutes: int
    database_bytes: int
    working_set_bytes: int
    task_bytes: int
    read_seconds: float
    elapsed_seconds: float
    direct_child: bool
    reaped: bool
    cleanup: str
    exit_code: int
    attempts: int
    output_bytes: int
    logged_bytes: int


def assess_observation(obs: Observation):
    """Check proposed aggregate limits only. This is not real-time enforcement."""
    integers = (*_SOURCE, 'database_bytes', 'working_set_bytes', 'task_bytes', 'attempts',
                'output_bytes', 'logged_bytes')
    if (type(obs) is not Observation
            or not all(type(getattr(obs, k)) is int and getattr(obs, k) >= 0 for k in integers)
            or min(obs.database_bytes, obs.working_set_bytes, obs.task_bytes) == 0
            or not all(type(v) is float and math.isfinite(v) and v >= 0
                       for v in (obs.read_seconds, obs.elapsed_seconds))
            or type(obs.direct_child) is not bool or type(obs.reaped) is not bool
            or type(obs.cleanup) is not str or obs.cleanup not in ('CLEANED', 'INCOMPLETE', 'FAILED')
            or type(obs.exit_code) is not int):
        raise ValueError('INVALID_OBSERVATION')
    findings = [
        ('SOURCE_MISMATCH', any(getattr(obs, k) != v for k, v in _SOURCE.items())),
        ('DATABASE_LIMIT', obs.database_bytes > _LIMITS['database_bytes']),
        ('WORKING_SET_LIMIT', obs.working_set_bytes > _LIMITS['working_set_bytes']),
        ('TASK_LIMIT', obs.task_bytes > _LIMITS['task_bytes']),
        ('LOG_LIMIT', obs.logged_bytes > _LIMITS['logged_bytes']),
        ('OUTPUT_LIMIT', obs.output_bytes > sum(_OUTPUT.values())),
        ('AGGREGATION_TIMEOUT', obs.read_seconds >= _LIMITS['read_seconds']),
        ('TASK_TIMEOUT', obs.elapsed_seconds >= _LIMITS['elapsed_seconds']),
        ('PROCESS_UNVERIFIED', not obs.direct_child),
        ('CHILD_NOT_REAPED', not obs.reaped),
        ('CLEANUP_INCOMPLETE', obs.cleanup != 'CLEANED'),
        ('NONZERO_EXIT', obs.exit_code != 0),
        ('ATTEMPT_COUNT', obs.attempts != _LIMITS['attempts']),
        ('INCOHERENT_OBSERVATION', obs.elapsed_seconds < obs.read_seconds or
         obs.task_bytes < max(obs.database_bytes, obs.output_bytes + obs.logged_bytes)
         or obs.database_bytes % disk._PAGE_SIZE != 0 or obs.output_bytes == 0),
    ]
    return dict(scope='DRAFT_OBSERVATION_LIMITS_ONLY', findings=[k for k, failed in findings if failed],
                gate='BLOCKED', execution_permitted=False)


def review():
    """Reconcile template and historical evidence. No real paths or credentials."""
    profile = gate_profile.report()
    gate_profile.require_reviewed(profile)
    proposed = gate_design.review()
    history = gate_resources.review().copy()
    digest = history.pop('review_sha256', None)
    if digest != '7495a089c29a7f5aa9642cbbab0407984a152e69436e881cc04df5bd377ccda2' or (
            digest != gate_design._digest(history)):
        raise ValueError('RESOURCE_REVIEW_MISMATCH')
    scale = history['stages'][-1]
    scope = dict(source_count=len(profile['resources']), source_bytes=profile['source_bytes'],
                 logical_rows=profile['source_rows'], calendar_minutes=profile['calendar_minutes'])
    disk._validate_budget(disk.ReleaseDiskBudget(scope['source_bytes'], scope['logical_rows'],
                                               _LIMITS['database_bytes'], _LIMITS['read_seconds']))
    if not (scope == _SOURCE and history['real_execution_budget'] is None
            and history['real_execution'] == 'NOT_RUN' and history['execution_permitted'] is False
            and history['gate'] == 'BLOCKED' and history['scope'] == 'HISTORICAL_ARTIFICIAL_WORKLOAD_ONLY'
            and scale['rows'] == scope['logical_rows'] and scale['source_bytes'] != scope['source_bytes']
            and proposed['profile_sha256'] == profile['profile_sha256']
            and proposed['real_execution_budget'] is None and proposed['execution_permitted'] is False
            and proposed['models']['if_current']['release_view'] == 'current13'
            and _LIMITS['database_bytes'] + _LIMITS['logged_bytes'] + sum(_OUTPUT.values())
            <= _LIMITS['task_bytes']):
        raise ValueError('RESOURCE_REVIEW_MISMATCH')
    return dict(status='PROPOSED_NOT_APPROVED', scope='SINGLE_CURRENT13_IF_TRIAL_PROPOSAL',
                gate='BLOCKED', execution_permitted=False, declared_budget=None,
                maximum_new_source_bytes=0, real_resource_observations=None,
                design_sha256=proposed['design_sha256'], historical_scale=scale,
                historical_review_sha256=digest,
                proposal=dict(scope, **_LIMITS), payload_limits=dict(_OUTPUT),
                max_payload_output_bytes=sum(_OUTPUT.values()),
                bounds='PROPOSAL_ONLY_NO_PROCESS_OR_FILESYSTEM_ENFORCEMENT')


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        return base._error('INVALID_ARGUMENTS')
    try:
        payload = json.dumps(review(), sort_keys=True, allow_nan=False) + '\n'
        base._write(sys.stdout, payload.encode('utf-8'))
    except base._CLIError:
        return base._error('OUTPUT_ERROR')
    except KeyboardInterrupt:
        return base._error('INTERRUPTED')
    except Exception:
        return base._error('RESOURCE_REVIEW_MISMATCH')
    return 0


if __name__ == '__main__':
    raise SystemExit(base._finish_process(main()))
