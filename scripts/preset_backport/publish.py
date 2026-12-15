"""Publish only the checked archives, preserving unrelated release assets and flags."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from build import HERE, digest
from release_assets import api, replace_assets

repo = os.environ['GITHUB_REPOSITORY']
tag = sys.argv[1]
plan, = (r for r in json.loads((HERE / 'plan.json').read_bytes()) if r['tag'] == tag)
release = json.loads(api(f"repos/{repo}/releases/{plan['id']}"))
assert release['tag_name'] == tag and not release['draft'] and not release['immutable']
originals = {a['name']: a['digest'].removeprefix('sha256:') for a in release['assets']}
archives = {n for n in plan['files'] if n.endswith(('.zip', '.tar.gz'))}
files = {p.name: p for p in Path('staged').iterdir() if p.is_file()}
assert files.keys() == archives
marker = f"https://github.com/{repo}/commit/{os.environ['GITHUB_SHA']}"
if originals != plan['files']:
    assert marker in release['body'] and all(originals[n] == digest(p) for n, p in files.items())
    print(tag, 'already published and verified')
    sys.exit(0)
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(['gh', 'release', 'download', tag, '-p', 'SHA256SUMS.txt', '-D', work], check=True)
    sums = work / 'SHA256SUMS.txt'
    assert digest(sums) == originals[sums.name]
    lines = sums.read_text(encoding='utf-8-sig').splitlines()
    notes = release['body'].rstrip()
    for name, path in files.items():
        new = digest(path)
        old = originals[name]
        assert old != new
        notes = notes.replace(old, new)
        matches = [i for i,line in enumerate(lines) if line.split(maxsplit=1)[-1].lstrip('*') == name] if lines and all(lines) else []
        if matches:
            i, = matches
            assert old == lines[i].split()[0]
            lines[i] = f'{new}  {name}'
        else:
            lines = [line.replace(old, new) for line in lines]
            if not any(new in line for line in lines):
                lines.append(f'{new}  {name}')
    sums.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    files[sums.name] = sums
    notes += f"\n\nEigene Presets: `presets/*.json`. Gespeicherte Prompts: `prompts/*.txt`. Kein Import aus settings.json. / Custom presets and prompts are individual files. Older settings entries are not imported. [Source]({marker})\n"
    replace_assets(release, files, notes, work)
