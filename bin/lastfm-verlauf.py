#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
lastfm-verlauf.py – Hörhistorie von Last.fm holen und je Werk zählen.

  lastfm-verlauf.py [--hoechstens-seiten N] [--nur-zuordnen]

Erstlauf holt die ganze Historie (200 Scrobbles je Seite, höchstens 4
Anfragen/s, fortsetzbar), danach nur Neues. Anschließend werden die
Wiedergaben den Werken zugeordnet (werk_hoeren). Braucht LASTFM_API_KEY und
LASTFM_BENUTZER (mehrere Konten mit Komma); ohne passiert nichts. Liest nur liner.db und Last.fm.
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
import hoeren             # noqa: E402
import kuenstler_extern   # noqa: E402

DB = os.environ.get("LINER_DB", os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "data", "liner.db"))
UA = os.environ.get("LINER_USER_AGENT") or os.environ.get("MB_USER_AGENT") or "LinerNotes"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoechstens-seiten", type=int, default=None)
    ap.add_argument("--nur-zuordnen", action="store_true")
    a = ap.parse_args()
    key, benutzer = os.environ.get("LASTFM_API_KEY", ""), os.environ.get("LASTFM_BENUTZER", "")
    con = sqlite3.connect(DB, timeout=30)
    datenbank.migrieren(con)
    t0 = time.time()
    if not a.nur_zuordnen:
        if not (key and benutzer):
            print("  LASTFM_API_KEY oder LASTFM_BENUTZER fehlt - nichts zu tun")
            return 0
        abrufer = kuenstler_extern.Abrufer(key, user_agent=UA)
        for konto in [k.strip() for k in benutzer.split(",") if k.strip()]:
            neu = hoeren.abrufen(con, abrufer, konto, a.hoechstens_seiten)
            print("  Last.fm-Verlauf %s: %d neue Scrobbles" % (konto, neu))
        print("  %d Anfragen, %.0f s" % (abrufer.anfragen, time.time() - t0))
    with con:
        r = hoeren.zuordnen(con)
    print("  Zuordnung: %(zugeordnet)d von %(scrobbles)d Scrobbles (%(quote).1f %%) auf %(werke)d Werke" % r)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
