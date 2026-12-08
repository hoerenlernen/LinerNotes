"""Mix ab hier (mix.py) – externes Programm als Attrappe, liner.db im Speicher."""
import json
import pathlib
import sqlite3
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import mix as mix_mod  # noqa: E402

WURZEL = "/musik"


def db():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE track (id INTEGER PRIMARY KEY, album_id INTEGER, pfad TEXT UNIQUE, "
                "disc INTEGER, nr INTEGER, titel TEXT, tags_json TEXT)")
    con.executemany("INSERT INTO track(album_id, pfad, disc, nr, titel, tags_json) VALUES (?,?,?,?,?,?)", [
        (1, "CCR/06. Fortunate Son.flac", 1, 6, "Fortunate Son", json.dumps({"artist": ["Creedence Clearwater Revival"]})),
        (2, "Cream/01. Sunshine.flac", 1, 1, "Sunshine of Your Love", "{}"),
        (3, "CSNY/02. Ohio.flac", 1, 2, "Ohio", None),
        (4, "Sampler/03. Ohne Nr.flac", 1, None, "Ohne Nr", "{}"),
    ])
    return con


class MixTest(unittest.TestCase):
    def mix(self, ausgabe=None, fehler=None):
        self.aufrufe = []

        def ausfuehren(argumente):
            self.aufrufe.append(argumente)
            if fehler:
                raise fehler
            return ausgabe

        return mix_mod.Mix("/bin/mein-mix --schnell", WURZEL, ausfuehren=ausfuehren)

    def test_aus_ohne_befehl(self):
        m = mix_mod.Mix("", WURZEL)
        self.assertFalse(m.an)
        with self.assertRaises(mix_mod.Fehler):
            m.pfade("A", "B")

    def test_aufruf_und_pfade(self):
        m = self.mix(json.dumps({"songs": [{"path": "/musik/Cream/01. Sunshine.flac"},
                                           {"path": "CSNY/02. Ohio.flac"},
                                           {"path": "/woanders/x.flac"},
                                           {"path": "/musik/Cream/01. Sunshine.flac"}]}))
        self.assertEqual(m.pfade("CCR", "Fortunate Son"), ["Cream/01. Sunshine.flac", "CSNY/02. Ohio.flac"])
        self.assertEqual(self.aufrufe, [["/bin/mein-mix", "--schnell", "CCR - Fortunate Son"]])

    def test_liste_von_pfaden(self):
        m = self.mix(json.dumps(["/musik/CSNY/02. Ohio.flac"]))
        self.assertEqual(m.pfade(None, "Ohio"), ["CSNY/02. Ohio.flac"])
        self.assertEqual(self.aufrufe[0][-1], "Ohio")

    def test_wurzel_nicht_als_praefix_eines_anderen_ordners(self):
        m = self.mix(json.dumps(["/musik2/a.flac"]))
        self.assertEqual(m.pfade("A", "B"), [])

    def test_kein_json(self):
        with self.assertRaises(mix_mod.Fehler):
            self.mix("Vorschlag: 30 Songs").pfade("A", "B")

    def test_zeitueberschreitung(self):
        m = self.mix(fehler=subprocess.TimeoutExpired("x", 1))
        with self.assertRaises(mix_mod.Fehler) as f:
            m.pfade("A", "B")
        self.assertIn("zu lange", f.exception.grund)

    def test_titel_ohne_start_und_unbekannte(self):
        con = db()
        titel = mix_mod.Mix.titel(con, ["CCR/06. Fortunate Son.flac", "CSNY/02. Ohio.flac", "fehlt.flac",
                                        "Sampler/03. Ohne Nr.flac", "Cream/01. Sunshine.flac"],
                                  ohne="CCR/06. Fortunate Son.flac")
        self.assertEqual(titel, [(3, 1, 2), (2, 1, 1)])

    def test_anfrage_nimmt_titelkuenstler(self):
        con = db()
        self.assertEqual(mix_mod.Mix.anfrage(con, "CCR/06. Fortunate Son.flac", "Various Artists", "x"),
                         ("Creedence Clearwater Revival", "Fortunate Son"))
        self.assertEqual(mix_mod.Mix.anfrage(con, "CSNY/02. Ohio.flac", "CSNY", None), ("CSNY", "Ohio"))
        self.assertEqual(mix_mod.Mix.anfrage(con, "fehlt.flac", "A", "B"), ("A", "B"))


class ProzessTest(unittest.TestCase):
    def test_echter_prozess_exitcode_nicht_gefunden(self):
        m = mix_mod.Mix("%s -c 'import sys; sys.exit(3)'" % sys.executable, WURZEL)
        with self.assertRaises(mix_mod.Fehler) as f:
            m.pfade("A", "B")
        self.assertIn("keinen Mix", f.exception.grund)

    def test_echter_prozess_json(self):
        m = mix_mod.Mix("%s -c 'import json,sys; print(json.dumps([\"/musik/\" + sys.argv[1]]))'"
                        % sys.executable, WURZEL)
        self.assertEqual(m.pfade("A", "B"), ["A - B"])


if __name__ == "__main__":
    unittest.main()
