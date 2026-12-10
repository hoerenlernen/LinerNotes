"""Jahrestag (jahrestag.py) – liner.db im Speicher, ohne Netz."""
import datetime
import json
import pathlib
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import jahrestag as jt  # noqa: E402

HEUTE = datetime.date(2026, 12, 10)


def db(eintraege):
    """eintraege: (id, album, artist, jahr, daten-dict oder None)."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE album (id INTEGER PRIMARY KEY, album TEXT, artist TEXT, jahr TEXT)")
    con.execute("CREATE TABLE enrich (album_id INTEGER, quelle TEXT, status TEXT, geholt_am REAL, daten TEXT)")
    con.execute("CREATE TABLE album_werk (album_id INTEGER, werk_id INTEGER, ausgabe INTEGER)")
    for aid, album, artist, jahr, d in eintraege:
        con.execute("INSERT INTO album VALUES (?,?,?,?)", (aid, album, artist, jahr))
        if d is not None:
            con.execute("INSERT INTO enrich VALUES (?, 'erstausgabe', 'ok', 0, ?)", (aid, json.dumps(d)))
    return con


def ea(datum, titel, typ="Album", zusatz=(), rg=None):
    return {"datum": datum, "titel": titel, "typ": typ, "zusatz": list(zusatz), "release_group": rg or titel}


class TitelTest(unittest.TestCase):
    def test_titel(self):
        self.assertTrue(jt.titel_passt("Odessey and Oracle ", "Odessey and Oracle"))
        self.assertTrue(jt.titel_passt("Gettin' Ready", "Gettin’ Ready"))
        self.assertTrue(jt.titel_passt("A Day At The Races (2011 Remaster)", "A Day at the Races"))
        self.assertFalse(jt.titel_passt("Greatest Hits", "A Day at the Races"))

    def test_rund(self):
        self.assertEqual([jt.rund(n) for n in (50, 25, 30, 15, 7)], [3, 3, 2, 1, 0])


class KandidatenTest(unittest.TestCase):
    def test_filter(self):
        con = db([
            (1, "A Day at the Races", "Queen", "1976-12-10", ea("1976-12-10", "A Day at the Races")),
            (2, "Flashdance", "Various Artists", "1983-04-11", ea("2007-12-10", "Flashdance")),   # Neuauflage
            (3, "Neujahr", "X", "2000", ea("2000-01-01", "Neujahr")),                              # anderer Tag
            (4, "Teil", "X", "1999", ea("1999-12", "Teil")),                                        # unvollständig
            (5, "Hits", "X", "2001", ea("1990-12-10", "Hits", zusatz=["Compilation"])),
            (6, "Falsch", "X", "2001", ea("1990-12-10", "Ganz anderer Titel")),
            (7, "A Day at the Races", "Queen", "2011", ea("1976-12-10", "A Day at the Races")),    # gleiche Gruppe
            (8, "Single", "X", "1980", ea("1980-12-10", "Single", typ="Single")),
            (9, "Heute", "X", "2026", ea("2026-12-10", "Heute")),                                   # 0 Jahre
        ])
        k = jt.kandidaten(con, HEUTE)
        self.assertEqual([c["album_id"] for c in k], [1])
        self.assertEqual(k[0]["jahre"], 50)

    def test_neujahr_nie(self):
        con = db([(1, "Neujahr", "X", "2000", ea("2000-01-01", "Neujahr"))])
        self.assertEqual(jt.kandidaten(con, datetime.date(2026, 1, 1)), [])


class HeuteTest(unittest.TestCase):
    def test_rund_vor_gehoert_und_karten(self):
        con = db([
            (1, "Oft gehört", "A", "1990", ea("1990-12-10", "Oft gehört")),        # 36 Jahre
            (2, "Rund", "B", "1976", ea("1976-12-10", "Rund")),                    # 50 Jahre
            (3, "Rund Neuauflage", "B", "2011", None),
        ])
        con.execute("INSERT INTO album_werk VALUES (2, 77, 2)")
        karten = [{"album_id": 1, "werk_id": None, "album": "Oft gehört", "artist": "A", "gehoert": 40},
                  {"album_id": 3, "werk_id": 77, "album": "Rund", "artist": "B", "kuenstler_id": 5, "gehoert": 0}]
        h = jt.heute(con, karten, HEUTE)
        self.assertEqual((h["album_id"], h["jahre"], h["kuenstler_id"], h["quelle"]), (3, 50, 5, "MusicBrainz"))

    def test_gehoert_bei_gleichem_rang(self):
        con = db([(1, "Eins", "A", "1988", ea("1988-12-10", "Eins")),        # 38 Jahre
                  (2, "Zwei", "B", "1987", ea("1987-12-10", "Zwei"))])       # 39 Jahre
        karten = [{"album_id": 2, "werk_id": None, "album": "Zwei", "artist": "B", "gehoert": 3}]
        self.assertEqual(jt.heute(con, karten, HEUTE)["album_id"], 2)

    def test_nichts(self):
        self.assertIsNone(jt.heute(db([]), [], HEUTE))

    def test_tagesfest(self):
        con = db([(i, "T%d" % i, "A", "1991", ea("1991-12-10", "T%d" % i)) for i in range(1, 8)])
        self.assertEqual(jt.heute(con, [], HEUTE), jt.heute(con, [], HEUTE))


if __name__ == "__main__":
    unittest.main()
