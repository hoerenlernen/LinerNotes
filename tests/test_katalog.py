"""Katalog (Kuenstler-/Albumseiten) gegen eine erzeugte Datenbank."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import aufloesung  # noqa: E402
import datenbank  # noqa: E402
import katalog  # noqa: E402
import lesemodell  # noqa: E402


class Katalog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(p)
        self.con = sqlite3.connect(p)
        self.con.execute("PRAGMA foreign_keys=ON")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def album(self, ordner, artist, titel, jahr="2000", original=None, tracks=(), genre="Rock"):
        at = {"albumartist": [artist], "album": [titel]}
        if original:
            at["originaldate"] = [original]
        aid = self.con.execute(
            "INSERT INTO album(ordner, artist, album, jahr, genre, tracks, tags_json) VALUES (?,?,?,?,?,?,?)",
            (ordner, artist, titel, jahr, genre, len(tracks) or 1, json.dumps(at))).lastrowid
        for i, t in enumerate(tracks or [("Eins", {}, 1)]):
            name, tt, disc = t
            self.con.execute("INSERT INTO track(album_id, pfad, disc, nr, titel, dauer_s, tags_json) "
                             "VALUES (?,?,?,?,?,?,?)",
                             (aid, "%s/%02d.flac" % (ordner, i + 1), disc, i + 1, name, 200.0, json.dumps(tt)))
        return aid

    def bauen(self):
        with self.con:
            lesemodell.aufbauen(self.con)

    def kid(self, name):
        return self.con.execute("SELECT id FROM kuenstler WHERE schluessel=?",
                                (lesemodell.schluessel(name),)).fetchone()[0]

    def test_albumtyp_rueckfall(self):
        f = katalog.albumtyp
        self.assertEqual(f("Live Evil"), ("live", "titelmuster"))
        self.assertEqual(f("MTV Unplugged in New York"), ("live", "titelmuster"))
        self.assertEqual(f("Alive"), ("studio", "standard"))
        self.assertEqual(f("Greatest Hits"), ("compilation", "titelmuster"))
        self.assertEqual(f("The Very Best of Otis"), ("compilation", "titelmuster"))
        self.assertEqual(f("Purple Rain (Original Motion Picture Soundtrack)")[0], "soundtrack")
        self.assertEqual(f("Infinite EP"), ("ep_single", "titelmuster"))
        self.assertEqual(f("Making Movies"), ("studio", "standard"))
        self.assertEqual(f("The Genius Hits the Road"), ("studio", "standard"))
        self.assertEqual(f("PopArt: The Hits")[0], "compilation")
        self.assertEqual(f("Irgendwas", sampler=True), ("compilation", "sampler"))

    def test_kuenstlerseite_gruppiert_und_sortiert(self):
        self.album("BS1", "Black Sabbath", "Paranoid", "2009-01-01", original="1970")
        self.album("BS2", "Black Sabbath", "Master of Reality", "1971")
        self.album("BS3", "Black Sabbath", "Live Evil", "1982")
        self.album("BS4", "Black Sabbath", "Greatest Hits", "2000")
        self.album("VA", "Various Artists", "Metal Box", tracks=[("War Pigs", {"artist": ["Black Sabbath"]}, 1)])
        self.album("OZ", "Ozzy Osbourne", "Blizzard", tracks=[("X", {"artist": ["Ozzy Osbourne"],
                                                                    "composer": ["Black Sabbath"]}, 1)])
        self.bauen()
        s = katalog.kuenstler(self.con, self.kid("Black Sabbath"))
        self.assertEqual(s["name"], "Black Sabbath")
        self.assertEqual([g["typ"] for g in s["werke"]], ["studio", "live", "compilation"])
        studio = s["werke"][0]["alben"]
        self.assertEqual([a["album"] for a in studio], ["Paranoid", "Master of Reality"])
        self.assertEqual((studio[0]["jahr"], studio[0]["ausgabejahr"]), (1970, 2009))
        self.assertEqual([a["album"] for a in s["erscheint_auf"]], ["Metal Box"])
        self.assertEqual(s["erscheint_auf"][0]["typ"], "compilation")
        self.assertEqual([a["album"] for a in s["als_komponist"]], ["Blizzard"])
        self.assertEqual(katalog.alben_fuer_alles(self.con, self.kid("Black Sabbath"))[:2],
                         [self.con.execute("SELECT id FROM album WHERE ordner=?", (o,)).fetchone()[0]
                          for o in ("BS1", "BS2")])

    def test_kuenstler_ohne_zuordnung_gibt_es_nicht(self):
        a = self.album("A", "Aretha Franklin", "Lady Soul")
        self.bauen()
        k = self.kid("Aretha Franklin")
        self.assertIsNotNone(katalog.kuenstler(self.con, k))
        self.con.execute("DELETE FROM album WHERE id=?", (a,))
        self.bauen()
        self.assertIsNone(katalog.kuenstler(self.con, k))       # ID bleibt, Seite nicht
        self.assertIsNone(katalog.kuenstler(self.con, 99999))

    def test_albumdetail_mit_gaesten_discs_und_dr(self):
        aid = self.album("LN", "Lukas Nelson", "Stash", tracks=[
            ("Move It", {"artist": ["Willie Nelson"]}, 1), ("Mind", {"artist": ["Lukas Nelson"]}, 1),
            ("Bonus", {}, 2)])
        self.con.execute("INSERT INTO dr_album(album_id, dr, dr_min, dr_max) VALUES (?,?,?,?)", (aid, 11, 9, 13))
        self.bauen()
        d = katalog.album(self.con, aid)
        self.assertEqual([(k["name"], k["rolle"]) for k in d["kuenstler"]],
                         [("Lukas Nelson", "album"), ("Willie Nelson", "gast")])
        self.assertEqual(d["discs"], 2)
        self.assertEqual(d["tracks"][0].get("artist"), "Willie Nelson")
        self.assertEqual(d["tracks"][0]["pfad"], "LN/01.flac")
        self.assertNotIn("artist", d["tracks"][1])
        self.assertEqual(d["dr"], {"dr": 11, "dr_min": 9, "dr_max": 13})
        self.assertIsNone(katalog.album(self.con, 4242))

    def test_ausgaben_gleiches_werk_aber_jahr_trennt(self):
        a = self.album("MM1", "Dire Straits", "Making Movies", "1980")
        b = self.album("MM2", "Dire Straits", "Making Movies (Remastered)", "1996", original="1980")
        self.album("FM1", "Fleetwood Mac", "Fleetwood Mac", "1968")
        c = self.album("FM2", "Fleetwood Mac", "Fleetwood Mac", "2018", original="1975")
        self.bauen()
        self.assertEqual([x["album_id"] for x in katalog.album(self.con, a)["ausgaben"]], [b])
        self.assertEqual(katalog.album(self.con, c)["ausgaben"], [])

    def test_kuenstler_zum_album_und_sampler(self):
        a = self.album("A", "Simon & Garfunkel", "Bookends")
        v = self.album("V", "Various Artists", "Soul Box", tracks=[("x", {"artist": ["Otis Redding"]}, 1)])
        self.bauen()
        self.assertEqual([k["name"] for k in katalog.kuenstler_zum_album(self.con, a)], ["Simon & Garfunkel"])
        self.assertEqual(katalog.kuenstler_zum_album(self.con, v), [])
        self.assertEqual(katalog.album(self.con, v)["typ_quelle"], "sampler")

    def test_merkliste_ergaenzen(self):
        a = self.album("A", "Aretha Franklin", "Lady Soul", tracks=[("Chain", {}, 1), ("Money", {}, 2)])
        self.bauen()
        e = katalog.merkliste_ergaenzen(self.con, [{"pfad": "A/02.flac"}, {"pfad": None, "album_id": None}])
        self.assertEqual((e[0]["album_id"], e[0]["disc"], e[0]["nr"]), (a, 2, 2))
        self.assertEqual(e[0]["kuenstler_id"], self.kid("Aretha Franklin"))
        self.assertIsNone(e[1]["kuenstler_id"])

    def test_ab_position(self):
        r = {"posten": ["a", "b", "c"], "positionen": [(1, 1), (1, 2), (2, 1)]}
        self.assertEqual(aufloesung.ab_position(r, 2, 1), ["c"])
        self.assertEqual(aufloesung.ab_position(r, None, 2), ["b", "c"])
        self.assertIsNone(aufloesung.ab_position(r, 3, 1))


if __name__ == "__main__":
    unittest.main()
