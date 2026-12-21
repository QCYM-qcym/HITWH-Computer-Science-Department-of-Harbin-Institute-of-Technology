"""Review the offline supply and decision page without opening traffic files or a model."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
import base64
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.data_audit import gate_view


ROOT = Path(__file__).resolve().parents[2]
JUMPS = ('#admission', '#supply', '#policies', '#load', '#protocol', '#sources', '#history')


class AuditHTML(HTMLParser):
    """Read table cells and controls independently of the page generator."""

    def __init__(self, markup, *, allow_directory=False):
        super().__init__()
        self.tables, self.inputs, self.unsafe = {}, [], []
        self.ids, self.labels = [], []
        self.navs, self.links, self.headings = [], [], []
        self.in_directory = False
        self.allow_directory = allow_directory
        self.cell = None
        self.stacks = []
        self.feed(markup)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'nav':
            self.navs.append(a)
            self.in_directory = self.allow_directory and attrs == [('aria-label', '本页目录')]
        if tag == 'h2':
            self.headings.append(a)
        if (tag == 'a' and self.in_directory and len(attrs) == 1 and a.get('href') in JUMPS):
            self.links.append(a['href'])
            return
        if tag in ('script', 'base', 'link', 'img', 'a', 'object', 'iframe', 'form', 'embed'):
            self.unsafe.append(tag)
        self.unsafe.extend(k for k in a if k.startswith('on') or k in ('href', 'src', 'srcset'))
        if 'id' in a:
            self.ids.append(a['id'])
        if tag == 'input':
            self.inputs.append(a)
        if tag == 'label':
            self.labels.append(a['for'])
        if tag == 'table':
            self.rows = self.tables[a['id']] = []
        if tag == 'svg':
            self.stacks.append((int(a['viewbox'].split()[2]), []))
        if tag == 'rect':
            self.stacks[-1][1].append((a['class'], int(a['x']), int(a['width'])))
        if tag == 'tr':
            self.rows.append([])
        if tag in ('th', 'td'):
            self.cell = []
        if tag == 'th' and a.get('scope') not in ('row', 'col'):
            self.unsafe.append('missing table header scope')

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == 'nav':
            self.in_directory = False
        if tag in ('th', 'td'):
            self.rows[-1].append(''.join(self.cell).strip())
            self.cell = None


class SupplyPageTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = gate_view.render()
        cls.page = AuditHTML(cls.html, allow_directory=True)

    def test_navigation_reaches_exactly_seven_headings_in_document_order(self):
        self.assertEqual(self.page.navs, [{'aria-label': '本页目录'}])
        self.assertEqual(self.page.links, list(JUMPS))
        self.assertEqual(self.page.headings, [{'id': path[1:], 'tabindex': '-1'} for path in JUMPS])
        self.assertLess(self.html.index('<nav '), self.html.index('<h2'))
        for path in JUMPS:
            self.assertEqual(self.page.ids.count(path[1:]), 1)
        self.assertIn('nav a:focus-visible', self.html)
        self.assertIn('h2:target', self.html)
        self.assertRegex(self.html, r'@media print\s*\{\s*nav \{ display: none \}')
        self.assertIn('break-after: avoid-page', self.html)

    def test_only_exact_local_fragments_inside_the_gate_directory_are_allowed(self):
        wrap = '<nav aria-label="本页目录"><a {}>标题</a></nav>'
        valid = wrap.format('href="#admission"')
        self.assertTrue(AuditHTML(valid).unsafe)  # Other offline pages allow no links.
        self.assertTrue(AuditHTML('<a href="#admission">x</a>', allow_directory=True).unsafe)
        for attrs in ('href="https://example.invalid"', 'href="//invalid"', 'href="file:///a"',
                      'href="page.html#load"', 'href="#unknown"', 'href="#load?x"', 'href="#load "',
                      'href="javascript:void(0)"', 'href="#load" onclick="x"', 'href="#load" ping="a"',
                      'href="#load" href="#history"', 'href="#load" target="_blank"', 'href'):
            with self.subTest(attrs=attrs):
                self.assertTrue(AuditHTML(wrap.format(attrs), allow_directory=True).unsafe)

    def test_offline_static_and_explicitly_scoped(self):
        self.assertEqual(self.html, gate_view.render())
        self.assertEqual(self.page.unsafe, [])
        self.assertNotRegex(self.html.lower(), r'https?:|@import|url\(|javascript:|file:')
        self.assertIn("default-src 'none'", self.html)
        self.assertIn("form-action 'none'", self.html)
        css = self.html.split('<style>')[1].split('</style>')[0]
        digest = base64.b64encode(sha256(css.encode()).digest()).decode()
        self.assertIn(f"style-src 'sha256-{digest}'", self.html)
        for term in ('BLOCKED', 'NOT_RUN', '2026-10-24-c17-g13u-audit.json', '尚未选定',
                     '03369ffa2dbef4d867103d14e59352ecdaf44bd1d929dcf91fd74a1ae99d3a99',
                     '采集完整性', '导出延迟', '误报率与漏报率不可计算'):
            self.assertIn(term, self.html)
        for private in ('protected_baseline_files', 'file_id_order', 'raw_completed_records', str(ROOT)):
            self.assertNotIn(private, self.html)

    def test_four_stages_precede_label_filtering(self):
        self.assertEqual(self.page.tables['stages'][1:], [
            ['训练', '180', '180', '165', '150'],
            ['验证', '120', '118', '103', '88'],
            ['校准', '180', '178', '163', '148'],
            ['测试', '1,959', '1,953', '1,891', '1,831'],
        ])
        self.assertIn('第 146 和 147 位', self.html)
        self.assertIn('最多 5 个', self.html)

    def test_validation_normal_is_distinct_from_common_and_full_history(self):
        self.assertEqual(self.page.tables['validation-normal'], [
            ['验证段正常候选', '分钟数'],
            ['只要求当前分钟正常', '88'],
            ['当前及此前 30 分钟均正常', '88'],
        ])
        self.assertLess(self.html.index('id="stages"'), self.html.index('id="validation-normal"'))
        for phrase in ('2 个分钟桶输入无效', '两种口径的计数恰好相同',
                       '验证段没有可评价的攻击分钟', '训练与独立校准', '测试段只看当前标签',
                       '发布包按当前标签计数', '试点草案要求当前及此前 30 分钟均正常'):
            self.assertIn(phrase, self.html)

    def test_validation_table_uses_both_counts_when_history_changes(self):
        # An artificial warm-up label can exclude all three full windows
        # without removing any current normal from the same common minutes.
        stage = dict(calendar=40, input_valid=39, common=3, normal=3, full_history_normal=0)
        block = gate_view._validation_block(stage)
        rows = AuditHTML(block).tables['validation-normal'][1:]
        self.assertEqual([row[1] for row in rows], ['3', '0'])
        self.assertIn('1 个分钟桶输入无效', block)
        self.assertNotIn('恰好相同', block)

    def test_decisions_are_explicit_and_source_counts_do_not_become_model_results(self):
        rows = self.page.tables['decisions'][1:]
        self.assertEqual([r[0].split()[0] for r in rows], [f'D{i}' for i in range(1, 7)])
        self.assertEqual([r[1] for r in rows], ['待确定'] * 4 + ['未批准'] * 2)
        self.assertLess(self.html.index('id="decisions"'), self.html.index('id="stages"'))
        for term in ('P_U', 'P_B', 'P_A', 'H15', '容量对照', '执行预算', '生产契约'):
            self.assertIn(term, str(rows))
        for phrase in ('四段历史共同有效', '测试段历史共同有效', 'P_U 标签可判定', '模型共同有效',
                       '2,217', '1,831', '1,394', '尚未运行', '1,128 分钟正常候选', '266 分钟攻击',
                       '437 分钟未知', '未认证', 'PROPOSED_NOT_FROZEN', '2026-12-21-pilot-design.json',
                       'ad6f8431e61935a888783ac4eb527484ce5ec31774f96d742b96e2fb6e954799'):
            self.assertIn(phrase, self.html)
        self.assertNotIn('model_configuration', self.html)
        self.assertNotIn('0.00%', self.html)

    def test_design_review_does_not_prepare_data_or_build_a_detector(self):
        from tools.data_audit import gate_design as design
        with (patch.object(design.prep, 'prepare_release_inputs', side_effect=AssertionError),
              patch.object(design.ae, '_build_network', side_effect=AssertionError),
              patch.object(design.forest, 'fit_release_iforest', side_effect=AssertionError)):
            self.assertEqual(gate_view.render(), self.html)

    def test_changed_design_must_stop_generation_without_disclosing_input(self):
        from tools.data_audit import gate_design as design
        original = design.review()
        for path, value in (
            (('decisions', 'D1'), 'ADOPTED'), (('decisions', 'D6'), 'private-example'),
            (('status',), 'FROZEN'), (('execution_permitted',), 0), (('gate',), 'PASS'),
            (('operations', 'scoring'), 'RUN'), (('profile_sha256',), 'a' * 64),
            (('model_common_valid_minutes',), 1831), (('design_sha256',), 'private-example'),
            (('unsupported_release_views',), []), (('segments', 6, 'h30'), 0),
        ):
            with self.subTest(path=path):
                changed = deepcopy(original)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with patch.object(design, 'review', return_value=changed):
                    with self.assertRaises(ValueError):
                        gate_view.render()

    def test_stale_public_proposal_and_missing_dependency_leave_no_file(self):
        with TemporaryDirectory() as temp:
            doc, dest = Path(temp) / 'private-example.json', Path(temp) / 'gate.html'
            for invalid in (b'{}', b'private-example' * 10000):
                doc.write_bytes(invalid)
                with patch.object(gate_view, '_DESIGN_FILE', doc):
                    self.check_error(['--output', str(dest)])
                self.assertFalse(dest.exists())
            result = subprocess.run(
                [sys.executable, '-E', '-S', '-B', '-m', 'tools.data_audit.gate_view', '--output', str(dest)],
                capture_output=True, cwd=ROOT)
            self.assertEqual((result.returncode, result.stderr.strip()), (2, b'GATE_VIEW_UNAVAILABLE'))
            self.assertFalse(dest.exists())

    def test_changed_supply_must_not_be_combined_with_the_reviewed_design(self):
        source = gate_view.load_supply()
        for path, value in (
            (('source_sha256',), 'd' * 64), (('scope',), 'OTHER'),
            (('policies', 'P_U', 'stages', 'test', 'common'), 1830),
            (('policies', 'P_U', 'stages', 'test', 'normal'), 1129),
            (('policies', 'P_U', 'stages', 'validation', 'normal'), 87),
            (('policies', 'P_B', 'stages', 'validation', 'full_history_normal'), 88.0),
            (('policies', 'P_A', 'stages', 'validation', 'full_history_normal'), 0),
            (('policies', 'P_U', 'stages', 'validation', 'eligible_normal'), 0),
            (('policies', 'P_A', 'stages', 'validation', 'unknown'), True),
            (('policies', 'P_A', 'stages', 'test', 'unknown'), False),
            (('policies', 'P_B', 'days', 0, 'attack'), 118),
            (('policies', 'P_B', 'days', 0, 'common'), 454.0),
            (('policies', 'P_A', 'days', 1, 'day'), '2017-07-04'),
        ):
            with self.subTest(path=path):
                changed = deepcopy(source)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with patch.object(gate_view, 'load_supply', return_value=changed):
                    with self.assertRaises(ValueError):
                        gate_view.render()

    def test_shared_components_import_without_the_core_dependency(self):
        result = subprocess.run(
            [sys.executable, '-E', '-S', '-B', '-c',
             'from tools.data_audit.gate_view import _stylesheet, _controls, _table; '
             'import sys; assert "tools.data_audit.gate_design" not in sys.modules'],
            capture_output=True, cwd=ROOT)
        self.assertEqual((result.returncode, result.stderr), (0, b''))

    def test_direct_script_uses_the_same_design_from_a_different_directory(self):
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            result = subprocess.run(
                [sys.executable, '-B', str(ROOT / 'tools/data_audit/gate_view.py'), '--output', 'gate.html'],
                capture_output=True, cwd=directory)
            self.assertEqual((result.returncode, result.stderr), (0, b''))
            self.assertEqual(dest.read_bytes(), self.html.encode())

    def test_three_views_only_one_selected_and_labeled(self):
        controls = self.page.inputs
        self.assertEqual([a['type'] for a in controls], ['radio'] * 3)
        self.assertEqual(len({a['name'] for a in controls}), 1)
        self.assertEqual([a['id'] for a in controls], self.page.labels)
        self.assertEqual([a['aria-controls'] for a in controls], ['P_U', 'P_B', 'P_A'])
        self.assertTrue(all(a['aria-controls'] in self.page.ids for a in controls))
        self.assertEqual([a['aria-controls'] for a in controls if 'checked' in a], ['P_U'])
        self.assertEqual(len(set(self.page.ids)), len(self.page.ids))

    def test_every_day_and_total_have_visible_counts(self):
        for name, values in (
            ('P_U', [(335, 113, 6), (389, 32, 54), (337, 54, 61), (67, 67, 316), (1128, 266, 437)]),
            ('P_B', [(335, 119, 0), (395, 80, 0), (348, 104, 0), (343, 107, 0), (1421, 410, 0)]),
            ('P_A', [(335, 119, 0), (389, 86, 0), (337, 115, 0), (67, 383, 0), (1128, 703, 0)]),
        ):
            rows = self.page.tables['daily-' + name][1:]
            self.assertEqual([r[0] for r in rows], ['周二', '周三', '周四', '周五', '合计'])
            for row, triple in zip(rows, values, strict=True):
                self.assertEqual(row[-3:], [f'{n:,}' for n in triple])
                self.assertEqual(row[1], f'{sum(triple):,}')
        self.assertIn('144 / 410', self.html)
        self.assertIn('293 / 1,421', self.html)
        self.assertIn('316 / 450', self.html)

    def test_high_group_is_distinct_from_score_calibration(self):
        self.assertEqual(self.page.tables['high'][1:], [
            ['P_U', '27', '22', '3', '18', '13'],
            ['P_B', '33', '26', '3', '20', '16'],
            ['P_A', '27', '22', '3', '18', '13'],
        ])
        self.assertIn('1,687.8', self.html)
        self.assertIn('3.70', self.html)
        self.assertIn('独立样本', self.html)

    def test_zero_bounds_describe_records_without_implying_minute_labels(self):
        section4, section5 = self.html.split('id="load"')[1].split('id="protocol"')
        self.assertIn('至少 6,366 条', section4)
        self.assertIn('至少 2 个分钟', section4)
        self.assertIn('1,085–1,111 条协议 0 记录', section5)
        self.assertIn('10–20 条', section5)
        self.assertIn('1,498 条逐行合格', section5)
        self.assertIn('计数约束给出的范围', section5)
        self.assertNotIn('1,085–1,111 分钟', section5)

    def test_zero_report_error_leaves_no_file(self):
        from tools.data_audit import gate_zero
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_zero, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_zero_bounds_require_the_same_joint_minutes(self):
        from tools.data_audit import gate_profile, gate_zero
        original = gate_zero.load_report()
        report = dict(source_sha256=original['supply_sha256'])
        design = dict(profile_sha256=original['profile_sha256'])
        for k, v in [('cross_sha256', 'b' * 64), ('minute_assignments', []),
                     ('scope', 'private-example'), ('execution_permitted', True)]:
            with self.subTest(k=k):
                changed = {**original, k: v}
                changed.pop('report_sha256')
                digest = gate_profile._profile_digest(changed)
                changed['report_sha256'] = digest
                with patch.object(gate_zero, 'load_report', return_value=changed), \
                        patch.object(gate_zero, 'REVIEWED_SHA256', digest), self.assertRaises(ValueError):
                    gate_view._zero_bounds(report, design, original['cross_sha256'])

    def test_protocol_zero_occupancy_separates_current_minute_and_prior_history(self):
        self.assertEqual(self.page.tables['occupancy'], [
            ['口径', '高组当前含 0', '普通组当前含 0', '高组当前无 0 但 H30 含 0'],
            ['P_U', '18 / 27', '602 / 1,101', '9 / 9'],
            ['P_B', '20 / 33', '757 / 1,388', '13 / 13'],
            ['P_A', '18 / 27', '602 / 1,101', '9 / 9'],
        ])
        self.assertLess(self.html.index('id="high"'), self.html.index('id="occupancy"'))
        for phrase in ('987 / 1,831', '此前 15 分钟中有 6–11 分钟', '此前 30 分钟中有 14–19 分钟',
                       '不含当前分钟', '实际协议尚未确认', '分母只包括高组中当前无 0 的分钟',
                       '133–135 个攻击分钟', '232–234 个未知分钟', '不能判断它对误报或漏报的影响',
                       '133 和 234 配对', '合计至少 10,128 条记录', '至少 6,371 条标为 BENIGN'):
            self.assertIn(phrase, self.html)

    def test_occupancy_review_rejects_drift_before_display(self):
        from tools.data_audit import gate_unresolved
        original = gate_unresolved.load_report()
        for path, value in (
            (('gate',), 'PASS'), (('execution_permitted',), 0), (('model_common_valid_minutes',), 1831),
            (('profile_sha256',), 'f' * 64), (('report_sha256',), 'f' * 64),
            (('physical_protocol',), 'CERTIFIED'), (('view', 'test_occupied'), 988),
            (('supply_sha256',), 'f' * 64), (('view', 'test_common'), 1830),
            (('view', 'test_occupied'), 1832), (('view', 'test_occupied'), True),
            (('view', 'past_15'), [0, 11]), (('view', 'past_30'), [19, 14]),
            (('view', 'past_15'), [6.0, 11]), (('view', 'past_30'), [12, 31]),
            (('view', 'policies', 'P_U', 'high_occupied'), 17),
            (('view', 'policies', 'P_A', 'ordinary_occupied'), 602.0),
            (('view', 'policies', 'P_A', 'ordinary_occupied'), 601),
            (('view', 'policies', 'P_B', 'ordinary_occupied'), 1389),
            (('view', 'policies', 'P_B', 'high_clear'), 14),
            (('view', 'policies', 'P_A', 'high_clear_with_prior'), 8),
            (('composition', 'attack_occupied', 'P_U'), 0),
        ):
            with self.subTest(path=path, value=value):
                changed = deepcopy(original)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with patch.object(gate_unresolved, 'load_report', return_value=changed):
                    with self.assertRaises(ValueError):
                        gate_view.render()

    def test_occupancy_fails_closed_if_aggregate_is_unavailable(self):
        from tools.data_audit import gate_unresolved
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_unresolved, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_occupancy_denominators_are_data_dependent(self):
        # This artificial fragment exercises only the table formatter.
        counts = dict(high=5, high_occupied=2, ordinary=13, ordinary_occupied=4,
                      high_clear=3, high_clear_with_prior=3)
        block = gate_view._occupancy_table({'policies': dict.fromkeys(('P_U', 'P_B', 'P_A'), counts)})
        for row in AuditHTML(block).tables['occupancy'][1:]:
            self.assertEqual(row[1:], ['2 / 5', '4 / 13', '3 / 3'])

    def test_daily_lineage_preserves_record_units_and_separate_minute_endpoints(self):
        self.assertEqual(self.page.tables['lineage'], [
            ['日期', '原始记录', '区间外', '区间内完成', '跨界', '逐行合格', '共同有效分钟'],
            ['07-03 周一', '371,624', '3,650', '367,974', '409', '367,565', '386'],
            ['07-04 周二', '322,078', '176', '321,902', '1', '321,901', '454'],
            ['07-05 周三', '496,641', '113', '496,528', '38', '496,490', '475'],
            ['07-06 周四', '362,076', '35', '362,041', '4', '362,037', '452'],
            ['07-07 周五', '547,557', '159', '547,398', '2', '547,396', '450'],
            ['合计', '2,099,976', '4,133', '2,095,843', '454', '2,095,389', '2,217'],
        ])
        self.assertLess(self.html.index('id="occupancy"'), self.html.index('id="lineage"'))
        for phrase in ('<span>06</span>', '名义完成时刻', '周一合并训练、验证和校准',
                       '逐行合格不保证整分钟有效', '不能据此确认实际导出时刻', '逐行对应'):
            self.assertIn(phrase, self.html)
        for column, name in enumerate(self.page.tables['lineage'][0][1:], 1):
            self.assertIn(f'#lineage td:nth-of-type({column})::before {{ content: "{name}" }}', self.html)

    def test_daily_lineage_follows_the_supplied_counts(self):
        day = dict(day='2017-07-03', rows=23, outside=3, registered=20, cross_partition=1, eligible=19, common=7)
        block = gate_view._lineage_table({**day, 'days': [day]})
        table = AuditHTML(block).tables['lineage']
        self.assertEqual(table[1], ['07-03 周一', '23', '3', '20', '1', '19', '7'])
        self.assertEqual(table[2][1:], table[1][1:])

    def test_direction_note_explains_feature_13_and_its_scope(self):
        block = self.html.split('id="protocol"', 1)[1].split('</section>', 1)[0]
        for phrase in ('第 13 维为什么要看反向包数', '反向包数为 0', '反向总长度为 0',
                       '反向头长', '55,069 条', '331,914 条', '至少 276,845 条',
                       '四个测试日合计至多 102 条', '至少 885 个共同测试分钟', '源协议字段为 0',
                       '不能据此判断评分'):
            self.assertIn(phrase, block)
        self.assertIn('<details>', block)

    def test_direction_rejects_inconsistent_counts_and_claims(self):
        from tools.data_audit import gate_direction
        self._check_witness_rejections(gate_direction, (
            (('backward', 'empty_bwd'), 55069.0), (('backward', 'zero_bwd_length'), 331913),
            (('backward', 'has_bwd_zero_length_min'), 276846),
            (('backward', 'common_code0_minutes_min'), 885.0),
            (('backward', 'common_code0_minutes_min'), 988),
            (('backward', 'common_code0_minutes_min'), 884),
            (('backward', 'daily_excess'), [3, 0, 5, 64, 32]),
            (('backward', 'daily_excess'), [0, 5, 64, 33]),
            (('backward', 'daily_excess'), [3, False, 5, 64, 33]),
            (('assumptions',), []), (('score_changes',), False), (('physical_protocol',), 'KNOWN'),
            (('script_matches_report',), True), (('generator_commit_binding',), 'known'),
            (('generator_configuration_binding',), 'known'),
            (('source_authentication',), 'AUTHENTICATED'), (('execution_permitted',), True),
            (('gate',), 'PASS'), (('scope',), 'OFFICIAL'), (('schema',), 'OTHER'),
            (('supply_sha256',), '1' * 64), (('profile_sha256',), '2' * 64),
        ), note=lambda report, design: gate_view._direction_note(report, design, 987))

    def test_missing_direction_counts_prevent_partial_output(self):
        from tools.data_audit import gate_direction
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_direction, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_timing_bounds_distinguish_record_trigger_and_minute_crossing(self):
        source = self.html.split('id="sources"', 1)[1].split('</section>', 1)[0]
        for phrase in ('名义完成时刻等于开始时刻加流时长', '最后处理的包', '乱序',
                       '1,510 条', '至少 1,454 条', '同键', '文件尾',
                       '1,831 个共同测试分钟', '至少 14 个分钟', '周二至周五分别至少为 2、4、3、5 个分钟',
                       '跨分钟', '逐日单文件', '不重置', '精确保留', 'DEFAULT',
                       '不早于下一分钟', '实际写出时刻', '评分是否改变', '人工示例', '同一分钟'):
            self.assertIn(phrase, source)
        self.assertIn('<details>', source)
        self.assertNotIn('必须修改分数', source)

    def test_timing_rejects_inconsistent_counts_and_claims(self):
        from tools.data_audit import gate_timing
        self._check_witness_rejections(gate_timing, (
            (('unresolved_rows',), 1510.0), (('timeout', 'later_trigger_min'), 1454.0),
            (('timeout', 'later_trigger_min'), 1511), (('common_test_minutes',), 1830),
            (('crossing', 'h30_min'), 14.0), (('crossing', 'h30_min'), 15),
            (('crossing', 'daily_h30_min'), [2, 4, 8]),
            (('crossing', 'daily_h30_min'), [2, 4, 3, 5.0]),
            (('crossing', 'daily_h30_min'), [-1, 7, 3, 5]),
            (('export_delay_us',), 0), (('score_changes',), 0), (('affected_minute_ids',), []),
            (('generator_commit_binding',), 'known'), (('generator_configuration_binding',), 'known'),
            (('physical_protocol',), 'CONFIRMED'), (('assumptions',), []),
            (('source_authentication',), 'AUTHENTICATED'), (('execution_permitted',), True),
            (('gate',), 'PASS'), (('scope',), 'ACTUAL_DELAY'), (('schema',), 'OTHER'),
            (('supply_sha256',), '1' * 64), (('profile_sha256',), '2' * 64),
        ), note=gate_view._timing_note)

    def test_missing_timing_proof_does_not_create_a_partial_report(self):
        from tools.data_audit import gate_timing
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_timing, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_external_witness_stays_in_the_source_section_as_metadata_only(self):
        source = self.html.split('id="sources"', 1)[1].split('</section>', 1)[0]
        self.assertEqual(self.html.count('Prohori'), 1)
        for phrase in ('Prohori', '同一位维护者', '6 / 6', '1 个 ZIP', '5 个 CSV',
                       '名称、字节数和校验值', '元信息旁证', '已查材料中未找到数据集作者公布的校验值',
                       '未复查当前文件'):
            self.assertIn(phrase, source)
        self.assertNotRegex(source, r'[a-f0-9]{40}|https?://|@|\.zip|\.csv')

    def test_benchmark_distinguishes_object_matches_from_script_identity(self):
        source = self.html.split('id="sources"', 1)[1].split('</section>', 1)[0]
        self.assertEqual(self.html.count('nids-xai-benchmark'), 1)
        self.assertEqual(source.count('6 / 6'), 1)
        for phrase in ('两个项目', '不能证明有两次独立采集', '43 组', '标签与尝试类别',
                       '跨日合并后有 39 种组合', '报告声明的脚本摘要与该提交中的脚本摘要不符',
                       '309', '472', '472–781 条记录', '未直接用于构造特征', '全行查重'):
            self.assertIn(phrase, source)
        self.assertNotIn('脚本已验证', source)

    def test_benchmark_rejects_inconsistent_claims_even_when_test_digest_matches(self):
        from tools.data_audit import gate_benchmark
        self._check_witness_rejections(gate_benchmark, (
            (('source',), 'private-example'), (('previous_manifest_sha256',), '0' * 64),
            (('project_independence',), 'YES'), (('relabelled',), True),
            (('counts', 'matched_daily_pairs'), 42), (('counts', 'matched_groups'), 15),
            (('script_matches_report',), True), (('script_matches_report',), 0),
            (('official_checksum',), 'private-example'), (('current_files_checked',), True),
            (('matched_files',), 5), (('matched_files',), 6.0),
            (('counts', 'daily_pairs'), [1, 6, 15, 16, 5]), (('counts', 'daily_pairs', 0), True),
            (('counts', 'unique_pairs'), 39.0), (('fields', 'header_negatives'), [472, 309]),
            (('fields', 'header_rows_bounds'), [781, 781]), (('source_authentication',), 'AUTHENTICATED'),
            (('gate',), 'PASS'), (('scope',), 'OFFICIAL'), (('schema',), 'OTHER'),
            (('supply_sha256',), '1' * 64), (('profile_sha256',), '2' * 64),
        ))

    def test_missing_benchmark_evidence_does_not_create_a_partial_report(self):
        from tools.data_audit import gate_benchmark
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_benchmark, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_external_witness_rejects_unreviewed_and_inapplicable_claims(self):
        from tools.data_audit import gate_witness
        self._check_witness_rejections(gate_witness, (
            (('source',), 'private-example'), (('official_checksum',), 'private-example'),
            (('current_files_checked',), 0), (('generator_commit_binding',), 'private-example'),
            (('generator_configuration_binding',), 'private-example'), (('relabelled',), True),
            (('distinct_third_party_projects',), True), (('distinct_third_party_projects',), 2),
            (('upstream_text_read_at_runtime',), True),
            (('files', 'matched'), 5), (('files', 'matched'), 6.0),
            (('counts', 'matched_groups'), 0), (('counts', 'matched_groups'), 16.0),
            (('source_authentication',), 'AUTHENTICATED'), (('execution_permitted',), True),
            (('gate',), 'PASS'), (('scope',), 'OFFICIAL'), (('schema',), 'OTHER'),
            (('supply_sha256',), '1' * 64), (('profile_sha256',), '2' * 64),
        ))

    def _check_witness_rejections(self, module, changes, *, note=gate_view._witness_note):
        from tools.data_audit import gate_profile
        original = module.load_report()
        report = dict(source_sha256=original['supply_sha256'])
        design = dict(profile_sha256=original['profile_sha256'])
        design['segments'] = [dict(role='test', h30=n) for n in (454, 475, 452, 450)]
        for path, value in changes:
            with self.subTest(path=path, value=value):
                changed = deepcopy(original)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                # Exercise scope and count checks even with a matching test digest.
                changed.pop('report_sha256')
                digest = gate_profile._profile_digest(changed)
                changed['report_sha256'] = digest
                with patch.object(module, 'load_report', return_value=changed), \
                        patch.object(module, 'REVIEWED_SHA256', digest):
                    with self.assertRaises(ValueError):
                        note(report, design)

    def test_stale_witness_fails_before_creating_an_output(self):
        from tools.data_audit import gate_witness
        changed = deepcopy(gate_witness.load_report())
        changed['report_sha256'] = '0' * 64
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_witness, 'load_report', return_value=changed):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_lineage_rejects_identity_or_day_drift(self):
        from tools.data_audit import gate_lineage
        original = gate_lineage.load_report()
        for path, value in (
            (('scope',), 'unsupported'), (('schema',), 'unknown'), (('gate',), 'PASS'),
            (('execution_permitted',), 0), (('model_common_valid_minutes',), 2217),
            (('report_sha256',), 'e' * 64), (('profile_sha256',), 'e' * 64),
            (('supply_sha256',), 'e' * 64), (('source_authentication',), 'VERIFIED'),
            (('view', 'rows'), 2099975), (('view', 'common'), 1831),
            (('view', 'days', 0, 'day'), '2017-07-04'), (('view', 'days', 0, 'common'), 385),
            (('view', 'days', 1, 'cross_partition'), True), (('view', 'days', 2, 'registered'), 496528.0),
            (('view', 'days', 3, 'eligible'), 'private-example'), (('view', 'days', 4, 'outside'), 0),
        ):
            with self.subTest(path=path):
                changed = deepcopy(original)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with patch.object(gate_lineage, 'load_report', return_value=changed):
                    with self.assertRaises(ValueError):
                        gate_view.render()

    def test_lineage_aggregate_failure_does_not_leave_a_partial_report(self):
        from tools.data_audit import gate_lineage
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_lineage, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_prior_labels_on_current_normal_test_minutes_keep_the_original_denominator(self):
        self.assertLess(self.html.index('id="lineage"'), self.html.index('id="history-labels"'))
        self.assertEqual(self.page.tables['history-labels'], [
            ['测试分钟', 'P_U', 'P_B', 'P_A'],
            ['当前正常', '1,128', '1,421', '1,128'],
            ['整窗正常', '792', '956', '792'],
            ['历史含攻击或未知', '336', '465', '336'],
            ['前 1–15 分钟', '231', '294–296', '231'],
            ['仅前 16–30 分钟', '105', '169–171', '105'],
        ])
        for phrase in ('<span>07</span>', '两个时段都有时只计入前 1–15 分钟',
                       '下限与另一行的上限配对', '231 + 105 = 336', '294 + 171 = 465',
                       '296 + 169 = 465', '两次审计的有效区间',
                       '不能作为置信区间', '不缩减测试分母', '不能据此解释误报',
                       '按相同口径逐日对齐', '连续正常分钟数和政策间的包含关系'):
            self.assertIn(phrase, self.html)

    def test_friday_history_fact_precedes_conditional_rule_clock_bounds(self):
        section = self.html.split('id="history-labels"', 1)[1].split('</section>', 1)[0]
        for text in ('周五的 450 个共同测试分钟', '前 32 个整窗正常', '第 33 个', '攻击或未知',
                     '不依赖作者规则的时钟', '连续 16 个正常分钟', '整分钟偏移只剩 −9 至 0 分钟',
                     '给规则时间加上偏移', '256 个', '−542,903,729 至 −512,117,092',
                     '−492,216,553 至 +7,161,726', '微秒', '两端都包含',
                     '不能确认实际偏移或绝对时区', '未更改标签'):
            self.assertIn(text, section)
        self.assertLess(section.index('前 32 个整窗正常'), section.index('整分钟偏移'))

    def test_alignment_rejects_malformed_or_overclaimed_evidence(self):
        from tools.data_audit import gate_alignment
        supply = gate_view.load_supply()

        def note(report, design):
            gate_view._alignment_note(dict(report, policies=supply['policies']), design)

        self._check_witness_rejections(gate_alignment, (
            (('actual_shift_us',), 0), (('absolute_timezone',), 'UTC'), (('relabelled',), 0),
            (('sufficiency_established',), True), (('history', 'author_clock_assumed'), True),
            (('history', 'friday_endpoints'), 449), (('history', 'friday_p_b_full'), 193),
            (('history_used_to_restrict_test',), True), (('gate',), 'PASS'),
            (('history', 'friday_first_non_normal'), 31),
            (('history', 'friday_last_non_normal_at_least'), 435),
            (('history', 'friday_required_h30'), 255),
            (('history', 'tuesday_first_non_normal'), 0),
            (('shift_us', 'intervals'), [[-1, 0]]),
            (('shift_us', 'intervals', 0, 0), False),
            (('shift_us', 'intervals', 0, 1), -490000000),
            (('shift_us', 'intervals', 1, 1), 60000000),
            (('shift_us', 'intervals', 1, 0), -470000000),
            (('whole_minutes',), list(range(-8, 1))), (('whole_minutes', -1), False),
        ), note=note)

    def test_missing_alignment_never_writes_a_partial_report(self):
        from tools.data_audit import gate_alignment
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_alignment, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_high_history_example_separates_observed_membership_and_rule_assumptions(self):
        section = self.html.split('id="history-labels"', 1)[1].split('</section>', 1)[0]
        self.assertIn('<details>\n      <summary>周五 14:24', section)
        example = section.split('<summary>周五 14:24', 1)[1].split('</details>', 1)[0]
        for text in ('源钟面', '名义完成', '三种口径都把它列为高组正常候选', '不用假设作者时钟',
                     '早 7 分钟的 14:17', '只有 P_B', '有 Attempted', '没有明确攻击',
                     'P_U 记为未知', 'P_A 记为攻击', '前 15 分钟', '20 至 29 分钟',
                     '同日修订规则', '统一相对偏移', '13:55 至 14:04', 'P_B 的前 15 分钟全为正常候选',
                     '前 30 分钟含明确攻击', '测试标签', '保留相同的历史输入', '不能判断是否误报'):
            self.assertIn(text, example)
        self.assertLess(example.index('不用假设作者时钟'), example.index('统一相对偏移'))

    def test_high_history_rejects_wrong_time_order_policy_and_claims(self):
        from tools.data_audit import gate_high_history
        self._check_witness_rejections(gate_high_history, (
            (('alignment_sha256',), '0' * 64),
            (('joint_sha256',), '0' * 64),
            (('sufficiency_established',), True), (('conditional_fields',), []),
            (('gate',), 'PASS'), (('scope',), 'CONFIRMED'), (('schema',), 'OTHER'),
            (('absolute_timezone',), 'UTC'), (('actual_shift_us',), 0), (('score_changes',), False),
            (('relabelled',), 0), (('history_used_to_restrict_test',), True),
            (('example', 'prior_only_in'), 'P_A'), (('example', 'gap'), 8),
            (('example', 'gap'), 7.0), (('example', 'current'), '14:24:00'),
            (('example', 'current'), '24:24'), (('example', 'current'), '14:24<img>'),
            (('example', 'prior'), '14:25'), (('example', 'prior'), '14:17+00:00'),
            (('example', 'prior'), '14:17:00'),
            (('example', 'latest_explicit_lag'), [15, 29]),
            (('example', 'latest_explicit_lag'), [29, 20]),
            (('example', 'latest_explicit_lag'), [20, 31]),
            (('example', 'latest_explicit_lag'), [20., 29]),
            (('example', 'latest_explicit_lag'), [20]),
        ), note=gate_view._high_history_note)

    def test_missing_high_history_never_writes_a_partial_report(self):
        from tools.data_audit import gate_high_history
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_high_history, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_history_labels_use_dynamic_bounds_including_exact_counts(self):
        row = dict(current=10, full=3, affected=7, near=[7, 7], far_only=[0, 0])
        policies = {'P_U': row, 'P_A': row, 'P_B': dict(row, near=[4, 6], far_only=[1, 3])}
        table = AuditHTML(gate_view._history_table(policies)).tables['history-labels']
        self.assertEqual(table[-2][1:], ['7', '4–6', '7'])
        self.assertEqual(table[-1][1:], ['0', '1–3', '0'])

    def test_history_rejects_changed_bounds_or_another_report(self):
        from tools.data_audit import gate_history
        original = gate_history.load_report()
        for path, value in (
            (('schema',), 'G13U_DAILY_LINEAGE_V1'), (('scope',), 'unrecognized'),
            (('supply_sha256',), 'c' * 64), (('report_sha256',), 'd' * 64),
            (('gate',), 'PASS'), (('execution_permitted',), True),
            (('source_common_test_minutes',), 1891), (('history_used_to_restrict_test',), True),
            (('model_common_valid_minutes',), 1831), (('view', 'P_A', 'full'), 793),
            (('view', 'P_U', 'current'), 1128.0), (('view', 'P_U', 'affected'), 335),
            (('view', 'P_U', 'near'), [232, 231]), (('view', 'P_B', 'far_only'), [168, 170]),
            (('view', 'P_A', 'near'), [231, 'private-example']),
        ):
            with self.subTest(path=path):
                changed = deepcopy(original)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with patch.object(gate_history, 'load_report', return_value=changed):
                    with self.assertRaises(ValueError):
                        gate_view.render()

    def test_history_report_failure_never_writes_the_first_six_sections(self):
        from tools.data_audit import gate_history
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            with patch.object(gate_history, 'load_report', side_effect=ValueError('private-example')):
                self.check_error(['--output', str(dest)])
            self.assertFalse(dest.exists())

    def test_history_loss_and_label_exclusions_are_sequential(self):
        self.assertIn('<details>', self.html)
        self.assertEqual(self.page.tables['attack-path'][1:], [
            ['周二', '126', '7', '119', '6', '113'],
            ['周三', '80', '0', '80', '48', '32'],
            ['周四', '116', '12', '104', '50', '54'],
            ['周五', '107', '0', '107', '40', '67'],
            ['合计', '429', '19', '410', '144', '266'],
        ])
        self.assertEqual(self.page.tables['selection'][1:], [
            ['周二', '0 / 335', '6 / 119', '0 / 9'],
            ['周三', '6 / 395', '48 / 80', '0 / 13'],
            ['周四', '11 / 348', '50 / 104', '0 / 3'],
            ['周五', '276 / 343', '40 / 107', '6 / 8'],
            ['合计', '293 / 1,421', '144 / 410', '6 / 33'],
        ])
        self.assertIn('不能相加', self.html)
        self.assertIn('高组已包含在正常候选内', self.html)

    def test_high_daily_disjoint_windows_have_the_same_population(self):
        self.assertEqual(self.page.tables['overlap'][1:], [
            ['周二', '3 / 9', '3 / 9', '3 / 9'],
            ['周三', '6 / 13', '6 / 13', '6 / 13'],
            ['周四', '2 / 3', '2 / 3', '2 / 3'],
            ['周五', '2 / 2', '5 / 8', '2 / 2'],
            ['合计', '13 / 27', '16 / 33', '13 / 27'],
        ])

    def test_stack_widths_and_sums_match_the_text_counts(self):
        rows = [row for key in ('P_U', 'P_B', 'P_A')
                for row in self.page.tables['daily-' + key][1:]]
        for row, (total, bars) in zip(rows, self.page.stacks, strict=True):
            n, a, u = (int(cell.replace(',', '')) for cell in row[-3:])
            self.assertEqual(total, n + a + u)
            self.assertEqual(bars, [('normal', 0, n), ('attack', n, a), ('unknown', n + a, u)])

    def test_changed_scope_never_appears_as_a_gate_decision(self):
        report = gate_view.load_supply()
        for key, value in (('schema', 'unrecognized'), ('gate', 'PASS'),
                           ('formal_experiments', 'PASS'), ('model_common_valid_minutes', 1)):
            with patch.object(gate_view, 'load_supply', return_value={**report, key: value}):
                with self.assertRaises(ValueError):
                    gate_view.render()

    def test_failed_source_never_creates_or_leaks_output(self):
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'private-example.html'
            for cause in (ValueError('private-example'), OSError('private-example')):
                with patch.object(gate_view, 'load_supply', side_effect=cause):
                    self.check_error(['--output', str(dest)])
                self.assertFalse(dest.exists())

    def test_rejects_data_input_overwrite_non_html_and_network_arguments(self):
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'private-example.html'
            dest.write_text('original', encoding='utf-8')
            for args in ([], ['--input', 'private-example'], ['--output', str(dest)],
                         ['--output', str(dest.with_suffix('.txt'))],
                         ['--output', '//private-example/path.html'],
                         ['--output', str(dest) + ':private-example.html']):
                self.check_error(args)
            self.assertEqual(dest.read_text(encoding='utf-8'), 'original')
            self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_parent_must_be_an_existing_local_directory(self):
        with TemporaryDirectory() as temp:
            parent = Path(temp)
            for dest in (parent / 'missing' / 'ignored.html', parent / '..' / parent.name / 'ignored.html'):
                self.check_error(['--output', str(dest)])
            # Simulate a redirected directory without requiring symlink privileges.
            original = Path.lstat
            def redirected(path):
                if path == parent:
                    return os.stat_result((0o120777,) + (0,) * 9)
                return original(path)
            with patch.object(Path, 'lstat', redirected):
                self.check_error(['--output', str(parent / 'redirected.html')])
            self.assertEqual(list(parent.iterdir()), [])

    def test_missing_or_untrusted_css_does_not_generate_partial_output(self):
        with TemporaryDirectory() as temp:
            parent = Path(temp)
            output = parent / 'ignored.html'
            with patch.object(gate_view, '__file__', str(parent / 'gate_view.py')):
                self.check_error(['--output', str(output)])
                (parent / 'gate_view.css').write_text('</style><script>private-example</script>', encoding='utf-8')
                self.check_error(['--output', str(output)])
            self.assertFalse(output.exists())

    def check_error(self, args):
        with redirect_stderr(StringIO()) as errors, redirect_stdout(StringIO()) as output:
            self.assertEqual(gate_view.main(args), 2)
        self.assertNotIn('private-example', errors.getvalue())
        self.assertEqual(output.getvalue(), '')

    def test_module_cli_writes_one_utf8_file(self):
        with TemporaryDirectory() as directory:
            dest = Path(directory) / 'gate.html'
            result = subprocess.run(
                [sys.executable, '-B', '-m', 'tools.data_audit.gate_view', '--output', str(dest)],
                capture_output=True, cwd=ROOT)
            self.assertEqual((result.returncode, result.stderr), (0, b''))
            self.assertNotIn(str(dest).encode(), result.stdout)
            self.assertEqual(dest.read_bytes(), self.html.encode())
            self.assertEqual(list(dest.parent.iterdir()), [dest])
