"""Stufe G: Deine Woche, Neu hinzugefügt, Später hören, Sterne für Alben/Künstler – ohne Netz."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import datenbank  # noqa: E402
import gemerkt  # noqa: E402
import hoeren  # noqa: E402
import lesemodell  # noqa: E402
import uebersicht  # noqa: E402

JETZT = 1_800_000_000


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(self.db)
        self.con = sqlite3.connect(self.db)
        self.env = patch.dict(os.environ, {"LINER_WERK_AUSNAHMEN": os.path.join(self.tmp.name, "x.json"),
                                           "LINER_PERSONEN_ALIAS": os.path.join(self.tmp.name, "a.json"),
                                           "LINER_HOERDATEN": "lastfm"})
        self.env.start()
        self.alben = {}
        for ordner, artist, album, titel, hinzu in [
                ("Scaggs - Out", "Boz Scaggs", "Out Of The Blues", [("Rock and Stick", 300), ("Radiator 110", 200)], 100),
                ("Cash - AmIV", "Johnny Cash", "American IV", [("Hurt", 218)], 300),
                ("Cash - AmIV (Deluxe 2020)", "Johnny Cash", "American IV (Deluxe 2020)", [("Hurt", 218), ("Bonus", 100)], 500),
                ("Gill - Days", "Vince Gill", "These Days", [("Cowboy Up", 240)], None)]:
            aid = self.con.execute(
                "INSERT INTO album(ordner, artist, album, jahr, tracks, tags_json, hinzugefuegt) VALUES (?,?,?,?,?,?,?)",
                (ordner, artist, album, "2002", len(titel), json.dumps({"albumartist": [artist]}), hinzu)).lastrowid
            self.alben[ordner] = aid
            for nr, (t, d) in enumerate(titel, start=1):
                self.con.execute("INSERT INTO track(album_id, pfad, disc, nr, titel, dauer_s, tags_json) "
                                 "VALUES (?,?,?,?,?,?,?)", (aid, "%s/%02d.flac" % (ordner, nr), 1, nr, t, d, "{}"))
        with self.con:
            lesemodell.aufbauen(self.con)

    def tearDown(self):
        self.env.stop()
        self.con.close()
        self.tmp.cleanup()

    def hoeren(self, *zeilen):
        self.con.executemany("INSERT INTO hoeren(konto, zeit, artist, album, titel) VALUES (?,?,?,?,?)",
                             [("lastfm:hoerer",) + z for z in zeilen])
        self.con.commit()

    def kid(self, name):
        return self.con.execute("SELECT id FROM kuenstler WHERE name = ?", (name,)).fetchone()[0]


class Woche(Basis):
    def test_hoerdauer_sieben_tage(self):
        self.hoeren((JETZT - 3600, "Boz Scaggs", "Out Of The Blues", "Rock and Stick"),
                    (JETZT - 7200, "Boz Scaggs", "Out Of The Blues", "Radiator 110"),
                    (JETZT - 9000, "Johnny Cash", "American IV", "Hurt"),
                    (JETZT - 2 * 86400, "Johnny Cash", "American IV", "Hurt"),
                    (JETZT - 8 * 86400, "Vince Gill", "These Days", "Cowboy Up"),      # zu alt
                    (JETZT - 100, "Unbekannt", "Nirgends", "Nichts"))                  # nicht zugeordnet
        with self.con:
            hoeren.zuordnen(self.con, "lastfm", jetzt=JETZT)
        w = hoeren.woche_lesen(self.con)
        self.assertEqual([(k["name"], k["sekunden"]) for k in w["kuenstler"]],
                         [("Boz Scaggs", 500), ("Johnny Cash", 436)])
        self.assertEqual([(a["album"], a["sekunden"]) for a in w["alben"]],
                         [("Out Of The Blues", 500), ("American IV", 436)])
        self.assertEqual(w["sekunden"], 500 + 436 + hoeren.OHNE_LAENGE_S)
        with patch.dict(os.environ, {"LINER_HOERDATEN": "listenbrainz"}):
            self.assertIsNone(hoeren.woche_lesen(self.con))                    # andere Quelle: nichts zeigen

    def test_leer(self):
        with self.con:
            hoeren.zuordnen(self.con, "lastfm", jetzt=JETZT)
        w = hoeren.woche_lesen(self.con)
        self.assertEqual((w["kuenstler"], w["alben"], w["sekunden"]), ([], [], 0))


class Entdecken(Basis):
    def test_neu_hinzugefuegt_je_werk_juengste_ausgabe(self):
        uebersicht._cache.update({"abdruck": None, "werk": None, "einzeln": None})
        neu = uebersicht.entdecken(self.con)["neu_hinzugefuegt"]
        self.assertEqual([k["album"] for k in neu], ["American IV", "Out Of The Blues"])    # Gill ohne Datum
        self.assertNotIn("_neu", neu[0])


class Spaeter(Basis):
    def test_liste_und_anzeige(self):
        s = gemerkt.Spaeter(os.path.join(self.tmp.name, "spaeter.db"))
        s.setzen("album", self.alben["Gill - Days"])
        s.setzen("kuenstler", self.kid("Boz Scaggs"))
        s.setzen("titel", "Cash - AmIV/01.flac")
        s.setzen("titel", "Cash - AmIV/01.flac")                         # doppelt: einmal
        s.setzen("titel", "gibt/es/nicht.flac")
        a = gemerkt.spaeter_anzeige(self.con, s.liste())
        self.assertEqual([t["titel"] for t in a["titel"]], ["Hurt"])           # unbekannter Pfad fällt weg
        self.assertEqual(a["titel"][0]["album_id"], self.alben["Cash - AmIV"])
        self.assertEqual([k["album"] for k in a["alben"]], ["These Days"])
        self.assertEqual([k["name"] for k in a["kuenstler"]], ["Boz Scaggs"])
        s.setzen("album", self.alben["Gill - Days"], an=False)
        self.assertEqual(len(s.liste()), 3)
        with self.assertRaises(gemerkt.Fehler):
            s.setzen("quatsch", 1)
        with self.assertRaises(gemerkt.Fehler):
            s.setzen("titel", None)

    def test_zahlen(self):
        z = gemerkt.zahlen(self.con)
        self.assertEqual((z["alben"], z["titel"], z["kuenstler"]), (4, 6, 3))
        self.assertEqual(z["werke"], 3)


class Sterne(Basis):
    def setUp(self):
        super().setUp()
        self.nd = os.path.join(self.tmp.name, "navidrome.db")
        nd = sqlite3.connect(self.nd)
        nd.executescript("""
            CREATE TABLE user (id TEXT PRIMARY KEY, user_name TEXT);
            CREATE TABLE artist (id TEXT PRIMARY KEY, name TEXT);
            CREATE TABLE media_file (id TEXT PRIMARY KEY, path TEXT, album_id TEXT, album_artist_id TEXT);
            CREATE TABLE annotation (user_id TEXT, item_id TEXT, item_type TEXT, starred BOOL, starred_at TEXT);
            INSERT INTO user VALUES ('u1', 'hoerer');
            INSERT INTO artist VALUES ('ar1', 'boz scaggs'), ('ar2', 'Johnny Cash');
            INSERT INTO media_file VALUES ('m1', 'Scaggs - Out/01.flac', 'al1', 'ar1'),
                                          ('m2', 'Cash - AmIV/01.flac', 'al2', 'ar2'),
                                          ('m3', 'Gill - Days/01.flac', 'al3', 'ar3');
            INSERT INTO annotation VALUES ('u1', 'al2', 'album', 1, '2026-11-02'), ('u1', 'ar1', 'artist', 1, '2026-11-01'),
                                          ('u1', 'm1', 'media_file', 1, '2026-11-03'), ('u1', 'al1', 'album', 0, NULL);""")
        nd.commit(); nd.close()
        aufrufe = self.aufrufe = []

        class Navi:
            db_pfad, benutzer, eingerichtet = self.nd, "hoerer", True

            def _ruf(self, pfad, **a):
                aufrufe.append((pfad, a))
                return {}
        self.sterne = gemerkt.Sterne(Navi(), self.db)

    def test_markiert_lesen(self):
        m = self.sterne.markiert()
        self.assertEqual(set(m["album"]), {self.alben["Cash - AmIV"]})
        self.assertEqual(set(m["kuenstler"]), {self.kid("Boz Scaggs")})
        self.assertEqual(self.sterne.titel_pfade(), ["Scaggs - Out/01.flac"])

    def test_setzen_ueber_api(self):
        self.sterne.setzen("album", self.alben["Scaggs - Out"])
        self.sterne.setzen("kuenstler", self.kid("Johnny Cash"), an=False)
        self.sterne.setzen("kuenstler", self.kid("Vince Gill"))                    # über album_artist_id
        self.assertEqual(self.aufrufe, [("star", {"albumId": "al1"}), ("unstar", {"artistId": "ar2"}),
                                        ("star", {"artistId": "ar3"})])
        with self.assertRaises(gemerkt.Fehler) as f:
            self.sterne.setzen("album", self.alben["Cash - AmIV (Deluxe 2020)"])   # noch nicht in Navidrome
        self.assertEqual(f.exception.status, 404)
        with self.assertRaises(gemerkt.Fehler):
            self.sterne.setzen("titel", 1)


if __name__ == "__main__":
    unittest.main()
