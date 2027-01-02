"""Build a checked portable archive on top of a verified RestoRenate 1.0 runtime."""
import argparse
from datetime import datetime
from hashlib import file_digest
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
BASE_SHA256 = {
    'windows': 'b81d1045d67088525bef336f7f2ce3a8a793c8a029726c3b43076274b524f5cd',
    'linux': 'af47a581c74f49aa17699fab8b6043734a12ae678b7fb7143c094f0a018b2137',
    'macos': 'e76ee64c0e36c71fa2408da7a29a77acac2a7ceab9f35162e1d32d0e8e597704',
}


def extract(base, stage):
    if base.name.endswith('.tar.gz'):
        with tarfile.open(base, 'r:gz') as package:
            package.extractall(stage, filter='data')
        return
    with ZipFile(base) as package:
        for member in package.infolist():
            relative = Path(member.filename)
            if relative.is_absolute() or '..' in relative.parts or relative.parts[0] != 'RestoRenate':
                raise ValueError(f'Unsafe archive member: {member.filename}')
            path = stage / relative
            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                link = package.read(member).decode('utf-8')
                if not (path.parent / link).resolve().is_relative_to(stage):
                    raise ValueError(f'Unsafe archive link: {member.filename}')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(link)
            else:
                package.extract(member, stage)
                if not member.is_dir():
                    timestamp = datetime(*member.date_time).timestamp()
                    os.utime(path, (timestamp, timestamp))
                if mode & 0o777:
                    path.chmod(mode & 0o777)


def zip_portable(stage, output):
    with ZipFile(output, 'w', compression=ZIP_DEFLATED, compresslevel=4) as package:
        for path in sorted(stage.rglob('*')):
            name = path.relative_to(stage).as_posix()
            if path.is_symlink():
                entry = ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                package.writestr(entry, path.readlink().as_posix())
            else:
                package.write(path, name)
    with ZipFile(output) as package:
        if package.testzip() is not None or len(set(package.namelist())) != len(package.namelist()):
            raise ValueError('The archive integrity check failed.')


def build(base, output, platform, smoke_dir, base_sha256=None):
    if base_sha256 is not None and base_sha256 != BASE_SHA256[platform]:
        raise ValueError("Runtime digest changed. Review the build input before repacking.")
    with base.open('rb') as stream:
        if file_digest(stream, 'sha256').hexdigest() != BASE_SHA256[platform]:
            raise ValueError('The original package differs from the verified runtime.')
    output.parent.mkdir(parents=True, exist_ok=True)
    (ROOT / 'build').mkdir(exist_ok=True)
    with TemporaryDirectory(prefix='restorenate-build-', dir=ROOT / 'build') as temp:
        stage = Path(temp)
        extract(base, stage)
        package = stage / 'RestoRenate'
        code = package / '_internal'
        # Only the extracted staging area is disposable. Keep runtime libraries.
        for old_module in code.glob('*.py'):
            old_module.unlink()
        for relative in ('assets/luts', 'vendor/ComfyUI-VOSR2', 'vendor/RestoRenateSR'):
            if (package / relative).is_dir():
                shutil.rmtree(package / relative)
        for path in (ROOT / 'src/restorenate').glob('*.py'):
            shutil.copy2(path, code / path.name)
        for name in ('constraints-comfy-unix.txt', 'download_manifest.json', 'method_downloads.json', 'assistant_downloads.json',
                     'exiftool_restorenate.config'):
            shutil.copy2(ROOT / name, code / name)
        # Always replace the runtime's old icon before freezing the executable.
        shutil.copy2(ROOT / 'assets/restorenate.ico', package / 'assets/restorenate.ico')
        (package / 'assets/dismiss-circle.png').unlink(missing_ok=True)
        # Replace the photo folders inherited from the verified base archive.
        for name in ('examples', 'test'):
            if (package / name).is_dir():
                shutil.rmtree(package / name)
        from bundle_examples import bundle_examples
        bundle_examples(package)
        shutil.copytree(ROOT / 'assets/luts', package / 'assets/luts', dirs_exist_ok=True)
        shutil.copytree(ROOT / 'licenses', package / 'licenses', dirs_exist_ok=True)
        shutil.copytree(ROOT / 'vendor/ComfyUI-VOSR2', package / 'vendor/ComfyUI-VOSR2', dirs_exist_ok=True)
        shutil.copytree(ROOT / 'vendor/RestoRenateSR', package / 'vendor/RestoRenateSR', dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        from bundle_upscalers import bundle_upscalers
        bundle_upscalers(package)
        if platform == 'windows':
            from freeze_windows import build_windows_gui
            build_windows_gui(package)
        if platform == 'macos' and sys.platform == 'darwin':
            bundle = package / 'RestoRenate.app'
            shutil.copy2(ROOT / 'scripts/macos/Info.plist', bundle / 'Contents/Info.plist')
            subprocess.run(['codesign', '--force', '--sign', '-', str(bundle)], check=True)
        from package_notices import write_package
        write_package(package)
        from portable_layout import install
        install(package)
        temporary_output = output.with_name(output.name + '.part')
        try:
            if platform == 'linux':
                with tarfile.open(temporary_output, 'w:gz', compresslevel=4) as archive:
                    archive.add(package, arcname=package.name)
            else:
                zip_portable(stage, temporary_output)
            from package_guard import verify
            verify(temporary_output)
            temporary_output.replace(output)
            if smoke_dir is not None:
                smoke_dir.mkdir(parents=True, exist_ok=False)
                extract(output, smoke_dir.resolve())
        finally:
            temporary_output.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('platform', choices=BASE_SHA256)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--smoke-dir', type=Path)
    parser.add_argument('--base-sha256')
    args = parser.parse_args()
    build(args.base, args.output, args.platform, args.smoke_dir, args.base_sha256)
