"""Rebuild historical packages from their published payload, changing only preload behavior."""
from hashlib import file_digest
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from backport_preload import update
from release_assets import api, gh, replace_assets
from freeze_windows import build_windows_gui
from repack_portable import extract, zip_portable

SUFFIXES = {'Windows':'Windows_x64.zip','Darwin':'macOS_AppleSilicon.zip','Linux':'Linux_x64.tar.gz'}
RUNNERS = {'Windows':'windows-2022','Darwin':'macos-15','Linux':'ubuntu-24.04'}


def digest(path):
    with path.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()


def release(version):
    return json.loads(gh('release','view','v'+version,'--json','assets,body,isDraft,tagName'))


def inventory(version):
    names = {a['name'] for a in release(version)['assets']}
    return [{'os':runner,'archive':f'RestoRenate_{version}_{SUFFIXES[system]}'} for system,runner in RUNNERS.items()
            if f'RestoRenate_{version}_{SUFFIXES[system]}' in names]


def build(version, name):
    assert name == f'RestoRenate_{version}_{SUFFIXES[platform.system()]}'
    tag = 'v'+version
    asset = next(a for a in release(version)['assets'] if a['name']==name)
    out = Path('dist').resolve()
    out.mkdir(exist_ok=True)
    with TemporaryDirectory() as work:
        root=Path(work)
        gh('release','download',tag,'-p',name,'-D',root)
        original=root/name
        before=digest(original)
        if 'sha256:'+before != asset['digest']:
            raise ValueError(f'Original checksum mismatch for {name}')
        stage=root/'stage'
        stage.mkdir()
        if platform.system() == 'Darwin':
            subprocess.run(['ditto','-x','-k',original,stage],check=True)
        else:
            extract(original,stage)
        original.unlink()
        package=stage/'RestoRenate'
        code=package/'_internal' if (package/'_internal/app.py').is_file() else package
        update(code)
        target=out/name
        if platform.system()=='Windows':
            build_windows_gui(package)
            zip_portable(stage,target)
            shutil.rmtree(stage)
            extract(target,stage)
            subprocess.run(['pwsh','-NoProfile','-File','tests/windows_exe.ps1',package,version],check=True)
        else:
            if platform.system()=='Darwin':
                subprocess.run(['ditto','-c','-k','--keepParent',package,target],check=True)
                shutil.rmtree(stage)
                subprocess.run(['ditto','-x','-k',target,stage],check=True)
            else:
                subprocess.run(['tar','-C',stage,'-czf',target,'RestoRenate'],check=True)
                shutil.rmtree(stage)
                extract(target,stage)
            python=package/'runtime/python/bin/python3.12'
            if not python.is_file():
                python=next(p for p in (package/'runtime/python/bin').glob('python3*') if p.name.count('.')==1 and p.name.split('.')[-1].isdigit())
            subprocess.run([python,'-c','import app, preload_models, portable_setup'],check=True,cwd=code)
        (out/'refresh.json').write_text(json.dumps({'name':name,'before':before,'after':digest(target)}))


def publish(version):
    import os
    tag='v'+version
    current=json.loads(api(f"repos/{os.environ['GITHUB_REPOSITORY']}/releases/tags/{tag}"))
    assets={a['name']:a for a in current['assets']}
    if current['draft'] or current.get('immutable'):
        raise ValueError('Expected mutable published release')
    with TemporaryDirectory() as tmp:
        stage=Path(tmp)
        manifest='SHA256SUMS.txt'
        gh('release','download',tag,'-p',manifest,'-D',stage)
        sums=stage/manifest
        if assets[manifest]['digest']!='sha256:'+digest(sums):
            raise ValueError('Manifest checksum mismatch')
        original=sums.read_text()
        body=current['body']
        files={}
        for report in Path('verified').glob('*/refresh.json'):
            record=json.loads(report.read_bytes())
            name,old,new=(record[k] for k in ('name','before','after'))
            archive=report.parent/name
            if (assets[name]['digest']!='sha256:'+old or digest(archive)!=new or original.count(old)!=1):
                raise ValueError(f'Unexpected checksum for {name}')
            files[name]=archive
            original=original.replace(old,new)
            body=body.replace(old,new)
        if set(files)!={i['archive'] for i in inventory(version)} or not files:
            raise ValueError('Incomplete verified packages')
        sums.write_text(original)
        replace_assets(current,{**files,manifest:sums},body,stage)


if __name__=='__main__':
    cmd,version,*extra=sys.argv[1:]
    if cmd=='inventory':
        matrix=inventory(version)
        if not matrix: raise ValueError('No matching release packages')
        print(json.dumps({'include':matrix}))
    elif cmd=='build':
        build(version,*extra)
    elif cmd=='publish':
        publish(version)
