"""Write the notices for the components present in a portable distribution."""
from pathlib import Path
import re
import sys

FILENAME = 'licenses/THIRD_PARTY_NOTICES.md'
ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = 'models/upscale_models/'
# Each attribution is tied to the weight distributed by upstream.
MODELS = {
    '002_lightweightSR_DIV2K_s64w8_SwinIR-S_x4.pth': ('Jingyun Liang et al.', 'Apache-2.0', 'https://github.com/JingyunLiang/SwinIR'),
    '4x_NickelbackFS_72000_G.pth': ('BlackScout', 'GPL-3.0-only', 'https://openmodeldb.info/models/4x-NickelbackFS'),
    '4x_NMKD-Superscale-SP_178000_G.pth': ('Nmkd', 'WTFPL', 'https://openmodeldb.info/models/4x-NMKD-Superscale'),
    '8x_NMKD-Superscale_150000_G.pth': ('Nmkd', 'WTFPL per third-party archive; author confirmation pending', 'https://huggingface.co/wyrde/upscales/blob/main/wtfpl/Nmkd/8x_NMKD-Superscale_150000_G.pth'),
    'RealESRGAN_x4.pth': ('AI Forever', 'BSD-3-Clause (project)', 'https://github.com/ai-forever/Real-ESRGAN'),
    '4x-AnimeSharp.safetensors': ('Kim2091', 'CC BY-NC-SA 4.0', 'https://huggingface.co/Kim2091/AnimeSharp'),
    '4x-ClearRealityV1.safetensors': ('Kim2091', 'Apache-2.0', 'https://huggingface.co/Kim2091/ClearRealityV1'),
    '4x-UltraSharp.safetensors': ('Kim2091', 'CC BY-NC-SA 4.0', 'https://huggingface.co/Kim2091/UltraSharp'),
    '4x-UltraSharpV2.safetensors': ('Kim2091', 'CC BY-NC-SA 4.0', 'https://huggingface.co/Kim2091/UltraSharpV2'),
    '4x-UltraSharpV2_Lite.safetensors': ('Kim2091', 'CC BY-NC-SA 4.0', 'https://huggingface.co/Kim2091/UltraSharpV2'),
    '4x_foolhardy_Remacri.pth': ('foolhardy', 'CC BY-NC-SA 4.0', 'https://openmodeldb.info/models/4x-Remacri'),
    '4x_NMKD-Siax_200k.pth': ('Nmkd', 'WTFPL', 'https://openmodeldb.info/models/4x-NMKD-Siax-CX'),
    '4xPurePhoto-Span.pth': ('Starinspace', 'CC BY-SA 4.0', 'https://github.com/starinspace/StarinspaceUpscale'),
}
for model in ('4xFaceUpDAT', '4xNomos2_hq_mosr', '4xNomos8kDAT', '4xNomosUni_span_multijpg', '4xRealWebPhoto_v4_dat2'):
    MODELS[model + '.safetensors'] = ('Philip Hofmann (Helaman / Phips)', 'CC BY 4.0', 'https://huggingface.co/Phips/' + model)
for model in ('RealESRGAN_x2plus.pth', 'RealESRGAN_x4plus.safetensors', 'RealESRGAN_x4plus_anime_6B.pth'):
    MODELS[model] = ('Xintao Wang et al.', 'BSD-3-Clause', 'https://github.com/xinntao/Real-ESRGAN')


def render(files):
    files = set(files)
    lines = ['# RestoRenate · Third-party notices', '', '## Runtime and tools', '']
    def entry(path, description):
        if path in files:
            lines.append(f'- {description} · [{path}](../{path})')
    entry('runtime/python/LICENSE.txt', 'CPython · Python Software Foundation')
    entry('runtime/python/lib/python3.12/LICENSE.txt', 'CPython · Python Software Foundation · Python Build Standalone')
    entry('runtime/python/tcl/tk8.6/license.terms', 'Tk · Tcl/Tk contributors')
    entry('licenses/PyInstaller-COPYING.txt', 'PyInstaller · Windows application bootloader')
    entry('tools/7zip-LICENSE.txt', '7-Zip (7zr) · Igor Pavlov')
    entry('tools/7zip-SOURCE.txt', '7-Zip source information')
    entry('tools/exiftool/LICENSE.txt', 'ExifTool · Phil Harvey')
    entry('tools/exiftool/exiftool_files/Licenses_Strawberry_Perl.zip', 'Strawberry Perl · Windows ExifTool runtime')
    entry('tools/exiftool/README', 'ExifTool · Phil Harvey · distribution and licensing information')
    lines.extend(['', '### Python packages', ''])
    for p in sorted(files):
        m = re.fullmatch(r'(runtime/python/(?:Lib|lib/python[\d.]+)/site-packages/([^/]+)\.dist-info)/METADATA', p)
        if m:
            dist, version = m[2].rsplit('-', 1)
            lines.append(f'- [{dist.replace("_", "-")} {version}]({m[1]}/)')

    lines.extend(['', '## Included adapters and media', ''])
    entry('vendor/ComfyUI/LICENSE', '[ComfyUI](https://github.com/Comfy-Org/ComfyUI) · GPL-3.0')
    entry('vendor/ComfyUI-GGUF/LICENSE', '[ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF) · Apache-2.0')
    entry('vendor/RestoRenate-Nunchaku/LICENCE.txt', '[ComfyUI-nunchaku](https://github.com/nunchux-ai/ComfyUI-nunchaku) · Qwen loader and supporting modules · Apache-2.0')
    entry('vendor/FotoRestaurierung-Microsoft/backend/LICENSE', '[Bringing Old Photos Back to Life](https://github.com/microsoft/Bringing-Old-Photos-Back-to-Life) · Microsoft and the [Haoming02 adaptation](https://github.com/Haoming02/BOP-B2L-Backend) · MIT')
    entry('vendor/ComfyUI-VOSR2/LICENSE', '[ComfyUI-VOSR2](https://github.com/ylchen333/ComfyUI-VOSR2) · ylchen333 · loader and inference code adapted for verified local downloads and progress reporting. Includes Qwen/Wan VAE and DINOv2 code · Apache-2.0')
    entry('licenses/EVA-MIT.txt', 'EVA-02 rotary embeddings · BAAI · MIT')
    entry('licenses/rotary-embedding-torch-MIT.txt', 'rotary-embedding-torch · Phil Wang · MIT')
    entry('assets/luts/CREDITS.md', 'Lookup tables · authors, sources and licenses')
    entry('test/CREDITS.md', 'Test photographs · photographers, sources and rights')
    entry('examples/CREDITS.md', 'Example photographs · photographers, sources and rights')
    if 'assets/dismiss-circle.png' in files:
        lines.extend(['', (ROOT / 'scripts/notices/fluent-icon.md').read_text(encoding='utf-8').strip()])

    weights = sorted(p.removeprefix(MODEL_DIR) for p in files if p.startswith(MODEL_DIR) and p != MODEL_DIR)
    if weights:
        lines.extend(['', '## Included upscaler weights', '', 'Original weights in `models/upscale_models/`. License texts are in [licenses/](licenses/).', '',
                      '| Weight | Author and source | License |', '| --- | --- | --- |'])
        for name in weights:
            author, license_name, url = MODELS[name]
            lines.append(f'| `{name}` | [{author}]({url}) | {license_name} |')

    lines.extend(['', '## Prompt presets', '', 'Sources for the restoration and colorization text presets:', '',
                  '- Weird Wonderful AI Art · [Qwen Image Edit](https://weirdwonderfulai.art/resources/ai-powered-photo-restoration-using-qwen-image-edit/) and [FLUX Kontext](https://weirdwonderfulai.art/resources/ai-powered-photo-restoration-using-flux-kontext-dev/)',
                  '- [modl.run · short colorization prompt](https://modl.run/guides/restore-old-photos/#prompt-cookbook)',
                  '- [ComfyUI community · repair and colorization with FLUX.2 klein](https://www.reddit.com/r/comfyui/comments/1qe9ql3/repair_and_colorize_images_with_flux2_klein_4b/)',
                  '', '## Optional downloads', ''])
    entry('_internal/download_manifest.json', 'Download sources for this version')
    entry('_internal/method_downloads.json', 'Additional download sources by method')
    lines.append('- [Fibo 2.0 Edit Turbo](https://huggingface.co/briaai/Fibo-2.0-edit-turbo) · Bria AI · CC BY-NC 4.0')
    lines.append('- The optional dlib face landmark predictor uses the iBUG 300-W dataset. See the [upstream non-commercial use notice](https://dlib.net/face_landmark_detection.py.html).')
    entry('licenses/FLUX-Kommunity-NOTICE.md', 'FLUX 3 Image Klein · Black Forest Labs · model notice')
    entry('licenses/FLUX-Kommunity-LICENSE.md', 'FLUX 3 Image Klein · terms for the optional model')
    return '\n'.join(lines) + '\n'


def write_package(root):
    files = (p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())
    (root / 'THIRD_PARTY_NOTICES.md').unlink(missing_ok=True)
    (root / FILENAME).write_text(render(files), encoding='utf-8')
    (root / 'THIRD_PARTY.txt').unlink(missing_ok=True)


if __name__ == '__main__':
    write_package(Path(sys.argv[1]))
