"""Playlisten (playlisten.py, bin/linn-playlisten.py) – ohne Netz, Navidrome als Attrappe."""
import importlib.util
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import datenbank  # noqa: E402
import playlisten as pl  # noqa: E402

_spec = importlib.util.spec_from_file_location("linn_playlisten", ROOT / "bin" / "linn-playlisten.py")
linn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(linn)


class NavidromeAttrappe:
    """Subsonic-Aufrufe auf einer navidrome.db-Kopie nachgebildet (updated_at zählt hoch)."""

    def __init__(self, pfad):
        self.db_pfad, self.benutzer, self.eingerichtet = pfad, "hoerer", True
        self.aufrufe, self._uhr = [], 0

    def _neu_stand(self, con, pid):
        self._uhr += 1
        con.execute("UPDATE playlist SET updated_at = ? WHERE id = ?", ("2026-12-01 10:00:%02d" % self._uhr, pid))

    def _setzen(self, con, pid, ids):
        con.execute("DELETE FROM playlist_tracks WHERE playlist_id = ?", (pid,))
        con.executemany("INSERT INTO playlist_tracks(id, playlist_id, media_file_id) VALUES (?,?,?)",
                        [(i + 1, pid, s) for i, s in enumerate(ids)])
        con.execute("UPDATE playlist SET song_count = ? WHERE id = ?", (len(ids), pid))

    def _ids(self, con, pid):
        return [r[0] for r in con.execute("SELECT media_file_id FROM playlist_tracks WHERE playlist_id = ? "
                                          "ORDER BY id", (pid,))]

    def _ruf(self, pfad, _post=False, **a):
        self.aufrufe.append((pfad, a))
        con = sqlite3.connect(self.db_pfad)
        try:
            return self._ausfuehren(con, pfad, a)
        finally:
            con.close()

    def _ausfuehren(self, con, pfad, a):
        with con:
            if pfad == "createPlaylist" and a.get("playlistId"):
                self._setzen(con, a["playlistId"], a.get("songId") or [])
                self._neu_stand(con, a["playlistId"])
                return {"playlist": {"id": a["playlistId"]}}
            if pfad == "createPlaylist":
                pid = "p%d" % (con.execute("SELECT count(*) FROM playlist").fetchone()[0] + 1)
                con.execute("INSERT INTO playlist(id, name, comment, owner_id, updated_at) VALUES (?,?,?,?,?)",
                            (pid, a["name"], "", "u1", "x"))
                self._setzen(con, pid, a.get("songId") or [])
                self._neu_stand(con, pid)
                return {"playlist": {"id": pid}}
            if pfad == "updatePlaylist":
                pid = a["playlistId"]
                ids = self._ids(con, pid)
                if "songIndexToRemove" in a:
                    ids.pop(a["songIndexToRemove"])
                ids += a.get("songIdToAdd") or []
                self._setzen(con, pid, ids)
                for feld, spalte in (("name", "name"), ("comment", "comment")):
                    if feld in a:
                        con.execute("UPDATE playlist SET %s = ? WHERE id = ?" % spalte, (a[feld], pid))
                self._neu_stand(con, pid)
                return {}
            if pfad == "deletePlaylist":
                con.execute("DELETE FROM playlist_tracks WHERE playlist_id = ?", (a["id"],))
                con.execute("DELETE FROM playlist WHERE id = ?", (a["id"],))
                return {}
        raise AssertionError(pfad)


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.musik = os.path.join(d, "Musik")
        self.liner_db = os.path.join(d, "liner.db")
        datenbank.vorbereiten(self.liner_db)
        ln = sqlite3.connect(self.liner_db)
        self.nd_db = os.path.join(d, "navidrome.db")
        nd = sqlite3.connect(self.nd_db)
        nd.executescript("""
            CREATE TABLE user (id TEXT PRIMARY KEY, user_name TEXT);
            CREATE TABLE playlist (id TEXT PRIMARY KEY, name TEXT, comment TEXT DEFAULT '', duration REAL DEFAULT 0,
              song_count INTEGER DEFAULT 0, public BOOL DEFAULT 0, updated_at TEXT, rules TEXT, owner_id TEXT);
            CREATE TABLE playlist_tracks (id INTEGER, playlist_id TEXT, media_file_id TEXT);
            CREATE TABLE media_file (id TEXT PRIMARY KEY, path TEXT, title TEXT, artist TEXT, album TEXT,
              duration REAL, missing BOOL DEFAULT 0);
            INSERT INTO user VALUES ('u1', 'hoerer'), ('u2', 'gast');""")
        self.tracks = {}
        for a, (ordner, artist, album, titel) in enumerate([
                ("Scaggs - Out", "Boz Scaggs", "Out Of The Blues", ["Rock and Stick", "Radiator 110", "Those Lies"]),
                ("Clash - LC", "The Clash", "London Calling", ["London Calling", "Train in Vain"])], start=1):
            ln.execute("INSERT INTO album(id, ordner, artist, album, tracks) VALUES (?,?,?,?,?)",
                       (a, ordner, artist, album, len(titel)))
            os.makedirs(os.path.join(self.musik, ordner))
            for nr, t in enumerate(titel, start=1):
                pfad = "%s/%02d. %s.flac" % (ordner, nr, t)
                pathlib.Path(self.musik, pfad).touch()
                tid = ln.execute("INSERT INTO track(album_id, pfad, disc, nr, titel) VALUES (?,?,?,?,?)",
                                 (a, pfad, 1, nr, t)).lastrowid
                sid = "s%d" % tid
                nd.execute("INSERT INTO media_file VALUES (?,?,?,?,?,?,0)", (sid, pfad, t, artist, album, 200 + nr))
                self.tracks[t] = (tid, sid)
        nd.execute("INSERT INTO media_file VALUES ('weg', 'Weg/01. Weg.flac', 'Weg', 'X', 'Y', 100, 1)")
        s = lambda t: self.tracks[t][1]
        for pid, name, kommentar, ids, besitzer, regeln in [
                ("a", "mmh – Funk", "Jarv: Muss man hoeren – Funk / liste / 2026-10-25", [s("Rock and Stick"), "weg"], "u1", None),
                ("b", "Relax", "Jarv: soul,blues / abend / 2026-10", [s("Radiator 110")], "u1", None),
                ("c", "Ab Can't Let You Go 30.11", "Jarv: wie Fabolous – Can't Let You Go", [], "u1", None),
                ("d", "Elias Liste", "", [s("Those Lies")], "u2", None),
                ("e", "Smart", "", [], "u1", '{"all": []}')]:
            nd.execute("INSERT INTO playlist(id, name, comment, owner_id, updated_at, rules, song_count) "
                       "VALUES (?,?,?,?,?,?,?)", (pid, name, kommentar, besitzer, "2026-11-0%s" % (ord(pid) - 96),
                                                   regeln, len(ids)))
            nd.executemany("INSERT INTO playlist_tracks VALUES (?,?,?)", [(i + 1, pid, x) for i, x in enumerate(ids)])
        ln.commit(); nd.commit(); ln.close(); nd.close()
        self.navi = NavidromeAttrappe(self.nd_db)
        self.pl = pl.Playlisten(self.navi, self.liner_db, d)

    def tearDown(self):
        self.tmp.cleanup()

    def tid(self, t):
        return self.tracks[t][0]

    def stand(self, pid):
        return self.pl.detail(pid)["stand"]


class Lesen(Basis):
    def test_liste_nur_eigene_ohne_smart_mit_art(self):
        l = self.pl.liste()
        self.assertEqual([(x["name"], x["art"]) for x in l],
                         [("Ab Can't Let You Go 30.11", "jarv"), ("Relax", "jarv"), ("mmh – Funk", "eigen")])
        self.assertEqual(l[2]["cover_ids"], [1])

    def test_art_regeln(self):
        self.assertEqual(pl.art("Schlager-Party", "Jarv: Auswahl /  / 2026-11-27"), "eigen")
        self.assertEqual(pl.art("Training – Fortunate Son", "Jarv: Training ab Fortunate Son / liste / 2026"), "eigen")
        self.assertEqual(pl.art("Rennstrecke", "Jarv: rock,metal / schnell,kurvig / 2026-10"), "jarv")
        self.assertEqual(pl.art("Ab Hair 2.12.", ""), "jarv")
        self.assertEqual(pl.art("Meine", "Liner: angelegt 2026-12-01"), "eigen")

    def test_detail_zuordnung_und_fehlende(self):
        d = self.pl.detail("a")
        e = d["eintraege"]
        self.assertEqual((e[0]["track_id"], e[0]["album_id"], e[0]["nr"], e[0]["fehlt"]),
                         (self.tid("Rock and Stick"), 1, 1, False))
        self.assertTrue(e[1]["fehlt"])
        with self.assertRaises(pl.Fehler) as f:
            self.pl.detail("d")                                 # fremdes Konto
        self.assertEqual(f.exception.status, 404)

    def test_schon_enthalten(self):
        l = {x["id"]: x["enthaelt"] for x in self.pl.liste([self.tid("Radiator 110"), self.tid("Those Lies")])}
        self.assertEqual(l, {"a": 0, "b": 1, "c": 0})

    def test_abspielen_reihenfolge(self):
        self.pl.hinzufuegen("a", track_ids=[self.tid("Radiator 110"), self.tid("London Calling")])
        t, name = self.pl.titel_zum_abspielen("a")
        self.assertEqual((t, name), ([(1, 1, 1), (1, 1, 2), (2, 1, 1)], "mmh – Funk"))   # fehlender fällt weg
        self.assertEqual(self.pl.titel_zum_abspielen("a", ab=2)[0], [(1, 1, 2), (2, 1, 1)])
        self.assertEqual(self.pl.titel_zum_abspielen("a", ab=3, einzeln=True)[0], [(2, 1, 1)])
        gemischt = self.pl.titel_zum_abspielen("a", zufaellig=True, startwert=7)[0]
        self.assertEqual(sorted(gemischt), sorted(t))
        with self.assertRaises(pl.Fehler):
            self.pl.titel_zum_abspielen("a", ab=1, einzeln=True)     # Datei fehlt


class Schreiben(Basis):
    def merker(self):
        return os.path.exists(self.pl.merker)

    def test_neu_mit_album_und_kommentar(self):
        r = self.pl.neu("Sonntag", album_id=1)
        self.assertEqual((r["hinzugefuegt"], r["fehlend"]), (3, 0))
        d = self.pl.detail(r["id"])
        self.assertEqual([e["titel"] for e in d["eintraege"]], ["Rock and Stick", "Radiator 110", "Those Lies"])
        self.assertTrue(d["kommentar"].startswith("Liner: angelegt"))
        self.assertEqual(d["art"], "eigen")
        self.assertTrue(self.merker())
        with self.assertRaises(pl.Fehler) as f:
            self.pl.neu("sonntag")
        self.assertEqual(f.exception.status, 409)
        with self.assertRaises(pl.Fehler):
            self.pl.neu("  ")

    def test_hinzufuegen_doppelte_und_album(self):
        r = self.pl.hinzufuegen("b", self.stand("b"), album_id=1)
        self.assertEqual((r["hinzugefuegt"], r["schon_drin"]), (2, 1))
        self.assertEqual([e["titel"] for e in self.pl.detail("b")["eintraege"]],
                         ["Radiator 110", "Rock and Stick", "Those Lies"])
        r = self.pl.hinzufuegen("b", track_ids=[self.tid("Radiator 110")])
        self.assertEqual((r["hinzugefuegt"], r["schon_drin"]), (0, 1))

    def test_konflikt_bei_fremder_aenderung(self):
        alt = self.stand("b")
        self.pl.hinzufuegen("b", alt, track_ids=[self.tid("London Calling")])
        with self.assertRaises(pl.Fehler) as f:
            self.pl.hinzufuegen("b", alt, track_ids=[self.tid("Train in Vain")])
        self.assertEqual(f.exception.status, 409)

    def test_entfernen_prueft_titel(self):
        self.pl.hinzufuegen("b", track_ids=[self.tid("London Calling"), self.tid("Train in Vain")])
        with self.assertRaises(pl.Fehler) as f:
            self.pl.entfernen("b", 1, self.tid("Train in Vain"), self.stand("b"))
        self.assertEqual(f.exception.status, 409)
        self.pl.entfernen("b", 1, self.tid("London Calling"), self.stand("b"))
        self.assertEqual([e["titel"] for e in self.pl.detail("b")["eintraege"]], ["Radiator 110", "Train in Vain"])
        with self.assertRaises(pl.Fehler):
            self.pl.entfernen("b", 9, None, None)

    def test_verschieben_oben_unten_anfang(self):
        self.pl.hinzufuegen("b", track_ids=[self.tid("London Calling"), self.tid("Train in Vain")])
        self.pl.verschieben("b", 2, 0, self.stand("b"))                      # an den Anfang
        self.assertEqual([e["titel"] for e in self.pl.detail("b")["eintraege"]],
                         ["Train in Vain", "Radiator 110", "London Calling"])
        self.pl.verschieben("b", 1, 2)                                       # nach unten
        self.assertEqual([e["titel"] for e in self.pl.detail("b")["eintraege"]],
                         ["Train in Vain", "London Calling", "Radiator 110"])
        with self.assertRaises(pl.Fehler):
            self.pl.verschieben("b", 0, 5)

    def test_umbenennen(self):
        self.pl.umbenennen("b", "Abends", self.stand("b"))
        self.assertEqual(self.pl.detail("b")["name"], "Abends")
        with self.assertRaises(pl.Fehler) as f:
            self.pl.umbenennen("b", "MMH – funk")
        self.assertEqual(f.exception.status, 409)

    def test_loeschen_sichert_vorher(self):
        r = self.pl.loeschen("a", self.stand("a"))
        datei = os.path.join(self.pl.sicherung, r["gesichert"])
        inhalt = json.loads(pathlib.Path(datei).read_text(encoding="utf-8"))
        self.assertEqual((inhalt["name"], len(inhalt["titel"])), ("mmh – Funk", 2))
        self.assertEqual(inhalt["titel"][0]["song_id"], self.tracks["Rock and Stick"][1])
        with self.assertRaises(pl.Fehler):
            self.pl.detail("a")

    def test_abgeschaltet(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"LINER_PLAYLISTEN": "0"}):
            self.assertFalse(self.pl.an)
        self.assertTrue(self.pl.an)


class LinnAbgleich(Basis):
    def lauf(self, probe=False):
        self.ziel = os.path.join(self.musik, "_Linn-Playlists")
        meldungen = []
        r = linn.abgleichen(self.nd_db, "hoerer", self.musik, self.ziel, probe, rescan=None, log=meldungen.append)
        return r

    def test_schreibt_format_wie_jarv_und_nur_geaendertes(self):
        r = self.lauf()
        self.assertEqual(sorted(r["geaendert"]), ["Ab Can't Let You Go 30.11.m3u8", "Relax.m3u8", "mmh – Funk.m3u8"])
        text = pathlib.Path(self.ziel, "mmh – Funk.m3u8").read_text(encoding="utf-8")
        self.assertEqual(text, "#EXTM3U\n#EXTINF:201,Boz Scaggs - Rock and Stick\n"
                               "../Scaggs - Out/01. Rock and Stick.flac\n")              # fehlende Datei ausgelassen
        self.assertEqual(self.lauf()["geaendert"], [])
        self.pl.hinzufuegen("b", track_ids=[self.tid("London Calling")])
        self.assertEqual(self.lauf()["geaendert"], ["Relax.m3u8"])

    def test_loescht_nur_eigene_dateien(self):
        os.makedirs(os.path.join(self.musik, "_Linn-Playlists"))
        hand = os.path.join(self.musik, "_Linn-Playlists", "Von Hand.m3u8")
        pathlib.Path(hand).write_text("#EXTM3U\n")
        self.lauf()
        self.pl.loeschen("b")
        r = self.lauf()
        self.assertEqual(r["geloescht"], ["Relax.m3u8"])
        self.assertTrue(os.path.exists(hand))

    def test_probe_schreibt_nichts(self):
        r = self.lauf(probe=True)
        self.assertEqual(len(r["geaendert"]), 3)
        self.assertFalse(os.path.exists(self.ziel))


if __name__ == "__main__":
    unittest.main()
