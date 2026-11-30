"""Lesemodell Kuenstler - gegen eine erzeugte Datenbank, ohne Musikdateien."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import datenbank  # noqa: E402
import lesemodell  # noqa: E402


class Bibliothek:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pfad = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(self.pfad)
        self.con = sqlite3.connect(self.pfad)
        self.con.execute("PRAGMA foreign_keys=ON")

    def album(self, ordner, albumartist=None, artist=None, genre="Rock", tracks=()):
        at = {}
        if albumartist is not None:
            at["albumartist"] = albumartist if isinstance(albumartist, list) else [albumartist]
        if artist is not None:
            at["artist"] = [artist]
        cur = self.con.execute(
            "INSERT INTO album(ordner, artist, album, genre, tags_json) VALUES (?,?,?,?,?)",
            (ordner, (at.get("albumartist") or at.get("artist") or [""])[0], ordner, genre,
             json.dumps(at)))
        aid = cur.lastrowid
        for i, t in enumerate(tracks or [{}]):
            self.con.execute("INSERT INTO track(album_id, pfad, nr, tags_json) VALUES (?,?,?,?)",
                             (aid, "%s/%02d.flac" % (ordner, i + 1), i + 1, json.dumps(t)))
        return aid

    def aufbauen(self):
        with self.con:
            return lesemodell.aufbauen(self.con)

    def rollen(self, name):
        return sorted(self.con.execute(
            "SELECT a.ordner, ak.rolle, ak.quelle FROM album_kuenstler ak "
            "JOIN kuenstler k ON k.id = ak.kuenstler_id JOIN album a ON a.id = ak.album_id "
            "WHERE k.schluessel = ?", (lesemodell.schluessel(name),)))

    def kuenstler(self):
        return {s: (i, n) for i, n, s in self.con.execute("SELECT id, name, schluessel FROM kuenstler")}

    def schliessen(self):
        self.con.close()
        self.tmp.cleanup()


class Regeln(unittest.TestCase):
    def setUp(self):
        self.b = Bibliothek()

    def tearDown(self):
        self.b.schliessen()

    def test_schluessel_trennt_und_vereint_wie_geplant(self):
        for o, n in [("A1", "-M-"), ("A2", "M"), ("A3", "Michel'le"), ("A4", "MICHELLE"),
                     ("A5", "billy woods"), ("A6", "Billy Woods"), ("A7", "Billy  Woods"),
                     ("A8", "KMD"), ("A9", "K.M.D.")]:
            self.b.album(o, n)
        self.b.aufbauen()
        k = self.b.kuenstler()
        for name in ("-m-", "m", "michel'le", "michelle", "kmd", "k.m.d."):
            self.assertIn(name, k)
        self.assertEqual(len([s for s in k if s.startswith("billy")]), 1)
        self.assertEqual(len(self.b.rollen("Billy Woods")), 3)
        self.assertNotIn("  ", k["billy woods"][1])

    def test_keine_trennung_an_und_und_komma(self):
        self.b.album("X", "Earth, Wind & Fire", tracks=[{"artist": ["Earth, Wind & Fire"]}])
        self.b.album("Y", "Simon & Garfunkel")
        self.b.aufbauen()
        self.assertIn("earth, wind & fire", self.b.kuenstler())
        self.assertNotIn("simon", self.b.kuenstler())

    def test_gaeste_aus_feat_und_fremde_trackkuenstler(self):
        self.b.album("Lukas Nelson - Stash", "Lukas Nelson", tracks=[
            {"artist": ["Willie Nelson"]}, {"artist": ["Lukas Nelson feat. Neil Young"]},
            {"artist": ["Lukas Nelson (ft. Kesha)"]}, {"artist": ["Lukas Nelson"]}])
        self.b.aufbauen()
        self.assertEqual(self.b.rollen("Lukas Nelson"), [("Lukas Nelson - Stash", "album", "tag")])
        for g in ("Willie Nelson", "Neil Young", "Kesha"):
            self.assertEqual(self.b.rollen(g), [("Lukas Nelson - Stash", "gast", "tag")], g)

    def test_bandname_mit_with_am_anfang(self):
        self.b.album("Z", "With Confidence")
        self.b.aufbauen()
        self.assertIn("with confidence", self.b.kuenstler())

    def test_sampler_ohne_eigene_seite_trackkuenstler_erscheinen(self):
        self.b.album("Sampler", "Various Artists", tracks=[{"artist": ["Aretha Franklin"]},
                                                          {"artist": ["Otis Redding"]}])
        r = self.b.aufbauen()
        self.assertNotIn("various artists", self.b.kuenstler())
        self.assertEqual(self.b.rollen("Otis Redding"), [("Sampler", "gast", "tag")])
        self.assertEqual(r["sampler"], 1)

    def test_sampler_liste_einstellbar(self):
        self.b.album("Bravo Hits", "Bravo")
        with patch.dict(os.environ, {"LINER_VA": "Bravo"}):
            self.b.aufbauen()
        self.assertNotIn("bravo", self.b.kuenstler())

    def test_rueckfall_ordnername_gekennzeichnet(self):
        self.b.album("Heatwave - Boogie Nights (2018)", None)
        self.b.aufbauen()
        self.assertEqual(self.b.rollen("Heatwave"),
                         [("Heatwave - Boogie Nights (2018)", "album", "ordner")])

    def test_fallback_artist_wenn_kein_albumartist(self):
        self.b.album("Q", None, artist="Queen")
        self.b.aufbauen()
        self.assertEqual(self.b.rollen("Queen"), [("Q", "album", "tag")])

    def test_komponist_nur_klassik_oder_bekannter_interpret(self):
        self.b.album("Bach", "Glenn Gould", genre="Classical",
                     tracks=[{"artist": ["Glenn Gould"], "composer": ["Johann Sebastian Bach"]}])
        self.b.album("Song", "Joe Cocker",
                     tracks=[{"composer": ["Paul McCartney"]}, {"composer": ["Unbekannter Autor"]}])
        self.b.album("Ram", "Paul McCartney")
        self.b.album("Mine", "Carole King", tracks=[{"composer": ["Carole King"]}])
        self.b.aufbauen()
        self.assertEqual(self.b.rollen("Johann Sebastian Bach"), [("Bach", "komponist", "tag")])
        self.assertIn(("Song", "komponist", "tag"), self.b.rollen("Paul McCartney"))
        # Seit Stufe D ist der Songwriter als Person (Mitwirkung) eingetragen,
        # bekommt aber keine Albumrolle und damit keine Kuenstlerseite.
        self.assertEqual(self.b.rollen("Unbekannter Autor"), [])
        self.assertEqual(self.b.rollen("Carole King"), [("Mine", "album", "tag")])

    def test_sortname(self):
        self.assertEqual(lesemodell.sortname("The Beatles"), "Beatles, The")
        self.assertEqual(lesemodell.sortname("Die Ärzte"), "Ärzte, Die")
        self.assertEqual(lesemodell.sortname("Theo Parrish"), "Theo Parrish")
        self.assertEqual(lesemodell.sortname("The"), "The")

    def test_ids_bleiben_stabil_und_werden_nie_geloescht(self):
        a = self.b.album("A", "Aretha Franklin")
        self.b.album("B", "Bob Marley")
        self.b.aufbauen()
        vorher = self.b.kuenstler()
        self.b.con.execute("DELETE FROM album WHERE id=?", (a,))
        self.b.album("C", "Curtis Mayfield")
        self.b.aufbauen()
        nachher = self.b.kuenstler()
        self.assertEqual(nachher["bob marley"][0], vorher["bob marley"][0])
        self.assertIn("aretha franklin", nachher)              # bleibt, ohne Alben
        self.assertEqual(self.b.rollen("Aretha Franklin"), [])
        self.assertEqual(self.b.aufbauen()["neu"], 0)          # zweiter Lauf: nichts Neues

    def test_name_ist_haeufigste_schreibweise(self):
        self.b.album("1", "billy woods")
        self.b.album("2", "billy woods")
        self.b.album("3", "Billy Woods")
        self.b.aufbauen()
        self.assertEqual(self.b.kuenstler()["billy woods"][1], "billy woods")

    def test_album_loeschen_entfernt_zuordnungen(self):
        a = self.b.album("A", "Aretha Franklin")
        self.b.aufbauen()
        self.b.con.execute("DELETE FROM album WHERE id=?", (a,))
        self.assertEqual(self.b.con.execute("SELECT count(*) FROM album_kuenstler").fetchone()[0], 0)


class Migration(unittest.TestCase):
    def test_user_version_und_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.db")
            datenbank.vorbereiten(p)
            datenbank.vorbereiten(p)
            con = sqlite3.connect(p)
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], datenbank.VERSION)
            tabellen = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"kuenstler", "album_kuenstler", "album", "track"} <= tabellen)
            con.close()

    def test_neuere_datenbank_bleibt_unberuehrt(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.db")
            con = sqlite3.connect(p)
            con.execute("PRAGMA user_version = 99")
            self.assertEqual(datenbank.migrieren(con), 99)
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 99)
            con.close()


if __name__ == "__main__":
    unittest.main()
