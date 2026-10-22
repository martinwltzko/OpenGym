# PIN-Schutz für Chats und Spaces-Ordner

Im normalen Chat und im Rollenspiel öffnet ein Klick auf den Gesprächstitel die Einstellungen. **Mit PIN schützen** verschlüsselt den gewählten Chat einschließlich seiner erzeugten Bilder. Andere Chats bleiben unverändert. Temporäre Chats werden weiterhin nicht gespeichert.

Neue PINs bestehen aus genau vier Ziffern, auch mit führenden Nullen. Es gibt keine Wiederholungs- oder Stärkeprüfung. Bestehende Chats mit längeren PINs oder Passphrasen lassen sich unverändert entsperren. Es gibt keine PIN-Wiederherstellung und keinen Ersatzschlüssel.

## Spaces-Ordner

Öffne einen Bilder-, Musik-, Sound- oder Sprache-Ordner und wähle das Schloss **PIN-Schutz** neben dem Ordnernamen. Geschützt werden die enthaltenen Ausgabedateien, ihre `.meta`-Dateien, Thumbnails, vorhandene KI-Cover und zugeordnete Chat- oder Image-Batch-Ausgabekopien. Der ursprüngliche Ordnername wird verschlüsselt gespeichert. Beim Aktivieren muss zusätzlich ein frei gewählter öffentlicher Anzeigename angegeben werden. Dieser und ein optionales KI-Cover bleiben auch gesperrt sichtbar. Verwende dafür keine vertraulichen Angaben. Andere Ordner bleiben unverändert; geschützte Inhalte werden erst nach der PIN-Eingabe geladen. Audiodateien werden wie Bilder im Browser entschlüsselt.

Ein Ordner mit bereits geschützten Chat-Bildern verwendet deren bestehenden Chat-PIN. Zwei unabhängige PINs werden nicht übereinandergelegt. Zum Verschieben einzelner Medien zwischen Ordnern muss der eigene Ordner-PIN-Schutz zunächst entfernt werden. **Gruppe auflösen** entfernt nach Bestätigung auch diesen Schutz und stellt die Medien wieder in der Gesamtansicht bereit. **Bild/Audio löschen** entfernt die Datei weiterhin vom Datenträger.

Image-Batch-Ergebnisse werden automatisch gemeinsam gruppiert. Wird dieser Ordner geschützt, verschwinden vorhandene unverschlüsselte ZIP-Caches. Ein anschließend bewusst gestarteter ZIP-Download wird nur im Arbeitsspeicher entschlüsselt zusammengestellt. Hochgeladene Ausgangsbilder und der unabhängige Plugin-Batch-Auftrag werden dadurch nicht verschlüsselt; der Schutz gilt den gewählten Ausgaben und ihren Kopien.

## Namen, Cover und Löschen

Jeder neu aktivierte PIN-Schutz benötigt einen öffentlichen Namen (1–80 Zeichen). Im PIN-Menü kann er geändert werden. Das optionale KI-Cover wird ausdrücklich per Checkbox beauftragt und läuft als eigener Auftrag über die gemeinsame Warteschlange. Nur der öffentliche Name bzw. die eingegebene Cover-Beschreibung werden verwendet, niemals der Chatverlauf. Das öffentliche Cover liegt unter `outputs/privacy-covers/`; private Inhalte bleiben verschlüsselt. Bestehende geschützte Chats ohne Anzeigenamen bleiben unverändert, bis du einen Namen setzt.

**Nach drei falschen PIN-Eingaben wird der betroffene Chat bzw. Ordner samt zugeordneten Ausgabedateien dauerhaft gelöscht.** Der Dialog zeigt die verbleibenden Versuche vor der Eingabe. Der Zähler liegt auf dem Server, wird geräteübergreifend geführt und übersteht einen Neustart. Erfolgreiches Entsperren setzt ihn zurück. Gezählt werden fehlgeschlagene lokale Schlüsselentschlüsselungen; Verbindungsfehler und das Abbrechen des Dialogs zählen nicht. Ist ein Schlüssel beschädigt, schlägt seine Entschlüsselung ebenso fehl wie bei einer falschen PIN. Nach dem dritten Versuch kann die Löschung ohne weiteren Dialog starten.

Manuelles **Ohne PIN dauerhaft löschen** erfordert eine Bestätigung, aber kein Entsperren. In Spaces gibt es dafür zusätzlich im Ordnungsmodus einen Papierkorb am geschützten Ordner. Die bisherige Aktion **Gruppe auflösen** bleibt getrennt: Sie erhält die Dateien und benötigt zum Entfernen der Verschlüsselung weiterhin den PIN. Zugeordnete laufende Aufgaben werden vor einer Löschung abgebrochen; fremde Aufgaben und Dateien bleiben erhalten. Das Löschen verwendet Dateizuordnungen und liest keine geschützten Inhalte. Weil Löschen ohne PIN ausdrücklich erlaubt ist, ist die PIN kein Schutz gegen absichtliches Löschen durch andere Nutzer deines Tailnets.

## Auf dem Gerät

Die PIN wird ausschließlich im Browser verarbeitet und niemals an OpenGym übertragen. Web Crypto leitet mit PBKDF2-SHA-256 (600.000 Durchläufe, zufälliges 128-Bit-Salz) einen AES-256-GCM-Schlüssel ab. Dieser schützt einen pro Gespräch erzeugten RSA-3072-Privatschlüssel. Der gespeicherte Datensatz enthält nur den verschlüsselten Privatschlüssel und den öffentlichen Schlüssel.

Bilder werden verschlüsselt übertragen und nach der PIN-Eingabe **im Browser** entschlüsselt. Die Bildansicht, das Teilen-Menü und Downloads verwenden die dort entschlüsselten Daten. Entschlüsselte Vorschaubilder existieren nur als begrenzt zwischengespeicherte Blob-URLs im Speicher. Weder PIN noch Schlüssel landen in localStorage oder sessionStorage.

Jeder Browser bzw. jedes Gerät muss selbst entsperren. Eine Freigabe gilt 15 Minuten und endet auch beim Neuladen. **Jetzt sperren** widerruft sie sofort auf diesem Gerät. Die Freigabe eines anderen Geräts wird dadurch nicht aufgehoben. Ein laufender Auftrag darf fertig werden und speichert weiterhin nur verschlüsselte Ausgaben.

Web Crypto benötigt einen sicheren Kontext: localhost am PC oder die HTTPS-Adresse über Tailscale am Handy. OpenGym öffnet dafür keinen öffentlichen Internetzugang.

## Auf dem PC

Die Chat-Datenbank speichert den geschützten Verlauf samt Titel und Einstellungen als verschlüsselten Datensatz. Markdown-/Meta-Exporte, Rollenspiel-Gedächtnis, Bildoriginale, Chat-Kopien und Thumbnails sind ebenfalls verschlüsselt. Bildgruppen erhalten einen neutralen Namen. Gesperrte Bilder erscheinen nicht in Spaces.

Für jede Datei wird ein eigener zufälliger AES-256-GCM-Schlüssel erzeugt und mit RSA-OAEP-SHA-256 für das Gespräch verpackt. Gesprächs-ID und authentifizierter Header binden die Datei an ihren Besitzer. Veränderte Dateien und Schlüssel eines anderen Gesprächs werden abgewiesen. Das Format beginnt mit `OGVAULT1\n`, gefolgt von einer 4-Byte-Headerlänge (Big Endian), dem UTF-8-JSON-Header und dem AES-GCM-Chiffretext einschließlich Authentifizierungstag.

MOSS verschlüsselt neue Bilder direkt aus dem RAM vor dem ersten Schreiben. Auch die Live-Vorschau und nachträgliche Thumbnails werden verschlüsselt gespeichert. Ein anderer Bildadapter muss diese geschützte Ausgabe ausdrücklich unterstützen; sonst wird die Anfrage abgewiesen. Geschützte Bilder lassen sich nicht unbemerkt als Referenz für eine ungeschützte Bildbearbeitung übernehmen. Ein bewusst entschlüsselter Export kann anschließend hochgeladen werden.

**Das ist keine Ende-zu-Ende-Verschlüsselung gegenüber dem OpenGym-PC.** Nach erfolgreicher PIN-Prüfung erhält OpenGym über die lokale bzw. Tailscale-HTTPS-Verbindung vorübergehend den entschlüsselten Gesprächsschlüssel im Arbeitsspeicher. Das ist nötig, um den Verlauf für lokale Inferenz zu lesen. Er wird nicht gespeichert und seine Freigabe läuft nach 15 Minuten ab. Der Browser entschlüsselt die Bildansicht selbst; die lokale Inferenz bleibt ein vertrauenswürdiger Endpunkt. Ein kompromittierter PC, Browser oder ein bösartiges Plugin kann freigegebene Inhalte auslesen. Plugins laufen mit den Rechten der lokalen Anwendung und sind keine isolierte Sicherheitsgrenze.

Beim Aktivieren werden die zugehörigen vorhandenen Dateien verschlüsselt, alte Vorschau-Caches entfernt und die SQLite-Dateien bereinigt. Vorhandene externe Exporte, Downloads, Backups, Windows-Dateiversionen, Auslagerungsdateien und frühere SSD-Blöcke können damit nicht zuverlässig gelöscht werden. Der PIN-Schutz verspricht keine nachträgliche forensische Löschung.

Wird die erstmalige Verschlüsselung durch einen Schreibfehler oder einen Neustart unterbrochen, meldet OpenGym diesen Zustand. Erneutes Entsperren mit der bereits gewählten PIN setzt sie fort. Erst nach erfolgreichem Abschluss gilt die Migration als fertig. Während laufender Modellaufgaben wird keine bestehende Unterhaltung umgeschrieben.

**PIN-Schutz entfernen** verlangt eine entsperrte Sitzung und eine Bestätigung. Danach werden die zugehörigen Dateien wieder unverschlüsselt gespeichert. **Chat löschen** entfernt auch ohne PIN Verlauf, Gedächtnis, erzeugte Bildoriginale, Chat-Kopien und zugehörige Vorschauen vom Datenträger.

## English

Open a conversation's title menu and choose **Protect with a PIN**. Protection applies to that chat and its generated images, including roleplay memory. In Spaces, the lock beside an open folder's name protects its output media, metadata, thumbnails, covers and associated output copies. New PINs use exactly four digits without confirmation or strength checks. Existing passphrases still work. There is no recovery mechanism for a forgotten PIN.

The PIN stays in your browser. Images are encrypted on disk and decrypted on the viewing device after unlocking. Each browser unlocks separately for 15 minutes; reloading locks it again. PINs and keys are never placed in browser storage. Use localhost or Tailscale HTTPS.

This is encrypted local storage with client-side image decryption, **not zero-knowledge end-to-end encryption against the inference PC**. Local inference temporarily needs the unlocked conversation key in RAM. It is never saved. Existing external copies, backups and OS swap files are outside this protection. Only install trusted plugins.

Public names and explicitly requested AI covers remain visible while locked. Three incorrect PIN entries permanently delete that protected area and its associated output files; successful unlocking resets the server-side counter. Manual deletion requires confirmation but no PIN. Cancelling or network failures do not count as incorrect entries.
