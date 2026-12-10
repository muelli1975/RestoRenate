"""Exercise the actual packaged image loader, including the code inside the Windows EXE."""
from io import BytesIO
from pathlib import Path
import sys
from types import ModuleType
from unittest import TestCase

from PIL import Image, ImageCms

package = Path(sys.argv[1]).resolve()
code = package / '_internal'
sys.path.insert(0, str(code if (code / 'imaging.py').is_file() else package))
if '--frozen' in sys.argv:
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(package / 'RestoRenate.exe'))
    pyz, = (key for key, entry in archive.toc.items() if entry[-1] == 'z')
    module = ModuleType('imaging')
    module.__file__ = str(code / 'imaging.py')
    exec(archive.open_embedded_archive(pyz).extract('imaging'), module.__dict__)
    sys.modules['imaging'] = module

import imaging

photo = Image.new('L', (32, 16))
photo.putdata(list(range(256)) * 2)
for profile in (imaging.SRGB.tobytes(), b'unreadable profile'):
    data = BytesIO()
    photo.save(data, format='JPEG', quality=95, dpi=(300, 300), icc_profile=profile)
    data.seek(0)
    with Image.open(data) as decoded:
        expected = decoded.convert('RGB')
    data.seek(0)
    if profile != b'unreadable profile':
        with TestCase().assertNoLogs('imaging', level='WARNING'):
            actual, dpi = imaging.open_photo(data)
    else:
        with TestCase().assertLogs('imaging', level='WARNING'):
            actual, dpi = imaging.open_photo(data)
    assert actual.tobytes() == expected.tobytes() and dpi == (300, 300)
print('Packaged ICC grayscale import and unreadable profile fallback passed', sys.argv[2:])
