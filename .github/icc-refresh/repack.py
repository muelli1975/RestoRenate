"""Refresh one historical package, preserving that release's own program and runtime."""
import argparse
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
sys.path.insert(0, str(ROOT / 'scripts'))
from repack_portable import zip_portable

PLATFORMS = {'windows': 'Windows', 'macos': 'macOS', 'linux': 'Linux'}


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def extract(archive, target, platform):
    target.mkdir()
    if platform == 'windows':
        with ZipFile(archive) as package:
            package.extractall(target)
    elif platform == 'macos':
        subprocess.run(['ditto', '-x', '-k', archive, target], check=True)
    else:
        subprocess.run(['tar', '-xzf', archive, '-C', target], check=True)


def apply_source(package, plan, work):
    code = package / '_internal'
    if not (code / 'imaging.py').is_file():
        code = package
    for name in ('imaging.py', 'language.py'):
        filename = code / name
        original = subprocess.check_output(['git', 'show', plan['tag'] + ':' + name])
        fixed = subprocess.check_output(['git', 'show', plan['source'] + ':' + name])
        old = filename.read_bytes()
        newlines = b'\r\n' if b'\r\n' in old else b'\n'
        candidates = [work / p for p in ('shipped', 'tagged', 'patched')]
        for p, data in zip(candidates, (old, original, fixed), strict=True):
            p.write_bytes(data.replace(b'\r\n', b'\n'))
        merged = subprocess.check_output(['git', 'merge-file', '-p', *candidates])
        compile(merged, str(filename), 'exec')
        filename.write_bytes(merged.replace(b'\n', newlines))
        if name == 'imaging.py':
            assert b'def _to_srgb' in merged


def build(platform, tag):
    plan, = (r for r in json.loads((HERE / 'releases.json').read_bytes()) if r['tag'] == tag)
    asset, = (a for a in plan['assets'] if PLATFORMS[platform] in a['name'])
    output = Path('candidates').resolve() / tag / asset['name']
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        subprocess.run(['gh', 'release', 'download', tag, '-p', asset['name'], '-D', work], check=True)
        archive = work / asset['name']
        assert sha256(archive) == asset['digest'], archive
        stage = work / 'stage'
        extract(archive, stage, platform)
        package = stage / 'RestoRenate'
        signed = (platform == 'macos' and subprocess.run(['codesign', '-d', package / 'RestoRenate.app'],
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0)
        apply_source(package, plan, work)
        if platform == 'windows':
            from freeze_windows import build_windows_gui
            build_windows_gui(package)
            zip_portable(stage, output)
        elif platform == 'macos':
            subprocess.run(['ditto', '-c', '-k', '--keepParent', package, output], check=True)
        else:
            subprocess.run(['tar', '-C', stage, '-czf', output, 'RestoRenate'], check=True)
        shutil.rmtree(stage)
        extract(output, stage, platform)
        runtime = 'runtime/python/python.exe' if platform == 'windows' else 'runtime/python/bin/python3.12'
        subprocess.run([package / runtime, '-I', '-B', HERE / 'smoke.py', package], check=True)
        if platform == 'windows':
            subprocess.run([sys.executable, HERE / 'smoke.py', package, '--frozen'], check=True)
            subprocess.run(['pwsh', '-NoProfile', '-File', ROOT / 'tests/windows_exe.ps1',
                            package, tag.removeprefix('v')], check=True)
        if signed:
            subprocess.run(['codesign', '--verify', '--strict', package / 'RestoRenate.app'], check=True)
    output.with_name(output.name + '.sha256').write_text(sha256(output) + '\n', encoding='ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('platform', choices=PLATFORMS)
    parser.add_argument('tag')
    args = parser.parse_args()
    build(args.platform, args.tag)
