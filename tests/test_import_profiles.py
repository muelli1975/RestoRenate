"""Regression tests for the photo importer's embedded profile handling."""
from io import BytesIO
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageCms

if __name__ == '__main__' and '--package' in sys.argv:
    option = sys.argv.index('--package')
    internal = Path(sys.argv.pop(option + 1)).resolve() / '_internal'
    sys.argv.pop(option)
    if not (internal / 'imaging.py').is_file():
        raise FileNotFoundError(internal / 'imaging.py')
    sys.path.insert(0, str(internal))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from imaging import SRGB, open_photo


def round_trip(image, file_format, profile):
    with BytesIO() as data:
        image.save(data, format=file_format, icc_profile=profile)
        data.seek(0)
        return open_photo(data)[0]


class ImportProfileTests(unittest.TestCase):
    def test_gray_jpeg_with_rgb_profile(self):
        image = Image.new('L', (8, 8), 93)
        with self.assertNoLogs('imaging', level='WARNING'):
            result = round_trip(image, 'JPEG', SRGB.tobytes())
        self.assertEqual(result.tobytes(), image.convert('RGB').tobytes())

    def test_gray_jpeg_without_profile(self):
        image = Image.new('L', (8, 8), 93)
        with self.assertNoLogs('imaging', level='WARNING'):
            result = round_trip(image, 'JPEG', None)
        self.assertEqual(result.tobytes(), image.convert('RGB').tobytes())

    def test_lab_profile_is_applied(self):
        lab = ImageCms.ImageCmsProfile(ImageCms.createProfile('LAB'))
        image = Image.new('LAB', (2, 1), (144, 153, 182))
        expected = ImageCms.profileToProfile(image, lab, SRGB, outputMode='RGB')
        with self.assertNoLogs('imaging', level='WARNING'):
            result = round_trip(image, 'TIFF', lab.tobytes())
        self.assertEqual(result.tobytes(), expected.tobytes())

    def test_invalid_profile_keeps_pixels_and_alpha(self):
        image = Image.new('RGBA', (2, 1), (42, 75, 135, 255))
        image.putpixel((0, 0), (0, 0, 0, 0))
        with self.assertLogs('imaging', level='WARNING'):
            result = round_trip(image, 'PNG', b'invalid profile')
        self.assertEqual(result.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(result.getpixel((1, 0)), (42, 75, 135))

    def test_16_bit_scan_retains_midtones(self):
        image = Image.frombytes('I;16', (3, 1), bytes.fromhex('0000 0080 ffff'))
        result = round_trip(image, 'PNG', SRGB.tobytes())
        self.assertEqual(result.tobytes(), bytes([0] * 3 + [128] * 3 + [255] * 3))


if __name__ == '__main__':
    unittest.main()
