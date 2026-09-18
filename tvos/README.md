# Liner Notes für Apple TV

Ein tvOS-Client der bestehenden Liner-Notes-API. **Keine eigene Logik** –
alles, was angezeigt wird, kommt vom Liner-Notes-Server.

## Was die App kann

| Bereich | Inhalt |
|---|---|
| **Es läuft** | Cover, Album, Interpret, Werk/Satz bei Klassik, Fortschritt, Format, Bitperfekt, Album-DR, Texte |
| **Titel** | Trackliste mit Werkgruppierung; Auswahl springt in der Warteschlange zu diesem Titel |
| **Suchen** | Bibliothekssuche über die Bildschirmtastatur, „Album abspielen" / „Anhängen", darunter „Zuletzt gehört" |
| **Gemerkt** | Merkliste, Herz zum Entfernen, „In die Warteschlange" |
| **Einstellungen** | Serveradresse, Verbindungszustand, API-Version |

## Siri Remote

| Eingabe | Wirkung |
|---|---|
| Play/Pause-Taste | Wiedergabe umschalten – gilt in der ganzen App |
| Wischen links / rechts | voriger / nächster Titel (auf der Seite „Es läuft") |
| Wischen hoch | Trackliste öffnen |
| Auswahl auf einer Trackzeile | zu diesem Titel springen |

Die Wischgesten sind bewusst **nur** auf der Now-Playing-Seite belegt. In
Listen gehören die Richtungen der Fokus-Engine; sie dort abzufangen würde
das Blättern unmöglich machen.

## Bauen und installieren

### Voraussetzungen

* Xcode 26 oder neuer (entwickelt mit Xcode 27, tvOS-27-SDK)
* Ein Apple-Entwicklerkonto (die kostenlose Variante genügt für die
  Installation auf dem eigenen Gerät; Provisionierungsprofile laufen dann
  nach sieben Tagen ab)
* Apple TV und Mac im selben Netz

### Signierung einrichten

1. `tvos/LinerNotes.xcodeproj` in Xcode öffnen.
2. Ziel **LinerNotes** → Reiter **Signing & Capabilities**.
3. **Automatically manage signing** anhaken, unter **Team** den eigenen
   Account wählen.
4. Die Bundle-ID `org.linernotes.app` ist frei gewählt. Falls sie
   vergeben ist, eine eigene eintragen – sie muss nirgends sonst passen.

### Aufs Apple TV bringen

1. Apple TV: **Einstellungen → Fernbedienungen und Geräte → Remote-App
   und Geräte**. Der Bildschirm bleibt offen, solange gekoppelt wird.
2. Xcode: **Window → Devices and Simulators**, das Apple TV auswählen und
   den angezeigten Code eingeben.
3. Oben in Xcode das Apple TV als Ziel wählen, dann **⌘R**.

Beim ersten Start fragt tvOS nach der Erlaubnis für lokale Netzwerke –
bestätigen, sonst erreicht die App den Server nicht.

### TestFlight (wahlweise)

Nur mit kostenpflichtigem Entwicklerprogramm. **Product → Archive**, dann
über den Organizer an App Store Connect verteilen. Für den Eigengebrauch
im Haus ist der Weg über Xcode einfacher und ohne Prüfung durch Apple.

## Verbindung

Standardadresse ist `http://localhost:5060`, einzustellen unter
**Einstellungen**.

* Das Zertifikat ist gültig – es braucht **keine ATS-Ausnahme**.
* Der Fernseher muss den Servernamen auflösen können. Im Heimnetz
  erledigt das der Pi-hole; von außen führt der Weg über WireGuard.
* Ist der Server nicht erreichbar, zeigt die App einen ruhigen Hinweis und
  versucht es mit wachsendem Abstand erneut (1 s bis 30 s). Kein Absturz,
  keine Endlosschleife.

## Bildschirmschutz

Ein Fernseher zeigt ein Standbild sonst stundenlang unverändert:

* **Wiedergabe läuft** → Bildschirmschoner unterdrückt
* **Pause über 5 Minuten** → Anzeige stark abgedunkelt
* **Gestoppt** → Bildschirmschoner freigegeben

## Aufbau des Quelltextes

```
LinerNotes/
├── LinerNotesApp.swift     Einstieg
├── Modelle.swift           Codable-Strukturen der API-Antworten
├── ApiClient.swift         HTTP-Aufrufe und SSE-Strom mit Reconnect
├── Zustand.swift           gemeinsamer Zustand, Befehle, Bildschirmschutz
├── Einstellungen.swift     Serveradresse
└── Ansichten/
    ├── HauptAnsicht.swift        Reiter, Meldungen, Play/Pause-Taste
    ├── JetztAnsicht.swift        Now Playing
    ├── TracklisteAnsicht.swift   Titel mit Werkgruppierung
    ├── SucheAnsicht.swift        Suche und „Zuletzt gehört"
    ├── MerklisteAnsicht.swift    gemerkte Titel
    ├── EinstellungenAnsicht.swift
    └── Bausteine.swift           Farben, Cover, Plaketten, Fortschritt
```

Die Feldnamen der API sind auf Deutsch und werden **unverändert**
übernommen. Eine Übersetzung wäre eine zweite Namensebene, die bei jedem
Vergleich mit dem Server neu durchdacht werden müsste.

## Grenzen

* **Keine Authentifizierung.** Die API ist im Netz offen; wer sie
  erreicht, kann steuern. Im Heimnetz und über WireGuard ist das
  vertretbar, sollte aber bekannt sein.
* **Keine Offline-Fähigkeit.** Ohne Server zeigt die App nur den Hinweis.
* **Kein Blättern in der Bibliothek.** Gesucht wird über das Suchfeld;
  Kacheln, Genre- und Künstlerseiten bleiben bewusst weg – dafür ist Kazoo
  da.
* **Lautstärke nur in Einzelschritten**, mit den Grenzen des Servers
  (`LINER_VOL_MAX`). Ein Sprung auf hohe Werte ist nicht möglich.

## Im Simulator prüfen

Getestet mit einem Apple TV 4K (3. Generation), tvOS 27.

```bash
# Runtime einmalig laden (rund 8 GB)
xcodebuild -downloadPlatform tvOS

# Gerät anlegen und starten
UDID=$(xcrun simctl create "Liner-TV" \
  com.apple.CoreSimulator.SimDeviceType.Apple-TV-4K-3rd-generation-4K \
  com.apple.CoreSimulator.SimRuntime.tvOS-27-0)
xcrun simctl boot "$UDID"

# Bauen, installieren, starten
xcodebuild -project LinerNotes.xcodeproj -scheme LinerNotes \
  -sdk appletvsimulator -configuration Debug CODE_SIGNING_ALLOWED=NO build
APP=$(find ~/Library/Developer/Xcode/DerivedData/LinerNotes-*/Build/Products/Debug-appletvsimulator \
  -name "LinerNotes.app" -maxdepth 1 | head -1)
xcrun simctl install "$UDID" "$APP"
xcrun simctl launch "$UDID" org.linernotes.app

# Bildschirmfoto
xcrun simctl io "$UDID" screenshot /tmp/tv.png
```

**Einen bestimmten Reiter öffnen** (ohne Fernbedienung im Simulator):

```bash
xcrun simctl launch "$UDID" org.linernotes.app -reiter 2
```

`0` = Es läuft · `1` = Titel · `2` = Suchen · `3` = Gemerkt ·
`4` = Einstellungen. Ohne Argument startet die App immer bei „Es läuft".

**Verhalten ohne Server prüfen:**

```bash
xcrun simctl spawn "$UDID" defaults write org.linernotes.app \
  liner.serverAdresse "https://192.0.2.1:9999"
xcrun simctl launch "$UDID" org.linernotes.app
# … danach zurücksetzen:
xcrun simctl spawn "$UDID" defaults write org.linernotes.app \
  liner.serverAdresse "http://server:5060"
```

Die Runtime belegt dauerhaft Plattenplatz. Wird sie nicht mehr gebraucht:

```bash
xcrun simctl delete "$UDID"
sudo rm -rf /Library/Developer/CoreSimulator/Volumes/tvOS_*
```


## App-Symbol: zwei Fallen

Das Symbol blieb lange leer. Zwei Ursachen, beide nicht offensichtlich:

**1. `.imagestack`, nicht `.imagestacklayer`.** Ein tvOS-App-Symbol ist ein
*Stapel* aus Ebenen. Der Ordner muss `App Icon.imagestack` heißen und die
Ebenen darin `*.imagestacklayer`. Stand fälschlich `.imagestacklayer` auch
am äußeren Ordner, übersetzt Xcode ohne Fehlermeldung — und das Symbol
fehlt einfach.

**2. Die Ebenenliste ist von VORN nach HINTEN sortiert.** In der
`Contents.json` des Stapels wird der *erste* Eintrag vorn gezeichnet, der
*letzte* hinten. Der letzte muss ein vollständig deckendes Bitmap sein.
Wer die Liste in der natürlichen Lesereihenfolge `Hinten, Mitte, Vorn`
schreibt, bekommt:

    error: The last image stack layer with content, "Vorn",
    must be a fully opaque bitmap.

Richtig ist also:

```json
"layers": [
  { "filename": "Vorn.imagestacklayer"   },
  { "filename": "Mitte.imagestacklayer"  },
  { "filename": "Hinten.imagestacklayer" }
]
```

**3. Schwarz auf Schwarz.** Selbst mit richtiger Struktur blieb das Symbol
unsichtbar, weil Untergrund und Zeichnung beide fast schwarz waren. Der
Untergrund ist jetzt ein warmes Dunkel (#1A1713), die Schallplatte und der
Schriftzug sind golden.

Neu zeichnen: `Werkzeuge/icon.py` (Pillow), schreibt beide Größen
(400x240 für das Gerät, 1280x768 für den App Store) in alle drei Ebenen.
