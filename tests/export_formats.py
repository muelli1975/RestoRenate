"""Verify the portable photo encoders and exported metadata."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image, JpegImagePlugin

root = Path(sys.argv[1]).resolve()
internal = root / '_internal'
sys.path[:0] = [str(internal), str(root)]

from comparison import compose_comparison
from imaging import FORMATS, exiftool_executable, export_result_copy, normalize_output_format, open_photo, save_result


def quantization(image, quality):
    data = BytesIO()
    image.save(data, 'JPEG', quality=quality, subsampling=0)
    data.seek(0)
    with Image.open(data) as encoded:
        return encoded.quantization


assert list(FORMATS) == ['PNG', 'JPEG 90', 'JPEG 95', 'TIFF', 'AVIF', 'WebP Standard', 'WebP verlustfrei']
assert normalize_output_format('JPEG 95 · 4:4:4') == 'JPEG 95'

examples = {
    '1863-1866_Castiglione_Scherzo_di_Follia.jpg': (2548, 3804),
    '1880_Bernhardt_Sarah_im_Sarg.jpg': (1600, 2324),
    '1896_Gibran_Khalil_mit_Buch.jpg': (2847, 3898),
    '1898_Houdini_Harry.jpg': (1420, 1111),
    '1900_Elberfeld_Schwebebahn.jpg': (2197, 1397),
    '1906_Mata_Hari.jpg': (1200, 1800),
    '1907_Lasker-Schueler_Else.jpg': (1558, 2327),
    '1910_Lasker-Schueler_Else_Prinz_Jussuf.jpg': (1000, 1602),
    '1912_Heym_Georg.jpg': (377, 520),
    '1914_Lichtenstein_Alfred.jpg': (620, 900),
    '1914_Trakl_Georg.jpg': (933, 1310),
    '1915_Stramm_August.jpg': (977, 1389),
    '1917_Hasenclever_Walter.jpg': (1104, 1281),
    '1921_Hegesa_Grit.jpg': (1525, 2048),
    '1923-1924_Kafka_Franz.jpg': (1992, 2656),
    '1925-1938_Stilke_Karin_Filzkappe.jpg': (704, 1000),
    '1925-1938_Yva_Hochsommer_Abendkleid.jpg': (636, 1000),
    '1925-1938_Yva_Modell_Jantzen.jpg': (729, 1000),
    '1925-1938_Yva_Strandanzug.jpg': (784, 1000),
    '1925-1938_Yva_Wollmantel.jpg': (709, 1000),
    '1925-1938_Yva_Zartgraues_Complet.jpg': (709, 1000),
    '1925_Brody_Louis.png': (945, 1301),
    '1926_Yva_Selbstportraet.jpg': (944, 1287),
    '1927_Herrmann-Neisse_Max.jpg': (1458, 2000),
    '1932_Kahlo_Frida.jpg': (694, 1000),
    '1936-1945_Stilke_Karin_Federhut.jpg': (762, 1000),
    '1939_Clarksdale_Jitterbug.png': (1144, 710),
    '1945_Koeln_Warnschild.jpg': (2119, 1649),
    '1950_Schiphol_Modeschau.jpg': (2543, 3265),
    '1981_Den_Haag_Parkpop.jpg': (3676, 2427),
}
sample_folder = root / 'test'
assert {p.name for p in sample_folder.iterdir() if p.is_file()} == {*examples, 'CREDITS.md'}
assert not (root / 'examples').exists()
credits = (sample_folder / 'CREDITS.md').read_text(encoding='utf-8')
assert [line.strip('`') for line in credits.splitlines() if line.startswith('`')] == sorted(examples)
for filename, size in examples.items():
    with Image.open(sample_folder / filename) as example:
        assert example.format == Image.registered_extensions()[Path(filename).suffix], filename
        assert example.size == size, filename
    with open_photo(sample_folder / filename)[0] as photo:
        assert photo.mode == 'RGB' and photo.size == size, filename

with Image.new('RGB', (4, 3), 'red') as before, Image.new('RGB', (8, 6), 'blue') as after:
    for fraction, split in [(0, 0), (0.25, 2), (0.5, 4), (1, 8)]:
        with compose_comparison(before, after, fraction) as combined:
            assert combined.size == after.size
            for x in range(combined.width):
                expected = (255, 0, 0) if x < split else (0, 0, 255)
                pixel = combined.getpixel((x, 3))
                if 0 < split < combined.width and abs(x - split) <= 1:
                    if x == split:
                        assert min(pixel) >= 230
                    else:
                        assert 150 <= max(pixel) <= 170
                else:
                    assert pixel == expected

# At fitted size, even an upscaled export must retain the preview's three-column profile.
for size, canvas, fitted in (
    ((960, 640), (240, 240), (240, 160)),    # width limits a landscape
    ((640, 960), (240, 240), (160, 240)),    # height limits a portrait
    ((360, 240), (240, 160), (240, 160)),    # fractional scale
):
    with Image.new('RGB', size, 'gray') as flat:
        with compose_comparison(flat, flat, 0.5, preview_size=canvas) as combined:
            with combined.resize(fitted, Image.Resampling.BOX) as reduced:
                middle = reduced.width // 2
                values = [reduced.getpixel((middle + dx, 1))[0] for dx in range(-2, 3)]
                if size[0] % fitted[0] == 0:
                    assert values == [128, 80, 241, 80, 128], values
                else:
                    # BOX resampling can include one partly covered neighbouring pixel.
                    assert min(values[0], values[4]) >= 112, values
                    assert values[1] < 128 and values[3] < 128 and values[2] > 170, values

# Labels belong in the lower corners of their visible side and follow the UI language.
from language import configure_language
from PIL import ImageChops
with Image.new('RGB', (480, 320), 'gray') as flat:
    for position in (0, 0.5, 1):
        configure_language('de')
        with compose_comparison(flat, flat, position) as german:
            configure_language('en')
            with compose_comparison(flat, flat, position) as english:
                delta = ImageChops.difference(german, english)
                for box, visible in (((0, 260, 200, 320), position > 0),
                                     ((280, 260, 480, 320), position < 1)):
                    assert bool(delta.crop(box).getbbox()) == visible
                    assert bool(ImageChops.difference(german, flat).crop(box).getbbox()) == visible
                assert delta.crop((0, 0, 480, 250)).getbbox() is None

# Rotating an export keeps both corner labels identical at the same short edge.
for language in ('de', 'en'):
    configure_language(language)
    portrait_corners = []
    for width, height in ((1080, 1920), (1920, 1080), (1080, 1080)):
        with Image.new('RGB', (width, height), 'gray') as flat:
            with compose_comparison(flat, flat, 0.5) as combined:
                for index, left in enumerate((0, width - 260)):
                    with combined.crop((left, height - 120, left + 260, height)) as corner:
                        if width < height:
                            letters = corner.convert('L').point(lambda p: 255 if p >= 200 else 0)
                            bounds = letters.getbbox()
                            assert bounds and 30 <= bounds[3] - bounds[1] <= 40, (language, bounds)
                            portrait_corners.append(corner.tobytes())
                        else:
                            assert corner.tobytes() == portrait_corners[index], (language, width, height)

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
        # Distinct colour detail exercises chroma sampling and lossy compression.
        image.putdata([((x * 53) % 256, (y * 71) % 256, ((x + y) * 97) % 256)
                       for y in range(image.height) for x in range(image.width)])
        for choice, encoding, options in (
            ('AVIF', 'AVIF', dict(quality=60, subsampling='4:4:4', speed=6, codec='aom')),
            ('WebP Standard', 'WEBP', dict(quality=75, method=4)),
            ('WebP verlustfrei', 'WEBP', dict(lossless=True, method=6, exact=True)),
        ):
            with image.crop((2, 1, 37, 24)) as cropped:
                reference = BytesIO()
                cropped.save(reference, encoding, **options)
                reference.seek(0)
                output, _ = save_result(cropped, source, directory / 'out', choice, None, exiftool)
                with Image.open(output) as restored, Image.open(reference) as expected:
                    assert restored.format == encoding and restored.size == cropped.size, choice
                    assert restored.tobytes() == expected.tobytes(), choice
                    if choice == 'WebP verlustfrei':
                        assert restored.tobytes() == cropped.tobytes(), choice
                    assert restored.info.get('icc_profile'), choice
                values = subprocess.check_output(
                    [str(exiftool), '-s3', '-n', '-Make', '-IFD0:Orientation',
                     '-ExifImageWidth', '-ExifImageHeight', str(output)], text=True, timeout=30
                ).splitlines()
                assert values == ['RestoRenate Test Camera', '1', '35', '23'], (choice, values)
        comfy = {'prompt': '{}', 'workflow': '{"last_node_id": 1}'}
        output, _ = save_result(image, source, directory / 'out', 'PNG', None, exiftool, comfy_info=comfy)
        with Image.open(output) as restored:
            assert all(restored.info[key] == value for key, value in comfy.items())
            assert not restored.getexif()

    # Use dissimilar source and result sizes, pixels and metadata to catch a swapped input.
    with Image.new('RGB', (71, 23), (220, 37, 18)) as variant:
        result, _ = save_result(variant, source, directory, 'PNG', None, None, comfy_info=comfy)
    original_bytes, result_bytes = source.read_bytes(), result.read_bytes()
    for profile, (encoding, suffix) in FORMATS.items():
        dest = directory / ('chosen-' + profile + suffix)
        export_result_copy(source, result, dest, profile, exiftool, {'seed': 42})
        with Image.open(dest) as copy:
            assert copy.size == (71, 23) and copy.format == encoding, profile
            assert copy.getpixel((20, 10))[0] > 200, profile
            if encoding == 'PNG':
                assert all(copy.info.get(k) == v for k, v in comfy.items())
                assert not copy.getexif()
            else:
                tags = subprocess.check_output([str(exiftool), '-s3', '-Make', '-ExifImageWidth',
                                                '-ExifImageHeight', str(dest)], text=True).splitlines()
                assert tags == ['RestoRenate Test Camera', '71', '23'], (profile, tags)
    for protected in (source, result):
        try:
            export_result_copy(source, result, protected, 'PNG', None)
        except ValueError:
            pass
        else:
            raise AssertionError('Input or result would have been overwritten')
    assert source.read_bytes() == original_bytes and result.read_bytes() == result_bytes
    dest = directory / 'existing.png'
    dest.write_bytes(b'keep')
    try:
        export_result_copy(source, result, dest, 'PNG', None, cancelled=lambda: True)
    except InterruptedError:
        pass
    assert dest.read_bytes() == b'keep'

print('Photo export presets, EXIF, sRGB profiles and ComfyUI PNG metadata passed.')
