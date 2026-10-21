# Qwen3 TTS in OpenGym

Self-contained offline copy of the existing Qwen3 Voice Studio installation. The original project is unchanged.
The three official Qwen3-TTS 12 Hz 1.7B models, Python runtime, installed packages, SoX and FFmpeg are here.
No path to the original project is needed at runtime.

Fresh installations use **Settings → Models → Qwen3 TTS → Install**. `install.py` downloads the official three
12-Hz models and creates a private runtime with FFmpeg, using the shared 8 MB/s limiter. No existing TTS
project or global Python is required. Personal voices and reference recordings are excluded from Git.

Open **Stimme** in OpenGym. Preset speakers have individually generated German previews using the same sentence.
Listening reuses the saved WAV without loading a model. Voice Design accepts a description; Voice Clone
accepts a 3–30 second recording and its transcript. Audio uploads are normalized locally to 24 kHz mono WAV.

Saved clone profiles keep their recording and transcript under `voices/`. Saving generates a preview for the
profile. Select it later without another upload. The chat's **Als Sprache** action transfers a reply into TTS.

Generated audio and one matching `.meta` are stored flat in `../outputs/TTS/`, including previews.
`worker.py` loads one model, performs its request and exits. `engine.py` owns the process and terminates it
on cancellation or frontend exit. Image, chat and speech requests share one GPU admission lock.

`import-existing.ps1` recreates the local copy if the original project is available. Stop OpenGym first.
Model cards and third-party package license files are retained with the copied models and runtime.

Source: https://github.com/QwenLM/Qwen3-TTS
