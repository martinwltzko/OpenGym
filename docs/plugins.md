# OpenGym Plugin API v1

Plugins sind lokale ZIP-Pakete. Ein ZIP wird unter `OpenWeights/plugins/` abgelegt und in
**Einstellungen → Plugins** aktiviert. Die Erkennung liest nur das Manifest; Python und JavaScript
werden erst nach Aktivierung geladen. Das Ausschalten entfernt die Navigation und sperrt die
Plugin-Endpunkte. Der eigene Hauptreiter **Plugins** zeigt App-Icons im Raster. Die Filter
**Bilder / Chat / Audio** wechseln die Kategorie; ein Klick öffnet die jeweilige App,
**← Plugins** führt zum passenden Filter zurück. Auf dem Handy liegen die Filter über der
Hauptnavigation. Umschalten ist im Leerlauf möglich, damit laufende Jobs ihren Besitzer behalten.
Ein Neustart lädt weiterhin aktivierte Plugins bei Bedarf. Persönlicher Plugin-Zustand liegt unter
`data/plugin-data/<id>/` und wird nicht mit dem Git-Repository verteilt.

Plugins laufen als vertrauenswürdiger lokaler Anwendungscode mit den Rechten des Windows-Benutzers;
das Framework ist keine Sandbox. Nur bekannte Pakete aktivieren. Es installiert keine zusätzlichen
Abhängigkeiten automatisch. Modelle müssen über OpenGyms lokale Modelladapter verwendet werden.
Online-Inferenz gehört nicht zum Plugin-Vertrag.

## ZIP-Aufbau

`plugin.json` muss direkt im ZIP liegen, ohne umschließenden Ordner:

```text
mein-plugin.zip
  plugin.json
  backend.py
  ui.js
  ui.css             (optional)
  helpers.py         (optional)
```

```json
{
  "api_version": 1,
  "id": "mein-plugin",
  "name": "Mein Plugin",
  "version": "1.0.0",
  "description": "Kurze Beschreibung der Funktion",
  "group": "audio-group",
  "entry": "backend.py",
  "script": "ui.js",
  "style": "ui.css"
}
```

IDs: 2–48 Zeichen, Kleinbuchstaben/Ziffern/Bindestriche, Beginn mit Buchstabe. Kategorien:
`image`, `chat`, `audio-group`. `entry` und `script` müssen existieren, `style` ist optional.
Das Framework weist absolute Pfade, `..`, Laufwerkspfade, Symlinks und verschlüsselte ZIP-Einträge
zurück. Grenze: 1.000 Dateien und 50 MB entpackte Daten. Gewichte und Python-Laufzeitumgebungen
gehören nicht ins Plugin. Jede ID darf nur einmal im Plugins-Ordner vorhanden sein.
Bei Updates Plugin ausschalten, ZIP ersetzen, aktivieren und die Browserseite neu laden.

## Python-Schnittstelle

`entry` exportiert `create(context)` und gibt einen Dienst zurück. Relative Imports wie
`from .helpers import parse` funktionieren innerhalb des ZIP-Pakets.

```python
class Service:
    def __init__(self, context):
        self.context = context

    def call(self, action, data):
        if action == "hello":
            return {"message": "Hallo aus dem Plugin"}
        raise ValueError("Unbekannte Aktion")

def create(context):
    return Service(context)
```

`context` liefert:

| Attribut / Methode | Vertrag |
| --- | --- |
| `api_version`, `id`, `root` | Version, Plugin-ID und OpenWeights-Pfad als `Path` |
| `data` | Eigenes bereits angelegtes Verzeichnis unter `data/plugin-data/` |
| `outputs` | Eigenes Verzeichnis `outputs/plugins/<id>/`, bereits angelegt; ausschließlich Plugin-Ausgaben hier speichern |
| `models.spec(role, identity)` | Kopie der gewählten lokalen Anbieter-Konfiguration |
| `models.engine(role, identity)` | Adapter; Konstruktion lädt keine Gewichte |
| `jobs.submit(label, prompt, seed, work, cleanup, kind=...)` | Gemeinsame FIFO-Warteschlange |
| `prepare(engine)` | Andere geladene Modelle vor dem eigenen GPU-Auftrag freigeben |

Die Modell-ID muss aus dem jeweiligen Plugin-Formular stammen. Standardmodelle nicht pro Auftrag
global umstellen. Anbieter und Eingaben vor dem Einreihen auflösen/kopieren, damit spätere UI-Änderungen
keinen wartenden Auftrag verändern. Im `work(job)`-Callback `job.check()`, `job.report(fraction, desc=...)`
und `job.publish(label, images, files, message, seed)` verwenden. `cleanup` muss auch bei Fehler oder
Abbruch Prozesse und VRAM freigeben. Keine eigenen parallelen GPU-Aufträge oder Hintergrund-Downloads starten.

Für Batches akzeptiert `jobs.submit` zusätzlich `items=[{"id":"0", "label":"line.wav", "text":"…", "status":"queued"}]`.
`job.item("0", status="running")` bzw. `status="completed", url="/api/media/plugins/mein-plugin/line.wav"` aktualisiert
einzelne WAV-Zeilen geräteübergreifend in der Warteschlange. `reused` markiert unveränderte Takes.
Das Framework zeigt je 25 Einträge mit Blättern. Beim Abbruch werden offene Zeilen als abgebrochen markiert.
`on_cancel=callback` wird nur beim Entfernen eines noch wartenden Auftrags aufgerufen; damit kann ein
Plugin seinen gespeicherten Batch-Status berichtigen, ohne einen gerade benutzten Modellprozess zu entladen.

HTTP wird vom Framework bereitgestellt:

- `POST /api/plugins/<id>/<action>` → `service.call(action, json_data)`.
- Optional `POST /api/plugins/<id>/upload` mit Multipart-Feld `file` → `service.upload(filename, bytes)`;
  maximal 10 MB. Dateinamen und Inhalte im Plugin validieren.
- Optional `GET /api/plugins/<id>/download/<token>` → `service.download(token)` gibt einen `Path` zurück.
  Token und Zielpfad im Plugin prüfen, keine beliebigen Client-Dateipfade übernehmen.
- `GET /api/plugins/<id>/asset/ui.js` bzw. `ui.css` liefert nur das im Manifest deklarierte UI-Asset.

`ValueError`/`RuntimeError` werden als lesbare API-Fehler angezeigt. JSON-Rückgaben dürfen keine Tokens
oder sonstigen Download-Zugangsdaten enthalten. Plugin-Assets und Aktionen sind im ausgeschalteten
Zustand gesperrt. Aufwendige Modellarbeit gehört ausschließlich in die gemeinsame Warteschlange.

## JavaScript-Schnittstelle und Design

```javascript
(() => {
  let ui, bridge;
  window.OpenGymPlugins.register('mein-plugin', {
    title: 'Beispiel',
    html: '<div class="composer card"><button class="primary" id="hello">Test</button></div>',
    mount(panel, api) {
      ui = panel; bridge = api;
      ui.querySelector('#hello').onclick = () => bridge.action(async () => {
        const result = await bridge.api('hello', {});
        bridge.toast(result.message);
      });
    },
    onOpen() { /* Listen / Status laden; hier keine Modellgewichte laden. */ }
  });
})();
```

Die App erhält `#plugin-<id>`, der Panel-Knoten `#panel-plugin-<id>`. Die Kategorie wird dem Manifest
entnommen. Die Kachel erscheint unter dem passenden Filter im Hauptreiter **Plugins**.

Die Bridge bietet `api(action, data)`, `upload(formData)`, `download(token)` (Download-URL), `toast(text)`,
`action(asyncCallback)` (Fehleranzeige), `escape(text)` (HTML-Escaping), `icon(name)` und `navigate(route)`.
Verfügbare lokale Modelle können aus `GET /api/models` gelesen werden; pro Plugin eine eigene Auswahl
führen. Kein globales Modell setzen. `mount` läuft einmal pro Seitenaufruf, `onOpen` bei Tab-Aktivierung.
Timer/Audio nur betreiben, solange das Panel sichtbar ist. Nutzerentwürfe beim Status-Polling erhalten.

Für dasselbe Styling `card`, `composer`, `field-row`, `primary`, `secondary`, `text-button`, `icon-button`
und `form-hint` verwenden. CSS nur unter `#panel-plugin-<id>` kapseln. Farben über `var(--ink)` bzw.
`var(--text)`, `var(--surface)`, `var(--bg)`, `var(--muted)`, `var(--line)` und `var(--accent)` beziehen,
damit Hell, Dunkel und System automatisch unterstützt werden. Bilder nicht per CSS invertieren.
Bei höchstens 640 px einspaltig gestalten,
Eingabeschrift mindestens 16 px. OpenGyms Bottom-Navigation und sichere Bildschirmränder frei halten.

## Mitgelieferte Plugins

## MOSS Shuffle

`plugins/moss-shuffle.zip` wird in **Einstellungen → Plugins** aktiviert und erscheint unter
**Plugins → Bilder → MOSS Shuffle**. Jeder Prompt erhält eine eigene Karte mit Text und optionalem
festem Format. **Eintrag hinzufügen** ergänzt darunter eine weitere gleichwertige Karte;
es gibt weder ein übergeordnetes Hauptmotiv noch eine separate Sammelliste.
**CSV importieren** ergänzt die vorhandenen Einträge um eine Karte je Datenzeile. Der Import
startet keine Generierung. Unterstützt werden Komma, Semikolon oder Tab als Trennzeichen,
UTF-8 (auch mit BOM), UTF-16 mit BOM und Windows-1252. Mit Kopfzeile heißen die Spalten
`prompt` und optional `ratio` (auch `text`/`beschreibung` und `format`/`aspect_ratio`);
ohne Kopfzeile steht der Prompt in Spalte 1 und das optionale Format in Spalte 2.
Leeres Format oder `auto` bedeutet automatisch. Prompts mit Trennzeichen oder Zeilenumbrüchen
müssen CSV-üblich in Anführungszeichen stehen. Der gesamte Import wird geprüft, bevor die
Karten ergänzt werden (maximal 1.000 Einträge bzw. 200.000 Prompt-Zeichen insgesamt).

```csv
prompt,ratio
"Ein Leuchtturm im Sturm",16:9
"Ein Garten mit Rosen, Lavendel und einem Brunnen",auto
```

Eine fertige Testliste mit zwölf Motiven liegt unter [`examples/moss-shuffle-test.csv`](examples/moss-shuffle-test.csv).

Das Format einer Karte hat Vorrang vor dem zentralen Standardformat. Sind beide auf automatisch bzw.
zufällig gestellt, wird vor jedem Bild eines der sieben üblichen Formate neu ausgewählt.
Prompts werden gleichverteilt **mit Wiederholung** gezogen, Seeds werden pro Bild neu ausgewürfelt.
Qualität (512, 768 oder 1.024 px äquivalente Bildfläche), Schritte (1–100) und Gesamtanzahl gelten
für den ganzen Lauf; MOSS lädt beim Einreihen keine Gewichte.

Die Bildanzahl hat keine feste Anwendungsgrenze. Jeder Lauf belegt **einen** Queue-Platz und erzeugt
die Bilder nacheinander. Es werden weder zukünftige Einzeljobs noch eine vollständige Ergebnisliste
im RAM angelegt. Auswahl, Seed und Fortschritt werden bildweise in
`data/plugin-data/moss-shuffle/batches.sqlite3` gespeichert; Ergebnisse sind seitenweise abrufbar.
Stoppen erhält fertige Bilder. Fortsetzen nach Stopp, Fehler oder Neustart erzeugt erfolgreiche Bilder
nicht erneut und verwendet für ein unterbrochenes Bild dieselbe bereits gezogene Konfiguration.
Nach einem Neustart startet keine Serie automatisch.
Ein Bild verwendet während sämtlicher Sampling-Schritte dieselbe gespeicherte Konfiguration.
Die `.meta`-Dateien von Original und Export enthalten unter `shuffle` den tatsächlich gezogenen
Prompt, Seed, Format, Bildnummer und die zentralen Parameter; vor dem Speichern wird die
Modellausgabe gegen die gespeicherte Konfiguration geprüft. Live-Vorschau-Versionen sind pro
Frame eindeutig und lösen exakt diesen Frame auf, auch bei gleichen Schrittnummern in Serien.
Die schnelle latente Vorschau ist eine Annäherung und kann sich beim Sampling deutlich ändern.

Serien lassen sich einzeln **aus der Historie entfernen**. **Historie leeren** entfernt alle
fertigen, gestoppten, unterbrochenen und fehlgeschlagenen Serien nach Bestätigung. Laufende und
wartende Serien bleiben erhalten. Die Bilder, Metadaten und Spaces-Ordner bleiben in beiden
Fällen bestehen; nur die Wiederaufnahme-/Export-Historie und zwischengespeicherte ZIPs entfallen.

Jeder Lauf erhält einen benannten Spaces-Ordner. Modelloriginale bleiben flach unter `outputs/MOSS/`,
PNG-Exportkopien mit je einer `.meta` flach unter `outputs/plugins/moss-shuffle/`.
Manuelles Umbenennen, Verschieben und Auflösen des Spaces-Ordners bleibt wie bei Image Batch erhalten.
Die Live-Vorschau und der Abbruch nutzen OpenGyms gemeinsame Warteschlange. Der ZIP-Export erfolgt
im Leerlauf; bei PIN-geschützten Ordnern umfasst die Verschlüsselung auch die Plugin-Kopien und
geschützte ZIPs werden ausschließlich im RAM erzeugt.
Vor dem Fortsetzen einer bereits PIN-geschützten Serie muss ihr Ordnerschutz entfernt werden;
es werden keine unverschlüsselten neuen Bilder zu einem geschützten Ordner hinzugefügt.

## Image Batch

`plugins/image-batch.zip` wird unter **Einstellungen → Plugins** aktiviert. Unter
**Plugins → Bilder → Image Batch** bis zu 20 Bilder auswählen, ein installiertes lokales
Bearbeitungsmodell und einen gemeinsamen Prompt festlegen. HEIC/HEIF und die übrigen Upload-Formate
werden wie in Image Edit normalisiert. Jedes Bild erhält **einen eigenen Queue-Auftrag mit genau
einem Eingabebild**; die Bilder werden nicht als gemeinsame Referenzen interpretiert. Größe,
Schritte und Seed-Verhalten werden vor dem Einreihen kopiert, ohne globale Standards zu ändern.
Reicht die freie Queue-Kapazität nicht für alle Bilder, wird der gesamte neue Batch zurückgewiesen.

Einzelne Aufträge können in der Warteschlange oder im Plugin gestoppt werden; der Batch-Stopp
entfernt auch seine übrigen wartenden Aufträge. Erfolgreiche Ergebnisse bleiben erhalten.
Modelloriginale erscheinen gemeinsam in einem automatisch angelegten Spaces-Ordner. Manuelles
Umgruppieren oder Auflösen bleibt erhalten. Exportkopien und jeweils eine `.meta` liegen flach unter
`outputs/plugins/image-batch/`. Das Plugin bietet Vollbildansicht, ZIP-Download und eine bestätigte
Löschung abgeschlossener Batches samt erzeugter Bilder. Hochgeladene Originaldateien bleiben erhalten.
Nach einem Serverneustart werden offene Batch-Einträge als unterbrochen angezeigt; es startet keine
automatische Modellarbeit. Gesperrte Chatbilder werden durch denselben Referenzschutz wie Image Edit
abgewiesen und müssen bei Bedarf bewusst exportiert und neu hochgeladen werden.
Der Spaces-Ordner kann nach Abschluss mit einem vierstelligen PIN geschützt werden, einschließlich
der zugehörigen Plugin-Ausgabekopien. Geschützte ZIP-Downloads entstehen nur im RAM;
Ausgangsbilder und der unabhängige Batch-Auftrag bleiben unverändert.

## Dialogue Batch

`plugins/src/tts-dialogue/` enthält die übernommene CSV/XML-Analyse und den Render-Schlüssel des
vorhandenen Qwen3-TTS-Projekts sowie OpenGym-Backend und Oberfläche. Kein Verweis auf den ursprünglichen
Projektordner ist zur Laufzeit nötig. Unter **Plugins → Audio → Dialogue Batch**:

1. Pixel Crushers Voice-over CSV oder ChatMapper XML importieren.
2. Je Figur Preset, gespeichertes Klonprofil, beschriebene Stimme oder Stumm auswählen.
3. Variablen mit einer Alternative pro Zeile füllen, Sprache und lokales TTS-Modell wählen.
4. Die Planung zeigt neue, wiederverwendete und manuelle Zeilen. Batch einreihen; optional automatisch
   nach vollständiger Konfiguration mit vier Sekunden Pause starten. Tippen unterbricht den Countdown.
5. Fortschritt und Abbruch liegen in der gemeinsamen Warteschlange. Erfolgreiche Teil-Takes bleiben bei
   Abbruch erhalten. Unter Batches kann die Konfiguration erneut geöffnet werden; unveränderte verfügbare
   Takes werden anhand der effektiven Sprachparameter wiederverwendet.
6. ZIP herunterladen: WAVs nach Figur/Dialog/Variablen, `manifest.csv`, `manual_lines.csv`, `batch.json`
   und Originalexport. Die eigentlichen Dateien bleiben flach unter `outputs/plugins/tts-dialogue/` mit je einer `.meta`.
   Die exportierte Verzeichnisstruktur entsteht nur innerhalb des ZIPs.

Neue Klonprofile werden in OpenGyms Voice-App angelegt und stehen dann in der Figuren-Auswahl bereit.
Die Integration installiert weder einen zweiten Webserver noch zusätzliche Modelle.

Der TTS-Adapter akzeptiert für diese Integration `output_plugin=context.id` im Batch-Request. Damit schreibt
schon der Worker WAV und `.meta` direkt ins Plugin-Verzeichnis. Veröffentlichte Dateien verwenden
`/api/media/plugins/<id>/<dateiname>`. Dieser Ausgabezugriff bleibt auch bei deaktiviertem Plugin erhalten;
Plugin-Code, UI-Assets und Aktionen werden weiterhin gesperrt. Installationsbelege gehören unter `data/`,
Modellgewichte ausschließlich unter `models/<modellname>/`; keine Laufzeit oder Infrastruktur in `models/` ablegen.

ZIP neu bauen: mit OpenGyms privatem Python `scripts/build-plugins.py` ausführen. Das gepackte Beispiel liegt
bereits unter `plugins/tts-dialogue.zip`. ZIPs, Quellen und diese Dokumentation können mit dem
Quell-Repository geteilt werden; persönliche Plugin-Daten bleiben ausgeschlossen.

## Erweiterte Modellaufgaben und Chatbildschirme

`context.tasks.text(model, messages, job, max_tokens, label)` führt eine begrenzte lokale
Instruct-Aufgabe aus. Residente Adapter nutzen ihren CPU-Kontext. Nur das globale Hilfsmodell bleibt
danach im RAM; CPU-Kontexte anderer Aufgabenmodelle werden freigegeben. `context.tasks.plan_image`
validiert höchstens eine Bildanfrage aus einer Nutzeranfrage und einer Antwort.
Mit `schema=<JSON-Schema>` kann eine Aufgabe die Ausgabe im lokalen llama.cpp auf ein JSON-Schema
beschränken. `hold=True` hält einen zusätzlichen CPU-Kontext über mehrere Abschnitte; danach
unbedingt `context.tasks.release(model)` in einem `finally`-Block aufrufen.
`context.tasks.image(model, prompt, job, token)` führt das Bildwerkzeug innerhalb eines bereits
zugelassenen Jobs aus und veröffentlicht Vorschau und Plugin-Export. Modelltext darf keine Shell-,
Datei- oder URL-Werkzeuge und keine Modellwahl freigeben. Alle Aufgaben verwenden die gemeinsame Queue.

`context.enabled()` liefert den Aktivierungszustand. Optional kann ein Dienst `on_disable()` anbieten,
um UI-Leases freizugeben, und `shutdown()`, um eigene Wartungs-Threads beim Ersetzen des ZIPs zu beenden.
Timer dürfen bei deaktiviertem Plugin keine Modellarbeit mehr einreihen.

Die UI-Bridge bietet außerdem `formatMessage(text)` für escaped Chatdarstellung, `viewImage(picture)`
für die vorhandene Vollbildansicht und `closeSignal(action, data)` für kleine JSON-Schließsignale mit
Fetch-Keepalive. `conversation({thread, header, back, input, messages, settings, label, onClose})`
registriert einen eigenen Chatbildschirm beim Host und liefert `open()` / `close()`. `thread` benötigt
die Klasse `plugin-conversation`, sein Zurückknopf `thread-back`; die üblichen `dm-header`, `messages`
und `message-composer` bleiben nutzbar. Der Host übernimmt Bildschirmhöhe, Tastatur-Anpassung und die
Animation der Navigation. `onClose` läuft auch beim App-Wechsel. `settings` ist ein optionaler Dialog
außerhalb des Panels. Zusätzlich zur Plugin-Panel-ID müssen eigene portierte Chat- und Dialog-IDs im
Plugin-CSS explizit gekapselt werden.

## Rollenspiel und lokale Modellanfragen

`plugins/src/roleplay/` bzw. `plugins/roleplay.zip` bietet unter **Plugins → Chat → Rollenspiel** eine
Gesprächsliste und eine vollständige Chatansicht. Jedes Gespräch hat eigene Modelle für Erzählung,
Instruct-Aufgaben, Gedächtnis und Bilder. Die Auswahl ändert keine globalen Standards. Bereits installierte
Instruct-Modelle wie LFM2.5 werden verwendet; es gibt keinen zusätzlichen Modelldownload.

Neue Rollenspiele durchlaufen zwei Setup-Schritte: zuerst die Figuren, anschließend die erste Szene.
Jede Figur hat eine eigene Beschreibung und optional ein mit dem gewählten Bildmodell erzeugtes
Referenzbild. Bis zu 20 Figuren sind möglich. Referenzaufträge werden regulär eingereiht; der Entwurf
bleibt bis zur vollständigen Szenenbeschreibung gespeichert und kann später fortgesetzt werden.
Die Figurenbeschreibungen bleiben auch nach einer Gedächtnis-Komprimierung im Erzählkontext.

Das Instruct-Modell ordnet einer angefragten Szene die tatsächlich sichtbaren Figuren-IDs zu.
Für Figuren mit fertigen Referenzen erzeugt MOSS zunächst eine interne Basisszene. Qwen Image fügt
anschließend diese Referenzen ein; pro Durchgang werden höchstens neun Figuren plus das Szenenbild
übergeben. Nur das fertige Gesamtbild wird im Gespräch und in Spaces veröffentlicht. Zwischenbilder
erscheinen weder in der Galerie noch in der Live-Vorschau. Ohne passende Referenz bleibt es bei der
direkten Bildgenerierung mit den Figurenbeschreibungen. Referenzen verbessern die Konsistenz, sind
aber keine Garantie für identische Details in jeder Szene.

`context.tasks.plan_image(..., characters=cast, scenario=text)` ergänzt das validierte Bildschema um
Figuren-IDs. `context.tasks.scene(image_model, edit_model, prompt, references, job, token, group, quality)`
führt die zweistufige Generierung innerhalb eines bestehenden Queue-Auftrags aus. Plugin-Aktionen
`setup` und `reference` lesen einen eigenen Setup-Entwurf bzw. reihen eine Figurenreferenz ein.
Clientseitige Referenz-Dateipfade werden nicht übernommen. Referenzen und Exporte gehören dem
Rollenspiel und werden beim Löschen mit entfernt; der PIN-Schutz umfasst auch diese Dateien.
Bei geschützten Gesprächen werden MOSS-Zwischenbilder vor dem ersten Dateischreibzugriff verschlüsselt.
Die Qwen-Komposition erhält und liefert Bilder ausschließlich im Arbeitsspeicher; ihr Prozess protokolliert
dabei keine Bilddaten. Nach Abschluss oder Abbruch werden interne Zwischenbilder entfernt.

Bei der Erstellung entsteht sofort `outputs/plugins/roleplay/<id>.memory.json`. Die Datei enthält
Szenario, Modellwahl, komprimierte Erinnerungen, Versionszähler, Verarbeitungsgrenze und Status des
Komprimierungsauftrags. Der vollständige Gesprächsverlauf bleibt separat in
`data/plugin-data/roleplay/conversations.sqlite3`, auch nach der Komprimierung. Neue Antworten erhalten
die komprimierte Erinnerung plus die seither hinzugekommenen Nachrichten.

Beim Zurückgehen, App-Wechsel oder Schließen des Browser-Tabs wird ein Schließsignal gesendet. Ein
75-Sekunden-Lease mit regelmäßiger Erneuerung erkennt auch Verbindungsabbrüche. Erst wenn kein Gerät
den Chat mehr geöffnet hat, kommt die Komprimierung in die gemeinsame Warteschlange. Beim erneuten
Öffnen wird eine noch wartende Komprimierung verschoben. Bereits laufende Modellarbeit lässt sich
über die Warteschlange abbrechen. Das Gedächtnis wird in begrenzten Abschnitten aktualisiert; ein
unterbrochener Abschnitt überspringt keine noch unverarbeitete Nachricht. Nach einem Serverneustart
wird ein unterbrochener Stand nach dem erneuten Laden des aktivierten Plugins wieder aufgenommen.

Wenn Bildanfragen im Gespräch erlaubt sind, untersucht das ausgewählte Instruct-Modell nach einer
Antwort die ausdrückliche Nutzeranfrage. Das einzige freigegebene Werkzeug ist `image` mit einem
Prompt von höchstens 1.000 Zeichen und höchstens einer Anfrage pro Antwort. Unbekannte Aktionen,
zusätzliche Felder, Pfade und externe Endpunkte werden abgewiesen. Das Modell kann keine Dateien
lesen oder Befehle ausführen. Gedächtnis-Komprimierung wird serverseitig beim Schließen angefordert,
nicht durch beliebige Modelltexte.
Ein serverseitiger Intent-Filter für deutsche und englische Bildwünsche verhindert unbeauftragte
Bildjobs auch dann, wenn ein kleines Modell fälschlich eine Bildanfrage vorschlägt. Der lokale Decoder
erzwingt die JSON-Struktur; unbekannte Inhalte werden anschließend zusätzlich validiert.

Auch normale gespeicherte Chats haben im Titelmenü eine optionale Auswahl für Instruct- und Bildmodell.
Die Einstellung wird je Gespräch in SQLite gespeichert. Bildjobs nutzen denselben Aufgabenadapter und
dieselbe Warteschlange; Anhänge erscheinen im Gespräch. Die Chatkopie liegt in `outputs/Qwen/`, das
Modelloriginal in Spaces. Temporäre Chats starten keine dauerhaften Bildaufträge. Coding-Werkzeuge
bleiben separat bei OpenCode.
Die Qualität ist ebenfalls pro Chat wählbar: Standard mit 1.024 px / 50 Schritten, Kompakt mit 768 px /
50 Schritten und Entwurf mit 512 px / 20 Schritten. Standard verwendet die 50 Sampling-Schritte der
mitgelieferten MOSS-Dokumentation. Metadaten enthalten die tatsächlich ausgeführten Parameter.

Bilder werden regulär eingereiht, erscheinen im Verlauf und öffnen OpenGyms mobile Vollbildansicht.
Während des aktiven Bildjobs zeigt die Nachricht die gemeinsame Live-Vorschau mit Schrittzähler.
Eine Vorschau wird nur der Nachricht mit derselben Auftrags-ID zugeordnet. Nach Abschluss übernimmt
das fertige Bild; Nachrichten und Vorschau bleiben auf allen geöffneten Geräten synchron.
Eine eigene Exportkopie mit `.meta` liegt flach unter `outputs/plugins/roleplay/`; das Modelloriginal
bleibt zusätzlich in Spaces erhalten. Eine spätere Löschung in Spaces entfernt dadurch kein bereits
angehängtes Rollenspielbild. Das Gedächtnis ist im Chat-Titelmenü einsehbar und als JSON herunterladbar.
Bilder aus demselben normalen Chat oder Rollenspiel landen in Spaces automatisch in einer gemeinsamen
Gruppe mit dem Chat-Titel. Die erste Generierung legt sie an, weitere ergänzen sie. Nachträgliches
manuelles Verschieben, Umbenennen und Auflösen wird respektiert; ein Neustart gruppiert bereits
bearbeitete Bilder nicht erneut. Die Ausgabeordner bleiben dabei flach.
Komprimierte Modell-Erinnerungen können Details verlieren; der ursprüngliche SQLite-Verlauf wird dafür
nicht gekürzt.

Normale Chats und Rollenspiele lassen sich nach einer Bestätigung löschen, mobil auch durch Wischen
nach links. Dabei werden der SQLite-Verlauf, das Rollenspiel-Gedächtnis, alle zugehörigen Bildoriginale
in Spaces, Chat-Kopien, Metadaten, Thumbnails und Vorschau-Dateien vom Datenträger entfernt. Auch
nachträglich verschobene Chatbilder bleiben ihrem Gespräch zugeordnet. Andere Bilder in derselben
Gruppe bleiben erhalten. Eigene wartende Aufgaben werden entfernt, laufende Aufgaben zuerst
gestoppt; ein später Callback darf keinen gelöschten Chat wieder anlegen. Andere Geräte kehren bei
einem gelöschten Rollenspiel zur Übersicht zurück. Das Schließen allein löscht weiterhin nichts.
