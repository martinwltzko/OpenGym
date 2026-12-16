# Lokaler Textmodell-Vergleich

Gemessen am 21.10.2026 auf AMD Ryzen 7 1700, 48 GB RAM, NVIDIA RTX 3060 12 GB und Windows. Alle vier Modelle sind installiert und bleiben erhalten. Ein Wechsel des Hilfsmodell-Standards entfernt keine Gewichte.

Stand 26.10.2026: Der Katalog verwendet für LFM inzwischen Huihui-LFM2.5-1.2B-Instruct-abliterated (Q4_K_M). Die folgenden historischen LFM-Messungen beziehen sich auf das ursprüngliche LiquidAI-Modell (QAD-Q4_0). Ein erneuter Durchlauf des Skripts verwendet das jeweils aktuelle gepinnte Manifest.

## Ergebnis

| Modell und Quantisierung | Gewichte | CPU Token/s | GPU Token/s | CPU-Prozess-RAM | Titel auf CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| LFM2.5 1.2B Instruct, QAD-Q4_0 | 0,70 GB | 21,25 | 261,08 | 1,54 GB | 3,09–3,19 s |
| Ministral 3 3B Instruct 2512, Q4_K_M | 2,15 GB | 6,97 | 88,32 | 4,15 GB | 3,45–5,00 s |
| Gemma 4 E2B IT, QAT-Q4_0 | 3,35 GB | 10,94 | 83,22 | 2,82 GB | 3,06–4,66 s |
| Qwen3.5 0.8B, Q4_0 | 0,56 GB | 21,47 | 166,13 | 1,34 GB | 0,99–1,80 s |

Dezimale GB. RAM ist der gemessene Working Set des CPU-Prozesses nach den kurzen Aufgaben, kein garantierter Maximalbedarf. Insbesondere bei Gemmas großen, nur teilweise angesprochenen Embeddingtabellen ist die Dateigröße größer als dieser Working Set. Betriebssystem-Dateicache, andere OpenGym-Prozesse und GPU-Speicher sind darin nicht vollständig enthalten. Größere Kontexte und andere Eingaben verändern den Bedarf.

**Vorläufige Auswahl:** LFM bleibt der dauerhaft geladene Helfer für Titel. Es bot in diesen Aufgaben passende deutsche Titel und die höchste GPU-Ausgaberate. Qwen3.5 ist die kleinste Alternative und war bei den CPU-Titelaufgaben schneller, traf deren Sprache und Spezifität jedoch weniger zuverlässig. Gemma ist eine weitere brauchbare Alternative. Ministral bleibt ebenfalls verfügbar; sein höherer CPU-Speicherbedarf und niedrigerer Durchsatz passen hier weniger gut zum Hintergrunddienst. Daraus folgt keine allgemeine Rangliste der Modellqualität.

Nur das gewählte Hilfsmodell bleibt auf der CPU geladen. Schnelle Chatantworten verwenden einen separaten GPU-Kontext, der bei Wechsel oder Leerlauf wieder freigegeben wird. Titel laufen ohne Agent-Werkzeuge außerhalb des GPU-Auftragsplatzes. Chat und Coding behalten ihre getrennte Modellauswahl.

## Kleiner Funktionstest

Drei deutsche Konversationen wurden betitelt: Jahreszeiten, eine Berghütte bei Sonnenuntergang und ein Python-CSV-Fehler. Beispielausgaben nach der Titelbereinigung:

- LFM: „Jahreszeiten Erklärung“, „Berghütte bei Sonnenuntergang“, „Fehlerbehebung CSV in Python“. Rohausgaben enthielten teilweise Überschriften und weitere Zeilen; die Anwendung bereinigt diese.
- Ministral: „Erdachsenneigung erklärt“, „Sonnenuntergangs-Hütte im Berglicht“, „Fehler-CSV-Laden prüfen“.
- Gemma: „Jahreszeiten Erklärung“, „Bildidee Berghütte Sonnenuntergang“, „Python CSV Fehlerbehebung“.
- Qwen: „Earth's axial tilt causes the seasons.“, „Bildbeschreibung“, „Python-Fehler bei CSV-Eingabe“. Die erste Ausgabe wechselte die Sprache, die zweite blieb sehr allgemein.

Eine strukturierte Extraktion verlangte ausschließlich `{"intent":"image","width":512,"height":768}`. LFM, Gemma und Qwen lieferten das erwartete JSON ohne Markdown. Ministral lieferte einen Markdown-Codeblock und `intent: {image: true}`. Das zählt in diesem strikten Einzeltest als Fehler; eine Aussage über allgemeine Tool-Fähigkeiten lässt sich daraus nicht ableiten. Weitere deutsche Erklärungen waren lesbar; eine umfassende Faktenprüfung oder ein Zensurtest wurde nicht durchgeführt.

Ein zusätzlicher Test über die laufende OpenGym-API prüfte einen temporären LFM-Chat: gestreamte Antwort, automatisch erzeugter Titel, kein SQLite-Eintrag und derselbe CPU-Helferprozess nach einem normalen Modellwechsel. Die kurze GPU-Antwort erreichte dort etwa 241 Token/s.

## Verfahren und Grenzen

Native Laufzeit: llama.cpp b11786, CUDA 12.4. Jeweils 4096 Kontexttoken, vier CPU-Threads, Temperatur 0,1 und deaktivierter Thinking-Modus. CPU nutzt keine CUDA-Geräte und läuft mit niedriger Prozesspriorität. GPU lagert alle Modellschichten aus. Pro Modell und Gerät lief nur ein Testprozess; ein bereits warmer LFM-Helfer blieb daneben im Leerlauf. Während eines Teils des Vergleichs lief der begrenzte Modelldownload weiter. Dies ist ein Alltagstest auf dem vorhandenen PC, keine isolierte Labor-Messung.

Die Ausgaberate stammt aus den llama.cpp-Timings einer deutschen Erklärung mit maximal 320 Ausgabetoken. Tokenizer und tatsächliche Antwortlängen unterscheiden sich; Token/s sind daher kein identischer Maßstab für Wörter/s. Modellladen ist separat erfasst: GPU-Kontexte benötigten etwa 3,5 s (LFM), 5,1 s (Ministral), 6,9 s (Gemma) und 4,4 s (Qwen). Lange Eingaben, Kontextaufbau und Last anderer Anwendungen benötigen zusätzliche Zeit. Bei einem früheren separaten LFM-Test wurden rund 26 CPU-Token/s gemessen; diese Schwankung zeigt die Grenzen eines einzelnen Durchlaufs.

Reproduktion im OpenWeights-Root mit der privaten Python-Laufzeit:

```powershell
& '.\inference\MOSS\runtime\cpython-3.12.14-windows-x86_64-none\python.exe' tests/compare_text_models.py --model lfm --model ministral --model gemma --model qwen
```

Vorher laufende Modellaufträge abschließen. Der Test startet lokale native Worker und kann GPU sowie CPU auslasten. Er führt keine Coding-Agenten aus und schreibt keine Chatverläufe. Messdaten und synthetische Antworten werden unter `data/logs/text-comparison-*.json` gespeichert und nicht ins Repository übernommen. SHA-256 und Revisionen stehen in den jeweiligen Manifesten unter `inference/LLM/`.

## Quellen der Gewichte

- [LiquidAI LFM2.5 GGUF](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF), LFM Open License 1.0.
- [Mistral Ministral 3 3B GGUF](https://huggingface.co/mistralai/Ministral-3-3B-Instruct-2512-GGUF), Apache 2.0.
- [Google Gemma 4 E2B QAT GGUF](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf), Apache 2.0.
- [ggml-org Qwen3.5 0.8B GGUF](https://huggingface.co/ggml-org/Qwen3.5-0.8B-GGUF), Apache 2.0.
