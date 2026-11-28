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


MIGRATIONEN = [_v1, _v2, _v3, _v4]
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
