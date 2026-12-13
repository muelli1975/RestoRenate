"""Only replace the checked archives of the specifically affected releases."""
import json
import os
from pathlib import Path
import tempfile
from repack import HERE, sha256
from release_assets import api, replace_assets

repo = os.environ['GITHUB_REPOSITORY']
assert repo == 'muelli1975/RestoRenate'
plans = json.loads((HERE / 'releases.json').read_text())
assert {p['tag'] for p in plans} == {'v1.2', 'v1.4', 'v1.5'}
prepared = []
for plan in plans:
    tag = plan['tag']
    release = json.loads(api(f"repos/{repo}/releases/{plan['id']}"))
    assert release['tag_name'] == tag and not any(release[k] for k in ('draft','prerelease','immutable'))
    originals = {a['name']: a['digest'].removeprefix('sha256:') for a in release['assets']}
    assert originals == plan['files']
    files = {}
    notes = release['body'].rstrip()
    checksums = []
    for name, old in originals.items():
        if name == 'SHA256SUMS.txt':
            continue
        path, = Path('staged').glob(f'*/{tag}/{name}')
        digest = sha256(path)
        assert path.with_name(name+'.sha256').read_text().strip() == digest
        assert digest != old and old in notes
        notes = notes.replace(old, digest)
        checksums.append(f'{digest}  {name}\n')
        files[name] = path
    assert len(files) == 3
    sums = Path(tag+'.txt')
    sums.write_text(''.join(sorted(checksums)), encoding='ascii')
    files['SHA256SUMS.txt'] = sums
    title = ('Modellprüfung / Model verification' if tag == 'v1.2'
             else 'Modellhinweise am Mauszeiger / Model hints near the pointer')
    notes += f"\n\n[{title}](https://github.com/{repo}/commit/{plan['source']})\n"
    prepared.append((release, files, notes))

for release, files, notes in prepared:
    current = json.loads(api(f"repos/{repo}/releases/{release['id']}"))
    assert current['body'] == release['body']
    assert [(a['id'],a['digest']) for a in current['assets']] == [(a['id'],a['digest']) for a in release['assets']]
    with tempfile.TemporaryDirectory() as work:
        replace_assets(release, files, notes, Path(work))
    print(release['tag_name'], 'published and verified', flush=True)
