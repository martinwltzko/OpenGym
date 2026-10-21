# Qwen Image — local image editing

Open **Start Qwen Image.bat**, then choose **Edit image** in OpenGym at
<http://127.0.0.1:7861>. You can also use **MOSS/Start MOSS.bat**.

For your phone, connect Tailscale and open
the address shown under **Settings → Connection**. The QR-code button in Settings
in the interface displays a QR code. The PC and studio must stay running.
This address belongs to this PC; use **MOSS/Enable Tailscale.bat** to configure
a different PC after moving the installation.

1. Choose a photo with **Choose photo · including iPhone HEIC**, or drag/paste an image into the preview.
2. Describe the change in ordinary language: “Make it a snowy winter morning. Keep the building and composition.”
3. Start with **Standard · 1024**, **25 steps**, then click **Edit image**.
4. Download the result or click **Use result for another edit**.

Output keeps the aspect ratio of the first image, at multiples of 32 pixels.
The size is a pixel budget: Standard is about 1024 × 1024 total pixels, rather
than a maximum edge length. More control accepts up to nine additional
references; identify the main picture as `<image1>`, then `<image2>`, etc.

The first edit starts and loads the engine. Switching to MOSS releases Qwen;
switching back releases MOSS. One generation slot prevents the models from
competing for your 12 GB GPU; additional requests are blocked while it is busy.
The **Stop edit** button interrupts an edit. Results, exact
settings and the complete engine workflow are bundled in one matching `.meta` file beside each PNG in `../outputs/Qwen-Image/`. No image-specific subdirectories are created. Reference
copies stay in `inputs`. Nothing is uploaded to a cloud service.

Supported uploads: PNG, JPEG/JPG/JFIF, WebP, AVIF, GIF, BMP, TIFF and iPhone
HEIC/HEIF, including additional references. Decoding happens locally using
Pillow and pillow-heif. EXIF rotation is applied and images are converted to
PNG before the engine reads them, with a maximum edge of 4096 pixels.
Transparency is preserved. Animated/multi-page files use their main/first
image. No Windows HEVC extension or manual conversion is required.

In OpenGym, **Recent images** combines all MOSS and Qwen output folders.
The same library appears on PC and phone and updates every five seconds.
Use **Older images** to browse the entire archive, 24 images per page.

OpenGym also shares the current job's status and progress across devices,
updating every second. Closing or reloading the browser does not stop the
server-owned generation. Both models share one exclusive slot: new generation
requests are blocked while it is occupied. Any device can cancel the active
job. The slot is released after the worker has stopped, and finished images
and download links are synchronized to the other devices.

The shared **Live preview** shows the image forming after each sampling step.
It uses ComfyUI's built-in fast latent RGB preview over its loopback WebSocket
API. This is a coarse intermediate view; final decoding keeps full quality.
Preview frames are local cache files, separate from the saved image library.

The latest saved edit and its download links remain visible after refreshing.
A real greenhouse-to-winter edit was verified through Tailscale, Flask and
the browser interface on this RTX 3060: 1024 × 1024, 25 steps, seed 42, about
65 seconds for the edit. Initial engine startup was additional and can take
a few minutes on Windows. The result and exact settings are in `../outputs/Qwen-Image`;
the verification record is `logs/webui-edit-check.json`.

## Model and filtering

This installation uses **Qwen-Image 2.1**, a 7B image generator with native
reference-image editing, in INT8 ConvRot precision. The text encoder and VAE
run as separate stages to fit an RTX 3060 12 GB. The community model is
`abenzerps/Qwen-Image-2.1-Uncensored-Quantized`, revision
`7959e658915f52274897fb573ffeda49de8dc16b`.

The publisher labels this release uncensored and documents no built-in safety
checker or content filter. Its card also says it uses the original upstream
base weights. This is a runtime-filter claim, not evidence of a separately
trained uncensored fine-tune, and cannot guarantee every requested output.
This local interface adds no prompt blocklist or image safety checker.

Qwen-Image 2.1 uses the **Qwen Research License**; the upstream release is for
non-commercial use under its terms. The license is saved in `models/LICENSE`.

Sources:
- https://huggingface.co/Qwen/Qwen-Image-2.1
- https://huggingface.co/abenzerps/Qwen-Image-2.1-Uncensored-Quantized
- https://github.com/Comfy-Org/ComfyUI
- https://github.com/Mats2208/qwen-image-local (reference for the 12 GB stage layout and editing graph)

## Portable installation

Everything needed by Qwen is inside this folder: private Python, packages,
CUDA runtime, model files, pinned engine source, tools, caches and inputs.
Finished outputs are in the shared `../outputs/Qwen-Image` directory. The initial bootstrap copies only the existing standalone Python
interpreter and package manager from sibling MOSS, then installs a separate
set of packages. Subsequent use does not depend on MOSS's runtime.

Copy the whole OpenWeights folder, including output_store.py and the shared outputs, to another Windows PC with an NVIDIA GPU and a
compatible driver. If MOSS is beside it, the launcher opens their shared
interface; by itself, it opens the same editor at <http://127.0.0.1:7861>.
No system Python, PATH changes, registry install or system proxy is used.
The private CUDA 13 runtime requires a compatible NVIDIA driver (580+).

**Install.bat** finishes or resumes installation. Model downloads are
sequential, resumable and verified against the published SHA-256 checksums.
The shared loopback download limiter caps total installation traffic at
**8 MB/s**, configured in `download-settings.json`. Run one installer at a
time. It only sets proxy variables for its own subprocesses, and stops the
proxy when it exits. Generating and editing work offline after installation.

Engine source is pinned at ComfyUI commit
`3b4c0b0e457cf0a51cf3038e0a6750d8f96ce251`. Custom nodes and cloud API nodes
are disabled. Original source files are retained unchanged.

**Diagnose.bat** checks the installed files and CUDA. Logs are in `logs`;
`engine.log` contains model-loading and editing errors. If GPU memory is
tight, close other GPU applications or use Preview · 768. Do not run the
standalone editor and MOSS editor at the same time: they use the same engine
port (8189).
