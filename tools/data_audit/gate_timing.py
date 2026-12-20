"""Conditional event-time constraints on the historical offline flow generator.

The commit is a reference implementation, never an authenticated build of
the release. No archive, index, network access, model or execution permit.
"""
from . import gate_profile, gate_report, gate_unresolved

REVIEWED_SHA256 = '653062aa3b08bd28f614bc47cc94a238af761366f748aa621efbeaf2c4841dd3'
_ERROR = 'GATE_TIMING_UNAVAILABLE'
_ASSUMPTIONS = (
    'REFERENCE_IPV4_DEFAULT_PATH_FOR_PROTOCOL_ZERO',
    'ONE_ORDERED_INPUT_AND_GENERATOR_PER_DAY_NO_STATE_RESET',
    'DIRECTIONAL_IDS_AND_BIDIRECTIONAL_KEYS_PRESERVED_NO_COLLISIONS',
    'EACH_FLOW_EMITTED_AT_MOST_ONCE_OMISSIONS_ALLOWED',
    'START_AND_DURATION_EXACT_MICROSECONDS_NO_NARROWING_LOSS',
    'ONE_INTEGER_TIMEOUT_US_STRICT_GREATER_THAN',
    'PUBLISHED_COMPLETION_BUCKETS_AND_TEST_INTERVALS_PRESERVED',
)


def _report():
    from . import gate_crossing, gate_timeout

    prior = gate_unresolved.load_report()
    old, cfg, audit, _ = gate_profile.read_evidence()
    data = audit['actual_result']
    if old['candidate_registration'] != cfg['candidate_registration']:
        raise ValueError(_ERROR)
    timeouts = gate_timeout.bounds(old, data)
    crossing = gate_crossing.bounds(old, data)
    occupied = prior['occupancy']['test']['h30']
    tests = prior['occupancy']['segments'][3:]
    tail_caps = [day['tail_max'] for day in timeouts['days'][1:]]
    # Removing every possible EOF release can erase at most one occupied
    # minute per row. This weaker bound does not imply a minute crossing.
    trigger_floor = max(0, occupied['occupied'] - sum(tail_caps))
    past = []
    for day, count, cap in zip(crossing['days'], tests, tail_caps, strict=True):
        if (day['id'] != count['id'] or day['h30']['targets'] != count['h30']['total']
                or day['h30']['occupied'] != count['h30']['occupied']):
            raise ValueError(_ERROR)
        past.append(max(0, count['h30']['past_min'] - cap))
    rows = data['unresolved']['all_source']['record_count']
    if (timeouts['rows'] != rows or crossing['min_gap_us'] != timeouts['timeout_min_us'] + 1
            or not 0 <= crossing['h30_min'] <= occupied['occupied'] <= occupied['total']):
        raise ValueError(_ERROR)
    shared = ('profile_sha256', 'supply_sha256', 'source_authentication', 'gate',
              'execution_permitted', 'model_common_valid_minutes', 'model_execution', 'formal_experiments')
    return dict(schema='G13U_RELEASE_TIMING_V1', scope='CONDITIONAL_PACKET_CLOCK_ONLY',
                assumptions=list(_ASSUMPTIONS), occupancy_sha256=prior['report_sha256'],
                reference_commit='13a061520b862d605eea746c79ca4033b30d98fc',
                generator_commit_binding=None, generator_configuration_binding=None,
                export_delay_us=None, score_changes=None, affected_minute_ids=None,
                physical_protocol=prior['physical_protocol'], unresolved_rows=rows,
                common_test_minutes=occupied['total'], test_occupied=occupied['occupied'],
                common_with_trigger_min=trigger_floor, daily_past30_with_trigger_min=past,
                timeout=timeouts, crossing=crossing, **{k: prior[k] for k in shared})


def load_report():
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_TIMING')


if __name__ == '__main__':
    raise SystemExit(main())
