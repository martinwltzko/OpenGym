# OpenGym chat

Model: **Huihui-Qwen3.8-27B-abliterated**, Apache 2.0, **UD-Q4_K_XL** quantization.
27B parameters. This replaces the original Qwen3.8 instruction model with the publisher's
uncensored/abliterated variant. Its weights have been modified to reduce refusal behavior;
this does not guarantee that it will answer every prompt. OpenGym adds no content filter.

Installed as requested on this PC: RTX 3060 12 GB, Ryzen 7 1700, 48 GB RAM.
This dense model's 4-bit weights exceed the GPU's memory, so llama.cpp keeps some layers in RAM.
Response speed depends on the CPU and memory bandwidth. GPU placement adapts to available VRAM.
The previous original Qwen3.8 build measured **2.2–2.8 generated tokens/s** for short German replies;
the replacement uses the same architecture with slightly larger weights.
The first reply also loads the model; reading longer prompts adds CPU processing time.

## Files and installation

- `models/Huihui-Qwen3.8-27B-abliterated-UD-Q4_K_XL.gguf`: 17,378,626,464 bytes.
- `models/MODEL-CARD.md`: the publisher's model description, saved from the pinned revision.
- `runtime/`: official llama.cpp **b11786**, Windows x64 CUDA 12.4 executable and matching CUDA libraries.
- `model-manifest.json`: pinned URLs, revision, sizes and published SHA-256 checksums.
- `settings.json`: 16K context, automatic GPU/CPU layer placement, 8 CPU threads.
- `../data/opengym.sqlite3`: primary conversation and message storage, with automatic import of existing exports.
- `../outputs/Qwen/`: readable `.md` exports with complete JSON `.meta` records.
- `cache/chat-index.json`: shared current-conversation selection.
- `cache/`: installation archives, CUDA kernel cache and temporary files.
- `logs/engine.log`: native model startup and performance logs.

Run **Install.bat** to install or resume downloads. The installer uses the sibling MOSS private Python only
for the shared bandwidth limiter; the native LLM runtime needs no Python installation of its own.
The integrated web application uses MOSS's private Python and its existing packages. No global environment changes.
The launcher at the OpenWeights root starts everything. The internal LLM port is **127.0.0.1:8190**;
phone access goes through the existing OpenGym Flask/Tailscale address.
For an existing verified native runtime, `install.ps1 -ModelsOnly` downloads and verifies only the
model and its documentation, leaving a running native worker available during the transfer.
Model paths, identity, size and checksum come from the single `model-manifest.json` file.

Chat replies stream into the shared conversation while generation runs independently of browser connections.
One common server lock excludes simultaneous image and chat jobs. Cancelled replies keep their partial text.
Viewing or creating conversations never loads a model and works during other jobs. Browser selection is
independent per device; only submitting a message acquires the model slot. Loading shows a spinner.
Remaining model workers are stopped after 60 seconds without active or queued jobs.
Switching model families terminates the previous worker before loading the next one. A Windows process job
also terminates the native LLM worker if the OpenGym backend closes unexpectedly.

The default chat mode disables extra reasoning for responsive replies. Response length and creativity are
adjustable in the Chat settings accordion. The full history stays on disk; the oldest complete exchanges
are omitted from requests when the model's 16K context would be exceeded, using its actual tokenizer.

## Sources

- Original model and evaluations: https://huggingface.co/Qwen/Qwen3.8-27B
- Abliterated model and quantization: https://huggingface.co/huihui-ai/Huihui-Qwen3.8-27B-abliterated-GGUF
- Quantized revision: `1c69098e9c32db6dc06fc48f1d6cc75ad07da89e`
- Official native runtime: https://github.com/ggml-org/llama.cpp/releases/tag/b11786
- Engine commit: `479a52779` (full build metadata in the bundled executable).
- Upstream licenses are included with the downloaded model/runtime.

`verify_chat.py` checks shared state, history, context, exclusion and cancellation with a small fake worker;
live verification additionally exercises the installed model through the actual web application.
