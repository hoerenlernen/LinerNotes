"""Mitwirkende je Titel (mitwirkende.py) und Musikerseite (katalog.musiker) – ohne Netz."""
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
import mitwirkende as mw  # noqa: E402


class Formate(unittest.TestCase):
    def namen_rollen(self, tags):
        return [(n, mw.rolle(r)[0] if r and mw.rolle(r) else r) for n, r, _ in mw.eintraege(tags)]

    def test_qobuz_aufbereitet(self):
        self.assertEqual(self.namen_rollen({"personnel": ["Rubinho - drums (drum set)",
                                                          "Kris Kristofferson - lyricist, composer"]}),
                         [("Rubinho", "Schlagzeug"), ("Kris Kristofferson", "Text"),
                          ("Kris Kristofferson", "Komposition")])

    def test_qobuz_roh_mit_komma_im_namen(self):
        e = self.namen_rollen({"personnel": [
            "Earth, Wind & Fire, MainArtist, Producer - Maurice White, Composer - Hanseatic MV GmbH, MusicPublisher"]})
        self.assertIn(("Earth, Wind & Fire", "Produktion"), e)
        self.assertIn(("Maurice White", "Komposition"), e)
        verlag = [r for n, r, _ in mw.eintraege({"personnel": ["Maurice White, Composer - Hanseatic MV GmbH, MusicPublisher"]})
                  if n == "Hanseatic MV GmbH"]
        self.assertEqual([mw.rolle(r) for r in verlag], [None])           # Verlag: wird verworfen

    def test_discogs_mit_klammern_und_zaehler(self):
        e = mw.eintraege({"personnel": [
            "Willie Johnson (4) – Guitar; Mark Sandman – Bass [2-string, Slide], Organ; Yard (3) – Photography By [Fotos, Booklet]"]})
        self.assertEqual([(mw._name(n), r) for n, r, _ in e],
                         [("Willie Johnson", "Guitar"), ("Mark Sandman", "Bass [2-string, Slide]"),
                          ("Mark Sandman", "Organ"), ("Yard", "Photography By [Fotos, Booklet]")])
        self.assertEqual(mw.rolle("Bass [2-string, Slide]"), ("Bass", "musik"))

    def test_picard_und_zusaetze(self):
        e = self.namen_rollen({"performer": ["Dave Grohl (drums (drum set))", "Pat Smear (additional, guitar)"],
                               "involvedpeople": ["Larry Busacca (Photography By [Photos By])"]})
        self.assertEqual(e, [("Dave Grohl", "Schlagzeug"), ("Pat Smear", "Gitarre"), ("Larry Busacca", "Fotografie")])

    def test_feste_felder(self):
        e = self.namen_rollen({"composer": ["Lennon / McCartney"], "conductor": ["Herbert von Karajan"],
                               "producer": ["Lupe DeLeon – Executive Producer; John Snyder – Producer"]})
        self.assertIn(("Lennon", "Komposition"), e)
        self.assertIn(("McCartney", "Komposition"), e)
        self.assertIn(("Herbert von Karajan", "Dirigent"), e)
        self.assertIn(("Lupe DeLeon", "Ausführende Produktion"), e)

    def test_unbekannte_rolle_bleibt_wie_getaggt(self):
        self.assertEqual(mw.rolle("Talkbox"), ("Talkbox", "sonstiges"))
        self.assertIsNone(mw.rolle("MusicPublisher"))


class Namen(unittest.TestCase):
    def test_schreibvarianten_ja_spitznamen_nur_eindeutig(self):
        g = mw.personen_gruppieren([
            "Björk", "Bjork", "Al Jackson Jr", "Al Jackson, Jr.", "Martin L.Gore", "Martin L. Gore",
            "Donald \"Duck\" Dunn", "Donald 'Duck' Dunn", "Donald Dunn",
            "James \"Diamond\" Williams", "James “D Train” Williams", "James Williams",
            "Keb' Mo'", "Keb’ Mo’", "G. Moroder", "Giorgio Moroder"])
        gleich = lambda a, b: g[a] == g[b]
        self.assertTrue(gleich("Björk", "Bjork"))
        self.assertTrue(gleich("Al Jackson Jr", "Al Jackson, Jr."))
        self.assertTrue(gleich("Martin L.Gore", "Martin L. Gore"))
        self.assertTrue(gleich("Keb' Mo'", "Keb’ Mo’"))
        self.assertTrue(gleich("Donald \"Duck\" Dunn", "Donald Dunn"))
        self.assertTrue(gleich("Donald 'Duck' Dunn", "Donald Dunn"))
        self.assertFalse(gleich("James \"Diamond\" Williams", "James Williams"))     # zwei Spitznamen
        self.assertFalse(gleich("James \"Diamond\" Williams", "James “D Train” Williams"))
        self.assertFalse(gleich("G. Moroder", "Giorgio Moroder"))                  # nichts raten

    def test_aliasdatei(self):
        g = mw.personen_gruppieren(["G. Moroder", "Giorgio Moroder"], {"g. moroder": "Giorgio Moroder"})
        self.assertEqual(g["G. Moroder"], g["Giorgio Moroder"])


class Aufbau(unittest.TestCase):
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
        for i, (t, tags) in enumerate(tracks):
            self.con.execute("INSERT INTO track(album_id, pfad, nr, titel, tags_json) VALUES (?,?,?,?,?)",
                             (aid, "%s/%02d.flac" % (ordner, i + 1), i + 1, t, json.dumps(tags)))
        return aid

    def bauen(self):
        with self.con:
            return lesemodell.aufbauen(self.con)

    def test_album_kurzanzeige_auf_allen_musikerseite(self):
        band = ["Joe Strummer (vocals)", "Mick Jones (guitar)"]
        a = self.album("Clash - LC", "The Clash", "London Calling", [
            ("London Calling", {"performer": band + ["Topper Headon (drums)"], "producer": ["Guy Stevens"],
                                "personnel": ["Bill Price - engineer"]}),
            ("Brand New Cadillac", {"performer": band, "composer": ["Vince Taylor"]})])
        b = self.album("Dylan - X", "Bob Dylan", "Empire Burlesque", [
            ("Tight Connection", {"performer": ["Mick Jones (electric guitar)", "Bob Dylan (vocals)"]})], jahr="1985")
        self.album("MJ - eigen", "Mick Jones", "Eigenes", [("Solo", {})], jahr="1990")
        r = self.bauen()
        self.assertGreater(r["mitwirkungen"], 0)
        seite = katalog.album(self.con, a)
        self.assertEqual([p["name"] for p in seite["auf_allen_titeln"]], ["Joe Strummer", "Mick Jones"])
        kurz1 = seite["tracks"][0]["mitwirkende"]
        self.assertEqual([p["name"] for p in kurz1["kurz"]], ["Topper Headon"])     # Produktion/Technik nicht kurz
        self.assertEqual(kurz1["weitere"], 4)
        self.assertEqual([p["name"] for p in seite["tracks"][1]["mitwirkende"]["kurz"]], ["Vince Taylor"])
        voll = katalog.album_mitwirkende(self.con, a, seite["tracks"][0]["track_id"])
        self.assertEqual([g["gruppe"] for g in voll["gruppen"]], ["musik", "produktion", "technik"])
        self.assertEqual(voll["gruppen"][2]["personen"][0]["quellen"], ["personnel"])
        # eine Person, eine ID: Mick Jones hat ein eigenes Album
        mj = [p for p in seite["auf_allen_titeln"] if p["name"] == "Mick Jones"][0]["id"]
        self.assertEqual(self.con.execute("SELECT count(*) FROM kuenstler WHERE schluessel='mick jones'").fetchone()[0], 1)
        m = katalog.musiker(self.con, mj)
        self.assertTrue(m["kuenstlerseite"])
        self.assertEqual([k["album"] for k in m["spielt_auf"]], ["London Calling", "Empire Burlesque"])
        self.assertEqual(m["oft_zusammen_mit"][0]["name"], "Joe Strummer")
        self.assertEqual(m["rollen"][:2], ["Gitarre", "E-Gitarre"])
        self.assertEqual(katalog.musiker_titel(self.con, mj), [(a, 1, 1), (a, 1, 2), (b, 1, 1)])
        self.assertEqual([k["album"] for k in katalog.kuenstler(self.con, mj)["spielt_auf"]],
                         ["London Calling", "Empire Burlesque"])

    def test_klassik_dirigent_zuerst_und_abschalten(self):
        a = self.album("K - Beethoven", "Carlos Kleiber", "Beethoven 5", [
            ("Allegro", {"composer": ["Ludwig van Beethoven"], "conductor": ["Carlos Kleiber"],
                         "orchestra": ["Wiener Philharmoniker"], "performer": ["Rainer Küchl (violin)"]}),
            ("Andante", {"composer": ["Ludwig van Beethoven"], "conductor": ["Carlos Kleiber"]})], genre="Classical")
        self.bauen()
        s = katalog.album(self.con, a)
        self.assertEqual([p["name"] for p in s["auf_allen_titeln"]], ["Carlos Kleiber", "Ludwig van Beethoven"])
        self.assertEqual([p["name"] for p in s["tracks"][0]["mitwirkende"]["kurz"]],
                         ["Wiener Philharmoniker", "Rainer Küchl"])
        with patch.dict(os.environ, {"LINER_MITWIRKENDE": "0"}):
            self.bauen()
        self.assertNotIn("mitwirkende", katalog.album(self.con, a)["tracks"][0])

    def test_grossschreibung_und_ids_bleiben(self):
        self.album("A - 1", "Band", "Eins", [("x", {"personnel": ["MICK JAGGER - vocals"]})])
        self.album("A - 2", "Band", "Zwei", [("y", {"performer": ["Mick Jagger (vocals)"]})])
        self.bauen()
        z1 = self.con.execute("SELECT id, name FROM kuenstler WHERE schluessel='mick jagger'").fetchall()
        self.bauen()
        z2 = self.con.execute("SELECT id, name FROM kuenstler WHERE schluessel='mick jagger'").fetchall()
        self.assertEqual(z1, z2)
        self.assertEqual(z1[0][1], "Mick Jagger")


if __name__ == "__main__":
    unittest.main()
