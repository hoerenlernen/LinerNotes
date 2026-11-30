"""Gegliederte Suche (suche.py, Stufe E) – ohne Netz, auf einer Test-Datenbank."""
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import datenbank  # noqa: E402
import lesemodell  # noqa: E402
import suche  # noqa: E402


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(p)
        self.con = sqlite3.connect(p)
        self.env = patch.dict(os.environ, {"LINER_WERK_AUSNAHMEN": os.path.join(self.tmp.name, "x.json"),
                                           "LINER_PERSONEN_ALIAS": os.path.join(self.tmp.name, "a.json")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.con.close()
        self.tmp.cleanup()

    def album(self, ordner, artist, titel, tracks, genre="Rock", jahr="1980"):
        aid = self.con.execute(
            "INSERT INTO album(ordner, artist, album, jahr, genre, tracks, tags_json) VALUES (?,?,?,?,?,?,?)",
            (ordner, artist, titel, jahr, genre, len(tracks), json.dumps({"albumartist": [artist]}))).lastrowid
        for i, t in enumerate(tracks):
            name, tags = t if isinstance(t, tuple) else (t, {})
            self.con.execute("INSERT INTO track(album_id, pfad, disc, nr, titel, tags_json) VALUES (?,?,?,?,?,?)",
                             (aid, "%s/%02d.flac" % (ordner, i + 1), 1, i + 1, name, json.dumps(tags)))
        return aid

    def bauen(self):
        with self.con:
            return lesemodell.aufbauen(self.con)

    def namen(self, erg, gruppe):
        return [x.get("name") or x.get("album") if gruppe != "titel" else x["titel"] for x in erg.get(gruppe, [])] \
            if gruppe != "genres" else [x["genre"] for x in erg.get("genres", [])]


class Bibliothek(Basis):
    def setUp(self):
        super().setUp()
        self.blonde = self.album("Dylan - BoB", "Bob Dylan", "Blonde On Blonde",
                                 [("Visions of Johanna", {"performer": ["Al Kooper (organ)"]}), "I Want You"],
                                 jahr="1966")
        self.album("Dylan - BoB (2010 Remaster)", "Bob Dylan", "Blonde On Blonde (2010 Remaster)",
                   ["Visions of Johanna", "I Want You", "Bonus"], jahr="2010")
        self.album("Bjork - Debut", "Björk", "Debut", ["Human Behaviour", "Venus as a Boy"], genre="Electronic")
        self.album("Motorhead - Ace", "Motörhead", "Ace of Spades", ["Ace of Spades", "Love Me Like a Reptile"],
                   genre="Metal")
        self.album("ACDC - BiB", "AC/DC", "Back In Black", ["Back In Black", "Hells Bells"], genre="Hard Rock")
        self.album("Clash - LC", "The Clash", "London Calling",
                   [("London Calling (Remastered)", {"performer": ["Topper Headon (drums)"]}),
                    "Rock & Roll Train", ("Hey Jude", {"composer": ["Lennon"]})])
        self.album("Soul - X", "Various Artists", "Soul Music", ["Soul Man"], genre="Soul")
        self.stat = self.bauen()

    def test_aufbau_statistik(self):
        self.assertEqual(self.stat["suche_je_art"]["werk"], 6)              # zwei Ausgaben = ein Werk
        self.assertGreater(self.stat["suche"], 10)

    def test_gruppen_und_leere_entfallen(self):
        e = suche.suchen(self.con, "bob dylan")
        self.assertEqual(self.namen(e, "kuenstler"), ["Bob Dylan"])
        self.assertEqual(self.namen(e, "alben"), ["Blonde On Blonde"])
        self.assertNotIn("titel", e)                                          # kein Songtitel enthält "dylan"
        self.assertNotIn("genres", e)
        self.assertEqual(e["alben"][0]["ausgaben"], 2)
        self.assertEqual(e["alben"][0]["album_id"], self.blonde)            # Hauptausgabe

    def test_titel_nur_aus_hauptausgabe(self):
        e = suche.suchen(self.con, "visions")
        self.assertEqual(len(e["titel"]), 1)
        t = e["titel"][0]
        self.assertEqual((t["album_id"], t["disc"], t["nr"], t["artist"]), (self.blonde, 1, 1, "Bob Dylan"))
        self.assertIsNone(suche.suchen(self.con, "bonus").get("titel"))      # nur in der Neuausgabe

    def test_diakritika_und_satzzeichen(self):
        self.assertEqual(self.namen(suche.suchen(self.con, "bjork"), "kuenstler"), ["Björk"])
        self.assertEqual(self.namen(suche.suchen(self.con, "MOTORHEAD"), "kuenstler"), ["Motörhead"])
        e = suche.suchen(self.con, "ac dc back in black")
        self.assertEqual(self.namen(e, "alben"), ["Back In Black"])
        self.assertEqual(self.namen(e, "titel"), ["Back In Black"])
        self.assertEqual(self.namen(suche.suchen(self.con, "rock and roll train"), "titel"), ["Rock & Roll Train"])

    def test_praefix_und_mehrwort_ueber_spalten(self):
        self.assertEqual(self.namen(suche.suchen(self.con, "bob dyl"), "kuenstler"), ["Bob Dylan"])
        self.assertEqual(self.namen(suche.suchen(self.con, "dylan blonde"), "alben"), ["Blonde On Blonde"])

    def test_reihenfolge_exakt_vor_praefix(self):
        e = suche.suchen(self.con, "ace of spades")
        self.assertEqual(self.namen(e, "titel")[0], "Ace of Spades")
        e = suche.suchen(self.con, "london calling")
        self.assertEqual(self.namen(e, "titel"), ["London Calling (Remastered)"])

    def test_mitwirkende_und_genres(self):
        self.assertEqual(self.namen(suche.suchen(self.con, "kooper"), "mitwirkende"), ["Al Kooper"])
        m = suche.suchen(self.con, "topper")["mitwirkende"][0]
        self.assertEqual((m["rollen"], m["titel"]), (["Schlagzeug"], 1))
        self.assertEqual(self.namen(suche.suchen(self.con, "soul"), "genres"), ["Soul"])
        self.assertIn("Soul Man", self.namen(suche.suchen(self.con, "soul"), "titel"))

    def test_person_mit_eigenen_alben_steht_unter_kuenstler(self):
        self.album("Kooper - Solo", "Al Kooper", "I Stand Alone", ["Camille"], jahr="1969")
        self.bauen()
        e = suche.suchen(self.con, "al kooper")
        self.assertEqual(self.namen(e, "kuenstler"), ["Al Kooper"])
        self.assertNotIn("mitwirkende", e)
        self.assertEqual(e["kuenstler"][0]["titel_mit"], 1)

    def test_tippfehler_rueckfall(self):
        e = suche.suchen(self.con, "motorhed")
        self.assertTrue(e.get("aehnlich"))
        self.assertEqual(self.namen(e, "kuenstler"), ["Motörhead"])
        self.assertNotIn("aehnlich", suche.suchen(self.con, "motorhead"))
        self.assertEqual(suche.suchen(self.con, "xqzvw"), {"gesamt": {}})

    def test_sonderzeichen_sind_keine_syntax(self):
        for q in ['"', '*', 'NEAR(a b)', '-dylan', 'dylan OR', 'AND', "a'b", "(((", "bob\" OR \"x", "^bob", "{x}:y"]:
            e = suche.suchen(self.con, q)                    # darf nicht werfen
            self.assertIsInstance(e, dict)
        self.assertEqual(self.namen(suche.suchen(self.con, "-dylan"), "kuenstler"), ["Bob Dylan"])
        self.assertIsNone(suche.ausdruck("  & und "))

    def test_gruppe_seitenweise(self):
        g = suche.gruppe(self.con, "titel", "a", 0, 2)
        self.assertEqual(len(g["treffer"]), 2)
        self.assertGreater(g["gesamt"], 2)
        weiter = suche.gruppe(self.con, "titel", "a", 2, 2)["treffer"]
        self.assertFalse({x["track_id"] for x in weiter} & {x["track_id"] for x in g["treffer"]})
        self.assertIsNone(suche.gruppe(self.con, "quatsch", "a"))

    def test_wiederaufbau_gleich(self):
        vorher = suche.suchen(self.con, "bob dylan")
        self.bauen()
        self.assertEqual(suche.suchen(self.con, "bob dylan"), vorher)

    def test_umschalter(self):
        with patch.dict(os.environ, {"LINER_SUCHE": "minim"}):
            self.assertFalse(suche.an())
        with patch.dict(os.environ, {"LINER_SUCHE": ""}):
            self.assertTrue(suche.an())


class Leistung(Basis):
    def test_60k_titel(self):
        worte = ["love", "night", "blue", "rain", "fire", "heart", "train", "river", "soul", "home"]
        for a in range(600):
            self.album("A%d" % a, "Artist %d" % (a % 150), "Album %s %d" % (worte[a % 10], a),
                       ["%s %s %d" % (worte[i % 10], worte[(i + a) % 10], i) for i in range(100)])
        self.bauen()
        # Extremfall: jedes zehnte von 60 000 Titeln trifft ("love"). Echte
        # Daten liegen bei 1-25 ms; die Grenze soll nur Ausreißer (fehlender
        # Index, Volltabellen-Scan) fangen und auch auf dem langsameren
        # Server halten (30.11.: 158 ms dort, 150 war zu knapp).
        for q in ["love", "blue rain", "artist 7", "soul home 4", "zzz"]:
            t = time.time()
            suche.suchen(self.con, q)
            self.assertLess((time.time() - t) * 1000, 600, q)


if __name__ == "__main__":
    unittest.main()
