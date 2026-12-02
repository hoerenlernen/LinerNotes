#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
Eine Sprache für LinerNotes ergänzen – mit EINER Datei für App und Server.

  bin/uebersetzung.py vorlage fr            -> uebersetzung-fr.json
      Alle englischen Texte der Apple-TV-App und des Servers, rechts leer
      (bzw. schon vorhandene Übersetzungen). Diese Datei übersetzen.

  bin/uebersetzung.py einlesen uebersetzung-fr.json
      Trägt die Übersetzung ein: tvos/LinerNotes/Localizable.xcstrings
      (Sprache fr), app/sprachen/fr.json und knownRegions im Xcode-Projekt.
      Leere Werte bleiben weg (dort erscheint Englisch).

  bin/uebersetzung.py stand
      Je Sprache: wie viele Texte übersetzt sind.

Platzhalter wie %@, %lld, %1$@, %s, %d müssen in der Übersetzung erhalten
bleiben (Reihenfolge darf sich mit %1$@ / %2$lld ändern).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KATALOG = os.path.join(ROOT, "tvos", "LinerNotes", "Localizable.xcstrings")
PBX = os.path.join(ROOT, "tvos", "LinerNotes.xcodeproj", "project.pbxproj")
SPRACHEN = os.path.join(ROOT, "app", "sprachen")
SPEC = re.compile(r"%(\d+\$)?(lld|ld|d|@|lf|f|u|llu|s)")


def _json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _schreiben(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def app_texte():
    k = _json(KATALOG)["strings"]
    return {key: e for key, e in k.items()
            if e.get("extractionState") != "stale" and e.get("shouldTranslate") is not False
            and re.search(r"[A-Za-z]{2,}", SPEC.sub("", key))}


def vorlage(code):
    code = code.lower()
    server = _json(os.path.join(SPRACHEN, "_vorlage.json"))
    vorhanden = _json(os.path.join(SPRACHEN, code + ".json")) if os.path.exists(
        os.path.join(SPRACHEN, code + ".json")) else {}
    app = {}
    for key, e in sorted(app_texte().items(), key=lambda x: x[0].casefold()):
        app[key] = e.get("localizations", {}).get(code, {}).get("stringUnit", {}).get("value", "")
    d = {"_anleitung": "Translate every empty value from the English key into your language (%s). "
                       "Keep placeholders such as %%@, %%lld, %%s, %%d. Then open an issue or pull request "
                       "with this file (see README, Translations)." % code,
         "sprache": code,
         "app": app,
         "server": {b: {k: vorhanden.get(b, {}).get(k, "") for k in server[b]} for b in ("rollen", "texte")}}
    ziel = os.path.join(os.getcwd(), "uebersetzung-%s.json" % code)
    _schreiben(ziel, d)
    print(ziel)


def _platzhalter_gleich(a, b):
    return sorted(m.group(2) for m in SPEC.finditer(a)) == sorted(m.group(2) for m in SPEC.finditer(b))


def einlesen(datei):
    d = _json(datei)
    code = d["sprache"].lower()
    if not re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]+)?", code) or code in ("en", "de"):
        sys.exit("Ungültiger oder bereits gepflegter Sprachcode: %s" % code)
    fehler = []
    kat = _json(KATALOG)
    for key, wert in d.get("app", {}).items():
        if not wert or key not in kat["strings"]:
            continue
        if not _platzhalter_gleich(key, wert):
            fehler.append("App: Platzhalter passen nicht: %r -> %r" % (key, wert)); continue
        kat["strings"][key].setdefault("localizations", {})[code] = {
            "stringUnit": {"state": "translated", "value": wert}}
    server = {b: {k: v for k, v in d.get("server", {}).get(b, {}).items() if v} for b in ("rollen", "texte")}
    for k, v in server["texte"].items():
        if not _platzhalter_gleich(k, v):
            fehler.append("Server: Platzhalter passen nicht: %r -> %r" % (k, v))
    if fehler:
        sys.exit("\n".join(fehler))
    _schreiben(KATALOG, kat)
    server["_hinweis"] = "Server texts in %s; keys are English (see en.json, _vorlage.json)." % code
    _schreiben(os.path.join(SPRACHEN, code + ".json"), server)
    pbx = open(PBX, encoding="utf-8").read()
    m = re.search(r"knownRegions = \(([^)]*)\);", pbx)
    if m and not re.search(r"\b%s\b" % re.escape(code), m.group(1)):
        pbx = pbx.replace(m.group(0), m.group(0).replace("Base,", "%s,\n\t\t\t\tBase," % code), 1)
        open(PBX, "w", encoding="utf-8").write(pbx)
    print("Eingetragen: %s (App %d, Server %d Texte)" % (
        code, sum(1 for v in d.get("app", {}).values() if v), len(server["rollen"]) + len(server["texte"])))


def stand():
    k = app_texte()
    sprachen = sorted({c for e in k.values() for c in e.get("localizations", {})} | {"en"})
    srv = _json(os.path.join(SPRACHEN, "_vorlage.json"))
    n_srv = len(srv["rollen"]) + len(srv["texte"])
    for c in sprachen:
        a = len(k) if c == "en" else sum(1 for e in k.values() if e.get("localizations", {}).get(c))
        if c in ("en", "de"):
            s = n_srv
        else:
            p = os.path.join(SPRACHEN, c + ".json")
            sd = _json(p) if os.path.exists(p) else {}
            s = len(sd.get("rollen", {})) + len(sd.get("texte", {}))
        print("%-4s App %d/%d  Server %d/%d" % (c, a, len(k), s, n_srv))


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "vorlage":
        vorlage(sys.argv[2])
    elif len(sys.argv) >= 3 and sys.argv[1] == "einlesen":
        einlesen(sys.argv[2])
    elif len(sys.argv) >= 2 and sys.argv[1] == "stand":
        stand()
    else:
        print(__doc__)
