# OpenGym Backlog

## Colibri als lokale Inferenz-Runtime

Status: am 22.10.2026 auf ausdrücklichen Folgewunsch integriert. Laya ist installiert und nativ
geprüft. Der vollständige DeepSeek-Test wartet weiterhin auf den externen Download.
Details: [Colibri-Integration](../inference/Colibri/README.md).

Der Nutzer lädt aktuell DeepSeek V4-Flash separat nach `E:/Models/DeepSeek-V4-Flash-0731`.
Der Ordner enthält einen Safetensors-Index mit 48 vorgesehenen Modell-Shards. Die genannte
Restlaufzeit von etwa zehn Stunden ist eine Schätzung des Nutzers, kein bestätigter Abschlusszeitpunkt.

### Geplanter Umfang

- Colibri als austauschbaren lokalen Adapter hinter der bestehenden Modellabstraktion anbinden.
  Vorher die konkrete Colibri-Version, Modellarchitektur, Gewichtsformate und Hardware-Unterstützung
  anhand der offiziellen Quellen und der tatsächlich heruntergeladenen Konfiguration prüfen.
- Vorhandene Gewichte am externen Pfad verwenden können, ohne sie automatisch zu verschieben,
  zu duplizieren, zu konvertieren oder zu löschen. Bestehende Modelle bleiben erhalten.
- Runtime und Infrastruktur unter `inference/`, Adapter unter `app/models/`; Modellwahl pro App bzw.
  Gespräch. Keine Cloud-Inferenz und keine Änderung der bestehenden Standardmodelle beim Einbau.
- Gemeinsame Queue, Abbruch, Ladezustand, Ressourcenmonitor und Speicherfreigabe integrieren.
  Das kleine CPU-Hilfsmodell soll weiterhin unabhängig verfügbar bleiben.
- Erst nach vollständigem DeepSeek-Download dessen Funktions- und Geschwindigkeitstest ausführen.
  Die stündliche Download-Kontrolle bleibt eine lesende Überwachung.

Die stündliche Download-Kontrolle gehört zur lokalen Codex-Automation. Persönliche Messstände und
Hilfsskripte liegen ignoriert unter `data/monitoring/` und werden nicht ins Repository gepusht.

## Lokale Spracheingabe für Chat und Coding

Status: vorgemerkt am 21.10.2026. Noch nicht implementiert oder installiert.

### Ziel

Gesprochenen Text vom Desktop oder Handy direkt in das Nachrichtenfeld übernehmen. Alle Audiodaten, Transkripte und Modellberechnungen bleiben auf dem PC mit OpenGym. Die Bedienung orientiert sich an komfortablen Diktier-Apps wie Wispr Flow.

### Geplanter Ablauf

1. Mikrofonknopf im normalen Chat und Coding-Chat antippen.
2. Aufnahme mit sichtbarem Zustand, Dauer sowie Stoppen und Verwerfen.
3. Lokales Speech-to-Text-Modell erzeugt ein Transkript. Laufende Transkription ist wünschenswert, abhängig vom Hardwaretest.
4. Text im Nachrichtenfeld prüfen und bearbeiten. Optional kann das lokale Hilfsmodell Satzzeichen setzen und Füllwörter entfernen; Bedeutung und Codebezeichner müssen erhalten bleiben.
5. Erst ein ausdrückliches Senden startet die Chatantwort oder den Coding-Auftrag.

### Modell und technische Einbindung

- Erster Kandidat: **Mistral Voxtral Mini 4B Realtime 2602**, lokale Open Weights unter Apache 2.0, unter anderem mit Deutsch und Englisch. Neuere lokale Varianten vor der Umsetzung erneut prüfen.
- Vor der Auswahl auf Ryzen 7 1700, 48 GB RAM und RTX 3060 12 GB testen: Erkennungsqualität bei Deutsch, Englisch und gemischten Codebezeichnern, Latenz, RAM/VRAM, Startzeit und Verhalten bei Hintergrundgeräuschen.
- Bei zu hohem Ressourcenbedarf einen kleineren lokalen ASR-Adapter vergleichen. Keine Cloud-Transkription; Wispr Flow dient als UX-Referenz.
- Eigene Fähigkeit `speech_to_text` hinter der Modellabstraktion; Installation über den Modellkatalog und Auswahl pro App. Gewichte unter `models/`, Runtime und Adapter unter `inference/` bzw. `app/models/`.
- Bestehende Aufnahme- und Audio-Normalisierung für Safari/M4A sowie WebM wiederverwenden. Mikrofonfreigabe und sichere Browser-Kontexte (localhost bzw. Tailscale-HTTPS) berücksichtigen.
- GPU-Zugriff mit der gemeinsamen Auftragsverwaltung koordinieren. Keine Kollision mit Bild-, Audio- oder Coding-Inferenz. Das kleine CPU-Hilfsmodell soll geladen bleiben; das ASR-Modell wird nach Gebrauch wieder freigegeben, sofern es nicht ausdrücklich anders konfiguriert ist.
- Aufnahmen standardmäßig nur vorübergehend verarbeiten und bei Verwerfen, Abbruch und Abschluss bereinigen. Temporäre Chats dürfen dadurch keine dauerhaften Audio- oder Textdateien hinterlassen.

### Abnahmekriterien

- Funktioniert im Desktop-Browser und in der auf dem iPhone gespeicherten Web-App.
- Transkripte bleiben vor dem Senden editierbar. Aufnahme und Erkennung lassen sich abbrechen.
- Ein falsch erkanntes Wort löst niemals automatisch einen Coding-Auftrag aus.
- Keine Audioübertragung an externe Inferenzdienste; nach Modellinstallation offline nutzbar.
- Verständliche Zustände für Laden, Aufnehmen, Transkribieren, fehlende Mikrofonfreigabe und belegte GPU; konsistente deutsche und englische Texte.
- Speicher wird nach Abbruch und regulärem Abschluss zuverlässig freigegeben.

### Quellen zur späteren Umsetzung

- [Voxtral Mini 4B Realtime: offizielles Modell](https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602)
- [Mistral: Voxtral Transcribe 2 und Realtime](https://mistral.ai/news/voxtral-transcribe-2/)
- [Wispr Flow: Cloud-Verarbeitung und bekannte Einschränkungen](https://docs.wisprflow.ai/articles/4048537120-what-to-expect-from-flow-accuracy-and-known-limitations)
