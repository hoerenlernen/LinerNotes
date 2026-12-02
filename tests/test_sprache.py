"""Übersetzungen: kein Schlüssel fehlt (App-Catalog, Server-Sprachdateien), Accept-Language greift."""
import glob
import json
import os
import pathlib
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import sprache  # noqa: E402

KATALOG = os.path.join(ROOT, "tvos", "LinerNotes", "Localizable.xcstrings")
SPEC = re.compile(r"%(\d+\$)?(lld|ld|d|@|lf|f|u|llu)")


def regionen():
    pbx = pathlib.Path(ROOT, "tvos", "LinerNotes.xcodeproj", "project.pbxproj").read_text(encoding="utf-8")
    m = re.search(r"knownRegions = \(([^)]*)\)", pbx)
    return [r.strip().strip('"') for r in m.group(1).split(",") if r.strip() and r.strip() != "Base"]


class AppKatalog(unittest.TestCase):
    def test_basissprache_englisch(self):
        k = json.loads(pathlib.Path(KATALOG).read_text(encoding="utf-8"))
        self.assertEqual(k["sourceLanguage"], "en")
        self.assertIn("developmentRegion = en;", pathlib.Path(
            ROOT, "tvos", "LinerNotes.xcodeproj", "project.pbxproj").read_text(encoding="utf-8"))

    def test_jede_sprache_vollstaendig(self):
        k = json.loads(pathlib.Path(KATALOG).read_text(encoding="utf-8"))["strings"]
        sprachen = [r for r in regionen() if r != "en"]
        self.assertIn("de", sprachen)
        fehlt = []
        for key, e in k.items():
            if e.get("extractionState") == "stale" or e.get("shouldTranslate") is False:
                continue
            for code in sprachen:
                su = e.get("localizations", {}).get(code, {}).get("stringUnit", {})
                if su.get("state") != "translated" or not su.get("value"):
                    fehlt.append("%s: %r" % (code, key))
                    continue
                # gleiche Platzhalter (Art und Anzahl), Reihenfolge darf positionell abweichen
                a = sorted(m.group(2) for m in SPEC.finditer(key))
                b = sorted(m.group(2) for m in SPEC.finditer(su["value"]))
                if a != b:
                    fehlt.append("%s: Platzhalter %r -> %r" % (code, key, su["value"]))
        self.assertEqual(fehlt, [])

    def test_keine_deutschen_schluessel_im_code(self):
        """Grobe Kontrolle: Umlaute in Swift-Literalen nur außerhalb von UI-Texten."""
        treffer = []
        for p in glob.glob(os.path.join(ROOT, "tvos", "LinerNotes", "**", "*.swift"), recursive=True):
            for nr, z in enumerate(pathlib.Path(p).read_text(encoding="utf-8").splitlines(), 1):
                s = z.strip()
                if s.startswith("//") or s.startswith("*"):
                    continue
                code = re.sub(r"//.*$", "", z)
                for lit in re.findall(r'(?:Text|Button|Label|localized:)\s*\(?\s*"([^"]*[äöüÄÖÜß][^"]*)"', code):
                    treffer.append("%s:%d %s" % (os.path.basename(p), nr, lit))
        self.assertEqual(treffer, [])


class ServerSprachdateien(unittest.TestCase):
    def setUp(self):
        self.en = json.loads(pathlib.Path(os.path.join(sprache.ORDNER, "en.json")).read_text(encoding="utf-8"))

    def test_alle_rollen_englisch(self):
        rollen = json.loads(pathlib.Path(os.path.join(ROOT, "app", "rollen.json")).read_text(encoding="utf-8"))["rollen"]
        labels = {v[0] for v in rollen.values()}
        self.assertEqual(sorted(labels - set(self.en["rollen"])), [])

    def test_alle_texte_aus_dem_code(self):
        """Jedes sprache.t("…") im Servercode hat einen englischen Eintrag;
        ebenso die Satzanfänge und Köpfe der Ruhe-Tafeln."""
        import ruhe
        fehlt = []
        for p in glob.glob(os.path.join(ROOT, "app", "*.py")):
            for lit in re.findall(r'sprache\.t\("((?:[^"\\]|\\.)*)"', pathlib.Path(p).read_text(encoding="utf-8")):
                if lit not in self.en["texte"]:
                    fehlt.append(lit)
        for g, r in [("musik", "Gitarre"), ("musik", "Gesang"), ("komposition", "Text"),
                     ("komposition", "Arrangement"), ("komposition", "Songwriting"), ("komposition", "Komposition"),
                     ("produktion", "Produktion"), ("produktion", "Remix"), ("produktion", "A&R")]:
            if ruhe.satzanfang(g, r)[0] not in self.en["texte"]:
                fehlt.append(ruhe.satzanfang(g, r)[0])
        fehlt += [k for k in ruhe.KOEPFE.values() if k not in self.en["texte"]]
        import notes
        fehlt += [b for _, b in notes.EIGENE_FELDER if b not in self.en["texte"]]
        import katalog
        fehlt += [b for _, b in katalog.TYPEN if b not in self.en["texte"]]
        self.assertEqual(fehlt, [])

    def test_vorlage_aktuell_und_sprachen_vollstaendig(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "sprachvorlage.py"), "--pruefen"])
        self.assertEqual(r.returncode, 0, "bin/sprachvorlage.py ausführen")
        vorlage = json.loads(pathlib.Path(os.path.join(sprache.ORDNER, "_vorlage.json")).read_text(encoding="utf-8"))
        for p in glob.glob(os.path.join(sprache.ORDNER, "*.json")):
            name = os.path.basename(p)
            if name in ("en.json", "_vorlage.json"):
                continue
            d = json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
            for bereich in ("rollen", "texte"):
                self.assertEqual(sorted(set(vorlage[bereich]) - set(d.get(bereich, {}))), [], name)


class Umschalten(unittest.TestCase):
    def test_accept_language(self):
        self.assertEqual(sprache.aus_header("de-DE,de;q=0.9,en;q=0.8"), "de")
        self.assertEqual(sprache.aus_header("en-US"), "en")
        self.assertEqual(sprache.aus_header("fr-FR,fr;q=0.9"), "en")         # Rückfall Englisch
        self.assertEqual(sprache.aus_header(None), "de")                        # Weboberfläche ohne Header

    def test_uebersetzen(self):
        self.assertEqual(sprache.rolle("Schlagzeug", "en"), "Drums")
        self.assertEqual(sprache.rolle("Komposition · Produktion", "en"), "Composer · Producer")
        self.assertEqual(sprache.rolle("Schlagzeug", "de"), "Schlagzeug")
        self.assertEqual(sprache.rolle("theorbo", "en"), "theorbo")             # wie getaggt
        self.assertEqual(sprache.qualitaet("16 Bit / 44,1 kHz · FLAC · verlustfrei", "en"),
                         "16 bit / 44.1 kHz · FLAC · lossless")
        self.assertEqual(sprache.antwort({"qualitaet": "24 Bit / 96 kHz"}, "de"), {"qualitaet": "24 Bit / 96 kHz"})
        self.assertEqual(sprache.t("Grenze erreicht (65).", "en"), "Limit reached (65).")
        self.assertEqual(sprache.t("Eine Playlist „Sonntag“ gibt es schon.", "en"),
                         "A playlist “Sonntag” already exists.")
        a = sprache.antwort({"grund": "Album nicht gefunden.", "titel": "Album nicht gefunden.",
                             "gruppen": [{"personen": [{"name": "X", "rollen": ["Gesang"]}]}],
                             "eigene": [{"titel": "Über das Album", "text": "Bleibt deutsch."}]}, "en")
        self.assertEqual(a["grund"], "Album not found.")
        self.assertEqual(a["titel"], "Album nicht gefunden.")                   # Daten bleiben
        self.assertEqual(a["gruppen"][0]["personen"][0]["rollen"], ["Vocals"])
        self.assertEqual(a["eigene"][0], {"titel": "About the album", "text": "Bleibt deutsch."})


if __name__ == "__main__":
    unittest.main()
