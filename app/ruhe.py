# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
ruhe.py – Liner-Notes-Tafeln für den Ruhemodus der App (Stufe H).

Nur Daten, die schon in liner.db liegen; nichts wird nachgeladen:
  mitwirkende  Rolle + Name des laufenden Titels, dazu auf wie vielen Alben
               (Werken) der Bibliothek die Person vorkommt und mit wem
  album        Erscheinungsjahr und Label
  text         ein Satz aus dem Albumtext, mit Herkunft
Fehlt alles, ist die Liste leer – die App zeigt dann nur das Cover.
"""
import collections
import json
import re

import katalog
import mitwirkende
import notes

MAX_PERSONEN = 4
# Instrumente, die im Entwurf als „Am Schlagzeug" stehen; alle übrigen
# Rollen erscheinen so, wie rollen.json sie benennt.
KOEPFE = {
    "Schlagzeug": "Am Schlagzeug", "Klavier": "Am Klavier", "Bass": "Am Bass",
    "Kontrabass": "Am Kontrabass", "E-Bass": "Am E-Bass", "Flügel": "Am Flügel",
    "Orgel": "An der Orgel", "Gitarre": "An der Gitarre", "E-Gitarre": "An der E-Gitarre",
    "Akustikgitarre": "An der Akustikgitarre", "Trompete": "An der Trompete",
    "Posaune": "An der Posaune", "Mundharmonika": "An der Mundharmonika",
    "Geige": "An der Geige", "Violine": "An der Violine", "Cello": "Am Cello",
}
_SATZ = re.compile(r"(?<=[.!?…])[\"“”«»’']?\s+(?=[A-ZÄÖÜ„\"“«])")


def _werkzahl(con, kid):
    """Auf wie vielen Werken (Ausgaben zusammengefasst) die Person mitwirkt
    oder Albumkünstler ist."""
    r = con.execute(
        "SELECT count(DISTINCT coalesce(aw.werk_id, -a.album_id)) FROM ("
        "  SELECT t.album_id FROM mitwirkung m JOIN track t ON t.id = m.track_id WHERE m.kuenstler_id = ?"
        "  UNION SELECT album_id FROM album_kuenstler WHERE kuenstler_id = ? AND rolle = 'album'"
        ") a LEFT JOIN album_werk aw ON aw.album_id = a.album_id", (kid, kid)).fetchone()
    return r[0] or 0


def _partner(con, kid, ohne, n=3):
    """Albumkünstler, mit denen die Person am häufigsten aufgenommen hat
    (ohne den Künstler des laufenden Albums und ohne sie selbst)."""
    zaehler = collections.Counter()
    namen = {}
    for pid, name, werk in con.execute(
            "SELECT DISTINCT ak.kuenstler_id, k.name, coalesce(aw.werk_id, -t.album_id) "
            "FROM mitwirkung m JOIN track t ON t.id = m.track_id "
            "JOIN album_kuenstler ak ON ak.album_id = t.album_id AND ak.rolle = 'album' "
            "JOIN kuenstler k ON k.id = ak.kuenstler_id "
            "LEFT JOIN album_werk aw ON aw.album_id = t.album_id "
            "WHERE m.kuenstler_id = ?", (kid,)):
        if pid == kid or pid in ohne or name.casefold() in ("various artists", "verschiedene"):
            continue
        zaehler[pid] += 1
        namen[pid] = name
    return [namen[p] for p, _ in sorted(zaehler.items(), key=lambda x: (-x[1], namen[x[0]].casefold()))[:n]]


def _aufzaehlen(namen):
    return namen[0] if len(namen) == 1 else ", ".join(namen[:-1]) + " und " + namen[-1]


def _personen(con, track_id, album_id):
    album_kuenstler = {r[0] for r in con.execute(
        "SELECT kuenstler_id FROM album_kuenstler WHERE album_id = ? AND rolle = 'album'", (album_id,))}
    je = collections.OrderedDict()
    for kid, name, rolle, gruppe in con.execute(
            "SELECT m.kuenstler_id, k.name, m.rolle, m.gruppe FROM mitwirkung m "
            "JOIN kuenstler k ON k.id = m.kuenstler_id WHERE m.track_id = ? ORDER BY m.rowid", (track_id,)):
        if kid in album_kuenstler or gruppe not in ("musik", "komposition", "produktion"):
            continue
        je.setdefault(kid, {"id": kid, "name": name, "rollen": [], "gruppe": gruppe})["rollen"].append(rolle)
        if mitwirkende.GRUPPEN_RANG.get(gruppe, 9) < mitwirkende.GRUPPEN_RANG.get(je[kid]["gruppe"], 9):
            je[kid]["gruppe"] = gruppe
    leute = list(je.values())
    for p in leute:
        p["werke"] = _werkzahl(con, p["id"])
    # Musik vor Komposition vor Produktion; innerhalb: wer in der Bibliothek
    # öfter vorkommt, ist die interessantere Tafel.
    leute.sort(key=lambda p: (mitwirkende.GRUPPEN_RANG.get(p["gruppe"], 9), -p["werke"], p["name"].casefold()))
    tafeln = []
    for p in leute[:MAX_PERSONEN]:
        rolle = p["rollen"][0]
        kopf = KOEPFE.get(rolle, rolle) if len(p["rollen"]) == 1 else " · ".join(p["rollen"][:3])
        n = p["werke"]
        if n <= 1:
            text = "In deiner Bibliothek nur auf diesem Album."
        else:
            text = "Auf %d Alben in deiner Bibliothek" % n
            mit = _partner(con, p["id"], album_kuenstler)
            text += (", u. a. mit %s." % _aufzaehlen(mit)) if mit else "."
        tafeln.append({"art": "mitwirkende", "kopf": kopf, "titel": p["name"], "text": text,
                       "kuenstler_id": p["id"], "alben": n})
    return tafeln


def _album(con, album_id):
    a = katalog.album(con, album_id)
    if not a:
        return None
    jahr, ausgabe, label = a.get("jahr"), a.get("ausgabejahr"), (a.get("label") or "").strip()
    if not jahr and not label:
        return None
    teile = []
    if label:
        teile.append("Label: %s" % label)
    if ausgabe and jahr and ausgabe != jahr:
        teile.append("Diese Ausgabe: %s" % ausgabe)
    return {"art": "album", "kopf": "Erschienen" if jahr else "Label",
            "titel": str(jahr) if jahr else label,
            "text": " · ".join(teile) if jahr else ""}


def satz(text, min_len=40, max_len=240):
    """Erster vollständiger Satz passender Länge (kein Bruchstück)."""
    for absatz in (text or "").split("\n"):
        for s in _SATZ.split(absatz.strip()):
            s = s.strip()
            if min_len <= len(s) <= max_len and s[-1] in ".!?…\"“”«»’'" and not s.endswith(("...", "…")):
                return s
    return None


def _text(con, album_id):
    z = con.execute("SELECT album, artist, tags_json FROM album WHERE id = ?", (album_id,)).fetchone()
    if not z:
        return None
    for b in notes.textbloecke(json.loads(z[2] or "{}"), z[0], z[1]):
        if b.get("liste") is not None or b.get("textart") in ("kuenstler", "diskografie"):
            continue
        if b["feld"] not in ("description", "description_de", "description_en", "comment", "listening_notes"):
            continue
        s = satz(b["text"])
        if s:
            herkunft = b["titel"] + (" · %s" % b["quelle"] if b.get("quelle") else "")
            return {"art": "text", "kopf": "Aus dem Albumtext", "titel": "", "text": s,
                    "herkunft": herkunft, "eigene_worte": bool(b.get("eigene_worte"))}
    return None


def tafeln(con, track_id=None, pfad=None):
    """-> {"track_id", "album_id", "tafeln": [...]} oder None (Titel unbekannt)."""
    if track_id is not None:
        r = con.execute("SELECT id, album_id FROM track WHERE id = ?", (track_id,)).fetchone()
    else:
        r = con.execute("SELECT id, album_id FROM track WHERE pfad = ?", (pfad,)).fetchone()
    if not r:
        return None
    tid, aid = r
    aus = _personen(con, tid, aid)
    for t in (_album(con, aid), _text(con, aid)):
        if t:
            aus.append(t)
    return {"track_id": tid, "album_id": aid, "tafeln": aus}
