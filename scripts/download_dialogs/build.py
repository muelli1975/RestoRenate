"""Verify, amend, repackage and exercise one existing portable distribution."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from backport import update
from maintenance import update as update_dialogs

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from freeze_windows import build_windows_gui
from repack_portable import zip_portable


def extract(archive, stage, platform):
    stage.mkdir()
    if platform == 'Linux':
        subprocess.run(['tar', '-xzf', archive, '-C', stage], check=True)
    elif platform == 'macOS':
        subprocess.run(['ditto', '-x', '-k', archive, stage], check=True)
    else:
        with ZipFile(archive) as zipped:
            zipped.extractall(stage)


def main(version, platform):
    plan = json.loads((REPO / '.github/scripts/approved-assets.json').read_text())[version]
    name, = [name for name in plan if name.startswith('RestoRenate_') and platform in name]
    out = Path('candidates').resolve() / name
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        subprocess.run(['gh','release','download','v'+version,'-p',name,'-D',work], check=True)
        with (work/name).open('rb') as f:
            assert hashlib.file_digest(f, 'sha256').hexdigest() == plan[name]
        stage = work/'stage'
        extract(work/name, stage, platform)
        (work/name).unlink()
        package = stage/'RestoRenate'
        code = package/'_internal' if (package/'_internal/app.py').is_file() else package
        update(code, REPO/'download_view.py')
        update_dialogs(code, version)
        if platform == 'Windows':
            build_windows_gui(package)
            zip_portable(stage, out)
        elif platform == 'macOS':
            subprocess.run(['ditto','-c','-k','--keepParent',package,out],check=True)
        else:
            subprocess.run(['tar','-C',stage,'-czf',out,package.name],check=True)
        shutil.rmtree(stage)
        extract(out, stage, platform)
        python = package/('runtime/python/python.exe' if platform == 'Windows' else 'runtime/python/bin/python3.12')
        cmd = [python, '-I', '-B', HERE/'check.py', code]
        subprocess.run((['xvfb-run','-a'] if platform == 'Linux' else [])+cmd,check=True,timeout=140)
        if platform == 'Windows':
            subprocess.run([python, '-I', '-B', HERE/'check_maintenance.py', code, version], check=True, timeout=120)
            subprocess.run(['pwsh','-File',REPO/'tests/windows_exe.ps1',package,version],check=True)
        if platform == 'macOS' and subprocess.run(['codesign','-d',package/'RestoRenate.app'],capture_output=True).returncode == 0:
            subprocess.run(['codesign','--verify','--strict',package/'RestoRenate.app'],check=True)


if __name__ == '__main__':
    main(*sys.argv[1:])
