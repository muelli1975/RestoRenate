"""Luminance-preserving Lab conversion for the 256² Mini Photo Colorizer v3 ONNX export."""
import numpy as np
from PIL import Image

# CIE Lab with the sRGB D65 white point, matching the model's training space.
_LEVELS = np.arange(256, dtype=np.float32) / 255
_LINEAR = np.where(_LEVELS <= .04045, _LEVELS / 12.92, ((_LEVELS + .055) / 1.055) ** 2.4)


def lightness(image):
    rgb = np.asarray(image)
    y = .212671 * _LINEAR[rgb[:, :, 0]] + .715160 * _LINEAR[rgb[:, :, 1]] + .072169 * _LINEAR[rgb[:, :, 2]]
    return np.where(y > .008856, 116 * np.cbrt(y) - 16, 903.3 * y)


def colorize(image, session, input_name):
    # Work in bands at scan resolution to avoid allocating several full-size RGB float arrays.
    width, height = image.size
    light = Image.new('F', image.size)
    for top in range(0, height, 128):
        band = image.crop((0, top, width, min(height, top + 128)))
        light.paste(Image.fromarray(lightness(band)), (0, top))
    sample = np.asarray(light.resize((256, 256), Image.Resampling.BILINEAR))
    ab = session.run(['ab'], {input_name: (sample / 50 - 1)[None, None]})[0][0]
    if not np.isfinite(ab).all():
        raise ValueError('Mini Photo Colorizer returned non-finite chroma')
    a, b = [Image.fromarray(channel).resize(image.size, Image.Resampling.BILINEAR) for channel in ab]
    result = Image.new('RGB', image.size)
    for top in range(0, height, 128):
        box = (0, top, width, min(height, top + 128))
        fy = (np.asarray(light.crop(box)) + 16) / 116
        lab = np.stack((fy + np.asarray(a.crop(box)) / 500, fy,
                        np.maximum(fy - np.asarray(b.crop(box)) / 200, 0)), axis=-1)
        xyz = np.where(lab > .2068966, lab ** 3, (lab - 16 / 116) / 7.787)
        xyz *= np.array([.95047, 1, 1.08883], dtype=np.float32)
        rgb = xyz @ np.array([[3.24048, -.96925, .05565], [-1.53715, 1.87599, -.20404],
                              [-.49854, .04156, 1.05731]], dtype=np.float32)
        rgb = np.clip(rgb, 0, 1)
        srgb = np.where(rgb <= .0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - .055)
        result.paste(Image.fromarray(np.rint(srgb * 255).astype(np.uint8)), (0, top))
    return result
