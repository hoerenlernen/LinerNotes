"""Regressionstests ohne Zugriff auf reale Player, Musik oder API-Konten."""
import importlib
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import datenbank
import sicherheit
import notes
import bibliothek
import hoerenlernen
import umgebung

class ReleaseTests(unittest.TestCase):
    def test_schema_empty_and_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            db = str(pathlib.Path(d)/"nested/db.sqlite")
            datenbank.vorbereiten(db); datenbank.vorbereiten(db)
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT count(*) FROM album").fetchone()[0], 0)
                self.assertEqual(c.execute("SELECT count(*) FROM dr_album").fetchone()[0], 0)

    def test_missing_media_server(self):
        result = bibliothek.Bibliothek().suche("Album")
        self.assertEqual(result["treffer"], [])
        self.assertIn("Medienserver", result["fehler"])

    def test_minim_unicode_and_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            music = pathlib.Path(d)/"music";music.mkdir()
            (music/"Björk.flac").write_bytes(b"test")
            secret = pathlib.Path(d)/"secret.flac";secret.write_bytes(b"secret")
            (music/"link.flac").symlink_to(secret)
            with patch.object(notes, "ROOT", str(music)):
                self.assertEqual(notes.url_zu_pfad("http://server/minimserver/*/Musik/Bj*c3*b6rk"), str(music/"Björk.flac"))
                for path in ["../secret", "*2e*2e/secret", "link"]:
                    self.assertIsNone(notes.url_zu_pfad("http://server/minimserver/*/Musik/"+path))

    def test_external_cover_allowlist(self):
        hosts = {"192.0.2.10"}
        self.assertTrue(sicherheit.cover_url_erlaubt("http://192.0.2.10:9790/cover",hosts))
        for url in ["http://127.0.0.1/admin", "http://169.254.169.254/", "file:///etc/passwd", "http://user@192.0.2.10/", "http://example.com/"]:
            self.assertFalse(sicherheit.cover_url_erlaubt(url,hosts))

    def test_no_redirect(self):
        handler=sicherheit.KeineWeiterleitung()
        self.assertIsNone(handler.redirect_request(None,None,302,"",{},"http://127.0.0.1/"))

    def test_cover_rejects_svg_and_oversized(self):
        from email.message import Message
        from unittest.mock import MagicMock
        response = MagicMock(); response.__enter__.return_value=response
        for typ, data in [("image/svg+xml", b"<svg/>"), ("image/png", b"x"*(8*1024*1024+1))]:
            response.headers=Message();response.headers["Content-Type"]=typ
            response.read.return_value=data
            with patch("urllib.request.OpenerDirector.open",return_value=response):
                with self.assertRaises(ValueError): sicherheit.cover_laden("http://192.0.2.10/a")

    def test_origin_checks(self):
        self.assertTrue(sicherheit.origin_erlaubt(None,"liner.example.com"))
        self.assertTrue(sicherheit.origin_erlaubt("https://liner.example.com","liner.example.com"))
        for value in ["null", "https://evil.example", "https://liner.example.com.evil.example"]:
            self.assertFalse(sicherheit.origin_erlaubt(value,"liner.example.com"))

    def test_environment_no_shell_execution_or_override(self):
        with tempfile.TemporaryDirectory() as d:
            f=pathlib.Path(d)/"env";f.write_text('LINER_TEST="two words"\nLINER_KEEP=new\nLINER_LITERAL=$(touch /should-not-exist)\n')
            with patch.dict(os.environ,{"LINER_ENV":str(f),"LINER_KEEP":"old"}):
                umgebung.laden()
                self.assertEqual(os.environ["LINER_TEST"],"two words")
                self.assertEqual(os.environ["LINER_KEEP"],"old")
                self.assertTrue(os.environ["LINER_LITERAL"].startswith("$(touch"))

    def test_missing_music_does_not_erase_index(self):
        with tempfile.TemporaryDirectory() as d:
            db=str(pathlib.Path(d)/"db");datenbank.vorbereiten(db)
            with sqlite3.connect(db) as c:c.execute("INSERT INTO album(ordner,gesehen) VALUES ('keep',1)")
            env={**os.environ,"LINER_MUSIC_ROOT":d+"/missing","LINER_DB":db,"LINER_ENV":d+"/missing.env"}
            r=subprocess.run([sys.executable,str(ROOT/"bin/index.py")],env=env,capture_output=True)
            self.assertNotEqual(r.returncode,0)
            with sqlite3.connect(db) as c:self.assertEqual(c.execute("SELECT count(*) FROM album").fetchone()[0],1)

    def test_medley_boundaries(self):
        e=hoerenlernen.Eintrag({"artist":"Test","album":"Test","medley_grenzen":{"1":{"2":"1:00"}},"hinweise":[{"text":"Listen","nr":1,"bis":2,"zeit":"1:10"}]},"", "test.md")
        self.assertEqual(len(e.hinweise),1)
        self.assertEqual(e.hinweise[0]["nr"], 2)
        self.assertEqual(e.hinweise[0]["zeit_s"], 10)
        self.assertIsNone(e.hinweise[0]["bis"])
        with self.assertRaises(ValueError):
            hoerenlernen.Eintrag({"medley_grenzen": {}, "hinweise": [
                {"text":"Listen", "nr":1, "bis":2, "zeit":"1:10"}]}, "", "test.md")

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.env=patch.dict(os.environ, {"LINER_DB":cls.tmp.name+"/liner.db", "LINER_DATENDIR":cls.tmp.name,"LINER_SCROBBELN":"0","NAVIDROME_SPIEGELN":"0","LINER_MUSIC_ROOT":cls.tmp.name})
        cls.env.start()
        player={"host":"192.0.2.20","port":1234,"udn":"test"}
        with patch("finden.player",return_value=player),patch("finden.medienserver",return_value=None):
            cls.api=importlib.import_module("main")
        cls.dbpatch=patch.object(notes,"DB",cls.tmp.name+"/liner.db");cls.dbpatch.start()
        from fastapi.testclient import TestClient
        cls.client=TestClient(cls.api.app)  # no lifespan: no hardware requests

    @classmethod
    def tearDownClass(cls):
        cls.client.close();cls.dbpatch.stop();cls.env.stop();cls.tmp.cleanup()

    def test_fresh_install_endpoints(self):
        for path in ["/", "/api/now", "/api/dr", "/api/pruefen", "/api/favoriten", "/api/health"]:
            self.assertEqual(self.client.get(path).status_code,200,path)

    def test_suche_ohne_index_faellt_zurueck(self):
        import datenbank
        datenbank.vorbereiten(self.tmp.name + "/liner.db")
        r = self.client.get("/api/suche", params={"q": "dylan"})
        self.assertEqual((r.status_code, r.json()["verfuegbar"]), (200, False))
        self.assertEqual(self.client.get("/api/suche/quatsch", params={"q": "x"}).status_code, 404)
        import sqlite3, suche
        con = sqlite3.connect(self.tmp.name + "/liner.db")
        with con:
            suche.aufbauen(con)
        con.close()
        r = self.client.get("/api/suche", params={"q": "dylan"}).json()
        self.assertEqual((r["verfuegbar"], r["gesamt"]), (True, {}))
        self.assertIn("dauer_ms", r)
        self.assertEqual(self.client.get("/api/suche/titel", params={"q": "x"}).json()["gesamt"], 0)
        with patch.dict(os.environ, {"LINER_SUCHE": "minim"}):
            self.assertFalse(self.client.get("/api/suche", params={"q": "dylan"}).json()["verfuegbar"])

    def test_playlisten_ohne_navidrome(self):
        from unittest.mock import PropertyMock
        with patch.object(type(self.api.playlisten), "an", new_callable=PropertyMock, return_value=False):
            self.assertEqual(self.client.get("/api/playlisten").status_code, 404)
            self.assertEqual(self.client.post("/api/playlist", json={"name": "x"}).status_code, 404)
        r = self.client.post("/api/playlist", json={"name": "x"}, headers={"Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_gemerkt_endpunkte(self):
        import datenbank
        datenbank.vorbereiten(self.tmp.name + "/liner.db")
        with patch.object(self.api, "spaeter", self.api.gemerkt_mod.Spaeter(self.tmp.name + "/spaeter.db")):
            r = self.client.post("/api/spaeter", json={"art": "album", "id": 7})
            self.assertEqual(r.json()["an"], True)
            self.assertEqual(self.client.post("/api/spaeter", json={"art": "x", "id": 7}).status_code, 400)
            self.assertEqual(self.client.get("/api/merkstatus").json()["spaeter"]["album"], [7])
            g = self.client.get("/api/gemerkt").json()
            self.assertEqual(set(g), {"favoriten", "spaeter", "navidrome"})
            e = self.client.get("/api/entdecken").json()
            self.assertIn("spaeter", e)
        self.assertIn("titel", self.client.get("/api/bibliothek/zahlen").json())
        r = self.client.post("/api/stern", json={"art": "album", "id": 1}, headers={"Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_ruhe_endpunkt(self):
        import datenbank, json, sqlite3
        datenbank.vorbereiten(self.tmp.name + "/liner.db")
        with sqlite3.connect(self.tmp.name + "/liner.db") as c:
            aid = c.execute("INSERT INTO album(ordner, artist, album, jahr, label, tracks, tags_json) "
                            "VALUES ('R - A', 'R', 'A', '1999', 'Lbl', 1, '{}')").lastrowid
            tid = c.execute("INSERT INTO track(album_id, pfad, disc, nr, titel, tags_json) "
                            "VALUES (?, 'R - A/01.flac', 1, 1, 'T', '{}')", (aid,)).lastrowid
        r = self.client.get("/api/ruhe", params={"pfad": "R - A/01.flac"})
        self.assertEqual((r.status_code, r.json()["track_id"]), (200, tid))
        self.assertEqual(r.json()["tafeln"][0]["titel"], "1999")
        for p in ["../R - A/01.flac", "R - A/../../etc/passwd", "/etc/passwd", "R - A/01.flac/.."]:
            self.assertEqual(self.client.get("/api/ruhe", params={"pfad": p}).status_code, 404, p)
        self.assertEqual(self.client.get("/api/ruhe").status_code, 400)
        self.assertEqual(self.client.get("/api/ruhe/%d" % tid).status_code, 404)        # Endpoint entfernt
        en = self.client.get("/api/ruhe", params={"pfad": "R - A/01.flac"}, headers={"Accept-Language": "en-US"})
        self.assertEqual(en.json()["tafeln"][0]["kopf"], "Released")
        fr = self.client.get("/api/ruhe", params={"pfad": "x"}, headers={"Accept-Language": "fr-FR"})
        self.assertEqual(fr.json()["grund"], "Track not found.")                  # Rückfall Englisch
        de = self.client.get("/api/ruhe", params={"pfad": "x"})
        self.assertEqual(de.json()["grund"], "Titel nicht gefunden.")

    def lautstaerke(self, was, koerper, jetzt, geraetelimit=98, vol_max=65):
        """Ein Lautstärkebefehl gegen einen gemockten Linn -> gesetzter Wert oder None."""
        from unittest.mock import MagicMock
        setzen = MagicMock(return_value=(True, None))
        with patch.object(self.api.linn, "lautstaerke_lesen",
                          return_value={"wert": jetzt, "stumm": False, "geraetelimit": geraetelimit}), \
             patch.object(self.api.linn, "lautstaerke_setzen", setzen), \
             patch.object(self.api, "VOL_MAX", vol_max), patch.object(self.api, "VOL_SCHRITT_MAX", 5):
            r = self.client.post("/api/steuerung/lautstaerke/" + was, json=koerper)
        self.assertEqual(r.status_code, 200)
        return setzen.call_args[0][0] if setzen.called else None

    def test_lautstaerke_obergrenze_auch_beim_setzen(self):
        self.assertEqual(self.lautstaerke("setzen", {"wert": 90}, jetzt=64), 65)      # Obergrenze
        self.assertEqual(self.lautstaerke("setzen", {"wert": 90}, jetzt=40), 45)      # Schrittweite
        self.assertIsNone(self.lautstaerke("setzen", {"wert": 98}, jetzt=65))         # an der Grenze: nichts
        self.assertEqual(self.lautstaerke("setzen", {"wert": 69}, jetzt=66, vol_max=70), 69)
        self.assertEqual(self.lautstaerke("setzen", {"wert": 80}, jetzt=68, vol_max=70), 70)
        self.assertEqual(self.lautstaerke("setzen", {"wert": 60}, jetzt=58, geraetelimit=59), 59)
        self.assertEqual(self.lautstaerke("setzen", {"wert": -10}, jetzt=2), 0)

    def test_lautstaerke_ohne_eigene_grenze_gilt_geraetelimit(self):
        self.assertEqual(self.lautstaerke("setzen", {"wert": 90}, jetzt=64, vol_max=None), 69)   # nur Schrittweite
        self.assertEqual(self.lautstaerke("lauter", {"schritt": 1}, jetzt=70, vol_max=None), 71)
        self.assertIsNone(self.lautstaerke("lauter", {"schritt": 1}, jetzt=80, geraetelimit=80, vol_max=None))
        self.assertEqual(self.lautstaerke("setzen", {"wert": 99}, jetzt=96, vol_max=None), 98)  # Geräte-VolumeLimit

    def test_lautstaerke_schritte(self):
        self.assertEqual(self.lautstaerke("lauter", {"schritt": 1}, jetzt=30), 31)
        self.assertEqual(self.lautstaerke("lauter", {"schritt": 50}, jetzt=30), 35)   # größter Schritt 5
        self.assertIsNone(self.lautstaerke("lauter", {"schritt": 1}, jetzt=65))       # Obergrenze
        self.assertEqual(self.lautstaerke("leiser", {"schritt": 1}, jetzt=30), 29)

    def test_steuerstand_mit_raum(self):
        with patch.object(self.api.linn, "lautstaerke_lesen", return_value={"wert": 30, "stumm": False,
                                                                          "geraetelimit": 98}), \
             patch.object(self.api.linn, "quelle", return_value={"typ": "Playlist", "name": "Playlist"}), \
             patch.object(self.api.linn, "aufruf", return_value={"Room": "Wohnzimmer", "Name": "Klimax"}):
            self.api.linn._raum = None
            r = self.client.get("/api/steuerung/stand").json()
        self.assertEqual((r["raum"], r["lautstaerke"]["wert"]), ("Wohnzimmer", 30))
        with patch.object(self.api.linn, "aufruf", side_effect=OSError("weg")):
            self.api.linn._raum = None
            self.assertIsNone(self.api.linn.raum())

    def test_lautstaerke_zweite_schranke_im_linn(self):
        import linn as linn_mod
        geraet = linn_mod.Linn("192.0.2.1", 1, "x")
        with patch.object(geraet, "steuern_volume", return_value=(True, None)) as sv, \
             patch.dict(os.environ, {"LINER_VOL_MAX": "65"}):
            geraet.lautstaerke_setzen(90)
            geraet.lautstaerke_setzen(-3)
        self.assertEqual([c.args[1]["Value"] for c in sv.call_args_list], [65, 0])
        with patch.object(geraet, "steuern_volume", return_value=(True, None)) as sv, \
             patch.dict(os.environ, {"LINER_VOL_MAX": ""}):
            geraet.lautstaerke_setzen(90)
        self.assertEqual(sv.call_args.args[1]["Value"], 90)

    def test_cross_site_control_is_blocked(self):
        with patch.object(self.api.linn,"steuern") as control:
            r=self.client.post("/api/steuerung/play",headers={"Origin":"https://evil.example"})
            self.assertEqual(r.status_code,403);control.assert_not_called()

    def test_native_control_still_works(self):
        from unittest.mock import AsyncMock
        with patch.object(self.api.linn,"steuern",return_value=(True,"ok")),patch.object(self.api,"_nachfassen",new_callable=AsyncMock):
            self.assertEqual(self.client.post("/api/steuerung/play").status_code,200)

    def test_unindexed_local_cover_is_served_and_preserved(self):
        import local_cover
        album = pathlib.Path(self.tmp.name) / "New & Bach"
        album.mkdir(exist_ok=True)
        track = album / "01.flac"; track.touch()
        cover = album / "cover.jpg"; cover.write_bytes(b"test-cover")
        token = local_cover.reference(self.tmp.name, str(track))
        r = self.client.get("/api/cover-extern", params={"url": token})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b"test-cover")
        self.assertTrue(r.headers["content-type"].startswith("image/jpeg"))
        with patch.object(self.api.linn,"transport_zustand",return_value="Playing"), \
             patch.object(self.api.linn,"quelle",return_value={}), \
             patch.object(self.api.linn,"track",return_value=("test",{"cover_url":"http://example.test/art"})), \
             patch.object(self.api.linn,"zeit",return_value={}), \
             patch.object(self.api.linn,"details",return_value={}), \
             patch.object(self.api.aufloeser,"bauen",return_value={"cover_extern":token}):
            self.assertEqual(self.api.aktualisieren()["cover_extern"], token)
        cover.unlink()
        self.assertEqual(self.client.get("/api/cover-extern",params={"url":token}).status_code,404)

    def test_untrusted_notify_and_cover_blocked(self):
        self.assertEqual(self.client.post("/notify").status_code,403)
        self.assertEqual(self.client.get("/api/cover-extern",params={"url":"http://127.0.0.1/admin"}).status_code,403)

if __name__ == "__main__": unittest.main()
