# Local chat in OpenGym

Default: **Qwen3.8-27B**, Apache 2.0, **UD-Q4_K_XL**, 17,659,407,264 bytes.

Use **Chat → Chats**. Opening conversations never loads the model; sending a message starts llama.cpp and displays the loading indicator. Responses stream, cancellation retains partial text, and other devices can inspect saved conversations during any running job. Temporary chats, including their optional images and voice notes, exist only in server memory. Their media is excluded from Spaces and exports, served with no-store caching, and discarded on chat deletion or server exit. The common GPU slot and idle timeout apply to chat and OpenCode.

Paths relative to the OpenWeights root:

- `models/Qwen/`: GGUF, model card and license.
- `inference/LLM/`: llama.cpp b11786 runtime, installer, manifest, settings, cache and logs.
- `data/opengym.sqlite3`: primary persistent conversations and messages.
- `outputs/Qwen/`: readable `.md` exports and complete `.meta` records.

Install from **Settings → Models**. The shared download limiter caps total traffic at 8 MB/s. Inference is local and offline. Model choice is per app; defaults are separate. The initial configuration uses 16,384 context tokens, automatic GPU/CPU layer placement and eight CPU threads. On RTX 3060 12 GB, Ryzen 7 1700 and 48 GB RAM, short German replies from a 27B model of this size measured about 2.3–2.4 generated tokens/s. This model exceeds VRAM and uses RAM for some layers.

Sources: [quantized model](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF), pinned revision `4af51b3542f775b0a8e4b310bfb3f17e01c306c9`; [llama.cpp b11786](https://github.com/ggml-org/llama.cpp/releases/tag/b11786). `model-manifest.json` records file destinations, sizes and SHA-256 checksums. Licenses remain with the downloaded model and runtime.

## Creative writing

**Mistral Nemo 12B Instruct**, Q5_K_M (8,727,635,072 bytes), Apache 2.0, is a separate, lazy-loaded
chat and roleplay option. It is not a resident helper or a coding model:
[model card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407),
[quantization](https://huggingface.co/bartowski/Mistral-Nemo-Instruct-2407-GGUF).

The default context is 8,192 tokens with automatic GPU/CPU fitting. A dedicated
Mistral v3 Tekken template merges system context into the latest user instruction;
the Qwen template and sampling defaults are not reused. Memory is released through
the same idle mechanism as other foreground models.

Install with one click in Settings, or place the weights on another local drive:

```powershell
inference/MOSS/runtime/cpython-3.12.14-windows-x86_64-none/python.exe inference/LLM/install_gguf.py --provider nemo-chat --directory D:/Models/Mistral-Nemo --wait
```

`--wait` queues behind other downloads without using bandwidth. Transfers are
sequential, resumable and capped at 8 MB/s; the pinned SHA-256 is checked before
installation is marked complete. External destinations are recorded only in the
machine-local manifest under `data/model-manifests/`; the path is never committed.
Reload the model configuration in Settings if OpenGym was already open when the
external directory was assigned. Runtimes and source remain under OpenWeights;
only weights and their documentation go to the chosen model directory.

## Small models and resident orchestration

LFM2.5 1.2B Instruct, Ministral 3 3B, Gemma 4 E2B and Qwen3.5 0.8B use the same private native runtime. Their pinned manifests and installation receipts are separate from the weights. `install-text.ps1 -Manifest <manifest-name>` installs one curated GGUF at a time through the shared 8 MB/s limiter and verifies SHA-256. Settings exposes the same installers as one-click catalog entries.

LFM uses the official [LiquidAI weights](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF) in QAD-Q4_0
(695,755,488 bytes), under the LFM Open License 1.0. Its knowledge cutoff is June 2024. The pinned revision
and SHA-256 are recorded in `fast-text-manifest.json`.

The `resident_text` adapter has two contexts: a CPU process for background titles and a lazy GPU process for foreground chat. Only the model bound to `orchestration` is warmed on startup. Other installed candidates consume no model memory until selected. Normal GPU switches and idle cleanup call `release_transient()`; explicit release and shutdown call `unload()`. CPU workers have no CUDA device visibility and use four threads at below-normal priority. Individual custom resident models get separate loopback ports and random worker authentication.

`tests/compare_text_models.py --model lfm --model ministral --model gemma --model qwen` runs an opt-in, sequential comparison with 4096-token contexts: a German explanation, three German title tasks and a small JSON extraction task, on CPU and GPU. It saves native timings, replies, resident process RAM and errors in `data/logs/text-comparison-*.json`. There are no agent tools or chat/database writes. The JSON test is strict: Markdown fences or a different schema fail. This is a smoke test rather than a general quality benchmark. Tokenizers differ between families, and model loading is reported separately from output throughput.
