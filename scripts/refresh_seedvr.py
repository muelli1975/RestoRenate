"""Check the published 1.3–1.5 payloads and restore only the original SeedVR2 VAE nodes."""
import ast
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from freeze_windows import build_windows_gui
from release_assets import api, gh, file_hash, replace_assets
from repack_portable import extract, zip_portable

SUFFIXES = {'Windows': 'Windows_x64.zip', 'Darwin': 'macOS_AppleSilicon.zip', 'Linux': 'Linux_x64.tar.gz'}
TILES = dict(tile_size=512, overlap=128, temporal_size=4096, temporal_overlap=8)


def check_graph(source):
    tree = ast.parse(source)
    func, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'append_seedvr2']
    tree.body = [func]
    scope = {'RESULT_NODE': '14'}
    exec(compile(tree, 'method_graphs.py', 'exec'), scope)
    kinds = set()
    for size in ((333, 200), (6314, 4320)):
        graph = {'14': {'inputs': {'images': ['11', 0]}}}
        scope['append_seedvr2'](graph, {'upscale_seedvr2': 'dit', 'upscale_seedvr2_vae': 'vae'}, size, 17)
        for node, kind, inputs in [('44', 'VAEEncode', {'vae': ['42', 0], 'pixels': ['41', 0]}),
                                   ('47', 'VAEDecode', {'vae': ['42', 0], 'samples': ['46', 0]})]:
            spec = graph[node]
            if spec == dict(class_type=kind + 'Tiled', inputs={**inputs, **TILES}):
                kinds.add('tiled')
            elif spec == dict(class_type=kind, inputs=inputs):
                kinds.add('regular')
            else:
                raise ValueError(f'Unexpected SeedVR2 node: {spec}')
    mode, = kinds
    return mode


def update(code):
    path = code / 'method_graphs.py'
    source = path.read_text(encoding='utf-8')
    if check_graph(source) == 'tiled':
        return False
    for old, new in [
        ("    add(44, 'VAEEncode', vae=['42', 0], pixels=['41', 0])",
         "    tiles = dict(tile_size=512, overlap=128, temporal_size=4096, temporal_overlap=8)\n"
         "    add(44, 'VAEEncodeTiled', vae=['42', 0], pixels=['41', 0], **tiles)"),
        ("    add(47, 'VAEDecode', vae=['42', 0], samples=['46', 0])",
         "    add(47, 'VAEDecodeTiled', vae=['42', 0], samples=['46', 0], **tiles)")]:
        if source.count(old) != 1:
            raise ValueError('Unrecognized historical source')
        source = source.replace(old, new)
    assert check_graph(source) == 'tiled'
    path.write_text(source, encoding='utf-8')
    p = code / 'restoration.py'
    source = p.read_text(encoding='utf-8')
    for kind, label in [('VAEEncode', 'Bild wird kodiert'), ('VAEDecode', 'Bild wird dekodiert')]:
        if f"'{kind}Tiled':" not in source:
            line = f"    '{kind}': '{label}',"
            assert source.count(line) == 1
            source = source.replace(line, line + f"\n    '{kind}Tiled': '{label}',")
    p.write_text(source, encoding='utf-8')
    return True


def release(version):
    return json.loads(api(f"repos/{os.environ['GITHUB_REPOSITORY']}/releases/tags/v{version}"))


def build(version):
    system = platform.system()
    name = f'RestoRenate_{version}_{SUFFIXES[system]}'
    asset, = [a for a in release(version)['assets'] if a['name'] == name]
    target = (Path('dist') / name).resolve()
    target.parent.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        gh('release', 'download', 'v' + version, '-p', name, '-D', root)
        original = root / name
        before = file_hash(original)
        assert asset['digest'] == 'sha256:' + before
        stage = root / 'stage'
        package = stage / 'RestoRenate'
        def unpack(archive):
            stage.mkdir()
            if system == 'Darwin':
                subprocess.run(['ditto', '-x', '-k', archive, stage], check=True)
            else:
                extract(archive, stage)
        unpack(original)
        original.unlink()
        code = package / '_internal' if (package / '_internal/app.py').is_file() else package
        changed = update(code)
        if changed:
            if system == 'Windows':
                build_windows_gui(package)
                zip_portable(stage, target)
            elif system == 'Darwin':
                subprocess.run(['ditto', '-c', '-k', '--keepParent', package, target], check=True)
            else:
                subprocess.run(['tar', '-C', stage, '-czf', target, 'RestoRenate'], check=True)
            shutil.rmtree(stage)
            unpack(target)
            assert check_graph((code / 'method_graphs.py').read_text(encoding='utf-8')) == 'tiled'
            if system == 'Windows':
                subprocess.run(['pwsh', '-NoProfile', '-File', 'tests/windows_exe.ps1', package, version], check=True)
            else:
                python = package / 'runtime/python/bin/python3.12'
                if not python.is_file():
                    python = next(p for p in (package/'runtime/python/bin').glob('python3.*')
                                  if p.name.split('.')[-1].isdigit())
                subprocess.run([python, '-c', 'import restoration, method_graphs'], check=True, cwd=code)
        record = dict(name=name, before=before, after=file_hash(target) if changed else before)
        (target.parent / 'checked.json').write_text(json.dumps(record))
        print(f'{name}: {"updated" if changed else "already original"}; both VAE nodes verified.')


def publish(version):
    current = release(version)
    assert not current['draft'] and not current.get('immutable')
    assets = {a['name']: a['digest'] for a in current['assets']}
    reports = list(Path('verified').glob('*/checked.json'))
    checked = set()
    files = {}
    manifest = 'SHA256SUMS.txt'
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        gh('release', 'download', 'v'+version, '-p', manifest, '-D', stage)
        sums = stage / manifest
        assert 'sha256:' + file_hash(sums) == assets[manifest]
        checksum_text = sums.read_text()
        body = current['body']
        for report in reports:
            rec = json.loads(report.read_bytes())
            name, old, new = (rec[k] for k in ('name', 'before', 'after'))
            assert name not in checked and assets[name] == 'sha256:' + old and old in checksum_text
            checked.add(name)
            if old != new:
                archive = report.parent / name
                assert file_hash(archive) == new
                files[name] = archive
                checksum_text = checksum_text.replace(old, new)
                body = body.replace(old, new)
        assert checked == {f'RestoRenate_{version}_{s}' for s in SUFFIXES.values()}
        print('Updated:', sorted(files), 'Already original:', sorted(checked - files.keys()))
        if files:
            sums.write_text(checksum_text)
            body += '\nSeedVR2: 512 × 512 px, 128 px Überlappung beim Kodieren und Dekodieren. / 128 px overlap during encoding and decoding.\n'
            replace_assets(current, {**files, manifest: sums}, body, stage)


if __name__ == '__main__':
    command, version = sys.argv[1:]
    assert version in ('1.3', '1.4', '1.5')
    {'build': build, 'publish': publish}[command](version)
