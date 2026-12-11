"""One-step PixRestore-S in the existing ComfyUI runtime, with full-frame tiled output."""
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image
import torch
import torch.nn.functional as F
from safetensors.torch import load_file

import comfy.model_management as mm
import comfy.utils
import folder_paths
from comfy_api.latest import io

from .models.dinov2 import DinoVisionTransformer
from .pixrestore import LightningDiT_PixelDiffusion
from .tiled_vae import _make_tile_grid

TILE = 512
OVERLAP = 64
FEATURE_LAYERS = (1, 2, 4, 6, 8, 10)


@lru_cache(maxsize=1)
def load_models(directory):
    with torch.inference_mode(False):
        weights = load_file(str(directory / 'pixrestore-s.safetensors'))
        model = LightningDiT_PixelDiffusion(
            input_size=TILE, patch_size=8, in_channels=6, out_channels=3, hidden_size=384,
            depth=12, num_heads=6, mlp_ratio=4, z_dims=384, encdim_ratio=3, use_qknorm=True,
            use_swiglu=True, use_rope=True, use_rmsnorm=True, adain_single=True,
            num_fused_layers=len(FEATURE_LAYERS), pca_dim=768, use_bottleneck_patch_embed=True,
            use_dino_layer_router=True, dino_layer_router_mode='content', same_condition_layer_weights=False,
            gate_temperature=1.0, feature_norm='channel_rmsnorm', use_lq_degradation_token=True,
            register_local_gate_logit_scale='local_gate_logit_scale' in weights,
        )
        model.load_state_dict(weights, strict=True, assign=True)
        encoder = DinoVisionTransformer(embed_dim=384, depth=12, num_heads=6)
        encoder.load_state_dict(torch.load(directory / 'dinov2_vits14_pretrain.pth',
                                           map_location='cpu', weights_only=True), strict=True, assign=True)
    return model.eval().requires_grad_(False), encoder.eval().requires_grad_(False)


def restore_tile(model, encoder, tile, seed, device):
    image = torch.from_numpy(tile.copy()).to(device).permute(2, 0, 1)[None].float() / 127.5 - 1
    # Match the published S checkpoint's 448px, ImageNet-normalized DINO input.
    vision = F.interpolate((image + 1) / 2, size=(448, 448), mode='bicubic',
                           antialias=True, align_corners=False).clamp(0, 1)
    mean = image.new_tensor([.485, .456, .406])[None, :, None, None]
    std = image.new_tensor([.229, .224, .225])[None, :, None, None]
    tokens = encoder.prepare_tokens((vision - mean) / std)
    features = []
    for index, block in enumerate(encoder.blocks[:FEATURE_LAYERS[-1] + 1]):
        tokens = block(tokens)
        if index in FEATURE_LAYERS:
            features.append(tokens[:, 1:])
    # The released one-step flow at t=1, CFG=1 predicts the restored RGB pixels directly.
    rng = torch.Generator(device='cpu').manual_seed(seed)
    noise = torch.randn(image.shape, generator=rng).to(device)
    restored, _ = model(torch.cat((image, noise), dim=1), image.new_ones(1), z=features)
    pixels = restored[0].float().permute(1, 2, 0).add(1).mul(127.5).clamp(0, 255)
    if not torch.isfinite(pixels).all():
        raise ValueError('PixRestore-S produced non-finite pixel values')
    return pixels.cpu().numpy()


def restore_frame(model, encoder, image, width, height, seed, device, progress):
    rgb = Image.fromarray((image.detach().cpu().clamp(0, 1).numpy() * 255).round().astype(np.uint8))
    if rgb.size != (width, height):
        rgb = rgb.resize((width, height), Image.Resampling.BICUBIC)
    frame = np.asarray(rgb)
    if width < TILE or height < TILE:
        frame = np.pad(frame, ((0, max(0, TILE-height)), (0, max(0, TILE-width)), (0, 0)), mode='edge')
    h, w = frame.shape[:2]
    values = np.zeros((h, w, 3), np.float32)
    weights = np.zeros((h, w, 1), np.float32)
    index = np.arange(TILE)
    edge = np.minimum(np.minimum(index + 1, TILE - index) / OVERLAP, 1).astype(np.float32)
    mask = (edge[:, None] * edge[None, :])[:, :, None]
    for y in _make_tile_grid(h, TILE, OVERLAP):
        for x in _make_tile_grid(w, TILE, OVERLAP):
            mm.throw_exception_if_processing_interrupted()
            area = np.s_[y:y+TILE, x:x+TILE]
            values[area] += restore_tile(model, encoder, frame[area], seed, device) * mask
            weights[area] += mask
            seed += 1
            progress.update(1)
    values /= weights
    values /= 255
    return torch.from_numpy(values[:height, :width])


class PixRestoreS(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(node_id='PixRestoreS', display_name='PixRestore-S', category='image/upscaling',
                         inputs=[io.Image.Input('image'), io.Combo.Input('model', options=['PixRestore-S']),
                                 io.Int.Input('width', default=512, min=1, max=16384),
                                 io.Int.Input('height', default=512, min=1, max=16384),
                                 io.Int.Input('seed', default=42, min=0, max=2**63-1)],
                         outputs=[io.Image.Output()])

    @classmethod
    @torch.inference_mode()
    def execute(cls, image, model, width, height, seed):
        if width * height > 60_000_000:
            raise ValueError('PixRestore-S target exceeds 60 megapixels')
        network, encoder = load_models(Path(folder_paths.models_dir) / 'pixrestore')
        device = mm.get_torch_device()
        if device.type != 'cpu':
            mm.free_memory(1536 * 1024**2, device)
        tiles = len(_make_tile_grid(height, TILE, OVERLAP)) * len(_make_tile_grid(width, TILE, OVERLAP))
        progress = comfy.utils.ProgressBar(tiles * len(image))
        bf16 = device.type == 'cpu' or (device.type == 'cuda' and torch.cuda.is_bf16_supported())
        try:
            network.to(device)
            encoder.to(device)
            with torch.autocast(device.type, dtype=torch.bfloat16) if bf16 else nullcontext():
                frames = [restore_frame(network, encoder, frame, width, height, seed+i*tiles, device, progress)
                          for i, frame in enumerate(image)]
            return io.NodeOutput(torch.stack(frames))
        finally:
            network.cpu()
            encoder.cpu()
