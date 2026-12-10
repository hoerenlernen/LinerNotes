# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
uebersicht.py – Alben-Übersicht, Genres, Jahrzehnte, Entdecken, Künstler A–Z.

Grundlage ist eine Liste mit einer Karte je Werk (Hauptausgabe) bzw. je
Ausgabe ("Ausgaben einzeln"). Sie wird einmal gebaut und gehalten, bis sich
der Datenstand ändert (Fingerabdruck aus Index, Werken, Hördaten, Verlauf,
Merkliste); jede Anfrage sortiert, filtert und blättert nur noch.

Hördaten: „am häufigsten gehört" nur aus Last.fm (werk_hoeren, siehe
hoeren.py). „Zuletzt gehört" zusätzlich aus dem Liner-Verlauf, damit das
gerade Gehörte nicht erst nach dem nächsten Abruf erscheint.

Nur lesend.
"""
import random
import re
import threading
import time
import unicodedata

import katalog
import werke

SORTIERUNGEN = ("interpret", "titel", "jahr", "dr", "zuletzt_gehoert", "haeufig_gehoert", "zufaellig")
GROESSE_STANDARD, GROESSE_MAX = 60, 200

_cache = {"abdruck": None, "werk": None, "einzeln": None}
_sperre = threading.Lock()


def _sortkey(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", "", s)).strip()


def _buchstabe(key):
    c = key[:1].upper()
    return c if "A" <= c <= "Z" else "#"


def _tabelle_da(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def _abdruck(con):
    teile = [con.execute("SELECT count(*), max(id), max(gesehen) FROM album").fetchone(),
             con.execute("SELECT count(*), max(werk_id) FROM album_werk").fetchone()]
    for t, sql in (("werk_hoeren", "SELECT count(*), sum(anzahl), max(zuletzt) FROM werk_hoeren"),
                   ("verlauf", "SELECT count(*), max(zuletzt) FROM verlauf"),
                   ("favorit", "SELECT count(*), max(id) FROM favorit")):
        teile.append(con.execute(sql).fetchone() if _tabelle_da(con, t) else None)
    return repr(teile)


def _bauen(con, einzeln):
    """Liste aller Karten (je Werk oder je Ausgabe)."""
    kuenstler = {}
    for aid, kid, name, sortname in con.execute(
            "SELECT ak.album_id, k.id, k.name, k.sortname FROM album_kuenstler ak "
            "JOIN kuenstler k ON k.id = ak.kuenstler_id WHERE ak.rolle = 'album' ORDER BY k.sortname"):
        kuenstler.setdefault(aid, (kid, name, sortname))
    werk_von = {a: (w, g) for a, w, g in con.execute("SELECT album_id, werk_id, ausgabe FROM album_werk")}
    werk_meta = {w: (t, j, h) for w, t, j, h in con.execute("SELECT id, titel, jahr, haupt_album_id FROM werk")}
    ausgaben_zahl = dict(con.execute("SELECT werk_id, count(DISTINCT ausgabe) FROM album_werk GROUP BY werk_id"))
    hoeren = {}
    if _tabelle_da(con, "werk_hoeren"):
        hoeren = {w: (n, z) for w, n, z in con.execute("SELECT werk_id, anzahl, zuletzt FROM werk_hoeren")}
    liner_zuletzt = {}
    if _tabelle_da(con, "verlauf"):
        for aid, z in con.execute("SELECT album_id, max(zuletzt) FROM verlauf WHERE album_id IS NOT NULL GROUP BY album_id"):
            w = werk_von.get(aid, (None,))[0]
            if w:
                liner_zuletzt[w] = max(liner_zuletzt.get(w, 0), z or 0)
    gemerkt = set()
    if _tabelle_da(con, "favorit"):
        for (aid,) in con.execute("SELECT DISTINCT album_id FROM favorit WHERE album_id IS NOT NULL"):
            w = werk_von.get(aid, (None,))[0]
            if w:
                gemerkt.add(w)
    dr = dict(con.execute("SELECT album_id, dr FROM dr_album"))
    neu_von = {}                       # Werk/Album -> jüngstes „hinzugefügt“ einer seiner Ausgaben
    for aid, h in con.execute("SELECT id, hinzugefuegt FROM album WHERE hinzugefuegt IS NOT NULL"):
        schl = aid if einzeln else werk_von.get(aid, (None,))[0] or ("a", aid)
        neu_von[schl] = max(neu_von.get(schl, 0), h)

    karten = []
    for aid, album, artist, jahr, genre, tj, n, bits, rate in con.execute(
            "SELECT id, album, artist, jahr, genre, tags_json, tracks, bits, samplerate FROM album"):
        w, ausgabe = werk_von.get(aid, (None, None))
        if not einzeln and w is not None and werk_meta.get(w, (None, None, None))[2] != aid:
            continue                       # nur die Hauptausgabe vertritt das Werk
        if einzeln and ausgabe is not None and ausgabe != aid:
            continue                       # Disc-Teile: nur der Vertreter der Ausgabe
        k = kuenstler.get(aid)
        titel = werke.ohne_disc(album or "") or album or ""
        oj = katalog._originaljahr(katalog._tags(tj), jahr)
        typ, typ_quelle = katalog.albumtyp(album, sampler=k is None)
        anzahl, zuletzt_lfm = hoeren.get(w, (0, 0))
        zuletzt = max(zuletzt_lfm or 0, liner_zuletzt.get(w, 0)) or None
        interpret = k[1] if k else (artist or "")
        karten.append({
            "album_id": aid, "werk_id": w, "album": titel, "artist": interpret,
            "kuenstler_id": k[0] if k else None,
            "jahr": (werk_meta[w][1] if (w in werk_meta and not einzeln) else None) or oj,
            "genre": genre or None, "typ": typ, "typ_quelle": typ_quelle,
            "ausgaben": ausgaben_zahl.get(w, 1) if not einzeln else 1,
            "dr": dr.get(aid), "bits": bits, "samplerate": rate, "tracks": n,
            "gehoert": anzahl or 0, "zuletzt_gehoert": zuletzt,
            "gemerkt": w in gemerkt,
            "_neu": neu_von.get(aid if einzeln else (w if w is not None else ("a", aid))),
            "_interpret": _sortkey(k[2] if k else (artist or "")),
            "_titel": _sortkey(titel)})
    return karten


def _liste(con, einzeln=False):
    with _sperre:
        abdruck = _abdruck(con)
        if _cache["abdruck"] != abdruck:
            _cache.update({"abdruck": abdruck, "werk": None, "einzeln": None})
        schl = "einzeln" if einzeln else "werk"
        if _cache[schl] is None:
            _cache[schl] = _bauen(con, einzeln)
        return _cache[schl]


def _jahrzehnt(jahr):
    return (jahr // 10) * 10 if jahr else None


def _sortieren(karten, sort, richtung, startwert):
    ab = richtung == "ab"
    if sort == "titel":
        schl = lambda k: (k["_titel"], k["_interpret"])
    elif sort == "jahr":
        schl = lambda k: (k["jahr"] is None, (-(k["jahr"] or 0)) if ab else (k["jahr"] or 0), k["_interpret"])
        return sorted(karten, key=schl)
    elif sort == "dr":
        schl = lambda k: (k["dr"] is None, (-(k["dr"] or 0)) if ab else (k["dr"] or 0), k["_interpret"])
        return sorted(karten, key=schl)
    elif sort == "zuletzt_gehoert":
        return sorted(karten, key=lambda k: (k["zuletzt_gehoert"] is None, -(k["zuletzt_gehoert"] or 0)))
    elif sort == "haeufig_gehoert":
        return sorted(karten, key=lambda k: (-k["gehoert"], k["_interpret"]))
    elif sort == "zufaellig":
        liste = sorted(karten, key=lambda k: (k["werk_id"] or 0, k["album_id"]))
        random.Random(startwert).shuffle(liste)
        return liste
    else:
        schl = lambda k: (k["_interpret"], k["jahr"] or 0, k["_titel"])
    return sorted(karten, key=schl, reverse=ab)


def _filtern(karten, genre=None, jahrzehnt=None, typ=None, nie_gehoert=False, gemerkt=False):
    aus = karten
    if genre:
        g = genre.casefold()
        aus = [k for k in aus if (k["genre"] or "").casefold() == g]
    if jahrzehnt:
        aus = [k for k in aus if _jahrzehnt(k["jahr"]) == jahrzehnt]
    if typ:
        aus = [k for k in aus if k["typ"] == typ]
    if nie_gehoert:
        aus = [k for k in aus if not k["gehoert"] and not k["zuletzt_gehoert"]]
    if gemerkt:
        aus = [k for k in aus if k["gemerkt"]]
    return aus


def _oeffentlich(k):
    return {x: v for x, v in k.items() if not x.startswith("_")}


def alben(con, sort="interpret", richtung="auf", genre=None, jahrzehnt=None, typ=None,
          nie_gehoert=False, gemerkt=False, einzeln=False, seite=0, groesse=GROESSE_STANDARD,
          startwert=None):
    sort = sort if sort in SORTIERUNGEN else "interpret"
    groesse = max(1, min(int(groesse or GROESSE_STANDARD), GROESSE_MAX))
    seite = max(0, int(seite or 0))
    startwert = startwert if startwert is not None else int(time.strftime("%Y%m%d"))
    alle = _liste(con, einzeln)
    treffer = _sortieren(_filtern(alle, genre, jahrzehnt, typ, nie_gehoert, gemerkt), sort, richtung, startwert)
    buchstaben = None
    if sort in ("interpret", "titel"):
        buchstaben = {}
        feld = "_interpret" if sort == "interpret" else "_titel"
        for i, k in enumerate(treffer):
            buchstaben.setdefault(_buchstabe(k[feld]), i)
    teil = treffer[seite * groesse:(seite + 1) * groesse]
    return {"gesamt": len(treffer), "seite": seite, "groesse": groesse, "sort": sort,
            "richtung": richtung, "einzeln": einzeln, "startwert": startwert,
            "buchstaben": buchstaben, "eintraege": [_oeffentlich(k) for k in teil],
            "facetten": facetten(alle)}


def facetten(karten):
    genres, jahrzehnte, typen = {}, {}, {}
    for k in karten:
        if k["genre"]:
            genres[k["genre"]] = genres.get(k["genre"], 0) + 1
        j = _jahrzehnt(k["jahr"])
        if j:
            jahrzehnte[j] = jahrzehnte.get(j, 0) + 1
        typen[k["typ"]] = typen.get(k["typ"], 0) + 1
    return {"genres": [{"genre": g, "alben": n} for g, n in sorted(genres.items(), key=lambda x: -x[1])],
            "jahrzehnte": [{"jahrzehnt": j, "alben": n} for j, n in sorted(jahrzehnte.items())],
            "typen": [{"typ": t, "alben": n} for t, n in sorted(typen.items(), key=lambda x: -x[1])]}


def _cover_ids(karten, n=4):
    """Für Collagen: am meisten gehörte zuerst, dann stabile Auswahl."""
    liste = sorted(karten, key=lambda k: (-k["gehoert"], k["album_id"]))
    return [k["album_id"] for k in liste[:n]]


def genres(con):
    alle = _liste(con)
    gruppen = {}
    for k in alle:
        if k["genre"]:
            gruppen.setdefault(k["genre"], []).append(k)
    return [{"genre": g, "alben": len(l), "cover_ids": _cover_ids(l)}
            for g, l in sorted(gruppen.items(), key=lambda x: -len(x[1]))]


def jahrzehnte(con, genre=None):
    alle = _filtern(_liste(con), genre=genre)
    gruppen = {}
    for k in alle:
        j = _jahrzehnt(k["jahr"])
        if j:
            gruppen.setdefault(j, []).append(k)
    return [{"jahrzehnt": j, "alben": len(l), "cover_ids": _cover_ids(l)} for j, l in sorted(gruppen.items())]


def album_des_tages(alle, jetzt=None):
    """Ein Album für heute, einen Tag lang gleich. Bevorzugt Studioalben, die
    nie oder seit über einem Jahr nicht gehört wurden – gegen „immer das
    Gleiche“. Gibt es keine, irgendein Studioalbum, sonst irgendeines.
    -> Karte mit "grund": "nie" | "lange" | None"""
    jetzt = jetzt or time.time()
    if not alle:
        return None
    studio = [k for k in alle if k.get("typ") == "studio"]
    nie = [k for k in studio if not k["gehoert"] and not k["zuletzt_gehoert"]]
    lange = [k for k in studio if k["zuletzt_gehoert"] and jetzt - k["zuletzt_gehoert"] > 365 * 86400]
    zufall = random.Random("album-des-tages-" + time.strftime("%Y%m%d", time.localtime(jetzt)))
    # Etwa zwei von drei Tagen ein nie gehörtes, sonst ein lange nicht gehörtes.
    toepfe = [(nie, "nie"), (lange, "lange")]
    if zufall.random() >= 0.66:
        toepfe.reverse()
    for topf, grund in toepfe + [(studio, None), (alle, None)]:
        if topf:
            k = dict(_oeffentlich(zufall.choice(sorted(topf, key=lambda x: x["album_id"]))))
            k["grund"] = grund
            return k
    return None


def entdecken(con, jetzt=None):
    jetzt = jetzt or time.time()
    alle = _liste(con)
    weiter = sorted([k for k in alle if k["zuletzt_gehoert"]], key=lambda k: -k["zuletzt_gehoert"])[:12]
    lange = sorted([k for k in alle if k["gehoert"] >= 3 and k["zuletzt_gehoert"]
                    and jetzt - k["zuletzt_gehoert"] > 365 * 86400], key=lambda k: -k["gehoert"])[:12]
    zufall = list(alle)
    random.Random(int(time.strftime("%Y%m%d"))).shuffle(zufall)
    neu = sorted([k for k in alle if k.get("_neu")], key=lambda k: -k["_neu"])[:12]
    return {"weiterhoeren": [_oeffentlich(k) for k in weiter],
            "neu_hinzugefuegt": [_oeffentlich(k) for k in neu],
            "lange_nicht_gehoert": [_oeffentlich(k) for k in lange],
            "genres": genres(con)[:12], "jahrzehnte": jahrzehnte(con),
            "zufaellig": [_oeffentlich(k) for k in zufall[:12]],
            "album_des_tages": album_des_tages(alle, jetzt)}


def kuenstler_liste(con, buchstabe=None, seite=0, groesse=GROESSE_STANDARD):
    """Künstler mit eigener Seite (Albumrolle), nach Sortname."""
    groesse = max(1, min(int(groesse or GROESSE_STANDARD), GROESSE_MAX))
    alle = _liste(con)
    je = {}
    for k in alle:
        if k["kuenstler_id"]:
            je.setdefault(k["kuenstler_id"], []).append(k)
    zeilen = []
    for kid, name, sortname in con.execute("SELECT id, name, sortname FROM kuenstler"):
        if kid in je:
            l = je[kid]
            zeilen.append({"id": kid, "name": name, "werke": len(l),
                           "cover_id": _cover_ids(l, 1)[0], "_s": _sortkey(sortname or name)})
    zeilen.sort(key=lambda z: z["_s"])
    index = {}
    for i, z in enumerate(zeilen):
        index.setdefault(_buchstabe(z["_s"]), i)
    if buchstabe:
        zeilen = [z for z in zeilen if _buchstabe(z["_s"]) == buchstabe.upper()]
    seite = max(0, int(seite or 0))
    teil = zeilen[seite * groesse:(seite + 1) * groesse]
    return {"gesamt": len(zeilen), "seite": seite, "groesse": groesse, "buchstaben": index,
            "eintraege": [{x: v for x, v in z.items() if x != "_s"} for z in teil]}
