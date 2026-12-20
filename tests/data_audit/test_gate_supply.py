"""Checks on published G13U aggregates only, plus synthetic arithmetic cases."""
from datetime import datetime, timedelta
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.data_audit import gate_supply as supply


ROOT = Path(__file__).resolve().parents[2]


class PublishedSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = supply.load_supply()
        cls.policies = cls.report['policies']

    def test_descriptive_scope_and_source_identity_only(self):
        self.assertEqual(self.report['gate'], 'BLOCKED')
        self.assertIsNone(self.report['model_common_valid_minutes'])
        self.assertEqual(self.report['formal_experiments'], 'NOT_RUN')
        self.assertEqual(self.report['source_sha256'],
                         '03369ffa2dbef4d867103d14e59352ecdaf44bd1d929dcf91fd74a1ae99d3a99')
        self.assertEqual(set(self.policies), {'P_U', 'P_B', 'P_A'})
        text = json.dumps(self.report, allow_nan=False)
        for private in ('protected_baseline_files', '.runtime', 'raw_completed_records'):
            self.assertNotIn(private, text)

    def test_history_population_is_common_but_test_truth_is_current_only(self):
        for policy in self.policies.values():
            stages = policy['stages']
            self.assertEqual([stages[k]['eligible_normal'] for k in ('train', 'validation', 'calibration')],
                             [150, 88, 148])
            self.assertEqual(stages['validation']['attack'], 0)
            self.assertEqual([stages['test'][k] for k in ('calendar', 'input_valid', 'h15', 'common')],
                             [1959, 1953, 1891, 1831])
            self.assertEqual([d['common'] for d in policy['days']], [454, 475, 452, 450])
            self.assertEqual([d['day'] for d in policy['days']],
                             ['2017-07-04', '2017-07-05', '2017-07-06', '2017-07-07'])
        u = self.policies['P_U']['stages']['test']
        self.assertEqual((u['normal'], u['attack'], u['unknown']), (1128, 266, 437))
        self.assertEqual((u['eligible_normal'], u['full_history_normal']), (1128, 792))
        self.assertEqual(self.policies['P_B']['stages']['test']['normal'], 1421)
        self.assertEqual(self.policies['P_A']['stages']['test']['attack'], 703)

    def test_window_exclusions_and_policy_exclusions_are_distinct(self):
        # An invalid input is unknown in the calendar, and cannot enter either history.
        for name, first, second in (('P_U', (61, 0, 1), (39, 5, 16)),
                                    ('P_B', (62, 0, 0), (41, 19, 0)),
                                    ('P_A', (61, 1, 0), (39, 21, 0))):
            losses = self.policies[name]['coverage_loss']
            self.assertEqual(losses['total']['invalid'], 6)
            for field, expected in [('warmup_to_h15', first), ('h15_to_common', second)]:
                for key, count in zip(('normal', 'attack', 'unknown'), expected):
                    self.assertEqual(losses['total'][field][key], count)
                    self.assertEqual(sum(day[field][key] for day in losses['days']), count)
        reference = self.policies['P_B']['coverage_loss']['days']
        self.assertEqual([d['h15_to_common']['attack'] for d in reference], [7, 0, 12, 0])

    def test_selectivity_and_day_concentration(self):
        exclusions = self.report['exclusions']
        self.assertEqual([d['attack'] for d in exclusions['days']], [6, 48, 50, 40])
        self.assertEqual([d['normal'] for d in exclusions['days']], [0, 6, 11, 276])
        self.assertEqual([d['high_normal'] for d in exclusions['days']], [0, 0, 0, 6])
        self.assertEqual(exclusions['total']['attack_share'], 144 / 410)
        self.assertEqual(exclusions['total']['normal_share'], 293 / 1421)
        self.assertEqual(exclusions['total']['unknown'], 437)
        omitted = self.policies['P_U']['remaining_if_day_omitted']
        self.assertEqual([d['high_normal'] for d in omitted], [18, 14, 24, 25])
        self.assertEqual([d['unknown'] for d in omitted], [431, 383, 376, 121])

    def test_nonoverlap_for_high_minutes_uses_elapsed_time_not_run_count(self):
        for key, minutes, episodes, unresolved, disjoint in (
            ('P_U', 27, 22, 18, 13), ('P_B', 33, 26, 20, 16), ('P_A', 27, 22, 18, 13),
        ):
            policy = self.policies[key]
            high = policy['high']
            self.assertEqual(high['threshold'], 1687.8)
            self.assertEqual(high['minutes'], minutes)
            self.assertEqual(high['episodes'], episodes)
            self.assertEqual(high['longest_run'], 3)
            self.assertEqual(high['unresolved_minutes'], unresolved)
            self.assertEqual(high['nonoverlap_windows'], disjoint)
            self.assertAlmostEqual(high['one_minute_pp'], 100 / minutes)
            self.assertEqual(high['ordinary_minutes'] + minutes, policy['stages']['test']['normal'])
        self.assertEqual([d['high_nonoverlap_windows'] for d in self.policies['P_U']['days']], [3, 6, 2, 2])

    def test_leverage_is_exact_source_denominator_arithmetic(self):
        leverage = self.report['leverage']
        for target, counts in {
            'P_B': {'normal': (293, 1421), 'attack': (144, 410), 'high_normal': (6, 33)},
            'P_A': {'normal': (0, 1128), 'attack': (437, 703), 'high_normal': (0, 27)},
        }.items():
            for label, (added, full) in counts.items():
                self.assertEqual(leverage['P_U_to_' + target][label],
                                 {'numerator': added, 'denominator': full})

    def test_q99_rank_is_one_based_and_no_threshold_computed(self):
        cal = self.report['calibration']
        self.assertEqual((cal['n'], cal['lower_rank'], cal['upper_rank']), (148, 146, 147))
        self.assertEqual(cal['upper_weight'], 0.53)
        self.assertEqual(cal['max_strict_exceedances'], 2)
        self.assertEqual(cal['nonoverlap_windows'], 5)
        self.assertNotIn('threshold', cal)

    def test_module_and_direct_cli_are_read_only(self):
        for invocation in (['-m', 'tools.data_audit.gate_supply'], ['tools/data_audit/gate_supply.py']):
            p = subprocess.run([sys.executable, '-B', *invocation], cwd=ROOT, capture_output=True)
            self.assertEqual((p.returncode, p.stderr), (0, b''))
            self.assertEqual(json.loads(p.stdout), self.report)
        p = subprocess.run([sys.executable, '-B', '-m', 'tools.data_audit.gate_supply', 'private-example'],
                           cwd=ROOT, capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn(b'private-example', p.stderr)
        self.assertEqual(p.stdout, b'')


class SyntheticAndFailureTests(unittest.TestCase):
    def test_equal_windows_match_brute_force_including_exact_spacing(self):
        times = [datetime(2020, 1, 1) + timedelta(minutes=i) for i in (0, 1, 30, 31, 42, 61, 62)]
        for n in range(len(times) + 1):
            for ends in combinations(times, n):
                expected = max(k for k in range(n + 1) for subset in combinations(ends, k)
                               if all((b - a) >= timedelta(minutes=31) for a, b in zip(subset, subset[1:])))
                self.assertEqual(supply._disjoint(ends), expected)

    def test_linear_quantile_grid_at_integral_ranks(self):
        for n, expected in ((1, 1), (101, 100), (201, 199)):
            rank = supply._q99(n)
            self.assertEqual(rank['lower_rank'], expected)
            self.assertEqual(rank['upper_rank'], expected)
            self.assertEqual(rank['upper_weight'], 0)
            self.assertEqual(rank['max_strict_exceedances'], n - expected)
        with self.assertRaises(ValueError):
            supply._q99(0)

    def test_evidence_binding_accepts_git_and_windows_lines_only(self):
        lf = supply._SOURCE.read_bytes().replace(b'\r\n', b'\n')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'private.json'
            with patch.object(supply, '_SOURCE', path):
                for raw in (lf, lf.replace(b'\n', b'\r\n')):
                    path.write_bytes(raw)
                    self.assertEqual(supply.load_supply()['gate'], 'BLOCKED')
                for raw in (lf + b' ', lf[:800], b'{}', b' ' * (1 << 20)):
                    path.write_bytes(raw)
                    with self.assertRaises(ValueError):
                        supply.load_supply()
                path.unlink()
                with self.assertRaisesRegex(ValueError, '^GATE_SUPPLY_UNAVAILABLE$'):
                    supply.load_supply()

    def test_semantic_consistency_independent_of_file_digest(self):
        # Exercise internal arithmetic, even when the public source hash would also reject a change.
        for name, path, value in (
            ('gate', ('decision', 'Data_Gate'), 'PASSED'),
            ('execution', ('actual_result', 'scoring'), 'PASSED'),
            ('mixup', ('actual_result', 'policies', 'P_B', 'segments', 3, 'id'), 'test_wednesday'),
            ('history gap', ('actual_result', 'policies', 'P_A', 'segments', 2, 'valid_intervals', 0, 'minutes'), 179),
            ('label counts', ('actual_result', 'policies', 'P_U', 'segments', 6, 'common_label_counts', 'normal'), 68),
            ('test history', ('actual_result', 'policies', 'P_U', 'segments', 6, 'eligible_normal_supply'), 32),
            ('false count', ('actual_result', 'policies', 'P_U', 'segments', 0, 'attack'), False),
            ('daily', ('actual_result', 'policies', 'P_U', 'days', 2, 'test_high_normal'), 1),
            ('attacks present', ('actual_result', 'policies', 'P_U', 'days', 1, 'common_attack_present'), 1118),
            ('h15 subset', ('actual_result', 'policies', 'P_U', 'segments', 0, 'history', '15',
                            'normal_eligible'), 0),
            ('h15 partial', ('actual_result', 'policies', 'P_U', 'segments', 0, 'history', '15',
                             'normal_eligible'), 164),
            ('h15 test subset', ('actual_result', 'policies', 'P_B', 'segments', 3, 'history', '15',
                                 'normal_eligible'), 244),
            ('aggregate', ('policy_test_supply_summary', 'P_U', 'test_common_input_valid'), 0),
            ('attack exclusion', ('actual_result', 'policies', 'P_U', 'segments', 5,
                                  'common_attack_excluded_by_attempted'), 20),
        ):
            doc = json.loads(supply._SOURCE.read_bytes())
            node = doc
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            with self.subTest(name=name), self.assertRaises(ValueError):
                supply._summarize(doc)

    def test_matching_invalid_thresholds_still_fail(self):
        for value in (False, True, 0, -1, 168713, float('nan'), float('inf'), '1687.8'):
            doc = json.loads(supply._SOURCE.read_bytes())
            for section in (doc['actual_result']['policies'], doc['policy_test_supply_summary']):
                for item in section.values():
                    item['high_completion']['threshold'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                supply._summarize(doc)

    def test_two_matching_reports_do_not_excuse_threshold_or_minute_mismatch(self):
        for case in ('threshold', 'high_interval'):
            doc = json.loads(supply._SOURCE.read_bytes())
            for section in (doc['actual_result']['policies'], doc['policy_test_supply_summary']):
                high = section['P_B']['high_completion']
                if case == 'threshold':
                    high['threshold'] += 1
                else:
                    # Same day, length and number of episodes, but no longer a superset of P_U.
                    high['high_intervals'][0] = {'start': '2017-07-04 14:03:00.000000',
                                                 'end': '2017-07-04 14:04:00.000000', 'minutes': 1}
            with self.subTest(case=case), self.assertRaises(ValueError):
                supply._summarize(doc)


if __name__ == '__main__':
    unittest.main()
