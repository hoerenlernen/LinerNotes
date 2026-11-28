# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
aufloesung.py – ein Album der Bibliothek in abspielbare MinimServer-Items.

Grundsatz: liner.db weiss, WELCHE Dateien zu einem Album gehoeren (Ordner,
Disc, Nummer); MinimServer weiss, unter welcher res-URL der Linn sie holt.
Verbunden wird beides ueber den Pfad (`notes.url_zu_relpfad` gegen
`track.pfad`), nicht ueber Namen. Damit

- spielt "Making Movies" genau eine Ausgabe, obwohl zwei Ordner denselben
  Albumtag tragen (frueher 14 Items, beide Ausgaben verschachtelt),
- stoert ein abweichender Titel-Interpret nicht ("Willie's Stash Vol. 2":
  Albuminterpret Lukas Nelson, gesungen von Willie Nelson),
- und Anfuehrungszeichen im Namen gehen nicht verloren (Kingfish).

Reihenfolge kommt aus liner.db (Disc, Nummer), nicht von MinimServer.
Nur lesend: SQLite nur lesen, MinimServer nur durchsuchen.
"""
import os
import re
import unicodedata

import notes

TITEL_JE_ANFRAGE = 10


def _nfc(s):
    return unicodedata.normalize("NFC", s or "")


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def album_aufloesen(bib, con, album_id, wurzel=None, items=None):
    """Tracks eines Albums -> Items in Albumreihenfolge.

    1. Tracks aus liner.db.  2. MinimServer nach dem Albumtag (maskiert,
    seitenweise).  3. Pfadabgleich.  4. Fehlende per OR-Titelsuche, wieder
    mit Pfadabgleich.  `items` erlaubt, eine schon geholte Albumsuche
    wiederzuverwenden (mehrere Ausgaben desselben Namens).

    Rueckgabe: {"album_id", "posten": [...], "positionen": [(disc, nr)],
    "gesamt": Tracks laut DB}."""
    zeile = con.execute("SELECT album FROM album WHERE id=?", (album_id,)).fetchone()
    if not zeile:
        return {"album_id": album_id, "posten": [], "positionen": [], "gesamt": 0}
    tracks = con.execute(
        "SELECT pfad, titel, COALESCE(disc, 1), nr FROM track WHERE album_id=? "
        "ORDER BY COALESCE(disc, 1), COALESCE(nr, 0), pfad", (album_id,)).fetchall()
    reihenfolge = [_nfc(t[0]) for t in tracks]
    position = {_nfc(t[0]): (t[2], t[3]) for t in tracks}
    gesucht = set(reihenfolge)
    gefunden = {}

    def einsammeln(liste):
        for it in liste or []:
            rel = notes.url_zu_relpfad(it.get("res_url"), wurzel)
            rel = _nfc(rel) if rel else None
            if rel in gesucht and rel not in gefunden:
                gefunden[rel] = it

    if items is None:
        items = bib.album_items(zeile[0]) if zeile[0] else []
    einsammeln(items)

    fehlende = [t[1] for t in tracks if _nfc(t[0]) not in gefunden and t[1]]
    fehlende = list(dict.fromkeys(fehlende))
    for i in range(0, len(fehlende), TITEL_JE_ANFRAGE):
        einsammeln(bib.titel_items(fehlende[i:i + TITEL_JE_ANFRAGE]))

    treffer = [p for p in reihenfolge if p in gefunden]
    return {"album_id": album_id,
            "posten": [gefunden[p] for p in treffer],
            "positionen": [position[p] for p in treffer],     # (disc, nr) je Posten
            "gesamt": len(reihenfolge)}


def album_waehlen(bib, con, album, artist=None, wurzel=None):
    """Fuer den alten Endpunkt (App schickt nur Album und Interpret):
    Kandidaten aus liner.db ueber den Albumtag, genau EINE Ausgabe waehlen -
    die mit den meisten abspielbaren Titeln, bei Gleichstand die hoechste
    Qualitaet, dann die kleinste Album-ID (stabil).

    Kennt liner.db das Album nicht, Rueckfall: MinimServer-Items nach
    Ordner gruppieren und den groessten Ordner nehmen."""
    if not album:
        return {"album_id": None, "posten": [], "gesamt": 0}
    kandidaten = con.execute(
        "SELECT id, artist, bits, samplerate FROM album WHERE album = ?",
        (album,)).fetchall()
    if not kandidaten:
        kandidaten = con.execute(
            "SELECT id, artist, bits, samplerate FROM album "
            "WHERE lower(album) = lower(?)", (album,)).fetchall()
    if artist and len(kandidaten) > 1:
        na = _norm(artist)
        passend = [k for k in kandidaten
                   if na and (na in _norm(k[1]) or _norm(k[1]) in na)]
        if passend:
            kandidaten = passend

    items = bib.album_items(album) if kandidaten else None
    bestes, wert = None, None
    for aid, _, bits, rate in kandidaten:
        r = album_aufloesen(bib, con, aid, wurzel, items=items)
        w = (len(r["posten"]), (bits or 0) * (rate or 0), -aid)
        if r["posten"] and (wert is None or w > wert):
            bestes, wert = r, w
    if bestes:
        return bestes

    # Rueckfall ohne Index: nach Ordner gruppieren, eine Ausgabe
    roh = bib.album_titel(album, artist) or bib.album_items(album)
    gruppen = {}
    for it in roh:
        rel = notes.url_zu_relpfad(it.get("res_url"), wurzel) or it.get("res_url") or ""
        gruppen.setdefault(os.path.dirname(rel), []).append(it)
    if not gruppen:
        return {"album_id": None, "posten": [], "gesamt": 0}
    gruppe = max(gruppen.values(), key=len)
    gruppe.sort(key=lambda x: (x.get("nr") is None, x.get("nr") or 0,
                               x.get("res_url") or ""))
    return {"album_id": None, "posten": gruppe, "gesamt": len(gruppe)}


def ab_position(ergebnis, disc, nr):
    """Posten ab einem Titel (disc, nr): das Album ab dort. Unbekannte
    Position -> None."""
    for i, (d, n) in enumerate(ergebnis.get("positionen") or []):
        if (d or 1) == (disc or 1) and n == nr:
            return ergebnis["posten"][i:]
    return None
