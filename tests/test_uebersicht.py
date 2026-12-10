"""Hörhistorie (hoeren.py) und Übersichten (uebersicht.py) – ohne Netz."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import datenbank  # noqa: E402
import hoeren  # noqa: E402
import lesemodell  # noqa: E402
import uebersicht  # noqa: E402
import werke  # noqa: E402


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = os.path.join(self.tmp.name, "liner.db")
        datenbank.vorbereiten(p)
        self.con = sqlite3.connect(p)
        self.con.executescript("CREATE TABLE IF NOT EXISTS verlauf (album_id INTEGER, artist TEXT, album TEXT,"
                               " quelle TEXT, zuletzt REAL, anzahl INTEGER);"
                               "CREATE TABLE IF NOT EXISTS favorit (id INTEGER PRIMARY KEY, pfad TEXT, album_id INTEGER);")
        self.env = patch.dict(os.environ, {"LINER_WERK_AUSNAHMEN": os.path.join(self.tmp.name, "x.json")})
        self.env.start()
        uebersicht._cache.update({"abdruck": None, "werk": None, "einzeln": None})

    def tearDown(self):
        self.env.stop()
        self.con.close()
        self.tmp.cleanup()

    def album(self, ordner, artist, titel, jahr="2000", genre="Rock", tracks=(("Eins", None),), dr=None):
        aid = self.con.execute(
            "INSERT INTO album(ordner, artist, album, jahr, genre, tracks, bits, samplerate, tags_json) "
            "VALUES (?,?,?,?,?,?,16,44100,?)",
            (ordner, artist, titel, jahr, genre, len(tracks), json.dumps({"albumartist": [artist]}))).lastrowid
        for i, (t, ta) in enumerate(tracks):
            self.con.execute("INSERT INTO track(album_id, pfad, nr, titel, tags_json) VALUES (?,?,?,?,?)",
                             (aid, "%s/%02d.flac" % (ordner, i + 1), i + 1, t,
                              json.dumps({"artist": [ta]} if ta else {})))
        if dr is not None:
            self.con.execute("INSERT INTO dr_album(album_id, dr) VALUES (?,?)", (aid, dr))
        return aid

    def bauen(self):
        with self.con:
            lesemodell.aufbauen(self.con)


class Hoeren(Basis):
    def test_seite_lesen_ohne_nowplaying(self):
        d = {"recenttracks": {"@attr": {"totalPages": "3"}, "track": [
            {"@attr": {"nowplaying": "true"}, "artist": {"#text": "A"}, "name": "x"},
            {"artist": {"#text": "Black Sabbath"}, "album": {"#text": "Paranoid"}, "name": "Iron Man",
             "date": {"uts": "1700000000"}}]}}
        self.assertEqual(hoeren._seite_lesen(d), ([(1700000000, "Black Sabbath", "Paranoid", "Iron Man")], 3))

    def test_erstlauf_fortsetzbar_dann_nur_neues(self):
        class Abrufer:
            def __init__(self, seiten):
                self.seiten, self.aufrufe = seiten, []

            def rufe(self, **p):
                self.aufrufe.append(p)
                s = int(p["page"])
                daten = self.seiten.get((p.get("to"), p.get("from"), s), [])
                return {"recenttracks": {"@attr": {"totalPages": str(len([k for k in self.seiten if k[:2] == (p.get("to"), p.get("from"))]) or 1)},
                                         "track": [{"artist": {"#text": "A"}, "album": {"#text": "B"}, "name": "T%d" % z,
                                                    "date": {"uts": str(z)}} for z in daten]}}, None
        a = Abrufer({(None, None, 1): [300, 299], (None, None, 2): [298, 297]})
        self.assertEqual(hoeren.abrufen(self.con, a, "u", hoechstens_seiten=1, melden=lambda *x: None), 2)
        self.assertIsNone(hoeren._stand(self.con, "erstlauf_fertig:lastfm:u"))  # abgebrochen
        b = Abrufer({("298", None, 1): [297, 296]})
        hoeren.abrufen(self.con, b, "u", melden=lambda *x: None)              # setzt beim Aeltesten fort
        self.assertEqual(b.aufrufe[0]["to"], "298")
        self.assertEqual(hoeren._stand(self.con, "erstlauf_fertig:lastfm:u"), "1")
        c = Abrufer({(None, "301", 1): [400]})
        self.assertEqual(hoeren.abrufen(self.con, c, "u", melden=lambda *x: None), 1)
        self.assertEqual(c.aufrufe[0]["from"], "301")

    def test_zuordnung_je_werk(self):
        p = self.album("BS - Paranoid", "Black Sabbath", "Paranoid", tracks=(("Paranoid", None), ("Iron Man", None)))
        self.album("BS - Paranoid Deluxe", "Black Sabbath", "Paranoid (Deluxe Edition)", tracks=(("Paranoid", None),))
        self.album("BS - Vol 4", "Black Sabbath", "Vol. 4", tracks=(("Snowblind", None),))
        self.album("LN - Stash", "Lukas Nelson", "Stash", tracks=(("Move It", "Willie Nelson"),))
        self.bauen()
        rows = [(1, "Black Sabbath", "Paranoid", "Paranoid"),
                (2, "Black Sabbath", "Paranoid (Remastered)", "Iron Man"),    # Album mit Zusatz
                (3, "black sabbath", "", "Snowblind"),                        # ohne Album: ueber den Titel
                (4, "Black Sabbath", "Greatest Hits", "Unbekannt"),           # nicht zuordenbar
                (5, "Willie Nelson", "Stash", "Move It"),                     # Gast
                (6, "Niemand", "X", "Y")]
        self.con.executemany("INSERT INTO hoeren(konto, zeit, artist, album, titel) VALUES ('lastfm:u',?,?,?,?)", rows)
        with self.con:
            r = hoeren.zuordnen(self.con, "lastfm")
        self.assertEqual((r["scrobbles"], r["zugeordnet"]), (6, 4))
        w = werke.werk_von_album(self.con, p)[0]
        self.assertEqual(self.con.execute("SELECT anzahl, zuletzt FROM werk_hoeren WHERE werk_id=?", (w,)).fetchone(), (2, 2))

    def test_lb_abruf_rueckwaerts_dann_nur_neues(self):
        class Holen:
            def __init__(self, zeiten):
                self.zeiten, self.aufrufe = sorted(zeiten, reverse=True), []

            def __call__(self, pfad, **p):
                self.aufrufe.append(p)
                bis = int(p.get("max_ts") or 10 ** 12)
                teil = [z for z in self.zeiten if z < bis][:2]
                return {"payload": {"listens": [
                    {"listened_at": z, "track_metadata": {
                        "artist_name": "A", "track_name": "T%d" % z, "release_name": "B",
                        "mbid_mapping": {"recording_mbid": "m%d" % z}}} for z in teil]}}
        h = Holen([100, 200, 300, 400, 500])
        self.assertEqual(hoeren.lb_abrufen(self.con, h, "u", hoechstens_seiten=1, melden=lambda *x: None), 2)
        self.assertIsNone(hoeren._stand(self.con, "erstlauf_fertig:listenbrainz:u"))
        self.assertEqual(hoeren.lb_abrufen(self.con, h, "u", melden=lambda *x: None), 3)   # ab 400 weiter
        self.assertEqual(h.aufrufe[1]["max_ts"], "400")
        self.assertEqual(hoeren._stand(self.con, "erstlauf_fertig:listenbrainz:u"), "1")
        h.zeiten = [700, 600] + h.zeiten
        self.assertEqual(hoeren.lb_abrufen(self.con, h, "u", melden=lambda *x: None), 2)   # nur Neues
        self.assertEqual(self.con.execute("SELECT mbid FROM hoeren WHERE zeit=700").fetchone()[0], "m700")

    def test_nur_eine_quelle_zaehlt_mbid_zuerst(self):
        aid = self.album("BS - Paranoid", "Black Sabbath", "Paranoid", tracks=(("Paranoid", None),))
        self.con.execute("UPDATE track SET tags_json=? WHERE album_id=?",
                         (json.dumps({"musicbrainz_trackid": ["ABC-1"]}), aid))
        self.bauen()
        rows = [("lastfm:u", 1, "Black Sabbath", "Paranoid", "Paranoid", None),
                ("listenbrainz:u", 1, "Black Sabbath", "Paranoid", "Paranoid", None),
                ("listenbrainz:u", 2, "Ozzy (falsch geschrieben)", "", "Irgendwas", "abc-1")]
        self.con.executemany("INSERT INTO hoeren(konto, zeit, artist, album, titel, mbid) VALUES (?,?,?,?,?,?)", rows)
        w = werke.werk_von_album(self.con, aid)[0]
        with self.con:
            r = hoeren.zuordnen(self.con, "lastfm")
        self.assertEqual((r["scrobbles"], r["zugeordnet"]), (1, 1))      # nicht doppelt
        with self.con:
            r = hoeren.zuordnen(self.con, "listenbrainz")
        self.assertEqual((r["zugeordnet"], r["ueber_mbid"]), (2, 1))
        self.assertEqual(self.con.execute("SELECT anzahl FROM werk_hoeren WHERE werk_id=?", (w,)).fetchone()[0], 2)
        with patch.dict(os.environ, {"LINER_HOERDATEN": "listenbrainz"}):
            st = hoeren.status(self.con)
        self.assertEqual((st["quelle"], st["quote"]), ("listenbrainz", 100.0))
        self.assertEqual([k["gezaehlt"] for k in st["konten"]], [False, True])
        with patch.dict(os.environ, {"LINER_HOERDATEN": "lastfm"}):
            self.assertIsNone(hoeren.status(self.con)["quote"])            # Quote gehoert zu anderer Quelle

    def test_migration_v5_behaelt_lastfm_zeilen(self):
        p = os.path.join(self.tmp.name, "alt.db")
        con = sqlite3.connect(p)
        con.executescript("CREATE TABLE hoeren (zeit INTEGER NOT NULL, artist TEXT NOT NULL, album TEXT,"
                          " titel TEXT NOT NULL, konto TEXT, PRIMARY KEY (zeit, artist, titel)) WITHOUT ROWID;"
                          "CREATE TABLE hoeren_stand (schluessel TEXT PRIMARY KEY, wert TEXT);"
                          "INSERT INTO hoeren VALUES (1,'A','B','T','hoerer');"
                          "INSERT INTO hoeren_stand VALUES ('erstlauf_fertig:hoerer','1');"
                          "PRAGMA user_version=4;")
        datenbank.migrieren(con)
        self.assertEqual(con.execute("SELECT konto, zeit FROM hoeren").fetchall(), [("lastfm:hoerer", 1)])
        self.assertEqual(hoeren._stand(con, "erstlauf_fertig:lastfm:hoerer"), "1")
        con.close()


class Uebersicht(Basis):
    def daten(self):
        self.a = self.album("A - Zebra", "Abba", "Zebra", "1975", "Pop", dr=8)
        self.b = self.album("B - Alpha", "The Beatles", "Alpha", "1965", "Rock", dr=12)
        self.b2 = self.album("B - Alpha Deluxe", "The Beatles", "Alpha (Deluxe Edition)", "1965", "Rock", dr=11)
        self.c = self.album("C - Mitte", "Cream", "Mitte Live", "1968", "Rock", dr=10)
        self.d = self.album("D - Neu", "Deep Purple", "Neu", "1972", "Rock")
        self.bauen()

    def test_sortierungen_und_buchstaben(self):
        self.daten()
        r = uebersicht.alben(self.con)
        self.assertEqual([k["artist"] for k in r["eintraege"]], ["Abba", "The Beatles", "Cream", "Deep Purple"])
        self.assertEqual(r["gesamt"], 4)                                    # Alpha + Deluxe = ein Werk
        self.assertEqual(r["buchstaben"], {"A": 0, "B": 1, "C": 2, "D": 3})  # "Beatles, The"
        beatles = r["eintraege"][1]
        self.assertEqual((beatles["album_id"], beatles["ausgaben"]), (self.b, 2))
        self.assertEqual([k["album"] for k in uebersicht.alben(self.con, sort="titel")["eintraege"]],
                         ["Alpha", "Mitte Live", "Neu", "Zebra"])
        self.assertEqual([k["jahr"] for k in uebersicht.alben(self.con, sort="jahr", richtung="ab")["eintraege"]],
                         [1975, 1972, 1968, 1965])
        self.assertEqual([k["dr"] for k in uebersicht.alben(self.con, sort="dr", richtung="ab")["eintraege"]],
                         [12, 10, 8, None])
        z1 = [k["album_id"] for k in uebersicht.alben(self.con, sort="zufaellig", startwert=5)["eintraege"]]
        z2 = [k["album_id"] for k in uebersicht.alben(self.con, sort="zufaellig", startwert=5)["eintraege"]]
        self.assertEqual(z1, z2)

    def test_filter_seiten_einzeln(self):
        self.daten()
        self.assertEqual(uebersicht.alben(self.con, genre="rock")["gesamt"], 3)
        self.assertEqual([k["album"] for k in uebersicht.alben(self.con, jahrzehnt=1960)["eintraege"]], ["Alpha", "Mitte Live"])
        self.assertEqual([k["album"] for k in uebersicht.alben(self.con, typ="live")["eintraege"]], ["Mitte Live"])
        self.assertEqual(uebersicht.alben(self.con, einzeln=True)["gesamt"], 5)
        s = uebersicht.alben(self.con, groesse=2, seite=1)
        self.assertEqual([k["artist"] for k in s["eintraege"]], ["Cream", "Deep Purple"])
        f = uebersicht.alben(self.con)["facetten"]
        self.assertEqual(f["genres"][0], {"genre": "Rock", "alben": 3})

    def test_gehoert_gemerkt_nie(self):
        self.daten()
        wb = werke.werk_von_album(self.con, self.b)[0]
        wc = werke.werk_von_album(self.con, self.c)[0]
        self.con.executemany("INSERT INTO werk_hoeren VALUES (?,?,?)", [(wb, 9, 100), (wc, 3, 200)])
        self.con.execute("INSERT INTO verlauf(album_id, zuletzt, anzahl) VALUES (?,?,1)", (self.d, 300))
        self.con.execute("INSERT INTO favorit(pfad, album_id) VALUES ('x', ?)", (self.b2,))
        self.assertEqual([k["album"] for k in uebersicht.alben(self.con, sort="haeufig_gehoert")["eintraege"]][:2],
                         ["Alpha", "Mitte Live"])
        self.assertEqual([k["album"] for k in uebersicht.alben(self.con, sort="zuletzt_gehoert")["eintraege"]][:3],
                         ["Neu", "Mitte Live", "Alpha"])
        self.assertEqual([k["album"] for k in uebersicht.alben(self.con, nie_gehoert=True)["eintraege"]], ["Zebra"])
        self.assertEqual([k["album"] for k in uebersicht.alben(self.con, gemerkt=True)["eintraege"]], ["Alpha"])

    def test_genres_jahrzehnte_entdecken_kuenstler(self):
        self.daten()
        g = uebersicht.genres(self.con)
        self.assertEqual((g[0]["genre"], g[0]["alben"], len(g[0]["cover_ids"])), ("Rock", 3, 3))
        self.assertEqual([j["jahrzehnt"] for j in uebersicht.jahrzehnte(self.con)], [1960, 1970])
        e = uebersicht.entdecken(self.con)
        self.assertEqual(len(e["zufaellig"]), 4)
        k = uebersicht.kuenstler_liste(self.con)
        self.assertEqual([z["name"] for z in k["eintraege"]], ["Abba", "The Beatles", "Cream", "Deep Purple"])
        self.assertEqual(k["buchstaben"]["B"], 1)
        self.assertEqual([z["name"] for z in uebersicht.kuenstler_liste(self.con, buchstabe="c")["eintraege"]], ["Cream"])

    def test_zwischenspeicher_folgt_dem_datenstand(self):
        self.daten()
        self.assertEqual(uebersicht.alben(self.con)["gesamt"], 4)
        self.album("E - Neu", "Eagles", "Hotel", "1976")
        self.bauen()
        self.assertEqual(uebersicht.alben(self.con)["gesamt"], 5)



class AlbumDesTagesTest(unittest.TestCase):
    JETZT = 1796900000.0            # Dezember 2026

    def karte(self, aid, typ="studio", gehoert=0, zuletzt=None):
        return {"album_id": aid, "typ": typ, "gehoert": gehoert, "zuletzt_gehoert": zuletzt, "_titel": "x"}

    def test_bevorzugt_nie_oder_lange_gehoert(self):
        alle = [self.karte(1, gehoert=50, zuletzt=self.JETZT - 86400),        # gerade gehört
                self.karte(2),                                                  # nie
                self.karte(3, gehoert=4, zuletzt=self.JETZT - 400 * 86400),     # lange her
                self.karte(4, typ="compilation")]
        for tag in range(30):
            k = uebersicht.album_des_tages(alle, self.JETZT + tag * 86400)
            self.assertIn((k["album_id"], k["grund"]), [(2, "nie"), (3, "lange")])
            self.assertNotIn("_titel", k)

    def test_tagesfest_und_rueckfall(self):
        alle = [self.karte(i, gehoert=1, zuletzt=self.JETZT) for i in range(1, 20)]
        a = uebersicht.album_des_tages(alle, self.JETZT)
        self.assertEqual(a, uebersicht.album_des_tages(alle, self.JETZT + 60))
        self.assertIsNone(a["grund"])
        self.assertIsNone(uebersicht.album_des_tages([], self.JETZT))
        nur = [self.karte(9, typ="live")]
        self.assertEqual(uebersicht.album_des_tages(nur, self.JETZT)["album_id"], 9)


if __name__ == "__main__":
    unittest.main()
