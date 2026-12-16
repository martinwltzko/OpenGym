# OpenGym

## Auf einem neuen PC starten

1. Dieses Git-Repository klonen oder `OpenGym-source.zip` in einen eigenen Ordner entpacken.
2. Im entpackten Ordner ein Terminal öffnen und `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Setup.ps1` ausführen. Das richtet privates Python, Pakete und den Tray-Starter ein. Downloads laufen nacheinander mit höchstens **8 MB/s**. Nach einer Unterbrechung denselben Befehl erneut ausführen.
3. Unter **Einstellungen → Modelle** das gewünschte Modell mit **Installieren** laden. Gewichte sind im Repository nicht enthalten. Für Stable Audio unter **Zugänge** einen eigenen Hugging-Face-Read-Token hinterlegen und die verlinkte Modellfreigabe selbst akzeptieren.
4. Danach genügt **OpenGym.exe**. Optional unter **Einstellungen → Verbindung** Tailscale einschalten und den QR-Code fürs Handy anzeigen.

Voraussetzungen: Windows 10/11 x64, aktueller NVIDIA-Treiber, ausreichend freier Speicher. Diese Installation wurde auf RTX 3060 mit 12 GB VRAM und 48 GB RAM geprüft. Andere Geräte benötigen passende Modellgrößen. Der Installer setzt kein globales Python oder CUDA-Toolkit auf. Tailscale ist optional und auf neuen Installationen zunächst ausgeschaltet; die Anmeldung erfolgt in der offiziellen Tailscale-App. Das Handy muss mit demselben Tailnet verbunden sein.

Das Repository enthält Anwendung, Adapter, Installer und Standardkonfiguration. Gewichte, Laufzeitumgebungen, Tokens, Chats, Stimmenprofile, Ausgaben und Projektdateien werden durch `.gitignore` ausgeschlossen. Tokens sind auf dem jeweiligen PC mit Windows DPAPI verschlüsselt und werden nicht mitgeschickt. `scripts/Setup.ps1 -CheckOnly` prüft die Voraussetzungen ohne Downloads, `scripts/Setup.ps1 -NoStart` installiert ohne Serverstart.

**OpenGym.exe** startet das Studio ohne Konsolenfenster im Hintergrund und zeigt das OpenGym-Symbol im Windows-Infobereich (gegebenenfalls unter dem Pfeil für ausgeblendete Symbole). Ein Linksklick öffnet die Web-App im Standardbrowser. Rechtsklick → **Beenden** stoppt Studio, Warteschlange und Modellprozesse. Ein zweiter EXE-Start öffnet die vorhandene Instanz. Tailscale wird beim Start automatisch für den bestehenden Handy-Zugang aktiviert; beim Beenden bleiben Tailscale und andere Anwendungen verbunden.

Die EXE bleibt neben `run.py` im OpenWeights-Ordner und verwendet dessen private Laufzeitumgebungen. Administratorrechte sind nicht nötig. Für die Kommandozeile öffnen `scripts/start.ps1` bzw. `OpenGym.exe --open` zusätzlich den Browser; `scripts/stop.ps1` beendet Studio und Tray. Quellcode: `app/desktop/`; neu bauen mit `scripts/build-desktop.ps1` und dem vorhandenen Windows-.NET-Framework-Compiler. Desktop-Logs liegen unter `data/logs/`.

- PC: http://127.0.0.1:7861/
- Handy-Adresse und QR-Code: **Einstellungen → Verbindung**

Der PC muss eingeschaltet und das Handy mit Tailscale verbunden bleiben. Falls Tailscale eine Anmeldung braucht, bleibt OpenGym lokal erreichbar. Danach den Starter erneut öffnen.

## Oberfläche

Die Navigation bietet **Spaces**, **Bilder** (Erstellen, Bearbeiten), **Chat** (Chats, Coding), **Audio** (Stimme, Musik, Soundeffekte) und **Plugins**. Plugins erscheinen als App-Icons in einem Raster; die Filter **Bilder / Chat / Audio** liegen auf dem Desktop darüber und mobil in der schwebenden Glas-Pille über den fünf Hauptbereichen. **Spaces** bündelt die Ausgaben nach Medientyp.

**Gespräche:** Chat und Coding öffnen einen eigenen Bildschirm mit festem Kopf, lesbaren Nachrichten und einer Eingabe am unteren Rand. Nur der Verlauf scrollt. Mobil blenden sich die beiden Navigationsleisten beim Öffnen aus; der Zurück-Pfeil führt zur Gesprächs- bzw. Projektliste und blendet sie wieder ein. Ein Tipp auf den Titel öffnet die Modellwahl und alle vorhandenen Gesprächs- bzw. Projektoptionen. Antwortlänge und Kreativität liegen im Chat-Menü; Projektordner, Dateien und ein neues Coding-Gespräch im Projekt-Menü. Die Ansicht passt sich an die sichtbare Fläche über der Bildschirmtastatur an. Mobil fügt Return einen Zeilenumbruch ein; gesendet wird über den Senden-Button. Am Desktop bleibt Enter zum Senden erhalten.

Die konfigurierte **Kontextgröße** erscheint im Gesprächskopf, unter der Modellwahl und in der Projektliste. Sie folgt dem gewählten Modell; das Rollenspiel zeigt für Erzähl-, Instruct- und Gedächtnis-Modell jeweils das passende Fenster. Bei residenten Hilfsmodellen unterscheiden sich Chat- und Hintergrund-Kontext. Das ist die tatsächlich eingerichtete Token-Grenze, keine Angabe zur momentanen Auslastung oder zum theoretischen Maximum des Modells.

Im Chat-Titelmenü können Bildanfragen aktiviert und ein separates lokales Instruct- und Bildmodell gewählt werden. Ausdrückliche Bildwünsche starten einen Auftrag in der gemeinsamen Queue und erscheinen als Bilder im Gespräch. **Plugins → Chat → Rollenspiel** ergänzt Szenario, Figuren und eine JSON-Erinnerung pro Gespräch; beim Verlassen wird diese durch das gewählte Gedächtnis-Modell komprimiert. Aktivieren unter **Einstellungen → Plugins**. Bilder aus einem Gespräch werden in Spaces automatisch in einer eigenen Gruppe gesammelt; Ausgabeordner bleiben flach. Details: [Plugin-Dokumentation](docs/plugins.md).

**Rollenspiel-Setup:** Zuerst jede Figur einzeln mit Name, Aussehen und Persönlichkeit beschreiben.
Für jede Figur lässt sich optional ein eigenes Referenzbild erzeugen. Danach folgen die initiale
Szene und die Modellwahl. Entwürfe werden gespeichert und lassen sich später fortsetzen; Figuren,
Beschreibungen und Referenzen bleiben im Gesprächsmenü bearbeitbar. Die Figurenbeschreibungen
bleiben auch nach einer Gedächtniskomprimierung im Kontext.

Bei einer Bildanfrage wählt das Instruct-Modell die sichtbaren Figuren aus dem gespeicherten Cast.
MOSS erzeugt die Szene; sind fertige Referenzbilder der gewählten Figuren vorhanden, setzt Qwen Image
deren Identitäten anschließend in die Szene ein. Nur das fertige Bild erscheint im Chat und in Spaces.
Interne MOSS-Bilder werden danach entfernt; bei PIN-Schutz werden sie vor dem ersten Schreiben
verschlüsselt. Qwen verarbeitet die Referenzen und seine Zwischenresultate ausschließlich im RAM.
Bis zu neun Figurenreferenzen werden pro Durchgang verwendet, weitere in folgenden Durchgängen.
Figurenreferenzen gehören zum Gespräch und werden beim Löschen mit entfernt.

Das Löschen eines normalen Chats oder Rollenspiels entfernt nach einer Bestätigung auch sämtliche
in diesem Gespräch erzeugten Bilder vom Datenträger, einschließlich Spaces und Chat-Kopien.
Bei Rollenspielen wird außerdem das JSON-Gedächtnis gelöscht. Eigene laufende Aufgaben werden gestoppt.

**PIN-Schutz:** Im Titelmenü kann ein einzelner normaler Chat oder ein Rollenspiel samt Bildern geschützt werden. Verlauf, Metadaten, Bilder, Thumbnails und Rollenspiel-Gedächtnis liegen dann verschlüsselt auf dem Datenträger. Die PIN bleibt im Browser; Bilder werden dort entschlüsselt. Jedes Gerät muss selbst entsperren, die Freigabe gilt 15 Minuten und endet beim Neuladen. Für lokale KI-Antworten benötigt der PC den Gesprächsschlüssel vorübergehend im RAM. Das ist keine Zero-Knowledge-Verschlüsselung gegenüber dem Inferenz-PC. Vergessene PINs können nicht wiederhergestellt werden. Details: [Datenschutz und Verschlüsselung](docs/PRIVACY.md).

**Colibri:** Unter **Einstellungen → Modelle** Laya als kleines lokales Entscheidungsmodell installieren
oder einen vorhandenen DeepSeek-V4-Safetensors-Ordner verknüpfen. Auch externe lokale Laufwerke sind
möglich. Downloads werden auf Vollständigkeit geprüft; unvollständige Gewichte werden nicht geladen.
Der Funktionstest läuft über die gemeinsame Warteschlange und gibt seinen Worker anschließend frei.
Details und Grenzen: [Colibri](inference/Colibri/README.md).

Das mobile Studio-Menü verwendet ein Drei-Punkte-Icon. Ein Benachrichtigungspunkt zeigt aktive oder wartende Aufträge an; das Menü enthält Warteschlange, Ressourcenmonitor und Einstellungen. Der schwebende Auftragsbalken entfällt auf dem Handy. Im Gespräch bleibt das Menü im Chatkopf erreichbar.

**Einstellungen → Darstellung** bietet Deutsch/Englisch sowie Hell, Dunkel und System. Sprache und Farbschema werden pro Browser gespeichert; System folgt dem Gerät auch bei späteren Änderungen. Prompts und eigene Inhalte bleiben unverändert. Apps und Plugins verwenden dieselbe Palette. Die Glasnavigation, Dialoge und Bereichswechsel haben kurze Übergänge; bei aktivierter Systemeinstellung für reduzierte Bewegung entfallen die Animationen. Scrollpositionen bleiben beim Wechsel zwischen Bereichen erhalten.

**Einstellungen → Regler:** Für Schritte, Prompt-Stärke, Kreativität, Audiodauer und Tempo lassen sich bevorzugte Reglerbereiche pro Browser speichern oder zurücksetzen. Der exakte Wert bleibt direkt eingebbar; die Bildanzahl hat Plus/Minus-Tasten. Ein engerer Reglerbereich verändert keine bereits eingestellten Werte. Die zulässigen Grenzen des gewählten Modells gelten weiterhin.

Das Einstellungsfenster behält beim Tabwechsel dieselbe Höhe; längere Inhalte scrollen innerhalb des gewählten Tabs.

**Plugins:** ZIP-Pakete in `plugins/` ablegen und unter **Einstellungen → Plugins** einschalten. Das mitgelieferte `tts-dialogue.zip` ergänzt **Plugins → Audio → Dialogue Batch** für Pixel Crushers CSV / ChatMapper XML, Stimmen je Figur, Variablen, Wiederverwendung vorhandener Takes und ZIP-Export. Die Integration verwendet OpenGyms Modellwahl, Warteschlange und Styling. Neue Installationen aktivieren Plugins erst auf Wunsch. Aufbau und öffentliche Backend-/UI-Schnittstelle: [Plugin-Dokumentation](docs/plugins.md). Die bearbeitbaren Quellen liegen unter `plugins/src/`.

Dialogue Batches lassen sich über den Papierkorb nach einmaliger Bestätigung löschen. Laufende oder wartende Batches müssen zuerst gestoppt werden. Gelöscht werden der Batch und seine ausschließlich dafür gespeicherten Importkopien und Exporte; die ursprüngliche CSV/XML-Datei und von anderen Batches verwendete Dateien bleiben erhalten.

Coding-Projekte lassen sich über den Papierkorb in Liste oder Projektansicht entfernen, mobil auch mit Wischen nach links und einmaliger Bestätigung. OpenGym entfernt den Eintrag und seinen Coding-Verlauf. Der Projektordner und seine Dateien bleiben erhalten. Ein laufender Coding-Auftrag im betreffenden Projekt muss vorher gestoppt werden.

**Music/Sound:** Stable Audio 3 Small SFX, Small Music und ACE-Step 1.5 Turbo. Beschreibung, Dauer und Seed; ACE-Step zusätzlich Songtext, Instrumentalmodus, Sprache, BPM und optionaler Musikplaner. Audioaufträge verwenden dieselbe Warteschlange und denselben geräteübergreifenden Abbruch wie Bilder. Die Modellwahl ist pro Auftrag möglich. Audio-Worker beenden sich nach jedem Auftrag.

Die zentrale Modellkonfiguration liegt in `data/models.json`, Adapter und Schnittstellen unter `app/models/`. **Einstellungen** sitzt auf dem Desktop unten links, mobil oben im Menü. Dort lassen sich lokale Modelle installieren, kompatible eigene Gewichte hinzufügen und Standards setzen. Jede App besitzt zusätzlich ihre eigene Auswahl installierter Modelle; die Auswahl ändert den Standard nicht. Wartende Aufträge behalten ihre Modellwahl. OpenGym unterstützt ausschließlich lokale Open-Weights-Modelle; der Hugging-Face-Token dient nur dem Download. Details: [Modelladapter](app/models/README.md), [Audio-Installation](inference/Audio/README.md). Medium ist derzeit nicht installiert.

- **Galerie:** gemeinsamer Feed oder Raster aus MOSS und Qwen Image. „Bearbeiten“ übernimmt ein Bild direkt in den Editor.
- **Erstellen:** MOSS Text zu Bild mit Größe, Format, Schritten, Seed und weiteren Einstellungen.
- **Bearbeiten:** Qwen Image mit Hauptbild und bis zu neun Referenzen; auch iPhone HEIC/HEIF, JPEG, PNG, WebP und AVIF.
- **DMs:** Gesprächsliste und Einzelchat als getrennte Ansichten. Gespeicherte Chats lassen sich während einer Generierung öffnen. Die Auswahl ist pro Browser unabhängig. „Temporär“ hält Verlauf, Bildanfragen und Sprachnachrichten ausschließlich im Arbeitsspeicher bis zum Beenden von OpenGym. Erzeugte Medien werden beim Löschen des Chats oder Beenden verworfen und erscheinen nicht in Spaces. Keine Datenbankeinträge, Exporte oder gespeicherten Prompttexte. Löschen über das Papierkorbsymbol oder mobil durch Wischen nach links und einmaliges Bestätigen; eine laufende Antwort im gelöschten Chat wird gestoppt.
- **Stimme:** kompakte Kontaktliste mit Profilbildern und Play-Ring. Ein Klick aufs Bild öffnet die Hörproben mit Sprachauswahl; ein Klick auf den Namen öffnet das Profil mit schreibgeschützter Modellkonfiguration und Sprachliste. Für die neun Standardstimmen und das Demo-Klonprofil sind jeweils zehn Sprach-Hörproben gespeichert. Neue oder geänderte Klonprofile erhalten ihre eigenen Hörproben; bestehende Dateien werden wiederverwendet. Namen und Profilbilder lassen sich bearbeiten. „Profilbild erstellen“ generiert mit Qwen Image direkt ein neues Porträt; eine eigene Bildbeschreibung ist optional.
- **Coding:** Projektliste und Projektverlauf mit OpenCode 1.19.3. Über + → **Ordner durchsuchen** einen bestehenden Projektordner auf dem PC auswählen, auch vom Handy aus. Der Ordnerbrowser bietet Laufwerke, Schnellzugriffe, Unterordner, Filter und die Navigation zurück zu übergeordneten Ordnern. „Diesen Ordner verwenden“ übernimmt den Pfad ins Projektformular. Alternativ einen Pfad eintragen oder leer lassen, um einen neuen Ordner unter `workspaces/` anzulegen. OpenCode verwendet das vorhandene Qwen lokal, führt Dateiaktionen aus und speichert seine Sitzungen lokal. Dateien lassen sich ansehen und herunterladen. Der Modellplatz, Abbruch und Ressourcenmonitor werden mit den anderen Funktionen geteilt. Netzwerkwerkzeuge, automatische Downloads, Plugins und Sprachserver sind deaktiviert; fehlende Abhängigkeiten werden gemeldet. Shellwerkzeuge können lokale Projektbefehle ausführen.

**Galerie ordnen:** Über das Ordnen-Symbol oder längeres Drücken in den Wackelmodus wechseln. Ein Bild auf ein anderes oder auf eine Gruppe ziehen. Gruppen können umbenannt werden. Das Minus entfernt ein Bild nach Bestätigung; das Minus an einer Gruppe löst sie auf und zeigt ihre Bilder wieder einzeln an. Innerhalb einer Gruppe verschiebt ↗ ein Bild zurück in die Gesamtansicht. Gruppen und Zuordnungen liegen in SQLite und gelten auf allen Geräten.

**Bild-Batches:** Unter **Bilder → Erstellen** lässt sich die Anzahl direkt auf **1 bis 100** setzen. Bilder werden speichersparend nacheinander erzeugt; jeder Batch belegt einen Warteschlangenplatz. Ab zwei Bildern werden fertige Ergebnisse sofort in einer eigenen Spaces-Gruppe gesammelt. Die Warteschlange zeigt Einzelstatus und Gesamtfortschritt. Stoppen beendet den Rest des Batches; bereits fertige Bilder bleiben erhalten. Pro Bild wird der Seed um eins erhöht, bei Bedarf mit Überlauf nach 0. Die Dateien liegen weiterhin flach unter `outputs/MOSS` bzw. beim jeweiligen Bildmodell.

**Bildreihenfolge:** Im Ordnen-Modus ein Bild oder eine Gruppe an den Rand eines anderen Eintrags ziehen; die markierte Kante zeigt die Einfügeposition. Die Mitte gruppiert weiterhin Bilder. Alternativ die Pfeilbuttons unter jedem Eintrag verwenden, auch mobil oder per Tastatur. Die Reihenfolge wird in SQLite gespeichert und zwischen Geräten geteilt, getrennt für die Gesamtansicht und jede Gruppe. Neue Bilder erscheinen zuerst; die vorhandene manuelle Reihenfolge bleibt erhalten.

**Audio in Spaces:** Music, Sound Effects und Sprache lassen sich ebenfalls gruppieren, umbenennen, aus Gruppen herausnehmen oder nach Bestätigung löschen. Zum Ziehen die Kopfzeile einer Aufnahme verwenden, mobil zuerst länger gedrückt halten oder **Ordnen** wählen. Gruppen bleiben innerhalb des jeweiligen Medientyps. Das Auflösen einer Gruppe behält alle Dateien. Gespeicherte Stimmen-Hörproben gehören zum Kontaktprofil und werden hier nicht als normale Aufnahmen gelöscht.

**Thumbnails:** Nur ein Klick auf das Bildsymbol am ausgewählten Asset erstellt ein Thumbnail. Bilder erhalten eine verkleinerte WebP-Vorschau; bei Audio erzeugt das gewählte installierte lokale Bildmodell ein KI-Cover über die gemeinsame Warteschlange. Mehrfachklicks duplizieren laufende Aufträge nicht. Thumbnails liegen unter `outputs/thumbnails/`, ihre Zuordnung in SQLite. KI-Cover erscheinen zusätzlich als normale Bilder im Output des Bildmodells. Sprachausgaben übernehmen automatisch das vorhandene Profilbild ihres Sprechers; ein manuell erstelltes Cover hat Vorrang. Der Sprache-Tab lässt sich über Sprecherchips mit Profilbild und Namen filtern, auch innerhalb von Gruppen. Ohne passendes Profilbild bleibt das Sprachsymbol sichtbar; es wird kein Bild automatisch generiert.

Auf dem Handy sitzt die Navigation unten, auf dem PC in der Seitenleiste. Der Ressourcenmonitor zeigt CPU, RAM, GPU und VRAM des gesamten PCs und aktualisiert sich alle zwei Sekunden.

**Energie:** Unter **Einstellungen → Energie** den Stromtarif in €/kWh und optional eine geschätzte zusätzliche Leistungsaufnahme des übrigen PCs in Watt eintragen. OpenGym erfasst die von `nvidia-smi` gemeldete GPU-Leistungsaufnahme während eines Modellauftrags, einschließlich des Modellladens, und berechnet daraus Energie und Kosten. Die Erfassung läuft serverseitig auch ohne geöffneten Browser; Ergebnisse je Auftrag liegen lokal in `data/energy.sqlite3`.

Die Energiewerte sind eine Schätzung aus Stichproben, keine Messung des gesamten PCs an der Steckdose. Gleichzeitig laufende GPU-Anwendungen fließen in die GPU-Werte ein. Der zusätzliche PC-Verbrauch ist ein eigener Schätzwert. Fehlende Messwerte und Lücken in der Erfassung werden ausgewiesen; sie gelten nicht als gemessener Nullverbrauch.

**Stimme aufnehmen:** Über + ein Profil anlegen oder im Profil „Neue Referenz aufnehmen“ wählen. 3–30 Sekunden aufnehmen, anhören und „Aufnahme verwenden“ auswählen. Den tatsächlich gesprochenen Referenztext eintragen; „Vorlesetext einsetzen“ bietet einen Text zum Ablesen. Die Aufnahme kann direkt für Voice Cloning genutzt, als neues Profil gespeichert oder einem vorhandenen Klonprofil als neue Referenz zugewiesen werden. Alternativ lassen sich Audiodateien hochladen. Mikrofonaufnahme benötigt localhost oder die HTTPS-Tailscale-Adresse und die Mikrofonfreigabe im Browser. Safari-Aufnahmen in M4A/MP4 und WebM/Opus werden lokal zu WAV normalisiert.

**iPhone-Startsymbol:** In Safari die HTTPS-Tailscale-Adresse öffnen und über „Teilen“ → „Zum Home-Bildschirm“ hinzufügen. OpenGym bringt ein eigenes Logo, ein Apple-Touch-Icon und ein Web-App-Manifest mit. Bei einem älteren gespeicherten Symbol den Eintrag neu hinzufügen. Original, Icon-Exporte und der verwendete Bildprompt liegen unter [`app/web/branding/`](app/web/branding/README.md).

**Bildansicht auf dem Handy:** Antippen öffnet das Original innerhalb der App im Vollbild. „Zurück“ führt zu Spaces; auch die Browser-Zurück-Taste schließt zuerst die Vorschau. Über „Teilen / Sichern“ und anschließend „Bild sichern“ im iOS-Teilen-Menü lässt sich das Original in Fotos ablegen. Die Datei wird vor dem Antippen vorbereitet; ein abgebrochenes Teilen-Menü lässt die Vorschau offen. Ohne Dateifreigabe im Browser kann das Bild direkt in der Vorschau lange gedrückt werden. Mobile Bild- und Thumbnail-Downloads öffnen ebenfalls diese Ansicht, damit die Home-Bildschirm-App nicht in einer Dateiansicht ohne Zurück landet. Am Desktop bleibt der normale Download verfügbar.

## Aufträge und Speicher

**Rollenspiel-Plugin:** Unter **Einstellungen → Plugins** aktivieren und über **Plugins → Chat → Rollenspiel** öffnen. Jedes Gespräch hat ein eigenes Szenario und getrennte Modelle für Erzählung, Instruct-Anfragen, Gedächtnis und Bilder. Bilder werden auf ausdrückliche Anfrage über die gemeinsame Warteschlange erzeugt und im Gespräch angezeigt. Beim Verlassen des Chats komprimiert ein lokaler Modellauftrag die Erinnerungen in `outputs/plugins/roleplay/<id>.memory.json`; der vollständige Verlauf bleibt in SQLite erhalten. Bei mehreren Geräten wartet die Komprimierung bis zum Schließen auf allen Geräten. Details und Plugin-Schnittstellen: [Plugin-Dokumentation](docs/plugins.md#rollenspiel-und-lokale-modellanfragen).

Es läuft genau ein Modellauftrag. Weitere **Bildgenerierungen und Bildbearbeitungen** werden in die gemeinsame Warteschlange aufgenommen und starten der Reihe nach. Die Warteschlange zeigt ab dem ersten Sampling-Schritt das aktuelle Vorschaubild samt Schrittzähler; nach Abschluss bleibt das fertige Bild sichtbar. Alle Geräte sehen denselben Fortschritt, dieselbe Sampling-Vorschau und Warteschlange und können Aufträge stoppen oder entfernen. Beim Beenden von OpenGym werden ungestartete Aufträge verworfen.

**Erledigte leeren** entfernt die abgeschlossene Warteschlangenanzeige auf allen Geräten. Bilder, Audiodateien und Chats bleiben gespeichert. Während eines laufenden Auftrags steht diese Funktion nicht zur Verfügung.

Gespeicherte Chats zu öffnen lädt kein großes Chatmodell. Qwen lädt erst beim Senden einer Nachricht; dabei erscheint ein Ladespinner. Weitere Chat- oder Sprachaufträge benötigen einen freien Modellplatz.

**Schnelles Hilfsmodell:** Huihui-LFM2.5-1.2B Instruct Abliterated (Q4_K_M, 731 MB Gewichte) ist im Modellkatalog mit einem Klick installierbar. Es bleibt für automatische Chat-Titel auf der CPU im RAM, unabhängig vom GPU-Auftrag. Der Titel entsteht nach der ersten vollständigen Antwort und wird nach drei vollständigen Antworten einmal verfeinert. Eigene Titel bleiben bestehen; temporäre Chats samt Titeln bleiben ausschließlich im RAM. Der Helfer erhält nur kurze Ausschnitte der ersten Nachrichten und besitzt keine Werkzeuge oder Dateizugriffe.

In den Chat-Einstellungen ist **LFM2.5 · Abliterated · Schnell** zusätzlich für kurze Antworten auswählbar. Dafür wird ein eigener GPU-Kontext geladen; der CPU-Helfer bleibt warm. Coding nutzt weiterhin das dafür ausgewählte größere Modell. Frühere Messungen des ursprünglichen LiquidAI-Modells (QAD-Q4_0) auf Ryzen 7 1700 / RTX 3060 ergaben etwa **26 Ausgabe-Token/s CPU**, **261 Ausgabe-Token/s GPU** und rund **1,5 GB RAM** für den CPU-Prozess bei kurzem Kontext. Diese Werte gelten nicht als Benchmark der abliterierten Q4_K_M-Variante. GPU-Laden und lange Eingaben benötigen zusätzliche Zeit. Reproduzierbarer, ausdrücklich zu startender Test: `tests/benchmark_fast_text.py`.

Die [Huihui-Variante](https://huggingface.co/huihui-ai/Huihui-LFM2.5-1.2B-Instruct-abliterated) verwendet Abliteration; einzelne Ablehnungen bleiben möglich. Das LiquidAI-Basismodell nennt Mitte 2024 als Wissensstand. Die Gewichte unterliegen der LFM Open License 1.0. Der Standard für Hilfsaufgaben ist separat unter **Einstellungen → Modelle → Hilfsmodell** konfiguriert. Modellwechsel und automatische Speicherfreigabe lassen den CPU-Helfer geladen; die ausdrücklich bestätigte Aktion **Speicher freigeben**, ein Konfigurationswechsel oder das Beenden von OpenGym geben auch ihn frei. Die nächste Titelanfrage lädt ihn bei Bedarf erneut.

**Kreatives Schreiben:** Rocinante X 12B v1 Heretic Uncensored (Q5_K_M, 8,73 GB) ergänzt Chat und Rollenspiel. Die Variante von DavidAU wurde mit Heretic abliteriert.
Das Modell wird beim Senden geladen und bei Inaktivität freigegeben; LFM bleibt der residente Helfer.
Installation und externe lokale Speicherorte sind in [der LLM-Dokumentation](inference/LLM/README.md#creative-writing) beschrieben.

Als alternative Hilfs- und Kurzchatmodelle stehen **Ministral 3 3B** (2,15 GB), **Gemma 4 E2B QAT** (3,35 GB) und **Qwen3.5 0.8B** (0,56 GB) im Katalog. Installation ändert keine Standards oder App-Auswahl. Es bleibt jeweils nur das ausgewählte Hilfsmodell im CPU-RAM. Die übrigen Modelle werden bei Bedarf geladen. Ihre Chat-Auswahl ist vom Coding-Modell getrennt.

Nach **60 Sekunden ohne laufenden oder wartenden Auftrag** beendet OpenGym die übrigen Modellprozesse und gibt deren RAM und VRAM frei. TTS beendet seinen Worker direkt nach der Ausgabe. „Speicher freigeben“ gibt ungenutzte Modelle nach Bestätigung sofort frei.

## Verzeichnisse

| Pfad | Inhalt |
| --- | --- |
| `run.py`, `scripts/` | Einstiegspunkt sowie gebündelte Setup-, Start-, Stop- und Build-Skripte |
| `OpenGym.exe`, `app/desktop/` | Hintergrundstarter, Tray-Menü und dessen Quellcode |
| `app/server.py`, `app/server_routes.py` | Flask/Waitress und Weiterleitung zum lokalen Backend |
| `app/backend.py`, `app/api.py` | Modellanbindung und JSON-API |
| `app/models/`, `data/models.json` | Austauschbare Modelladapter und zentrale Anbieter-/Fähigkeitszuordnung |
| `models/MOSS`, `models/Qwen-Image`, `models/Qwen`, `models/Qwen3-TTS`, `models/ACE-Step`, `models/Stable-Audio` | Ausschließlich Modellgewichte, Tokenizer, zugehörige Konfigurationen und Modelllizenzen |
| `data/model-manifests/` | Installations- und Integritätsbelege, getrennt von den Modellen |
| `app/audio.py`, `inference/Audio/` | Audio-Dienst und private Pakete für ACE-Step und Stable Audio |
| `app/jobs.py` | Aufträge, Warteschlange, Abbruch und automatische Speicherfreigabe |
| `app/chat.py`, `app/chat_store.py` | Gespräche, Streaming und SQLite |
| `app/coding.py` | OpenCode-Projekte, Agentaufträge und lokale Qwen-Anbindung |
| `app/project_browser.py`, `app/web/project-browser.js` | Ordnerauswahl auf dem PC über die mobile Web-App |
| `app/voice_contacts.py`, `app/voice_previews.py`, `app/gallery_groups.py` | Stimmenkontakte, Sprach-Hörproben und Galeriegruppen |
| `app/gallery.py`, `app/resources.py` | Galerie und Ressourcenmonitor |
| `app/web/` | HTML, CSS, JavaScript und lokale Icons |
| `inference/` | Gebündelte Inferenz-Backends, private Laufzeiten, Downloads, Installer und Werkzeuge; unabhängig von installierten Gewichten |
| `data/opengym.sqlite3` | Maßgebliche Chatdatenbank mit Gesprächen und Nachrichten; SQLite WAL |
| `data/energy.sqlite3` | Lokale Energiebilanz je Modellauftrag mit Messabdeckung und Kostenschätzung |
| `outputs/MOSS/`, `outputs/Qwen-Image/` | Bilder direkt als `.png` mit genau einer gleichnamigen `.meta` |
| `outputs/Qwen/` | Chat-Exporte als lesbare `.md` und vollständige `.meta` |
| `outputs/TTS/` | WAV-Dateien und gleichnamige `.meta`, einschließlich Hörproben |
| `outputs/Stable-Audio/`, `outputs/ACE-Step/` | Musik/Sound als WAV und genau eine gleichnamige `.meta`, ohne Ordner je Auftrag |
| `outputs/plugins/<plugin-id>/` | Plugin-Ausgaben, zum Beispiel Batch-WAVs, `.meta` und ZIP-Exporte |
| `plugins/`, `plugins/src/`, `docs/plugins.md` | Plugin-ZIPs, bearbeitbare Quellen und API-Dokumentation |
| `inference/TTS/voices/` | Gespeicherte Stimmenprofile und Referenzaufnahmen |
| `inference/OpenCode/` | Private Agentlaufzeit, Konfiguration, Cache und Sitzungsdatenbank |
| `workspaces/` | Neu angelegte Coding-Projekte; bestehende Projekte bleiben am gewählten Ort |
| `tests/` | Prüfungen für Chats, SQLite, Warteschlange und die Anwendung |

Vorhandene Chat-Exporte werden automatisch in SQLite übernommen. Danach bleiben die Dateien Exporte; SQLite ist die maßgebliche Speicherung. Die Oberfläche liegt unter `app/web/`. Gestartet wird ausschließlich über die zentralen Setup-/Start-/Stop-Dateien; alte Modell-Starter und ersetzte Kompatibilitätsskripte wurden entfernt. Das Studio startet auch ohne installierte Modellgewichte.

## Modelle und Installation

Chat: **Huihui-Qwen3.8-27B-abliterated**, UD-Q4_K_XL, 17,38 GB, Apache 2.0. Vom Herausgeber als unzensierte Variante angeboten; einzelne Ablehnungen bleiben möglich. OpenGym fügt keinen Inhaltsfilter hinzu. Gemessen auf RTX 3060 12 GB, Ryzen 7 1700 und 48 GB RAM: etwa **2,3–2,4 generierte Tokens/s** bei kurzen deutschen Antworten. Kontext: 16.384 Tokens.

Bilder: MOSS-Image SFT und Qwen-Image 2.1. Stimme: die drei vorhandenen Qwen3-TTS-1.7B-Modelle. TTS samt Python und Werkzeugen liegt unter `inference/TTS/`; das ursprüngliche Projekt wird nicht benötigt oder verändert.

Kein globales Python, Ollama oder CUDA-Toolkit wird installiert. Zum Teilen der Anwendung das Quell-Repository bzw. Quell-ZIP verwenden und auf dem Ziel-PC Setup starten. Ein vollständiger Ordnerumzug einschließlich eigener Dateien ist ebenfalls möglich; Tailscale-Zugang und geschützte Download-Tokens müssen auf dem anderen PC neu eingerichtet werden.

Die Modell-Installer setzen Downloads fort und prüfen die Gewichte. Downloads laufen nacheinander mit einem gemeinsamen Limit von **8 MB/s** (`inference/MOSS/download-settings.json`). Die normale Modellnutzung läuft lokal und offline.

OpenCode wird bei Bedarf mit `inference/OpenCode/install.ps1` lokal installiert. Der Installer lädt ausschließlich das gepinnte offizielle Windows-Archiv mit maximal 8 MB/s und prüft SHA-256. Beim Umzug auf einen anderen PC müssen registrierte externe Projektpfade neu ausgewählt werden.

Modellinformationen und Lizenzen: [LLM](inference/LLM/README.md), [MOSS](inference/MOSS/README.md), [Qwen-Image](inference/Qwen-Image/README.md), [TTS](inference/TTS/README.md).

Sprachnachrichten und Sprecherbilder in Chat und Rollenspiel: [Anleitung](docs/CHAT-VOICE.md).
