# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
warteschlange.py – die Warteschlange des Linn für die Titelliste der App.

Der Linn liefert je Eintrag Id, res-URL und DIDL-Metadaten
(linn.warteschlange). Für Titel aus der eigenen Bibliothek kommen Titel,
Künstler, Album und Dauer aus liner.db (Abgleich über track.pfad, ohne
Dateisystem); für alles andere bleiben die Metadaten des Linn.
"""
import json
import os
import unicodedata

import notes


def _formen(rel):
    return {rel, unicodedata.normalize("NFC", rel), unicodedata.normalize("NFD", rel)}


def _titel_aus_db(con, rels):
    """{rel: (titel, artist, album, album_id, dauer_s, pfad_in_db)}"""
    formen = {}
    for r in rels:
        for f in _formen(r):
            formen[f] = r
    aus, liste = {}, list(formen)
    for i in range(0, len(liste), 400):
        teil = liste[i:i + 400]
        for pfad, titel, dauer, aid, tj, album, artist in con.execute(
                "SELECT t.pfad, t.titel, t.dauer_s, t.album_id, t.tags_json, a.album, a.artist "
                "FROM track t JOIN album a ON a.id = t.album_id WHERE t.pfad IN (%s)" % ",".join("?" * len(teil)),
                teil):
            try:
                tags = json.loads(tj or "{}")
            except ValueError:
                tags = {}
            ta = tags.get("artist")
            ta = ta[0] if isinstance(ta, list) and ta else ta
            aus[formen[pfad]] = (titel, ta if isinstance(ta, str) and ta.strip() else artist,
                                 album, aid, dauer, pfad)
    return aus


def anreichern(con, eintraege, jetzt_id, wurzel, minim_wurzel=None):
    """eintraege: [{id, uri, titel?, artist?}] -> Liste für die App.

    Jeder Eintrag: id, titel, artist, album, album_id, dauer_s, pfad
    (absolut, wie aktueller_pfad), laeuft."""
    rels = {}
    for e in eintraege:
        r = notes.url_zu_relpfad(e.get("uri"), minim_wurzel)
        if r:
            rels[e["id"]] = r
    db = _titel_aus_db(con, set(rels.values())) if rels else {}
    aus = []
    for e in eintraege:
        rel = rels.get(e["id"])
        t = db.get(rel) if rel else None
        if t:
            titel, artist, album, aid, dauer, pfad = t
            pfad = os.path.join(wurzel, pfad) if wurzel else pfad
        else:
            titel, artist, album, aid, dauer, pfad = e.get("titel"), e.get("artist"), e.get("album"), None, None, None
        aus.append({"id": e["id"], "titel": titel or "—", "artist": artist, "album": album,
                    "album_id": aid, "dauer_s": dauer, "pfad": pfad, "laeuft": e["id"] == jetzt_id})
    return aus
