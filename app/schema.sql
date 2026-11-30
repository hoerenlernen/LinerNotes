
CREATE TABLE IF NOT EXISTS album (
  id            INTEGER PRIMARY KEY,
  ordner        TEXT UNIQUE NOT NULL,   -- relativ zur Wurzel
  artist        TEXT, album TEXT, jahr TEXT, genre TEXT, label TEXT,
  k_artist      TEXT, k_album TEXT,     -- normalisiert fuer Fallback-Suche
  mbid          TEXT,
  bits          INTEGER, samplerate INTEGER,
  tracks        INTEGER, dauer_s REAL,
  cover_datei   TEXT,
  tags_json     TEXT,                   -- alle Album-Level-Tags als JSON
  mtime         REAL,
  gesehen       REAL,
  hinzugefuegt  REAL                    -- erster Index-Lauf mit diesem Ordner (ab 28.11.2026)
);
CREATE INDEX IF NOT EXISTS i_album_fuzzy ON album(k_artist, k_album);
CREATE INDEX IF NOT EXISTS i_album_mbid  ON album(mbid);

CREATE TABLE IF NOT EXISTS track (
  id        INTEGER PRIMARY KEY,
  album_id  INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
  pfad      TEXT UNIQUE NOT NULL,       -- relativ zur Wurzel
  disc      INTEGER, nr INTEGER,
  titel     TEXT, k_titel TEXT,
  dauer_s   REAL, bits INTEGER, samplerate INTEGER,
  tags_json TEXT
);
CREATE INDEX IF NOT EXISTS i_track_album ON track(album_id, disc, nr);
CREATE INDEX IF NOT EXISTS i_track_pfad  ON track(pfad);

-- Angereicherte Daten je Album und Quelle. Ein Eintrag pro (album, quelle).
CREATE TABLE IF NOT EXISTS enrich (
  album_id  INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
  quelle    TEXT NOT NULL,              -- musicbrainz | coverart | wikipedia | lastfm | discogs
  status    TEXT NOT NULL,              -- ok | leer | fehler
  geholt_am REAL NOT NULL,
  daten     TEXT,                       -- JSON
  PRIMARY KEY (album_id, quelle)
);

CREATE TABLE IF NOT EXISTS cover (
  album_id INTEGER PRIMARY KEY REFERENCES album(id) ON DELETE CASCADE,
  quelle   TEXT, breite INTEGER, hoehe INTEGER, bytes INTEGER, datei TEXT, geholt_am REAL
);

CREATE TABLE IF NOT EXISTS dr_track (
  track_id INTEGER PRIMARY KEY REFERENCES track(id) ON DELETE CASCADE,
  dr REAL, peak_db REAL, rms_db REAL, gemessen_am REAL
);
CREATE TABLE IF NOT EXISTS dr_album (
  album_id  INTEGER PRIMARY KEY REFERENCES album(id) ON DELETE CASCADE,
  dr        INTEGER,            -- gerundet, wie die Dynamic Range Database
  dr_exakt  REAL,
  dr_min    INTEGER, dr_max INTEGER,
  peak_db   REAL, rms_db REAL,
  tracks    INTEGER,            -- wie viele Tracks eingingen
  mtime     REAL,               -- Stand der Dateien bei der Messung
  gemessen_am REAL
);

-- Lesemodell (lesemodell.py, aufgebaut am Ende von index.py). Additiv:
-- aelterer Code ignoriert diese Tabellen. Kuenstler-IDs werden nie geloescht.
CREATE TABLE IF NOT EXISTS kuenstler (
  id         INTEGER PRIMARY KEY,
  name       TEXT NOT NULL,
  schluessel TEXT UNIQUE NOT NULL,     -- NFKC + casefold + Leerraum
  sortname   TEXT,
  mbid       TEXT,
  erstellt   REAL
);
CREATE INDEX IF NOT EXISTS i_kuenstler_sort ON kuenstler(sortname);

CREATE TABLE IF NOT EXISTS album_kuenstler (
  album_id     INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
  kuenstler_id INTEGER NOT NULL REFERENCES kuenstler(id),
  rolle        TEXT NOT NULL,          -- album | gast | komponist
  quelle       TEXT,                   -- tag | ordner
  PRIMARY KEY (album_id, kuenstler_id, rolle)
);
CREATE INDEX IF NOT EXISTS i_album_kuenstler_k ON album_kuenstler(kuenstler_id, rolle);

-- Externe Angaben je Kuenstler (kuenstler_extern.py). quelle z. B.
-- lastfm_aehnlich, lastfm_top; spaeter listenbrainz_*, musicbrainz_* (Phase 2/3).
CREATE TABLE IF NOT EXISTS kuenstler_extern (
  kuenstler_id INTEGER NOT NULL REFERENCES kuenstler(id),
  quelle       TEXT NOT NULL,
  status       TEXT NOT NULL,          -- ok | leer | fehler
  geholt_am    REAL NOT NULL,
  daten        TEXT,                   -- JSON, schlank
  PRIMARY KEY (kuenstler_id, quelle)
);

-- Werke: Ausgaben desselben Albums (werke.py). IDs werden nie geloescht.
CREATE TABLE IF NOT EXISTS werk (
  id             INTEGER PRIMARY KEY,
  schluessel     TEXT UNIQUE NOT NULL,
  titel          TEXT,
  jahr           INTEGER,
  haupt_album_id INTEGER,
  erstellt       REAL
);
CREATE TABLE IF NOT EXISTS album_werk (
  album_id INTEGER PRIMARY KEY REFERENCES album(id) ON DELETE CASCADE,
  werk_id  INTEGER NOT NULL REFERENCES werk(id),
  ausgabe  INTEGER NOT NULL,            -- Vertreter-Album der Ausgabe (Disc-Teile teilen ihn)
  teil     INTEGER                      -- Disc-Nummer, wenn die Ausgabe aus mehreren Ordnern besteht
);
CREATE INDEX IF NOT EXISTS i_album_werk_w ON album_werk(werk_id);
CREATE INDEX IF NOT EXISTS i_album_werk_a ON album_werk(ausgabe);

-- Hoerhistorie (hoeren.py) aus Last.fm und/oder ListenBrainz. Gezaehlt wird
-- aus genau EINER Quelle (LINER_HOERDATEN), nie zusammen - beide enthalten
-- dieselben Wiedergaben. Luecke 26.03.-18.09.2026 (Scrobbeln stand still).
CREATE TABLE IF NOT EXISTS hoeren (
  konto  TEXT NOT NULL,              -- "lastfm:<benutzer>" | "listenbrainz:<benutzer>"
  zeit   INTEGER NOT NULL,           -- Unix-Zeit der Wiedergabe
  artist TEXT NOT NULL,
  album  TEXT,
  titel  TEXT NOT NULL,
  mbid   TEXT,                       -- Aufnahme-MBID, wenn die Quelle eine kennt
  PRIMARY KEY (konto, zeit, artist, titel)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hoeren_stand (
  schluessel TEXT PRIMARY KEY,
  wert       TEXT
);
-- Abgeleitet: Wiedergaben je Werk (neu berechnet nach jedem Abruf)
CREATE TABLE IF NOT EXISTS werk_hoeren (
  werk_id INTEGER PRIMARY KEY,
  anzahl  INTEGER NOT NULL,
  zuletzt INTEGER
);

-- Mitwirkende je Titel aus den Datei-Tags (mitwirkende.py), bei jedem
-- Lesemodell-Aufbau neu gefuellt. Personen stehen in kuenstler (eine ID).
CREATE TABLE IF NOT EXISTS mitwirkung (
  track_id     INTEGER NOT NULL,
  kuenstler_id INTEGER NOT NULL,
  rolle        TEXT NOT NULL,          -- deutsche Bezeichnung (rollen.json) oder wie getaggt
  gruppe       TEXT NOT NULL,          -- musik | komposition | produktion | technik | gestaltung | sonstiges
  roh          TEXT,                   -- Rolle wie getaggt
  quelle       TEXT NOT NULL,          -- tag:<feld>
  PRIMARY KEY (track_id, kuenstler_id, rolle)
);
CREATE INDEX IF NOT EXISTS i_mitwirkung_k ON mitwirkung(kuenstler_id, gruppe);
