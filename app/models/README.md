# Modelladapter

`data/models.json` ist die zentrale Konfiguration für Bilder, Bildbearbeitung, Chat/Coding, Sprache, Musik und Soundeffekte. Pfade beziehen sich auf den OpenWeights-Ordner. Konstruktoren dürfen keine Modellgewichte laden.

`registry.py` bindet eine Fähigkeit an einen Anbieter. `adapters.py` erzeugt konkrete Engines, `contracts.py` beschreibt ihre Schnittstellen. Dienste und HTTP-Routen arbeiten mit diesen Bindungen. Die gemeinsame Warteschlange besitzt den GPU-Platz und den Abbruch. Audio läuft in einem kurzlebigen Prozess; dessen Python-Umgebung kann andere Bibliotheksversionen enthalten als die übrigen Modelle.

## Ein vorhandenes Modell austauschen

1. Gewichte in einen eigenen Unterordner des passenden Modellpakets legen.
2. In `data/models.json` den Anbieter kopieren, eine neue ID und Bezeichnung vergeben und seine `settings` anpassen.
3. OpenGym öffnen: **Einstellungen → Modelle → Konfiguration neu einlesen**. Ein laufender Auftrag muss zuerst beendet werden. Alternativ OpenGym neu starten. Kompatible lokale Gewichte können dort auch über **Modell hinzufügen** registriert werden.
4. Ein Standardmodell festlegen und bei Bedarf in jeder App ein anderes installiertes Modell auswählen. Wartende Aufträge behalten die bei ihrer Einreihung gewählten Parameter und ihren Anbieter.

Nur lokale Open-Weights-Adapter sind erlaubt. Remote-Adapter, Inferenz-Endpunkte und API-Schlüssel in Modellkonfigurationen werden abgewiesen. `config/models.default.json` ist die Vorlage für eine neue Installation; `data/models.json` enthält die persönliche Konfiguration und wird nicht ins Git-Repository übernommen.

Einstellungen der mitgelieferten Adapter:

| Adapter | Einstellungen |
| --- | --- |
| `moss` | `weights`: Verzeichnis eines kompatiblen MOSS-Modellpakets |
| `qwen_image` | `port` optional; `model_files`: `dit`, `encoder`, `vae` sind Dateinamen relativ zu ComfyUIs jeweiligen Modellordnern |
| `llama_cpp` | `manifest_path`: eigener Pfad relativ zu OpenWeights; `settings`: optionale llama.cpp-Laufzeiteinstellungen |
| `qwen_tts` | `model_paths`: optionale lokale Verzeichnisse für `preset`, `design`, `clone` |
| `audio` | `family`, `package`, `weights`, `output`, `max_duration`, `steps`; ACE-Step zusätzlich `diffusion_model`, `language_model` |

Chat-Manifeste verwenden dasselbe Format wie `LLM/model-manifest.json`: Modellname, GGUF-Datei, Größe und SHA-256. `destination` ist relativ zum Manifest. Die benachbarte `installation-ready.json` bestätigt mit `model_sha256` die vorher geprüfte Datei. Geeignete Chatvorlage und Tool-Unterstützung sind für OpenCode erforderlich.

Gleiche Architektur bedeutet nicht automatisch kompatible Gewichte. Eine andere Modellfamilie erhält eine neue Factory in `adapters.py` und einen Adapter nach `contracts.py`; Oberfläche, HTTP-API und Auftragsverwaltung bleiben bestehen. Die Sprachkontakte und Bildparameter entsprechen den Fähigkeiten der derzeit installierten Familien.

## Stable Audio später erweitern

Der jetzige Installer installiert ausschließlich **Small SFX**, **Small Music** und **ACE-Step Turbo**. Medium wird nicht heruntergeladen.

Bei einem späteren bewussten Wechsel kann `Audio/Install.bat --medium` Medium zusätzlich installieren. Danach den Small-Anbieter in der JSON-Konfiguration kopieren, `weights` auf `Audio/Stable-Audio/models/medium` und die Bezeichnung anpassen. `family` bleibt `stable_audio`; die Registry muss dafür nicht geändert werden. Medium auf dieser Windows/RTX-3060-Konfiguration anschließend separat testen.

## Ausgaben und Lebensdauer

- WAV und genau eine gleichnamige JSON-Datei mit Endung `.meta` liegen flach unter `outputs/Stable-Audio` bzw. `outputs/ACE-Step`.
- Die Metadaten enthalten Anbieter-ID, Gewichtsrevision, Seed, Prompt, Einstellungen, Samplingrate und Laufzeit.
- Öffnen von Tabs, Bibliotheken oder Modelllisten lädt keine Gewichte.
- Audio-Worker werden nach jedem Auftrag beendet, einschließlich CUDA-Kontext; beim Abbruch wird auch der zugehörige Windows-Prozessbaum beendet.
- Andere Modellprozesse werden vor dem Wechsel des GPU-Auftrags freigegeben; die bestehende Freigabe nach 60 Sekunden bleibt erhalten.
