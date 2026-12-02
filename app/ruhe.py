# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
ruhe.py – Liner-Notes-Tafeln für den Ruhemodus der App (Stufe H).

Nur Daten, die schon in liner.db liegen; nichts wird nachgeladen:
  mitwirkende  Rolle + Name des laufenden Titels, dazu auf wie vielen Alben
               (Werken) der Bibliothek die Person in derselben Rolle vorkommt
               und mit/für wen; Satz je Rolle („Spielte auf …“, „Produzierte …“)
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
import sprache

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


GESANG = {"Gesang", "Leadgesang", "Begleitgesang", "Chor", "Sopran", "Alt", "Tenor", "Bariton", "Bass (Gesang)"}
ARRANGEMENT = {"Arrangement", "Bläserarrangement", "Gesangsarrangement", "Streicherarrangement", "Orchestrierung"}
PRODUKTION = {"Produktion", "Koproduktion", "Zusätzliche Produktion", "Ausführende Produktion"}


def satzanfang(gruppe, rolle):
    """-> (Satz mit %d für die Albenzahl, Präposition für die Partner).

    Spielende „spielten auf“ Alben „mit“ anderen. Bei Komposition, Text,
    Arrangement und Produktion heißt es „u. a. von“: gemeint sind Alben
    dieser Künstler, auf denen die Person so vorkommt (auch Coverversionen),
    nicht, dass sie für sie geschrieben hätte."""
    if gruppe == "musik":
        return ("Sang auf %d Alben in deiner Bibliothek" if rolle in GESANG
                else "Spielte auf %d Alben in deiner Bibliothek"), "mit"
    if gruppe == "komposition":
        if rolle == "Text":
            return "Schrieb Texte für %d Alben in deiner Bibliothek", "u. a. von"
        if rolle in ARRANGEMENT:
            return "Arrangierte auf %d Alben in deiner Bibliothek", "u. a. von"
        if rolle in ("Songwriting", "Text und Musik"):
            return "Schrieb Songs für %d Alben in deiner Bibliothek", "u. a. von"
        return "Komponierte Titel auf %d Alben in deiner Bibliothek", "u. a. von"
    if rolle in PRODUKTION:
        return "Produzierte %d Alben in deiner Bibliothek", "u. a. von"
    if rolle == "Remix":
        return "Remixe auf %d Alben in deiner Bibliothek", "u. a. von"
    return "%s auf %d Alben in deiner Bibliothek", "u. a. von"


def _alben_in_gruppe(con, kid, gruppe):
    """album_ids, auf denen die Person in dieser Gruppe mitwirkt (bei Musik
    auch als Albumkünstler)."""
    sql = ("SELECT DISTINCT t.album_id FROM mitwirkung m JOIN track t ON t.id = m.track_id "
           "WHERE m.kuenstler_id = ? AND m.gruppe = ?")
    args = [kid, gruppe]
    if gruppe == "musik":
        sql += " UNION SELECT album_id FROM album_kuenstler WHERE kuenstler_id = ? AND rolle = 'album'"
        args.append(kid)
    return [r[0] for r in con.execute(sql, args)]


def _werkzahl(con, alben):
    """Anzahl Werke (Ausgaben eines Albums zählen einmal)."""
    werke = set()
    for aid in alben:
        r = con.execute("SELECT werk_id FROM album_werk WHERE album_id = ?", (aid,)).fetchone()
        werke.add(r[0] if r else -aid)
    return len(werke)


def _partner(con, kid, alben, ohne, n=3):
    """Albumkünstler dieser Alben nach Zahl der Werke (ohne den Künstler des
    laufenden Albums, ohne die Person selbst und ohne Sampler)."""
    werke = collections.defaultdict(set)
    namen = {}
    for aid in alben:
        w = con.execute("SELECT werk_id FROM album_werk WHERE album_id = ?", (aid,)).fetchone()
        for pid, name in con.execute(
                "SELECT ak.kuenstler_id, k.name FROM album_kuenstler ak JOIN kuenstler k ON k.id = ak.kuenstler_id "
                "WHERE ak.album_id = ? AND ak.rolle = 'album'", (aid,)):
            if pid == kid or pid in ohne or name.casefold() in ("various artists", "verschiedene"):
                continue
            werke[pid].add(w[0] if w else -aid)
            namen[pid] = name
    return [namen[p] for p in sorted(werke, key=lambda p: (-len(werke[p]), namen[p].casefold()))[:n]]


def _aufzaehlen(namen):
    return namen[0] if len(namen) == 1 else ", ".join(namen[:-1]) + sprache.t(" und ") + namen[-1]


def _personen(con, track_id, album_id):
    album_kuenstler = {r[0] for r in con.execute(
        "SELECT kuenstler_id FROM album_kuenstler WHERE album_id = ? AND rolle = 'album'", (album_id,))}
    je = collections.OrderedDict()
    for kid, name, rolle, gruppe in con.execute(
            "SELECT m.kuenstler_id, k.name, m.rolle, m.gruppe FROM mitwirkung m "
            "JOIN kuenstler k ON k.id = m.kuenstler_id WHERE m.track_id = ? ORDER BY m.rowid", (track_id,)):
        if kid in album_kuenstler or gruppe not in ("musik", "komposition", "produktion"):
            continue
        p = je.setdefault(kid, {"id": kid, "name": name, "rollen": [], "gruppe": gruppe})
        if rolle not in p["rollen"]:
            p["rollen"].append(rolle)
        if mitwirkende.GRUPPEN_RANG.get(gruppe, 9) < mitwirkende.GRUPPEN_RANG.get(p["gruppe"], 9):
            p["gruppe"] = gruppe
    leute = list(je.values())
    for p in leute:
        p["alben_ids"] = _alben_in_gruppe(con, p["id"], p["gruppe"])
        p["werke"] = _werkzahl(con, p["alben_ids"])
    # Musik vor Komposition vor Produktion; innerhalb: wer in der Bibliothek
    # öfter vorkommt, ist die interessantere Tafel.
    leute.sort(key=lambda p: (mitwirkende.GRUPPEN_RANG.get(p["gruppe"], 9), -p["werke"], p["name"].casefold()))
    tafeln = []
    for p in leute[:MAX_PERSONEN]:
        rolle = p["rollen"][0]
        kopf = (sprache.t(KOEPFE[rolle]) if rolle in KOEPFE else sprache.rolle(rolle)) if len(p["rollen"]) == 1 \
            else " · ".join(sprache.rolle(r) for r in p["rollen"][:3])
        n = p["werke"]
        if n <= 1:
            text = sprache.t("In deiner Bibliothek nur auf diesem Album.")
        else:
            anfang, praep = satzanfang(p["gruppe"], rolle)
            if "%s" in anfang:                     # unbekannte Rolle: „<Rolle> auf %d …“
                text = sprache.t("%s auf %d Alben in deiner Bibliothek") % (sprache.rolle(rolle), n)
            else:
                text = sprache.t(anfang) % n
            mit = _partner(con, p["id"], p["alben_ids"], album_kuenstler)
            schluss = ", u. a. mit %s." if praep == "mit" else ", u. a. von %s."
            text += (sprache.t(schluss) % _aufzaehlen(mit)) if mit else "."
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
        teile.append(sprache.t("Label: %s") % label)
    if ausgabe and jahr and ausgabe != jahr:
        teile.append(sprache.t("Diese Ausgabe: %s") % ausgabe)
    return {"art": "album", "kopf": sprache.t("Erschienen" if jahr else "Label"),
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
            herkunft = sprache.t(b["titel"]) + (" · %s" % b["quelle"] if b.get("quelle") else "")
            return {"art": "text", "kopf": sprache.t("Aus dem Albumtext"), "titel": "", "text": s,
                    "herkunft": herkunft, "eigene_worte": bool(b.get("eigene_worte"))}
    return None


def tafeln(con, pfad):
    """-> {"track_id", "album_id", "tafeln": [...]} oder None.

    Der Pfad wird ausschließlich als Schlüssel in liner.db gesucht (exakter
    Vergleich mit track.pfad); das Dateisystem wird nie gelesen. Ein Pfad
    mit ../ oder außerhalb der Bibliothek steht nicht in der Tabelle und
    ergibt None (404)."""
    if not pfad or not isinstance(pfad, str):
        return None
    r = con.execute("SELECT id, album_id FROM track WHERE pfad = ?", (pfad,)).fetchone()
    if not r:
        return None
    tid, aid = r
    aus = _personen(con, tid, aid)
    for t in (_album(con, aid), _text(con, aid)):
        if t:
            aus.append(t)
    return {"track_id": tid, "album_id": aid, "tafeln": aus}
