"""Last.fm je Kuenstler: Abruf (nachgebildet), Cache, Abgleich mit der Bibliothek.
Kein Netz."""
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import datenbank  # noqa: E402
import katalog  # noqa: E402
import kuenstler_extern as ke  # noqa: E402
import lesemodell  # noqa: E402


def http_fehler(code):
    return urllib.error.HTTPError("http://x", code, "x", {}, io.BytesIO(b""))


class Abruf(unittest.TestCase):
    def abrufer(self, antworten):
        folge = list(antworten)
        self.urls, self.pausen = [], []

        def oeffnen(url):
            self.urls.append(url)
            a = folge.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        return ke.Abrufer("KEY", oeffnen=oeffnen, schlafen=self.pausen.append)

    def test_aehnliche_und_top_auswerten(self):
        a = self.abrufer([{"similarartists": {"artist": [{"name": "Ozzy Osbourne", "match": "0.9"},
                                                         {"name": "", "match": "1"}]}},
                          {"toptracks": {"track": {"name": "Paranoid", "playcount": "10",
                                                   "@attr": {"rank": "1"}}}}])
        self.assertEqual(a.hole("artist.getSimilar", "Black Sabbath"),
                         ("ok", [{"name": "Ozzy Osbourne", "match": 0.9, "mbid": None}]))
        self.assertEqual(a.hole("artist.getTopTracks", "Black Sabbath"),
                         ("ok", [{"titel": "Paranoid", "rang": 1, "playcount": 10}]))
        self.assertIn("autocorrect=0", self.urls[0])
        self.assertIn("api_key=KEY", self.urls[0])

    def test_unbekannt_ist_leer_ratelimit_wird_wiederholt(self):
        a = self.abrufer([{"error": 6, "message": "not found"}])
        self.assertEqual(a.hole("artist.getSimilar", "Niemand"), ("leer", None))
        a = self.abrufer([{"error": 29, "message": "rate"}, http_fehler(503),
                          {"similarartists": {"artist": []}}])
        self.assertEqual(a.hole("artist.getSimilar", "X"), ("leer", None))
        self.assertEqual(len(self.urls), 3)
        a = self.abrufer([{"error": 10, "message": "invalid key"}])
        self.assertEqual(a.hole("artist.getSimilar", "X")[0], "fehler")
        a = self.abrufer([http_fehler(503)] * 4)
        self.assertEqual(a.hole("artist.getSimilar", "X")[0], "fehler")

    def test_drossel_vier_je_sekunde(self):
        a = self.abrufer([{"similarartists": {"artist": [{"name": "A", "match": "1"}]}}] * 3)
        for _ in range(3):
            a.hole("artist.getSimilar", "X")
        self.assertTrue(any(p > 0.2 for p in self.pausen))

    def test_titel_schluessel(self):
        f = ke.titel_schluessel
        self.assertEqual(f("Paranoid (2009 Remaster)"), f("Paranoid"))
        self.assertEqual(f("War Pigs - 2012 Remastered Version"), f("War Pigs"))
        self.assertEqual(f("Respect (feat. X)"), f("Respect"))
        self.assertNotEqual(f("Paranoid"), f("Paranoid Android"))


class MitBibliothek(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(p)
        self.con = sqlite3.connect(p)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def album(self, ordner, artist, titel, tracks, bits=16, jahr="1970"):
        aid = self.con.execute(
            "INSERT INTO album(ordner, artist, album, jahr, bits, samplerate, tags_json) VALUES (?,?,?,?,?,?,?)",
            (ordner, artist, titel, jahr, bits, 44100, json.dumps({"albumartist": [artist]}))).lastrowid
        for i, (t, tt) in enumerate(tracks):
            self.con.execute("INSERT INTO track(album_id, pfad, disc, nr, titel, bits, samplerate, tags_json) "
                             "VALUES (?,?,?,?,?,?,?,?)",
                             (aid, "%s/%02d.flac" % (ordner, i + 1), 1, i + 1, t, bits, 44100, json.dumps(tt)))
        return aid

    def kid(self, name):
        return self.con.execute("SELECT id FROM kuenstler WHERE schluessel=?",
                                (lesemodell.schluessel(name),)).fetchone()[0]

    def bauen(self):
        with self.con:
            lesemodell.aufbauen(self.con)

    def test_faellig_nur_mit_seite_meiste_alben_zuerst_und_ablauf(self):
        self.album("A1", "Aretha Franklin", "Lady Soul", [("Chain", {})])
        self.album("A2", "Aretha Franklin", "Young", [("Rock", {})])
        self.album("B1", "Bob Marley", "Exodus", [("Jamming", {"artist": ["Gast Person"]})])
        self.bauen()
        f = ke.faellig(self.con, jetzt=1000.0)
        self.assertEqual([x[1] for x in f], ["Aretha Franklin", "Bob Marley"])   # kein Gast
        self.assertEqual(f[0][2], ["lastfm_aehnlich", "lastfm_top"])
        a = self.kid("Aretha Franklin")
        ke.speichern(self.con, a, "lastfm_aehnlich", "ok", [], jetzt=1000.0)
        ke.speichern(self.con, a, "lastfm_top", "fehler", {"grund": "x"}, jetzt=1000.0)
        f = ke.faellig(self.con, jetzt=1000.0 + 3600)
        self.assertEqual([x[2] for x in f if x[1] == "Aretha Franklin"], [])
        f = ke.faellig(self.con, jetzt=1000.0 + 2 * 86400)
        self.assertEqual([x[2] for x in f if x[1] == "Aretha Franklin"], [["lastfm_top"]])
        f = ke.faellig(self.con, jetzt=1000.0 + 31 * 86400)
        self.assertEqual([x[2] for x in f if x[1] == "Aretha Franklin"], [["lastfm_aehnlich", "lastfm_top"]])
        self.assertEqual(len(ke.faellig(self.con, jetzt=1000.0, hoechstens=1)), 1)

    def test_kurze_namen_abgefragt_aber_streng_bestaetigt(self):
        for o, n in [("M1", "-M-"), ("U", "U2"), ("Y", "Yes"), ("S", "!!!")]:
            self.album(o, n, "X", [("t", {})])
        self.bauen()
        self.assertEqual(sorted(x[1] for x in ke.faellig(self.con, jetzt=1.0)), ["-M-", "U2", "Yes"])

    def test_kurzer_name_braucht_drei_treffer(self):
        k = self._top("U2", ["One", "Bad", "Elevation", "Vertigo"], ["One", "Bad"])
        self.assertFalse(katalog.kuenstler(self.con, k)["lastfm_bestaetigt"])
        ke.speichern(self.con, k, "lastfm_top", "ok", [{"titel": t, "rang": i + 1}
                                                      for i, t in enumerate(["One", "Bad", "Vertigo"])])
        self.assertTrue(katalog.kuenstler(self.con, k)["lastfm_bestaetigt"])
        # Fremder gleichnamiger Kuenstler: faellt durch wie Grego
        m = self._top("M", ["Le Baiser", "Machistador"], ["Pop Muzik", "Fremd", "Noch fremder"])
        self.assertFalse(katalog.kuenstler(self.con, m)["lastfm_bestaetigt"])

    def _top(self, name, titel_bib, titel_lastfm):
        self.album(name, name, "Album", [(t, {}) for t in titel_bib])
        self.bauen()
        k = self.kid(name)
        ke.speichern(self.con, k, "lastfm_top", "ok",
                     [{"titel": t, "rang": i + 1, "playcount": 1} for i, t in enumerate(titel_lastfm)])
        ke.speichern(self.con, k, "lastfm_aehnlich", "ok", [{"name": name, "match": 1.0}])
        return k

    def test_ohne_bestaetigung_keine_zeilen(self):
        # gleichnamiger anderer Kuenstler: kein einziger Top-Song liegt bei uns
        k = self._top("Grego Band", ["Brother's In Arms"], ["Fremder Hit", "Noch einer"])
        s = katalog.kuenstler(self.con, k)
        self.assertEqual((s["aehnlich"], s["top_songs"], s["lastfm_bestaetigt"]), ([], [], False))

    def test_ein_wort_name_braucht_zwei_treffer(self):
        k = self._top("Heatwave", ["Boogie Nights", "Too Hot", "Groove Line", "Mind Blowing", "Ain't No Half"],
                      ["Boogie Nights", "Fremd"])
        self.assertFalse(katalog.kuenstler(self.con, k)["lastfm_bestaetigt"])
        ke.speichern(self.con, k, "lastfm_top", "ok", [{"titel": "Boogie Nights", "rang": 1},
                                                      {"titel": "Groove Line", "rang": 2}])
        s = katalog.kuenstler(self.con, k)
        self.assertTrue(s["lastfm_bestaetigt"])
        self.assertEqual([t["titel"] for t in s["top_songs"]], ["Boogie Nights", "Groove Line"])

    def test_ein_wort_name_mit_wenig_titeln_reicht_einer(self):
        k = self._top("Grego", ["Brother's In Arms"], ["Brother's In Arms"])
        self.assertTrue(katalog.kuenstler(self.con, k)["lastfm_bestaetigt"])

    def test_aehnliche_nur_bibliothek_streng_vor_locker(self):
        self.album("BS", "Black Sabbath", "Paranoid", [("Paranoid", {})])
        self.album("OZ", "Ozzy Osbourne", "Blizzard", [("Crazy Train", {})])
        self.album("DP", "Deep Purple", "Machine Head", [("Highway Star", {})])
        self.album("EWF", "Earth, Wind & Fire", "Gratitude", [("Shining Star", {})])
        self.album("M1", "-M-", "Qui de nous deux", [("x", {})])
        self.album("M2", "M", "Y", [("y", {})])
        self.bauen()
        bs = self.kid("Black Sabbath")
        ke.speichern(self.con, bs, "lastfm_aehnlich", "ok", [
            {"name": "ozzy osbourne", "match": 1.0}, {"name": "Dio", "match": 0.9},
            {"name": "Black Sabbath", "match": 0.8},
            {"name": "Earth, Wind and Fire", "match": 0.7},      # locker eindeutig
            {"name": "M", "match": 0.6},                          # streng: nur M, nicht -M-
            {"name": "Deep Purple", "match": 0.5}])
        r = ke.aehnliche(self.con, bs)
        self.assertEqual([x["name"] for x in r], ["Ozzy Osbourne", "Earth, Wind & Fire", "M", "Deep Purple"])
        self.assertEqual(r[0]["quelle"], "Last.fm")
        self.assertEqual(ke.aehnliche(self.con, self.kid("Deep Purple")), [])

    def test_top_songs_beste_fassung_und_rang(self):
        self.album("BS1", "Black Sabbath", "Paranoid", [("War Pigs", {}), ("Paranoid", {})], jahr="1970")
        self.album("BS2", "Black Sabbath", "Greatest Hits", [("Paranoid (2009 Remaster)", {}), ("Iron Man", {})])
        self.album("BS3", "Black Sabbath", "Paranoid (Deluxe)", [("Paranoid", {})], bits=24, jahr="2016")
        self.album("VA", "Various Artists", "Metal", [("Iron Man", {"artist": ["Black Sabbath"]})])
        self.bauen()
        bs = self.kid("Black Sabbath")
        ke.speichern(self.con, bs, "lastfm_top", "ok", [
            {"titel": "Paranoid", "rang": 1, "playcount": 9}, {"titel": "Iron Man", "rang": 2, "playcount": 8},
            {"titel": "Children of the Grave", "rang": 3, "playcount": 7},
            {"titel": "War Pigs", "rang": 4, "playcount": 6}])
        r = ke.top_songs(self.con, bs)
        self.assertEqual([(x["titel"], x["album"]) for x in r],
                         [("Paranoid", "Paranoid (Deluxe)"),        # Studio, 24 bit vor 16 bit
                          ("Iron Man", "Greatest Hits"),            # eigenes Album vor Sampler-Gast
                          ("War Pigs", "Paranoid")])
        self.assertEqual((r[0]["disc"], r[0]["nr"], r[0]["rang"]), (1, 1, 1))

    def test_kuenstlerseite_enthaelt_zeilen_auch_ohne_daten(self):
        self.album("A", "Aretha Franklin", "Lady Soul", [("Chain", {})])
        self.bauen()
        s = katalog.kuenstler(self.con, self.kid("Aretha Franklin"))
        self.assertEqual((s["aehnlich"], s["top_songs"], s["lastfm_bestaetigt"]), ([], [], False))


if __name__ == "__main__":
    unittest.main()
