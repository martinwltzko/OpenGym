# OpenGym Plugin API v1

Plugins sind lokale ZIP-Pakete. Ein ZIP wird unter `OpenWeights/plugins/` abgelegt und in
**Einstellungen → Plugins** aktiviert. Die Erkennung liest nur das Manifest; Python und JavaScript
werden erst nach Aktivierung geladen. Das Ausschalten entfernt die Navigation und sperrt die
Plugin-Endpunkte. Je Kategorie Image, Chat und Audio gibt es einen Reiter **Plugins** mit App-Kacheln;
ein Klick öffnet die jeweilige App, **← Plugins** führt zurück. Umschalten ist im Leerlauf möglich, damit laufende Jobs ihren Besitzer behalten.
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
entnommen. Die Kachel erscheint im Plugins-Reiter dieser Kategorie, ohne einen eigenen Haupttab anzulegen.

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

## Mitgeliefertes Beispiel: Dialogue Batch

`plugins/src/tts-dialogue/` enthält die übernommene CSV/XML-Analyse und den Render-Schlüssel des
vorhandenen Qwen3-TTS-Projekts sowie OpenGym-Backend und Oberfläche. Kein Verweis auf den ursprünglichen
Projektordner ist zur Laufzeit nötig. Unter **Audio → Plugins → Dialogue Batch**:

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
