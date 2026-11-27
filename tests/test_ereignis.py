"""Tests fuer ereignis (L1c) - ohne Live-Geraete."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

import ereignis  # noqa: E402

NS = 'xmlns:e="urn:schemas-upnp-org:event-1-0"'
TIME = ('<?xml version="1.0"?><e:propertyset %s><e:property><Seconds>117</Seconds></e:property>'
        '<e:property><Duration>204</Duration></e:property>'
        '<e:property><TrackCount>131</TrackCount></e:property></e:propertyset>' % NS)
TIME_NUR_SEK = '<e:propertyset %s><e:property><Seconds>118</Seconds></e:property></e:propertyset>' % NS
INFO = ('<e:propertyset %s><e:property><TrackCount>132</TrackCount></e:property>'
        '<e:property><Uri>http://x/y.flac</Uri></e:property></e:propertyset>' % NS)
TRANSPORT = '<e:propertyset %s><e:property><TransportState>Paused</TransportState></e:property></e:propertyset>' % NS


class Einordnen(unittest.TestCase):
    def test_time_voll(self):
        self.assertEqual(ereignis.einordnen(TIME.encode()),
                         ("zeit", {"position_s": 117, "dauer_s": 204, "trackcount": 131}))

    def test_time_nur_sekunden(self):
        self.assertEqual(ereignis.einordnen(TIME_NUR_SEK), ("zeit", {"position_s": 118}))

    def test_info_und_transport_voll(self):
        self.assertEqual(ereignis.einordnen(INFO), ("voll", None))
        self.assertEqual(ereignis.einordnen(TRANSPORT), ("voll", None))

    def test_unlesbar_drossel(self):
        self.assertEqual(ereignis.einordnen(b""), ("drossel", None))
        self.assertEqual(ereignis.einordnen(b"<kaputt"), ("drossel", None))
        kaputt = TIME_NUR_SEK.replace("118", "abc")
        self.assertEqual(ereignis.einordnen(kaputt), ("drossel", None))

    def test_time_abo_ohne_sekunden_drossel(self):
        self.assertEqual(ereignis.einordnen(INFO, ist_time_abo=True), ("drossel", None))


class ZeitAnwenden(unittest.TestCase):
    D = {"laeuft": True, "titel": "A", "folge": 7,
         "zeit": {"position_s": 10, "dauer_s": 200, "trackcount": 5}}

    def test_position_uebernommen(self):
        neu = ereignis.zeit_anwenden(self.D, {"position_s": 11})
        self.assertEqual(neu["zeit"], {"position_s": 11, "dauer_s": 200, "trackcount": 5})
        self.assertEqual(neu["folge"], 7)
        self.assertEqual(self.D["zeit"]["position_s"], 10)   # Original unberuehrt

    def test_titelwechsel_braucht_volle(self):
        self.assertIsNone(ereignis.zeit_anwenden(self.D, {"position_s": 0, "trackcount": 6}))

    def test_leerlauf_braucht_volle(self):
        self.assertIsNone(ereignis.zeit_anwenden({"laeuft": False}, {"position_s": 1}))
        self.assertIsNone(ereignis.zeit_anwenden({}, {"position_s": 1}))


class Erreichbarkeit(unittest.TestCase):
    def test_grenze(self):
        self.assertFalse(ereignis.nicht_erreichbar_melden(100.0, 110.0))
        self.assertFalse(ereignis.nicht_erreichbar_melden(100.0, 115.0))
        self.assertTrue(ereignis.nicht_erreichbar_melden(100.0, 115.1))
        self.assertTrue(ereignis.nicht_erreichbar_melden(0.0, 1000.0))   # nie Erfolg


class DrosselTest(unittest.TestCase):
    def test_ablauf(self):
        d = ereignis.Drossel(5)
        self.assertEqual(d.pruefen(100), ("jetzt", 0))
        self.assertEqual(d.pruefen(101), ("planen", 4))
        self.assertEqual(d.pruefen(102), ("nichts", 0))
        d.ausgefuehrt(105)
        self.assertEqual(d.pruefen(106), ("planen", 4))
        d.ausgefuehrt(110)
        self.assertEqual(d.pruefen(115), ("jetzt", 0))


if __name__ == "__main__":
    unittest.main()
