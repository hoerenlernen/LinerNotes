# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
gemerkt.py – Favoriten (Navidrome-Sterne) und „Später hören“ (Stufe G).

FAVORITEN = NAVIDROME-STERNE
============================
Herz auf einem Titel, Album oder Künstler ist ein Stern in Navidrome
(Subsonic star/unstar mit id, albumId, artistId). Die Sterne sind damit in
Feishin, play:Sub und Amperfy dieselben. Gelesen wird lesend aus
`navidrome.db` (Tabelle annotation), geschrieben nur über die API.
Titel laufen weiter über die Merkliste (favoriten.py), die ihre Einträge
nach Navidrome spiegelt; was nur in Navidrome markiert ist, holt
`titel_nachziehen` vor dem Anzeigen herüber.

Zuordnung Liner <-> Navidrome:
  Album     über einen Dateipfad des Albums (media_file.album_id)
  Künstler  über den Namen (artist.name, ohne Groß/klein), sonst über den
            Albumkünstler eines Albums, auf dem er die Albumrolle hat

SPÄTER HÖREN
============
Eigene Liste in `data/spaeter.db` (nicht in liner.db: der Indexlauf hält
dort minutenlang eine Schreibsperre). Titel werden über den Dateipfad
gemerkt, weil Track-IDs bei jedem geänderten Album neu vergeben werden;
Alben und Künstler über ihre (stabilen) IDs. Abspielen nimmt nichts aus der
Liste – entfernt wird nur von Hand.
"""
import contextlib
import os
import sqlite3
import time
import urllib.parse

ARTEN = ("titel", "album", "kuenstler")
ND_TYP = {"titel": "media_file", "album": "album", "kuenstler": "artist"}


class Fehler(Exception):
    def __init__(self, status, grund):
        super().__init__(grund)
        self.status, self.grund = status, grund


def _ro(pfad):
    return contextlib.closing(sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(pfad), uri=True, timeout=5))


class Sterne:
    def __init__(self, navi, liner_db):
        self.navi = navi
        self.liner_db = liner_db

    def _ln(self):
        return _ro(self.liner_db() if callable(self.liner_db) else self.liner_db)

    def _nd(self):
        return _ro(self.navi.db_pfad)

    def _user_id(self, nd):
        r = nd.execute("SELECT id FROM user WHERE user_name = ?", (self.navi.benutzer,)).fetchone()
        return r[0] if r else None

    # --------------------------------------------------- Liner -> Navidrome
    def nd_album(self, ln, nd, album_id):
        pfade = [r[0] for r in ln.execute("SELECT pfad FROM track WHERE album_id = ? LIMIT 5", (album_id,))]
        for p in pfade:
            r = nd.execute("SELECT album_id FROM media_file WHERE path = ? LIMIT 1", (p,)).fetchone()
            if r and r[0]:
                return r[0]
        return None

    def nd_kuenstler(self, ln, nd, kid):
        k = ln.execute("SELECT name FROM kuenstler WHERE id = ?", (kid,)).fetchone()
        if not k:
            return None
        r = nd.execute("SELECT id FROM artist WHERE name = ? COLLATE NOCASE LIMIT 2", (k[0],)).fetchall()
        if len(r) == 1:
            return r[0][0]
        for (p,) in ln.execute(
                "SELECT t.pfad FROM album_kuenstler ak JOIN track t ON t.album_id = ak.album_id "
                "WHERE ak.kuenstler_id = ? AND ak.rolle = 'album' LIMIT 5", (kid,)):
            r = nd.execute("SELECT album_artist_id FROM media_file WHERE path = ? LIMIT 1", (p,)).fetchone()
            if r and r[0]:
                return r[0]
        return None

    # --------------------------------------------------- Lesen
    def markiert(self):
        """-> {"album": {album_id: zeit}, "kuenstler": {kuenstler_id: zeit}}
        aus den Navidrome-Sternen des eigenen Kontos."""
        import lesemodell
        aus = {"album": {}, "kuenstler": {}}
        with self._nd() as nd, self._ln() as ln:
            uid = self._user_id(nd)
            if not uid:
                return aus
            for typ, item, zeit in nd.execute(
                    "SELECT item_type, item_id, starred_at FROM annotation WHERE user_id = ? AND starred = 1 "
                    "AND item_type IN ('album', 'artist')", (uid,)):
                if typ == "album":
                    for (p,) in nd.execute("SELECT path FROM media_file WHERE album_id = ? LIMIT 3", (item,)):
                        r = ln.execute("SELECT album_id FROM track WHERE pfad = ? LIMIT 1", (p,)).fetchone()
                        if r:
                            aus["album"][r[0]] = zeit or ""
                            break
                else:
                    n = nd.execute("SELECT name FROM artist WHERE id = ?", (item,)).fetchone()
                    if not n:
                        continue
                    r = ln.execute("SELECT id FROM kuenstler WHERE schluessel = ?",
                                   (lesemodell.schluessel(n[0]),)).fetchone()
                    if r:
                        aus["kuenstler"][r[0]] = zeit or ""
        return aus

    def titel_pfade(self):
        """Dateipfade der in Navidrome markierten Titel."""
        with self._nd() as nd:
            uid = self._user_id(nd)
            if not uid:
                return []
            return [r[0] for r in nd.execute(
                "SELECT mf.path FROM annotation a JOIN media_file mf ON mf.id = a.item_id "
                "WHERE a.user_id = ? AND a.starred = 1 AND a.item_type = 'media_file' "
                "ORDER BY a.starred_at DESC", (uid,))]

    # --------------------------------------------------- Schreiben
    def setzen(self, art, ref, an=True):
        if art not in ("album", "kuenstler"):
            raise Fehler(400, "Unbekannte Art.")
        with self._ln() as ln, self._nd() as nd:
            nid = self.nd_album(ln, nd, ref) if art == "album" else self.nd_kuenstler(ln, nd, ref)
        if not nid:
            raise Fehler(404, "In Navidrome nicht gefunden (Scan läuft täglich).")
        feld = "albumId" if art == "album" else "artistId"
        self.navi._ruf("star" if an else "unstar", **{feld: nid})
        return {"ok": True, "art": art, "id": ref, "an": an}


class Spaeter:
    SCHEMA = ("CREATE TABLE IF NOT EXISTS spaeter (art TEXT NOT NULL, ref TEXT NOT NULL, "
              "zeit REAL NOT NULL, PRIMARY KEY (art, ref))")

    def __init__(self, pfad):
        self.pfad = pfad

    def _con(self):
        os.makedirs(os.path.dirname(self.pfad) or ".", exist_ok=True)
        con = sqlite3.connect(self.pfad, timeout=10)
        con.execute(self.SCHEMA)
        return contextlib.closing(con)

    def setzen(self, art, ref, an=True):
        if art not in ARTEN or ref in (None, ""):
            raise Fehler(400, "Unbekannte Art oder fehlende ID.")
        with self._con() as con, con:
            if an:
                con.execute("INSERT OR IGNORE INTO spaeter(art, ref, zeit) VALUES (?,?,?)",
                            (art, str(ref), time.time()))
            else:
                con.execute("DELETE FROM spaeter WHERE art = ? AND ref = ?", (art, str(ref)))
        return {"ok": True, "art": art, "id": ref, "an": an}

    def liste(self):
        """-> [(art, ref, zeit)], neueste zuerst."""
        with self._con() as con:
            return con.execute("SELECT art, ref, zeit FROM spaeter ORDER BY zeit DESC").fetchall()


# ------------------------------------------------------------------ Anzeige

def karten_alben(con, ids):
    """Albumkarten (wie in den Übersichten) in der Reihenfolge von `ids`."""
    import katalog
    ids = [int(i) for i in ids]
    if not ids:
        return []
    zeilen = con.execute(katalog._KARTE + "WHERE a.id IN (%s)" % ",".join("?" * len(ids)), ids).fetchall()
    je = {k["album_id"]: k for k in katalog._karten(con, zeilen)}
    for k in je.values():
        ks = katalog.kuenstler_zum_album(con, k["album_id"])
        k["kuenstler_id"] = ks[0]["id"] if ks else None
    return [je[i] for i in ids if i in je]


def karten_kuenstler(con, ids):
    ids = [int(i) for i in ids]
    if not ids:
        return []
    aus = {}
    for kid, name in con.execute("SELECT id, name FROM kuenstler WHERE id IN (%s)" % ",".join("?" * len(ids)), ids):
        r = con.execute("SELECT min(album_id) FROM album_kuenstler WHERE kuenstler_id = ? AND rolle = 'album'",
                        (kid,)).fetchone()
        aus[kid] = {"id": kid, "name": name, "cover_id": r[0] if r else None}
    return [aus[i] for i in ids if i in aus]


def karten_titel(con, pfade):
    """Titel über den Dateipfad (Später hören); unbekannte Pfade fallen weg."""
    aus = []
    for p in pfade:
        r = con.execute(
            "SELECT t.titel, t.album_id, t.disc, t.nr, t.dauer_s, a.album, a.artist, "
            "json_extract(t.tags_json, '$.artist[0]') FROM track t JOIN album a ON a.id = t.album_id "
            "WHERE t.pfad = ?", (p,)).fetchone()
        if r:
            aus.append({"pfad": p, "titel": r[0], "album_id": r[1], "disc": r[2] or 1, "nr": r[3],
                        "dauer_s": r[4], "album": r[5], "artist": r[7] or r[6]})
    return aus


def spaeter_anzeige(con, eintraege):
    """[(art, ref, zeit)] -> {titel, alben, kuenstler} (neueste zuerst)."""
    nach = {a: [r for x, r, _ in eintraege if x == a] for a in ARTEN}
    return {"titel": karten_titel(con, nach["titel"]),
            "alben": karten_alben(con, nach["album"]),
            "kuenstler": karten_kuenstler(con, nach["kuenstler"])}


def zahlen(con):
    """Bibliothekszahlen für die Einstellungen (live aus liner.db)."""
    eins = lambda sql: (con.execute(sql).fetchone() or [0])[0] or 0
    return {"kuenstler": eins("SELECT count(DISTINCT kuenstler_id) FROM album_kuenstler WHERE rolle = 'album'"),
            "alben": eins("SELECT count(*) FROM album"),
            "werke": eins("SELECT count(*) FROM werk WHERE id IN (SELECT werk_id FROM album_werk)"),
            "titel": eins("SELECT count(*) FROM track"),
            "mitwirkende": eins("SELECT count(DISTINCT kuenstler_id) FROM mitwirkung")}
