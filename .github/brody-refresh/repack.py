"""Replace the selected photograph and its credit, preserving the original member payloads."""
from copy import copy
from hashlib import file_digest, sha256
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
ROOT = Path(__file__).resolve().parents[2]

PREFIX = 'RestoRenate/test/'
OLD = PREFIX + '1925_Brody_Louis.jpg'
NEW = PREFIX + '1925_Brody_Louis.png'
CREDITS = PREFIX + 'CREDITS.md'


def changes(names, read):
    assert OLD in names and NEW not in names and CREDITS in names
    source = ROOT / 'examples'
    references = (source / 'CREDITS.md').read_bytes()
    photos = {n for n in names if n.startswith(PREFIX) and n.lower().endswith(('.jpg', '.png'))}
    expected = {PREFIX + p.name for p in source.iterdir() if p.suffix in ('.jpg', '.png')}
    assert len(photos) == 30 and photos - {OLD} | {NEW} == expected
    assert sha256(read(OLD)).hexdigest() == '6db6da65dcd7547508996852e07541e34d0af4eda9d31abba88d9a8806403f03'
    previous = read(CREDITS)
    assert sha256(previous.replace(b'\r\n', b'\n')).hexdigest() == 'd99cc24b0cede1e5faca55f414fb4bb55b2f0227553cf59a6ec2bcd2c6aeb87d'
    if b'\r\n' in previous:
        assert previous.count(b'\n') == previous.count(b'\r\n')
        references = references.replace(b'\n', b'\r\n')
    picture = (source / '1925_Brody_Louis.png').read_bytes()
    assert sha256(picture).hexdigest() == '0fd977ce595915b6c312918bf40d0d97cdab530fadfae84c79b8a54b6d94e8f6'
    return {OLD: (NEW, picture), CREDITS: (CREDITS, references)}


def repack_zip(src, dst):
    with zipfile.ZipFile(src) as z:
        edits = changes([i.filename for i in z.infolist() if not i.is_dir()], z.read)
        shutil.copyfile(src, dst)
        # Info-ZIP copies every other member's compressed data and header directly.
        subprocess.run(['zip', '-q', '-d', str(dst), *edits], check=True)
        with zipfile.ZipFile(dst, 'a') as out:
            for old, (new, data) in edits.items():
                info = copy(z.getinfo(old))
                info.filename = new
                out.writestr(info, data)
        with zipfile.ZipFile(dst) as out:
            assert len(out.namelist()) == len(set(out.namelist())) == len(z.namelist())
            assert set(out.namelist()) == (set(z.namelist()) - {OLD}) | {NEW}
            for info in z.infolist():
                name = info.filename
                new = edits[name][0] if name in edits else name
                target = out.getinfo(new)
                assert (info.external_attr, info.date_time) == (target.external_attr, target.date_time), name
                with out.open(target) as f:
                    actual = file_digest(f, 'sha256').digest()
                if name in edits:
                    expected = sha256(edits[name][1]).digest()
                else:
                    with z.open(info) as f:
                        expected = file_digest(f, 'sha256').digest()
                assert actual == expected, name


def tar_record(m, digest):
    return (m.type, m.mode, m.uid, m.gid, m.uname, m.gname, m.mtime, m.linkname, m.size, digest)


def repack_tar(src, dst):
    before = {}
    docs = {}
    with tarfile.open(src, 'r|gz') as archive:
        for m in archive:
            digest = None
            if m.isfile():
                f = archive.extractfile(m)
                if m.name in (OLD, CREDITS):
                    docs[m.name] = f.read()
                    digest = sha256(docs[m.name]).digest()
                else:
                    digest = file_digest(f, 'sha256').digest()
            assert m.name not in before
            before[m.name] = tar_record(m, digest)
    edits = changes([name for name, rec in before.items() if rec[-1] is not None], docs.__getitem__)
    expected = before.copy()
    with tarfile.open(src, 'r|gz') as archive, tarfile.open(dst, 'w:gz', compresslevel=3) as out:
        for m in archive:
            if m.name in edits:
                name, data = edits[m.name]
                del expected[m.name]
                m = copy(m)
                m.name = name
                m.pax_headers = dict(m.pax_headers)
                if 'path' in m.pax_headers:
                    m.pax_headers['path'] = name
                m.size = len(data)
                expected[name] = tar_record(m, sha256(data).digest())
                out.addfile(m, BytesIO(data))
            else:
                out.addfile(m, archive.extractfile(m) if m.isfile() else None)
    with tarfile.open(dst, 'r|gz') as archive:
        for m in archive:
            digest = file_digest(archive.extractfile(m), 'sha256').digest() if m.isfile() else None
            assert tar_record(m, digest) == expected.pop(m.name), m.name
    assert not expected


def repack(src, dst):
    if src.name.endswith('.zip'):
        repack_zip(src, dst)
    else:
        assert src.name.endswith('.tar.gz')
        repack_tar(src, dst)


if __name__ == '__main__':
    repack(Path(sys.argv[1]), Path(sys.argv[2]))
