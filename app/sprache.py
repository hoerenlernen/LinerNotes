# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
sprache.py – Texte, die der Server an die App liefert, in der Sprache der App.

Quelle ist Deutsch (so stehen die Texte im Code). Die App schickt ihre
Sprache als Accept-Language; unbekannte Sprachen bekommen Englisch.

  app/sprachen/en.json   Deutsch -> Englisch ("rollen", "texte")
  app/sprachen/<xx>.json Englisch -> Sprache xx (gleiche Gliederung),
                         Vorlage: app/sprachen/_vorlage.json

Übersetzt werden Rollennamen, Fehlermeldungen (grund/hinweis), Überschriften
der Albumtext-Blöcke und die Ruhe-Tafeln. Albumtexte, Titel und Namen nie.
Fehlt ein Eintrag, bleibt der englische (bzw. deutsche) Text stehen.
"""
import contextvars
import json
import os
import re

ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sprachen")
_aktuell = contextvars.ContextVar("liner_sprache", default="de")
_cache = {}


def _laden(code):
    if code not in _cache:
        p = os.path.join(ORDNER, "%s.json" % code)
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        _cache[code] = {"rollen": d.get("rollen", {}), "texte": d.get("texte", {})}
    return _cache[code]


def verfuegbar():
    """Sprachcodes mit eigener Datei, dazu Deutsch (Quelle)."""
    codes = {"de"}
    try:
        for n in os.listdir(ORDNER):
            if n.endswith(".json") and not n.startswith("_"):
                codes.add(n[:-5])
    except OSError:
        pass
    return codes


def aus_header(wert):
    """Accept-Language -> unterstützter Code; ohne Treffer Englisch.
    Fehlt der Header ganz, bleibt es bei Deutsch (Weboberfläche)."""
    if not wert:
        return "de"
    da = verfuegbar()
    for teil in wert.split(","):
        code = teil.split(";")[0].strip().lower().split("-")[0]
        if code in da:
            return code
    return "en"


def setzen(code):
    return _aktuell.set(code)


def aktuell():
    return _aktuell.get()


def _uebersetzen(bereich, text, code):
    if code == "de" or not isinstance(text, str) or not text:
        return text
    en = _laden("en")[bereich].get(text)
    if en is None:
        en = _vorlage(_laden("en")[bereich], text)
    if en is None:
        return text
    if code == "en":
        return en
    ziel = _laden(code)[bereich]
    return ziel.get(en) or _vorlage(ziel, en) or en


_RX = {}


def _vorlage(tabelle, text):
    """Einträge mit %s/%d als Muster: „Grenze erreicht (%s).“ trifft
    „Grenze erreicht (65).“; die Werte werden übernommen."""
    for k, v in tabelle.items():
        if "%" not in k:
            continue
        rx = _RX.get(k)
        if rx is None:
            rx = _RX[k] = re.compile("^" + re.sub(r"%[sd]", "(.+?)", re.escape(k).replace("\\%", "%")) + "$")
        m = rx.match(text)
        if m:
            try:
                return v % tuple(int(g) if "%d" in k and g.isdigit() else g for g in m.groups())
            except (TypeError, ValueError):
                return None
    return None


def t(text, code=None):
    """Text (Deutsch im Code) in der aktuellen Sprache."""
    return _uebersetzen("texte", text, code or aktuell())


def rolle(text, code=None):
    """Rollenname; zusammengesetzte („Komposition · Produktion“) je Teil."""
    code = code or aktuell()
    if isinstance(text, str) and " · " in text:
        return " · ".join(_uebersetzen("rollen", x, code) for x in text.split(" · "))
    return _uebersetzen("rollen", text, code)


SCHLUESSEL_ROLLE = ("rolle", "kopf_rolle")
SCHLUESSEL_TEXT = ("grund", "hinweis")


def qualitaet(text, code=None):
    """„16 Bit / 44,1 kHz · FLAC · verlustfrei“ in der Zielsprache (Englisch:
    „16 bit / 44.1 kHz · FLAC · lossless“). Codec bleibt."""
    code = code or aktuell()
    if code == "de" or not text:
        return text
    teile = []
    for teil in text.split(" · "):
        if teil.endswith(" kHz") and " Bit / " in teil:
            bits, khz = teil[:-4].split(" Bit / ")
            if code == "en":
                khz = khz.replace(",", ".")
            teil = "%s %s / %s kHz" % (bits, t("Bit", code), khz)
        else:
            teil = t(teil, code)
        teile.append(teil)
    return " · ".join(teile)


def antwort(obj, code=None):
    """Übersetzt eine JSON-Antwort an den bekannten Stellen: rolle/rollen,
    grund/hinweis, Überschriften der Textblöcke (eigene[].titel)."""
    code = code or aktuell()
    if code == "de":
        return obj
    return _gehen(obj, code)


def _gehen(o, code):
    if isinstance(o, list):
        return [_gehen(x, code) for x in o]
    if not isinstance(o, dict):
        return o
    aus = {}
    for k, v in o.items():
        if k in SCHLUESSEL_ROLLE and isinstance(v, str):
            aus[k] = rolle(v, code)
        elif k == "rollen" and isinstance(v, list):
            aus[k] = [rolle(x, code) if isinstance(x, str) else _gehen(x, code) for x in v]
        elif k in SCHLUESSEL_TEXT and isinstance(v, str):
            aus[k] = t(v, code)
        elif k == "qualitaet" and isinstance(v, str):
            aus[k] = qualitaet(v, code)
        elif k == "eigene" and isinstance(v, list):
            aus[k] = [dict(_gehen(b, code), titel=t(b.get("titel"), code)) if isinstance(b, dict) else b for b in v]
        else:
            aus[k] = _gehen(v, code)
    return aus
