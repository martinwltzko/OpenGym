# Lokale OpenGym-Plugins

Eine Plugin-ZIP direkt in diesen Ordner legen. Sie erscheint nach spätestens fünf Sekunden unter
**Einstellungen → Plugins** und kann dort eingeschaltet werden. Neue Plugins sind zunächst aus.
Unterordner und ZIPs ohne gültige `plugin.json` werden nicht als Plugin geladen.

`tts-dialogue.zip` ist die optionale Batch-Integration des vorhandenen Qwen3-TTS-Projekts.
Nach dem Einschalten erscheint die App unter **Audio → Plugins → Dialogue Batch**. Das Originalprojekt wird zur Laufzeit nicht benötigt.

Aufbau, Backend-/UI-Schnittstellen und Beispiel: [Plugin-Entwicklerdokumentation](../docs/plugins.md).
Quellen liegen unter `plugins/src/`; `python scripts/build-plugins.py` baut die ZIPs neu.
