# PIN-Schutz für einzelne Chats

Im normalen Chat und im Rollenspiel öffnet ein Klick auf den Gesprächstitel die Einstellungen. **Mit PIN schützen** verschlüsselt den gewählten Chat einschließlich seiner erzeugten Bilder. Andere Chats bleiben unverändert. Temporäre Chats werden weiterhin nicht gespeichert.

Verwende mindestens acht Zeichen, besser eine lange, eindeutige Passphrase. Es gibt keine PIN-Wiederherstellung und keinen Ersatzschlüssel. Ohne PIN ist auch eine Sicherung der verschlüsselten Dateien nicht lesbar.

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

**PIN-Schutz entfernen** verlangt eine entsperrte Sitzung und eine Bestätigung. Danach werden die zugehörigen Dateien wieder unverschlüsselt gespeichert. **Chat löschen** entfernt wie bisher Verlauf, Gedächtnis, erzeugte Bildoriginale, Chat-Kopien und zugehörige Vorschauen vom Datenträger.

## English

Open a conversation's title menu and choose **Protect with a PIN**. Protection applies to that chat and its generated images, including roleplay memory. Use at least eight characters, preferably a strong passphrase. There is no recovery mechanism for a forgotten PIN.

The PIN stays in your browser. Images are encrypted on disk and decrypted on the viewing device after unlocking. Each browser unlocks separately for 15 minutes; reloading locks it again. PINs and keys are never placed in browser storage. Use localhost or Tailscale HTTPS.

This is encrypted local storage with client-side image decryption, **not zero-knowledge end-to-end encryption against the inference PC**. Local inference temporarily needs the unlocked conversation key in RAM. It is never saved. Existing external copies, backups and OS swap files are outside this protection. Only install trusted plugins.
