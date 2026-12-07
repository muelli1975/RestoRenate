"""Verify the JPEG presets and existing PNG workflow metadata in the portable package."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image, JpegImagePlugin

root = Path(sys.argv[1]).resolve()
internal = root / '_internal'
sys.path[:0] = [str(internal), str(root)]

from imaging import FORMATS, exiftool_executable, normalize_output_format, save_result


def quantization(image, quality):
    data = BytesIO()
    image.save(data, 'JPEG', quality=quality, subsampling=0)
    data.seek(0)
    with Image.open(data) as encoded:
        return encoded.quantization


assert list(FORMATS) == ['PNG', 'JPEG 90', 'JPEG 95', 'TIFF']
assert normalize_output_format('JPEG 95 · 4:4:4') == 'JPEG 95'

with TemporaryDirectory() as temporary:
    directory = Path(temporary)
    source = directory / 'Original.jpg'
    exiftool = exiftool_executable(root)
    assert exiftool is not None
    with Image.new('RGB', (40, 26), (25, 100, 175)) as image:
        exif = Image.Exif()
        exif[0x010f] = 'RestoRenate Test Camera'
        image.save(source, exif=exif)
        for choice, quality in (('JPEG 90', 90), ('JPEG 95', 95), ('JPEG 95 · 4:4:4', 95)):
            output, _ = save_result(image, source, directory / 'out', choice, None, exiftool)
            with Image.open(output) as restored:
                assert restored.quantization == quantization(image, quality), choice
                assert JpegImagePlugin.get_sampling(restored) == 0, choice
            actual = subprocess.check_output(
                [str(exiftool), '-s3', '-Make', str(output)], text=True, timeout=30
            ).strip()
            assert actual == 'RestoRenate Test Camera', choice
        comfy = {'prompt': '{}', 'workflow': '{"last_node_id": 1}'}
        output, _ = save_result(image, source, directory / 'out', 'PNG', None, exiftool, comfy_info=comfy)
        with Image.open(output) as restored:
            assert all(restored.info[key] == value for key, value in comfy.items())
            assert not restored.getexif()

print('JPEG 90 and 95, migrated JPEG selection, 4:4:4 chroma, EXIF and ComfyUI PNG metadata passed.')
