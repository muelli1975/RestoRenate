"""Rehearse the public 1.5 refresh and rollback without contacting a release."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import release_assets


class RefreshTests(unittest.TestCase):
    def rehearse(self, corrupt_download=False, interrupted=False):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for platform in ('Windows_x64.zip', 'macOS_AppleSilicon.zip', 'Linux_x64.tar.gz'):
                (folder / ('RestoRenate_1.5_' + platform)).write_bytes(platform.encode())
            sums = [f'{release_assets.file_hash(p)}  {p.name}' for p in sorted(folder.iterdir())]
            (folder / 'SHA256SUMS.txt').write_text('\n'.join(sums) + '\n')
            files = sorted(folder.iterdir())
            items = {i: (p.name, b'previous') for i, p in enumerate(files)}
            original = items.copy()
            release = dict(id=19, tag_name='v1.5', draft=False, prerelease=False,
                           immutable=False, body='previous notes')

            def api(endpoint, method='GET', **fields):
                if method == 'GET':
                    assets = [dict(id=i, name=n, state='uploaded', digest='sha256:' + sha256(data).hexdigest())
                              for i, (n, data) in items.items()]
                    return json.dumps(dict(release, assets=assets))
                ident = int(endpoint.split('/')[-1])
                if 'body' in fields:
                    release.update(fields)
                elif method == 'DELETE':
                    del items[ident]
                else:
                    name = fields['name']
                    self.assertNotIn(name, [current for current, _ in items.values()])
                    items[ident] = (name, items[ident][1])

            attempts = []
            def gh(_, operation, tag, *args):
                self.assertEqual(tag, 'v1.5')
                if operation == 'upload':
                    path, = args
                    items[max(items) + 1] = (path.name, path.read_bytes())
                else:
                    _, name, _, destination = args
                    destination.mkdir(exist_ok=True)
                    attempts.append(name)
                    if interrupted and len(attempts) == 1:
                        (destination / name).write_bytes(b'partial')
                        raise subprocess.CalledProcessError(1, 'gh')
                    self.assertFalse((destination / name).exists())
                    data = dict(items.values())[name]
                    (destination / name).write_bytes(b'damaged' if corrupt_download else data)

            env = dict(GITHUB_REPOSITORY='example/RestoRenate', GITHUB_RUN_ID='1', GITHUB_RUN_ATTEMPT='1')
            with patch.dict(release_assets.os.environ, env), patch.object(release_assets, 'api', api), \
                    patch.object(release_assets, 'gh', gh):
                if corrupt_download:
                    with self.assertRaisesRegex(ValueError, 'Published download mismatch'):
                        release_assets.refresh_15(folder, 'new notes')
                    self.assertEqual(items, original)
                    self.assertEqual(release['body'], 'previous notes')
                else:
                    release_assets.refresh_15(folder, 'new notes')
                    self.assertEqual(dict(items.values()), {p.name: p.read_bytes() for p in files})
                    self.assertEqual(release['body'], 'new notes')
                    if interrupted:
                        self.assertEqual(attempts[0], attempts[1])
                        self.assertCountEqual(attempts[1:], [p.name for p in files])

    def test_interrupted_verification_download(self):
        with patch.object(release_assets.time, 'sleep'):
            self.rehearse(interrupted=True)

    def test_all_downloads_and_notes(self):
        self.rehearse()

    def test_download_mismatch_restores_all_originals(self):
        self.rehearse(corrupt_download=True)


if __name__ == '__main__':
    unittest.main()
