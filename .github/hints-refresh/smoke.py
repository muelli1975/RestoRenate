"""Check actual portable code and, on Windows, the module frozen in the EXE."""
from pathlib import Path
import sys
from unittest.mock import Mock, patch
from types import ModuleType
import importlib

package = Path(sys.argv[1]).resolve()
name = sys.argv[2]
code = package / '_internal'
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

if name == 'model_hints':
    for pointer, target in [((28, 54), '+42+72'), ((1010, 750), '+676+632')]:
        window, control = Mock(), Mock()
        window.winfo_reqwidth.return_value = 320
        window.winfo_reqheight.return_value = 100
        control.winfo_pointerxy.return_value = pointer
        with patch.object(module, 'pointer_work_area', return_value=(0, 0, 1024, 768)):
            module.position_tooltip(window, control)
        window.geometry.assert_called_once_with(target)
else:
    assert name == 'preload_models'
    instructions = module.PreloadDialog.__init__.__code__.co_names
    assert 'sorted' in instructions and 'fromkeys' in instructions
print('Packaged module verified', name, sys.argv[3:])
