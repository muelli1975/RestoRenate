"""Check actual portable code and, on Windows, the module frozen in the EXE."""
from pathlib import Path
import sys
from unittest.mock import patch
from tempfile import TemporaryDirectory
from types import ModuleType
import importlib

package = Path(sys.argv[1]).resolve()
name = sys.argv[2]
code = package / '_internal' if (package / '_internal' / 'app.py').exists() else package
sys.path.insert(0, str(code))
if '--frozen' in sys.argv:
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(package / 'RestoRenate.exe'))
    pyz, = (k for k, entry in archive.toc.items() if entry[-1] == 'z')
    module = ModuleType(name)
    module.__file__ = str(code / (name + '.py'))
    exec(archive.open_embedded_archive(pyz).extract(name), module.__dict__)
else:
    module = importlib.import_module(name)

assert name == 'preload_models'
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    specs = [dict(path='one', size=12), dict(path='two', size=16)]
    (root/'one').write_bytes(b'x'*12)
    (root/'two.part').write_bytes(b'x'*16)
    assert not module.models_present(root,specs)
    (root/'two.part').rename(root/'two')
    with patch.object(Path,'open',side_effect=AssertionError('Opened model')):
        assert module.models_present(root,specs)
        assert not module.models_present(root,[])
        specs[1]['size'] = 18
        assert not module.models_present(root,specs)
assert not hasattr(module,'verify_local_models')
print('Model list verified', name, sys.argv[3:])
