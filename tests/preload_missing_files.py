"""Exercise the preload worker with tiny model files and a local HTTP server."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch

code = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(code))
import app
from methods import LANCZOS, UPSCALING
from portable_setup import CPU, Setup, UNIX_RUNTIME, COMFY_CONSTRAINTS


@contextmanager
def serve(payload):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.lstrip('/')
            data = payload[name]
            start = 0
            requested_range = self.headers.get('Range')
            requests.append((name, requested_range))
            if requested_range:
                start = int(requested_range.removeprefix('bytes=').removesuffix('-'))
                self.send_response(206)
                self.send_header('Content-Range', f'bytes {start}-{len(data)-1}/{len(data)}')
            else:
                self.send_response(200)
            self.send_header('Content-Length', str(len(data) - start))
            self.end_headers()
            self.wfile.write(data[start:])

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}', requests
        finally:
            server.shutdown()
            thread.join()


def check(folder, url, requests, payload):
    manifests = ['download_manifest.json', 'method_downloads.json']
    if UNIX_RUNTIME:
        manifests.append(COMFY_CONSTRAINTS)
    for name in manifests:
        copyfile(code / name, folder / name)
    setup = Setup(folder, method=UPSCALING, upscaler=LANCZOS, compute=CPU, notify=lambda _: None)
    setup.models = [dict(path=name, url=f'{url}/{name}', size=len(data), sha256=sha256(data).hexdigest())
                    for name, data in payload.items()]
    (folder / 'existing').write_bytes(payload['existing'])
    (folder / 'partial.part').write_bytes(payload['partial'][:4])
    (folder / 'corrupt').write_bytes(b'?' * len(payload['corrupt']))
    remaining = setup.remaining_downloads()
    assert remaining == {'missing': len(payload['missing']), 'partial': len(payload['partial'])-4}
    owner = SimpleNamespace(events=Queue(), preload_cancelled=Event())
    jobs = [(UPSCALING, False, LANCZOS)]

    with (patch.object(app, 'Setup', return_value=setup),
          patch.object(setup, 'ready', side_effect=AssertionError('Premature full verification')),
          patch.object(setup, 'download', wraps=setup.download) as download):
        app.Application.preload(owner, jobs, CPU, remaining, [])
        assert [c.args[0]['path'] for c in download.call_args_list] == ['missing', 'partial']
        assert owner.events.queue[-1] == ('preload_stage_done', ([], CPU, remaining, []))
        assert requests == [('missing', None), ('partial', 'bytes=4-')]
        for spec in setup.models[1:3]:
            assert setup.valid(spec)
            assert (folder / spec['path']).read_bytes() == payload[spec['path']]
        assert not (folder / 'partial.part').exists()
        download.reset_mock()
        app.Application.preload(owner, jobs, CPU, {}, [])
        download.assert_not_called()
        assert owner.events.queue[-1] == ('preload_stage_done', ([], CPU, {}, []))
        with patch.object(setup, 'runtime_needs_setup', return_value=True):
            app.Application.preload(owner, jobs, CPU, {}, [])
            assert owner.events.queue[-1] == ('preload_stage_done', (jobs, CPU, {}, []))
    # A size match suffices for preloading. Normal validation still distinguishes
    # a good existing model from a damaged file of exactly the same length.
    existing, corrupt = setup.models[0], setup.models[-1]
    assert not setup.valid(existing) and not setup.valid(corrupt)
    verified_path = setup.download(existing, local_only=True)
    assert verified_path is not None and verified_path.samefile(folder / 'existing'), verified_path
    assert setup.valid(existing) and setup.download(corrupt, local_only=True) is None
    assert requests == [('missing', None), ('partial', 'bytes=4-')]


if __name__ == '__main__':
    data = {k: (k+' test model').encode() for k in ('existing', 'missing', 'partial', 'corrupt')}
    with TemporaryDirectory() as temp, serve(data) as (url, requests):
        check(Path(temp), url, requests, data)
    print('PASS: existing file skipped, missing file downloaded, partial resumed, '
          'second run idle, runtime setup queued separately, content validation preserved')
