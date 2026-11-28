#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
kuenstler-lastfm.py – aehnliche Kuenstler und Top-Songs von Last.fm holen.

  kuenstler-lastfm.py [--hoechstens N] [--nur NAME] [--trocken]

Holt fuer Kuenstler mit eigener Seite artist.getSimilar und
artist.getTopTracks, sofern noch nicht da oder abgelaufen (ok 30 Tage, leer
7 Tage, Fehler 1 Tag). Hoechstens 4 Anfragen/s. Fortsetzbar: jeder Kuenstler
wird sofort gespeichert. Ohne LASTFM_API_KEY passiert nichts.
Liest nur liner.db und Last.fm; Musikdateien bleiben unberuehrt.
"""
import argparse
import os
import pathlib
import sqlite3
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
try:
    import umgebung
    umgebung.laden()
except Exception:
    pass
import datenbank          # noqa: E402
import kuenstler_extern as ke  # noqa: E402

DB = os.environ.get("LINER_DB", os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "data", "liner.db"))
UA = os.environ.get("LINER_USER_AGENT") or os.environ.get("MB_USER_AGENT") or "LinerNotes"
METHODE = {"lastfm_aehnlich": "artist.getSimilar", "lastfm_top": "artist.getTopTracks"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoechstens", type=int, default=None, help="hoechstens N Kuenstler in diesem Lauf")
    ap.add_argument("--nur", help="nur dieser Kuenstler (Name)")
    ap.add_argument("--trocken", action="store_true", help="nur zeigen, was faellig ist")
    a = ap.parse_args()
    key = os.environ.get("LASTFM_API_KEY", "")
    if not key:
        print("  LASTFM_API_KEY fehlt - nichts zu tun")
        return 0
    con = sqlite3.connect(DB, timeout=30)
    datenbank.migrieren(con)
    offen = ke.faellig(con, hoechstens=None if a.nur else a.hoechstens)
    if a.nur:
        offen = [o for o in offen if o[1].lower() == a.nur.lower()]
    print("  faellig: %d Kuenstler" % len(offen), flush=True)
    if a.trocken:
        for kid, name, q in offen[:20]:
            print("   ", kid, name, ",".join(q))
        return 0
    abrufer = ke.Abrufer(key, user_agent=UA)
    t0 = time.time()
    stat = {"ok": 0, "leer": 0, "fehler": 0}
    for i, (kid, name, quellen) in enumerate(offen, 1):
        for q in quellen:
            status, daten = abrufer.hole(METHODE[q], name)
            stat[status] += 1
            with con:
                ke.speichern(con, kid, q, status, daten)
        if i % 100 == 0:
            print("  %d/%d Kuenstler, %d Anfragen, %.0f s" % (i, len(offen), abrufer.anfragen,
                                                            time.time() - t0), flush=True)
    print("  Last.fm Kuenstler: ok %(ok)d · leer %(leer)d · fehler %(fehler)d" % stat
          + " · %d Anfragen in %.0f s" % (abrufer.anfragen, time.time() - t0))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
