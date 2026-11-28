"""Werk-Gruppierung (werke.py) gegen eine erzeugte Datenbank."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import datenbank  # noqa: E402
import katalog  # noqa: E402
import lesemodell  # noqa: E402
import werke  # noqa: E402


class Werke(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(p)
        self.con = sqlite3.connect(p)
        self.ausnahmen = os.path.join(self.tmp.name, "werk-ausnahmen.json")
        self.env = patch.dict(os.environ, {"LINER_WERK_AUSNAHMEN": self.ausnahmen})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.con.close()
        self.tmp.cleanup()

    def album(self, ordner, artist, titel, jahr="2000", original=None, tracks=5, bits=16):
        at = {"albumartist": [artist]}
        if original:
            at["originaldate"] = [original]
        aid = self.con.execute(
            "INSERT INTO album(ordner, artist, album, jahr, tracks, bits, samplerate, tags_json) VALUES (?,?,?,?,?,?,?,?)",
            (ordner, artist, titel, jahr, tracks, bits, 44100, json.dumps(at))).lastrowid
        self.con.execute("INSERT INTO track(album_id, pfad, nr, titel) VALUES (?,?,1,'x')", (aid, ordner + "/01.flac"))
        return aid

    def bauen(self):
        with self.con:
            return lesemodell.aufbauen(self.con)

    def werk(self, aid):
        return werke.werk_von_album(self.con, aid)[0]

    def test_schreibweisen_und_zusaetze(self):
        a = self.album("BS - Vol. 4 (1972)", "Black Sabbath", "Vol. 4 ", "1972")
        b = self.album("BS - Vol.4 (1972)", "Black Sabbath", "Vol.4", "1972")
        c = self.album("BS - MoR (1971)", "Black Sabbath", "Master of Reality ", "1971")
        d = self.album("BS - MoR Deluxe (2009)", "Black Sabbath", "Master Of Reality (2009, Deluxe Edition)", "2009")
        e = self.album("BS - Paranoid", "Black Sabbath", "Paranoid", "1970")
        self.bauen()
        self.assertEqual(self.werk(a), self.werk(b))
        self.assertEqual(self.werk(c), self.werk(d))
        self.assertNotEqual(self.werk(a), self.werk(e))
        self.assertEqual(werke.haupt_album(self.con, self.werk(c)), c)        # ohne Zusatz vor Deluxe

    def test_gleicher_titel_verschiedene_jahre_ohne_zusatz_getrennt(self):
        a = self.album("FM - Fleetwood Mac (1968)", "Fleetwood Mac", "Fleetwood Mac", "1968-02-01")
        b = self.album("FM - Fleetwood Mac (2018)", "Fleetwood Mac", "Fleetwood Mac ", "2018-01-19")
        c = self.album("FM - Tango (1987)", "Fleetwood Mac", "Tango In the Night ", "1987")
        d = self.album("FM - Tango Deluxe (1987)", "Fleetwood Mac", "Tango In The Night (Deluxe Edition)", "1987")
        e = self.album("BS - SBS", "Black Sabbath", "Sabbath Bloody Sabbath", "1973")
        f = self.album("BS - SBS 1986", "Black Sabbath", "Sabbath Bloody Sabbath (1986 Castle)", "1986")
        g = self.album("ES - Div 1", "Ed Sheeran", "÷", "2017", original="2011")
        h = self.album("ES - Div 2", "Ed Sheeran", "÷ (Deluxe)", "2017", original="2017")
        self.bauen()
        self.assertNotEqual(self.werk(a), self.werk(b))
        self.assertEqual(self.werk(c), self.werk(d))
        self.assertEqual(self.werk(e), self.werk(f))            # Zusatz: Neuausgabe
        self.assertNotEqual(self.werk(g), self.werk(h))         # beide originaldate, verschieden

    def test_disc_teile_sind_eine_ausgabe(self):
        a = self.album("BS - Past Lives (CD1)", "Black Sabbath", "Past Lives (CD1)", "2002")
        b = self.album("BS - Past Lives (CD2)", "Black Sabbath", "Past Lives (CD2)", "2002")
        c = self.album("BS - Past Lives Deluxe CD1", "Black Sabbath", "Past Lives - Deluxe Edition CD1", "2010")
        d = self.album("BS - Past Lives Deluxe CD2", "Black Sabbath", "Past Lives - Deluxe Edition CD2", "2010")
        self.bauen()
        self.assertEqual(len({self.werk(x) for x in (a, b, c, d)}), 1)
        self.assertEqual(werke.teile_der_ausgabe(self.con, b), [a, b])
        self.assertEqual(werke.teile_der_ausgabe(self.con, c), [c, d])
        w = katalog.werk(self.con, self.werk(a))
        self.assertEqual(len(w["ausgaben"]), 2)
        self.assertEqual(w["ausgaben"][0]["album_ids"], [a, b])               # Hauptausgabe zuerst
        kid = self.con.execute("SELECT id FROM kuenstler WHERE name='Black Sabbath'").fetchone()[0]
        self.assertEqual([k["album"] for g in katalog.kuenstler(self.con, kid)["werke"] for k in g["alben"]],
                         ["Past Lives"])

    def test_nummern_und_sampler_bleiben_getrennt(self):
        a = self.album("VA - Soul Music 01", "Various Artists", "Soul Music 01")
        b = self.album("VA - Soul Music 02", "Various Artists", "Soul Music 02")
        c = self.album("Bravo - Hits", "Various Artists", "Bravo Hits")
        d = self.album("Other - Hits", "Various Interprets", "Bravo Hits")
        self.bauen()
        self.assertEqual(len({self.werk(x) for x in (a, b, c, d)}), 4)

    def test_ausnahmen_aus_datei(self):
        a = self.album("X - A", "X", "Erstes", "1990")
        b = self.album("X - B", "X", "Zweites", "1990")
        c = self.album("Y - Gleich 1", "Y", "Gleich", "1990")
        d = self.album("Y - Gleich 2", "Y", "Gleich", "1990")
        with open(self.ausnahmen, "w", encoding="utf-8") as f:
            json.dump({"zusammen": [["X - A", "X - B"]], "getrennt": [["Y - Gleich 2"]]}, f)
        self.bauen()
        self.assertEqual(self.werk(a), self.werk(b))
        self.assertNotEqual(self.werk(c), self.werk(d))

    def test_ids_stabil_und_abschaltbar(self):
        a = self.album("A - 1", "A", "Eins")
        self.album("A - 1 Deluxe", "A", "Eins (Deluxe)")
        self.bauen()
        vorher = self.werk(a)
        self.assertEqual(self.bauen()["neu_werke"], 0)
        self.assertEqual(self.werk(a), vorher)
        with patch.dict(os.environ, {"LINER_WERKE": "0"}):
            r = self.bauen()
        self.assertEqual(r["mit_ausgaben"], 0)

    def test_kuenstlerseite_eine_karte_je_werk(self):
        self.album("BS - Vol. 4", "Black Sabbath", "Vol. 4 ", "1972")
        self.album("BS - Vol.4", "Black Sabbath", "Vol.4", "1972")
        self.album("BS - Paranoid", "Black Sabbath", "Paranoid", "1970")
        self.bauen()
        kid = self.con.execute("SELECT id FROM kuenstler WHERE name='Black Sabbath'").fetchone()[0]
        s = katalog.kuenstler(self.con, kid)
        karten = [k for g in s["werke"] for k in g["alben"]]
        self.assertEqual([(k["album"].strip(), k["ausgaben"]) for k in karten], [("Paranoid", 1), ("Vol. 4", 2)])
        self.assertEqual(s["anzahl_alben"], 2)


if __name__ == "__main__":
    unittest.main()
