# Audio-Pakete für OpenGym

`Install.bat` installiert ACE-Step 1.5 Turbo sowie Stable Audio 3 Small SFX und Small Music in diesen Ordner. Es werden keine globalen Python-Pakete installiert. Der Installer verwendet einen gemeinsamen Download-Limiter aus `MOSS/download-settings.json`, derzeit **8 MB/s**, und verarbeitet große Dateien nacheinander. Unterbrochene Downloads werden fortgesetzt; veröffentlichte SHA-256-Werte werden vor Freigabe geprüft.

Stable Audio benötigt einen Hugging-Face-Account mit akzeptierten Modellbedingungen. `Login HuggingFace.bat` nimmt den Read-Token verdeckt entgegen und speichert ihn mit Windows DPAPI für den aktuellen Windows-Benutzer unter `credentials/`. Beim Kopieren auf einen anderen PC erneut anmelden. Token nicht in Konfigurationen oder Logs eintragen.

| Verzeichnis | Inhalt |
| --- | --- |
| `ACE-Step/source`, `Stable-Audio/source` | Gepinnter offizieller Inferenzcode |
| `ACE-Step/models`, `Stable-Audio/models` | Lokal geprüfte Modellgewichte |
| `ACE-Step/runtime`, `Stable-Audio/runtime` | Getrennte private Python/CUDA-Umgebungen |
| `cache/uv` | Lokaler Paketcache; große Bibliotheken werden auf demselben Laufwerk per Hardlink geteilt |
| `logs/installation-state.json` | Installationsfortschritt für die Web-App |

Der OpenGym-Code liegt unter `app/models/` und `app/audio.py`. Die Modellwahl steht zentral in `data/models.json`; siehe `app/models/README.md` für den Austausch von Modellen. Die Inferenz arbeitet offline und bekommt keine Hugging-Face-Zugangsdaten.

Offizielle Quellen und Modellbedingungen: [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5), [Stable Audio 3](https://github.com/Stability-AI/stable-audio-3), [Small SFX](https://huggingface.co/stabilityai/stable-audio-3-small-sfx), [Small Music](https://huggingface.co/stabilityai/stable-audio-3-small-music).
