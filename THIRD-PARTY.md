# Third-party components

`app/models/moss_source/` contains the required MOSS-Image inference/UI sources from
[OpenMOSS/MOSS-Image](https://github.com/OpenMOSS/MOSS-Image), revision
`608158b568fa2e769d918ceccaaf2461f52b3e38`, with local output, progress and preview changes.
Its Apache-2.0 license is retained at `app/models/moss_source/LICENSE`.
Optional upstream demo images are excluded from the source distribution.

Other model weights and private runtimes are downloaded by their installers rather than redistributed
in this repository. Model cards and licenses remain beside the downloaded weights. Stable Audio model
access requires accepting the publisher's conditions yourself. ACE-Step and Stable Audio inference
source revisions and archive checksums are recorded in `inference/Audio/*/source-lock.json`.

See the respective package README files and manifests for upstream sources and exact model revisions.
OpenCode and llama.cpp use pinned official releases and verified archive checksums.

Colibri uses the official JustVugg/colibri v2.0.0 release (Apache-2.0). Archive hashes are pinned in
`inference/Colibri/install.py`; upstream runtime notices remain in its ignored local runtime folder.
The optional official CUDA add-on includes NVIDIA runtime components under NVIDIA's redistribution terms.
The Laya checkpoint is published by Convai Innovations under Apache-2.0. Its revision and weight hash,
and the official DeepSeek V4 Flash file manifest, are recorded under `inference/Colibri/`.
