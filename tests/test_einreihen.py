"""Einreihen: erster Titel sofort, Rest im Hintergrund, Generationszaehler.

Der Linn wird nachgebildet (Playlist mit Ids, Insert nach AfterId).
Keine Live-Geraete.
"""
import base64
import os
import re
import struct
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import einreihen  # noqa: E402


class FalscherLinn:
    def __init__(self, langsam=0.0, fehler_bei=(), tracks_max=1000):
        self.tracks_max = tracks_max
        self.laufend = 0
        self.liste = []          # [(id, uri)]
        self.naechste = 1
        self.protokoll = []
        self.langsam = langsam
        self.fehler_bei = set(fehler_bei)
        self.sperre = threading.Lock()

    def aufruf(self, dienst, version, aktion, argumente=None, timeout=None):
        self.protokoll.append(aktion)
        if aktion == "TracksMax":
            if self.tracks_max is None:
                raise RuntimeError("nicht unterstuetzt")
            return {"Value": str(self.tracks_max)}
        if aktion == "IdArray":
            with self.sperre:
                ids = [i for i, _ in self.liste]
            return {"Token": "1", "Array": base64.b64encode(struct.pack(">%dI" % len(ids), *ids)).decode()}
        if aktion == "Id":
            return {"Value": str(self.laufend)}
        if aktion == "DeleteId":
            with self.sperre:
                self.liste = [(i, u) for i, u in self.liste if i != int(argumente["Value"])]
            return {}
        if aktion == "DeleteAll":
            with self.sperre:
                self.liste = []
            return {}
        if aktion == "Insert":
            time.sleep(self.langsam)
            uri = argumente["Uri"]
            if uri in self.fehler_bei:
                raise RuntimeError("Linn lehnt ab")
            with self.sperre:
                nach = int(argumente["AfterId"])
                pos = 0 if nach == 0 else [i for i, _ in self.liste].index(nach) + 1
                neu = self.naechste
                self.naechste += 1
                self.liste.insert(pos, (neu, uri))
            return {"NewId": str(neu)}
        return {}

    def steuern(self, aktion, argumente=None):
        self.protokoll.append(aktion)
        return True, None

    def uris(self):
        return [u for _, u in self.liste]

    def schreibend(self):
        return [a for a in self.protokoll if a not in ("TracksMax", "IdArray")]


def album(name, n):
    return [{"res_url": "http://x/%s/%02d" % (name, i), "titel": "%s %d" % (name, i)}
            for i in range(1, n + 1)]


class Einreihen(unittest.TestCase):
    def test_erster_titel_sofort_rest_im_hintergrund(self):
        linn, gefangen, meldungen = FalscherLinn(), [], []
        e = einreihen.Einreiher(linn, melden=lambda t, a: meldungen.append((t, a)),
                                faden=gefangen.append)
        r = e.starten(album("A", 16), ersetzen=True)
        self.assertEqual((r["ok"], r["eingereiht"], r["anzahl"], r["nachschub"]), (True, 1, 16, 15))
        self.assertEqual(linn.schreibend(), ["DeleteAll", "Insert", "SeekIndex", "Play"])
        self.assertEqual(linn.uris(), ["http://x/A/01"])
        gefangen[0]()                                  # Nachschub laufen lassen
        self.assertEqual(linn.uris(), [a["res_url"] for a in album("A", 16)])
        self.assertEqual(meldungen, [("16 Titel eingereiht", "ok")])

    def test_antwort_passt_zur_tvos_befehlsantwort(self):
        """Befehlsantwort in tvos/LinerNotes/Modelle.swift: ok Bool, grund/hinweis
        String, gesetzt Bool, anzahl Int. Ein falscher Typ laesst die App die
        ganze Antwort verwerfen ("Keine Antwort vom Server")."""
        swift = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                  "tvos", "LinerNotes", "Modelle.swift"), encoding="utf-8").read()
        block = swift[swift.index("struct Befehlsantwort"):]
        block = block[:block.index("enum CodingKeys")]
        typen = dict(re.findall(r"var (\w+): (\w+)\?", block))
        pruefen = {"Bool": lambda v: isinstance(v, bool), "Int": lambda v: isinstance(v, int) and not isinstance(v, bool),
                   "String": lambda v: isinstance(v, str)}
        linn = FalscherLinn(fehler_bei={"http://x/K/01", "http://x/K/02"})
        for r in [einreihen.Einreiher(FalscherLinn(), faden=lambda f: None).starten(album("H", 3), hinweis="3 von 4"),
                  einreihen.Einreiher(linn, faden=lambda f: None).starten(album("K", 2)),
                  einreihen.Einreiher(linn).starten([])]:
            for feld, wert in r.items():
                if feld in typen and wert is not None and typen[feld] in pruefen:
                    self.assertTrue(pruefen[typen[feld]](wert), "%s=%r passt nicht zu %s" % (feld, wert, typen[feld]))

    def test_neues_album_bricht_alten_nachschub_ab(self):
        linn, gefangen = FalscherLinn(), []
        e = einreihen.Einreiher(linn, faden=gefangen.append)
        e.starten(album("A", 10))
        e.starten(album("B", 5))
        gefangen[0]()                                  # alter Nachschub: veraltet
        gefangen[1]()
        self.assertEqual(linn.uris(), [a["res_url"] for a in album("B", 5)])

    def test_echte_faeden_mischen_nie_zwei_alben(self):
        linn = FalscherLinn(langsam=0.003)
        e = einreihen.Einreiher(linn)
        e.starten(album("A", 40))
        time.sleep(0.02)                               # A ist mitten im Nachschub
        e.starten(album("B", 12))
        e.letzter_faden.join(5)
        time.sleep(0.05)                               # A merkt den Abbruch
        self.assertEqual(linn.uris(), [a["res_url"] for a in album("B", 12)])

    def test_fehler_im_nachschub_als_meldung(self):
        a = album("C", 16)
        linn = FalscherLinn(fehler_bei={a[i]["res_url"] for i in (3, 7, 9, 14)})
        meldungen, gefangen = [], []
        e = einreihen.Einreiher(linn, melden=lambda t, k: meldungen.append((t, k)),
                                faden=gefangen.append)
        e.starten(a)
        gefangen[0]()
        self.assertEqual(len(linn.uris()), 12)
        self.assertEqual(meldungen, [("12 von 16 Titeln eingereiht", "fehler")])

    def test_erster_titel_kaputt_naechster_startet(self):
        a = album("D", 4)
        linn, gefangen = FalscherLinn(fehler_bei={a[0]["res_url"]}), []
        e = einreihen.Einreiher(linn, faden=gefangen.append)
        r = e.starten(a)
        self.assertEqual((r["ok"], r["fehler"]), (True, 1))
        self.assertEqual(linn.uris(), [a[1]["res_url"]])

    def test_nichts_einreihbar(self):
        a = album("E", 2)
        linn = FalscherLinn(fehler_bei={x["res_url"] for x in a})
        r = einreihen.Einreiher(linn, faden=lambda f: f()).starten(a)
        self.assertFalse(r["ok"])
        self.assertNotIn("Play", linn.protokoll)
        self.assertFalse(einreihen.Einreiher(linn).starten([])["ok"])

    def test_hinweis_teilweise_abspielbar(self):
        meldungen = []
        e = einreihen.Einreiher(FalscherLinn(), melden=lambda t, k: meldungen.append((t, k)),
                                faden=lambda f: f())
        e.starten(album("F", 3), hinweis="3 von 4 abspielbar")
        self.assertEqual(meldungen, [("3 Titel eingereiht (3 von 4 abspielbar)", "hinweis")])

    def test_anhaengen_ohne_leeren_und_ohne_start(self):
        linn = FalscherLinn()
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("G", 1), ersetzen=False)
        self.assertEqual(linn.schreibend(), ["Insert"])


    def test_anhaengen_hinter_die_letzte_id(self):
        linn = FalscherLinn()
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("A", 3))
        e.starten(album("B", 2), ersetzen=False)
        self.assertEqual(linn.uris(), [a["res_url"] for a in album("A", 3) + album("B", 2)])

    def test_kappung_beim_ersetzen(self):
        meldungen = []
        linn = FalscherLinn(tracks_max=5)
        e = einreihen.Einreiher(linn, melden=lambda t, k: meldungen.append((t, k)), faden=lambda f: f())
        r = e.starten(album("A", 8), hinweis="8 von 9 abspielbar")
        self.assertEqual((r["anzahl"], r["angefragt"]), (5, 8))
        self.assertEqual(len(linn.uris()), 5)
        self.assertEqual(meldungen, [("5 Titel eingereiht (8 von 9 abspielbar; 5 von 8 Titeln (Linn-Grenze))", "hinweis")])

    def test_kappung_beim_anhaengen_und_volle_liste(self):
        linn = FalscherLinn(tracks_max=6)
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("A", 4))
        r = e.starten(album("B", 5), ersetzen=False)
        self.assertEqual(r["anzahl"], 2)
        self.assertEqual(len(linn.uris()), 6)
        r = e.starten(album("C", 1), ersetzen=False)
        self.assertFalse(r["ok"])
        self.assertIn("voll", r["grund"])

    def test_tracksmax_einmal_gelesen_und_ohne_angabe_keine_kappung(self):
        linn = FalscherLinn()
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("A", 2))
        e.starten(album("B", 2))
        self.assertEqual(linn.protokoll.count("TracksMax"), 1)
        linn2 = FalscherLinn(tracks_max=None)
        r = einreihen.Einreiher(linn2, faden=lambda f: f()).starten(album("C", 30))
        self.assertEqual(r["anzahl"], 30)


    def test_als_naechstes_hinter_den_laufenden_titel(self):
        linn = FalscherLinn()
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("A", 4))
        linn.laufend = linn.liste[1][0]                # A 02 laeuft
        e.starten(album("B", 2), ersetzen=False, als_naechstes=True)
        self.assertEqual([u.rsplit("/", 2)[-2] + u[-2:] for u in linn.uris()],
                         ["A01", "A02", "B01", "B02", "A03", "A04"])
        self.assertEqual(linn.protokoll.count("DeleteAll"), 1)

    def test_rest_ersetzen_mix_ab_hier(self):
        linn = FalscherLinn()
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("A", 5))
        linn.laufend = linn.liste[1][0]                # A 02 laeuft
        e.starten(album("M", 3), ersetzen=False, als_naechstes=True, rest_ersetzen=True)
        self.assertEqual([u.rsplit("/", 2)[-2] + u[-2:] for u in linn.uris()],
                         ["A01", "A02", "M01", "M02", "M03"])
        self.assertEqual(linn.protokoll.count("DeleteAll"), 1)      # nur vom ersten Album
        self.assertNotIn("Play", linn.protokoll[-6:])                # laufender Titel bleibt

    def test_rest_ersetzen_ohne_laufenden_titel_loescht_nichts(self):
        linn = FalscherLinn()
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("A", 2))
        linn.laufend = 0
        e.starten(album("M", 1), ersetzen=False, als_naechstes=True, rest_ersetzen=True)
        self.assertEqual(len(linn.uris()), 3)
        self.assertNotIn("DeleteId", linn.protokoll)

    def test_als_naechstes_ohne_laufenden_titel_vorn(self):
        linn = FalscherLinn()
        e = einreihen.Einreiher(linn, faden=lambda f: f())
        e.starten(album("A", 2))
        linn.laufend = 0
        e.starten(album("B", 1), ersetzen=False, als_naechstes=True)
        self.assertEqual(linn.uris()[0], "http://x/B/01")


if __name__ == "__main__":
    unittest.main()
