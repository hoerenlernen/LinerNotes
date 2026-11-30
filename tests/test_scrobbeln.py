"""Scrobbeln an mehrere Ziele (scrobbeln.py) – ohne Netz, ohne Live-Dienste."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import scrobbeln  # noqa: E402

MBID = "12345678-1234-1234-1234-123456789abc"


class Ziel:
    """Ersatzziel: merkt sich Stapel, kann ausfallen."""

    def __init__(self, name, bereit=True, kaputt=False):
        self.name, self._bereit, self.kaputt = name, bereit, kaputt
        self.stapel, self.gesendet, self.jetzt_gemeldet = 50, [], []

    @property
    def bereit(self):
        return self._bereit

    def jetzt(self, j):
        self.jetzt_gemeldet.append(j["titel"])

    def senden(self, eintraege):
        if self.kaputt:
            raise OSError("Netz weg")
        self.gesendet.extend(e["titel"] for e in eintraege)
        return len(eintraege), 0, []


def eintrag(titel, zeit=1000, **mehr):
    e = {"artist": "Boz Scaggs", "titel": titel, "album": "Out Of The Blues", "dauer_s": 200,
         "zeitstempel": zeit}
    e.update(mehr)
    return e


class Versand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "liner.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_jedes_ziel_eigener_stand(self):
        lf, lb = Ziel("lastfm"), Ziel("listenbrainz", kaputt=True)
        s = scrobbeln.Scrobbler(self.db, ziele=[lf, lb])
        s._einreihen(eintrag("Rock and Stick", 1000))
        s._einreihen(eintrag("Rock and Stick", 1000))              # doppelt: nur einmal
        s._einreihen(eintrag("Radiator 110", 1300))
        a, i, offen = s.abschicken()
        self.assertEqual(lf.gesendet, ["Rock and Stick", "Radiator 110"])
        self.assertEqual((a, offen, s.offen("lastfm"), s.offen("listenbrainz")), (2, 2, 0, 2))
        st = {z["ziel"]: z for z in s.status()}
        self.assertEqual(st["listenbrainz"]["fehler"], "Netz weg")
        lb.kaputt = False                                            # Dienst wieder da
        s.abschicken()
        self.assertEqual(lb.gesendet, ["Rock and Stick", "Radiator 110"])
        self.assertEqual(lf.gesendet, ["Rock and Stick", "Radiator 110"])   # nicht erneut
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT sum(gesendet) FROM scrobble").fetchone()[0], 2)

    def test_ohne_zugang_wird_gesammelt_und_spaeter_gesendet(self):
        lb = Ziel("listenbrainz", bereit=False)
        s = scrobbeln.Scrobbler(self.db, ziele=[lb])
        s._einreihen(eintrag("A"))
        s.abschicken()
        self.assertEqual((lb.gesendet, s.offen("listenbrainz")), ([], 1))
        lb._bereit = True
        s.abschicken()
        self.assertEqual(lb.gesendet, ["A"])

    def test_nur_bestimmte_ziele(self):
        lf, lb = Ziel("lastfm"), Ziel("listenbrainz")
        s = scrobbeln.Scrobbler(self.db, ziele=[lf, lb])
        s._einreihen(eintrag("Nachtrag"), ziele=("lastfm",))
        s.abschicken()
        self.assertEqual((lf.gesendet, lb.gesendet), (["Nachtrag"], []))

    def test_uebergang_offene_lastfm_eintraege_bleiben(self):
        con = sqlite3.connect(self.db)
        con.executescript(scrobbeln.SCHEMA.split("CREATE TABLE IF NOT EXISTS scrobble_versand")[0])
        con.execute("INSERT INTO scrobble(artist, titel, zeitstempel, gesendet) VALUES ('A','alt',1,1)")
        con.execute("INSERT INTO scrobble(artist, titel, zeitstempel, gesendet) VALUES ('A','offen',2,0)")
        con.commit()
        con.close()
        lf, lb = Ziel("lastfm"), Ziel("listenbrainz")
        s = scrobbeln.Scrobbler(self.db, ziele=[lf, lb])
        s.abschicken()
        self.assertEqual((lf.gesendet, lb.gesendet), (["offen"], []))   # Vergangenheit per Import

    def test_jetzt_laeuft_an_alle_bereiten(self):
        lf, lb = Ziel("lastfm"), Ziel("listenbrainz", bereit=False)
        s = scrobbeln.Scrobbler(self.db, ziele=[lf, lb])
        s.jetzt_offen = {"artist": "A", "titel": "Jetzt"}
        s.abschicken()
        self.assertEqual((lf.jetzt_gemeldet, lb.jetzt_gemeldet), (["Jetzt"], []))

    def test_mbids_aus_der_datei_landen_in_der_warteschlange(self):
        lb = Ziel("listenbrainz")
        s = scrobbeln.Scrobbler(self.db, ziele=[lb])
        d = {"artist": "A", "titel": "T", "album": "B", "laeuft": True,
             "zeit": {"position_s": 0, "dauer_s": 100},
             "mbids": {"recording": MBID, "release": "", "artists": [MBID]}}
        s.beobachten(d)
        s.beobachten(dict(d, zeit={"position_s": 60, "dauer_s": 100}))
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT mbid, artist_mbids FROM scrobble").fetchone(), (MBID, MBID))


class Umgebung(unittest.TestCase):
    def test_ziele(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LINER_SCROBBELN_AN", None)
            self.assertEqual([z.name for z in scrobbeln.ziele_aus_umgebung()], ["lastfm"])
        with patch.dict(os.environ, {"LINER_SCROBBELN_AN": ""}):
            self.assertEqual(scrobbeln.ziele_aus_umgebung(), [])
        with patch.dict(os.environ, {"LINER_SCROBBELN_AN": "ListenBrainz, lastfm, quatsch",
                                     "LISTENBRAINZ_TOKEN": "t"}):
            z = scrobbeln.ziele_aus_umgebung()
            self.assertEqual([x.name for x in z], ["listenbrainz", "lastfm"])
            self.assertTrue(z[0].bereit)


class ListenBrainz(unittest.TestCase):
    def test_listen_nur_gueltige_mbids(self):
        l = scrobbeln.lb_listen(eintrag("T", 5, mbid=MBID.upper(), release_mbid="kaputt",
                                        artist_mbids="%s,nix" % MBID, tracknummer=3))
        info = l["track_metadata"]["additional_info"]
        self.assertEqual(l["listened_at"], 5)
        self.assertEqual(info["recording_mbid"], MBID)
        self.assertNotIn("release_mbid", info)
        self.assertEqual((info["artist_mbids"], info["duration_ms"], info["tracknumber"]), ([MBID], 200000, 3))
        self.assertNotIn("listened_at", scrobbeln.lb_listen(eintrag("T"), mit_zeit=False))

    def test_ungueltiger_stapel_wird_einzeln_gesendet(self):
        gesendet = []

        def senden(token, art, listens, basis=None, timeout=25):
            if any(l["track_metadata"]["track_name"] == "kaputt" for l in listens):
                raise scrobbeln.LBFehler(400, "invalid")
            gesendet.append((art, len(listens)))
            return {"status": "ok"}
        z = scrobbeln.ListenbrainzZiel(token="t")
        with patch.object(scrobbeln, "lb_senden", senden):
            a, i, g = z.senden([eintrag("a"), eintrag("kaputt"), eintrag("b")])
        self.assertEqual((a, i, len(g)), (2, 1, 1))
        self.assertEqual(gesendet, [("single", 1), ("single", 1)])

    def test_anfrage_form(self):
        gesehen = {}

        class Antwort:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"status": "ok"}'

        def urlopen(req, timeout=None):
            gesehen["url"], gesehen["kopf"] = req.full_url, dict(req.header_items())
            gesehen["daten"] = json.loads(req.data)
            return Antwort()
        with patch.object(scrobbeln.urllib.request, "urlopen", urlopen):
            scrobbeln.lb_senden("geheim", "single", [scrobbeln.lb_listen(eintrag("T"))], "https://lb.test")
        self.assertEqual(gesehen["url"], "https://lb.test/1/submit-listens")
        self.assertEqual(gesehen["kopf"]["Authorization"], "Token geheim")
        self.assertEqual(gesehen["daten"]["listen_type"], "single")


if __name__ == "__main__":
    unittest.main()
