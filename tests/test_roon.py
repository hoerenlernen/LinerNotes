"""Tests für die Roon-Weiche – ohne Live-Geräte (CLAUDE.md).

Aufruf auf dem Server: python3 -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

import roon as roon_mod          # noqa: E402
import scrobbeln as scrobble_mod  # noqa: E402

ROON = {"index": 17, "typ": "Scd", "name": "Roon"}
PLAYLIST = {"index": 0, "typ": "Playlist", "name": "Radio"}


def zone(**k):
    z = {"zone_id": "z1", "display_name": "Linn Wohnzimmer", "state": "playing",
         "is_next_allowed": True, "is_previous_allowed": True,
         "is_seek_allowed": True, "is_pause_allowed": True,
         "outputs": [{"output_id": "o1", "display_name": "Linn Wohnzimmer"}]}
    z.update(k)
    return z


class FakeApi:
    def __init__(self, ready=True, zonen=None, token="tok-1"):
        self.ready = ready
        self._zones = {z["zone_id"]: z for z in (zonen if zonen is not None else [zone()])}
        self.token = token
        self.core_name = "core"
        self.befehle = []
        self.callbacks = []

    @property
    def zones(self):
        return self._zones

    def register_state_callback(self, cb, event_filter=None, id_filter=None):
        self.callbacks.append(cb)

    def playback_control(self, zid, control):
        self.befehle.append(("control", zid, control))

    def seek(self, zid, sekunden, how):
        self.befehle.append(("seek", zid, sekunden, how))

    def stop(self):
        pass


def steuerung(api, zone_name="", **k):
    tmp = tempfile.mkdtemp()
    s = roon_mod.RoonSteuerung(os.path.join(tmp, "roon_token"), zone_name=zone_name,
                               api_fabrik=lambda *a: api, **k)
    s.api = api
    return s


class Quelle(unittest.TestCase):
    def test_nur_songcast_namens_roon(self):
        self.assertTrue(roon_mod.ist_roon_quelle(ROON))
        self.assertFalse(roon_mod.ist_roon_quelle(PLAYLIST))
        self.assertFalse(roon_mod.ist_roon_quelle({"typ": "Scd", "name": "Mac"}))
        self.assertFalse(roon_mod.ist_roon_quelle(None))


class Weiche(unittest.TestCase):
    def test_zustaendig_nur_bei_roon_und_verbunden(self):
        s = steuerung(FakeApi())
        self.assertTrue(s.zustaendig(ROON))
        self.assertFalse(s.zustaendig(PLAYLIST))

    def test_getrennt_faellt_auf_linn_zurueck(self):
        s = steuerung(FakeApi(ready=False))
        self.assertFalse(s.zustaendig(ROON))
        self.assertEqual(s.steuern("weiter"), (False, "Roon ist nicht verbunden."))

    def test_befehle_werden_abgebildet(self):
        api = FakeApi()
        s = steuerung(api)
        for befehl in ("weiter", "zurueck", "umschalten", "pause", "play", "stop"):
            self.assertEqual(s.steuern(befehl), (True, ""))
        self.assertEqual([b[2] for b in api.befehle],
                         ["next", "previous", "playpause", "pause", "play", "stop"])
        self.assertFalse(s.steuern("lauter")[0])

    def test_springen(self):
        api = FakeApi()
        s = steuerung(api)
        self.assertEqual(s.springen(42.7), (True, ""))
        self.assertEqual(api.befehle[-1], ("seek", "z1", 42, "absolute"))

    def test_springen_gesperrt(self):
        s = steuerung(FakeApi(zonen=[zone(is_seek_allowed=False)]))
        self.assertFalse(s.springen(10)[0])

    def test_faehigkeiten_und_transport(self):
        s = steuerung(FakeApi(zonen=[zone(is_next_allowed=False, state="paused")]))
        f = s.faehigkeiten()
        self.assertFalse(f["kann_weiter"])
        self.assertTrue(f["kann_zurueck"])
        self.assertEqual(s.transport(), "Paused")


class Zonenwahl(unittest.TestCase):
    def test_per_name(self):
        api = FakeApi(zonen=[zone(), zone(zone_id="z2", display_name="Küche",
                                          outputs=[{"display_name": "Küche"}])])
        self.assertEqual(steuerung(api, zone_name="küche")._zone()["zone_id"], "z2")

    def test_ohne_name_einzige_linn_zone(self):
        api = FakeApi(zonen=[zone(), zone(zone_id="z2", display_name="Küche",
                                          outputs=[{"display_name": "Küche"}])])
        self.assertEqual(steuerung(api)._zone()["zone_id"], "z1")

    def test_mehrdeutig_keine_zone(self):
        api = FakeApi(zonen=[zone(), zone(zone_id="z2", display_name="Linn Bad")])
        s = steuerung(api)
        self.assertIsNone(s._zone())
        self.assertFalse(s.zustaendig(ROON))


class Auffrischen(unittest.TestCase):
    def test_leere_zonen_nach_verbinden_neu_geholt(self):
        api = FakeApi(zonen=[zone(display_name="System Output",
                                  outputs=[{"display_name": "System Output"}])])
        api._get_zones = lambda: {"z2": zone(zone_id="z2", display_name="Wohnzimmer",
                                             outputs=[{"display_name": "Wohnzimmer"}])}
        s = steuerung(api, zone_name="Wohnzimmer")
        s._pruefen()
        self.assertTrue(s.zustaendig(ROON))
        self.assertEqual(s._zone()["zone_id"], "z2")


class Rueckmeldung(unittest.TestCase):
    def test_nur_eigene_zone_stoesst_an(self):
        aufrufe = []
        s = steuerung(FakeApi(), bei_aenderung=lambda: aufrufe.append(1))
        s._zone()
        s._zonen_geaendert("zones_changed", ["andere"])
        s._zonen_geaendert("zones_changed", ["z1"])
        self.assertEqual(len(aufrufe), 1)


class Token(unittest.TestCase):
    def test_token_wird_mit_0600_gespeichert(self):
        s = steuerung(FakeApi(token="geheim"))
        s._pruefen()
        self.assertEqual(s._token_lesen(), "geheim")
        self.assertEqual(os.stat(s.token_pfad).st_mode & 0o777, 0o600)


class Lauf(unittest.TestCase):
    def test_start_wiederholt_bis_core_da(self):
        versuche = []

        def fabrik(*a):
            versuche.append(1)
            if len(versuche) == 1:
                raise OSError("Core aus")
            return FakeApi()

        s = roon_mod.RoonSteuerung(os.path.join(tempfile.mkdtemp(), "t"),
                                   api_fabrik=fabrik, pruef_abstand=0.01)
        s._ende.wait = lambda t: time.sleep(0.01) or s._ende.is_set()
        s.starten()
        for _ in range(200):
            if s.verbunden():
                break
            time.sleep(0.01)
        s.stoppen()
        self.assertTrue(s.verbunden())
        self.assertEqual(len(versuche), 2)

    def test_abgeschaltet(self):
        os.environ["LINER_ROON"] = "0"
        try:
            s = roon_mod.aus_umgebung(tempfile.mkdtemp())
            self.assertFalse(s.zustaendig(ROON))
        finally:
            del os.environ["LINER_ROON"]

    def test_standard_aus(self):
        """F1: ohne LINER_ROON bleibt die Anbindung aus (optionales Modul)."""
        alt = os.environ.pop("LINER_ROON", None)
        try:
            s = roon_mod.aus_umgebung(tempfile.mkdtemp())
            self.assertIsInstance(s, roon_mod._Aus)
        finally:
            if alt is not None:
                os.environ["LINER_ROON"] = alt


class Scrobbeln(unittest.TestCase):
    def daten(self, quelle):
        return {"artist": "Stevie Wonder", "titel": "Superstition", "album": "Talking Book",
                "laeuft": True, "quelle": quelle, "zeit": {"position_s": 200, "dauer_s": 245}}

    def test_roon_wird_nicht_gescrobbelt(self):
        s = scrobble_mod.Scrobbler(os.path.join(tempfile.mkdtemp(), "l.db"))
        s.anlegen()
        for _ in range(2):
            s.beobachten(self.daten(ROON))
        self.assertEqual(s.offen(), 0)
        self.assertIsNone(s.aktuell)

    def test_linn_wird_weiter_gescrobbelt(self):
        s = scrobble_mod.Scrobbler(os.path.join(tempfile.mkdtemp(), "l.db"))
        s.anlegen()
        s.beobachten(self.daten(PLAYLIST))
        s.beobachten(self.daten(PLAYLIST))
        self.assertEqual(s.offen(), 1)


if __name__ == "__main__":
    unittest.main()
