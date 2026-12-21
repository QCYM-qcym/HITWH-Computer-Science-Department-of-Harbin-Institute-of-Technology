"""Only the fixed artificial rehearsal must enforce exact narrowed views."""
import json
from unittest.mock import Mock

import numpy as np
import pytest

from tests.core.release_input_cases import documents, make_config, reseal
from tests.data_audit.trial_cases import artificial_minutes
from tools.data_audit import gate_supervisor as supervisor, gate_trial as trial
from tools.data_audit.gate_trial_statistics import verify_statistics
from traffic_anomaly import release_inputs as inputs


_CELLS = [('current', 30), ('15', 118), ('30', 175)]


def _drift(raw, prepared, view, index):
    # A complete new envelope. The v1 replay tolerates this value, but it
    # changes a float32 feature at a common train, calibration or test index.
    docs = documents(dict(inputs.encode_release_input_package(prepared)))
    values = docs['inputs.json']
    rows = values['current_values'] if view == 'current' else values['histories'][view]['residual']
    assert values['common_valid'][index] and rows[index][0] == 0.
    rows[index][0] = 5e-13
    assert np.float32(rows[index][0]) != 0.
    altered = inputs.decode_release_input_package(reseal(docs))
    assert altered.identity != prepared.identity
    assert inputs.verify_release_input_derivation(raw, altered).status == 'MATCHED'
    assert verify_statistics(raw, altered) is None
    return altered


@pytest.mark.parametrize('view,index', _CELLS)
def test_worker_stops_before_writing_drifted_preparation(monkeypatch, tmp_path, view, index):
    directory = tmp_path / 'trial'
    prepare = inputs.prepare_release_inputs
    sealed = []

    def changed(raw, config):
        altered = _drift(raw, prepare(raw, config), view, index)
        sealed.append(altered.identity)
        return altered

    monkeypatch.setattr(inputs, 'prepare_release_inputs', changed)
    with pytest.raises(ValueError, match='^ARTIFICIAL_TRIAL_FAILED$') as caught:
        trial.run_artificial(directory)
    assert caught.value.__suppress_context__ and len(sealed) == 1
    # Direct callers own the directory. The private SQLite scratch space
    # was already reclaimed and no prepared package may have been written.
    assert {p.name for p in directory.iterdir()} == {'artificial.csv', 'raw'}


@pytest.mark.parametrize('view,index', [(None, None), *_CELLS])
def test_parent_rechecks_changed_views_before_cleanup(monkeypatch, capsys, view, index):
    # Simulate the process boundary only. Use genuine package writers,
    # readers and matching child manifests in the supervisor's private tree.
    context, reader, writer = Mock(), Mock(), Mock()
    context.Pipe.return_value = reader, writer
    proc = context.Process.return_value
    proc.pid, proc.exitcode = 71, 0
    proc.is_alive.return_value = False
    reader.poll.return_value = True
    roots = []

    def worker():
        directory, _ = context.Process.call_args.kwargs['args']
        source, _, raw = artificial_minutes(directory)
        prepared = inputs.prepare_release_inputs(raw, make_config())
        if view is not None:
            prepared = _drift(raw, prepared, view, index)
        directory.mkdir()
        (directory / 'artificial.csv').write_bytes(source)
        first = trial.raw_store.save_release_minute_package(raw.minutes, raw.segments, directory / 'raw')
        second = trial.prepared_store.save_release_input_package(prepared, directory / 'prepared')
        receipt = dict(supervisor._EXPECTED, pid=71, measurement='UNAVAILABLE', peak_working_set_bytes=None,
                       raw_manifest_sha256=first.manifest_sha256, prepared_manifest_sha256=second.manifest_sha256)
        reader.recv_bytes.return_value = json.dumps(receipt).encode()
        roots.append(directory.parent)

    proc.start.side_effect = worker
    monkeypatch.setattr(supervisor.multiprocessing, 'get_context', lambda _: context)
    status = supervisor.main([])
    out, err = capsys.readouterr()
    assert len(roots) == 1 and not roots[0].exists()
    proc.close.assert_called_once()
    reader.close.assert_called_once()
    if view is None:
        assert status == 0 and not err and json.loads(out)['cleanup'] == 'CLEANED'
    else:
        assert status == 2 and not out and json.loads(err) == {'error': 'REHEARSAL_FAILED'}
