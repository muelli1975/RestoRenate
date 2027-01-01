"""Regression tests for the photo importer's embedded profile handling."""
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, ImageCms

if __name__ == '__main__' and '--package' in sys.argv:
    option = sys.argv.index('--package')
    internal = Path(sys.argv.pop(option + 1)).resolve() / '_internal'
    sys.argv.pop(option)
    if not (internal / 'imaging.py').is_file():
        raise FileNotFoundError(internal / 'imaging.py')
    sys.path.insert(0, str(internal))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/restorenate'))
from crop import CropRegion
from imaging import PreviewImageCache, SRGB, open_photo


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


class PreviewCacheTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / 'source.png'
        photo = Image.new('RGB', (12, 8), 'navy')
        photo.putpixel((0, 0), (200, 80, 20))
        photo.save(self.path)
        self.cache = PreviewImageCache()

    def test_reuse_pixels_for_identical_geometry(self):
        crop = CropRegion((12, 8), (0, 0, 4, 4))
        for options in ({}, {'rotation': 1}, {'crop': crop}):
            expected, _ = open_photo(self.path, **options)
            with patch('imaging.open_photo', wraps=open_photo) as decode:
                photo = self.cache.read(self.path, **options)
                self.assertIs(self.cache.read(self.path, **options), photo)
                self.assertEqual(decode.call_count, 1)
            self.assertEqual((photo.size, photo.tobytes()), (expected.size, expected.tobytes()))

    def test_replaced_and_deleted_file(self):
        original = self.cache.read(self.path)
        replacement = self.folder / 'replacement.png'
        Image.new('RGB', original.size, 'gold').save(replacement)
        replacement.replace(self.path)
        self.assertNotEqual(self.cache.read(self.path).getpixel((0, 0)), original.getpixel((0, 0)))
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.cache.read(self.path)

    def test_lru_entry_and_memory_limits(self):
        paths = []
        for i in range(5):
            path = self.folder / f'{i}.png'
            path.write_bytes(self.path.read_bytes())
            paths.append(path)
        first, second = [self.cache.read(p) for p in paths[:2]]
        for path in paths[2:4]:
            self.cache.read(path)
        self.cache.read(paths[0])
        self.cache.read(paths[4])
        self.assertIs(self.cache.read(paths[0]), first)
        self.assertIsNot(self.cache.read(paths[1]), second)

        cache = PreviewImageCache(max_bytes=12 * 8 * 4)
        one = cache.read(paths[0])
        cache.read(paths[1])
        self.assertIsNot(cache.read(paths[0]), one)
        cache = PreviewImageCache(max_bytes=12 * 8 * 4 - 1)
        self.assertIsNot(cache.read(self.path), cache.read(self.path))


if __name__ == '__main__':
    unittest.main()
