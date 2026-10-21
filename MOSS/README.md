# OpenGym

A self-contained Windows installation of the official **OpenMOSS MOSS-Image-SFT** text-to-image model with a simple local web interface.

## Start

Double-click **Start OpenGym.bat** in the parent folder (or **Start MOSS.bat** here). Your browser opens **http://127.0.0.1:7861** through Flask. The launcher also reconnects this PC to Tailscale if needed and enables phone access, including when OpenGym is already running. Keep its console window open while using the studio; press Ctrl+C or close that window to stop. The phone address and QR page are described below.

**Stop MOSS.bat** also stops this folder's running studio and releases its memory.

1. Write an image description under **Your idea**.
2. Choose an image size and shape.
3. Click **Create image**.

The default is a 512-pixel square, 50 sampling steps, guidance 3, and sequential CPU offloading for the RTX 3060 12 GB. First generation includes loading the model. Offloading uses system RAM and is slower than running everything in VRAM. Start with one small image. Use 1024 for final quality when you have time.

VAE decoding uses tiles to reduce peak GPU memory on larger canvases (`source/inference_runtime.py`). Generation metadata explicitly uses UTF-8 so non-English prompts save correctly on Windows (`source/gradio_app.py`).

Advanced settings include negative prompts, repeatable seeds, steps, guidance, and image count. Multiple images generate one at a time. Download images and .meta settings from the results panel. **Recent images** is a shared library of every saved MOSS creation and Qwen edit, newest first, with 24 images per page. It updates every five seconds on the PC and phone, including results generated from other devices. There is no 40-image limit. The original prompt and settings are also embedded in generated PNG files.

The generation status is shared across devices and refreshes every second.
Starting on your phone shows the same model, progress, elapsed time and seed
on the PC, including after opening a new tab or reloading. Jobs run on the
server and continue when the initiating browser disconnects. Exactly one
generation can run: additional requests are rejected immediately, rather than
queued. **Cancel generation** and both models' stop buttons work from any
device. The generation slot stays locked until its worker has stopped.
Completed results and download links also appear on all connected devices.

A shared **Live preview** appears after the first sampling step and refreshes
after each subsequent step. These quick, coarse previews show composition
and colors; the final image is decoded at full quality. Previewing uses the
existing FLUX.2/Qwen latent RGB projections, requires no additional model
download, and leaves the sampler and final VAE unchanged. Temporary preview
frames stay in each model's `cache/live-previews` directory and are excluded
from Recent images.

MOSS inference runs in its own private process, so cancelling during model
loading or sampling leaves the web interface available and releases its
memory. A cancelled model loads again on the next request. Only completed
MOSS images and their .meta records are published to the library. State is stored locally in
`logs/generation-state.json`; interrupted work is marked stopped on restart.

## Install or repair

Double-click **Install.bat**. Downloads require internet; interrupted model downloads resume when you run it again. Installation uses the private Python runtime inside this folder. It does not change your global Python, PATH, registry, or system CUDA toolkit. The NVIDIA display driver remains a system prerequisite.

All package and model downloads share an **8 MB/s** bandwidth cap, as requested. Model files download one at a time. Edit `download-settings.json` to change `max_megabytes_per_second`; the limiter reads changes while running. The limiter is a loopback proxy used only by the installer and does not modify system proxy settings or decrypt TLS. Stop the installer with Ctrl+C and rerun it later to resume model downloads.

Double-click **Diagnose.bat** to check package versions, the CUDA GPU, a small GPU calculation, and the complete model bundle.

## What stays here

- `runtime/`: private Python 3.12 runtime and installed packages, including PyTorch's CUDA libraries.
- `tools/uv.exe`: bundled package manager.
- `models/MOSS-Image-SFT/`: complete model weights, tokenizer, scheduler, and inference code (about 27 GB).
- `source/`: official upstream code and its licenses.
- `../outputs/MOSS/`: generated PNG images directly in one directory, each with one matching `.meta` file containing all settings.
- `cache/`: downloads, Python package cache, Hugging Face code cache, Gradio files, and temporary files.
- `logs/`: installation logs and verification results.

Normal image generation runs offline and binds to your computer's loopback address. No account or API key is required. Browser UI assets and fonts are local. No sharing tunnel is enabled.

## Copy to another location or computer

Close the studio, then copy the entire **OpenWeights** folder, including its shared `outputs` and all model directories. The launcher finds its bundled Python by relative location, avoiding Windows junctions or global environments. On another compatible Windows x64 PC with an NVIDIA GPU and a suitable driver, run **Diagnose.bat**, then **Start MOSS.bat**. If packages or model files are missing, run **Install.bat** with internet access. Hardware differences can require a different memory mode; 12 GB cards should use the low-memory default.

Allow approximately 45–55 GB of free space for model weights, runtime, and installation caches. Copying to Windows paths that are substantially longer than the original may encounter Windows path-length limits.

## Troubleshooting

- **Incomplete download / name resolution / connection error:** restore internet and run Install.bat again. Existing model files are kept.
- **CUDA unavailable:** update the NVIDIA driver, then run Diagnose.bat. A separate CUDA toolkit is unnecessary.
- **Out of memory:** keep the low-memory mode, choose 512, and close other GPU-heavy applications. The Release model button returns memory when idle.
- **Slow generation:** sequential offloading trades speed for lower GPU memory. The model includes a large text encoder as well as the 5B image transformer. The first image also loads weights from disk.
- **Port 7860 or 7861 in use:** run **Stop MOSS.bat**, then start again. These are the studio's backend and Flask ports. If another application owns either port, close it before starting the studio. A standalone local MOSS UI can run with `app.py --port 7862`, separate from the shared Flask/phone address.

## Sources and versions

- Official code: https://github.com/OpenMOSS/MOSS-Image
- Source commit: `608158b568fa2e769d918ceccaaf2461f52b3e38`
- Model: https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT
- Model revision: `c32bea2a87bc0d491d0412d7fad34e3a5b2ab3c4`
- `model-manifest.json` records the pinned downloaded files, byte counts, and published weight checksums after a successful download.
- `requirements.lock.txt` records the verified installed package versions after setup is completed.

MOSS-Image-SFT is text-to-image, including optional JSON layout prompts. It does not provide reference-image editing. The official model and code licenses are included with their respective files; third-party packages keep their own licenses.
# Image editing with Qwen

The **Edit image** tab uses **Qwen-Image 2.1**, installed in the sibling
**Qwen-Image** directory. Upload a picture, describe the change, then click
**Edit image**. **Use result for another edit** lets you continue refining it.
MOSS and Qwen release memory when you switch models and share one generation
slot. New generation requests are blocked until the current job finishes or
has been cancelled and its worker has stopped.
Qwen's model files, inputs and private runtime are in its own directory; finished images and bundled metadata are in `../outputs/Qwen-Image/`.
see `../Qwen-Image/README.md` for details and model licensing.

Uploads support PNG, JPEG/JPG/JFIF, WebP, AVIF, GIF, BMP, TIFF and iPhone
HEIC/HEIF. Use **Choose photo · including iPhone HEIC** for phone photos or
files the browser cannot preview by itself. Dragging or pasting into the
image panel also works. The server corrects EXIF rotation, converts photos
to PNG locally, and keeps transparency. Animated and multi-page files use
their main/first image. Additional reference images accept the same formats.

## Phone access and Flask

**Start MOSS.bat** starts the local Gradio backend at `127.0.0.1:7860` and
serves the complete studio through **Flask + Waitress** at
<http://127.0.0.1:7861>. It opens that Flask address automatically.

On your phone, connect Tailscale and open
the address shown under **Settings → Connection**. The QR-code button in Settings
shows a QR code and a copyable link. Keep the PC awake, Tailscale connected,
and the studio running. `localhost` on the phone refers to the phone itself;
use the Tailscale HTTPS address there.

The interface adapts to phone screens, including 360- and 390-pixel widths,
with stacked controls, a touch-sized main button, and contained image previews.
Uploads, generation progress and downloads go through the Flask proxy.
The engine and Flask listener stay on loopback; no LAN firewall rule or public
internet tunnel is needed. Only devices allowed by your tailnet can reach the
Tailscale endpoint. No Tailscale ACL changes are made.

Tailscale Serve on HTTPS port **9443** forwards to Flask on **7861**. The
existing services on ports 443, 8443 and 10000 are preserved. The Serve mapping
persists across reboots. The launcher starts the Tailscale service if needed,
reconnects the existing account, and enables this mapping on every launch.
If Tailscale needs a sign-in or cannot connect, OpenGym still opens locally;
connect Tailscale, then run the launcher again to retry phone access.
**Disable Tailscale.bat** removes only this studio's endpoint until the next launch.
**Enable Tailscale.bat** restores it or configures the current PC, selecting
an unused HTTPS port if needed. Other services are never reset.

Copy the whole **OpenWeights** folder to keep the two models and shared Flask
interface together. Model files, packages and application caches remain in
their own subdirectories; Tailscale itself remains your existing system app.
