# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""Initialisiert den Sidecar-Speicher, ohne Musikdateien zu öffnen.

Schema-Stand in PRAGMA user_version. schema.sql legt alles mit
CREATE ... IF NOT EXISTS an (additiv); Schritte, die mehr brauchen als neue
Tabellen (Spalten, Datenumbau), kommen als Funktion in MIGRATIONEN und laufen
genau einmal, in Reihenfolge."""
import pathlib
import sqlite3

SCHEMA = pathlib.Path(__file__).with_name("schema.sql")


def _v1(con):
    """Lesemodell Kuenstler: Tabellen kuenstler und album_kuenstler (schema.sql)."""


def _v2(con):
    """Externe Kuenstlerdaten: Tabelle kuenstler_extern (schema.sql)."""


def _v3(con):
    """Werke (Tabellen werk/album_werk, schema.sql) und album.hinzugefuegt."""
    spalten = {r[1] for r in con.execute("PRAGMA table_info(album)")}
    if "hinzugefuegt" not in spalten:
        con.execute("ALTER TABLE album ADD COLUMN hinzugefuegt REAL")


def _v4(con):
    """Hoerhistorie: Tabellen hoeren, hoeren_stand, werk_hoeren (schema.sql)."""


def _v5(con):
    """Hoerhistorie aus mehreren Quellen: Konto in den Schluessel
    ("lastfm:<benutzer>"), Spalte mbid. Bestehende Last.fm-Zeilen bleiben."""
    spalten = {r[1]: r[5] for r in con.execute("PRAGMA table_info(hoeren)")}
    if spalten.get("konto") and "mbid" in spalten:
        return                                   # frisch angelegt, schon neu
    con.execute("ALTER TABLE hoeren RENAME TO hoeren_alt")
    # ausdruecklich statt executescript: das wuerde mitten in der Migration committen
    con.execute("CREATE TABLE hoeren (konto TEXT NOT NULL, zeit INTEGER NOT NULL, artist TEXT NOT NULL, "
                "album TEXT, titel TEXT NOT NULL, mbid TEXT, PRIMARY KEY (konto, zeit, artist, titel)) "
                "WITHOUT ROWID")
    con.execute("INSERT OR IGNORE INTO hoeren(konto, zeit, artist, album, titel) "
                "SELECT 'lastfm:' || coalesce(konto, ''), zeit, artist, album, titel FROM hoeren_alt")
    con.execute("DROP TABLE hoeren_alt")
    con.execute("UPDATE hoeren_stand SET schluessel = 'erstlauf_fertig:lastfm:' || substr(schluessel, 17) "
                "WHERE schluessel LIKE 'erstlauf_fertig:%' AND schluessel NOT LIKE 'erstlauf_fertig:%:%'")


def _v6(con):
    """Mitwirkende je Titel: Tabelle mitwirkung (schema.sql)."""


def _v7(con):
    """Suche: FTS5-Tabellen suche/suche_tri, angelegt und gefuellt von
    suche.aufbauen (nicht in schema.sql: ohne FTS5 bliebe sonst das ganze
    Schema stehen)."""


MIGRATIONEN = [_v1, _v2, _v3, _v4, _v5, _v6, _v7]
VERSION = len(MIGRATIONEN)


def migrieren(con):
    """schema.sql anwenden, ausstehende Migrationen ausfuehren. Gibt die
    Version zurueck. Neuere Datenbank als dieser Code: nichts anfassen."""
    con.executescript(SCHEMA.read_text())
    stand = con.execute("PRAGMA user_version").fetchone()[0]
    if stand > VERSION:
        return stand
    for nr in range(stand, VERSION):
        with con:
            MIGRATIONEN[nr](con)
            con.execute("PRAGMA user_version = %d" % (nr + 1))
    return VERSION


def vorbereiten(pfad):
    ziel = pathlib.Path(pfad).expanduser()
    ziel.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ziel, timeout=30)
    try:
        migrieren(con)
    finally:
        con.close()
