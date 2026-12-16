/* Local UI language only. Prompts, conversations, filenames and model identifiers
   never pass through the dictionary. Plugins can opt in with OpenGymI18n.t(). */
(() => {
  'use strict';
  const entries = `
Ordner samt Inhalt löschen|Ordner samt Inhalt löschen|Delete folder and contents
Bilder auswählen|Bilder auswählen|Choose images
Ein eigener Auftrag pro Bild · bis zu 20 Bilder|Ein eigener Auftrag pro Bild · bis zu 20 Bilder|One separate request per image · up to 20 images
Bearbeitungsmodell|Bearbeitungsmodell|Editing model
Prompt für alle Bilder|Prompt für alle Bilder|Prompt for all images
Zufälliger Seed pro Bild|Zufälliger Seed pro Bild|Random seed per image
Bilder einreihen|Bilder einreihen|Queue images
Bilder und Ergebnisse|Bilder und Ergebnisse|Images and results
Zum Beispiel: Verwandle die Szene in eine winterliche Landschaft.|Zum Beispiel: Verwandle die Szene in eine winterliche Landschaft.|For example: Turn the scene into a winter landscape.
Jedes Bild wird einzeln mit demselben Prompt bearbeitet. Originale bleiben erhalten.|Jedes Bild wird einzeln mit demselben Prompt bearbeitet. Originale bleiben erhalten.|Each image is edited separately with the same prompt. Originals are preserved.
Bitte zuerst ein lokales Bearbeitungsmodell installieren.|Bitte zuerst ein lokales Bearbeitungsmodell installieren.|Install a local image editing model first.
Entscheidungen|Entscheidungen|Decisions
Modellordner|Modellordner|Model folder
Runtime installieren|Runtime installieren|Install runtime
Ordner verknüpfen|Ordner verknüpfen|Link folder
Funktionstest|Funktionstest|Run test
RAM-Budget · GB|RAM-Budget · GB|RAM budget · GB
Kontext · Tokens|Kontext · Tokens|Context · tokens
CPU-Threads|CPU-Threads|CPU threads
Verknüpfung entfernen|Verknüpfung entfernen|Remove link
Download unvollständig|Download unvollständig|Download incomplete
Runtime fehlt|Runtime fehlt|Runtime missing
Modellkonfiguration prüfen|Modellkonfiguration prüfen|Check model configuration
Modellordner verknüpfen oder Laya aus dem Katalog installieren.|Modellordner verknüpfen oder Laya aus dem Katalog installieren.|Link a model folder or install Laya from the catalogue.
Vorhandenen lokalen Safetensors-Ordner verknüpfen. Kein automatischer Download oder Umbau der Gewichte.|Vorhandenen lokalen Safetensors-Ordner verknüpfen. Kein automatischer Download oder Umbau der Gewichte.|Link an existing local Safetensors folder. Weights are not downloaded or converted automatically.
Englisches Entscheidungsmodell. Testet lokale Optionen, schreibt keine Chatantworten.|Englisches Entscheidungsmodell. Testet lokale Optionen, schreibt keine Chatantworten.|English decision model. Tests local choices; does not generate chat replies.
Colibri liest vorhandene Safetensors direkt. Externe lokale Laufwerke sind erlaubt; es werden keine Gewichte verschoben oder heruntergeladen.|Colibri liest vorhandene Safetensors direkt. Externe lokale Laufwerke sind erlaubt; es werden keine Gewichte verschoben oder heruntergeladen.|Colibri reads existing Safetensors directly. External local drives are supported; weights are not moved or downloaded.
Colibri-Installation eingereiht · 5 Mbit/s.|Colibri-Installation eingereiht · 5 Mbit/s.|Colibri installation queued · 5 Mbit/s.
Colibri-Test abgeschlossen.|Colibri-Test abgeschlossen.|Colibri test completed.
Colibri prüft die lokalen Gewichte …|Colibri prüft die lokalen Gewichte …|Colibri is checking the local weights …
Laya prüft die Optionen …|Laya prüft die Optionen …|Laya is evaluating the options …
Test bestanden|Test bestanden|Test passed
Antwort prüfen|Antwort prüfen|Check response
Test eingereiht|Test eingereiht|Test queued
Test läuft …|Test läuft …|Test running …
Test fehlgeschlagen|Test fehlgeschlagen|Test failed
Test abgebrochen|Test abgebrochen|Test cancelled
Test unterbrochen|Test unterbrochen|Test interrupted
Rollenspiel|Rollenspiel|Roleplay
Neues Rollenspiel|Neues Rollenspiel|New roleplay
Geschichten mit eigenem JSON-Gedächtnis, Instruct-Anfragen und Bildern im Gespräch.|Geschichten mit eigenem JSON-Gedächtnis, Instruct-Anfragen und Bildern im Gespräch.|Stories with JSON memory, instruct requests and images in the conversation.
Erinnerungen werden komprimiert …|Erinnerungen werden komprimiert …|Compacting memory …
Erinnerungen gespeichert.|Erinnerungen gespeichert.|Memory saved.
Instruct-Modell arbeitet …|Instruct-Modell arbeitet …|Instruct model is working …
Instruct-Modell|Instruct-Modell|Instruct model
Bildmodell|Bildmodell|Image model
Bildqualität|Bildqualität|Image quality
Standard · 1024 px · 50 Schritte|Standard · 1024 px · 50 Schritte|Standard · 1024 px · 50 steps
Kompakt · 768 px · 50 Schritte|Kompakt · 768 px · 50 Schritte|Compact · 768 px · 50 steps
Entwurf · 512 px · 20 Schritte|Entwurf · 512 px · 20 Schritte|Draft · 512 px · 20 steps
Bildanfragen erlauben|Bildanfragen erlauben|Allow image requests
Temporäre Medien fertig. Nur im Arbeitsspeicher verfügbar.|Temporäre Medien fertig. Nur im Arbeitsspeicher verfügbar.|Temporary media ready. Available only in memory.
Anfragen speichern|Anfragen speichern|Save request settings
Nur auf ausdrücklichen Bildwunsch. In temporären Chats bleiben Bilder und Sprachnachrichten nur im Arbeitsspeicher.|Nur auf ausdrücklichen Bildwunsch. In temporären Chats bleiben Bilder und Sprachnachrichten nur im Arbeitsspeicher.|Only for explicit image requests. Images and voice notes in temporary chats stay only in memory.
Bild öffnen|Bild öffnen|Open image
Bild eingereiht|Bild eingereiht|Image queued
Bild wird erzeugt …|Bild wird erzeugt …|Generating image …
Bildanfrage fehlgeschlagen|Bildanfrage fehlgeschlagen|Image request failed
Antwort entsteht …|Antwort entsteht …|Writing a reply …
Gespräch|Gespräch|Conversation
Nachricht schreiben …|Nachricht schreiben …|Write a message …
Nachricht schreiben.|Nachricht schreiben.|Write a message.
Starte oben rechts einen neuen Chat.|Starte oben rechts einen neuen Chat.|Start a new chat at the top right.
Hilfsmodell|Hilfsmodell|Assistant model
Hilfsmodell bereit|Hilfsmodell bereit|Assistant model ready
Dauerhaft im RAM|Dauerhaft im RAM|Kept in RAM
Hilfsmodell wird bei Bedarf geladen|Hilfsmodell wird bei Bedarf geladen|Assistant model loads when needed
Hilfsmodell noch nicht installiert. Einstellungen → Modelle → LFM2.5.|Hilfsmodell noch nicht installiert. Einstellungen → Modelle → LFM2.5.|Assistant model not installed. Settings → Models → LFM2.5.
Dauerhaft im CPU-RAM für Chat-Titel; GPU für kurze Antworten. Wissensstand: Mitte 2024.|Dauerhaft im CPU-RAM für Chat-Titel; GPU für kurze Antworten. Wissensstand: Mitte 2024.|Kept in CPU RAM for chat titles; GPU for quick replies. Knowledge cutoff: mid-2024.
Projekt-Einstellungen|Projekt-Einstellungen|Project settings
OpenGym-Einstellungen|OpenGym-Einstellungen|OpenGym settings
Thumbnail-Modell wird geladen …|Thumbnail-Modell wird geladen …|Loading thumbnail model …
Thumbnail gespeichert.|Thumbnail gespeichert.|Thumbnail saved.
Thumbnail-Erstellung unterbrochen.|Thumbnail-Erstellung unterbrochen.|Thumbnail creation interrupted.
Thumbnail nicht verfügbar.|Thumbnail nicht verfügbar.|Thumbnail unavailable.
Thumbnail-Bild nicht verfügbar.|Thumbnail-Bild nicht verfügbar.|Thumbnail image unavailable.
Thumbnail-Verzeichnis nicht verfügbar.|Thumbnail-Verzeichnis nicht verfügbar.|Thumbnail directory unavailable.
Asset nicht verfügbar.|Asset nicht verfügbar.|Asset unavailable.
Bitte zuerst ein lokales Bildmodell installieren.|Bitte zuerst ein lokales Bildmodell installieren.|Install a local image model first.
Ohne Stimmprofil|Ohne Stimmprofil|No voice profile
Bildreihenfolge|Bildreihenfolge|Image order
Nach vorne verschieben|Nach vorne verschieben|Move earlier
Nach hinten verschieben|Nach hinten verschieben|Move later
Zum Sortieren an den Rand ziehen. Die Mitte gruppiert Bilder. Alternativ die Pfeiltasten am Bild verwenden.|Zum Sortieren an den Rand ziehen. Die Mitte gruppiert Bilder. Alternativ die Pfeiltasten am Bild verwenden.|Drag to an edge to reorder, or to the centre to group images. You can also use the arrow buttons on each image.
Ungültige Bildreihenfolge.|Ungültige Bildreihenfolge.|Invalid image order.
Das Bild oder die Gruppe ist nicht mehr verfügbar.|Das Bild oder die Gruppe ist nicht mehr verfügbar.|The image or group is no longer available.
Image|Bilder|Image
Voice|Stimme|Voice
Music|Musik|Music
Sound|Soundeffekte|Sound
Sound Effects|Soundeffekte|Sound effects
Galerie|Galerie|Gallery
Erstellen|Erstellen|Create
Erstellen ↗|Erstellen ↗|Create ↗
Bearbeiten|Bearbeiten|Edit
Chats|Chats|Chats
Stimme|Stimme|Voice
Stimmen|Stimmen|Voices
Musik|Musik|Music
Soundeffekte|Soundeffekte|Sound effects
Bilder|Bilder|Images
Bildbearbeitung|Bildbearbeitung|Image editing
Chat & Coding|Chat & Coding|Chat & coding
Sprache|Sprache|Language
Alle|Alle|All
Lokal|Lokal|Local
Einstellungen|Einstellungen|Settings
Darstellung|Darstellung|Appearance
Farbschema|Farbschema|Colour scheme
System|System|System
Hell|Hell|Light
Dunkel|Dunkel|Dark
Gilt für diesen Browser. System folgt der Einstellung deines Geräts.|Gilt für diesen Browser. System folgt der Einstellung deines Geräts.|Applies to this browser. System follows your device setting.
Oberflächensprache|Oberflächensprache|Interface language
Gilt für diesen Browser. Prompts und Inhalte bleiben unverändert.|Gilt für diesen Browser. Prompts und Inhalte bleiben unverändert.|Applies to this browser. Prompts and content stay unchanged.
Schließen|Schließen|Close
Abbrechen|Abbrechen|Cancel
Löschen|Löschen|Delete
Speichern|Speichern|Save
Fertig|Fertig|Done
Verwenden|Verwenden|Use
Aktualisieren|Aktualisieren|Refresh
Zurück|Zurück|Back
Entfernen|Entfernen|Remove
Öffnen|Öffnen|Open
Auswählen …|Auswählen …|Select …
Bild erstellen|Bild erstellen|Create image
Bild bearbeiten|Bild bearbeiten|Edit image
Deine Idee|Deine Idee|Your idea
Modell|Modell|Model
Größe|Größe|Size
Format|Format|Aspect ratio
Draft · 512|Entwurf · 512|Draft · 512
Medium · 768|Mittel · 768|Medium · 768
Full · 1024|Hoch · 1024|Full · 1024
Preview · 768|Vorschau · 768|Preview · 768
Standard · 1024|Standard · 1024|Standard · 1024
Detailed · 1280|Detailreich · 1280|Detailed · 1280
Large · 1536|Groß · 1536|Large · 1536
Feineinstellungen|Feineinstellungen|Advanced settings
Schritte|Schritte|Steps
Wähle einen aufsteigenden Bereich innerhalb der Modellgrenze.|Wähle einen aufsteigenden Bereich innerhalb der Modellgrenze.|Choose an increasing range within the model limits.
Prompt-Stärke|Prompt-Stärke|Prompt strength
Negative Beschreibung|Negative Beschreibung|Negative prompt
Anzahl|Anzahl|Count
Bis zu 100 Bilder, nacheinander erzeugt. Mehrere Bilder landen gemeinsam in einer Spaces-Gruppe.|Bis zu 100 Bilder, nacheinander erzeugt. Mehrere Bilder landen gemeinsam in einer Spaces-Gruppe.|Up to 100 images, generated one at a time. Multiple images are saved together in a Spaces group.
Bitte eine ganze Bildanzahl zwischen 1 und 100 wählen.|Bitte eine ganze Bildanzahl zwischen 1 und 100 wählen.|Choose a whole number of images between 1 and 100.
Zufälligen Seed verwenden|Zufälligen Seed verwenden|Use a random seed
Wenn dein PC gerade arbeitet, kommt dein Bild automatisch in die Warteschlange.|Wenn dein PC gerade arbeitet, kommt dein Bild automatisch in die Warteschlange.|Images are added to the queue while your PC is busy.
Ein Anfang für deine nächste Idee|Ein Anfang für deine nächste Idee|Ideas to get started
Gewächshaus im Wald ↗|Gewächshaus im Wald ↗|Greenhouse in the forest ↗
Ein Poster gestalten ↗|Ein Poster gestalten ↗|Design a poster ↗
Ein kleines Gewächshaus im moosigen Wald, warmes Licht in der Abenddämmerung …|Ein kleines Gewächshaus im moosigen Wald, warmes Licht in der Abenddämmerung …|A small greenhouse in a mossy forest, warm light at dusk …
Optional: Was soll nicht im Bild sein?|Optional: Was soll nicht im Bild sein?|Optional: What should be left out of the image?
Foto auswählen|Foto auswählen|Choose a photo
Auch iPhone HEIC / HEIF · bis zu 10 Bilder|Auch iPhone HEIC / HEIF · bis zu 10 Bilder|Includes iPhone HEIC / HEIF · up to 10 images
Was möchtest du verändern?|Was möchtest du verändern?|What would you like to change?
Mach daraus einen verschneiten Wintermorgen. Behalte das Motiv und die Komposition bei.|Mach daraus einen verschneiten Wintermorgen. Behalte das Motiv und die Komposition bei.|Turn this into a snowy winter morning. Keep the subject and composition.
Ausgabegröße|Ausgabegröße|Output size
Das erste Bild ist die Leinwand. Weitere Referenzen kannst du als <image2>, <image3> usw. im Text ansprechen.|Das erste Bild ist die Leinwand. Weitere Referenzen kannst du als <image2>, <image3> usw. im Text ansprechen.|The first image is the canvas. Refer to additional images as <image2>, <image3>, and so on in your prompt.
Deine Fotos bleiben auf diesem PC. Die ursprünglichen Bilder bleiben erhalten.|Deine Fotos bleiben auf diesem PC. Die ursprünglichen Bilder bleiben erhalten.|Photos stay on this PC. Original images are preserved.
Nachrichten|Nachrichten|Messages
Neues Gespräch|Neues Gespräch|New conversation
Keine Gespräche|Keine Gespräche|No conversations
Starte oben rechts einen neuen Chat mit Qwen.|Starte oben rechts einen neuen Chat mit Qwen.|Start a new chat with Qwen using the button above.
Nachricht an Qwen senden.|Nachricht an Qwen senden.|Send a message to Qwen.
Nachricht an Qwen …|Nachricht an Qwen …|Message Qwen …
Nachricht an Qwen|Nachricht an Qwen|Message Qwen
Nachricht senden|Nachricht senden|Send message
Temporär|Temporär|Temporary
Chat ohne gespeicherten Verlauf|Chat ohne gespeicherten Verlauf|Chat without saved history
Temporär · Verlauf wird beim Beenden von OpenGym verworfen.|Temporär · Verlauf wird beim Beenden von OpenGym verworfen.|Temporary · History is discarded when OpenGym closes.
Gespräch löschen?|Gespräch löschen?|Delete conversation?
Gespräch löschen|Gespräch löschen|Delete conversation
Gespräche|Gespräche|Conversations
Zurück zur Gesprächsliste|Zurück zur Gesprächsliste|Back to conversations
Neuen Chat beginnen|Neuen Chat beginnen|Start a new chat
Gespräch herunterladen|Gespräch herunterladen|Download conversation
Nachrichten mit Qwen|Nachrichten mit Qwen|Messages with Qwen
Dein lokaler Chat|Dein lokaler Chat|Your local chat
Modell wird geladen …|Modell wird geladen …|Loading model …
Qwen wird geladen …|Qwen wird geladen …|Loading Qwen …
Qwen schreibt …|Qwen schreibt …|Qwen is typing …
Stoppen|Stoppen|Stop
Als Sprache ↗|Als Sprache ↗|Read aloud ↗
Chat-Einstellungen|Chat-Einstellungen|Chat settings
Antwortlänge|Antwortlänge|Response length
Kurz|Kurz|Short
Standard|Standard|Standard
Lang|Lang|Long
Ausführlich|Ausführlich|Detailed
Kreativität|Kreativität|Creativity
Projekt|Projekt|Project
Projekte|Projekte|Projects
Projekt hinzufügen|Projekt hinzufügen|Add project
Zurück zur Projektliste|Zurück zur Projektliste|Back to projects
Projektdateien ansehen|Projektdateien ansehen|View project files
Projektordner|Projektordner|Project folder
Coding-Verlauf|Coding-Verlauf|Coding history
Coding-Auftrag|Coding-Auftrag|Coding task
Coding-Auftrag senden|Coding-Auftrag senden|Send coding task
Nachricht an OpenCode …|Nachricht an OpenCode …|Message OpenCode …
Name|Name|Name
Mein Projekt|Mein Projekt|My project
Vorhandener Ordner auf diesem PC|Vorhandener Ordner auf diesem PC|Existing folder on this PC
Leer lassen, um einen neuen Ordner unter OpenWeights/workspaces anzulegen.|Leer lassen, um einen neuen Ordner unter OpenWeights/workspaces anzulegen.|Leave empty to create a folder under OpenWeights/workspaces.
Projekt auswählen|Projekt auswählen|Choose project
Projektdateien|Projektdateien|Project files
Datei herunterladen ↗|Datei herunterladen ↗|Download file ↗
Datei auswählen.|Datei auswählen.|Select a file.
Neues Coding-Gespräch|Neues Coding-Gespräch|New coding conversation
Noch keine Projekte|Noch keine Projekte|No projects yet
Über + einen Projektordner auswählen.|Über + einen Projektordner auswählen.|Choose a project folder using the + button.
Datei erstellen|Datei erstellen|Create file
Datei bearbeiten|Datei bearbeiten|Edit file
Dateien ändern|Dateien ändern|Modify files
Datei lesen|Datei lesen|Read file
Dateien suchen|Dateien suchen|Find files
Inhalt suchen|Inhalt suchen|Search content
Befehl ausführen|Befehl ausführen|Run command
OpenCode arbeitet …|OpenCode arbeitet …|OpenCode is working …
Abgeschlossen|Abgeschlossen|Completed
Gestoppt|Gestoppt|Stopped
Fehlgeschlagen|Fehlgeschlagen|Failed
Unterbrochen|Unterbrochen|Interrupted
Coding mit OpenCode|Coding mit OpenCode|Coding with OpenCode
Projekt auswählen und einen Auftrag senden.|Projekt auswählen und einen Auftrag senden.|Choose a project and send a task.
Projekt entfernen?|Projekt entfernen?|Remove project?
Ordner durchsuchen|Ordner durchsuchen|Browse folders
Übergeordneten Ordner öffnen|Übergeordneten Ordner öffnen|Open parent folder
Dieser PC|Dieser PC|This PC
Ordnerpfad|Ordnerpfad|Folder path
Ordner filtern|Ordner filtern|Filter folders
Versteckte Ordner anzeigen|Versteckte Ordner anzeigen|Show hidden folders
Ordner|Ordner|Folders
Diesen Ordner verwenden|Diesen Ordner verwenden|Use this folder
Zurück zum Projekt|Zurück zum Projekt|Back to project
Keine passenden Ordner.|Keine passenden Ordner.|No matching folders.
Keine Unterordner.|Keine Unterordner.|No subfolders.
Laufwerk oder Schnellzugriff auswählen|Laufwerk oder Schnellzugriff auswählen|Choose a drive or shortcut
Ordner auswählen|Ordner auswählen|Choose folder
Sprachausgabe|Sprachausgabe|Text to speech
Stimmenmodus|Stimmenmodus|Voice mode
Vorhandene Stimme|Vorhandene Stimme|Preset voice
Stimme beschreiben|Stimme beschreiben|Describe a voice
Stimme aus Aufnahme|Stimme aus Aufnahme|Voice from recording
Automatisch|Automatisch|Automatic
Deutsch|Deutsch|German
Englisch|Englisch|English
Französisch|Französisch|French
Spanisch|Spanisch|Spanish
Italienisch|Italienisch|Italian
Portugiesisch|Portugiesisch|Portuguese
Chinesisch|Chinesisch|Chinese
Japanisch|Japanisch|Japanese
Koreanisch|Koreanisch|Korean
Russisch|Russisch|Russian
Dein Text|Dein Text|Your text
Was soll deine Stimme sagen?|Was soll deine Stimme sagen?|What should the voice say?
Stimme & Sprechweise|Stimme & Sprechweise|Voice & delivery
Warm, ruhig und natürlich. Mit einem leichten Lächeln.|Warm, ruhig und natürlich. Mit einem leichten Lächeln.|Warm, calm and natural. With a hint of a smile.
Gespeicherte Stimme|Gespeicherte Stimme|Saved voice
Neue Stimme aus Aufnahme|Neue Stimme aus Aufnahme|New voice from recording
Referenzaufnahme|Referenzaufnahme|Reference recording
Was wird in der Aufnahme gesagt?|Was wird in der Aufnahme gesagt?|What is said in the recording?
Profilname|Profilname|Profile name
Zum Beispiel: Meine Erzählstimme|Zum Beispiel: Meine Erzählstimme|For example: My narrator voice
Geklonte Stimme speichern|Geklonte Stimme speichern|Save cloned voice
Sprache erzeugen|Sprache erzeugen|Generate speech
Hörprobe der ausgewählten Stimme|Hörprobe der ausgewählten Stimme|Selected voice preview
Hörproben für alle Stimmen erstellen|Hörproben für alle Stimmen erstellen|Generate previews for all voices
Stimmenprofil hinzufügen|Stimmenprofil hinzufügen|Add voice profile
Stimme suchen|Stimme suchen|Search voices
Zurück zur Stimmenliste|Zurück zur Stimmenliste|Back to voices
Stimmenprofil|Stimmenprofil|Voice profile
Name und Profilbild bearbeiten|Name und Profilbild bearbeiten|Edit name and profile photo
Stimmenprofil ansehen|Stimmenprofil ansehen|View voice profile
Unterstützte Sprachen|Unterstützte Sprachen|Supported languages
Unterstützte Sprachen, schreibgeschützt|Unterstützte Sprachen, schreibgeschützt|Supported languages, read only
Aufnahme speichern als|Aufnahme speichern als|Save recording as
Neues Stimmenprofil|Neues Stimmenprofil|New voice profile
Hörprobe|Hörprobe|Voice preview
Hörproben|Hörproben|Voice previews
Hörprobe schließen|Hörprobe schließen|Close preview
Hörprobe wird vorbereitet …|Hörprobe wird vorbereitet …|Preparing preview …
Sprach-Hörprobe|Sprach-Hörprobe|Voice preview
Fehlende Hörproben erstellen|Fehlende Hörproben erstellen|Generate missing previews
Stimme verwenden|Stimme verwenden|Use voice
Stimmenkontakt|Stimmenkontakt|Voice contact
Profilbild hochladen|Profilbild hochladen|Upload profile photo
Profilbild erstellen|Profilbild erstellen|Generate profile photo
Bildbeschreibung (optional)|Bildbeschreibung (optional)|Image description (optional)
Zum Beispiel: eine Frau mit kurzen dunklen Haaren, pastellgrüner Hintergrund|Zum Beispiel: eine Frau mit kurzen dunklen Haaren, pastellgrüner Hintergrund|For example: a woman with short dark hair, pastel green background
Mit Qwen Image erstellen|Mit Qwen Image erstellen|Generate with Qwen Image
Keine passende Stimme.|Keine passende Stimme.|No matching voice.
Geklonte Stimme|Geklonte Stimme|Cloned voice
Konfiguration|Konfiguration|Configuration
Modellstimme|Modellstimme|Model voice
Gespeicherte Referenzaufnahme|Gespeicherte Referenzaufnahme|Saved reference recording
Gesprochener Referenztext|Gesprochener Referenztext|Reference transcript
Neue Referenz aufnehmen|Neue Referenz aufnehmen|Record a new reference
Bildbeschreibung anpassen|Bildbeschreibung anpassen|Adjust image description
Profil aktualisieren|Profil aktualisieren|Update profile
Stimmenprofil speichern|Stimmenprofil speichern|Save voice profile
Stimme aufnehmen|Stimme aufnehmen|Record voice
Für diese Sprache wird eine eigene Hörprobe benötigt.|Für diese Sprache wird eine eigene Hörprobe benötigt.|A separate preview is needed for this language.
Mikrofonaufnahme|Mikrofonaufnahme|Microphone recording
3–30 Sekunden|3–30 Sekunden|3–30 seconds
Aufnehmen|Aufnehmen|Record
Neu aufnehmen|Neu aufnehmen|Record again
Deine Mikrofonaufnahme|Deine Mikrofonaufnahme|Your microphone recording
Aufnahme verwenden|Aufnahme verwenden|Use recording
Verwerfen|Verwerfen|Discard
Oder Audiodatei auswählen|Oder Audiodatei auswählen|Or choose an audio file
Sprich den eingetragenen Text oder ergänze danach, was du gesagt hast.|Sprich den eingetragenen Text oder ergänze danach, was du gesagt hast.|Read the text below or enter what you said afterwards.
Vorlesetext einsetzen|Vorlesetext einsetzen|Insert sample text
Profilbild (optional)|Profilbild (optional)|Profile photo (optional)
Mikrofonzugriff anfragen …|Mikrofonzugriff anfragen …|Requesting microphone access …
Aufnahme läuft|Aufnahme läuft|Recording
Aufnahme wird vorbereitet …|Aufnahme wird vorbereitet …|Preparing recording …
Aufnahme ausgewählt|Aufnahme ausgewählt|Recording selected
Aufnahme bereit|Aufnahme bereit|Recording ready
Audiomodus|Audiomodus|Audio mode
Beschreibung|Beschreibung|Description
Regen auf einem Blechdach, fernes Donnergrollen …|Regen auf einem Blechdach, fernes Donnergrollen …|Rain on a tin roof, distant rumbling thunder …
Warmer Jazz mit Klavier, Kontrabass und sanften Drums …|Warmer Jazz mit Klavier, Kontrabass und sanften Drums …|Warm jazz with piano, double bass and soft drums …
Dauer in Sekunden|Dauer in Sekunden|Duration in seconds
Tempo · BPM|Tempo · BPM|Tempo · BPM
Songtext|Songtext|Lyrics
Musikplaner verwenden|Musikplaner verwenden|Use music planner
Der zusätzliche Sprachmodell-Schritt plant die Komposition und braucht mehr Zeit.|Der zusätzliche Sprachmodell-Schritt plant die Komposition und braucht mehr Zeit.|An additional language-model step plans the composition and takes more time.
Zufällig|Zufällig|Random
Audio erzeugen|Audio erzeugen|Generate audio
Audio einreihen|Audio einreihen|Queue audio
Aufnahmen|Aufnahmen|Recordings
Installiert · wird beim Erzeugen geladen|Installiert · wird beim Erzeugen geladen|Installed · loads when generating
Installation läuft …|Installation läuft …|Installing …
Modelle werden geladen …|Modelle werden geladen …|Loading models …
Installation angehalten|Installation angehalten|Installation paused
Audio wird installiert|Audio wird installiert|Installing audio
Unter Einstellungen → Modelle fortsetzen.|Unter Einstellungen → Modelle fortsetzen.|Continue in Settings → Models.
Laufzeit wird installiert|Laufzeit wird installiert|Installing runtime
WAV herunterladen|WAV herunterladen|Download WAV
Metadaten|Metadaten|Metadata
Noch keine Aufnahmen.|Noch keine Aufnahmen.|No recordings yet.
Modellverwaltung|Modellverwaltung|Model management
Status|Status|Status
Bereit|Bereit|Ready
Kein aktiver Auftrag.|Kein aktiver Auftrag.|No active task.
Modelle freigegeben|Modelle freigegeben|Models unloaded
Modelle arbeiten|Modelle arbeiten|Models working
Warteschlange ansehen →|Warteschlange ansehen →|View queue →
Ressourcenmonitor|Ressourcenmonitor|Resource monitor
GPU-Werte momentan nicht verfügbar.|GPU-Werte momentan nicht verfügbar.|GPU metrics are currently unavailable.
Gesamter PC · aktualisiert alle 2 Sekunden|Gesamter PC · aktualisiert alle 2 Sekunden|Entire PC · updates every 2 seconds
Speicher freigeben|Speicher freigeben|Release memory
Modelle jetzt freigeben|Modelle jetzt freigeben|Unload models now
Speicher freigeben?|Speicher freigeben?|Release memory?
Warteschlange|Warteschlange|Queue
GETEILT AUF ALLEN GERÄTEN|GETEILT AUF ALLEN GERÄTEN|SHARED ACROSS DEVICES
AKTUELL|AKTUELL|CURRENT
Aktuellen Auftrag stoppen|Aktuellen Auftrag stoppen|Stop current task
Wird gestoppt …|Wird gestoppt …|Stopping …
Warteschlange leer|Warteschlange leer|Queue is empty
Erledigte leeren|Erledigte leeren|Clear completed
Vorschau erscheint nach dem ersten Schritt.|Vorschau erscheint nach dem ersten Schritt.|Preview appears after the first step.
Live-Vorschau|Live-Vorschau|Live preview
Fertiges Bild|Fertiges Bild|Finished image
Galerie öffnen|Galerie öffnen|Open gallery
Fertiges generiertes Bild|Fertiges generiertes Bild|Finished generated image
Live-Vorschau der laufenden Bildgenerierung|Live-Vorschau der laufenden Bildgenerierung|Live preview of image generation
Bild schließen|Bild schließen|Close image
Generiertes Bild|Generiertes Bild|Generated image
Bild laden|Bild laden|Download image
Metadaten herunterladen|Metadaten herunterladen|Download metadata
In die Gesamtansicht verschieben|In die Gesamtansicht verschieben|Move to all items
Zur Gesamtansicht|Zur Gesamtansicht|Back to all items
Gruppe umbenennen|Gruppe umbenennen|Rename group
Gruppenname|Gruppenname|Group name
Gruppe auflösen|Gruppe auflösen|Dissolve group
Gruppe auflösen?|Gruppe auflösen?|Dissolve group?
Auflösen|Auflösen|Dissolve
Bild löschen?|Bild löschen?|Delete image?
Bild löschen|Bild löschen|Delete image
Bild aus Gruppe entfernen|Bild aus Gruppe entfernen|Remove image from group
Gruppe leer|Gruppe leer|Group is empty
Keine Bilder|Keine Bilder|No images
Aufnahme löschen?|Aufnahme löschen?|Delete recording?
Aufnahme löschen|Aufnahme löschen|Delete recording
Die Audiodatei und ihre Metadaten werden von diesem PC gelöscht.|Die Audiodatei und ihre Metadaten werden von diesem PC gelöscht.|The audio file and its metadata will be deleted from this PC.
Aufnahme aus Gruppe entfernen|Aufnahme aus Gruppe entfernen|Remove recording from group
Aufnahmen ordnen|Aufnahmen ordnen|Organise recordings
Bilder ordnen|Bilder ordnen|Organise images
Ordnen beenden|Ordnen beenden|Finish organising
← Neuere|← Neuere|← Newer
Ältere →|Ältere →|Older →
Modelle|Modelle|Models
Zugänge|Zugänge|Access
Verbindung|Verbindung|Connection
Standardmodelle|Standardmodelle|Default models
Modell hinzufügen|Modell hinzufügen|Add model
Jede App kann ein anderes installiertes Modell verwenden.|Jede App kann ein anderes installiertes Modell verwenden.|Each app can use a different installed model.
Konfiguration neu einlesen|Konfiguration neu einlesen|Reload configuration
Installierte Modelle|Installierte Modelle|Installed models
Modellkatalog|Modellkatalog|Model catalogue
Lokale Open Weights|Lokale Open Weights|Local open weights
Zugang für den Download lokaler Modellgewichte.|Zugang für den Download lokaler Modellgewichte.|Credentials for downloading local model weights.
Read-Token|Read-Token|Read token
Token speichern|Token speichern|Save token
Mit deinem Windows-Benutzer verschlüsselt. Der gespeicherte Token wird nicht angezeigt.|Mit deinem Windows-Benutzer verschlüsselt. Der gespeicherte Token wird nicht angezeigt.|Encrypted for your Windows account. The stored token is never displayed.
Hugging-Face-Token verwalten ↗|Hugging-Face-Token verwalten ↗|Manage Hugging Face tokens ↗
Unzensierte Modelle erlauben|Unzensierte Modelle erlauben|Allow uncensored models
Standardmäßig aus. Gilt für das ganze Studio: Chat, Rollenspiel und Bilder.|Standardmäßig aus. Gilt für das ganze Studio: Chat, Rollenspiel und Bilder.|Off by default. Applies to the whole studio: chat, roleplay and images.
Unzensierte Modelle einschalten?|Unzensierte Modelle einschalten?|Turn on uncensored models?
Diese Modelle lehnen kaum eine Anfrage ab, und OpenGym filtert ihre Ausgaben nicht. Tabu sind vor allem sexualisierte oder entwürdigende Bilder echter Personen ohne deren Einwilligung, jede sexualisierte Darstellung Minderjähriger, Täuschung und Belästigung. Vieles davon ist strafbar. Für Eingaben, Ergebnisse und deren Weitergabe bist du selbst verantwortlich.|Diese Modelle lehnen kaum eine Anfrage ab, und OpenGym filtert ihre Ausgaben nicht. Tabu sind vor allem sexualisierte oder entwürdigende Bilder echter Personen ohne deren Einwilligung, jede sexualisierte Darstellung Minderjähriger, Täuschung und Belästigung. Vieles davon ist strafbar. Für Eingaben, Ergebnisse und deren Weitergabe bist du selbst verantwortlich.|These models rarely refuse a request, and OpenGym does not filter their output. Off limits in particular: sexualised or degrading images of real people without their consent, any sexualised depiction of minors, deception and harassment. Much of this is a criminal offence. You are responsible for what you enter, create and share.
Verstanden, einschalten|Verstanden, einschalten|Understood, turn on
Bitte zuerst den Sicherheitshinweis bestätigen.|Bitte zuerst den Sicherheitshinweis bestätigen.|Please confirm the safety notice first.
Qwen Image · unzensiert|Qwen Image · unzensiert|Qwen Image · uncensored
Qwen Image 2.1 · unzensiert|Qwen Image 2.1 · unzensiert|Qwen Image 2.1 · uncensored
Teilt Textencoder und VAE mit Qwen Image 2.1; sind sie schon da, werden nur 7,3 GB geladen.|Teilt Textencoder und VAE mit Qwen Image 2.1; sind sie schon da, werden nur 7,3 GB geladen.|Shares the text encoder and VAE with Qwen Image 2.1; if those are present, only 7.3 GB are downloaded.
Bitte zuerst unzensierte Modelle in den Einstellungen einschalten.|Bitte zuerst unzensierte Modelle in den Einstellungen einschalten.|Turn on uncensored models in the settings first.
Dieses Modell ist ausgeschaltet. Unter Einstellungen → Modelle lassen sich unzensierte Modelle nach einem Sicherheitshinweis einschalten.|Dieses Modell ist ausgeschaltet. Unter Einstellungen → Modelle lassen sich unzensierte Modelle nach einem Sicherheitshinweis einschalten.|This model is switched off. Uncensored models can be turned on under Settings → Models after a safety notice.
Für Geschichten und Rollenspiel. Q5_K_M; wird erst beim Senden geladen.|Für Geschichten und Rollenspiel. Q5_K_M; wird erst beim Senden geladen.|For stories and roleplay. Q5_K_M; loaded only when you send a message.
Größer; auf dieser Windows/GPU-Kombination noch nicht geprüft.|Größer; auf dieser Windows/GPU-Kombination noch nicht geprüft.|Larger; not yet checked on this Windows/GPU combination.
LFM2.5 · Schnell|LFM2.5 · Schnell|LFM2.5 · Fast
LFM2.5 · Schnell · 1.2B|LFM2.5 · Schnell · 1.2B|LFM2.5 · Fast · 1.2B
Qwen3.8 · unzensiert|Qwen3.8 · unzensiert|Qwen3.8 · uncensored
LFM2.5 · unzensiert|LFM2.5 · unzensiert|LFM2.5 · uncensored
Qwen3.8 27B · unzensiert|Qwen3.8 27B · unzensiert|Qwen3.8 27B · uncensored
LFM2.5 · unzensiert · 1.2B|LFM2.5 · unzensiert · 1.2B|LFM2.5 · uncensored · 1.2B
Auf diesem PC|Auf diesem PC|On this PC
Zugang vom Handy über dein Tailnet. Auf neuen Installationen zunächst ausgeschaltet.|Zugang vom Handy über dein Tailnet. Auf neuen Installationen zunächst ausgeschaltet.|Access from your phone through your tailnet. Disabled on new installations.
Tailscale-Zugang|Tailscale-Zugang|Tailscale access
Tailscale für Windows ↗|Tailscale für Windows ↗|Tailscale for Windows ↗
Lokale Plugins|Lokale Plugins|Local plugins
Plugin-ZIP in den Ordner|Plugin-ZIP in den Ordner|Place a plugin ZIP in the
legen und hier aktivieren. Aktivierte Plugins führen lokalen Code aus.|legen und hier aktivieren. Aktivierte Plugins führen lokalen Code aus.|folder and enable it here. Enabled plugins run local code.
Lokales Modell hinzufügen|Lokales Modell hinzufügen|Add local model
Mein Modell|Mein Modell|My model
Kompatibler Adapter|Kompatibler Adapter|Compatible adapter
Modellpfad in OpenWeights|Modellpfad in OpenWeights|Model path in OpenWeights
Zum Beispiel models/Qwen/mein-modell.gguf|Zum Beispiel models/Qwen/mein-modell.gguf|For example models/Qwen/my-model.gguf
DiT-Dateiname|DiT-Dateiname|DiT filename
Textencoder-Dateiname|Textencoder-Dateiname|Text encoder filename
VAE-Dateiname|VAE-Dateiname|VAE filename
GGUF: einzelne Datei. MOSS, Stable Audio, ACE-Step und TTS: Modellverzeichnis. Gewichte bleiben lokal.|GGUF: einzelne Datei. MOSS, Stable Audio, ACE-Step und TTS: Modellverzeichnis. Gewichte bleiben lokal.|GGUF: one file. MOSS, Stable Audio, ACE-Step and TTS: model directory. Weights stay local.
Modell prüfen und hinzufügen|Modell prüfen und hinzufügen|Verify and add model
Kein Modell installiert|Kein Modell installiert|No model installed
Keine gültigen Plugin-ZIPs gefunden.|Keine gültigen Plugin-ZIPs gefunden.|No valid plugin ZIPs found.
Noch keine Modellgewichte installiert.|Noch keine Modellgewichte installiert.|No model weights installed yet.
Installiert|Installiert|Installed
Eingereiht|Eingereiht|Queued
Installieren|Installieren|Install
Modellfreigabe ↗|Modellfreigabe ↗|Model access ↗
Wartet|Wartet|Waiting
Wartet auf den laufenden Download|Wartet auf den laufenden Download|Waiting for the current download
Wird installiert|Wird installiert|Installing
Token hinterlegt|Token hinterlegt|Token saved
Kein Token hinterlegt|Kein Token hinterlegt|No token saved
Handy-Zugang aktiviert|Handy-Zugang aktiviert|Phone access enabled
Handy-Zugang ausgeschaltet|Handy-Zugang ausgeschaltet|Phone access disabled
Tailscale ist nicht installiert.|Tailscale ist nicht installiert.|Tailscale is not installed.
Wird verbunden …|Wird verbunden …|Connecting …
Wird ausgeschaltet …|Wird ausgeschaltet …|Turning off …
QR-Code fürs Handy anzeigen|QR-Code fürs Handy anzeigen|Show phone QR code
QR-Code ausblenden|QR-Code ausblenden|Hide QR code
QR-Code für den OpenGym-Handy-Zugang|QR-Code für den OpenGym-Handy-Zugang|QR code for OpenGym phone access
Handy mit demselben Tailnet verbinden und den Code scannen.|Handy mit demselben Tailnet verbinden und den Code scannen.|Connect your phone to the same tailnet and scan the code.
Bitte zuerst den Tailscale-Zugang einschalten.|Bitte zuerst den Tailscale-Zugang einschalten.|Enable Tailscale access first.
Modell auswählen|Modell auswählen|Choose model
← Übergeordnet|← Übergeordnet|← Parent folder
Menü öffnen|Menü öffnen|Open menu
Menü schließen|Menü schließen|Close menu
Einstellungen öffnen|Einstellungen öffnen|Open settings
Warteschlange öffnen|Warteschlange öffnen|Open queue
Ressourcenmonitor öffnen|Ressourcenmonitor öffnen|Open resource monitor
Hauptnavigation|Hauptnavigation|Main navigation
Mobile Hauptnavigation|Mobile Hauptnavigation|Mobile navigation
Bereiche|Bereiche|Sections
Zur Rasteransicht wechseln|Zur Rasteransicht wechseln|Switch to grid view
Zur Feedansicht wechseln|Zur Feedansicht wechseln|Switch to feed view
Keine Plugins aktiviert.|Keine Plugins aktiviert.|No plugins enabled.
Plugins verwalten|Plugins verwalten|Manage plugins
Plugin wird geladen …|Plugin wird geladen …|Loading plugin …
Wird erzeugt|Wird erzeugt|Generating
Wiederverwendet|Wiederverwendet|Reused
Abgebrochen|Abgebrochen|Cancelled
Läuft|Läuft|Running
CSV / XML importieren|CSV / XML importieren|Import CSV / XML
Vorhandenes Stimmsetup übernehmen|Vorhandenes Stimmsetup übernehmen|Use an existing voice setup
Figuren|Figuren|Characters
Variablen|Variablen|Variables
Automatisch starten, sobald alles vollständig ist|Automatisch starten, sobald alles vollständig ist|Start automatically when everything is ready
Batch einreihen|Batch einreihen|Queue batch
Stumm|Stumm|Muted
Stimme / Sprechweise|Stimme / Sprechweise|Voice / delivery
Optional, bei beschriebener Stimme erforderlich|Optional, bei beschriebener Stimme erforderlich|Optional; required for a described voice
Ein gesprochener Wert pro Zeile|Ein gesprochener Wert pro Zeile|One spoken value per line
Noch keine Batches.|Noch keine Batches.|No batches yet.
Batch-Konfiguration öffnen|Batch-Konfiguration öffnen|Open batch configuration
Batch als ZIP herunterladen|Batch als ZIP herunterladen|Download batch ZIP
Batch-Aktionen|Batch-Aktionen|Batch actions
Batch löschen|Batch löschen|Delete batch
Batch löschen?|Batch löschen?|Delete batch?
Batch gelöscht.|Batch gelöscht.|Batch deleted.
Generation cancelled.|Erzeugung abgebrochen.|Generation cancelled.
Batch wurde bereits gelöscht.|Batch wurde bereits gelöscht.|This batch has already been deleted.
Laufenden oder wartenden Batch zuerst abbrechen.|Laufenden oder wartenden Batch zuerst abbrechen.|Cancel the running or queued batch first.
Ungültiger Batch-Dateipfad.|Ungültiger Batch-Dateipfad.|Invalid batch file path.
Verknüpfte Batch-Dateipfade können nicht gelöscht werden.|Verknüpfte Batch-Dateipfade können nicht gelöscht werden.|Linked batch file paths cannot be deleted.
Ungültige Batch-Audiodatei.|Ungültige Batch-Audiodatei.|Invalid batch audio file.
Zuerst den Batch in der Warteschlange stoppen.|Zuerst den Batch in der Warteschlange stoppen.|Stop the batch in the queue first.
Der Batch, seine gespeicherte Importkopie und Exporte werden gelöscht. Dateien, die andere Batches verwenden, bleiben erhalten. Die ursprüngliche CSV/XML-Datei bleibt unverändert.|Der Batch, seine gespeicherte Importkopie und Exporte werden gelöscht. Dateien, die andere Batches verwenden, bleiben erhalten. Die ursprüngliche CSV/XML-Datei bleibt unverändert.|The batch, its stored import copy and exports will be deleted. Files used by other batches are kept. The original CSV/XML file stays unchanged.
Batch eingereiht. Fortschritt in der Warteschlange.|Batch eingereiht. Fortschritt in der Warteschlange.|Batch queued. Follow progress in the queue.
OpenGym startet gerade. Bitte einen Moment warten.|OpenGym startet gerade. Bitte einen Moment warten.|OpenGym is starting. Please wait a moment.
Die Anfrage konnte nicht ausgeführt werden.|Die Anfrage konnte nicht ausgeführt werden.|The request could not be completed.
Verbindung zum Studio wird wiederhergestellt …|Verbindung zum Studio wird wiederhergestellt …|Reconnecting to the studio …
OpenGym ist gerade nicht erreichbar. Die Seite verbindet sich automatisch neu.|OpenGym ist gerade nicht erreichbar. Die Seite verbindet sich automatisch neu.|OpenGym is currently unavailable. This page reconnects automatically.
Loading model|Modell wird geladen|Loading model
Loading model …|Modell wird geladen …|Loading model …
Loading chat model|Chatmodell wird geladen|Loading chat model
Starting|Startet|Starting
Completed|Abgeschlossen|Completed
Cancelled|Abgebrochen|Cancelled
Idle|Bereit|Idle
Ready|Bereit|Ready
Regler|Regler|Controls
Reglerbereiche|Reglerbereiche|Slider ranges
Minimum|Minimum|Minimum
Maximum|Maximum|Maximum
Zurücksetzen|Zurücksetzen|Reset
Standard wiederherstellen|Standard wiederherstellen|Restore defaults
Bereiche zurücksetzen|Bereiche zurücksetzen|Reset ranges
Bereiche speichern|Bereiche speichern|Save ranges
Bildanzahl|Bildanzahl|Image count
Bildschritte|Bildschritte|Image steps
Bearbeitungsschritte|Bearbeitungsschritte|Editing steps
Chat-Kreativität|Chat-Kreativität|Chat creativity
Audiodauer|Audiodauer|Audio duration
Tempo|Tempo|Tempo
Dauer|Dauer|Duration
Von|Von|From
Bis|Bis|To
Standardbereiche|Standardbereiche|Default ranges
Bevorzugte Bereiche für diesen Browser. Exakte Werte kannst du weiterhin direkt eingeben. Die Grenzen des ausgewählten Modells gelten immer.|Bevorzugte Bereiche für diesen Browser. Exakte Werte kannst du weiterhin direkt eingeben. Die Grenzen des ausgewählten Modells gelten immer.|Preferred ranges for this browser. You can still enter exact values directly. The selected model's limits always apply.
Reglerbereiche gespeichert.|Reglerbereiche gespeichert.|Slider ranges saved.
Standardbereiche wiederhergestellt.|Standardbereiche wiederhergestellt.|Default ranges restored.
Der Browser konnte die Bereiche nicht speichern.|Der Browser konnte die Bereiche nicht speichern.|The browser could not save the ranges.
Der Browser konnte die Bereiche nicht zurücksetzen.|Der Browser konnte die Bereiche nicht zurücksetzen.|The browser could not reset the ranges.
Ein Bild weniger|Ein Bild weniger|One fewer image
Ein Bild mehr|Ein Bild mehr|One more image
Menü|Menü|Menu
Studio-Menü|Studio-Menü|Studio menu
Freigeben|Freigeben|Release
Geladene Modelle werden entladen und bei der nächsten Anfrage erneut geladen.|Geladene Modelle werden entladen und bei der nächsten Anfrage erneut geladen.|Loaded models will be unloaded and loaded again for the next request.
Alle Modellprozesse wurden freigegeben.|Alle Modellprozesse wurden freigegeben.|All model processes have been unloaded.
Speicher wird nach 60 s freigegeben|Speicher wird nach 60 s freigegeben|Memory is released after 60 s
Bildgenerierung|Bildgenerierung|Generating image
Bild zur Warteschlange hinzufügen|Bild zur Warteschlange hinzufügen|Add image to queue
Bearbeitung einreihen|Bearbeitung einreihen|Queue edit
Audio entsteht …|Audio entsteht …|Generating audio …
Stimme entsteht …|Stimme entsteht …|Generating speech …
Auftrag fehlgeschlagen|Auftrag fehlgeschlagen|Task failed
gerade eben|gerade eben|just now
Der Projektordner und seine Dateien bleiben auf dem PC erhalten.|Der Projektordner und seine Dateien bleiben auf dem PC erhalten.|The project folder and its files stay on this PC.
Projekt entfernen|Projekt entfernen|Remove project
Das Bild und seine Metadaten werden von diesem PC gelöscht.|Das Bild und seine Metadaten werden von diesem PC gelöscht.|The image and its metadata will be deleted from this PC.
Noch keine Bilder|Noch keine Bilder|No images yet
Erstellte Bilder werden hier angezeigt.|Erstellte Bilder werden hier angezeigt.|Generated images appear here.
Dein erstes Bild erstellen|Dein erstes Bild erstellen|Create your first image
Bild vergrößern|Bild vergrößern|Enlarge image
Bild in voller Größe ansehen|Bild in voller Größe ansehen|View full-size image
Bild herunterladen|Bild herunterladen|Download image
Standard gespeichert. Deine App-Auswahl bleibt erhalten.|Standard gespeichert. Deine App-Auswahl bleibt erhalten.|Default saved. Your per-app choices stay unchanged.
Konfiguration geladen.|Konfiguration geladen.|Configuration loaded.
Installation eingereiht · maximal 8 MB/s.|Installation eingereiht · maximal 8 MB/s.|Installation queued · up to 8 MB/s.
Aus der Modellauswahl entfernt. Die Gewichte bleiben gespeichert.|Aus der Modellauswahl entfernt. Die Gewichte bleiben gespeichert.|Removed from the model list. The weights stay on disk.
Zugang gespeichert.|Zugang gespeichert.|Credentials saved.
Tailscale-Zugang eingerichtet.|Tailscale-Zugang eingerichtet.|Tailscale access configured.
Handy-Zugang ausgeschaltet.|Handy-Zugang ausgeschaltet.|Phone access disabled.
Lokales Modell hinzugefügt.|Lokales Modell hinzugefügt.|Local model added.
Modell aus Auswahl entfernen|Modell aus Auswahl entfernen|Remove model from list
Deine Sprachausgabe wird erzeugt.|Deine Sprachausgabe wird erzeugt.|Generating your speech.
Die ersten 1.200 Zeichen wurden für die Sprachausgabe übernommen.|Die ersten 1.200 Zeichen wurden für die Sprachausgabe übernommen.|The first 1,200 characters were copied for speech generation.
Hörproben werden erzeugt und lokal gespeichert.|Hörproben werden erzeugt und lokal gespeichert.|Voice previews are being generated and saved locally.
Stimmenprofil gespeichert. Die eigene Hörprobe wird jetzt erzeugt.|Stimmenprofil gespeichert. Die eigene Hörprobe wird jetzt erzeugt.|Voice profile saved. Its preview is being generated.
VRAM full · retrying with low memory|VRAM voll · neuer Versuch mit weniger Speicher|VRAM full · retrying with low memory
`;
  const dictionary = new Map();
  for (const line of entries.trim().split('\n')) {
    const [source, de, en] = line.split('|');
    dictionary.set(source, {de, en});
  }
  function translate(source, language = 'de', dynamic = false, context = '') {
    const raw = String(source), key = raw.trim();
    const entry = dictionary.get(key);
    let result = entry?.[language];
    if (context === 'speech-tab' && key === 'Sprache') result = language === 'en' ? 'Speech' : 'Sprache';
    if (!result && dynamic) {
      const en = language === 'en';
      const patterns = [
        [/^Thumbnail · (.+)$/, m => `Thumbnail · ${translate(m[1], language, true)}`],
        [/^Sampling · step (\d+)\/(\d+)$/, m => en ? key : `Entrauschen · Schritt ${m[1]}/${m[2]}`],
        [/^(.+) – exakter Wert$/, m => en ? `${translate(m[1], 'en')} – exact value` : key],
        [/^(.+) zurücksetzen$/, m => en ? `Reset ${translate(m[1], 'en').toLocaleLowerCase('en-GB')}` : key],
        [/^(.+), (.+), (untere|obere) Grenze$/, m => en ? `${translate(m[1], 'en')}, ${translate(m[2], 'en')}, ${m[3] === 'untere' ? 'lower' : 'upper'} limit` : key],
        [/^Modellgrenze: (.+)$/, m => en ? `Model limit: ${m[1]}` : key],
        [/^Modell für (.+)$/, m => en ? `Model for ${translate(m[1], 'en')}` : `Modell für ${translate(m[1], 'de')}`],
        [/^Gespräch löschen: (.+)$/, m => en ? `Delete conversation: ${m[1]}` : key],
        [/^Projekt entfernen: (.+)$/, m => en ? `Remove project: ${m[1]}` : key],
        [/^Gruppe öffnen: (.+)$/, m => en ? `Open group: ${m[1]}` : key],
        [/^Gruppe auflösen: (.+)$/, m => en ? `Dissolve group: ${m[1]}` : key],
        [/^Profilbild von (.+)$/, m => en ? `Profile photo of ${m[1]}` : key],
        [/^Hörproben von (.+)$/, m => en ? `Voice previews for ${m[1]}` : key],
        [/^Profil von (.+) ansehen$/, m => en ? `View ${m[1]}'s profile` : key],
        [/^Auftrag (\d+) aus der Warteschlange entfernen$/, m => en ? `Remove task ${m[1]} from queue` : key],
        [/^Schritt (\d+) \/ (\d+)$/, m => en ? `Step ${m[1]} / ${m[2]}` : key],
        [/^Colibri lädt (.+) …$/, m => en ? `Colibri is loading ${m[1]} …` : key],
        [/^Colibri schreibt · (\d+) Tokens$/, m => en ? `Colibri is writing · ${m[1]} tokens` : key],
        [/^vor (\d+) Min\.$/, m => en ? `${m[1]} min ago` : key],
        [/^vor (\d+) Std\.$/, m => en ? `${m[1]} h ago` : key],
        [/^vor (\d+) (?:Tagen|Tag)$/, m => en ? `${m[1]} days ago` : key],
        [/^(.+) · (\d+(?:[.,]\d+)?) s$/, m => `${translate(m[1], language, true)} · ${en ? m[2].replace(',', '.') : m[2].replace('.', ',')} s`],
        [/^(\d+) Aufnahmen$/, m => en ? `${m[1]} recordings` : key],
        [/^Bild (\d+)\/(\d+)$/, m => en ? `Image ${m[1]}/${m[2]}` : key],
        [/^(\d+)\/(\d+) (Bilder|WAVs)$/, m => en ? `${m[1]}/${m[2]} ${m[3]==='Bilder'?'images':'WAVs'}` : key],
        [/^(\d+) Bilder$/, m => en ? `${m[1]} ${m[1]==='1'?'image':'images'}` : m[1]==='1'?'1 Bild':key],
        [/^(\d+(?:\.\d+)?) Sekunden$/, m => en ? `${m[1]} seconds` : key],
        [/^(.+?) · (\d+) Sprachen( · (\d+)\/(\d+) bereit)?$/, m => en ? `${translate(m[1], 'en')} · ${m[2]} languages${m[3] ? ` · ${m[4]}/${m[5]} ready` : ''}` : key],
        [/^(.+) · lokal$/, m => en ? `${m[1]} · local` : key],
        [/^(\d+(?:\.\d+)?) GB Gewichte(.*)$/, m => en ? `${m[1]} GB weights${m[2]}` : `${m[1].replace('.', ',')} GB Gewichte${m[2]}`],
        [/^(\d+(?:\.\d+)?) \/ (\d+(?:\.\d+)?) GB$/, m => en ? key : `${m[1].replace('.', ',')} / ${m[2].replace('.', ',')} GB`],
        [/^(\d+) Figuren · (\d+) Einträge$/, m => en ? `${m[1]} characters · ${m[2]} entries` : key],
        [/^(\d+) WAVs · (\d+) neu · (\d+) wiederverwendet · (\d+) manuell( · Start in 4 Sekunden)?$/, m => en ? `${m[1]} WAVs · ${m[2]} new · ${m[3]} reused · ${m[4]} manual${m[5] ? ' · Starting in 4 seconds' : ''}` : key],
        [/^„(.*)“, der Verlauf und alle in diesem Gespräch erzeugten Bilder werden dauerhaft vom Datenträger gelöscht, auch aus Spaces\. Laufende Aufgaben dieses Gesprächs werden gestoppt\.$/, m => en ? `“${m[1]}”, its history and every image generated in this conversation will be permanently deleted from disk, including Spaces. This conversation's running tasks will stop.` : key],
        [/^„(.*)“ wird aufgelöst\. Alle Aufnahmen bleiben erhalten und erscheinen wieder einzeln\.$/, m => en ? `“${m[1]}” will be dissolved. All recordings are kept and shown individually.` : key],
        [/^„(.*)“ wird aufgelöst\. Alle Bilder bleiben erhalten und erscheinen wieder einzeln in der Gesamtansicht\.$/, m => en ? `“${m[1]}” will be dissolved. All images are kept and shown individually in Spaces.` : key],
        [/^„(.*)“ und der Coding-Verlauf werden aus OpenGym entfernt\.$/, m => en ? `“${m[1]}” and its coding history will be removed from OpenGym.` : key],
        [/^(.+) · Auf deinem PC erstellt$/, m => en ? `${translate(m[1], 'en', true)} · Created on your PC` : key],
        [/^(.+) \u00b7 nicht installiert$/, m => en ? `${translate(m[1], 'en')} · not installed` : key],
        [/^Image (\d+)\/(\d+) · (.+)$/, m => en ? `Image ${m[1]}/${m[2]} · ${translate(m[3], 'en', true)}` : `Bild ${m[1]}/${m[2]} · ${translate(m[3], 'de', true)}`],
      ];
      for (const [pattern, format] of patterns) {
        const match = key.match(pattern);
        if (match) { result = format(match); break; }
      }
    }
    return result == null ? raw : raw.replace(key, () => result);
  }
  if (typeof document === 'undefined') {
    if (typeof module !== 'undefined') module.exports = {translate, dictionary};
    return;
  }

  const storageKey = 'opengym.language';
  let language = 'de';
  try { language = localStorage.getItem(storageKey) || (navigator.language?.startsWith('de') ? 'de' : 'en'); } catch {}
  if (!['de', 'en'].includes(language)) language = 'de';
  const records = new WeakMap(), attributeRecords = new WeakMap();
  const neverTranslate = [
    'script','style','code','pre','textarea','[translate="no"]','[data-i18n-skip]',
    '.conversation-copy strong','.conversation-copy>span:not(.typing)',
    '.post-caption','.post-identity strong','.queue-details p','.queue-details strong','.queue-active h3','.queue-batch-heading strong',
    '.queue-batch-line strong','.queue-batch-line p','.audio-clip>p','.voice-clip>p',
    '.voice-row-title strong','.profile-identity h2','#voice-selected-name','#voice-preview-contact h3','#voice-language-text',
    '.audio-clip-heading strong','.voice-clip strong',
    '#viewer-prompt','#viewer-model','#coding-project-title','#coding-path','#chat-thread-title',
    '#coding-file-list','#coding-file-content','#folder-breadcrumbs','#folder-entries',
    '#folder-selected-path','#model-folder-path','#model-folder-entries',
    '#gallery-group-name','.group-caption strong','.audio-folder-open strong',
    '#batch-source-name','#batch-history strong','#batch-previous option',
    '#batch-variables label','#batch-actors label:first-child',
    '.settings-model-row strong','.settings-plugin strong',
    '.plugin-app>strong','.plugin-app>span:last-child',
    '#batch-model option','#local-model-template option',
    '#voice-speaker option','#voice-profile option:not([value=""])','#voice-save-target option:not([value=""])',
    '.settings-url','#settings-tailscale-status a',
  ].join(',');
  const dynamicText = [
    'time','#page-title','.studio-status-title','.studio-status-detail','.resource-heading',
    '#activity-label','#chat-model-label','#chat-detail','.voice-row-title>span',
    '.profile-config dd','.queue-preview-caption','.settings-help','.settings-model-row small',
    '.settings-catalog-card p','[data-default-role] option','#settings-install-queue','#delete-chat-description',
    '#delete-project-description','#gallery-action-description','#batch-plan','#batch-source-counts',
    '.audio-folder-open small','.audio-clip-heading small','.group-caption>span','#toast','.parameter-range-title small','.post-identity span',
  ].join(',');
  function blocked(element) {
    if (element?.matches('#batch-actors option[value="design"],#batch-actors option[value="mute"],.temporary-badge')) return false;
    if (element?.id === 'space-media-title' && !document.getElementById('space-media-back')?.hidden) return true;
    if (element?.tagName === 'DD' && ['Modell','Model','Modellstimme','Model voice'].includes(element.previousElementSibling?.textContent.trim())) return true;
    return !element || element.closest(neverTranslate) || (element.closest('.message') && !element.closest('.speak-message'));
  }
  function translateText(node) {
    const parent = node.parentElement;
    if (blocked(parent) || !node.nodeValue.trim()) return;
    const previous = records.get(node);
    const source = previous && node.nodeValue === previous.result ? previous.source : node.nodeValue;
    const result = translate(source, language, !!parent.closest(dynamicText), parent.closest('#space-tab-speech,#space-media-title') ? 'speech-tab' : '');
    // Labels of options with implicit values must never alter submitted values.
    if (parent.tagName === 'OPTION' && result !== source && !parent.hasAttribute('value')) parent.setAttribute('value', parent.value);
    records.set(node, {source, result});
    if (node.nodeValue !== result) node.nodeValue = result;
  }
  function translateAttributes(element) {
    if (element.matches('script,style') || element.closest('[translate="no"],[data-i18n-skip]')) return;
    let entries = attributeRecords.get(element);
    if (!entries) { entries = {}; attributeRecords.set(element, entries); }
    for (const key of ['placeholder','aria-label','title','alt']) {
      if (key === 'alt' && element.matches('.post-image img,#viewer-image')) continue;
      const current = element.getAttribute(key);
      if (!current) continue;
      const previous = entries[key];
      const source = previous && current === previous.result ? previous.source : current;
      const result = translate(source, language, true);
      entries[key] = {source, result};
      if (current !== result) element.setAttribute(key, result);
    }
  }
  function apply(root) {
    if (!root?.isConnected) return;
    if (root.nodeType === Node.TEXT_NODE) { translateText(root); return; }
    if (root.nodeType !== Node.ELEMENT_NODE) return;
    translateAttributes(root);
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) translateText(walker.currentNode);
    root.querySelectorAll('[placeholder],[aria-label],[title],[alt]').forEach(translateAttributes);
  }
  function setLanguage(value, persist = true) {
    if (!['de','en'].includes(value)) return;
    language = value;
    if (persist) { try { localStorage.setItem(storageKey, value); } catch {} }
    document.documentElement.lang = value;
    const select = document.getElementById('settings-language');
    if (select) select.value = value;
    apply(document.body);
    document.dispatchEvent(new CustomEvent('opengym:language', {detail: value}));
  }
  window.OpenGymI18n = {
    get language() { return language; },
    get locale() { return language === 'de' ? 'de-DE' : 'en-GB'; },
    set: setLanguage,
    t: (source, dynamic = false) => translate(source, language, dynamic),
    refresh: () => apply(document.body),
  };
  const appearance = document.querySelector('[data-settings-section="appearance"]');
  if (appearance) {
    const section = document.createElement('div');
    section.className = 'settings-language-section';
    section.innerHTML = '<label class="settings-language-label" for="settings-language">Oberflächensprache</label><select id="settings-language"><option value="de" translate="no">Deutsch</option><option value="en" translate="no">English</option></select><p class="settings-help">Gilt für diesen Browser. Prompts und Inhalte bleiben unverändert.</p>';
    appearance.prepend(section);
    section.querySelector('select').addEventListener('change', event => setLanguage(event.target.value));
  }
  const pending = new Set();
  let scheduled = false;
  const observer = new MutationObserver(mutations => {
    for (const mutation of mutations) {
      if (mutation.type === 'childList') mutation.addedNodes.forEach(node => pending.add(node));
      else pending.add(mutation.target);
    }
    if (scheduled || !pending.size) return;
    scheduled = true;
    queueMicrotask(() => {
      scheduled = false;
      const nodes = [...pending]; pending.clear();
      for (const node of nodes) apply(node);
    });
  });
  observer.observe(document.body, {subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['placeholder','aria-label','title','alt']});
  window.addEventListener('storage', event => { if (event.key === storageKey) setLanguage(event.newValue || 'de', false); });
  setLanguage(language, false);
})();
