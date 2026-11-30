#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
lastfm-verlauf.py – Hörhistorie holen (Last.fm, ListenBrainz) und je Werk zählen.

  lastfm-verlauf.py [--hoechstens-seiten N] [--nur-zuordnen] [--vergleich]

Holt, was konfiguriert ist: Last.fm-Konten aus LASTFM_BENUTZER (mit
LASTFM_API_KEY), das ListenBrainz-Konto aus LISTENBRAINZ_BENUTZER. Erstlauf
je Konto ganz (fortsetzbar), danach nur Neues. Gezählt wird anschließend
NUR die Quelle aus LINER_HOERDATEN (lastfm | listenbrainz | lokal).
--vergleich zeigt beide Dienste nebeneinander (je Jahr), ändert nichts.
Liest nur liner.db und die Dienste; die Musikdateien bleiben unberührt.
"""
import argparse
import json
import os
import pathlib
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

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


LB_BASIS = os.environ.get("LISTENBRAINZ_URL", "https://api.listenbrainz.org")


class LBHolen:
    """GET gegen die ListenBrainz-API; hält die Ratenbegrenzung ein
    (X-RateLimit-Remaining / -Reset-In) und wiederholt bei 429/5xx."""

    def __init__(self, token=""):
        self.token, self.anfragen = token, 0

    def __call__(self, pfad, **params):
        url = LB_BASIS.rstrip("/") + pfad + "?" + urllib.parse.urlencode(params)
        kopf = {"User-Agent": UA}
        if self.token:
            kopf["Authorization"] = "Token " + self.token
        for versuch in range(6):
            self.anfragen += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=30) as r:
                    rest, warte = r.headers.get("X-RateLimit-Remaining"), r.headers.get("X-RateLimit-Reset-In")
                    d = json.loads(r.read().decode("utf-8"))
                if rest is not None and int(rest) <= 1 and warte:
                    time.sleep(int(warte) + 1)
                return d
            except urllib.error.HTTPError as f:
                if f.code == 429 or f.code >= 500:
                    time.sleep(int(f.headers.get("X-RateLimit-Reset-In") or 2 ** versuch) + 1)
                    continue
                raise
        raise RuntimeError("ListenBrainz antwortet nicht")


def vergleich(con):
    print("  Jahr    " + "".join("%22s" % k for k, in con.execute(
        "SELECT DISTINCT konto FROM hoeren ORDER BY konto")))
    konten = [k for k, in con.execute("SELECT DISTINCT konto FROM hoeren ORDER BY konto")]
    for jahr, in con.execute("SELECT DISTINCT strftime('%Y', zeit, 'unixepoch') j FROM hoeren ORDER BY j"):
        zeile = []
        for k in konten:
            n = con.execute("SELECT count(*) FROM hoeren WHERE konto=? AND strftime('%Y', zeit, 'unixepoch')=?",
                            (k, jahr)).fetchone()[0]
            zeile.append("%22d" % n)
        print("  %s    %s" % (jahr, "".join(zeile)))
    # gleiche Wiedergaben (gleiche Minute, gleicher Titel) in beiden Diensten
    lf = {(z // 60, hoeren.kuenstler_extern.titel_schluessel(t)) for z, t in con.execute(
        "SELECT zeit, titel FROM hoeren WHERE konto LIKE 'lastfm:%'")}
    lb = {(z // 60, hoeren.kuenstler_extern.titel_schluessel(t)) for z, t in con.execute(
        "SELECT zeit, titel FROM hoeren WHERE konto LIKE 'listenbrainz:%'")}
    if lf and lb:
        print("  Last.fm %d, ListenBrainz %d, in beiden %d; nur Last.fm %d, nur ListenBrainz %d"
              % (len(lf), len(lb), len(lf & lb), len(lf - lb), len(lb - lf)))
    for q in hoeren.QUELLEN:
        r = hoeren.zuordnen(con, q)
        print("  zugeordnet aus %-12s %6d von %6d (%.1f %%), davon über MBID %d"
              % (q, r["zugeordnet"], r["scrobbles"], r["quote"], r["ueber_mbid"]))
    con.rollback()                       # Vergleich ändert nichts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoechstens-seiten", type=int, default=None)
    ap.add_argument("--nur-zuordnen", action="store_true")
    ap.add_argument("--vergleich", action="store_true")
    a = ap.parse_args()
    key, benutzer = os.environ.get("LASTFM_API_KEY", ""), os.environ.get("LASTFM_BENUTZER", "")
    lb_benutzer = os.environ.get("LISTENBRAINZ_BENUTZER", "").strip()
    con = sqlite3.connect(DB, timeout=30)
    datenbank.migrieren(con)
    if a.vergleich:
        vergleich(con)
        con.close()
        return 0
    t0 = time.time()
    if not a.nur_zuordnen:
        if key and benutzer:
            abrufer = kuenstler_extern.Abrufer(key, user_agent=UA)
            for konto in [k.strip() for k in benutzer.split(",") if k.strip()]:
                neu = hoeren.abrufen(con, abrufer, konto, a.hoechstens_seiten)
                print("  Last.fm-Verlauf %s: %d neue Scrobbles" % (konto, neu))
            print("  Last.fm: %d Anfragen" % abrufer.anfragen)
        if lb_benutzer:
            holen = LBHolen(os.environ.get("LISTENBRAINZ_TOKEN", "").strip())
            neu = hoeren.lb_abrufen(con, holen, lb_benutzer, a.hoechstens_seiten)
            print("  ListenBrainz-Verlauf %s: %d neue Wiedergaben (%d Anfragen)" % (lb_benutzer, neu, holen.anfragen))
        print("  %.0f s" % (time.time() - t0))
    with con:
        r = hoeren.zuordnen(con)
    print("  Zuordnung (%(quelle)s): %(zugeordnet)d von %(scrobbles)d (%(quote).1f %%) auf %(werke)d Werke, "
          "über MBID %(ueber_mbid)d" % r)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
