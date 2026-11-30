# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
playlisten.py – Navidrome-Playlisten lesen und ändern (Stufe F).

GRUNDSATZ
=========
Navidrome ist die einzige Speicherstelle. Jarv, play:Sub, Amperfy, Feishin
und diese App sehen dieselben Listen; Liner hält keine eigene Kopie.

- LESEN direkt aus `navidrome.db` (read-only wie navidrome.py): Reihenfolge,
  echte Dateipfade, `missing`. Die Subsonic-API liefert nur konstruierte
  Pfade, über die keine Zuordnung zu liner.db möglich wäre.
- SCHREIBEN nur über die Subsonic-API (createPlaylist, updatePlaylist,
  deletePlaylist) – Navidrome verwaltet seine Datenbank selbst.
- Gezeigt werden nur Listen des eigenen Kontos (NAVIDROME_USER), keine
  Smart-Playlisten (die rechnet Navidrome aus Regeln, ändern ginge nicht).

EIGENE UND JARV
===============
Jarv legt alle Listen mit dem Kommentar „Jarv: <Wunsch> / <Anlass> / <Datum>“
an – auch die, deren Titel der Benutzer selbst vorgegeben hat. „Von Jarv“
heißt hier: AUTOMATISCH ausgewählt.
  - Kommentar „Jarv: wie …“ (ähnlich wie ein Song) oder mit Anlass
    („… / abend / …“, „… / schnell,kurvig / …“)  -> jarv
  - Name „Ab <Song> <T.M.>“                                -> jarv
  - Anlass „liste“ (Titel vorgegeben) oder leer („Auswahl“) -> eigen
  - alles andere (auch in Liner angelegte)                 -> eigen

STAND UND KONFLIKTE
===================
Jede Änderung nennt den `stand` (updated_at), den die App zuletzt gesehen
hat. Hat sich die Liste inzwischen geändert (Jarv, Handy), wird nichts
geschrieben (Konflikt -> 409). Entfernen prüft zusätzlich, dass an der
Stelle noch derselbe Titel steht.

Nach jeder Änderung schreibt Liner den Merker `data/playlisten-geaendert`;
den beobachtet eine systemd-Path-Unit und startet bin/linn-playlisten.py
(m3u8-Kopien für Linn/MinimServer). Der Liner-Dienst selbst darf den
Musikordner nicht beschreiben.

Vor dem Löschen wird der Inhalt als JSON nach data/geloeschte-playlisten/
gesichert (Name, Kommentar, Titel mit Pfad und Navidrome-ID).
"""
import contextlib
import json
import os
import re
import sqlite3
import time
import urllib.parse

ANLASS_EIGEN = {"liste", ""}
AB_NAME = re.compile(r"^Ab .+ \d{1,2}\.\d{1,2}\.?$")


class Fehler(Exception):
    """Fachlicher Fehler mit HTTP-Status (404 unbekannt, 409 Konflikt, 400 Eingabe)."""

    def __init__(self, status, grund):
        super().__init__(grund)
        self.status, self.grund = status, grund


def art(name, kommentar):
    """'jarv' (automatisch ausgewählt) oder 'eigen'. Siehe Modulkopf."""
    k = kommentar or ""
    if AB_NAME.match(name or ""):
        return "jarv"
    if not k.startswith("Jarv:"):
        return "eigen"
    rumpf = k[5:].strip()
    if rumpf.lower().startswith("wie "):
        return "jarv"
    teile = [t.strip() for t in rumpf.split(" / ")]
    anlass = teile[1].lower() if len(teile) > 1 else ""
    return "eigen" if anlass in ANLASS_EIGEN else "jarv"


class Playlisten:
    def __init__(self, navi, liner_db, datendir):
        self.navi = navi
        self.liner_db = liner_db
        self.merker = os.path.join(datendir, "playlisten-geaendert")
        self.sicherung = os.path.join(datendir, "geloeschte-playlisten")

    @property
    def an(self):
        return os.environ.get("LINER_PLAYLISTEN", "1") != "0" and self.navi.eingerichtet

    # ------------------------------------------------------------ Lesen
    def _nd(self):
        return contextlib.closing(sqlite3.connect(
            "file:%s?mode=ro" % urllib.parse.quote(self.navi.db_pfad), uri=True, timeout=5))

    def _ln(self):
        return contextlib.closing(sqlite3.connect(
            "file:%s?mode=ro" % urllib.parse.quote(self._liner_pfad()), uri=True, timeout=5))

    def _liner_pfad(self):
        return self.liner_db() if callable(self.liner_db) else self.liner_db

    def _kopf(self, nd, pid=None):
        sql = ("SELECT p.id, p.name, p.comment, p.duration, p.song_count, p.updated_at, p.public "
               "FROM playlist p JOIN user u ON u.id = p.owner_id "
               "WHERE u.user_name = ? AND coalesce(p.rules, '') = '' ")
        args = [self.navi.benutzer]
        if pid is not None:
            sql += "AND p.id = ?"
            args.append(pid)
        return [{"id": i, "name": n, "kommentar": k or "", "dauer_s": d or 0, "titel": c or 0,
                 "stand": u, "art": art(n, k), "oeffentlich": bool(o)}
                for i, n, k, d, c, u, o in nd.execute(sql, args)]

    def _eintraege(self, nd, pid):
        return nd.execute(
            "SELECT pt.id, mf.id, mf.path, mf.title, mf.artist, mf.album, mf.duration, mf.missing "
            "FROM playlist_tracks pt JOIN media_file mf ON mf.id = pt.media_file_id "
            "WHERE pt.playlist_id = ? ORDER BY pt.id", (pid,)).fetchall()

    @staticmethod
    def _liner_tracks(ln, pfade):
        """Pfad -> (track_id, album_id, disc, nr) aus liner.db."""
        aus = {}
        pfade = list({p for p in pfade if p})
        for i in range(0, len(pfade), 500):
            teil = pfade[i:i + 500]
            for pfad, tid, aid, disc, nr in ln.execute(
                    "SELECT pfad, id, album_id, disc, nr FROM track WHERE pfad IN (%s)"
                    % ",".join("?" * len(teil)), teil):
                aus[pfad] = (tid, aid, disc, nr)
        return aus

    def liste(self, track_ids=None):
        """Alle eigenen Playlisten, zuletzt geänderte zuerst. Mit `track_ids`
        steht je Liste `enthaelt` (wie viele davon schon drin sind)."""
        with self._nd() as nd, self._ln() as ln:
            koepfe = self._kopf(nd)
            gesucht = set()
            if track_ids:
                gesucht = {self._nd_id(nd, p) for p in self._pfade(ln, track_ids).values()} - {None}
            for k in koepfe:
                zeilen = self._eintraege(nd, k["id"])
                zu = self._liner_tracks(ln, [z[2] for z in zeilen])
                alben = []
                for z in zeilen:
                    a = zu.get(z[2], (None, None))[1]
                    if a and a not in alben:
                        alben.append(a)
                    if len(alben) == 4:
                        break
                k["cover_ids"] = alben
                if track_ids:
                    k["enthaelt"] = len({z[1] for z in zeilen} & gesucht)
        koepfe.sort(key=lambda k: k["stand"] or "", reverse=True)
        return koepfe

    def detail(self, pid):
        with self._nd() as nd, self._ln() as ln:
            kopf = self._kopf(nd, pid)
            if not kopf:
                raise Fehler(404, "Playlist nicht gefunden.")
            k = kopf[0]
            zeilen = self._eintraege(nd, pid)
            zu = self._liner_tracks(ln, [z[2] for z in zeilen])
        eintraege = []
        for index, (_, sid, pfad, titel, artist, album, dauer, fehlt) in enumerate(zeilen):
            t = zu.get(pfad)
            e = {"index": index, "song_id": sid, "pfad": pfad, "titel": titel, "artist": artist, "album": album,
                 "dauer_s": dauer, "fehlt": bool(fehlt) or t is None}
            if t:
                e.update(track_id=t[0], album_id=t[1], disc=t[2] or 1, nr=t[3])
            eintraege.append(e)
        k["eintraege"] = eintraege
        k["cover_ids"] = list(dict.fromkeys(e["album_id"] for e in eintraege if e.get("album_id")))[:4]
        return k

    def titel_zum_abspielen(self, pid, ab=0, zufaellig=False, einzeln=False, startwert=None):
        """-> ([(album_id, disc, nr)], name): ab Stelle `ab` in Playlist-Reihenfolge,
        `einzeln` nur diese Stelle, `zufaellig` gemischt. Fehlende Dateien fallen weg."""
        d = self.detail(pid)
        spielbar = [e for e in d["eintraege"] if not e["fehlt"] and e.get("nr") is not None]
        if einzeln:
            spielbar = [e for e in spielbar if e["index"] == ab]
            if not spielbar:
                raise Fehler(404, "Titel nicht abspielbar.")
        elif ab:
            spielbar = [e for e in spielbar if e["index"] >= ab]
        titel = [(e["album_id"], e["disc"], e["nr"]) for e in spielbar]
        if zufaellig and not einzeln:
            import random
            random.Random(startwert).shuffle(titel)
        return titel, d["name"]

    # ------------------------------------------------------------ Zuordnung
    def _pfade(self, ln, track_ids):
        ids = [int(x) for x in track_ids]
        aus = {}
        for i in range(0, len(ids), 500):
            teil = ids[i:i + 500]
            for tid, pfad in ln.execute("SELECT id, pfad FROM track WHERE id IN (%s)" % ",".join("?" * len(teil)), teil):
                aus[tid] = pfad
        return aus

    @staticmethod
    def _nd_id(nd, pfad):
        r = nd.execute("SELECT id FROM media_file WHERE path = ? LIMIT 1", (pfad,)).fetchone()
        return r[0] if r else None

    def _songs(self, track_ids=None, album_id=None):
        """liner-Titel -> Navidrome-IDs in Reihenfolge. -> (ids, fehlend)."""
        with self._ln() as ln:
            if album_id is not None:
                track_ids = [r[0] for r in ln.execute(
                    "SELECT id FROM track WHERE album_id = ? ORDER BY disc, nr, pfad", (album_id,))]
                if not track_ids:
                    raise Fehler(404, "Album nicht gefunden.")
            pfade = self._pfade(ln, track_ids or [])
        ids, fehlend = [], 0
        with self._nd() as nd:
            for tid in track_ids or []:
                sid = self._nd_id(nd, pfade.get(int(tid))) if pfade.get(int(tid)) else None
                if sid:
                    ids.append(sid)
                else:
                    fehlend += 1
        return ids, fehlend

    def _pruefen(self, pid, stand):
        with self._nd() as nd:
            kopf = self._kopf(nd, pid)
            if not kopf:
                raise Fehler(404, "Playlist nicht gefunden.")
            if stand is not None and stand != kopf[0]["stand"]:
                raise Fehler(409, "Die Playlist wurde inzwischen anderswo geändert. Bitte neu laden.")
            return kopf[0], [z[1] for z in self._eintraege(nd, pid)]

    def _geaendert(self):
        try:
            with open(self.merker, "w") as f:
                f.write("%.3f\n" % time.time())
        except OSError:
            pass

    # ------------------------------------------------------------ Schreiben
    def neu(self, name, track_ids=None, album_id=None):
        name = (name or "").strip()
        if not name or len(name) > 120:
            raise Fehler(400, "Name fehlt oder ist zu lang.")
        with self._nd() as nd:
            if any(k["name"].lower() == name.lower() for k in self._kopf(nd)):
                raise Fehler(409, "Eine Playlist „%s“ gibt es schon." % name)
        ids, fehlend = self._songs(track_ids, album_id) if (track_ids or album_id is not None) else ([], 0)
        a = self.navi._ruf("createPlaylist", _post=True, name=name, songId=ids)
        pid = (a.get("playlist") or {}).get("id")
        if not pid:                                        # ältere Antwortform: über den Namen suchen
            with self._nd() as nd:
                pid = next((k["id"] for k in self._kopf(nd) if k["name"] == name), None)
        if pid:
            self.navi._ruf("updatePlaylist", playlistId=pid,
                           comment="Liner: angelegt %s" % time.strftime("%Y-%m-%d"))
        self._geaendert()
        return {"id": pid, "name": name, "hinzugefuegt": len(ids), "fehlend": fehlend}

    def hinzufuegen(self, pid, stand=None, track_ids=None, album_id=None):
        kopf, vorhanden = self._pruefen(pid, stand)
        ids, fehlend = self._songs(track_ids, album_id)
        drin = set(vorhanden)
        neu = [i for i in dict.fromkeys(ids) if i not in drin]
        if neu:
            self.navi._ruf("updatePlaylist", _post=True, playlistId=pid, songIdToAdd=neu)
            self._geaendert()
        return {"id": pid, "name": kopf["name"], "hinzugefuegt": len(neu),
                "schon_drin": len(ids) - len(neu), "fehlend": fehlend}

    def entfernen(self, pid, index, track_id=None, stand=None):
        kopf, vorhanden = self._pruefen(pid, stand)
        if not isinstance(index, int) or not 0 <= index < len(vorhanden):
            raise Fehler(400, "Unbekannte Stelle.")
        if track_id is not None:
            with self._ln() as ln, self._nd() as nd:
                pfad = self._pfade(ln, [track_id]).get(int(track_id))
                if not pfad or self._nd_id(nd, pfad) != vorhanden[index]:
                    raise Fehler(409, "An dieser Stelle steht inzwischen ein anderer Titel. Bitte neu laden.")
        self.navi._ruf("updatePlaylist", playlistId=pid, songIndexToRemove=index)
        self._geaendert()
        return {"id": pid, "name": kopf["name"], "entfernt": 1}

    def verschieben(self, pid, von, nach, stand=None):
        kopf, vorhanden = self._pruefen(pid, stand)
        n = len(vorhanden)
        if not all(isinstance(x, int) for x in (von, nach)) or not (0 <= von < n and 0 <= nach < n):
            raise Fehler(400, "Unbekannte Stelle.")
        if von != nach:
            neu = list(vorhanden)
            neu.insert(nach, neu.pop(von))
            # Subsonic kann nicht verschieben: Liste mit derselben ID ersetzen
            self.navi._ruf("createPlaylist", _post=True, playlistId=pid, songId=neu)
            self._geaendert()
        return {"id": pid, "name": kopf["name"], "von": von, "nach": nach}

    def umbenennen(self, pid, name, stand=None):
        kopf, _ = self._pruefen(pid, stand)
        name = (name or "").strip()
        if not name or len(name) > 120:
            raise Fehler(400, "Name fehlt oder ist zu lang.")
        with self._nd() as nd:
            if any(k["name"].lower() == name.lower() and k["id"] != pid for k in self._kopf(nd)):
                raise Fehler(409, "Eine Playlist „%s“ gibt es schon." % name)
        self.navi._ruf("updatePlaylist", playlistId=pid, name=name)
        self._geaendert()
        return {"id": pid, "name": name, "vorher": kopf["name"]}

    def loeschen(self, pid, stand=None):
        self._pruefen(pid, stand)
        d = self.detail(pid)
        os.makedirs(self.sicherung, exist_ok=True)
        sicher = re.sub(r"[^\w.-]+", "_", d["name"])[:60]
        ziel = os.path.join(self.sicherung, "%s_%s.json" % (time.strftime("%Y-%m-%d_%H%M%S"), sicher))
        with open(ziel, "w", encoding="utf-8") as f:
            json.dump({"id": pid, "name": d["name"], "kommentar": d["kommentar"],
                       "gesichert": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "titel": [{"song_id": e["song_id"], "titel": e["titel"], "artist": e["artist"],
                                  "album": e["album"], "track_id": e.get("track_id")} for e in d["eintraege"]]},
                      f, ensure_ascii=False, indent=1)
        self.navi._ruf("deletePlaylist", id=pid)
        self._geaendert()
        return {"id": pid, "name": d["name"], "gesichert": os.path.basename(ziel)}
