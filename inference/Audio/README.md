# Audio in OpenGym

Install models from **Settings → Models**. Available defaults: **ACE-Step 1.5 Turbo**, **Stable Audio 3 Small SFX** and **Small Music**. Medium is optional in the catalog and is not downloaded by default. Model choice remains independent per app and per queued request.

Stable Audio requires accepting the publisher's Hugging Face model conditions. Save a read token under **Settings → Zugänge**; Windows DPAPI encrypts it for the current user. It is used only for downloads, never passed into inference, and must be entered again on another PC.

Paths relative to the OpenWeights root:

| Path | Content |
| --- | --- |
| `models/ACE-Step/`, `models/Stable-Audio/` | Weights, tokenizer/configuration, model cards and licenses |
| `inference/Audio/ACE-Step/`, `inference/Audio/Stable-Audio/` | Pinned upstream source, private runtimes, caches and worker logs |
| `inference/Audio/credentials/` | Encrypted local download credential, excluded from Git |
| `data/model-manifests/` | Verified installation receipts, outside the weights directory |
| `outputs/ACE-Step/`, `outputs/Stable-Audio/` | Flat WAV and matching `.meta` output |

Installers resume downloads, check published hashes, and share the aggregate **8 MB/s** limiter from `inference/MOSS/download-settings.json`. No global Python is installed. Audio processes perform offline inference and exit after each job. Requests, cancellation and resource monitoring use OpenGym's common infrastructure.

Adapters are documented in [app/models](../../app/models/README.md). A different compatible weight can reuse its adapter; another family requires a new adapter. UI and queue do not depend on a specific model.

Sources: [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5), [Stable Audio 3](https://github.com/Stability-AI/stable-audio-3), [Small SFX](https://huggingface.co/stabilityai/stable-audio-3-small-sfx), [Small Music](https://huggingface.co/stabilityai/stable-audio-3-small-music). Source revisions and archive checksums are pinned in each package's `source-lock.json`.
