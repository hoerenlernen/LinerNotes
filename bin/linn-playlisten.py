#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
linn-playlisten.py – Navidrome-Playlisten als m3u8 für Linn/MinimServer.

  linn-playlisten.py            # abgleichen (schreibt nur Geändertes)
  linn-playlisten.py --probe    # zeigen, was sich ändern würde

Navidrome ist die einzige Speicherstelle der Playlisten. Der Linn sieht sie
nur über MinimServer, und der liest m3u8-Dateien aus dem Musikordner. Dieses
Werkzeug schreibt je eigene Playlist (Konto NAVIDROME_USER, keine Smart-
Playlisten) eine Datei nach LINER_LINN_PLAYLISTEN (Standard
$LINER_MUSIC_ROOT/_Linn-Playlists), im selben Format wie bisher Jarv:

  #EXTM3U
  #EXTINF:<sekunden>,<Interpret> - <Titel>
  ../<Ordner>/<Datei>.flac        (relativ zum Playlist-Ordner)

- Nur geänderte Dateien werden geschrieben (atomar über .tmp), fehlende
  Musikdateien ausgelassen.
- Gelöscht werden nur Dateien, die dieses Werkzeug selbst angelegt hat
  (Liste in .liner-abgleich.json); von Hand abgelegte m3u8 bleiben.
- Hat sich etwas geändert, folgt der MinimServer-Rescan (LINER_MINIM_RESCAN,
  ein Befehl ohne Shell, z. B. "/pfad/mscript -a 127.0.0.1:9790 -c rescan").

Läuft als Benutzer mit Schreibrecht auf den Musikordner – NICHT im
Liner-Dienst (der hat ReadOnlyPaths auf die Musik). Angestoßen wird es von
einer systemd-Path-Unit auf data/playlisten-geaendert (schreibt Liner nach
jeder Änderung) und alle paar Minuten von einem Timer (Änderungen aus Jarv
oder vom Handy). Beispiele: doku/beispiele/liner-linn-playlisten.*
Liest navidrome.db nur (mode=ro).
"""
import argparse
import json
import os
import pathlib
import re
import shlex
import sqlite3
import subprocess
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
try:
    import umgebung
    umgebung.laden()
except Exception:
    pass

LISTE = ".liner-abgleich.json"


def sicherer_name(name):
    return re.sub(r'[\\/:*?"<>|]', "-", name or "").strip() or "Playlist"


def playlisten(nd_db, benutzer):
    con = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(nd_db), uri=True, timeout=10)
    try:
        koepfe = con.execute(
            "SELECT p.id, p.name FROM playlist p JOIN user u ON u.id = p.owner_id "
            "WHERE u.user_name = ? AND coalesce(p.rules, '') = '' ORDER BY p.name", (benutzer,)).fetchall()
        aus = []
        for pid, name in koepfe:
            titel = con.execute(
                "SELECT mf.path, mf.artist, mf.title, mf.duration FROM playlist_tracks pt "
                "JOIN media_file mf ON mf.id = pt.media_file_id WHERE pt.playlist_id = ? ORDER BY pt.id",
                (pid,)).fetchall()
            aus.append((name, titel))
        return aus
    finally:
        con.close()


def inhalt(ziel, wurzel, titel):
    zeilen = ["#EXTM3U"]
    for pfad, artist, title, dauer in titel:
        voll = pfad if os.path.isabs(pfad) else os.path.join(wurzel, pfad)
        if not os.path.exists(voll):
            continue
        zeilen.append("#EXTINF:%d,%s - %s" % (int(dauer or 0), artist or "?", title or os.path.basename(voll)))
        zeilen.append(os.path.relpath(voll, ziel))
    return "\n".join(zeilen) + "\n"


def abgleichen(nd_db, benutzer, wurzel, ziel, probe=False, rescan=None, log=print):
    os.makedirs(ziel, exist_ok=True) if not probe else None
    try:
        with open(os.path.join(ziel, LISTE), encoding="utf-8") as f:
            verwaltet = set(json.load(f))
    except (OSError, ValueError):
        verwaltet = None                       # erster Lauf: nichts löschen
    jetzt, geaendert, geloescht = set(), [], []
    for name, titel in playlisten(nd_db, benutzer):
        datei = sicherer_name(name) + ".m3u8"
        if datei in jetzt:
            log("  doppelter Dateiname, ausgelassen: %s" % datei)
            continue
        jetzt.add(datei)
        neu = inhalt(ziel, wurzel, titel)
        pfad = os.path.join(ziel, datei)
        try:
            with open(pfad, encoding="utf-8") as f:
                alt = f.read()
        except OSError:
            alt = None
        if alt != neu:
            geaendert.append(datei)
            if not probe:
                tmp = pfad + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(neu)
                os.replace(tmp, pfad)
    for datei in sorted((verwaltet or set()) - jetzt):
        if os.path.exists(os.path.join(ziel, datei)):
            geloescht.append(datei)
            if not probe:
                os.remove(os.path.join(ziel, datei))
    if not probe:
        with open(os.path.join(ziel, LISTE + ".tmp"), "w", encoding="utf-8") as f:
            json.dump(sorted(jetzt), f, ensure_ascii=False, indent=1)
        os.replace(os.path.join(ziel, LISTE + ".tmp"), os.path.join(ziel, LISTE))
    for d in geaendert:
        log("  %s %s" % ("würde schreiben" if probe else "geschrieben", d))
    for d in geloescht:
        log("  %s %s" % ("würde löschen" if probe else "gelöscht", d))
    if (geaendert or geloescht) and rescan and not probe:
        try:
            subprocess.run(shlex.split(rescan), capture_output=True, timeout=60)
            log("  MinimServer-Rescan angestoßen")
        except Exception as e:
            log("  MinimServer-Rescan fehlgeschlagen: %s" % e)
    return {"playlisten": len(jetzt), "geaendert": geaendert, "geloescht": geloescht}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()
    wurzel = os.environ.get("LINER_MUSIC_ROOT", "")
    benutzer = os.environ.get("NAVIDROME_USER", "")
    nd_db = os.environ.get("NAVIDROME_DB", "/var/lib/navidrome/navidrome.db")
    if not wurzel or not benutzer:
        print("  LINER_MUSIC_ROOT und NAVIDROME_USER nötig")
        return 1
    ziel = os.environ.get("LINER_LINN_PLAYLISTEN") or os.path.join(wurzel, "_Linn-Playlists")
    r = abgleichen(nd_db, benutzer, wurzel, ziel, a.probe, os.environ.get("LINER_MINIM_RESCAN"))
    print("  %d Playlisten, %d geändert, %d gelöscht%s" % (r["playlisten"], len(r["geaendert"]),
                                                       len(r["geloescht"]), " (Probe)" if a.probe else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
