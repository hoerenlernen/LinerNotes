# Installation

## Deutsch

Dies ist eine frühe Veröffentlichung für die in der README beschriebene Linn-Anlage. Ein Download installiert weder Linn/MinimServer noch Roon oder Navidrome. Python 3.13 oder 3.14 wird empfohlen. Der Server muss den Linn erreichen; SSDP-Gerätesuche funktioniert normalerweise nur im selben lokalen Netz. Ohne auffindbaren oder explizit konfigurierten Player startet der Server nicht.

### 1. Server vorbereiten

Beispiel Debian, als normaler Benutzer (nur Paketinstallation mit sudo):

```sh
sudo apt-get update
sudo apt-get install python3 python3-venv git ffmpeg
git clone https://github.com/hoerenlernen/LinerNotes.git
cd LinerNotes
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p ~/.config/liner
cp .env.beispiel ~/.config/liner/liner.env
chmod 600 ~/.config/liner/liner.env
```

Existiert bereits eine Konfiguration, diese ergänzen statt überschreiben. Auf macOS Python und ffmpeg separat bereitstellen; danach dieselben Schritte ab `git clone`.

### 2. Konfiguration anpassen

In `~/.config/liner/liner.env` absolute Pfade verwenden; keine Shell-Variablen oder `~` in Werten. Werte mit Leerzeichen in Anführungszeichen setzen. Die Datei wird als Daten gelesen, nicht als Shell-Skript ausgeführt. Vorhandene Umgebungsvariablen haben Vorrang. `LINER_ENV` kann eine andere Datei auswählen.

- `LINER_MUSIC_ROOT`: vorhandenes Verzeichnis der FLAC-Bibliothek, für den Dienst lesbar.
- `LINER_DB` und `LINER_COVERDIR`: optional eigene beschreibbare Pfade; standardmäßig `data/` im Projekt. Index und Server müssen dieselbe Datenbank verwenden.
- `LINER_BIND`: standardmäßig `127.0.0.1`. Für direkten LAN-Zugriff die LAN-IP des Servers eintragen.
- `LINER_CALLBACK_BASIS`: vollständige Adresse wie `http://192.168.1.10:5060/notify`, die der Linn erreichen kann. `/notify` nicht weglassen. Bei Bindung nur an localhost ist ein passend eingerichteter Proxy für den Callback nötig.
- Player und MinimServer werden gesucht. Falls nötig `LINN_HOST`, tatsächlichen `LINN_PORT`, `LINN_UDN` beziehungsweise `MINIM_BASIS`, `MINIM_UDN` setzen. Port und UDN nicht aus der Beispielkonfiguration übernehmen. Die aktuellen URLs werden gerätespezifisch aufgebaut; siehe Geräteanbindung.
- Navidrome optional: API-Adresse und Zugangsdaten eintragen; für genaue Dateizuordnung zusätzlich die Datenbank nur lesbar bereitstellen. Ohne Navidrome `NAVIDROME_SPIEGELN=0` setzen.

Keine eigene Benutzeranmeldung: nur vertrauenswürdige Geräte dürfen den Server erreichen. Nicht ungeschützt ins Internet freigeben. Ein Browser-Origin-Check ersetzt keine Zugriffskontrolle. Bei einem Reverse Proxy Host und Origin konsistent weiterreichen und Zugriff durch VPN oder Authentifizierung schützen; `/notify` muss separat nur für den tatsächlichen Linn zugänglich sein. Die direkte Callback-Prüfung erwartet dessen Quell-IP, daher den Callback möglichst direkt im LAN führen.

**Callback über nginx, wenn der Dienst nur an localhost gebunden ist.** Ein eigener Port nimmt ausschließlich `/notify` und nur vom Player an (Beispieladressen: Server `192.0.2.10`, Player `192.0.2.20`):

```nginx
server {
    listen 192.0.2.10:5061;
    client_max_body_size 1m;
    location ^~ /notify {
        allow 192.0.2.20;   # nur der Player
        deny all;
        proxy_pass http://127.0.0.1:5060;
        proxy_set_header Host            $host;
        proxy_set_header X-Real-IP       $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 10s;
    }
    location / { return 404; }
}
```

Dazu in der Konfiguration `LINER_CALLBACK_BASIS=http://192.0.2.10:5061/notify` (vollständige URL) und `LINER_HINTER_PROXY=1`, damit der Dienst die Quell-IP aus `X-Forwarded-For` liest; vertraut wird dabei nur `127.0.0.1`. Zusätzlich kann eine Firewall-Regel den Port auf den Player begrenzen. Der Dienst beantwortet jedes NOTIFY sofort und wertet Laufzeitmeldungen aus dem Rumpf aus; ein langsamer Callback lässt den Player sonst das Abo verwerfen.

### 3. Index und Start

```sh
.venv/bin/python bin/index.py
.venv/bin/python bin/server.py
```

Browser: `http://SERVER-LAN-IP:5060`. Den Server laufen lassen. Die Datenbank wird beim ersten Start initialisiert; vollständige Albumdaten brauchen den Index und passende Dateimetadaten. Prüfen: aktueller Titel, Albumzuordnung, Cover, Pause/Play und bei vorhandenem MinimServer die Suche. Hardware-/Quellenunterschiede können einzelne Funktionen einschränken.

Optional DR berechnen (kann lange dauern, liest/dekodiert die Musik):

```sh
.venv/bin/python bin/dr-scan.py --jobs 2
```

Der DR-Wert stammt aus der Projektimplementierung und ist keine zertifizierte Messung. `bin/liner-pflege.sh` aktualisiert Index und DR. Externe Metadaten werden separat mit `bin/enrich-alle.sh` abgefragt; vorher dessen Quellen und optionale Zugangsdaten prüfen. Musikdateien werden dabei nicht verändert. `tagvault.py restore --apply` ist dagegen ausdrücklich ein schreibendes Wartungswerkzeug.

### Stöbern: Werke, Übersicht, Hördaten

Der Index leitet aus den Tags Künstler, Werke und Ausgaben ab. Ausgaben desselben Albums (Original, Deluxe, Remaster, Discs in eigenen Ordnern) werden zu einem Werk zusammengefasst; „Abspielen“ auf einer Werkkarte spielt die Hauptausgabe. Einzelfälle lassen sich in `data/werk-ausnahmen.json` festlegen (`{"zusammen": [["Ordner A", "Ordner B"]], "getrennt": [["Ordner C"]]}`), `LINER_WERKE=0` zeigt alle Ausgaben einzeln.

**Scrobbeln und Hörzahlen.** Grundsatz: in beliebig viele Dienste scrobbeln, Hörzahlen aus genau *einer* Quelle lesen. Last.fm und ListenBrainz enthalten dieselben Wiedergaben, wenn beide beliefert werden – zusammengezählt stünde alles doppelt.

- `LINER_SCROBBELN_AN=lastfm,listenbrainz` – wohin die Wiedergaben des Linn gehen. Andere Player (Navidrome, Roon …) scrobbeln selbst; dieser Server sendet nur, was über den Linn läuft. Jeder Dienst hat eine eigene Warteschlange mit Wiederholung: fällt einer aus, wartet nur dieser. Ein Dienst ohne Zugang sammelt und sendet nach, sobald der Zugang eingetragen ist. Bereits Gesendetes wird einem neu hinzugekommenen Dienst *nicht* nachgereicht – die Vergangenheit kommt per Import (unten).
- `LINER_HOERDATEN=lokal | lastfm | listenbrainz` – Quelle für „Am häufigsten gehört“ (Standard `lokal`: nur, was dieser Server selbst mitgeschrieben hat). `lastfm` braucht `LASTFM_API_KEY` und `LASTFM_BENUTZER` (mehrere Konten mit Komma, z. B. ein altes und das heutige), `listenbrainz` braucht `LISTENBRAINZ_BENUTZER`. Abgeholt wird, was konfiguriert ist, gezählt nur die gewählte Quelle.
- Zuordnung je Werk: zuerst über die Aufnahme-MBID (ListenBrainz liefert sie oft mit, eigene Scrobbles aus dem Tag `musicbrainz_trackid`), sonst über Künstler- und Titelnamen (normalisiert). Nicht eindeutig zuordenbare Wiedergaben zählen nicht. Die Zählung ist nur so vollständig wie die Historie – Zeiträume, in denen nicht gescrobbelt wurde, fehlen.
- Abruf im Pflegelauf mit Anreicherung (`bin/lastfm-verlauf.py`, holt Last.fm und ListenBrainz): Erstabruf je Konto ganz und fortsetzbar, danach nur Neues. `bin/lastfm-verlauf.py --vergleich` stellt beide Dienste je Jahr nebeneinander und zeigt die Quote je Quelle, ohne etwas zu ändern – sinnvoll vor einem Wechsel der Quelle.
- Vorhandene Last.fm-Historie zu ListenBrainz bringen: entweder mit dem Import auf listenbrainz.org oder mit `bin/listenbrainz-import.py --konten <name>[,<name>] [--schreiben]` (aus der bereits geholten Historie, Original-Zeitpunkte, fortsetzbar; ohne `--schreiben` nur Probelauf). ListenBrainz fasst identische Wiedergaben zusammen, ein doppelter Import erzeugt keine Doppel.
- Die App zeigt unter Einstellungen nur an, woher die Hörzahlen kommen und wohin gescrobbelt wird; Konten und Token stehen ausschließlich in `liner.env`. „Am häufigsten gehört“ lässt sich dort ausblenden.

„Zuletzt gehört“ nimmt zusätzlich den eigenen Verlauf des Servers.

### Mitwirkende und Musikerseite

Wer auf einem Titel spielt, singt, komponiert oder produziert hat, liest der Server aus den Datei-Tags (`personnel` in den Formen von Qobuz und Discogs, `performer` und `involvedpeople` wie von Picard geschrieben, dazu `composer`, `lyricist`, `arranger`, `conductor`, `orchestra`, `producer`, `engineer`, `mixer`, `remixer`). Bei jeder Angabe steht, aus welchem Tag sie stammt; geraten wird nichts. Rollen erscheinen deutsch (`app/rollen.json`), Unbekanntes so, wie es getaggt ist. Verlage, Labels, Management und Ähnliches werden nicht als Personen geführt.

- Albumseite: je Titel Musik und Komposition (bei Klassik Dirigent, Orchester, Solisten zuerst); Produktion, Technik und Gestaltung nur in der vollen Liste. Wer auf jedem Titel steht, erscheint einmal darüber („Auf allen Titeln“).
- Musikerseite: Rollen, „Spielt auf“ (Alben anderer Künstler mit Zahl der Titel), „Oft zusammen mit“ (aus gemeinsamen Credits), „Alle Titel abspielen“. Künstler und Musiker teilen sich eine ID: wer eigene Alben hat, hat auch eine Künstlerseite, beide verweisen aufeinander.
- Zusammengeführt werden nur Schreibvarianten desselben Namens (Groß/klein, Akzente, Anführungszeichen, „Jr.“, Discogs-Zähler wie „(4)“). Ein Spitzname in Anführungszeichen wird nur dann mit dem Namen ohne ihn gleichgesetzt, wenn es genau eine solche Form gibt. Alles Weitere – etwa Initialen („G. Moroder“) – nur über eine Aliasdatei: `LINER_PERSONEN_ALIAS` (Standard `data/personen-alias.json`, Inhalt `{"Variante": "Hauptname"}`).
- Bekannte Grenze: Gleichnamige verschiedene Personen werden zu einer, solange es keinen Abgleich über MusicBrainz-IDs gibt.
- Abschalten: `LINER_MITWIRKENDE=0` (die Tabelle bleibt leer, die Anzeige entfällt).

### Startseite, Gemerkt, Später hören

- Die App startet mit **Entdecken**: Zuletzt gehört, Neu hinzugefügt, Später hören, Deine Woche (Top-Künstler und Top-Alben nach Hördauer der letzten 7 Tage, aus der gewählten Hördaten-Quelle, nachts berechnet), Deine Playlisten, Genres, Jahrzehnte. Leere Reihen zeigen einen Hinweis.
- **Favoriten** (Herz) sind Navidrome-Sterne für Titel, Alben und Künstler – dieselben wie in anderen Navidrome-Apps. Titel laufen über die Merkliste, die nach Navidrome gespiegelt wird; nur dort markierte Titel holt die Seite „Gemerkt“ herüber.
- **Später hören** ist eine eigene Liste (`data/spaeter.db`) für Titel, Alben und Künstler. Abspielen nimmt nichts heraus.
- Im Kontextmenü jedes Titels, Albums und Künstlers: „Favorit“ und „Später hören“.
- Ein Wiedergabestart wechselt zu „Es läuft“ (Einstellung „Nach Abspielen“: Hier bleiben). Anhängen bleibt auf der Seite.

### Playlisten

Playlisten liegen ausschließlich in Navidrome; die App liest und ändert sie über dessen Subsonic-API (`NAVIDROME_URL`, `NAVIDROME_USER`, `NAVIDROME_PASS`) und liest die Reihenfolge lesend aus `navidrome.db` (`NAVIDROME_DB`). Gezeigt werden die Listen des eigenen Kontos, keine Smart-Playlisten.

- In der App: Reihe „Deine Playlisten“ in Entdecken, „Alle“ führt zur Übersicht (Eigene · Von Jarv). Playlist-Seite mit Abspielen, Zufällig, Anhängen, Umbenennen, Löschen; je Titel Kontextmenü (nach oben/unten, an den Anfang, entfernen, zum Album). „Zu Playlist hinzufügen…“ im Kontextmenü von Album, Suche, Es läuft und Gemerkt; Listen, die den Titel schon enthalten, sind markiert.
- „Von Jarv“ heißt automatisch ausgewählt: Kommentar „Jarv: wie …“ oder mit Anlass, oder Name „Ab <Song> <Datum>“. Von Jarv angelegte Listen mit vorgegebenen Titeln („… / liste / …“) zählen als eigene.
- Änderungen nennen den zuletzt gesehenen Stand; wurde die Liste inzwischen anderswo geändert, lehnt der Server ab (409) statt zu überschreiben. Vor dem Löschen sichert er den Inhalt als JSON in `data/geloeschte-playlisten/`.
- Abschalten: `LINER_PLAYLISTEN=0`.

**Kopien für Linn/MinimServer.** Der Linn sieht Playlisten nur als m3u8 im Musikordner, den der Liner-Dienst nicht beschreiben darf. Das übernimmt `bin/linn-playlisten.py` als Benutzer-Unit (Beispiele in `doku/beispiele/liner-linn-playlisten.{service,path,timer}`): die Path-Unit startet den Abgleich sofort, wenn Liner nach einer Änderung `data/playlisten-geaendert` schreibt, der Timer alle 5 Minuten für Änderungen aus anderen Apps. Geschrieben wird nur Geändertes; gelöscht werden nur Dateien, die das Werkzeug selbst angelegt hat. Danach MinimServer-Rescan über `LINER_MINIM_RESCAN`.

```
cp doku/beispiele/liner-linn-playlisten.* ~/.config/systemd/user/   # Pfade darin anpassen
systemctl --user daemon-reload
systemctl --user enable --now liner-linn-playlisten.path liner-linn-playlisten.timer
.venv/bin/python bin/linn-playlisten.py --probe                      # zeigt, was sich ändern würde
```

### Suche

Die Suche der App liest einen Volltextindex in `liner.db` (SQLite FTS5), den jeder Indexlauf am Ende neu aufbaut (bei rund 4000 Alben wenige Sekunden). Ergebnisse kommen gegliedert: Künstler, Alben (je Werk einmal, nicht jede Ausgabe), Titel (aus der Hauptausgabe), Mitwirkende (Personen ohne eigene Alben, mit Rollen) und Genres; leere Gruppen entfallen.

- Akzente und Satzzeichen spielen keine Rolle (Björk = Bjork, AC/DC = ac dc), das letzte Wort darf unvollständig sein. Mehrere Wörter dürfen sich auf Interpret und Titel verteilen („dylan blonde“).
- Findet die genaue Suche nichts, folgt eine Ähnlichkeitssuche für Tippfehler („motorhed“); solche Treffer sind gekennzeichnet.
- Auf dem Apple TV: Systemsuche mit Diktat (Mikrofontaste der Siri Remote).
- Endpunkte: `GET /api/suche?q=…&je=8`, `GET /api/suche/{gruppe}?q=…&ab=0&anzahl=50`.
- Grenzen: Titel werden so gefunden, wie sie getaggt sind (ein deutsch gesprochener Werktitel findet einen englisch getaggten nicht); „ß“ und „ss“ gelten als verschieden.
- Zurück zur alten MinimServer-Suche: `LINER_SUCHE=minim`.

„Hinzugefügt“ wird beim ersten Indexlauf eines Albumordners gesetzt und ist erst ab Einführung dieser Funktion verlässlich; ältere Alben haben noch kein Datum.

### 4. Optional dauerhaft starten

Die Beispiel-Unit unter `beispiele/linernotes.service` setzt den Clone unter `~/LinerNotes` voraus. Bei anderem Installationsort beide Pfade anpassen.

```sh
mkdir -p ~/.config/systemd/user
cp doku/beispiele/linernotes.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now linernotes
journalctl --user -u linernotes
```

Für Start ohne Benutzeranmeldung kann ein Administrator `loginctl enable-linger BENUTZERNAME` aktivieren. Vor Indexläufen müssen Musiklaufwerke eingehängt sein. Datenbank, Cover und Konfiguration unabhängig vom Quellcode sichern. Keine vorhandene Produktions-Unit blind ersetzen.

### 5. Hören-Lernen und Apple TV

Das optionale [Inhaltsrepository](https://github.com/hoerenlernen/hoeren-lernen) separat klonen und seinen absoluten Pfad als `HOERENLERNEN_PFAD` eintragen. Der Server sucht darin rekursiv nach `*_Hoeren.md`; nur passende Aufnahmen zeigen Hinweise. Die eigene Inhaltslizenz bleibt erhalten. Nach Änderungen neu starten oder den Endpunkt `/api/hoerenlernen/neu-einlesen` per POST aufrufen. Das Pull-Werkzeug benötigt `HOERENLERNEN_PFAD` ausdrücklich in seiner Prozessumgebung; es lädt die Konfigurationsdatei nicht selbst.

Die native App wird separat gebaut: [Apple-TV-Anleitung](../tvos/README.md). Auf dem Apple TV die vom Gerät erreichbare Serveradresse einstellen, nicht `localhost`.

## English

This early release targets the Linn setup described in the README. It does not install the player, MinimServer, Roon or Navidrome. Python 3.13 or 3.14 is recommended. The server must reach the Linn; discovery normally requires the same local network. Without a discovered or explicitly configured player, startup stops.

1. On Debian install `python3 python3-venv git ffmpeg` using apt, then run the clone, virtual-environment and dependency commands in step 1 above. On macOS provide Python and ffmpeg separately. Run the application as a regular user.
2. Copy `.env.beispiel` to `~/.config/liner/liner.env`, protect it with `chmod 600` and edit it. Preserve any existing configuration. Use absolute paths, quote spaces, and do not use shell expansion. Existing environment variables take precedence; `LINER_ENV` selects an alternative configuration file.
3. Set `LINER_MUSIC_ROOT` to your readable FLAC library. Optional `LINER_DB` and `LINER_COVERDIR` choose writable application storage; defaults are under `data/`. Index and server must use the same database. Keep media mounted before indexing.
4. `LINER_BIND` defaults to localhost. For direct LAN access set the server's LAN IP. Set `LINER_CALLBACK_BASIS` to the complete player-reachable URL, including `/notify`, for example `http://192.168.1.10:5060/notify`. Direct LAN callbacks preserve the player source IP required by the callback check.
5. Discovery can be replaced by explicit `LINN_HOST`, actual `LINN_PORT` and `LINN_UDN`; similarly configure MinimServer with `MINIM_BASIS` and `MINIM_UDN`. Example values are placeholders. Device-specific URL construction is explained in the architecture guide.
6. Navidrome is optional: set API credentials and, for exact file matching, provide read-only database access. Set `NAVIDROME_SPIEGELN=0` to disable it.
7. Run `.venv/bin/python bin/index.py`, then `.venv/bin/python bin/server.py`. Open `http://SERVER-LAN-IP:5060`. Check current track, album matching, covers, controls and optional MinimServer search. Database tables are created automatically, but full local matching requires an index and suitable file metadata.
8. Optionally run `.venv/bin/python bin/dr-scan.py --jobs 2`. This can take a long time and is not a certified DR measurement. `bin/liner-pflege.sh` refreshes the index and DR results. External enrichment is separate (`bin/enrich-alle.sh`); review sources and optional credentials first. Normal operation reads music files; `tagvault.py restore --apply` explicitly writes tags.

For unattended Linux operation, adapt the user service in [beispiele/linernotes.service](beispiele/linernotes.service), copy it to `~/.config/systemd/user/`, then use the systemctl commands above. Its paths assume `~/LinerNotes`. An administrator can enable user lingering for startup without login. Back up application data and configuration separately; do not overwrite an existing production service blindly.

There is no built-in login. Restrict access to trusted devices or a secured VPN/access gateway; never expose the API unprotected. Origin checks are not authentication. A reverse proxy must preserve consistent Host/Origin values and enforce access control. Keep `/notify` restricted to the actual player, preferably using a direct LAN callback.

Clone [Hören-Lernen](https://github.com/hoerenlernen/hoeren-lernen) separately and set its absolute path as `HOERENLERNEN_PFAD`. The server reads matching `*_Hoeren.md` files recursively; their separate content licence applies. Restart or POST to `/api/hoerenlernen/neu-einlesen` after changes. The optional pull shell script expects the path in its process environment and does not load the configuration file itself.

For the optional native app see [Apple TV](../tvos/README.md#english). Use a server address reachable from the TV, not localhost.
