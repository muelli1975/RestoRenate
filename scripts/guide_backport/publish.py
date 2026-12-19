"""Replace only the reviewed version's three downloads, checksums and source link."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path('publisher/scripts').resolve()))
from release_assets import api, file_hash, replace_assets

version = sys.argv[1]
plan = json.loads((HERE/'plan.json').read_text())[version]
tag = 'v'+version
release = json.loads(api(f"repos/{os.environ['GITHUB_REPOSITORY']}/releases/tags/{tag}"))
assert release['id'] == plan['id'] and not any(release[k] for k in ('draft','prerelease','immutable'))
before = {a['name']:a['digest'].removeprefix('sha256:') for a in release['assets']}
files = {p.name:p for p in Path('staged').iterdir() if p.is_file()}
assert files.keys() == plan['assets'].keys() - {'SHA256SUMS.txt'}
if before != plan['assets']:
    assert plan['source'] in release['body'] and all(before[n] == file_hash(p) for n,p in files.items())
    print(tag, 'already published')
    sys.exit(0)
with TemporaryDirectory() as folder:
    tmp = Path(folder)
    notes = release['body']
    old_link = '/commit/'+plan['old_source']
    assert notes.count(old_link) == 1
    notes = notes.replace(old_link,'/commit/'+plan['source'])
    lines = []
    for name,p in sorted(files.items()):
        old = before[name]
        assert notes.count(old) == 1
        new = file_hash(p)
        notes = notes.replace(old, new)
        lines.append(f'{new}  {name}')
    sums = tmp / 'SHA256SUMS.txt'
    sums.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    files[sums.name] = sums
    replace_assets(release, files, notes, tmp)
