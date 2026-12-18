# RestoRenate · Third-party notices

RestoRenate’s application code is covered by the [MIT license](LICENSE). Each portable package has a copy of this index tailored to the files it contains, including its Python dependencies, tools and bundled model weights.

## Optional Windows prompt assistant

The assistant downloads its runtime and models on demand. The model menu uses [Qwen3.5-4B Q4_K_M](https://huggingface.co/lmstudio-community/Qwen3.5-4B-GGUF) and [Gemma 4 E4B QAT Q4_0](https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf). The Windows CPU and CUDA binaries come from [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171). Runtime notices from the downloaded archives are kept alongside the local executable.

## Source and media

| Component | Source | License or credits |
| --- | --- | --- |
| ComfyUI-GGUF | [city96](https://github.com/city96/ComfyUI-GGUF) | [Apache-2.0](vendor/ComfyUI-GGUF/LICENSE) |
| Qwen-Image Nunchaku loader | [ComfyUI-nunchaku](https://github.com/nunchux-ai/ComfyUI-nunchaku) | [Apache-2.0](vendor/RestoRenate-Nunchaku/LICENCE.txt) |
| Microsoft restoration backend | [Bringing Old Photos Back to Life](https://github.com/microsoft/Bringing-Old-Photos-Back-to-Life) and [Haoming02’s adaptation](https://github.com/Haoming02/BOP-B2L-Backend) | [MIT](vendor/FotoRestaurierung-Microsoft/backend/LICENSE) |
| VOSR adapter | [ComfyUI-VOSR2](https://github.com/ylchen333/ComfyUI-VOSR2), adapted for verified local downloads and progress reporting | [Apache-2.0](vendor/ComfyUI-VOSR2/LICENSE), [EVA](licenses/EVA-MIT.txt), [rotary-embedding-torch](licenses/rotary-embedding-torch-MIT.txt) |
| Lookup tables | [Authors and sources](assets/luts/CREDITS.md) | Individual licenses in the credits |
| Test photographs | [Photographers, collections and source images](examples/CREDITS.md) | Individual rights statements in the credits |

## Model sources

The [download manifest](download_manifest.json) and [per-method downloads](method_downloads.json) identify the exact files and upstream revisions. The portable index lists each distributed upscaler weight with its author, source and license. Copies of the license texts are in [licenses/](licenses/).

Optional model downloads have their own terms. In particular, [Fibo 2.0 Edit Turbo](https://huggingface.co/briaai/Fibo-2.0-edit-turbo) uses CC BY-NC 4.0. [FLUX 3 Image Klein](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) uses the [FLUX Kommunity License](licenses/FLUX-Kommunity-LICENSE.md) and its [model notice](licenses/FLUX-Kommunity-NOTICE.md). The optional dlib face landmark predictor was trained on iBUG 300-W. Its [upstream documentation](https://dlib.net/face_landmark_detection.py.html) describes the dataset’s non-commercial terms.

## Prompt presets

The restoration and colorization text presets draw on [Weird Wonderful AI Art’s Qwen examples](https://weirdwonderfulai.art/resources/ai-powered-photo-restoration-using-qwen-image-edit/) and [FLUX examples](https://weirdwonderfulai.art/resources/ai-powered-photo-restoration-using-flux-kontext-dev/), the [modl.run prompt cookbook](https://modl.run/guides/restore-old-photos/#prompt-cookbook) and the [ComfyUI community’s FLUX.2 klein repair prompt](https://www.reddit.com/r/comfyui/comments/1qe9ql3/repair_and_colorize_images_with_flux2_klein_4b/).
