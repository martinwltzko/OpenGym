# OpenGym

A local studio for images, chat, voice, music and sound effects. Open-weight models run on your own PC, and you use them from a browser on the same machine or on your phone.

![Creating an image](docs/screenshots/create.png)

OpenGym is a personal experiment, written largely with AI coding agents. It targets one kind of machine, Windows with an NVIDIA GPU, and comes without support.

## What it does

- **Images:** text to image in batches of up to 100, and editing with a main picture plus up to nine references.
- **Chat:** streamed replies, temporary chats that are never written to disk, and pictures or voice notes on request.
- **Coding:** an agent (OpenCode) that works on a local project folder with the local chat model.
- **Audio:** text to speech with preset or cloned voices, music and sound effects.
- **Spaces:** one library for everything you made, with groups and sorting.
- **One queue:** a single GPU job runs at a time, with live previews and cancelling from any device. Idle models free their memory after 60 seconds.
- **Plugins:** roleplay, batch editing, prompt series and batch dialogue for games ship as ZIP plugins. Turn them on under **Settings → Plugins**.

| Voices | Model catalogue | On the phone |
| --- | --- | --- |
| ![Voices](docs/screenshots/voices.png) | ![Model catalogue](docs/screenshots/models.png) | ![Phone layout](docs/screenshots/phone.png) |

## Requirements

- Windows 10 or 11, 64-bit
- NVIDIA GPU with a current driver. Developed on an RTX 3060 with 12 GB VRAM and 48 GB RAM; with less memory, pick the smaller models.
- Several GB of disk space for the private Python environment, plus the models you choose (see below). All default models together need roughly 90 GB.

Nothing is installed globally: Python, packages and tools stay inside the OpenGym folder, and no CUDA toolkit is needed.

## Installation

1. Clone the repository into a short path with enough free space:

   ```powershell
   git clone https://github.com/martinwltzko/OpenGym.git
   cd OpenGym
   ```

2. Check the prerequisites. This downloads nothing:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Setup.ps1 -CheckOnly
   ```

3. Run the setup. It fetches a private Python with PyTorch, builds the tray launcher and opens OpenGym:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Setup.ps1
   ```

4. In the browser, open **Settings → Models** and install the models you want. The interface language is under **Settings → Appearance**.

After that, start `OpenGym.exe`. It sits in the system tray; right-click it to quit. The studio itself is at <http://127.0.0.1:7861>.

Downloads are limited to 8 MB/s so they don't block your connection. Change `max_megabytes_per_second` in `inference/MOSS/download-settings.json` before the setup if you want them faster. An interrupted download continues when you run the same step again.

### Installing with an AI assistant

Open the cloned folder in your coding assistant and paste this:

> Install OpenGym on this PC by following README.md. Run `scripts/Setup.ps1 -CheckOnly` first and stop if it reports a problem. Then run `scripts/Setup.ps1 -NoStart`. If it fails, read `inference/MOSS/logs/install.log`, tell me the cause and rerun the same command; finished downloads are kept. Do not install Python, CUDA or packages globally. When it is done, start `OpenGym.exe` and check that http://127.0.0.1:7861 answers. Do not download any models; I will choose them myself under Settings → Models.

### Models

Install only what you need. Every download is pinned to a fixed revision and checked against its SHA-256 hash or published checksum.

| For | Default model | Size | License |
| --- | --- | ---: | --- |
| Creating images | MOSS-Image SFT | 27.2 GB | Apache 2.0 |
| Editing images | Qwen-Image 2.1 | 17.3 GB | Qwen research license, non-commercial |
| Chat and coding | Qwen3.8 27B (Q4) | 17.7 GB | Apache 2.0 |
| Chat titles, short replies | LFM2.5 1.2B | 0.7 GB | LFM Open License 1.0 |
| Voice | Qwen3-TTS 1.7B | 13.6 GB | Apache 2.0 |
| Music | ACE-Step 1.5 Turbo | 10.1 GB | MIT |
| Sound effects | Stable Audio 3 Small SFX | 3.5 GB | Stability AI Community License, access required |

The catalogue also has alternatives such as Mistral Nemo 12B for stories, or Ministral 3 and Gemma 4 for weaker PCs. You can add your own compatible weights there too.

For Stable Audio, accept the terms on Hugging Face and save a read token under **Settings → Access**. Windows encrypts it for your user account, and it is only used for downloads.

The 27B chat model does not fit into 12 GB of VRAM. It runs partly from RAM and writes only about two tokens per second on the PC above. For quick answers choose one of the small models.

### On your phone

Install [Tailscale](https://tailscale.com/) on the PC and the phone, sign in on both, then turn on **Settings → Connection** and scan the QR code. OpenGym only listens on the PC itself; it is not opened to your network or the internet.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| Setup stops while downloading | Run the same command again. It continues where it stopped. |
| Setup fails | Read `inference/MOSS/logs/install.log`. |
| `OpenGym.exe` does nothing | Read `data/logs/` and `inference/MOSS/logs/backend.log`. Another program may be using port 7860 or 7861. |
| Out of GPU memory | Choose a smaller image size or model and close other GPU programs. |
| A model is missing in an app | Install it under **Settings → Models** and reload the page. |
| Something hangs | Run `scripts/stop.ps1`, then start `OpenGym.exe` again. |

## Your data

Models run locally, and prompts and results are not sent to a server. Going online is needed for downloads and, if you use it, Tailscale. The coding agent can change files in the folder you give it, so use a project under version control.

| Folder | Content |
| --- | --- |
| `models/` | Model weights |
| `outputs/` | Generated files, each with its settings in a `.meta` file |
| `data/` | Chats, settings and the library database |
| `inference/TTS/voices/` | Saved voices and reference recordings |

All of these are ignored by Git. To back up or move your work, copy them. Only clone voices of people who agreed to it, and don't pass generated speech or pictures off as real recordings of someone.

## Development

| Folder | Content |
| --- | --- |
| `app/` | Server, job queue, model adapters and the web interface in `app/web/` |
| `inference/` | One package per model family, with its installer and manifest |
| `plugins/src/` | Plugin sources; `python scripts/build-plugins.py` builds the ZIP files |
| `tests/` | Tests that need no GPU and no models |

After the setup, with Node.js installed for the interface tests:

```powershell
$python = (Get-Item .\inference\MOSS\runtime\cpython-*\python.exe).FullName
& $python -m unittest discover -s tests
Get-ChildItem tests\*.test.cjs | ForEach-Object { node --test $_.FullName }
```

More detail: [chat models](inference/LLM/README.md), [image creation](inference/MOSS/README.md), [image editing](inference/Qwen-Image/README.md), [voice](inference/TTS/README.md), [audio](inference/Audio/README.md), and in German [plugins](docs/plugins.md) and [voice notes](docs/CHAT-VOICE.md).

## License

The OpenGym code is under the [MIT License](LICENSE). Bundled third-party code keeps its own license, see [THIRD-PARTY.md](THIRD-PARTY.md). Each model has its own terms, and some do not allow commercial use, so check the model card before you publish or sell results.
