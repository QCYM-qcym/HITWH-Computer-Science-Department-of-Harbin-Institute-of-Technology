"""Only the fixed builder may supply rows to the artificial trial."""
import builtins
from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
import os
from pathlib import Path

import pytest

from tools.data_audit import gate_trial as trial
from traffic_anomaly import release_autoencoder, release_example, release_iforest
from traffic_anomaly.release_input_package import load_release_input_package
from traffic_anomaly.release_minute_package import load_release_minute_package


def _reject(directory):
    with pytest.raises(ValueError, match='^ARTIFICIAL_TRIAL_FAILED$') as exc:
        trial.run_artificial(directory)
    assert exc.value.args == ('ARTIFICIAL_TRIAL_FAILED',)
    assert exc.value.__suppress_context__


def _forbidden(*args, **kwargs):
    pytest.fail('unexpected source, model or operation')


def test_one_read_fixed_recipe_roundtrips_both_packages(tmp_path, monkeypatch):
    target = tmp_path / '人工演练'
    accesses = []

    def watch(open_file):
        def wrapped(name, mode='r', *args, **kwargs):
            if isinstance(name, (str, Path)) and str(name).lower().endswith(('.csv', '.zip')):
                assert Path(name) == target / 'artificial.csv'
                accesses.append(mode)
            return open_file(name, mode, *args, **kwargs)
        return wrapped

    monkeypatch.setattr(io, 'open', watch(io.open))
    monkeypatch.setattr(builtins, 'open', watch(builtins.open))
    monkeypatch.setattr(release_autoencoder, '_numeric_operation', _forbidden)
    monkeypatch.setattr(release_autoencoder, 'fit_release_autoencoder', _forbidden)
    monkeypatch.setattr(release_iforest, '_compute', _forbidden)
    monkeypatch.setattr(release_iforest, 'fit_release_iforest', _forbidden)
    report = trial.run_artificial(target)
    assert accesses == ['xb', 'rb']
    assert {f.name for f in target.iterdir()} == {'artificial.csv', 'raw', 'prepared'}
    raw = load_release_minute_package(target / 'raw')
    prepared = load_release_input_package(target / 'prepared')
    assert report['status'] == 'ARTIFICIAL_REPLAY_MATCHED' and report['scope'] == 'FIXED_ARTIFICIAL_176_ONLY'
    assert report['schema'] == 'G13U_ARTIFICIAL_TRIAL_V1'
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['registered_source_check'] == 'REJECTED_AS_EXPECTED'
    assert report['model_execution'] == 'NOT_RUN' and report['model_common_valid_minutes'] is None
    assert report['segment_count'] == 4
    assert report['source_sha256'] == 'e11538582584118e8d0e94605d8136ee09de9485e5a9420853f1cd9b57af11da'
    assert report['source_bytes'] == 47631
    assert report['counts'] == dict(source_count=1, minute_count=176, source_valid_minutes=176,
        raw_records=176, eligible_records=176, excluded_records=0, outside_records=0, unplaced_invalid_rows=0)
    resources = report['resources']
    assert resources['source_content_open_count'] == 1 and resources['logical_rows'] == 176
    assert resources['source_bytes_consumed'] == 47631 and resources['cleanup_status'] == 'CLEANED'
    assert 0 < resources['database_bytes_at_close'] <= resources['observed_database_high_water_bytes'] <= 8388608
    for key in ('derivation', 'contrasts'):
        summary = report[key]
        assert report['raw_identity'] == asdict(raw.identity) == summary['raw_identity']
        assert report['prepared_identity'] == asdict(prepared.identity) == summary['prepared_identity']
        assert summary['training_count'] == 18 and summary['calibration_count'] == 10
        assert summary['input_common_minutes'] == 56
        assert summary['replay_status'] == 'MATCHED' and summary['fit_parameters'] == 'NOT_REESTIMATED'
        assert summary['validation_full_history_normal'] == {'P_U': 10, 'P_B': 10, 'P_A': 10}
    assert report['contrasts']['status'] == 'INPUTS_REVIEWED'
    assert report['contrasts']['missing_supply'] == []
    assert report['contrasts']['qualification_counts'] == report['derivation']['qualifications']
    for counts in report['derivation']['qualifications'].values():
        assert (counts['validation_current_normal'], counts['validation_current_attack'],
                counts['validation_current_unknown']) == (10, 0, 0)
    public = json.dumps(report, ensure_ascii=False, allow_nan=False)
    assert len(public.encode()) < 16384
    assert all(phrase not in public for phrase in (str(tmp_path), 'artificial.csv', 'ARTIFICIAL_SRC', '2026-01-'))


@pytest.mark.parametrize('side,change', [
    ('derivation', 'absent'), ('contrasts', 'absent'),
    ('derivation', 'short'), ('contrasts', 'short'),
    ('both', 'short'), ('both', 'bool'), ('both', 'float'), ('both', 'missing_policy'),
    ('both', 'extra_policy'), ('both', 'current_false'), ('both', 'current_float'),
    ('both', 'current_missing'), ('both', 'redistributed'), ('both', 'wrong_scope'),
    ('both', 'test_as_primary'), ('contrasts', 'missing_supply'),
])
def test_validation_receipts_must_match_recipe_even_if_both_agree(tmp_path, monkeypatch, side, change):
    applied = []

    def corrupt(original, counts_key):
        def wrapped(*args):
            report = original(*args)
            history = report['validation_full_history_normal']
            current = report[counts_key]['P_B']
            if change == 'absent':
                del report['validation_full_history_normal']
            elif change == 'missing_policy':
                del history['P_A']
            elif change == 'extra_policy':
                history['P_X'] = 10
            elif change == 'current_false':
                current['validation_current_attack'] = False
            elif change == 'current_float':
                current['validation_current_normal'] = 10.0
            elif change == 'current_missing':
                del current['validation_current_unknown']
            elif change == 'redistributed':
                current.update(validation_current_normal=9, validation_current_unknown=1)
            elif change == 'wrong_scope':
                current['validation_full_history_normal'] = current.pop('validation_current_normal')
            elif change == 'test_as_primary':
                current.update(test_current_normal=15, test_current_unknown=2)
            elif change == 'missing_supply':
                report['missing_supply'] = ['validation_normal']
            else:
                history['P_U'] = {'short': 9, 'bool': True, 'float': 10.0}[change]
            applied.append(counts_key)
            return report
        return wrapped

    if side in ('derivation', 'both'):
        monkeypatch.setattr(trial.gate_binding, 'verify_derivation',
            corrupt(trial.gate_binding.verify_derivation, 'qualifications'))
    if side in ('contrasts', 'both'):
        monkeypatch.setattr(trial.gate_contrasts, 'review_ae_contrasts',
            corrupt(trial.gate_contrasts.review_ae_contrasts, 'qualification_counts'))
    _reject(tmp_path / 'new')
    assert len(applied) == (2 if side == 'both' else 1)


@pytest.mark.parametrize('kind', ['file', 'empty', 'residue', 'missing_parent', 'relative', 'parent', 'string'])
def test_existing_and_nonlocal_targets_rejected_before_builder(tmp_path, monkeypatch, kind):
    target = tmp_path / 'private'
    if kind == 'empty':
        target.mkdir()
    elif kind == 'file':
        target.write_bytes(b'keep')
    elif kind == 'residue':
        target.mkdir()
        (target / 'artificial.csv').write_bytes(b'keep')
    elif kind == 'missing_parent':
        target = target / 'absent'
    elif kind == 'relative':
        target = Path('private')
    elif kind == 'parent':
        target = tmp_path / '..' / 'unused'
    elif kind == 'string':
        target = str(target)
    monkeypatch.setattr(release_example, 'build_release_example', _forbidden)
    _reject(target)
    if kind == 'residue':
        assert (target / 'artificial.csv').read_bytes() == b'keep'
    if kind == 'file':
        assert target.read_bytes() == b'keep'


@pytest.mark.skipif(os.name != 'nt', reason='Windows drive and junction guard')
def test_mapped_drive_rejected_without_opening_target(tmp_path, monkeypatch):
    import ctypes
    target = tmp_path / 'new'
    monkeypatch.setattr(ctypes.windll.kernel32, 'GetDriveTypeW', lambda root: 4)
    monkeypatch.setattr(release_example, 'build_release_example', _forbidden)
    _reject(target)
    assert not target.exists()


def test_preexisting_reparse_ancestor_never_reaches_builder(tmp_path, monkeypatch):
    from types import SimpleNamespace
    real = Path.lstat
    parent = tmp_path / 'private'
    parent.mkdir()
    sentinel = parent / 'keep.txt'
    sentinel.write_bytes(b'keep')

    def reparse(path):
        if path == parent:
            return SimpleNamespace(st_file_attributes=0x400)
        return real(path)

    monkeypatch.setattr(Path, 'lstat', reparse)
    monkeypatch.setattr(release_example, 'build_release_example', _forbidden)
    _reject(parent / 'target')
    assert list(parent.iterdir()) == [sentinel] and sentinel.read_bytes() == b'keep'


def test_completed_trial_cannot_overwrite_its_own_files(tmp_path, monkeypatch):
    target = tmp_path / 'once'
    trial.run_artificial(target)
    previous = {p: (p.stat().st_mtime_ns, sha256(p.read_bytes()).digest())
                for p in target.rglob('*') if p.is_file()}
    monkeypatch.setattr(release_example, 'build_release_example', _forbidden)
    _reject(target)
    assert previous == {p: (p.stat().st_mtime_ns, sha256(p.read_bytes()).digest())
                        for p in target.rglob('*') if p.is_file()}


def test_altered_aggregate_is_refused_before_preprocessing(tmp_path, monkeypatch):
    target = tmp_path / 'foreign'
    original = trial.disk._aggregate_release_files

    def replace_value(*args, **kwargs):
        result = original(*args, **kwargs)
        # A changed packet sum still has the correct row and bucket totals.
        m = result.minutes
        row = m.values[0]
        values = ((row[0], row[1] + 1., *row[2:]), *m.values[1:])
        return replace(result, minutes=replace(m, values=values))

    monkeypatch.setattr(trial.disk, '_aggregate_release_files', replace_value)
    monkeypatch.setattr(trial.inputs, 'prepare_release_inputs', _forbidden)
    _reject(target)
    assert {p.name for p in target.iterdir()} == {'artificial.csv'}


def test_unexpected_content_after_read_is_not_removed(tmp_path, monkeypatch):
    target = tmp_path / 'new'
    original = trial.disk._aggregate_release_files

    def leave_extra(*args, **kwargs):
        result = original(*args, **kwargs)
        (target / 'private.txt').write_bytes(b'keep')
        return result

    monkeypatch.setattr(trial.disk, '_aggregate_release_files', leave_extra)
    monkeypatch.setattr(trial.inputs, 'prepare_release_inputs', _forbidden)
    _reject(target)
    assert (target / 'private.txt').read_bytes() == b'keep'


@pytest.mark.skipif(os.name == 'nt', reason='POSIX directory symlink')
def test_linked_parent_rejected_before_any_content(tmp_path, monkeypatch):
    linked = tmp_path / 'linked'
    linked.symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.setattr(release_example, 'build_release_example', _forbidden)
    _reject(linked / 'new')
    assert not (tmp_path / 'new').exists()


@pytest.mark.parametrize('key', ['metadata_path', 'new_csv_bytes', 'larger_budget', 'extra_source'])
def test_malformed_builder_cannot_choose_another_file(tmp_path, monkeypatch, key):
    builder = release_example.build_release_example
    target = tmp_path / 'new'
    other = tmp_path / 'private.csv'
    other.write_bytes(b'do not touch')

    def changed(**kwargs):
        example = builder(**kwargs)
        members = dict(example.members)
        spec = json.loads(members['aggregate-spec.json'])
        if key == 'metadata_path':
            spec['sources'][0]['path'] = str(other)
        elif key == 'new_csv_bytes':
            members['artificial.csv'] = members['artificial.csv'].replace(b'ARTIFICIAL_SRC', b'ARTIFICIAL_DDD')
            spec['sources'][0]['sha256'] = sha256(members['artificial.csv']).hexdigest()
        elif key == 'larger_budget':
            spec['budget']['max_rows'] = 50000
        else:
            spec['sources'].append(dict(spec['sources'][0], path=str(other)))
        members['aggregate-spec.json'] = json.dumps(spec).encode()
        return replace(example, members=tuple(members.items()))

    monkeypatch.setattr(release_example, 'build_release_example', changed)
    monkeypatch.setattr(trial.disk, '_aggregate_release_files', _forbidden)
    _reject(target)
    assert not target.exists()
    assert other.read_bytes() == b'do not touch'


@pytest.mark.parametrize('failure', ['extra_open', 'stale_raw', 'stale_prepared', 'unearned_match', 'changed_counts'])
def test_inconsistent_receipts_cannot_report_success(tmp_path, monkeypatch, failure):
    target = tmp_path / 'new'
    if failure == 'extra_open':
        aggregate = trial.disk._aggregate_release_files

        def changed(*args, **kwargs):
            value = aggregate(*args, **kwargs)
            receipts = replace(value.resources.reader_receipts, source_content_open_count=2)
            return replace(value, resources=replace(value.resources, reader_receipts=receipts))

        monkeypatch.setattr(trial.disk, '_aggregate_release_files', changed)
    elif failure in ('stale_raw', 'stale_prepared'):
        owner, key = ((trial.raw_store, 'load_release_minute_package') if failure == 'stale_raw'
                      else (trial.prepared_store, 'load_release_input_package'))
        load = getattr(owner, key)

        def stale(*args):
            original = load(*args)
            return replace(original, identity=replace(original.identity, manifest_sha256='0' * 64))

        monkeypatch.setattr(owner, key, stale)
    elif failure == 'unearned_match':
        monkeypatch.setattr(trial.gate_binding, 'verify_before_save', lambda *a: {})
    else:
        inspect = trial.gate_contrasts.review_ae_contrasts
        monkeypatch.setattr(trial.gate_contrasts, 'review_ae_contrasts',
                            lambda *a: dict(inspect(*a), training_count=17))
    _reject(target)
    assert (target / 'artificial.csv').is_file()


@pytest.mark.parametrize('selection', ['all_minutes', 'omit_first_training_minute'])
def test_valid_replay_with_wrong_fit_is_rejected_before_saving_inputs(tmp_path, monkeypatch, selection):
    """A saved-state replay alone cannot establish how the parameters were fit."""
    import numpy as np

    target = tmp_path / 'verification'
    prepare = trial.inputs.prepare_release_inputs
    estimate = trial.inputs._fit_statistics
    observed = []

    def wrong_fit(raw, config):
        baseline = prepare(raw, config)
        with monkeypatch.context() as patch:
            def substitute(z):
                assert z.shape == (18, 13)
                return estimate(np.log1p(np.asarray(raw.minutes.values))
                                if selection == 'all_minutes' else z[1:])

            patch.setattr(trial.inputs, '_fit_statistics', substitute)
            changed = prepare(raw, config)
        state = changed.preprocessing
        assert state.fit_rows_sha256 == baseline.preprocessing.fit_rows_sha256
        assert state.fit_mask_sha256 == baseline.preprocessing.fit_mask_sha256
        assert state.n_samples_seen == baseline.preprocessing.n_samples_seen == 18
        assert changed.identity != baseline.identity
        replay = trial.inputs.verify_release_input_derivation(raw, changed)
        assert replay.status == 'MATCHED' and replay.checks.fit_parameters == 'NOT_REESTIMATED'
        observed.append(selection)
        return changed

    monkeypatch.setattr(trial.inputs, 'prepare_release_inputs', wrong_fit)
    _reject(target)
    assert observed == [selection]
    assert (target / 'raw').is_dir() and not (target / 'prepared').exists()


@pytest.mark.parametrize('review,override', [
    ('derivation', {'preprocessing_count': 17}),
    ('derivation', {'preprocessing_count': 18.0}),
    ('derivation', {'operations': {'real_training': 'RAN'}}),
    ('derivation', {'source_authentication': 'AUTHENTICATED'}),
    ('contrasts', {'source_authentication': 'AUTHENTICATED'}),
    ('derivation', {'registered_source_check': 'PASSED'}),
    ('contrasts', {'registered_source_check': 'PASSED'}),
    ('derivation', {'scope': 'PRODUCTION'}),
    ('contrasts', {'scope': 'PRODUCTION'}),
    ('contrasts', {'common_mask_sha256': '0' * 64}),
    ('contrasts', {'train_mask_sha256': '0' * 64}),
    ('contrasts', {'calibration_mask_sha256': '0' * 64}),
])
def test_inner_reports_cannot_claim_a_different_fit_or_authorization(tmp_path, monkeypatch, review, override):
    owner, attr = ((trial.gate_binding, 'verify_derivation') if review == 'derivation' else
                   (trial.gate_contrasts, 'review_ae_contrasts'))
    original = getattr(owner, attr)
    applied = []

    def changed(*args):
        report = original(*args)
        applied.append(report['fit_parameters'])
        return dict(report, **override)

    monkeypatch.setattr(owner, attr, changed)
    _reject(tmp_path / 'trial')
    assert applied == ['NOT_REESTIMATED']
