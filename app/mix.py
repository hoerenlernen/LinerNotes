# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
mix.py – „Mix ab hier“: ähnliche Titel hinter den laufenden legen.

Die Auswahl trifft ein externes Programm (LINER_MIX_BEFEHL), Liner selbst
rechnet keine Ähnlichkeit. Vertrag:

  Aufruf:  <befehl …> "Künstler - Titel"
  Ausgabe: JSON auf stdout, entweder {"songs": [{"path": "…"}, …]}
           oder eine Liste von Pfaden. Pfade absolut (unter der Musik-
           wurzel) oder relativ zu ihr, in der gewünschten Reihenfolge.

Liner bildet die Pfade auf Titel der eigenen Datenbank ab (track.pfad);
was dort fehlt, fällt weg. Der Start-Titel selbst wird nie eingereiht.
Musikdateien werden nicht angefasst.
"""
import json
import logging
import os
import shlex
import subprocess

log = logging.getLogger("liner.mix")


class Fehler(Exception):
    def __init__(self, grund):
        super().__init__(grund)
        self.grund = grund


class Mix:
    def __init__(self, befehl, wurzel, timeout=60, ausfuehren=None):
        self.befehl = shlex.split(befehl or "")
        self.wurzel = os.path.normpath(wurzel) if wurzel else ""
        self.timeout = timeout
        self._ausfuehren = ausfuehren or self._prozess

    @property
    def an(self):
        return bool(self.befehl)

    def _prozess(self, argumente):
        r = subprocess.run(argumente, capture_output=True, text=True, timeout=self.timeout)
        if r.returncode != 0:
            log.info("Mix-Befehl Exit %s: %s", r.returncode, (r.stderr or r.stdout or "").strip()[:300])
            raise Fehler("Zu diesem Titel gibt es keinen Mix." if r.returncode in (3, 4)
                         else "Mix konnte nicht erstellt werden.")
        return r.stdout

    def relativ(self, pfad):
        if not isinstance(pfad, str) or not pfad:
            return None
        if os.path.isabs(pfad):
            if not self.wurzel:
                return None
            p = os.path.normpath(pfad)
            if not p.startswith(self.wurzel + os.sep):
                return None
            return p[len(self.wurzel) + 1:]
        return os.path.normpath(pfad)

    def pfade(self, artist, titel):
        """-> relative Pfade in Reihenfolge (ohne Dubletten)."""
        if not self.an:
            raise Fehler("Mix ist nicht eingerichtet.")
        if not titel:
            raise Fehler("Kein Titel erkennbar.")
        anfrage = "%s - %s" % (artist, titel) if artist else titel
        try:
            aus = self._ausfuehren(self.befehl + [anfrage])
        except subprocess.TimeoutExpired:
            raise Fehler("Mix dauerte zu lange.")
        except OSError as e:
            log.warning("Mix-Befehl nicht startbar: %s", e)
            raise Fehler("Mix konnte nicht erstellt werden.")
        try:
            daten = json.loads(aus)
        except (TypeError, ValueError):
            log.warning("Mix-Befehl lieferte kein JSON: %r", (aus or "")[:200])
            raise Fehler("Mix konnte nicht erstellt werden.")
        eintraege = daten.get("songs") if isinstance(daten, dict) else daten
        if not isinstance(eintraege, list):
            raise Fehler("Mix konnte nicht erstellt werden.")
        aus, gesehen = [], set()
        for e in eintraege:
            p = self.relativ(e.get("path") if isinstance(e, dict) else e)
            if p and p not in gesehen:
                gesehen.add(p)
                aus.append(p)
        return aus

    @staticmethod
    def anfrage(con, pfad, artist=None, titel=None):
        """Künstler und Titel des Start-Titels aus den Tags (Titel-Künstler,
        nicht Album-Künstler: bei Samplern wäre das „Various Artists“);
        sonst die übergebenen Anzeigewerte. -> (artist, titel)"""
        r = con.execute("SELECT titel, tags_json FROM track WHERE pfad = ?", (pfad,)).fetchone()
        if r:
            try:
                tags = json.loads(r[1] or "{}")
            except ValueError:
                tags = {}
            a = tags.get("artist")
            a = a[0] if isinstance(a, list) and a else a
            if isinstance(a, str) and a.strip():
                artist = a.strip()
            titel = r[0] or titel
        return artist, titel

    @staticmethod
    def titel(con, pfade, ohne=None):
        """Relative Pfade -> [(album_id, disc, nr)] aus liner.db, Reihenfolge
        bleibt; `ohne` (Start-Titel) und Unbekanntes fallen weg."""
        gefunden = {}
        liste = [p for p in pfade if p != ohne]
        for i in range(0, len(liste), 500):
            teil = liste[i:i + 500]
            for pfad, aid, disc, nr in con.execute(
                    "SELECT pfad, album_id, disc, nr FROM track WHERE pfad IN (%s)" % ",".join("?" * len(teil)),
                    teil):
                gefunden[pfad] = (aid, disc, nr)
        return [gefunden[p] for p in liste if p in gefunden and gefunden[p][2] is not None]
