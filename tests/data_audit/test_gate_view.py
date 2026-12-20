"""Review the frozen supply-only HTML; never open traffic files or a model."""
from contextlib import redirect_stderr, redirect_stdout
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


class AuditHTML(HTMLParser):
    """Read table cells and controls independently of the page generator."""

    def __init__(self, markup):
        super().__init__()
        self.tables, self.inputs, self.unsafe = {}, [], []
        self.ids, self.labels = [], []
        self.cell = None
        self.stacks = []
        self.feed(markup)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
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
        if tag in ('th', 'td'):
            self.rows[-1].append(''.join(self.cell).strip())
            self.cell = None


class SupplyPageTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = gate_view.render()
        cls.page = AuditHTML(cls.html)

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
