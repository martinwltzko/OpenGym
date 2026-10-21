# Local chat in OpenGym

Default: **Huihui-Qwen3.8-27B-abliterated**, Apache 2.0, **UD-Q4_K_XL**, 17,378,626,464 bytes. The publisher modified refusal behavior; individual refusals remain possible. OpenGym adds no content filter.

Use **Chat → Chats**. Opening conversations never loads the model; sending a message starts llama.cpp and displays the loading indicator. Responses stream, cancellation retains partial text, and other devices can inspect saved conversations during any running job. Temporary chats exist only in server memory. The common GPU slot and idle timeout apply to chat and OpenCode.

Paths relative to the OpenWeights root:

- `models/Qwen/`: GGUF, model card and license.
- `inference/LLM/`: llama.cpp b11786 runtime, installer, manifest, settings, cache and logs.
- `data/opengym.sqlite3`: primary persistent conversations and messages.
- `outputs/Qwen/`: readable `.md` exports and complete `.meta` records.

Install from **Settings → Models**. The shared download limiter caps total traffic at 8 MB/s. Inference is local and offline. Model choice is per app; defaults are separate. The initial configuration uses 16,384 context tokens, automatic GPU/CPU layer placement and eight CPU threads. On RTX 3060 12 GB, Ryzen 7 1700 and 48 GB RAM, short German replies measured about 2.3–2.4 generated tokens/s. This model exceeds VRAM and uses RAM for some layers.

Sources: [quantized model](https://huggingface.co/huihui-ai/Huihui-Qwen3.8-27B-abliterated-GGUF), pinned revision `1c69098e9c32db6dc06fc48f1d6cc75ad07da89e`; [llama.cpp b11786](https://github.com/ggml-org/llama.cpp/releases/tag/b11786). `model-manifest.json` records file destinations, sizes and SHA-256 checksums. Licenses remain with the downloaded model and runtime.
