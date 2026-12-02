# LinerNotes

**Das digitale Booklet auf dem großen Bildschirm – für Linn und andere OpenHome-Geräte.**
**The digital booklet on the big screen – for Linn and other OpenHome devices.**

[Deutsch](#deutsch) · [English](#english)

> Hobbyprojekt, entstanden aus der eigenen Hörpraxis. Hilfe bei Fragen nach Möglichkeit, aber ohne Zusage. Getestet ist LinerNotes bisher nur mit einem Linn-Streamer.
>
> A hobby project, born from everyday listening at home. Help with questions where possible, but without any promise. So far LinerNotes has only been tested with a Linn streamer.

## Deutsch

### Die Idee

Bei Schallplatten und CDs gehörte das Booklet zum Musikhören. Man konnte nachlesen, wer mitspielt, wie eine Aufnahme entstanden ist und was hinter einem Album steckt. Bei digitalen Medien gibt es diese Begleitmaterialien weiterhin – oft als PDF oder als Informationen in einer App. Zum Lesen greift man dann aber zum iPad, einem anderen Tablet oder zum PC oder Mac.

LinerNotes entstand aus dem Wunsch, diese Informationen beim Hören auf dem Fernseher zu sehen: gut lesbar, vom Sofa aus, passend zur laufenden Musik.

Zugleich ist die Apple-TV-App eine vollständige Oberfläche für die eigene Musiksammlung: alle Alben und Künstler bequem durchstöbern, suchen und abspielen – ähnlich wie mit Roon oder der Linn-App (Kazoo), nur auf dem Fernseher und mit dem Booklet im Mittelpunkt. Streamingdienste, Multiroom und Klangbearbeitung bietet LinerNotes nicht; abgespielt wird die eigene Bibliothek über den Player. Dazu gehören eine native App für Apple TV, ein selbst betriebener Server und eine Browseroberfläche. Die optionale Verbindung zu [Hören-Lernen](https://github.com/hoerenlernen/hoeren-lernen) ergänzt zeitlich passende Hörhinweise: ein Instrument, ein Wechsel im Arrangement oder ein Detail, das man sonst vielleicht überhört.

**Wichtig zum aktuellen Umfang:** Die Booklet-Idee beschreibt die Motivation. LinerNotes zeigt verfügbare Albumtexte, Mitwirkende, Metadaten und Hörhinweise. Einen Viewer für mehrseitige PDF-Booklets gibt es noch nicht.

Ein Projekt von **Goran Ristic**.

### Was LinerNotes heute kann (Stand Dezember 2026)

**Apple-TV-App**

- **Es läuft:** Titel, Künstler und Album mit Verweisen, „Titel 3 von 9“, Fortschritt mit Format, Bitperfekt-Prüfung und Dynamikumfang (DR) in einer Zeile, die Mitwirkenden des Titels (zur Musikerseite) und die ersten Zeilen des Albumtexts. Der ganze Text öffnet sich als Ebene.
- **Entdecken:** Zuletzt gehört, Neu hinzugefügt, Später hören, Deine Woche (Hördauer der letzten 7 Tage), Deine Playlisten, Genres und Jahrzehnte.
- **Künstler, Alben, Werke:** Ausgaben eines Albums (Remaster, Deluxe) werden zu einem Werk zusammengefasst; Sortierung, Filter und Buchstabenindex.
- **Musikerseiten:** Wer auf welchen Titeln spielt, singt, komponiert oder produziert, aus den Datei-Tags, mit „Oft zusammen mit“.
- **Suche:** Volltextsuche über Künstler, Alben, Titel, Mitwirkende und Genres, tolerant gegenüber Tippfehlern und Akzenten. Diktieren über das Mikrofon der Siri Remote.
- **Playlisten:** angelegt, sortiert und bearbeitet in Navidrome; eine Kopie für den Linn wird automatisch abgeglichen.
- **Gemerkt:** Favoriten (Navidrome-Sterne für Titel, Alben und Künstler) und eine eigene Liste „Später hören“.
- **Mini-Steuerleiste** auf allen Seiten: Cover, Titel, Fortschritt, Zurück / Play-Pause / Weiter, Lautstärke und der Raum des Players. Play/Pause der Fernbedienung wirkt überall.
- **Ruhemodus:** Läuft Musik und gibt es einige Minuten keine Eingabe, zeigt die App das Cover im Vollbild auf einer Farbe aus dem Cover, wahlweise mit wechselnden Liner-Notes-Tafeln (Mitwirkende, Erscheinungsjahr, ein Satz aus dem Albumtext). Gegen Einbrennen wandert der Inhalt langsam und wird bei Pause abgedunkelt.
- **Sprachen:** Deutsch und Englisch; die App folgt der Systemsprache des Apple TV. Weitere Sprachen sind willkommen, siehe [Übersetzungen](#übersetzungen).

**Server und Browser**

- Steuerung des Linn über OpenHome (bei Wiedergabe über Roon gehen die Befehle an Roon).
- Hörzahlen aus Last.fm oder ListenBrainz; Linn-Wiedergaben werden an beide gescrobbelt.
- Hörhinweise aus Hören-Lernen für entsprechend vorbereitete Alben.
- Die Browseransicht zeigt laufenden Titel, Bibliothek, Hörverlauf und Merkliste.

### Einblicke

![Es läuft](doku/screenshots/de-now-playing.png)
*Es läuft: Titel, Album, Format und Mitwirkende des laufenden Titels.*

![Entdecken mit Mini-Steuerleiste](doku/screenshots/de-discover.png)
*Entdecken. Unten die Mini-Steuerleiste, die auf allen Seiten erscheint, solange etwas läuft.*

![Ruhemodus mit Liner Notes](doku/screenshots/de-ambient-mode.png)
*Ruhemodus mit Liner-Notes-Tafeln.*

| | |
| --- | --- |
| ![Künstler](doku/screenshots/de-artist.png) | ![Album](doku/screenshots/de-album.png) |
| ![Musiker](doku/screenshots/de-musician.png) | ![Suche](doku/screenshots/de-search.png) |
| ![Playlisten](doku/screenshots/de-playlists.png) | ![Alben mit Mini-Steuerleiste](doku/screenshots/de-control-bar.png) |

*Aufnahmen aus dem tvOS-Simulator. Albumtexte und Playlist-Namen sind Platzhalter. Fremde Cover unterliegen eigenen Rechten, siehe [Rechtehinweise](NOTICE.md).*

![Browser: Albumansicht mit Hörhinweis](doku/screenshots/safari-hoeren-lernen.png)
*Browseransicht in Safari mit einem Hörhinweis aus Hören-Lernen. Die Adresse ist eine Beispieladresse.*

### Voraussetzungen und Grenzen

**Linn ist die implementierte und im Alltag erprobte Player-Anbindung.** Weitere OpenHome-Streamer kommen grundsätzlich infrage; Unterstützung für andere Geräte darf durch Beiträge ihrer Nutzer wachsen. Ein Netzwerkstreamer ist nicht automatisch ein OpenHome-Gerät – entscheidend sind Modell und Schnittstellen.

| Baustein | Rolle und derzeitiger Stand |
| --- | --- |
| Linn-Player im Netzwerk | Für den Betrieb erforderlich. Wiedergabestatus und Steuerung über die OpenHome-Dienste des Linn. Andere OpenHome-Geräte sind nicht pauschal als kompatibel bestätigt. |
| Rechner für den LinerNotes-Server | Python-Umgebung mit den Paketen aus `requirements.txt`; im bisherigen Betrieb Debian. Der Rechner muss während der Nutzung laufen und den Player erreichen. |
| Eigene Musikbibliothek | Lesezugriff auf die FLAC-Dateien und ein aufgebauter LinerNotes-Index; schreibbarer Speicher für die eigene Datenbank und Cover. |
| MinimServer | Bibliothekssuche im Browser und Auflösung abspielbarer URLs. Andere Medienserver sind nicht verifiziert. |
| Navidrome | Optional: Playlisten, Sterne (Favoriten) und Merkliste. Braucht API-Zugang und lesenden Zugriff auf die Navidrome-Datenbank. |
| Roon | Optional. Läuft Roon am Linn, gehen Wiedergabebefehle an Roon. |
| Apple TV | Optional für die native App. Gebaut mit Xcode auf einem Mac und für das eigene Gerät signiert – der Quellcode ist keine fertig installierte App. |
| Hören-Lernen | Optionales, separates Inhaltsrepository für Hörhinweise. |

MinimServer bietet eine [dauerhaft kostenlose Starter Edition](https://minimserver.com/starter.html); ihre Eignung für alle Funktionen ist noch nicht getestet.

### Einrichtung

Die [Installationsanleitung](doku/installation.md) beschreibt Aufbau und Einrichtung; sie richtet sich an technisch interessierte Nutzer. Die Konfigurationsvorlage ist [`.env.beispiel`](.env.beispiel), der Serverstart [`bin/start.sh`](bin/start.sh), die Apple-TV-App steht in [`tvos/`](tvos/README.md).

Browser und TV-App müssen den Server erreichen, für Ereignismeldungen auch der Linn. Die Steuerungs-API hat keine eigene Benutzeranmeldung: Zugriff nur aus einem vertrauenswürdigen Heimnetz oder über einen abgesicherten Zugang/VPN.

**Maximale Lautstärke:** Die Obergrenze wird im Player selbst eingestellt, bei Linn in Konfig bzw. der Linn-App (Volume Limit). Sie gilt für alle Steuerungen, also auch für LinerNotes. LinerNotes setzt keine eigene Obergrenze; optional lässt sich mit `LINER_VOL_MAX` eine niedrigere festlegen. Pro Befehl ändert LinerNotes die Lautstärke um höchstens fünf Schritte (`LINER_VOL_SCHRITT_MAX`), auch beim direkten Setzen eines Werts.

Musikdateien werden im normalen Betrieb nur gelesen. Das gesonderte Wartungswerkzeug `tagvault.py restore --apply` kann Tags schreiben und gehört nicht zum normalen Start.

Neue Alben erfordern keinen Neubau der App: `python3 bin/index.py` aktualisiert den Index auf dem Server; Importwerkzeuge können das nach einem Import aufrufen.

### Was noch fehlt

- Mitwirkende über MusicBrainz abgleichen (heute nur aus den Datei-Tags; gleichnamige Personen sind nicht unterscheidbar).
- „Mehr wie das“ und ein Radio nach Klang.
- Siri: „Spiele … in LinerNotes“ – machbar, noch nicht gebaut.
- Eine Installationsanleitung, die ohne Vorwissen funktioniert.
- Weitere OpenHome-Geräte (Rückmeldungen von Besitzern willkommen).
- Weitere Übersetzungen.

### Bekannte Einschränkung

Nach einer Pause in Roon ließ sich die Wiedergabe in der Referenzanlage über Play im Browser nicht immer fortsetzen; die Ursache ist offen.

### Übersetzungen

Die App und alle Texte, die der Server in der App anzeigt, gibt es auf Deutsch und Englisch. Albumtexte, Titel und Namen werden nicht übersetzt. Als Nächstes wünschen wir uns **Französisch, Italienisch und Spanisch** – jede andere Sprache ist ebenso willkommen, zum Beispiel Japanisch oder Chinesisch.

**Eine Sprache ergänzen, ohne zu programmieren:**

1. Eine Übersetzungsdatei anfordern: ein Issue mit der Vorlage „Translation“ öffnen. Wer Python hat, erzeugt sie selbst mit `python3 bin/uebersetzung.py vorlage fr` (Sprachcode statt `fr`).
2. Die Datei `uebersetzung-fr.json` ist **eine** Datei für App und Server. Links steht der englische Text, rechts wird übersetzt. Platzhalter wie `%@`, `%lld`, `%s` oder `%d` bleiben stehen. Leere Felder zeigen später Englisch.
3. Die ausgefüllte Datei an das Issue hängen oder als Pull Request einreichen. Wir tragen sie mit `python3 bin/uebersetzung.py einlesen uebersetzung-fr.json` ein; `python3 bin/uebersetzung.py stand` zeigt, wie vollständig jede Sprache ist.

Technisch landen die App-Texte im String Catalog [`tvos/LinerNotes/Localizable.xcstrings`](tvos/LinerNotes/Localizable.xcstrings) (Basissprache Englisch), die Servertexte in [`app/sprachen/`](app/sprachen). Die App schickt ihre Sprache mit, der Server fällt bei unbekannten Sprachen auf Englisch zurück. Ein Test prüft, dass in keiner Sprache ein Schlüssel fehlt.

### Mitmachen

Erfahrungen mit anderen Geräten, nachvollziehbare Fehlermeldungen, Übersetzungen, Dokumentation und Verbesserungsvorschläge sind willkommen; siehe [CONTRIBUTING.md](CONTRIBUTING.md). Zugangsdaten, private Konfiguration und Musikdateien gehören nicht in Issues oder Pull Requests. Für Geräteanbindungen beschreibt [Geräteunterstützung und Architektur](doku/geraeteanbindung.md) Datenfluss und Einstiegspunkte.

### Lizenz

LinerNotes ist freie Software unter der **GNU General Public License, Version 3 (GPL-3.0-only)**. Copyright © 2026 Goran Ristic und Mitwirkende. Nutzung, Veränderung und Weitergabe sind unter den Bedingungen der [GPLv3](LICENSE) erlaubt; Copyright-Hinweise müssen erhalten bleiben. Kommerzielle Nutzung und Verkauf sind nach der GPL erlaubt; die offizielle Veröffentlichung ist kostenlos und wird nicht verkauft.

Die separat bezogenen Hören-Lernen-Texte behalten ihre CC-BY-NC-SA-4.0-Lizenz. Fremde Albumcover und Begleittexte sind nicht von der Softwarelizenz erfasst. Siehe [Rechtehinweise](NOTICE.md).

---

## English

### The idea

With vinyl records and CDs, the booklet was part of listening to music. You could read who played on a record, how it was made, and the story behind the album. Digital releases still offer some of this material, often as a PDF or inside an app – but reading it means reaching for an iPad, another tablet, a PC or a Mac.

LinerNotes grew out of a wish to bring that information to the TV while listening: readable from the sofa and connected to the music currently playing.

At the same time, the Apple TV app is a complete interface for your own music collection: browse, search and play all your albums and artists comfortably – much like Roon or the Linn app (Kazoo), but on the TV and with the booklet at the centre. LinerNotes does not offer streaming services, multi-room or sound processing; it plays your own library through the player. It consists of a native Apple TV app, a self-hosted server and a browser interface. The optional connection to [Hören-Lernen](https://github.com/hoerenlernen/hoeren-lernen) adds timed listening notes: an instrument to listen for, a change in the arrangement, or a detail you might otherwise miss.

**Current scope:** The booklet is the motivation. LinerNotes shows available album notes, credits, metadata and listening notes. There is no viewer for multipage PDF booklets yet.

A project by **Goran Ristic**.

### What LinerNotes can do today (December 2026)

**Apple TV app**

- **Now Playing:** title, artist and album with links, “Track 3 of 9”, progress with format, bit-perfect check and dynamic range (DR) on one line, the track’s credits (linking to the musician page) and the first lines of the album notes; the full text opens as a layer.
- **Discover:** Recently Played, Recently Added, Listen Later, Your Week (listening time over the last 7 days), Your Playlists, genres and decades.
- **Artists, albums, works:** editions of an album (remaster, deluxe) are grouped into one work; sorting, filters and a letter index.
- **Musician pages:** who plays, sings, composes or produces on which tracks, from the file tags, with “Often Together With”.
- **Search:** full-text search across artists, albums, tracks, credits and genres, tolerant of typos and accents; dictation via the Siri Remote microphone.
- **Playlists:** created, sorted and edited in Navidrome; a copy for the Linn is synced automatically.
- **Saved:** favourites (Navidrome stars for tracks, albums and artists) and a separate “Listen Later” list.
- **Mini control bar** on every page: cover, title, progress, previous / play-pause / next, volume and the player’s room. The remote’s play/pause button works everywhere.
- **Ambient mode:** when music plays and there has been no input for a few minutes, the app shows the cover full screen on a colour taken from the cover, optionally with rotating liner-notes panels (credits, release year, a sentence from the album notes). Against burn-in the content drifts slowly and dims when paused.
- **Languages:** English and German; the app follows the Apple TV’s system language. More languages are welcome, see [Translations](#translations).

**Server and browser**

- Controls the Linn via OpenHome (when Roon is playing, commands go to Roon).
- Play counts from Last.fm or ListenBrainz; Linn playback is scrobbled to both.
- Hören-Lernen listening notes for prepared albums.
- The browser view shows the current track, library, history and saved tracks.

### Screenshots

![Now Playing](doku/screenshots/en-now-playing.png)
*Now Playing: title, album, format and the credits of the current track.*

![Discover with mini control bar](doku/screenshots/en-discover.png)
*Discover. At the bottom the mini control bar, shown on every page while something is playing.*

![Ambient mode with liner notes](doku/screenshots/en-ambient-mode.png)
*Ambient mode with liner-notes panels.*

| | |
| --- | --- |
| ![Artist](doku/screenshots/en-artist.png) | ![Album](doku/screenshots/en-album.png) |
| ![Musician](doku/screenshots/en-musician.png) | ![Search](doku/screenshots/en-search.png) |
| ![Playlists](doku/screenshots/en-playlists.png) | ![Albums with mini control bar](doku/screenshots/en-control-bar.png) |

*Captured in the tvOS simulator. Album notes and playlist names are placeholders. Third-party artwork retains its own rights, see [notices](NOTICE.md).*

![Browser: Firefox library and history](doku/screenshots/firefox-bibliothek.png)
*Browser view in Firefox (German interface). The address is an example.*

### Requirements and limitations

**Linn is the implemented player integration, used every day.** Other OpenHome streamers are candidates; support can grow with contributions from people who own and can test them. A network streamer is not automatically an OpenHome device – model and interfaces decide.

| Component | Role and current support |
| --- | --- |
| Networked Linn player | Required. Playback state and control use the Linn’s OpenHome services. Other OpenHome devices are not generally verified. |
| Computer running the server | Python with the packages in `requirements.txt`; runs on Debian so far. Must be on during use and reach the player. |
| Your music library | Read access to the FLAC files and a built LinerNotes index; writable storage for the database and artwork. |
| MinimServer | Browser library search and playable-URL resolution. Other media servers are not verified. |
| Navidrome | Optional: playlists, stars (favourites) and saved tracks. Needs API access and read access to the Navidrome database. |
| Roon | Optional. When Roon plays to the Linn, playback commands go to Roon. |
| Apple TV | Optional for the native app. Built with Xcode on a Mac and signed for your own device – the source is not an installed app. |
| Hören-Lernen | Optional, separate content repository for listening notes. |

MinimServer offers a [permanently free Starter Edition](https://minimserver.com/starter.html); its suitability for every function has not been tested yet.

### Setup

The [installation guide](doku/installation.md#english) covers the setup and is aimed at technically interested users. The configuration template is [`.env.beispiel`](.env.beispiel), the server starts with [`bin/start.sh`](bin/start.sh), and the Apple TV app lives in [`tvos/`](tvos/README.md).

Browsers and the TV app must reach the server, and the Linn must reach it for event callbacks. The control API has no built-in authentication: restrict access to a trusted home network or a secured connection/VPN.

**Maximum volume:** The upper limit is set in the player itself, for Linn in Konfig or the Linn app (Volume Limit). It applies to every control, including LinerNotes. LinerNotes sets no limit of its own; `LINER_VOL_MAX` can optionally set a lower one. Each command changes the volume by at most five steps (`LINER_VOL_SCHRITT_MAX`), including when a value is set directly.

Music files are only read during normal operation. The separate maintenance command `tagvault.py restore --apply` can write tags and is not part of normal startup.

New albums do not require rebuilding the app: `python3 bin/index.py` updates the server-side index; import tools can call it after an import.

### What’s next

- Matching credits with MusicBrainz (today they come from file tags only; people with the same name cannot be told apart).
- “More like this” and radio by sound.
- Siri: “Play … in LinerNotes” – feasible, not built yet.
- An installation guide that works without prior knowledge.
- More OpenHome devices (reports from owners welcome).
- More translations.

### Known limitation

After pausing in Roon, pressing Play in the browser did not always resume playback in the reference setup; the cause is unresolved.

### Translations

The app and every server text shown in the app are available in English and German. Album notes, titles and names are not translated. Next on our wish list are **French, Italian and Spanish** – any other language is just as welcome, for example Japanese or Chinese.

**Adding a language without programming:**

1. Ask for a translation file: open an issue with the “Translation” template. If you have Python, create it yourself with `python3 bin/uebersetzung.py vorlage fr` (your language code instead of `fr`).
2. `uebersetzung-fr.json` is **one** file for the app and the server. The English text is on the left; translate on the right. Keep placeholders such as `%@`, `%lld`, `%s` or `%d`. Empty values fall back to English.
3. Attach the completed file to the issue or open a pull request. We add it with `python3 bin/uebersetzung.py einlesen uebersetzung-fr.json`; `python3 bin/uebersetzung.py stand` shows how complete each language is.

Technically, app texts live in the String Catalog [`tvos/LinerNotes/Localizable.xcstrings`](tvos/LinerNotes/Localizable.xcstrings) (base language English) and server texts in [`app/sprachen/`](app/sprachen). The app sends its language with each request; the server falls back to English for unknown languages. A test checks that no key is missing in any language.

### Contributing

Device reports, reproducible bug reports, translations, documentation and suggestions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Do not include credentials, private configuration or music files in issues or pull requests. For device integrations, [Device support and architecture](doku/geraeteanbindung.md#english) describes the data flow and code entry points.

### Licence

LinerNotes is free software under the **GNU General Public License, version 3 (GPL-3.0-only)**. Copyright © 2026 Goran Ristic and contributors. Use, modification and redistribution are permitted under the [GPLv3](LICENSE); copyright notices must be retained. Commercial use and sale are allowed under the GPL; the official release is free of charge and is not sold.

Separately obtained Hören-Lernen texts retain their CC-BY-NC-SA-4.0 licence. Third-party album artwork and texts are not covered by the software licence. See [notices](NOTICE.md).
