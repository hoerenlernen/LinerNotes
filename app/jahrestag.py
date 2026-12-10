# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
jahrestag.py – „Heute vor 50 Jahren erschien …“ für die Begrüßung.

Nur Alben aus der eigenen Sammlung, nur mit belegtem Datum: die
Erstveröffentlichung laut MusicBrainz (Release-Group, first-release-date,
geholt von bin/enrich.py als Quelle `erstausgabe`). Das Datum der eigenen
Ausgabe taugt dafür nicht – es ist oft das einer Neuauflage.

Plausibel heißt:
  - volles Datum (JJJJ-MM-TT), nicht der 1. Januar (häufiger Platzhalter)
  - Titel der Release-Group passt zum eigenen Albumtitel
  - Erstausgabe nicht später als das Jahr der eigenen Ausgabe (sonst hat die
    Suche eine Neuauflage als eigene Gruppe erwischt)
  - Album oder EP, keine Zusammenstellung

Reihenfolge: runde Jahrestage zuerst (50, 25 … dann 10, dann 5), dann was
oft gehört wurde; Gleichstand entscheidet ein Zufall, der einen Tag lang
gleich bleibt. Kein Treffer: None – dann bleibt es bei der Begrüßung.
"""
import datetime
import difflib
import json
import random
import re

_KLAMMER = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_ZEICHEN = re.compile(r"[^0-9a-zäöüßéèáàíóúñç]+")
_ZUSAMMENSTELLUNG = {"Compilation", "DJ-mix", "Mixtape/Street"}


def _norm(titel):
    t = (titel or "").lower().replace("’", "'").replace("‐", "-")
    t = _KLAMMER.sub(" ", t)
    return _ZEICHEN.sub(" ", t).strip()


def titel_passt(eigener, mb):
    a, b = _norm(eigener), _norm(mb)
    if not a or not b:
        return False
    if a == b or a.startswith(b) or b.startswith(a):
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def _jahr(wert):
    m = re.match(r"\s*(\d{4})", wert or "")
    return int(m.group(1)) if m else None


def rund(jahre):
    if jahre % 25 == 0:
        return 3
    if jahre % 10 == 0:
        return 2
    if jahre % 5 == 0:
        return 1
    return 0


def kandidaten(con, tag):
    """Plausible Erstausgaben an diesem Kalendertag, je Release-Group einmal.
    -> [{album_id, album, artist, datum, jahre, release_group}]"""
    muster = "%%-%02d-%02d" % (tag.month, tag.day)
    gesehen, aus = set(), []
    for aid, album, artist, jahr, daten in con.execute(
            "SELECT a.id, a.album, a.artist, a.jahr, e.daten FROM enrich e JOIN album a ON a.id = e.album_id "
            "WHERE e.quelle = 'erstausgabe' AND e.status = 'ok' AND json_extract(e.daten, '$.datum') LIKE ? "
            "ORDER BY a.id", (muster,)):
        try:
            d = json.loads(daten or "{}")
        except ValueError:
            continue
        datum = d.get("datum") or ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum) or datum[5:] == "01-01":
            continue
        erst = int(datum[:4])
        jahre = tag.year - erst
        if jahre < 1:
            continue
        eigen = _jahr(jahr)
        if eigen is not None and eigen < erst:
            continue
        if d.get("typ") not in (None, "Album", "EP") or _ZUSAMMENSTELLUNG & set(d.get("zusatz") or []):
            continue
        if not titel_passt(album, d.get("titel")):
            continue
        rg = d.get("release_group") or ("album", aid)
        if rg in gesehen:
            continue
        gesehen.add(rg)
        aus.append({"album_id": aid, "album": album, "artist": artist, "datum": datum,
                    "jahre": jahre, "release_group": d.get("release_group")})
    return aus


def heute(con, karten=None, tag=None):
    """Der Jahrestag für die Begrüßung oder None.

    `karten`: Albumkarten aus uebersicht (je Werk) – liefern die Hauptausgabe,
    den Anzeigenamen des Künstlers und wie oft gehört wurde."""
    tag = tag or datetime.date.today()
    liste = kandidaten(con, tag)
    if not liste:
        return None
    werk_von = dict(con.execute("SELECT album_id, werk_id FROM album_werk"))
    nach_werk = {k["werk_id"]: k for k in (karten or []) if k.get("werk_id") is not None}
    nach_album = {k["album_id"]: k for k in (karten or [])}
    zufall = random.Random(tag.toordinal())
    bewertet = []
    for c in liste:
        k = nach_werk.get(werk_von.get(c["album_id"])) or nach_album.get(c["album_id"]) or {}
        gehoert = k.get("gehoert") or 0
        bewertet.append(((rund(c["jahre"]), gehoert > 0, gehoert, zufall.random()), c, k))
    bewertet.sort(key=lambda x: x[0], reverse=True)
    _, c, k = bewertet[0]
    return {"album_id": k.get("album_id") or c["album_id"],
            "album": k.get("album") or c["album"],
            "artist": k.get("artist") or c["artist"],
            "kuenstler_id": k.get("kuenstler_id"),
            "datum": c["datum"], "jahre": c["jahre"], "quelle": "MusicBrainz"}
