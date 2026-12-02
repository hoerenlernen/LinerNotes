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
import sprache
import json
import collections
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


def _werk_daten(con, ids):
    """album_id -> (werk_id, ausgabe) und werk_id -> (haupt_album_id, Zahl der Ausgaben).
    Leer, solange der Index noch keine Werke gebaut hat."""
    if not ids:
        return {}, {}
    platz = ",".join("?" * len(ids))
    zu = {a: (w, g) for a, w, g in con.execute(
        "SELECT album_id, werk_id, ausgabe FROM album_werk WHERE album_id IN (%s)" % platz, list(ids))}
    werke = {w for w, _ in zu.values()}
    meta = {}
    if werke:
        p2 = ",".join("?" * len(werke))
        for w, h, n in con.execute(
                "SELECT w.id, w.haupt_album_id, count(DISTINCT aw.ausgabe) FROM werk w "
                "JOIN album_werk aw ON aw.werk_id = w.id WHERE w.id IN (%s) GROUP BY w.id" % p2, list(werke)):
            meta[w] = (h, n)
    return zu, meta


def werke_zusammenfassen(con, karten):
    """Eine Karte je Werk (Hauptausgabe), mit werk_id und ausgaben (Anzahl).
    Disc-Teile und weitere Ausgaben verschwinden in der Werkkarte."""
    zu, meta = _werk_daten(con, [k["album_id"] for k in karten])
    if not zu:
        return karten
    nach_werk, aus = {}, []
    for k in karten:
        w = zu.get(k["album_id"], (None, None))[0]
        if w is None:
            aus.append(k)
            continue
        nach_werk.setdefault(w, []).append(k)
    for w, liste in nach_werk.items():
        haupt, n = meta.get(w, (None, 1))
        karte = next((k for k in liste if k["album_id"] == haupt), None)
        if karte is None:
            # Hauptausgabe gehoert nicht zu dieser Liste (z. B. Gastrolle):
            # die Ausgabe mit der kleinsten ID vertreten lassen
            karte = min(liste, key=lambda k: k["album_id"])
        import werke
        karte = dict(karte, werk_id=w, ausgaben=n, album=werke.ohne_disc(karte["album"]) or karte["album"])
        aus.append(karte)
    aus.sort(key=lambda k: (k["jahr"] is None, k["jahr"] or 0, (k["album"] or "").lower()))
    return aus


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
    alle_eigenen = {k["album_id"] for k in rollen["album"]}
    for rolle in rollen:
        rollen[rolle] = werke_zusammenfassen(con, rollen[rolle])
    eigene = alle_eigenen
    gruppen = []
    for typ, titel in TYPEN:
        alben = [k for k in rollen["album"] if k["typ"] == typ]
        if alben:
            gruppen.append({"typ": typ, "titel": sprache.t(titel), "alben": alben})
    import kuenstler_extern   # spaet: kuenstler_extern nutzt selbst katalog
    return {"id": kopf[0], "name": kopf[1], "sortname": kopf[2], "mbid": kopf[3],
            "anzahl_alben": len(rollen["album"]),
            **kuenstler_extern.fuer_seite(con, kopf[0], kopf[1]),
            "werke": gruppen,
            "erscheint_auf": [k for k in rollen["gast"] if k["album_id"] not in eigene],
            "spielt_auf": _spielt_auf(con, kopf[0], eigene | {k["album_id"] for k in rollen["gast"]}),
            "als_komponist": [k for k in rollen["komponist"] if k["album_id"] not in eigene]}


def _spielt_auf(con, kid, ausser):
    """Alben anderer Künstler, auf denen die Person als Musiker mitwirkt."""
    ids = [r[0] for r in con.execute(
        "SELECT DISTINCT t.album_id FROM mitwirkung m JOIN track t ON t.id = m.track_id "
        "WHERE m.kuenstler_id = ? AND m.gruppe = 'musik'", (kid,)) if r[0] not in ausser]
    if not ids:
        return []
    karten = _karten(con, con.execute(_KARTE + "WHERE a.id IN (%s)" % ",".join("?" * len(ids)), ids))
    karten.sort(key=lambda k: (k.get("jahr") or 9999, (k.get("album") or "").casefold()))
    return werke_zusammenfassen(con, karten)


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
    for tid, disc, nr, t, d, ttj, pfad in con.execute(
            "SELECT id, disc, nr, titel, dauer_s, tags_json, pfad FROM track WHERE album_id = ? "
            "ORDER BY COALESCE(disc, 1), COALESCE(nr, 0), pfad", (aid,)):
        tt = _tags(ttj)
        # pfad (relativ zur Bibliothek) nur als Schluessel fuer die Merkliste,
        # wie bei der Trackliste des laufenden Albums.
        eintrag = {"track_id": tid, "disc": disc or 1, "nr": nr, "titel": t, "dauer_s": d, "pfad": pfad}
        ta = (tt.get("artist") or [None])[0]
        if ta and lesemodell.schluessel(ta) != lesemodell.schluessel(artist):
            eintrag["artist"] = ta
        tracks.append(eintrag)

    dr = con.execute("SELECT dr, dr_min, dr_max FROM dr_album WHERE album_id = ?",
                     (aid,)).fetchone()

    # Mitwirkende: je Titel Musik + Komposition (Klassik: Dirigent, Orchester,
    # Solisten zuerst), wer auf allen Titeln steht, einmal im Block darueber.
    import mitwirkende
    klassik = lesemodell.schluessel(genre or "") in {
        lesemodell.schluessel(x) for x in lesemodell._liste("LINER_KOMPONIST_GENRES",
                                                            lesemodell.KOMPONIST_GENRES_STANDARD)}
    je_titel, auf_allen = mitwirkende.fuer_album(con, [t["track_id"] for t in tracks], klassik)
    for t in tracks:
        m = je_titel.get(t["track_id"])
        if m and m["gesamt"]:
            t["mitwirkende"] = m

    # Weitere Ausgaben: gleicher Albumkuenstler, gleicher Titel ohne Zusaetze
    # ("Remastered", "Deluxe" ...), gleiches Originaljahr - Fleetwood Mac 1968
    # und 2018 bleiben getrennt.
    ausgaben = []
    oj = _originaljahr(tags, jahr)
    import werke
    werk_id, ausgabe = werke.werk_von_album(con, aid)
    teile = werke.teile_der_ausgabe(con, aid) if werk_id else [aid]
    if werk_id:
        # weitere Ausgaben = je Ausgabe des Werks ihr Vertreter (Disc-Teile zusammen)
        vertreter = [r[0] for r in con.execute(
            "SELECT DISTINCT ausgabe FROM album_werk WHERE werk_id = ? AND ausgabe != ?",
            (werk_id, ausgabe))]
        if vertreter:
            platz = ",".join("?" * len(vertreter))
            ausgaben = _karten(con, con.execute(_KARTE + "WHERE a.id IN (%s)" % platz, vertreter))
    elif eigene:
        ts = _titel_schluessel(titel)
        kandidaten = con.execute(
            _KARTE + "JOIN album_kuenstler ak ON ak.album_id = a.id "
            "WHERE ak.kuenstler_id = ? AND ak.rolle = 'album' AND a.id != ?",
            (eigene[0]["id"], aid)).fetchall()
        for k in _karten(con, [c for c in kandidaten if _titel_schluessel(c[1]) == ts]):
            if oj is None or k["jahr"] is None or k["jahr"] == oj:
                ausgaben.append(k)

    return {"album_id": aid, "werk_id": werk_id, "teile": teile if len(teile) > 1 else [],
            "album": titel, "artist": artist, "ordner_name": ordner.rsplit("/", 1)[-1],
            "jahr": oj, "ausgabejahr": _jahr(jahr), "genre": genre, "label": label,
            "bits": bits, "samplerate": rate, "dauer_s": dauer, "anzahl_tracks": n,
            "typ": typ, "typ_quelle": quelle, "kuenstler": beteiligte,
            "discs": len({t["disc"] for t in tracks}) or 1, "tracks": tracks,
            "dr": {"dr": dr[0], "dr_min": dr[1], "dr_max": dr[2]} if dr else None,
            "auf_allen_titeln": auf_allen,
            "ausgaben": ausgaben}


def album_mitwirkende(con, album_id, track_id=None):
    """Volle Liste nach Gruppe – für einen Titel oder das ganze Album."""
    if track_id is not None:
        ids = [r[0] for r in con.execute("SELECT id FROM track WHERE id = ? AND album_id = ?",
                                          (track_id, album_id))]
    else:
        ids = [r[0] for r in con.execute("SELECT id FROM track WHERE album_id = ?", (album_id,))]
    if not ids:
        return None
    import mitwirkende
    return {"album_id": album_id, "track_id": track_id, "gruppen": mitwirkende.liste(con, ids)}


def musiker(con, kid):
    """Musikerseite: Rollen, Spielt auf, Oft zusammen mit. None ohne Mitwirkung."""
    kopf = con.execute("SELECT id, name FROM kuenstler WHERE id = ?", (kid,)).fetchone()
    if not kopf:
        return None
    zeilen = con.execute(
        "SELECT m.track_id, t.album_id, m.rolle, m.gruppe FROM mitwirkung m "
        "JOIN track t ON t.id = m.track_id WHERE m.kuenstler_id = ?", (kid,)).fetchall()
    if not zeilen:
        return None
    import mitwirkende
    rollen = collections.Counter()
    titel_je_album = collections.defaultdict(set)
    gruppen = collections.Counter()
    for tid, aid, r, g in zeilen:
        rollen[(r, g)] += 1
        gruppen[g] += 1
        titel_je_album[aid].add(tid)
    haupt = [r for (r, g), _ in sorted(rollen.items(), key=lambda x: (
        mitwirkende.GRUPPEN_RANG.get(x[0][1], 9), -x[1]))][:4]
    eigene = {r[0] for r in con.execute(
        "SELECT album_id FROM album_kuenstler WHERE kuenstler_id = ? AND rolle = 'album'", (kid,))}
    fremd = [a for a in titel_je_album if a not in eigene]
    karten = []
    if fremd:
        platz = ",".join("?" * len(fremd))
        karten = _karten(con, con.execute(_KARTE + "WHERE a.id IN (%s)" % platz, fremd))
        for k in karten:
            k["titel_mit"] = len(titel_je_album[k["album_id"]])
        karten.sort(key=lambda k: (k.get("jahr") or 9999, (k.get("album") or "").casefold()))
    # oft zusammen mit: gemeinsame Titel in der Gruppe Musik
    tids = list({z[0] for z in zeilen})
    partner = collections.Counter()
    rolle_von = {}
    for i in range(0, len(tids), 900):
        teil = tids[i:i + 900]
        for pk, name, r, n in con.execute(
                "SELECT m.kuenstler_id, k.name, m.rolle, count(DISTINCT m.track_id) FROM mitwirkung m "
                "JOIN kuenstler k ON k.id = m.kuenstler_id WHERE m.gruppe = 'musik' AND m.kuenstler_id != ? "
                "AND m.track_id IN (%s) GROUP BY m.kuenstler_id, m.rolle" % ",".join("?" * len(teil)),
                [kid] + teil):
            partner[(pk, name)] += n
            if n > rolle_von.get(pk, ("", 0))[1]:
                rolle_von[pk] = (r, n)
    oft = [{"id": pk, "name": name, "rolle": rolle_von[pk][0], "gemeinsam": n}
           for (pk, name), n in partner.most_common(12) if n >= 2]
    return {"id": kopf[0], "name": kopf[1], "rollen": haupt,
            "titel": len(tids), "alben": len(titel_je_album),
            "eigene_alben": len(eigene), "kuenstlerseite": bool(eigene),
            "spielt_auf": werke_zusammenfassen(con, karten) if karten else [],
            "oft_zusammen_mit": oft,
            "quellen": sorted({q.split(":", 1)[-1] for q, in con.execute(
                "SELECT DISTINCT quelle FROM mitwirkung WHERE kuenstler_id = ?", (kid,))})}


def musiker_titel(con, kid):
    """Für „Alle Titel abspielen": Titel mit Musik-Rolle (sonst Komposition),
    nach Albumjahr, Disc, Nummer -> [(album_id, disc, nr)]."""
    for gruppe in ("musik", "komposition"):
        z = con.execute(
            "SELECT DISTINCT t.album_id, COALESCE(t.disc, 1), t.nr, a.jahr, a.album FROM mitwirkung m "
            "JOIN track t ON t.id = m.track_id JOIN album a ON a.id = t.album_id "
            "WHERE m.kuenstler_id = ? AND m.gruppe = ? "
            "ORDER BY COALESCE(a.jahr, '9999'), a.album, 2, t.nr", (kid, gruppe)).fetchall()
        if z:
            return [(a, d, n) for a, d, n, _, _ in z]
    return []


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


def werk(con, werk_id):
    """Werk mit seinen Ausgaben (je Ausgabe die Karte des Vertreters und die
    Album-IDs der Disc-Teile). None, wenn unbekannt oder ohne Alben."""
    z = con.execute("SELECT id, titel, jahr, haupt_album_id FROM werk WHERE id = ?", (werk_id,)).fetchone()
    if not z:
        return None
    gruppen = {}
    for aid, ausgabe in con.execute(
            "SELECT album_id, ausgabe FROM album_werk WHERE werk_id = ? ORDER BY COALESCE(teil, 0), album_id",
            (werk_id,)):
        gruppen.setdefault(ausgabe, []).append(aid)
    if not gruppen:
        return None
    platz = ",".join("?" * len(gruppen))
    karten = {k["album_id"]: k for k in _karten(con, con.execute(
        _KARTE + "WHERE a.id IN (%s)" % platz, list(gruppen)))}
    haupt_ausgabe = next((g for g, ids in gruppen.items() if z[3] in ids), None)
    ausgaben = [{"ausgabe": g, "haupt": g == haupt_ausgabe, "album_ids": ids, "karte": karten.get(g)}
                for g, ids in gruppen.items()]
    ausgaben.sort(key=lambda x: (not x["haupt"], x["ausgabe"]))
    return {"werk_id": z[0], "titel": z[1], "jahr": z[2], "haupt_album_id": z[3], "ausgaben": ausgaben}


def titel_info(con, pfad):
    """Zum laufenden Titel („Es läuft“), über den Dateipfad als Schlüssel in
    liner.db (kein Dateizugriff): Position im Album und die Mitwirkenden des
    Titels mit IDs (Rolle + Name, geordnet Musik vor Komposition vor
    Produktion). None, wenn der Pfad nicht im Index steht."""
    if not pfad or not isinstance(pfad, str):
        return None
    r = con.execute("SELECT id, album_id, disc, nr FROM track WHERE pfad = ?", (pfad,)).fetchone()
    if not r:
        return None
    tid, aid, disc, nr = r
    reihe = [x[0] for x in con.execute(
        "SELECT id FROM track WHERE album_id = ? ORDER BY coalesce(disc, 1), nr, pfad", (aid,))]
    import mitwirkende
    leute = []
    for g in mitwirkende.liste(con, [tid]):
        for p in g["personen"]:
            leute.append({"id": p["id"], "name": p["name"], "rolle": " · ".join(p["rollen"][:2]),
                          "gruppe": g["gruppe"]})
    return {"track_id": tid, "album_id": aid, "position": reihe.index(tid) + 1 if tid in reihe else None,
            "anzahl": len(reihe), "mitwirkende": leute}
