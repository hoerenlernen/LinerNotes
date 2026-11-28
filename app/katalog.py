# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
katalog.py – Lesesicht auf liner.db fuer Kuenstler- und Albumseiten.

Nur lesend (der Aufrufer oeffnet liner.db mit mode=ro). Baut auf dem
Lesemodell auf (lesemodell.py: kuenstler, album_kuenstler).

- Ausgeliefert werden nur Kuenstler mit mindestens einer aktuellen
  Zuordnung. Kuenstler-IDs werden nie geloescht; wer keine Alben mehr hat,
  ist fuer die API nicht vorhanden (404), behaelt aber seine ID.
- Albumtyp bis Phase 2 ueber eine Rueckfallregel aus dem Titel (Live,
  Compilation, Soundtrack, EP/Single, sonst Studio); Sampler sind
  Compilations. `typ_quelle` sagt, woher der Typ kommt.
- Jahr: Originaljahr aus `originaldate`/`originalyear`, sonst Ausgabejahr.
"""
import json
import re

import lesemodell

TYPEN = [("studio", "Studioalben"), ("live", "Live"), ("compilation", "Compilations"),
         ("ep_single", "EPs und Singles"), ("soundtrack", "Soundtracks"),
         ("sonstiges", "Sonstiges")]

_MUSTER = [
    ("soundtrack", re.compile(r"soundtrack|original motion picture|filmmusik|\bost\b", re.I)),
    ("live", re.compile(r"\blive\b|unplugged|in concert|\bkonzert\b", re.I)),
    ("compilation", re.compile(r"greatest hits|\bbest of\b|the best\b|\bcollection\b|anthology|"
                               r"\bessential\b|\bthe hits\b|retrospective|\bthe singles\b|"
                               r"\bgold(en)? (hits|collection)\b", re.I)),
    ("ep_single", re.compile(r"\bep\b|[\(\[]single[\)\]]|\s-\s*single$", re.I)),
]

_ZUSATZ = re.compile(
    r"\s*[\(\[][^\)\]]*(remaster|edition|version|deluxe|expanded|anniversary|bonus|"
    r"reissue|mono|stereo|explicit|hd|\d+\s*bit|khz)[^\)\]]*[\)\]]", re.I)


def albumtyp(titel, sampler=False):
    """-> (typ, typ_quelle)."""
    if sampler:
        return "compilation", "sampler"
    for typ, muster in _MUSTER:
        if muster.search(titel or ""):
            return typ, "titelmuster"
    return "studio", "standard"


def _jahr(wert):
    m = re.match(r"\s*(\d{4})", wert or "")
    return int(m.group(1)) if m else None


def _tags(tj):
    try:
        return json.loads(tj or "{}")
    except ValueError:
        return {}


def _originaljahr(tags, jahr):
    for k in ("originaldate", "originalyear", "original_year"):
        for v in tags.get(k) or []:
            j = _jahr(v)
            if j:
                return j
    return _jahr(jahr)


def _sampler_ids(con, ids):
    """Alben ohne Rolle album sind Sampler (VA-Albumkuenstler)."""
    if not ids:
        return set()
    platz = ",".join("?" * len(ids))
    mit = {r[0] for r in con.execute(
        "SELECT DISTINCT album_id FROM album_kuenstler WHERE rolle='album' "
        "AND album_id IN (%s)" % platz, list(ids))}
    return set(ids) - mit


def _karten(con, zeilen):
    """zeilen: (id, album, artist, jahr, tracks, dauer_s, bits, samplerate, genre, tags_json)"""
    zeilen = list(zeilen)
    sampler = _sampler_ids(con, [z[0] for z in zeilen])
    aus = []
    for aid, album, artist, jahr, tracks, dauer, bits, rate, genre, tj in zeilen:
        typ, quelle = albumtyp(album, aid in sampler)
        aus.append({"album_id": aid, "album": album, "artist": artist,
                    "jahr": _originaljahr(_tags(tj), jahr), "ausgabejahr": _jahr(jahr),
                    "tracks": tracks, "dauer_s": dauer, "bits": bits, "samplerate": rate,
                    "genre": genre, "typ": typ, "typ_quelle": quelle})
    aus.sort(key=lambda k: (k["jahr"] is None, k["jahr"] or 0, (k["album"] or "").lower()))
    return aus


_KARTE = ("SELECT a.id, a.album, a.artist, a.jahr, a.tracks, a.dauer_s, a.bits, "
          "a.samplerate, a.genre, a.tags_json FROM album a ")


def kuenstler_zum_album(con, album_id):
    """Albumkuenstler eines Albums als [{id, name}] (leer bei Samplern)."""
    if not album_id:
        return []
    return [{"id": i, "name": n} for i, n in con.execute(
        "SELECT k.id, k.name FROM album_kuenstler ak JOIN kuenstler k ON k.id = ak.kuenstler_id "
        "WHERE ak.album_id = ? AND ak.rolle = 'album' ORDER BY k.sortname", (album_id,))]


def kuenstler(con, kuenstler_id):
    """Kuenstlerseite oder None (unbekannt oder ohne aktuelle Zuordnung)."""
    kopf = con.execute("SELECT id, name, sortname, mbid FROM kuenstler WHERE id = ?",
                       (kuenstler_id,)).fetchone()
    if not kopf:
        return None
    rollen = {}
    for rolle in ("album", "gast", "komponist"):
        rollen[rolle] = _karten(con, con.execute(
            _KARTE + "JOIN album_kuenstler ak ON ak.album_id = a.id "
            "WHERE ak.kuenstler_id = ? AND ak.rolle = ?", (kuenstler_id, rolle)))
    if not any(rollen.values()):
        return None
    eigene = {k["album_id"] for k in rollen["album"]}
    gruppen = []
    for typ, titel in TYPEN:
        alben = [k for k in rollen["album"] if k["typ"] == typ]
        if alben:
            gruppen.append({"typ": typ, "titel": titel, "alben": alben})
    import kuenstler_extern   # spaet: kuenstler_extern nutzt selbst katalog
    return {"id": kopf[0], "name": kopf[1], "sortname": kopf[2], "mbid": kopf[3],
            "anzahl_alben": len(rollen["album"]),
            **kuenstler_extern.fuer_seite(con, kopf[0], kopf[1]),
            "werke": gruppen,
            "erscheint_auf": [k for k in rollen["gast"] if k["album_id"] not in eigene],
            "als_komponist": [k for k in rollen["komponist"] if k["album_id"] not in eigene]}


def _titel_schluessel(album):
    return lesemodell.schluessel(_ZUSATZ.sub("", album or ""))


def album(con, album_id):
    """Albumdetail oder None."""
    z = con.execute("SELECT id, ordner, album, artist, jahr, genre, label, bits, samplerate, "
                    "tracks, dauer_s, tags_json FROM album WHERE id = ?", (album_id,)).fetchone()
    if not z:
        return None
    aid, ordner, titel, artist, jahr, genre, label, bits, rate, n, dauer, tj = z
    tags = _tags(tj)
    beteiligte, gesehen = [], set()
    for i, name, rolle in con.execute(
            "SELECT k.id, k.name, ak.rolle FROM album_kuenstler ak "
            "JOIN kuenstler k ON k.id = ak.kuenstler_id WHERE ak.album_id = ? "
            "ORDER BY CASE ak.rolle WHEN 'album' THEN 0 WHEN 'gast' THEN 1 ELSE 2 END, k.sortname",
            (aid,)):
        if (i, rolle) not in gesehen:
            gesehen.add((i, rolle))
            beteiligte.append({"id": i, "name": name, "rolle": rolle})
    eigene = [b for b in beteiligte if b["rolle"] == "album"]
    typ, quelle = albumtyp(titel, sampler=not eigene)

    tracks = []
    for disc, nr, t, d, ttj, pfad in con.execute(
            "SELECT disc, nr, titel, dauer_s, tags_json, pfad FROM track WHERE album_id = ? "
            "ORDER BY COALESCE(disc, 1), COALESCE(nr, 0), pfad", (aid,)):
        tt = _tags(ttj)
        # pfad (relativ zur Bibliothek) nur als Schluessel fuer die Merkliste,
        # wie bei der Trackliste des laufenden Albums.
        eintrag = {"disc": disc or 1, "nr": nr, "titel": t, "dauer_s": d, "pfad": pfad}
        ta = (tt.get("artist") or [None])[0]
        if ta and lesemodell.schluessel(ta) != lesemodell.schluessel(artist):
            eintrag["artist"] = ta
        tracks.append(eintrag)

    dr = con.execute("SELECT dr, dr_min, dr_max FROM dr_album WHERE album_id = ?",
                     (aid,)).fetchone()

    # Weitere Ausgaben: gleicher Albumkuenstler, gleicher Titel ohne Zusaetze
    # ("Remastered", "Deluxe" ...), gleiches Originaljahr - Fleetwood Mac 1968
    # und 2018 bleiben getrennt.
    ausgaben = []
    oj = _originaljahr(tags, jahr)
    if eigene:
        ts = _titel_schluessel(titel)
        kandidaten = con.execute(
            _KARTE + "JOIN album_kuenstler ak ON ak.album_id = a.id "
            "WHERE ak.kuenstler_id = ? AND ak.rolle = 'album' AND a.id != ?",
            (eigene[0]["id"], aid)).fetchall()
        for k in _karten(con, [c for c in kandidaten if _titel_schluessel(c[1]) == ts]):
            if oj is None or k["jahr"] is None or k["jahr"] == oj:
                ausgaben.append(k)

    return {"album_id": aid, "album": titel, "artist": artist, "ordner_name": ordner.rsplit("/", 1)[-1],
            "jahr": oj, "ausgabejahr": _jahr(jahr), "genre": genre, "label": label,
            "bits": bits, "samplerate": rate, "dauer_s": dauer, "anzahl_tracks": n,
            "typ": typ, "typ_quelle": quelle, "kuenstler": beteiligte,
            "discs": len({t["disc"] for t in tracks}) or 1, "tracks": tracks,
            "dr": {"dr": dr[0], "dr_min": dr[1], "dr_max": dr[2]} if dr else None,
            "ausgaben": ausgaben}


def alben_fuer_alles(con, kuenstler_id):
    """Album-IDs fuer "Alles abspielen": Studioalben nach Originaljahr zuerst,
    dann der Rest nach Jahr. Nur eigene Alben (Rolle album)."""
    seite = kuenstler(con, kuenstler_id)
    if not seite:
        return []
    studio, rest = [], []
    for g in seite["werke"]:
        (studio if g["typ"] == "studio" else rest).extend(g["alben"])
    rest.sort(key=lambda k: (k["jahr"] is None, k["jahr"] or 0))
    return [k["album_id"] for k in studio + rest]


def merkliste_ergaenzen(con, eintraege):
    """Ergaenzt Merklisten-Eintraege (mit pfad) um album_id, disc, nr und
    kuenstler_id aus liner.db. Eintraege ohne Datei bleiben, wie sie sind."""
    for e in eintraege:
        z = con.execute("SELECT album_id, COALESCE(disc, 1), nr FROM track WHERE pfad = ?",
                        (e.get("pfad"),)).fetchone() if e.get("pfad") else None
        if z:
            e["album_id"] = z[0]
            e["disc"], e["nr"] = z[1], z[2]
        ks = kuenstler_zum_album(con, e.get("album_id"))
        e["kuenstler_id"] = ks[0]["id"] if ks else None
    return eintraege
