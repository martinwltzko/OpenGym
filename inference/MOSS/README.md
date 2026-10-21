# MOSS in OpenGym

Start OpenGym using `OpenGym.exe` in the repository root. Install or repair the model through **Settings → Models → MOSS SFT**. Initial application setup is documented in the [root README](../../README.md).

MOSS-Image SFT generates images from text. Image editing with references uses the separate Qwen Image app. Begin with 512 pixels and sequential CPU offloading on a 12 GB GPU. Larger sizes take more memory and time. Jobs, cancellation and step previews are shared across devices; additional image jobs join the common queue.

Paths relative to the OpenWeights root:

- `models/MOSS/`: weights, tokenizer, scheduler, model configuration and licenses.
- `app/models/moss_source/`: bundled MOSS source with OpenGym output and preview integration.
- `inference/MOSS/`: worker, installer, private core Python, tools, cache and logs.
- `outputs/MOSS/`: PNG images with one matching `.meta` file each.
- `inference/MOSS/download-settings.json`: shared download cap, currently 8 MB/s.

The studio starts without model weights. Opening a page does not load them. The worker loads for generation; cancellation stops its process, and idle model processes are released after 60 seconds. Normal inference runs offline. Downloads resume and are checked by the installer. No global Python, PATH or CUDA toolkit changes are made.

For diagnostics run the private Python with `inference/MOSS/diagnose.py`. Installer and worker logs remain under this package's `logs/`. For GPU memory errors use a smaller image and sequential offloading.

Sources: [OpenMOSS/MOSS-Image](https://github.com/OpenMOSS/MOSS-Image), source revision `608158b568fa2e769d918ceccaaf2461f52b3e38`; [MOSS-Image-SFT](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT), model revision `c32bea2a87bc0d491d0412d7fad34e3a5b2ab3c4`. `model-manifest.json` pins model files and checksums; `requirements.lock.txt` pins the private runtime. Licenses are retained with their respective source and model files.
