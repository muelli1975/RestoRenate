"""Patch the source actually shipped, retaining release-specific runtimes and fixes."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from freeze_windows import build_windows_gui
from repack_portable import zip_portable
from rewrite_rr import patch_source


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def extract(archive, stage, os_name):
    stage.mkdir()
    if os_name == 'linux':
        subprocess.run(['tar', '-xzf', archive, '-C', stage], check=True)
    elif os_name == 'macos':
        subprocess.run(['ditto', '-x', '-k', archive, stage], check=True)
    else:
        with ZipFile(archive) as z:
            z.extractall(stage)


def guide(package):
    for path in package.glob('README*'):
        if path.suffix.lower() not in ('.md', '.txt'):
            continue
        data = path.read_text(encoding='utf-8-sig')
        data = data.replace('Einstellungen und eigene Presets stehen\nin settings.json direkt im Programmordner.', 'Persönliche Einstellungen stehen in settings.json.')
        data = data.replace('The settings and custom presets are in\nsettings.json at the top level of the program folder.', 'Personal settings are in settings.json.')
        if 'DE' in path.name or 'EN' not in path.name:
            data += '\nEigene Verarbeitungspresets liegen einzeln in `presets/` (JSON), gespeicherte Prompts in `prompts/` (TXT). Zum Austauschen die Datei kopieren und RestoRenate neu starten. Vorlagen aus älteren settings.json werden nicht eingelesen.\n'
        if 'EN' in path.name or 'DE' not in path.name:
            data += '\nCustom processing presets are individual JSON files in `presets/`; saved prompts are text files in `prompts/`. Copy the file to the matching folder and restart RestoRenate. Presets in older settings files are not imported.\n'
        path.write_text(data, encoding='utf-8')


def build(tag, os_name, name):
    plan, = (r for r in json.loads((HERE / 'plan.json').read_bytes()) if r['tag'] == tag)
    out = Path('candidates').resolve() / name
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        subprocess.run(['gh', 'release', 'download', tag, '-p', name, '-D', work], check=True)
        assert digest(work / name) == plan['files'][name]
        stage = work / 'stage'
        extract(work / name, stage, os_name)
        package = stage / 'RestoRenate'
        code = package / '_internal' if (package / '_internal/app.py').is_file() else package
        app = code / 'app.py'
        app.write_text(patch_source(app.read_text(encoding='utf-8-sig')), encoding='utf-8')
        shutil.copyfile(ROOT / 'preset_files.py', code / 'preset_files.py')
        signed = os_name == 'macos' and subprocess.run(
            ['codesign', '-d', package / 'RestoRenate.app'], capture_output=True).returncode == 0
        guide(package)
        if os_name == 'windows':
            build_windows_gui(package)
            zip_portable(stage, out)
        elif os_name == 'macos':
            subprocess.run(['ditto', '-c', '-k', '--keepParent', package, out], check=True)
        else:
            subprocess.run(['tar', '-C', stage, '-czf', out, package.name], check=True)
        expected = digest(app)
        shutil.rmtree(stage)
        extract(out, stage, os_name)
        assert digest(app) == expected
        python = package / ('runtime/python/python.exe' if os_name == 'windows' else 'runtime/python/bin/python3.12')
        cmd = [python, '-I', '-B', HERE / 'smoke.py', package]
        subprocess.run((['xvfb-run', '-a'] if os_name == 'linux' else []) + cmd, check=True, timeout=100)
        if os_name == 'windows':
            subprocess.run(['pwsh', '-File', ROOT / 'tests/windows_exe.ps1', package, tag[1:]], check=True)
        if signed:
            subprocess.run(['codesign','--verify','--strict', package / 'RestoRenate.app'], check=True)
    print(tag, name, digest(out), flush=True)


if __name__ == '__main__':
    build(*sys.argv[1:])
