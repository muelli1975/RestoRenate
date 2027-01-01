"""One text-only edit proposal using a local llama.cpp server."""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic
from urllib import error, request
from uuid import uuid4
from zipfile import ZipFile

from language import translate as tr
from portable_paths import CODE
from portable_setup import SetupCancelled
from technical_logs import TechnicalLog, drain_process_log

MODELS = {'qwen': 'Qwen3.5-4B', 'gemma': 'Gemma 4 E4B'}
SYSTEM = """Write one complete English editing instruction for the selected image-editing model.
The user is editing existing images. Describe the requested changes and relevant details to preserve.
Follow their latest request, revising the current draft when provided. Preserve literal text intended to appear in the image.
You receive text and the presence of image slots only. Do not claim to see the images or invent their contents.
For a two-image edit, clearly identify the role of each image. Do not refer to an unavailable image.
Return the editing instruction in the prompt field, without commentary."""


def local_gguf(filename):
    path = Path(filename)
    shard = re.fullmatch(r'(.+)-(\d{5})-of-(\d{5})\.gguf', path.name, re.I)
    if shard:
        count = int(shard[3])
        if not 1 <= int(shard[2]) <= count:
            raise ValueError(tr('Ungültige GGUF-Datei: {0}', path.name))
        for index in range(1, count + 1):
            part = path.with_name(f'{shard[1]}-{index:05d}-of-{count:05d}{path.suffix}')
            if not part.is_file():
                raise FileNotFoundError(part)
        path = path.with_name(f'{shard[1]}-00001-of-{count:05d}{path.suffix}')
    with path.open('rb') as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:4] != b'GGUF' or not any(header[8:16]):
        raise ValueError(tr('Ungültige GGUF-Datei: {0}', path.name))
    return path.resolve()


def selected_device(saved, has_cuda):
    return 'NVIDIA (CUDA)' if has_cuda and saved != 'CPU' else 'CPU'


def assets(model_key, cuda):
    catalog = json.loads((CODE / 'assistant_downloads.json').read_text(encoding='utf-8'))
    model = catalog[model_key] if model_key in MODELS else None
    runtime = catalog['cuda' if cuda else 'cpu'] if sys.platform == 'win32' else []
    return model, runtime


@dataclass(frozen=True)
class AssistantPreload:
    key: str
    device: str

    def files(self):
        model, runtime = assets(self.key, self.device == 'NVIDIA (CUDA)')
        return [model, *runtime]

    def download(self, setup):
        files = self.files()
        remaining = sum(setup.remaining_downloads(files).values())
        if remaining and shutil.disk_usage(setup.root).free < remaining + 128 * 1024**2:
            raise RuntimeError(tr('Für die Einrichtung ist zu wenig freier Speicher vorhanden.'))
        from transfer_order import prepare_transfers
        prepare_transfers(setup, files, setup.remaining_downloads(files))
        for spec in files:
            setup.download(spec)


def install_server(setup, specs):
    if sys.platform != 'win32':
        executable = CODE / 'tools' / 'llama-server'
        if not executable.is_file():
            raise FileNotFoundError(executable)
        return executable
    directory = setup.root / 'backend' / Path(specs[0]['path']).stem
    directory.mkdir(parents=True, exist_ok=True)
    for spec in specs:
        source = setup.download(spec)
        with ZipFile(source) as archive:
            for entry in archive.infolist():
                setup.check()
                path = PurePosixPath(entry.filename.replace('\\', '/'))
                if entry.is_dir() or path.is_absolute() or '..' in path.parts or ':' in str(path):
                    continue
                if path.suffix.lower() in ('.exe', '.dll'):
                    target = directory / path.name
                elif any(s in str(path).lower() for s in ('license', 'licence', 'notice', 'copying')):
                    target = directory / 'notices' / source.stem / path
                else:
                    continue
                if target.is_file() and target.stat().st_size == entry.file_size:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=target.parent) as temp:
                    staged = Path(temp) / path.name
                    with archive.open(entry) as src, staged.open('wb') as out:
                        shutil.copyfileobj(src, out, 1024 * 1024)
                    staged.replace(target)
    return directory / 'llama-server.exe'


@contextmanager
def local_server(executable, model, cuda, cancel, root):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    token = uuid4().hex
    args = [str(executable), '-m', str(model), '--host', '127.0.0.1', '--port', str(port),
            '--api-key', token, '-c', '16384', '-np', '1']
    args += ['--device', 'CUDA0', '-ngl', 'auto', '--fit', 'on'] if cuda else ['-ngl', '0']
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    log = TechnicalLog(root / 'logs/prompt-assistant.log')
    reader = Thread(target=drain_process_log, args=(proc.stdout, log), daemon=True)
    reader.start()
    done = Event()
    def stop_on_cancel():
        while not done.wait(.1):
            if cancel.is_set():
                if proc.poll() is None:
                    proc.terminate()
                return
    watcher = Thread(target=stop_on_cancel, daemon=True)
    watcher.start()
    client = request.build_opener(request.ProxyHandler({}))
    def fetch(path, payload=None, timeout=2):
        req = request.Request(f'http://127.0.0.1:{port}'+path,
                              data=json.dumps(payload).encode() if payload is not None else None,
                              headers={'Content-Type':'application/json', 'Authorization':'Bearer '+token})
        with client.open(req, timeout=timeout) as response:
            return json.load(response)
    try:
        until = monotonic() + 180
        while not cancel.is_set():
            if proc.poll() is not None:
                raise RuntimeError(tr('Sprachmodell konnte nicht geladen werden. Details in logs/prompt-assistant.log.'))
            try:
                fetch('/health')
                break
            except (OSError, error.URLError):
                if monotonic() >= until:
                    raise TimeoutError(tr('Zeitüberschreitung beim Laden des Sprachmodells.'))
                cancel.wait(.15)
        if cancel.is_set():
            raise SetupCancelled()
        yield fetch
    finally:
        done.set()
        watcher.join()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        reader.join(timeout=2)


def generate(setup, model_key, custom_path, cuda, context, cancel, *, gpu=None):
    model_spec, runtime = assets(model_key, cuda)
    from transfer_order import prepare_transfers
    specs = [*([model_spec] if model_spec else []), *runtime]
    prepare_transfers(setup, specs, setup.remaining_downloads(specs))
    model = local_gguf(setup.download(model_spec) if model_spec else custom_path)
    executable = install_server(setup, runtime)
    setup.check()
    with gpu if gpu is not None else nullcontext():
        setup.notify(tr('Sprachmodell wird geladen …'))
        with local_server(executable, model, cuda, cancel, setup.root) as fetch:
            setup.notify(tr('Entwurf wird erstellt …'))
            schema = {'type':'object', 'properties':{'prompt':{'type':'string'}},
                      'required':['prompt'], 'additionalProperties':False}
            payload = dict(messages=[{'role':'system','content':SYSTEM},
                                     {'role':'user','content':json.dumps(context, ensure_ascii=False)}],
                           temperature=.65, max_tokens=1024, chat_template_kwargs={'enable_thinking':False},
                           response_format={'type':'json_schema','json_schema':{'name':'edit','schema':schema}})
            choice = fetch('/v1/chat/completions', payload, 300)['choices'][0]
            if choice.get('finish_reason') != 'stop':
                raise ValueError(tr('Der Entwurf ist unvollständig. Bitte die Anfrage kürzen.'))
            result = json.loads(choice['message']['content'])['prompt'].strip()
            if not result:
                raise ValueError(tr('Das Sprachmodell hat keinen Entwurf geliefert.'))
            return result
