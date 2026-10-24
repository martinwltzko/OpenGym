# MOSS in OpenGym

Start OpenGym using `OpenGym.exe` in the repository root. Install or repair the model through **Settings → Models → MOSS SFT**. Initial application setup is documented in the [root README](../../README.md).

MOSS-Image SFT generates images from text. Image editing with references uses the separate Qwen Image app. Automatic memory mode is the default for the studio, chat images, covers and MOSS Shuffle. On a 12 GB GPU it uses balanced offloading: the approximately 16 GiB text encoder streams from CPU RAM during prompt encoding, while the approximately 9.5 GiB BF16 image transformer stays in VRAM throughout sampling. The transformer moves back to CPU before VAE decoding. Larger canvases and longer prompts need additional VRAM. Jobs, cancellation and step previews are shared across devices; additional image jobs join the common queue.

Automatic mode selects whole-component offloading from 20 GiB and full GPU residency from 40 GiB. If CUDA runs out of memory, automatic mode retries once with sequential offloading and the same seed, retaining that mode for the loaded worker. Explicit balanced, component and GPU modes report an error instead of silently changing modes. Sequential offloading remains a slower fallback. The requested mode is in image metadata under `parameters.offload`; `memory_mode` records the mode actually used. BF16 weights, sampling steps and guidance are unchanged.

Paths relative to the OpenWeights root:

- `models/MOSS/`: weights, tokenizer, scheduler, model configuration and licenses.
- `app/models/moss_source/`: bundled MOSS source with OpenGym output and preview integration.
- `inference/MOSS/`: worker, installer, private core Python, tools, cache and logs.
- `outputs/MOSS/`: PNG images with one matching `.meta` file each.
- `inference/MOSS/download-settings.json`: shared download cap, currently 8 MB/s.

The studio starts without model weights. Opening a page does not load them. The worker loads for generation; cancellation stops its process, and idle model processes are released after 60 seconds. Normal inference runs offline. Downloads resume and are checked by the installer. No global Python, PATH or CUDA toolkit changes are made.

For diagnostics run the private Python with `inference/MOSS/diagnose.py`. Installer and worker logs remain under this package's `logs/`. For GPU memory errors use a smaller image and sequential offloading.

To compare the old and new placement on your GPU, stop OpenGym and run the following from the repository root using the installed private Python:

```powershell
. .\inference\MOSS\environment.ps1
& (Get-MossPython) ..\..\tests\benchmark_moss.py --size 1024 --steps 50 --modes sequential balanced
```

This offline benchmark uses one fixed synthetic prompt and seed, deletes its temporary images, and saves timings and peak PyTorch VRAM allocation to `inference/MOSS/logs/moss-benchmark.json`. `--repeats 2` also measures reuse without reloading the model. Timings include model loading separately from encoding, sampling and decoding. It does not start the UI or alter installed model weights. No RTX 3060 speedup is claimed until that hardware has been measured.

Sources: [OpenMOSS/MOSS-Image](https://github.com/OpenMOSS/MOSS-Image), source revision `608158b568fa2e769d918ceccaaf2461f52b3e38`; [MOSS-Image-SFT](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT), model revision `c32bea2a87bc0d491d0412d7fad34e3a5b2ab3c4`. `model-manifest.json` pins model files and checksums; `requirements.lock.txt` pins the private runtime. Licenses are retained with their respective source and model files.
