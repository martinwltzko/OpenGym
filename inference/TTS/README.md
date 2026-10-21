# Qwen3 TTS in OpenGym

Install from **Settings → Models → Qwen3 TTS**. The private runtime, FFmpeg and three official 12-Hz 1.7B models are installed locally, using the shared 8 MB/s limit. The original Qwen3 TTS project is not needed or modified.

**Audio → Voice** supports preset speakers, Voice Design and Voice Clone from a 3–30 second recording and its transcript. Uploads and browser recordings are normalized locally. Contacts have names, portraits, read-only supported languages and generated previews per language. Listening to a saved preview does not load a model. Profiles can be created, updated and selected again without uploading the reference each time.

Paths relative to the OpenWeights root:

- `models/Qwen3-TTS/`: CustomVoice, VoiceDesign and Base model weights, tokenizer/configuration and licenses.
- `inference/TTS/`: engine, disposable worker, installer, private Python, FFmpeg/SoX, cache and logs.
- `inference/TTS/voices/`: saved clone profiles and references, excluded from Git.
- `outputs/TTS/`: ordinary generated WAVs and previews, each with one matching `.meta`.
- `outputs/plugins/tts-dialogue/`: Dialogue Batch WAVs, `.meta` and ZIP exports.

The optional **Dialogue Batch** app is a ZIP plugin, enabled under **Settings → Plugins**, then opened under **Audio → Plugins**. Its source lives in `plugins/src/tts-dialogue/`; see [Plugin API](../../docs/plugins.md). It uses the same local adapter, queue and styling.

The worker loads one model for its job and exits after completion or cancellation, releasing its CUDA context. All model jobs share OpenGym's queue. Runtime and weights remain independent; the studio starts without installed TTS weights.

Source and model licenses: [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS). Model cards and licenses remain with the downloaded weights; Python packages retain their own licenses.
