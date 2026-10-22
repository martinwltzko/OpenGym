# Colibri in OpenGym

Portable Runtime: [JustVugg/colibri v2.0.0](https://github.com/JustVugg/colibri/releases/tag/v2.0.0).
Runtime, Launcher und passende Backends werden als zusammengehörige offizielle Release-Archive
mit SHA-256-Prüfung installiert. Gewichte liegen getrennt unter `models/` oder an einem ausdrücklich
verknüpften lokalen Pfad. Es gibt keine Cloud-Inferenz.

## Installation

Unter **Einstellungen → Modelle** lässt sich Laya installieren oder ein vorhandener
DeepSeek-V4-Ordner verknüpfen. Der Dateibrowser erlaubt bei Colibri auch externe lokale Laufwerke.
Die Runtime kann dort separat installiert werden. Bestehende Standards bleiben unverändert.

Alternativ mit OpenGyms privatem Python:

```powershell
inference/MOSS/runtime/cpython-3.12.14-windows-x86_64-none/python.exe inference/Colibri/install.py --target laya
```

Der Installer lädt sequenziell mit **625.000 Bytes/s (5 Mbit/s)**, setzt `.part`-Downloads fort und
prüft Dateigrößen sowie die veröffentlichten Prüfsummen. Andere OpenGym-Installer werden über den
gemeinsamen Download-Slot koordiniert. Vorhandene abweichende fertige Gewichte werden nicht überschrieben.

`--target runtime` installiert nur die Infrastruktur. Dieser Installer lädt DeepSeek nicht herunter,
kopiert, konvertiert oder verschiebt es nicht. Sein externer Download bleibt unabhängig. Die gepinnten Manifeste
verhindern, dass ein unvollständiger 48-Shard-Download als installiert angezeigt wird.

Ein ausdrücklich gewünschter DeepSeek-Download lässt sich separat fortsetzen:

```powershell
inference/MOSS/runtime/cpython-3.12.14-windows-x86_64-none/python.exe inference/Colibri/download_deepseek.py --directory E:/Models/DeepSeek-V4-Flash-0731 --rate 8000000
```

Dieser Aufruf lädt aus der gepinnten Hugging-Face-Revision sequenziell mit maximal **8 MB/s**.
Vorhandene vollständige Dateien bleiben erhalten; `.part`-Dateien werden fortgesetzt und nach dem
Download anhand von Größe und SHA-256 geprüft. Vorhandene fertige Dateien werden nur anhand ihrer
Größe übersprungen. Abweichende Dateien werden nicht gelöscht oder überschrieben. Der Fortschrittsstatus
liegt unter `data/monitoring/deepseek-transfer.json`; Inferenz wird dadurch nicht gestartet.

Verbindungsaufbau und Stillstand haben Zeitlimits von 30 bzw. 90 Sekunden. Nach einem
Übertragungsfehler werden bis zu sechs Versuche ab der inzwischen tatsächlich gespeicherten
Byteposition unternommen; Teil-Dateien bleiben auch nach endgültigem Fehlschlag erhalten.
Der Status wird während des Transfers alle zehn Sekunden aktualisiert und nennt Prozess,
Datei, Versuch und empfangene Bytes. Unter Windows wird die Länge offener Teil-Dateien direkt
ermittelt, weil Verzeichnisangaben während des Schreibens veraltet sein können.

## Modelle und Verhalten

- **Laya:** Englisches Entscheidungsmodell mit `decision`-Fähigkeit. Kein Chatmodell und kein Ersatz
  für das kleine Instruct-Modell. Der Funktionstest stellt eine neutrale Zuordnungsfrage über
  `/v1/systemone` und zeigt Ergebnis sowie Zeit in den Einstellungen.
- **DeepSeek V4 Flash:** `chat`-Fähigkeit und OpenCode-kompatibler lokaler Gateway. Anfangs 24 GB
  RAM-Budget, 4.096 Kontext-Tokens und 8 CPU-Threads; für weitere Verknüpfungen im Dialog einstellbar.
  Das RAM-Budget ist ein Planungswert, kein vom Betriebssystem erzwungenes Limit. Vor dem Laden
  prüft Colibris Doctor zusätzlich Checkpoint-Struktur und verfügbaren Speicher.
- Die offizielle Windows-Basisruntime enthält den Vulkan-Pfad. OpenGym nutzt Vulkan bei vorhandenem
  Treiber und sonst CPU. Der separate CUDA-Zusatz dieses Releases liefert **keine**
  `coli_cuda_dsv4.dll`; OpenGym fordert diese deshalb nicht an und behauptet keine DeepSeek-CUDA-Prüfung.
  `backend: "cpu"` in den lokalen Adaptereinstellungen erzwingt CPU.
- Colibri-V4 unterstützt keine erzwungene JSON-Grammatik. Instruct-Bildanfragen verwenden hier die
  JSON-Anweisung im Prompt und dieselbe strikte serverseitige Validierung wie andere Textmodelle.
  Fehlerhafte Antworten starten keinen Bildauftrag; ein kleines Instruct-Modell bleibt für diese
  kurzen Aufgaben die sparsamere Wahl.
- Das RAM-Hilfsmodell bleibt unabhängig. Colibri lädt erst bei einem Auftrag. Abbruch und Beenden
  schließen den Windows-Job samt Gateway und nativem Kindprozess; reguläre Inaktivität gibt den Worker frei.
- Worker binden ausschließlich an zufällige Loopback-Ports und verwenden pro Prozess einen zufälligen
  Zugriffsschlüssel. Proxy-Einstellungen werden für lokale HTTP-Anfragen ignoriert. Cluster- und
  Modellspiegel-Variablen werden nicht aus der Umgebung übernommen.
- Persistente V4-KV-Checkpoints und Nutzungsverlauf im Modellordner sind ausgeschaltet. Runtime-Cache,
  Diagnose und Logs bleiben unter `inference/Colibri/` beziehungsweise `data/`.

## Prüfung auf diesem PC

Laya wurde mit dem vollständigen offiziellen Checkpoint über den nativen Colibri-Gateway geprüft:
Die Rechnungsfrage wurde korrekt `billing` zugeordnet; der erste Aufruf einschließlich Kaltstart
dauerte etwa 3,5 Sekunden. Der Worker wurde danach freigegeben. Zusätzlich bestehen isolierte Tests
für Streaming, Abbruch, Loopback-Bindung, Queue, Vollständigkeit und Übersetzungen.

Der vollständige DeepSeek-Checkpoint lädt noch. **Ein erfolgreicher Laya-Test bestätigt nicht die
Geschwindigkeit oder Qualität des großen DeepSeek-Modells.** Diese Prüfung folgt nach Download-Ende.
Der offizielle synthetische Tiny-Checkpoint erlaubt vorab einen Vergleich der nativen DeepSeek-Engine
mit unabhängigen Transformers-Referenztokens. Dieser Test bestand auf CPU und auf der RTX 3060 über
Vulkan sowohl Teacher Forcing als auch greedy Decode token-genau. Der Vulkan-Log bestätigt dabei
die aktive RTX 3060, Dense Chain und Expert Tier. Das ersetzt den vollständigen Hardwaretest ebenfalls nicht.

Quellen: [DeepSeek-V4-Engine](https://github.com/JustVugg/colibri/blob/v2.0.0/docs/deepseek-v4.md),
[Laya](https://github.com/JustVugg/colibri/blob/v2.0.0/docs/laya.md),
[API](https://github.com/JustVugg/colibri/blob/v2.0.0/docs/api.md).
