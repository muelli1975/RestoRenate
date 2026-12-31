# RestoRenate 1.7

Open **Prompt assistant …** above the right side of the prompt field for an image-editing method. Describe the change, choose **Send**, review the English draft and choose **Apply prompt**. Follow-up requests revise the draft. Image processing starts with the usual Start button. Qwen3.5-4B is the default, with Gemma 4 E4B and a local GGUF file available in the Language model menu (“Open GGUF file …”). The Device selector uses its own setting for CPU or, on a compatible Windows NVIDIA system, NVIDIA (CUDA). The assistant uses text only. Models download on first use. Windows also downloads the selected llama.cpp runtime. Linux and macOS include the CPU runtime. You can draft and apply the next prompt while an image job is running. A CPU language model can run alongside image processing. When both use the same NVIDIA GPU, the next computation waits for it to become available. Under **Download models …**, Qwen and Gemma can be downloaded individually or together. The download size counts the shared runtime for the selected assistant device once.

**1.6** · Resize only calculates the target for each image after cropping and rotation. Smaller images are enlarged with the selected upscaler, larger images are reduced with Lanczos, and images at the target size are saved directly.

The generative upscalers include SeedVR2 7B INT8 and Kandinsky ImageSR 2.0 Q8. SeedVR2 7B shares the 3B VAE. Kandinsky requires an NVIDIA GPU with native BF16 support and uses creativity 4. Both models download on demand and may change details. Compare faces and text in historical photos with the original.

Portable edition

## Start and update

Extract the entire ZIP to a short, writable path such as D:\RestoRenate and
open RestoRenate.exe. To update, close RestoRenate and extract the new package in full into a fresh folder.
To keep your setup, copy settings.json, existing models and any processing runtimes you already installed. Personal settings are in settings.json.

Custom processing presets are individual JSON files in `presets/` and saved prompts are text files in `prompts/`. Copy a file to the matching folder and restart RestoRenate to use it.

Linux: Extract the archive and run ./Start.sh in a graphical desktop session.
macOS 15+: Extract the ZIP and open RestoRenate.app from its folder.
Gatekeeper may display an alert when opening the ad hoc signed app for the first time.
See [Apple Support](https://support.apple.com/en-us/102445) for details.
Python, Tk and ExifTool are included. ExifTool uses the system Perl.

Open an image or folder and choose a method. Input formats
include JPEG, PNG, TIFF, WebP, BMP and AVIF. “Crop …” opens a frame with a
rule-of-thirds grid. Drag inside the frame to move it or drag a handle to
resize it. “Original” is the default for new images and after “Reset”.
The crop keeps the input image’s aspect ratio when resized or when the edges are fitted automatically.
You can also select “Free,” a fixed ratio or “Custom …” for a ratio such as 7:5. Each image in a folder can be selected and cropped individually. “Apply”
shows the selected image in the main view. Use “Horizon” and “Perspective”
to align the image to a 9 × 9 grid. You can enter either value directly. Shift + mouse wheel over the track or handle adjusts the slider by one step.
Double-click an image editing slider to reset it to its default (Horizon 0°, Perspective 0). With focus in the crop preview, the arrow keys move the crop by one pixel. Hold Ctrl to move it by five pixels.
Shift + ← / → rotates the image 0.1° counterclockwise / clockwise. Shift + ↑ / ↓ widens the
top / bottom edge. Enter applies the cut, Esc discards it and F1 opens Controls.
“Fit within image” trims the selection to valid image pixels.
The before side of the result comparison shows the straightened crop. “Rotate” turns the input shown there
90° left or right or 180°. An existing crop rotates with it. Rotation takes
place before cropping and processing. The original file is preserved. The
app initially uses the system display language. The interface language can
be switched in place while keeping the comparison view, zoom and slider position.

“Second image” below the input is available for Fibo 2.0 Edit Turbo, FLUX.2
[klein] 4B, FLUX 3 Image Klein, Qwen Image Edit 2509 and 2511 including Nunchaku,
and FireRed Image Edit 1.1. “Image …” loads the second image into the preview. It can be cropped
and rotated independently, replaced or removed. For a folder, it applies to all
inputs. The prompt can describe which content to transfer from image 2 into
image 1. In Fibo prompts, use the placeholders `<image_1>` and `<image_2>`.

## Prompts and presets

In the Presets menu, “Reset all settings …” restores application defaults, including settings for every model and compute device. After confirmation the window reopens with the initial settings. Custom presets, saved prompts, images and installed models are kept.

The full prompt name appears on its own line below the Prompt menu, just above the text field. Long names wrap onto additional lines.
The menu contains built-in and saved prompts and the categories under “Prompt snippets”. Choosing a snippet appends an English sentence. Right-click
the field for text editing commands. “Save prompt …” adds the current text
to the shared prompt list. “General-purpose restoration” is the default for
new settings. The current prompt carries over when switching
between methods with text input. “Restore and colorize 1” and “Restore and colorize
2” come from the Weird Wonderful AI Art example workflows. A model name in a
prompt label indicates the recommended method for that prompt.

Use “Presets” to save the method, prompt, variants and applicable output
and model settings. Loading a preset keeps the selected input and output
folder. The GPU startup settings and the GPU “Default” preset use Fibo 2.0 Edit Turbo,
“General-purpose restoration” and 4× ClearRealityV1. “Detail reconstruction”
is available in the same menu in GPU mode and uses VOSR 2.0 with the
same processing settings. Saved settings take precedence at startup.

Start processes and saves the result. For prompt-based methods, type a number
from 1 to 100 in “Variants per image” or use the arrows. The count applies to
each image in a folder. The seed field starts blank and the app uses random
seeds. A fixed seed for the current session can be entered, copied from the last result with “Use last seed,”
or read from a PNG's ComfyUI metadata with “Import from PNG …”. For multiple
variants, the fixed seed is incremented by one per variant for each image.
The prompt for the next job can be edited while
the current job runs.
“Cancel” ends the current job. “Stop after image” or “Stop after variant”
lets the current result finish. This option is available while another image or variant
remains. A completion sound plays after a successful job.

## Methods and hardware

- Fibo 2.0 Edit Turbo uses four steps and a working canvas around one
  megapixel. The model and text encoder add a 13.3 GB download. It shares the
  image decoder with FLUX.2. The Fibo weights are licensed under CC BY-NC 4.0.
- FLUX.2 [klein] 4B uses four steps and resizes the image proportionally to
  about one megapixel. The weights are licensed under Apache 2.0.
- Qwen Image Edit 2509 · Nunchaku INT4 resizes proportionally to about one
  megapixel. It uses R32 with four integrated Lightning steps and CPU
  offloading. It requires a NVIDIA RTX 30 or 40 series GPU with a CUDA 13
  compatible driver. The method is shown on compatible NVIDIA hardware.
- Qwen Image Edit 2509 and 2511 offer base and four-step Lightning
  variants. CPU mode offers the Lightning variants. The base variants use
  20 steps for 2509 and 40 steps for 2511, both at CFG 4.
  These variants share one Q4_K_M file per model. Each Lightning LoRA
  adds about 850 MB.
- FireRed Image Edit 1.1 offers a base variant with 40 steps at CFG 4
  and eight-step Lightning. Both require a GPU and share the same Q4_K_M file.
  The Lightning LoRA adds about 850 MB. FireRed and the Qwen methods share
  the text encoder and VAE. The GGUF methods use a working canvas around
  one megapixel. RestoRenate removes any added padding after processing.
  The weights are licensed under Apache 2.0.
- Microsoft · Bringing Old Photos Back to Life restores images at up to
  2048 px on the long edge and produces one result per image. Scratch repair
  and face enhancement are separate options. Face enhancement downloads
  additional files and uses iBUG 300-W facial landmarks (non-commercial).
- DDColor ModelScope, Paper, Artistic and Tiny, along with DeOldify Stable and Artistic,
  colorize on the CPU. They combine estimated colors with the original luminance.
  ONNX Runtime selects the number of CPU threads.
  “No resizing” is the default.

Use “Compute” to choose NVIDIA, CPU or AMD (ROCm). The change takes effect
after restarting. The app remembers the method and scaling settings separately
for CPU and GPU. The CPU default is Microsoft · Bringing Old Photos Back to Life
with “No resizing”. If NVIDIA fails to start, the app offers to continue the
same job on the CPU for this session when the method supports it.
Fibo 2.0 Edit Turbo, FLUX.2 [klein] 4B and the two Qwen Lightning
variants are the four-step edit models available in CPU mode. They can take
a long time and use substantial RAM. AI upscaling also takes processing time. Suitability for 8 GB of
VRAM depends on the model, the image and available GPU and system memory.

AMD (ROCm) is experimental. RestoRenate uses the official ComfyUI v0.45.0
AMD portable package with ROCm 7.2 and checks a GPU operation during setup.
It requires Windows 11, a supported Radeon GPU and a compatible driver.
The GPU check verifies the runtime. Model compatibility also depends on
the card and the operations used. See AMD’s compatibility list at
https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/windows/windows_compatibility.html

## Output and preview

“Use a subfolder inside the input folder” is enabled by default. The
destination is output next to the selected image or inside the selected
input folder. Selecting a new input updates the destination.
“Browse …” switches to a custom folder. Results go directly there.
The custom path and output mode are saved separately.

“Output size” shows the calculated dimensions for the current image.
The 1080, 1440, 2160 and 4320 px options set image height (7680 × 4320 px at 16:9 for the 4320 px option). “Long edge” and “Short
edge” use the entered side length. RestoRenate preserves the aspect ratio.
“No resizing” exports at the working size. “Resize only” starts with the
input image. AI upscaling applies when enlarging the image. Real-ESRGAN 2×/4× Plus
selects its 2× or 4× model. Lanczos resizes to the exact output dimensions.
The GPU restoration default is Fibo 2.0 Edit Turbo with a height of 2160 px
and 4× ClearRealityV1. “Resize only” defaults to 2160 px and 4× Nomos2 HQ MoSR.
Lanczos comes first in the upscaler menu. Models follow by architecture, starting with ESRGAN and DAT. Tooltips describe suitable subjects and typical visual effects.
4× FaceUpDAT suits good-quality portraits, and 4× NomosUni SPAN MultiJPG handles JPEG-compressed and previously resized images. Generative upscalers appear at the end of the list and download on demand.
Real-ESRGAN 4× Plus Anime 6B and 4× AnimeSharp are intended for drawings and illustrations.
All classic upscaler weights are bundled in `models/upscale_models`, including both Real-ESRGAN scales. The app verifies the local weights on first use and sets up the processing runtime if needed.

The preview uses the saved file. Drag the divider with the left mouse button to compare before and after.
After clicking in the preview, you can also move the divider with ← and →.
Double-click the round handle to set the divider to 50%. Double-click elsewhere in the image to fit the view.
Use the wheel to zoom and drag with the middle mouse button to pan the magnified view. “100 %” or Ctrl+1 shows
the result at actual pixel size, or the input before a result is available.
Esc and Ctrl+0 fit the view. Under “Results,” use “Previous”, “Next”, Page Up
or Page Down to browse saved images and variants. Results from the same input
with the same crop and rotation keep the current zoom and visible area.
"Use result as input" opens the displayed
result as a new input.
The status shows the processing stage, the device used and the elapsed time
for each result.

On first launch RestoRenate opens Harry Houdini from the `test` folder. Houdini opens with the “Restore and colorize 1” prompt selected. When starting in CPU mode with Microsoft restoration, DDColor-ModelScope colorization is enabled. The folder contains 30 historical photographs. Sort by filename to browse by year, then by name. `CREDITS.md` lists dates, sources and rights information in the same order.
The image picker starts there and remembers your next input folder.
Use “Save comparison” above the image to export the full frame at result resolution
using the current divider position and output format. The export includes the divider and the Before and After labels. An active preview LUT is applied
on the right. The filename includes `_Comparison`.

“Export copy …” at the top right of the preview saves the selected result at full resolution. Choose a file name, destination and format in the save dialog. To export a look, first save and select the LUT variant. The processing format stays selected for subsequent jobs. Copies use the same metadata rules as regular output.

PNG is the default. JPEG 90, JPEG 95 and AVIF (quality 60, AOM speed 6)
use 4:4:4 chroma. WebP Standard uses quality 75 and method 4. WebP lossless
uses method 6. TIFF uses 8-bit RGB and LZW compression. JPEG, TIFF, AVIF and
WebP carry compatible source EXIF, the output sRGB profile, updated orientation
and dimensions, and processing settings in XMP-restorenate:Settings. PNG stores the ComfyUI prompt and workflow when applicable.
Input preparation and padding may differ when rerunning the workflow in
ComfyUI. When colorization is followed by AI upscaling, the workflow starts
with the already colorized image.

File names include the input stem, a sequence number and the models used.
The sequence is per input stem and output folder across formats and methods.
For example, Image_01_Fibo-2.0_Nomos2-MoSR.png.
The base variants use `Qwen-2509`, `Qwen-2511`, and `FireRed-1.1` in file
names. Lightning adds `-4step` for Qwen and `-8step` for FireRed. Qwen 2509
with Nunchaku uses `Qwen-2509-Nunchaku`.

## Downloads and history

Before starting, the app lists missing components and asks whether to set them up.
“Download models …” next to “Method” sets up several methods and
upscalers in one pass. Bundled upscalers already present are checked and disabled. Missing ones can be selected. Select a license label to open its source. Lightning LoRAs appear under their base models.
Shared files are downloaded once. You can keep working with ready-to-use
methods during downloads. Runtime installation waits for the current job.
The Model downloads window shows progress and can be hidden. Cancelling
keeps resumable downloads. After setup, processing runs locally and offline.

NVIDIA and CPU share ComfyUI portable v0.44.0. AMD uses the separate
v0.45.0 archive. Model files are shared. If a ComfyUI download fails, put the
corresponding archive in downloads. RestoRenate verifies it before extraction.
See THIRD_PARTY_NOTICES.md for sources and licenses.

logs/jobs.jsonl links results, crops, and rotations to their inputs. Selecting
an image or folder again restores its available results. “Clear history …”
removes these links after confirmation. The exported images stay on disk.
Technical logs rotate at 2 MiB and are cleaned up at startup after 24 hours without a write.
logs/backend.log also records the CPU thread count. Set
RESTORENATE_CPU_THREADS to use a fixed thread count for comparisons.

## New in 1.2

FLUX 3 Image Klein INT8 uses 16 steps and a local prompt upsampler. It is
available under “Download models …” in GPU modes. See `THIRD_PARTY_NOTICES.md` for sources and licensing.

## New in 1.1

The second image can be cropped and rotated independently. Image 1 determines
the output crop. The prompt menu includes two compositing presets and
additional reusable instructions.

Choose from 50 StereoFine LUTs. **C** shows the look on the right.
Hold **C** with the left or right arrow to choose a look, or with the
up or down arrow to change its strength. **Apply LUT** adds the look to the next
model run. **Save LUT variant** saves the selected input or result as a new
numbered file. Shift + mouse wheel over the track or handle adjusts LUT strength by 5 percentage points. Double-click the LUT strength slider to reset it to its default of 100%. **F1** opens Controls.

JPEG, TIFF, AVIF and WebP retain compatible source EXIF data and store RestoRenate settings
in XMP. PNG uses ComfyUI prompt and workflow metadata. See
the LUT sources and licenses in `assets/luts/CREDITS.md`.
