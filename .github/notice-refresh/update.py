"""Refresh published documentation without rebuilding a platform or uploading CI artifacts."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from repack import repack
from release_assets import replace_assets

HERE = Path(__file__).resolve().parent
REPO = os.environ['GITHUB_REPOSITORY']
PLANS = json.loads((HERE / 'originals.json').read_text())
REVISION = os.environ['GITHUB_SHA']
MARKER = f'[Package notices / Pakethinweise](https://github.com/{REPO}/commit/{REVISION})'


def release(tag):
    return json.loads(subprocess.check_output(['gh', 'api', f'repos/{REPO}/releases/tags/{tag}']))


def sha(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def digests(r):
    assert not r['draft'] and not r['immutable']
    assert all(a['state'] == 'uploaded' for a in r['assets'])
    return {a['name']: a['digest'].removeprefix('sha256:') for a in r['assets']}


def update(tag, originals, root):
    initial = release(tag)
    names = [name for name in originals if name.endswith(('.zip', '.tar.gz'))]
    assert len(names) == 3 and not initial['prerelease'] and initial['tag_name'] == tag
    current = digests(initial)
    if MARKER in initial['body']:
        assert set(current) == set(originals) and all(current[n] != originals[n] for n in names)
        return
    assert current == originals, f'{tag}: published assets changed since the audit'
    assert all(not a['label'] for a in initial['assets'] if a['name'] in names + ['SHA256SUMS.txt'])
    src, dst = root / 'source', root / 'updated'
    src.mkdir()
    dst.mkdir()
    def prepare(name):
        subprocess.run(['gh','release','download',tag,'--pattern',name,'--dir',str(src)],check=True)
        assert sha(src / name) == originals[name], name
        repack(src / name, dst / name)
        print(f'{tag}: verified contents, names and permissions of {name}', flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(prepare, names))
    manifest = 'SHA256SUMS.txt'
    subprocess.run(['gh','release','download',tag,'--pattern',manifest,'--dir',str(src)],check=True)
    assert sha(src / manifest) == originals[manifest]
    sums = (src / manifest).read_bytes()
    body = initial['body']
    for name in names:
        old, new = originals[name], sha(dst / name)
        assert old != new and sums.count(old.encode()) == 1 and body.count(old) == 1
        sums = sums.replace(old.encode(), new.encode())
        body = body.replace(old, new)
    (dst / manifest).write_bytes(sums)
    body = body.rstrip() + '\n\n' + MARKER + '\n'
    expected = originals | {n:sha(dst / n) for n in [*names,manifest]}
    latest = release(tag)
    assert latest['body'] == initial['body'] and digests(latest) == originals
    stage = root / 'stage'
    stage.mkdir()
    replace_assets(latest, {n:dst / n for n in [*names,manifest]}, body, stage)
    final = release(tag)
    assert digests(final) == expected and final['body'] == body
    print(f'{tag}: verified 3 public downloads, manifest and release notes', flush=True)


if __name__ == '__main__':
    tags = json.loads(subprocess.check_output(['gh','release','list','--exclude-drafts','--limit','100','--json','tagName']))
    assert {t['tagName'] for t in tags} == set(PLANS)
    for tag in sorted(PLANS):
        with TemporaryDirectory() as work:
            update(tag, PLANS[tag], Path(work))
