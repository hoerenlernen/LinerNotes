"""Warteschlange für die Titelliste (warteschlange.py, linn.warteschlange) – ohne Gerät."""
import base64
import html
import json
import pathlib
import sqlite3
import struct
import sys
import unicodedata
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import linn as linn_mod  # noqa: E402
import warteschlange as ws  # noqa: E402

SICHER = set(b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._/()")


def url(rel, wurzel="Musik"):
    roh = ("%s/%s" % (wurzel, rel)).encode("utf-8")
    return "http://192.0.2.10:9790/minimserver/*/" + "".join(
        chr(b) if b in SICHER else "*%02x" % b for b in roh)


def db():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE album (id INTEGER PRIMARY KEY, album TEXT, artist TEXT)")
    con.execute("CREATE TABLE track (id INTEGER PRIMARY KEY, album_id INTEGER, pfad TEXT, titel TEXT, "
                "dauer_s REAL, tags_json TEXT)")
    con.execute("INSERT INTO album VALUES (1, 'Bayou Country', 'Creedence Clearwater Revival')")
    con.execute("INSERT INTO album VALUES (2, 'Die Bestie in Menschengestalt', 'Die Ärzte')")
    con.execute("INSERT INTO track VALUES (10, 1, 'CCR/07. Proud Mary.flac', 'Proud Mary', 187.0, '{}')")
    con.execute("INSERT INTO track VALUES (11, 2, ?, 'Schrei nach Liebe', 255.0, ?)",
                (unicodedata.normalize("NFC", "Ärzte/01. Schrei nach Liebe.flac"),
                 json.dumps({"artist": ["Die Ärzte"]})))
    return con


class AnreichernTest(unittest.TestCase):
    def test_bibliothek_und_fremde_eintraege(self):
        eintraege = [
            {"id": 5, "uri": url("CCR/07. Proud Mary.flac")},
            {"id": 6, "uri": url(unicodedata.normalize("NFD", "Ärzte/01. Schrei nach Liebe.flac"))},
            {"id": 7, "uri": "http://radio.example/stream", "titel": "Live", "artist": "Sender", "album": None},
        ]
        aus = ws.anreichern(db(), eintraege, 6, "/musik", "Musik")
        self.assertEqual([e["id"] for e in aus], [5, 6, 7])
        self.assertEqual((aus[0]["titel"], aus[0]["artist"], aus[0]["album_id"], aus[0]["pfad"]),
                         ("Proud Mary", "Creedence Clearwater Revival", 1, "/musik/CCR/07. Proud Mary.flac"))
        self.assertTrue(aus[1]["laeuft"])
        self.assertEqual(aus[1]["titel"], "Schrei nach Liebe")
        self.assertEqual((aus[2]["titel"], aus[2]["artist"], aus[2]["pfad"]), ("Live", "Sender", None))
        self.assertFalse(aus[0]["laeuft"] or aus[2]["laeuft"])

    def test_leer(self):
        self.assertEqual(ws.anreichern(db(), [], 0, "/musik"), [])


class LinnLesenTest(unittest.TestCase):
    def test_metadaten_aus_readlist(self):
        didl = ('<DIDL-Lite xmlns:dc="x" xmlns:upnp="y"><item><dc:title>Rock &amp; Roll</dc:title>'
                '<upnp:artist>Led Zeppelin</upnp:artist><upnp:album>IV</upnp:album></item></DIDL-Lite>')
        liste = ("<TrackList><Entry><Id>3</Id><Uri>http://x/a.flac</Uri><Metadata>%s</Metadata></Entry>"
                 "</TrackList>" % html.escape(didl))

        class Attrappe(linn_mod.Linn):
            def aufruf(self, dienst, version, aktion, argumente=None, timeout=None):
                if aktion == "IdArray":
                    return {"Array": base64.b64encode(struct.pack(">1I", 3)).decode()}
                if aktion == "ReadList":
                    return {"TrackList": html.escape(liste)}
                return {}

        aus = Attrappe("192.0.2.1", 1, "udn").warteschlange()
        self.assertEqual(aus, [{"id": 3, "uri": "http://x/a.flac", "titel": "Rock & Roll",
                                "artist": "Led Zeppelin", "album": "IV"}])


if __name__ == "__main__":
    unittest.main()
