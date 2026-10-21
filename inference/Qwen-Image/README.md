# Qwen Image in OpenGym

Open `OpenGym.exe` and choose **Image → Bearbeiten**. Install or repair Qwen Image under **Settings → Models**. Upload an image, describe the change, and generate. A result in Spaces can be sent directly to the editor.

Qwen-Image 2.1 accepts a main image and up to nine references. Output retains the main image's aspect ratio, rounded to multiples of 32 pixels. Start at 1024 and 25 steps. Drafts at 768 are faster. Requests use OpenGym's shared queue, cancellation and step previews.

Supported inputs: PNG, JPEG/JPG/JFIF, WebP, AVIF, GIF, BMP, TIFF and iPhone HEIC/HEIF. Local decoding applies EXIF rotation, preserves transparency and uses the first frame/page. Inputs are normalized to PNG with a maximum edge of 4096 pixels. A Windows HEVC extension is unnecessary.

Paths relative to the OpenWeights root:

- `models/Qwen-Image/`: diffusion model, text encoder and VAE.
- `inference/Qwen-Image/`: adapter, pinned ComfyUI source, private Python, tools, inputs, cache and logs.
- `outputs/Qwen-Image/`: generated PNG and one matching `.meta` containing parameters and workflow.

ComfyUI's search paths are generated from the root model directory. Its loopback server starts only for a model job and is stopped when another family needs the GPU or after the idle timeout. No cloud inference is used. The studio itself works without installed weights.

Pinned model files, revisions, download URLs and checksums are recorded in `model-manifest.json`; upstream source and private runtime requirements are pinned by the installer. [Qwen-Image](https://github.com/QwenLM/Qwen-Image) and [ComfyUI](https://github.com/Comfy-Org/ComfyUI) retain their own licenses. Model cards and licenses stay with the downloaded weights.
