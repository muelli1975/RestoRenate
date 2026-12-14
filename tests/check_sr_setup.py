"""Exercise the optional packages in the freshly extracted Windows app, without a GPU."""
from pathlib import Path
import sys
import tempfile

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / '_internal'))
from methods import KANDINSKY, MICROSOFT, SEEDVR2, SEEDVR7, UPSCALING
from portable_setup import NVIDIA, SR_NODE, Setup

legacy = Setup(root, method=UPSCALING, upscaler=SEEDVR2, compute=NVIDIA)
large = Setup(root, method=UPSCALING, upscaler=SEEDVR7, compute=NVIDIA)
assert len(large.models) == 2 and len(legacy.models) == 2
assert large.models[1] == legacy.models[1]
assert large.models[0]['path'].endswith('seedvr2_7b_int8_convrot.safetensors')
setup = Setup(root, method=MICROSOFT, upscaler=KANDINSKY, compute=NVIDIA)
assert not set(s['path'] for s in setup.microsoft_wheels).intersection(setup.sr_wheels)
with tempfile.TemporaryDirectory() as folder:
    comfy = Path(folder)
    for spec in setup.models:
        if spec['path'] in setup.sr_wheels:
            setup.download(spec)
            assert setup.valid(spec)
    setup.setup_sr(comfy)
    assert setup.sr_ready(comfy)
    for module in ('kandinsky_image_sr', 'diffusers', 'accelerate', 'gguf', 'importlib_metadata', 'zipp'):
        assert (root / 'work' / SR_NODE / module / '__init__.py').is_file(), module
    print('SeedVR2 shared VAE and isolated Kandinsky packages verified on Windows.')
