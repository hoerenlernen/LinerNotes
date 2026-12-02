"""Ruhemodus-Tafeln (ruhe.py, Stufe H) – Fixture-Datenbank, ohne Netz und ohne Linn."""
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
import ruhe  # noqa: E402

TEXT = ("<p>Kurz.</p><p>Mit diesem Album kehrt der Sänger zu seinen Wurzeln im Blues zurück, "
        "begleitet von einer Band alter Freunde. Mehr dazu später...</p>")


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(self.db)
        self.con = sqlite3.connect(self.db)
        self.env = patch.dict(os.environ, {"LINER_WERK_AUSNAHMEN": os.path.join(self.tmp.name, "x.json"),
                                           "LINER_PERSONEN_ALIAS": os.path.join(self.tmp.name, "a.json")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.con.close()
        self.tmp.cleanup()

    def album(self, ordner, artist, titel, tracks, jahr="2018", label=None, tags=None):
        t = {"albumartist": [artist]}
        t.update(tags or {})
        aid = self.con.execute(
            "INSERT INTO album(ordner, artist, album, jahr, label, tracks, tags_json) VALUES (?,?,?,?,?,?,?)",
            (ordner, artist, titel, jahr, label, len(tracks), json.dumps(t))).lastrowid
        for i, (name, tt) in enumerate(tracks):
            self.con.execute("INSERT INTO track(album_id, pfad, disc, nr, titel, tags_json) VALUES (?,?,?,?,?,?)",
                             (aid, "%s/%02d.flac" % (ordner, i + 1), 1, i + 1, name, json.dumps(tt)))
        return aid

    def bauen(self):
        with self.con:
            lesemodell.aufbauen(self.con)

    def tid(self, pfad):
        return self.con.execute("SELECT id FROM track WHERE pfad = ?", (pfad,)).fetchone()[0]


class Tafeln(Basis):
    def setUp(self):
        super().setUp()
        keltner = {"performer": ["Jim Keltner (drums)", "Boz Scaggs (vocals)"]}
        self.boz = self.album("Scaggs - Out", "Boz Scaggs", "Out Of The Blues",
                              [("I've Just Got To Forget You", keltner), ("Radiator 110", {})],
                              label="Concord", tags={"description": [TEXT]})
        self.album("Cooder - Paradise", "Ry Cooder", "Paradise and Lunch",
                   [("Tamp 'Em Up Solid", {"performer": ["Jim Keltner (drums)"]})], jahr="1974")
        self.album("Cooder - Bop", "Ry Cooder", "Bop Till You Drop",
                   [("Little Sister", {"performer": ["Jim Keltner (drums)"]})], jahr="1979")
        self.album("Cooder - Bop (Remaster)", "Ry Cooder", "Bop Till You Drop (Remaster)",
                   [("Little Sister", {"performer": ["Jim Keltner (drums)"]})], jahr="2015")
        self.album("Dylan - Saved", "Bob Dylan", "Saved",
                   [("Solid Rock", {"performer": ["Jim Keltner (drums)"]})], jahr="1980")
        self.leer = self.album("Leer - Nix", "Niemand", "Nichts", [("Stille", {})], jahr="", label="")
        self.bauen()

    def test_mitwirkende_mit_werkzahl_und_partnern(self):
        erg = ruhe.tafeln(self.con, pfad="Scaggs - Out/01.flac")
        self.assertEqual(erg["album_id"], self.boz)
        m = [t for t in erg["tafeln"] if t["art"] == "mitwirkende"]
        self.assertEqual([t["titel"] for t in m], ["Jim Keltner"])          # Albumkünstler fällt weg
        k = m[0]
        self.assertEqual(k["kopf"], "Am Schlagzeug")
        self.assertEqual(k["alben"], 4)                                      # Remaster = dasselbe Werk
        self.assertEqual(k["text"], "Auf 4 Alben in deiner Bibliothek, u. a. mit Ry Cooder und Bob Dylan.")

    def test_album_und_textsatz_mit_herkunft(self):
        erg = ruhe.tafeln(self.con, track_id=self.tid("Scaggs - Out/02.flac"))
        arten = [t["art"] for t in erg["tafeln"]]
        self.assertEqual(arten, ["album", "text"])                          # Titel 2 ohne Mitwirkende
        a, t = erg["tafeln"]
        self.assertEqual((a["kopf"], a["titel"], a["text"]), ("Erschienen", "2018", "Label: Concord"))
        self.assertTrue(t["text"].startswith("Mit diesem Album kehrt"))
        self.assertTrue(t["text"].endswith("Freunde."))                     # ganzer Satz, kein HTML
        self.assertEqual(t["herkunft"], "Text")                             # Bezeichnung wie im Albumtext

    def test_ohne_daten_leer_und_unbekannt_none(self):
        self.assertEqual(ruhe.tafeln(self.con, pfad="Leer - Nix/01.flac")["tafeln"], [])
        self.assertIsNone(ruhe.tafeln(self.con, pfad="gibt/es/nicht.flac"))
        self.assertIsNone(ruhe.tafeln(self.con, track_id=999999))

    def test_einzelnes_album(self):
        self.album("Solo - X", "Solo", "X", [("Eins", {"performer": ["Nur Hier (bass)"]})])
        self.bauen()
        m = ruhe.tafeln(self.con, pfad="Solo - X/01.flac")["tafeln"][0]
        self.assertEqual((m["kopf"], m["text"]), ("Am Bass", "In deiner Bibliothek nur auf diesem Album."))


class Satz(unittest.TestCase):
    def test_satz(self):
        self.assertIsNone(ruhe.satz("Zu kurz."))
        self.assertIsNone(ruhe.satz("Ein Bruchstück ohne Ende, das einfach so weitergeht und nie aufhört"))
        s = ruhe.satz("Erster Satz ist lang genug für eine Tafel im Ruhemodus. Zweiter Satz folgt.")
        self.assertEqual(s, "Erster Satz ist lang genug für eine Tafel im Ruhemodus.")


if __name__ == "__main__":
    unittest.main()
