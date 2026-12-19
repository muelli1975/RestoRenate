"""Refresh the exact archive previously published for this version and platform."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = Path('source').resolve()
# Reuse the extraction and archive routines used by the earlier release backports.
sys.path.insert(0, str(HERE.parent / 'preset_backport'))
from build import extract, digest, zip_portable

version, platform = sys.argv[1:]
plan = json.loads((HERE / 'plan.json').read_text())[version]
suffix = {'linux':'Linux_x64.tar.gz', 'macos':'macOS_AppleSilicon.zip', 'windows':'Windows_x64.zip'}[platform]
name = f'RestoRenate_{version}_{suffix}'
out = Path('candidates').resolve() / name
out.parent.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    archive = work / name
    subprocess.run(['gh','release','download','v'+version,'-p',name,'-D',work], check=True)
    assert digest(archive) == plan['assets'][name]
    stage = work / 'stage'
    extract(archive, stage, platform)
    archive.unlink()
    package = stage / 'RestoRenate'
    code = package / '_internal' if (package / '_internal/app.py').is_file() else package
    help_file = code / 'look_controls.py'
    def normalized_hash(path):
        return hashlib.sha256(path.read_text(encoding='utf-8-sig').encode('utf-8')).hexdigest()
    assert normalized_hash(help_file) == plan['guide'], 'Published help differs from reviewed source'
    shutil.copyfile(SOURCE / 'look_controls.py', help_file)
    expected = digest(help_file)
    if platform == 'windows':
        subprocess.run([sys.executable,'-c','from freeze_windows import build_windows_gui; from pathlib import Path; import sys; build_windows_gui(Path(sys.argv[1]))',package],
                       cwd=SOURCE / 'scripts', check=True)
        zip_portable(stage, out)
    elif platform == 'macos':
        subprocess.run(['ditto','-c','-k','--keepParent',package,out],check=True)
    else:
        subprocess.run(['tar','-C',stage,'-czf',out,package.name],check=True)
    shutil.rmtree(stage)
    extract(out, stage, platform)
    assert digest(help_file) == expected
    python = package / ('runtime/python/python.exe' if platform == 'windows' else 'runtime/python/bin/python3.12')
    display = ['xvfb-run','-a','-s','-screen 0 1920x1080x24'] if platform == 'linux' else []
    subprocess.run([*display,python,'-I','-B',HERE / 'smoke.py',code],check=True,timeout=120)
    if platform == 'windows':
        subprocess.run([sys.executable,HERE / 'window.py',package / 'RestoRenate.exe',
                        'RestoRenate – '+version,'screenshots/F1.png'],check=True,timeout=120)
    if platform == 'macos':
        app = package / 'RestoRenate.app'
        if subprocess.run(['codesign','-d',app], capture_output=True).returncode == 0:
            subprocess.run(['codesign','--verify','--strict',app],check=True)
print(name, digest(out))
