"""Real HTTP, abrupt termination and saved-byte recovery; synthetic only."""
import errno
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, ProxyHandler, build_opener

from filelock import FileLock
from traffic_anomaly.contracts import ErrorResponse

from .conftest import FIXTURE, ROOT


def _assert_resources_released(database, port, timeout=2):
    begin = monotonic()
    while True:
        try:
            with socket.socket() as probe:
                option = getattr(socket, 'SO_EXCLUSIVEADDRUSE', socket.SO_REUSEADDR)
                probe.setsockopt(socket.SOL_SOCKET, option, 1)
                probe.bind(('127.0.0.1', port))
                probe.listen(1)
            break
        except OSError as error:
            assert error.errno in (errno.EADDRINUSE, errno.EACCES,
                getattr(errno, 'WSAEADDRINUSE', errno.EADDRINUSE),
                getattr(errno, 'WSAEACCES', errno.EACCES)), error
            assert monotonic() - begin < timeout, 'HTTP port remained occupied after shutdown'
            sleep(.025)
    listener_delay = monotonic() - begin
    # A single nonblocking open can see Windows sharing/delete-pending or an
    # oplock break; require the same worker lock to become available in a bound.
    with FileLock(str(database.resolve()) + '.worker.lock', timeout=timeout):
        pass
    return dict(port_rebound=True, worker_lock_reacquired=True,
                port_release_wait_seconds=listener_delay,
                total_resource_wait_seconds=monotonic()-begin)


def test_http_crash_recovery_and_new_submission(tmp_path, fixture_data):
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    base = f'http://127.0.0.1:{port}/api/v1'
    local_http = build_opener(ProxyHandler({}))
    database = tmp_path / 'tasks.sqlite3'
    output = tmp_path / 'runs'
    settings_path = tmp_path / 'settings.json'
    settings_path.write_text(json.dumps({'database': str(database), 'output': str(output)}), encoding='utf-8')
    code = '''
import sys, time, uvicorn
from pathlib import Path
from traffic_api.app import create_app
from traffic_api.schemas import Settings
class Block:
    def execute(self, config, workspace):
        while True:
            time.sleep(1)
settings = Settings.model_validate_json(Path(sys.argv[1]).read_bytes())
uvicorn.run(create_app(settings, fixture_path=Path(sys.argv[2]), executor=Block()), host='127.0.0.1', port=int(sys.argv[3]))
'''

    def fetch(path, body=None, *, status=200, method=None):
        data = json.dumps(body).encode() if body is not None else None
        try:
            response = local_http.open(Request(base + path, data=data, method=method,
                headers={'Content-Type': 'application/json'}), timeout=2)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            assert response.status == status, (path, response.status)
            headers = {key.lower(): value for key, value in response.headers.items()}
            if status >= 400:
                assert headers['content-type'] == 'application/json'
                ErrorResponse.model_validate_json(payload)
                assert not any(value in payload.lower() for value in (b'private', b'traceback', b'secret'))
            return headers, payload

    def request(path, body=None, **kwargs):
        return json.loads(fetch(path, body, **kwargs)[1])

    def until(check, child):
        deadline = monotonic() + 15
        while monotonic() < deadline:
            assert child.poll() is None, 'HTTP child exited before readiness'
            try:
                value = check()
                if value:
                    return value
            except (URLError, TimeoutError, ConnectionError):
                pass
            sleep(0.05)
        raise AssertionError('HTTP server did not reach expected state')

    def launch(args, log):
        return subprocess.Popen([sys.executable, *args], cwd=ROOT, stdout=log, stderr=log,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def stop(child, *, crash=False):
        if child.poll() is None:
            # POSIX SIGTERM waits for Block forever; crash recovery needs kill.
            child.kill() if crash else child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
        assert child.poll() is not None

    def cli(log):
        return launch(['-m', 'traffic_api.app', '--settings', str(settings_path),
                       '--fixture', str(FIXTURE), '--port', str(port)], log)

    kinds = {'scores': ('scores.parquet', 'application/vnd.apache.parquet'),
             'metrics': ('metrics.json', 'application/json'),
             'config': ('config.json', 'application/json')}

    def exports(run_id):
        workspace = output / run_id
        manifest = json.loads((workspace / 'manifest.json').read_bytes())
        assert manifest['run_id'] == run_id and manifest['evidence_kind'] == 'SYNTHETIC_ONLY'
        digests = {entry['path']: entry['sha256'] for entry in manifest['files']}
        saved = {}
        for kind, (name, media_type) in kinds.items():
            headers, payload = fetch(f'/runs/{run_id}/exports/{kind}?page=2&page_size=1')
            assert payload == (workspace / name).read_bytes(), 'HTTP export bytes differ from saved artifact'
            assert hashlib.sha256(payload).hexdigest() == digests[name]
            assert headers['content-type'] == media_type
            assert headers['content-disposition'] == f'attachment; filename="{run_id}-{name}"'
            assert headers['content-length'] == str(len(payload))
            saved[kind] = payload
        return saved

    with (tmp_path / 'process.log').open('wb') as log:
        child = launch(['-c', code, str(settings_path), str(FIXTURE), str(port)], log)
        try:
            until(lambda: request('/datasets'), child)
            accepted = request('/runs', fixture_data['request'], status=202)
            assert accepted['status'] == 'queued'
            run_id = accepted['run_id']
            until(lambda: request('/runs/' + run_id)['status'] == 'running', child)
            assert request('/runs', fixture_data['request'], status=409)['error']['code'] == 'RUN_BUSY'
            assert request(f'/runs/{run_id}/exports/scores', status=409)['error']['code'] == 'RESULT_NOT_READY'
        finally:
            stop(child, crash=True)
        child = cli(log)
        try:
            until(lambda: request('/datasets'), child)
            recovered = request('/runs/' + run_id)
            assert recovered['status'] == 'failed'
            assert recovered['error']['code'] == 'WORKER_INTERRUPTED'
            fresh = request('/runs', fixture_data['request'], status=202)['run_id']
            assert fresh != run_id
            until(lambda: request('/runs/' + fresh)['status'] == 'succeeded', child)
            before = request('/runs/' + fresh)
            assert before['run_id'] == fresh and before['evidence_kind'] == 'SYNTHETIC_ONLY'
            series = request(f'/runs/{fresh}/series')
            detail = request(f'/runs/{fresh}/minutes/2026-01-01T00%3A01%3A00Z')
            evaluation = request(f'/runs/{fresh}/evaluation')
            assert series['total'] == 4
            for value in (series, detail, evaluation):
                assert value['run_id'] == fresh and value['evidence_kind'] == 'SYNTHETIC_ONLY'
            assert detail['point'] == series['items'][1]
            original = exports(fresh)
            assert json.loads(original['metrics']) == evaluation
            assert json.loads(original['config']) == before['config']
            assert request('/runs/unknown', status=404)['error']['code'] == 'NOT_FOUND'
            assert request(f'/runs/{fresh}/exports/manifest', status=422)['error']['code'] == 'VALIDATION_ERROR'
            assert request('/runs/unknown', method='DELETE', status=405)['error']['code'] == 'VALIDATION_ERROR'
            target = output / fresh / 'metrics.json'
            try:
                target.write_bytes(b'private/path traceback secret')
                assert request(f'/runs/{fresh}/exports/metrics', status=500)['error']['code'] == 'EXECUTION_FAILED'
            finally:
                target.write_bytes(original['metrics'])
        finally:
            stop(child)
        child = cli(log)
        try:
            until(lambda: request('/datasets'), child)
            assert request('/runs/' + run_id) == recovered
            assert request('/runs/' + fresh) == before
            assert request(f'/runs/{fresh}/series') == series
            assert exports(fresh) == original
        finally:
            stop(child)
    # All service processes exited before checking the owned resources.
    (tmp_path / 'cleanup.json').write_text(json.dumps(
        _assert_resources_released(database, port)), encoding='utf-8')
