"""Join separately reviewed aggregates, without accepting caller-supplied data."""
from . import (gate_backward, gate_benchmark, gate_direction_history, gate_lengths,
               gate_profile, gate_report, gate_timing, gate_unresolved, gate_zero)

REVIEWED_SHA256 = '6f7f0ab37f784f62a237d198dea830cad2e6fd587f6dec148dec0a709a959350'
_ERROR = 'GATE_DIRECTION_UNAVAILABLE'
_ASSUMPTIONS = (
    'SAME_RELEASE_AND_FAITHFUL_DIRECTIONAL_COUNTS',
    'REFERENCE_IPV4_KEYS_AND_DIRECTIONS_PRESERVED',
    'NONNEGATIVE_INTEGER_PAYLOADS_AND_SYNCHRONIZED_DIRECTIONAL_LISTS',
    'COUNT_AND_SEGMENT_AVERAGE_THRESHOLDS_PRESERVED',
    'EMPTY_DIRECTION_AND_PROTOCOL_ZERO_OR_ONE_HAVE_ZERO_HEADER_SUM',
    'HISTORY_BOUND_USES_REGISTERED_COMMON_VALID_MINUTES_ONLY',
    'TRIGGER_AND_CROSSING_CLAIMS_REQUIRE_SEPARATE_PACKET_CLOCK_ASSUMPTIONS',
)


def _report():
    benchmark = gate_benchmark.load_report()
    zero = gate_zero.load_report()
    timing = gate_timing.load_report()
    unresolved = gate_unresolved.load_report()
    shared = ('profile_sha256', 'supply_sha256', 'source_authentication', 'gate', 'execution_permitted',
              'model_common_valid_minutes', 'model_execution', 'formal_experiments')
    if (any(other[k] != benchmark[k] for other in (zero, timing, unresolved) for k in shared)
            or timing['occupancy_sha256'] != unresolved['report_sha256']
            or benchmark['script_matches_report'] is not False):
        raise ValueError(_ERROR)
    facts = gate_benchmark.read_fields()
    data = gate_profile.read_evidence()[2]['actual_result']
    if data['candidate']['feature_order'][12] != 'no_backward_packet_source_record_count':
        raise ValueError(_ERROR)
    lengths = gate_lengths.bounds(facts)
    backward = gate_backward.bounds(facts, data, zero, timing)
    history = gate_direction_history.bounds(data, backward['daily_excess'], unresolved['occupancy'])
    return dict(schema='G13U_DIRECTION_CHECK_V1', scope='AGGREGATE_DIRECTION_BOUNDS_ONLY',
                assumptions=list(_ASSUMPTIONS), reference_commit=timing['reference_commit'],
                benchmark_sha256=benchmark['report_sha256'], timing_sha256=timing['report_sha256'],
                zero_sha256=zero['report_sha256'], physical_protocol=timing['physical_protocol'],
                lengths=lengths, backward=backward, history=history, score_changes=None,
                **{k: benchmark[k] for k in (*shared, 'generator_commit_binding',
                    'generator_configuration_binding', 'script_matches_report', 'current_files_checked')})


def load_report():
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_DIRECTION')


if __name__ == '__main__':
    raise SystemExit(main())
