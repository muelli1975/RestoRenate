"""Photo preparation, colour-managed output and metadata transfer."""
from __future__ import annotations

from collections import OrderedDict
from hashlib import sha256
import io
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageCms, ImageOps, PngImagePlugin

from portable_paths import CODE
from crop import Alignment
from language import translate
from export_metadata import compact, png_metadata

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.webp', '.bmp', '.avif'}
JPEG_QUALITIES = {'JPEG 90': 90, 'JPEG 95': 95}
FORMATS = {
    **dict.fromkeys(JPEG_QUALITIES, ('JPEG', '.jpg')),
    'PNG': ('PNG', '.png'),
    'TIFF': ('TIFF', '.tif'),
    'AVIF': ('AVIF', '.avif'),
    'WebP Standard': ('WEBP', '.webp'),
    'WebP verlustfrei': ('WEBP', '.webp'),
}
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
INVALIDATED_TAGS = (
    'IFD1:all', 'SubIFD:all', 'ThumbnailImage', 'PreviewImage', 'OtherImage',
    'JpgFromRaw', 'MakerNotes', 'Orientation', 'ImageWidth', 'ImageLength',
    'ImageHeight', 'ExifImageWidth', 'ExifImageHeight', 'ColorSpace',
    'StripOffsets', 'StripByteCounts', 'TileOffsets', 'TileByteCounts',
    'BitsPerSample', 'Compression', 'PhotometricInterpretation',
    'SamplesPerPixel', 'PlanarConfiguration', 'YCbCrSubSampling',
)


def normalize_output_format(value):
    if not isinstance(value, str):
        return None
    if value == 'JPEG 95 · 4:4:4':
        return 'JPEG 95'
    return value if value in FORMATS else None


def photo_size(path, *, rotation=0):
    """Read the dimensions in display orientation without decoding pixels."""
    with Image.open(path) as source:
        if source.format in ('AVIF', 'WEBP', 'GIF', 'PNG') and getattr(source, 'n_frames', 1) != 1:
            raise ValueError('Ein Einzelbild wählen. / Select a still image.')
        # Pillow already exposes the oriented dimensions for TIFF.
        swap = source.format != 'TIFF' and source.getexif().get(274) in (5, 6, 7, 8)
        return source.size[::-1] if swap != bool(rotation % 2) else source.size


def align_photo(image, alignment, box=None):
    """Sample the selected part of the correction in a single interpolation."""
    box = box or (0, 0, *image.size)
    if alignment == Alignment():
        return image.crop(box)
    a, b, c, d, e, f, g, h = alignment.coefficients(image.size)
    left, top, right, bottom = box
    z = 1 + g * left + h * top
    coeffs = tuple(v / z for v in (a, b, a*left + b*top + c,
                                     d, e, d*left + e*top + f, g, h))
    return image.transform((right-left, bottom-top), Image.Transform.PERSPECTIVE,
                           coeffs, Image.Resampling.BICUBIC)


def _to_srgb(image, profile, path):
    if image.mode.startswith('I;16'):
        # Pillow's ordinary RGB conversion clips 16-bit gray values at 255.
        image = Image.fromarray((np.asarray(image) >> 8).astype(np.uint8))
    if profile:
        try:
            embedded = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            space = embedded.profile.xcolor_space.strip()
            pixels = image
            if space == 'RGB' and image.mode not in ('RGB', 'CMYK', 'LAB'):
                pixels = image.convert('RGB')
            elif space == 'GRAY' and image.mode in ('1', 'LA'):
                pixels = image.convert('L')
            return ImageCms.profileToProfile(pixels, embedded, SRGB, outputMode='RGB')
        except (OSError, ValueError, TypeError, ImageCms.PyCMSError) as exc:
            logging.getLogger(__name__).warning(
                'Opening %s without its embedded ICC profile: %s', path, exc,
            )
    return image.convert('RGB')


def open_photo(path, *, crop=None, rotation=0):
    """Return upright, sRGB pixels and optional original resolution metadata."""
    with Image.open(path) as source:
        if source.format in ('AVIF', 'WEBP', 'GIF', 'PNG') and getattr(source, 'n_frames', 1) != 1:
            raise ValueError('Ein Einzelbild wählen. / Select a still image.')
        upright = ImageOps.exif_transpose(source)
        if rotation:
            with upright:
                upright = upright.transpose({
                    1: Image.Transpose.ROTATE_270,
                    2: Image.Transpose.ROTATE_180,
                    3: Image.Transpose.ROTATE_90,
                }[rotation])
        if crop is not None:
            if upright.size != crop.original_size:
                raise ValueError(translate('Die Bildgröße hat sich geändert. Bitte den Beschnitt neu wählen.'))
            if crop.alignment == Alignment():
                with upright:
                    upright = upright.crop(crop.box)
        dpi = source.info.get('dpi')
        if dpi and rotation % 2:
            dpi = dpi[::-1]
        profile = source.info.get('icc_profile')
        alpha = (upright.convert('RGBA').getchannel('A')
                 if upright.mode in ('RGBA', 'LA', 'PA', 'RGBa', 'La')
                 or 'transparency' in upright.info else None)
        rgb = _to_srgb(upright, profile, path)
        if alpha is not None:
            rgb = Image.composite(rgb, Image.new('RGB', rgb.size, 'white'), alpha)
        if crop is not None and crop.alignment != Alignment():
            with rgb:
                rgb = align_photo(rgb, crop.alignment, crop.box)
        rgb.info.clear()
        return rgb, dpi


class PreviewImageCache:
    """Share decoded preview pixels between Tk views within the current selection."""

    def __init__(self, max_bytes=256 * 1024**2):
        self.max_bytes = max_bytes
        self.entries = OrderedDict()

    def clear(self):
        self.entries.clear()

    def read(self, path, *, crop=None, rotation=0):
        path = Path(path)
        key = (path, crop, rotation)
        with path.open('rb') as stream:
            stat = os.fstat(stream.fileno())
            stamp = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            cached = self.entries.pop(key, None)
            if cached is not None and cached[0] == stamp:
                self.entries[key] = cached
                return cached[1]
            image, _ = open_photo(stream, crop=crop, rotation=rotation)
        # Pillow stores decoded RGB pixels in four-byte slots.
        size = image.width * image.height * 4
        if size <= self.max_bytes:
            self.entries[key] = (stamp, image, size)
            used = sum(entry[2] for entry in self.entries.values())
            while used > self.max_bytes or len(self.entries) > 4:
                _, (_, _, evicted_size) = self.entries.popitem(last=False)
                used -= evicted_size
        return image


def prepare(image, size, *, alignment=16, canvas=None):
    """Resize and center the photo on the working canvas, retaining its crop."""
    width, height = size
    if image.size != size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    if canvas is None:
        pad_w, pad_h = (-width) % alignment, (-height) % alignment
    else:
        pad_w, pad_h = canvas[0] - width, canvas[1] - height
    x, y = pad_w // 2, pad_h // 2
    if pad_w or pad_h:
        padded = np.pad(np.asarray(image), ((y, pad_h - y), (x, pad_w - x), (0, 0)), mode='edge')
        image = Image.fromarray(padded)
    return image, (x, y, width, height)


def exiftool_executable(root):
    executable = 'exiftool.exe' if os.name == 'nt' else 'exiftool'
    path = root / 'tools/exiftool' / executable
    if path.is_file():
        return path
    raise FileNotFoundError(translate('ExifTool fehlt. Bitte die portable ZIP vollständig entpacken.'))


def copy_metadata(exiftool, source, destination, size, settings=None):
    # UTF-8 arguments via stdin support Windows paths outside the system code page.
    # Geometry and the sRGB profile belong to the processed pixels.
    width, height = size
    args = ['-overwrite_original', '-TagsFromFile', str(source.resolve())]
    args.append('-EXIF:all')
    config = ['-config', str(CODE / 'exiftool_restorenate.config')] if settings else []
    args.extend((
        *('--' + tag for tag in INVALIDATED_TAGS),
        '-IFD0:Orientation#=1', '-ExifIFD:ColorSpace#=1',
        f'-ExifIFD:ExifImageWidth={width}', f'-ExifIFD:ExifImageHeight={height}',
    ))
    if config:
        args.append('-XMP-restorenate:Settings=' + compact(settings))
    args.append(str(destination.resolve()))
    if any('\n' in arg or '\r' in arg for arg in args):
        raise ValueError(translate('Dateipfade mit Zeilenumbrüchen werden von ExifTool nicht unterstützt.'))
    result = subprocess.run(
        [str(exiftool), *config, '-charset', 'filename=UTF8', '-api', 'WindowsLongPath=1', '-@', '-'],
        input=('\n'.join(args) + '\n').encode('utf-8'),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    details = result.stderr.decode('utf-8', 'replace').strip()
    if result.returncode:
        raise RuntimeError(translate(
                               'Metadaten konnten nicht übernommen werden: {0}',
                               details or result.returncode,
                           ))
    return '\n'.join(line for line in details.splitlines()
                     if not line.startswith('Warning: No writable tags set from '))


RESULT_STEM_BYTES = 180  # Reserve space for the number, model labels and file extension.
LEGACY_RESULT_STEM_BYTES = 200


def numbered_stem(stem, max_bytes=RESULT_STEM_BYTES):
    encoded = stem.encode('utf-8')
    digest = sha256(stem.casefold().encode('utf-8')).hexdigest()
    if len(encoded) > max_bytes:
        stem = encoded[:max_bytes - 12].decode('utf-8', errors='ignore') + '-' + digest[:10]
    return stem, digest


def result_pattern(source_stem):
    stems = dict.fromkeys(numbered_stem(source_stem, limit)[0].casefold()
                         for limit in (RESULT_STEM_BYTES, LEGACY_RESULT_STEM_BYTES))
    prefixes = '|'.join(re.escape(name) for name in stems)
    return re.compile(rf'(?:{prefixes})_([0-9]{{2,}})((?:_[a-z0-9.-]+)*)')


def result_labels(source, result):
    match = result_pattern(source.stem).fullmatch(result.stem.casefold())
    if match is None or not match[2]:
        return ()
    labels = result.stem[-len(match[2]):]
    return tuple(labels[1:].split('_'))


def commit_result(temp, folder, source_stem, labels):
    stem, digest = numbered_stem(source_stem)
    extensions = {suffix for _, suffix in FORMATS.values()}
    pattern = result_pattern(source_stem)

    def last_number():
        return max((int(match[1]) for path in folder.iterdir()
                    if path.suffix.lower() in extensions
                    and (match := pattern.fullmatch(path.stem.casefold()))
                    and path.is_file()), default=0)

    number = last_number() + 1
    for _ in range(100_000):
        # The reservation is shared by all models and formats for this image stem.
        reservation = folder / f'.fotorestaurierung-{digest[:20]}-{number}.lock'
        try:
            reservation.mkdir()
        except FileExistsError:
            number += 1
            continue
        try:
            # Another exporter may have committed the number before we acquired it.
            current = last_number()
            if current >= number:
                number = current + 1
                continue
            name = '_'.join((stem, f'{number:02d}', *labels))
            output = folder / (name + temp.suffix)
            if os.name == 'nt':
                temp.rename(output)
            else:
                os.link(temp, output)
            return output
        except FileExistsError:
            number += 1
        finally:
            reservation.rmdir()
    raise FileExistsError(translate('Für dieses Bild ist keine freie Dateinummer verfügbar.'))


def save_result(image, source, folder, output_format, dpi, exiftool,
                *, settings=None, graph=None, definitions=None, labels=(), comfy_info=None, destination=None, cancelled=None):
    output_format = normalize_output_format(output_format)
    encoding, suffix = FORMATS[output_format]
    if encoding == 'PNG':
        png_info = PngImagePlugin.PngInfo()
        info = png_metadata(settings or {}, graph, definitions or {}, source.name) if comfy_info is None else comfy_info
        for key in ('prompt', 'workflow'):
            if isinstance(info.get(key), str):
                png_info.add_text(key, info[key])
        # Pillow otherwise reuses a source profile or transparency from image.info.
        options = {'pnginfo': png_info, 'icc_profile': None, 'transparency': None}
    else:
        options = {'icc_profile': SRGB.tobytes()}
        if encoding == 'JPEG':
            options.update(quality=JPEG_QUALITIES[output_format], subsampling=0)
        elif encoding == 'TIFF':
            options['compression'] = 'tiff_lzw'
        elif encoding == 'AVIF':
            options.update(quality=60, subsampling='4:4:4', speed=6, codec='aom')
        elif output_format == 'WebP Standard':
            options.update(quality=75, method=4, alpha_quality=100)
        elif output_format == 'WebP verlustfrei':
            options.update(lossless=True, method=6, exact=True)
        if dpi and all(math.isfinite(v) and v > 0 for v in dpi):
            options['dpi'] = dpi
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.fotorestaurierung-', dir=folder) as scratch:
        temp = Path(scratch) / ('Ausgabe' + suffix)
        image.save(temp, encoding, **options)
        warnings = '' if encoding == 'PNG' else copy_metadata(exiftool, source, temp, image.size, settings)
        if destination is None:
            return commit_result(temp, folder, source.stem, labels), warnings
        if cancelled and cancelled():
            raise InterruptedError(translate('Bearbeitung abgebrochen.'))
        temp.replace(destination)
        return destination, warnings


def export_result_copy(source, result, destination, profile, exiftool, settings=None, cancelled=None):
    """Export the saved result pixels with the input photograph's metadata."""
    for protected in (source, result):
        if (destination.resolve() == protected.resolve() or
                (destination.exists() and protected.exists() and destination.samefile(protected))):
            raise ValueError(translate('Für die Kopie einen anderen Dateinamen wählen.'))
    with Image.open(result) as image:
        comfy_info = {key: image.info[key] for key in ('prompt', 'workflow') if key in image.info}
        dpi = image.info.get('dpi')
        if not dpi and profile != 'PNG':
            with Image.open(source) as original:
                dpi = original.info.get('dpi')
        # Saved RestoRenate variants already contain upright sRGB pixels.
        with image.convert('RGB') as pixels:
            pixels.info.clear()
            return save_result(pixels, source, destination.parent, profile, dpi, exiftool,
                               settings=settings, comfy_info=comfy_info, destination=destination,
                               cancelled=cancelled)


def collect(source):
    if source.is_file() and source.suffix.lower() in EXTENSIONS:
        return [source]
    if source.is_dir():
        return sorted(
            (path for path in source.iterdir() if path.is_file() and path.suffix.lower() in EXTENSIONS),
            key=lambda path: (path.name.casefold(), path.name),
        )
    raise ValueError(translate('Bitte ein unterstütztes Bild oder einen Eingabeordner wählen.'))
