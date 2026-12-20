"""Artificial on-disk input, saved prediction and human-readable audit bridge."""
import hashlib
import json
import subprocess
import sys

import pytest

from tools.data_audit import if_breakdown_cli as cli
from traffic_anomaly.release_minute_package import save_release_minute_package
from traffic_anomaly.release_input_package import save_release_input_package
from traffic_anomaly.release_if_result_package import save_release_if_result_package
from traffic_anomaly.release_if_evaluation import evaluate_release_if_result
from traffic_anomaly.release_if_breakdown import evaluate_release_if_breakdown
from tests.core.release_if_evaluation_cases import sealed_evaluation_case


@pytest.mark.parametrize('name,args', [
    ('if_breakdown_cli', ['--help']), ('gate_design', []),
])
def test_process_keeps_error_status_on_broken_pipe(name, args):
    process = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-m',
        'tools.data_audit.' + name, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    process.stdout.close()
    process.stdout = None
    try:
        _, error = process.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate(timeout=5)
        raise
    assert process.returncode == 2
    assert error == b'{"error":"OUTPUT_ERROR"}\n'


def _store(root, case):
    save_release_minute_package(case.raw.minutes, case.raw.segments, root / 'minutes')
    save_release_input_package(case.prepared, root / 'prepared')
    save_release_if_result_package(case.package, root / 'scores')
    return ['--result-package', str(root/'scores'), '--prepared-package', str(root/'prepared'),
            '--raw-package', str(root/'minutes')]


def _inventory(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('example', ['no_normal', 'mixed', 'three_days'])
def test_no_refit_no_output_path_and_same_identity(tmp_path, capsys, monkeypatch, example):
    from tests.core.test_release_if_breakdown_oracle import multi_day_case
    from traffic_anomaly import release_inputs, release_iforest
    case = multi_day_case() if example == 'three_days' else sealed_evaluation_case(scenario=example)
    args = _store(tmp_path, case)
    original = evaluate_release_if_result(case.package, case.pair)
    expected = evaluate_release_if_breakdown(case.package, case.pair)
    before = _inventory(tmp_path)

    def no_fit(*args, **kwargs):
        pytest.fail('no training, scoring or refitting')

    monkeypatch.setattr(release_inputs, '_fit_statistics', no_fit)
    monkeypatch.setattr(release_iforest, '_compute', no_fit)
    assert cli.main(['json', *args]) == 0
    out = capsys.readouterr()
    assert out.out.encode() == expected and not out.err
    assert cli.main(['html', *args]) == 0
    out = capsys.readouterr()
    digest = hashlib.sha256(original).hexdigest()
    assert digest == json.loads(expected)['evaluation_sha256'] and digest in out.out
    assert '<!doctype html>' in out.out.lower() and not out.err
    assert str(tmp_path) not in out.out
    assert _inventory(tmp_path) == before


@pytest.mark.parametrize('args', [[], ['json'], ['html', '-h'], ['fit'], ['help'],
    ['json','--raw-package','../private'], ['json','--output','private'],
    ['html','--raw-package','private','--raw-package','private']])
def test_no_argument_reflection(monkeypatch, capsys, args):
    monkeypatch.setattr(cli.base, 'load_release_if_result_package', lambda p: pytest.fail('read'))
    assert cli.main(args) == 2
    out = capsys.readouterr()
    assert not out.out and out.err == '{"error":"INVALID_ARGUMENTS"}\n'


def test_swapped_packages_and_changed_bytes_no_report(tmp_path, capsys):
    args = _store(tmp_path, sealed_evaluation_case())
    other = tmp_path/'other'
    other.mkdir()
    different = _store(other, sealed_evaluation_case(scenario='no_attack'))
    for a in (args[:-1] + different[-1:], args[:1]+different[1:2]+args[2:]):
        assert cli.main(['html', *a]) == 2
        out = capsys.readouterr()
        assert not out.out and out.err == '{"error":"INPUT_BINDING_MISMATCH"}\n'
    (tmp_path/'minutes'/'minutes.json').write_bytes(b'bad private row')
    assert cli.main(['json', *args]) == 2
    out = capsys.readouterr()
    assert not out.out and 'private' not in out.err


def test_interrupt_during_error_classification(monkeypatch, capsys):
    def interrupt(exc):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.base, '_safe_code', interrupt)
    assert cli.main(['bad_command']) == 2
    assert capsys.readouterr().err == '{"error":"INTERRUPTED"}\n'


def test_replay_failure_avoids_all_projection(tmp_path, capsys, monkeypatch):
    args = _store(tmp_path, sealed_evaluation_case())

    def fail(*args):
        raise ValueError('private row')

    monkeypatch.setattr(cli, 'verify_release_input_derivation', fail)
    monkeypatch.setattr(cli, 'render', lambda *a: pytest.fail('render'))
    assert cli.main(['html', *args]) == 2
    out = capsys.readouterr()
    assert not out.out and out.err == '{"error":"INTERNAL_ERROR"}\n'
