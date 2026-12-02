#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
listenbrainz-import.py – vorhandene Last.fm-Historie einmalig an ListenBrainz geben.

  listenbrainz-import.py --konten meinkonto,zweitkonto            # Probelauf: zählt nur
  listenbrainz-import.py --konten meinkonto,zweitkonto --schreiben

Quelle ist die Tabelle `hoeren` (von lastfm-verlauf.py geholt), nicht
Last.fm selbst. Gesendet wird als listen_type "import" in Stapeln, mit den
Original-Zeitpunkten (nichts wird geschönt). Fortsetzbar: der zuletzt
gesendete Zeitpunkt je Konto steht in hoeren_stand.

Doppel vermeiden: Was ListenBrainz schon hat (gleicher Titel, Zeitpunkt
±3 Minuten – Navidrome meldet an beide Dienste, aber nicht immer auf die
Sekunde gleich), wird übersprungen. Dafür muss der ListenBrainz-Verlauf
vorher geholt sein (lastfm-verlauf.py mit LISTENBRAINZ_BENUTZER); fehlt er,
bricht das Werkzeug ab.

Braucht LISTENBRAINZ_TOKEN. Schreibt nur in ListenBrainz und in
hoeren_stand; die Musikdateien bleiben unberührt.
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
import datenbank   # noqa: E402
import kuenstler_extern  # noqa: E402
import hoeren      # noqa: E402
import scrobbeln   # noqa: E402

DB = os.environ.get("LINER_DB", os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "data", "liner.db"))
STAPEL = 500
# ListenBrainz nimmt keine Zeitpunkte vor Oktober 2002 an (älter als Last.fm).
FRUEHESTENS = 1033430400
TOLERANZ = 180


def schon_da(con, lb_konto):
    je = {}
    for zeit, titel in con.execute("SELECT zeit, titel FROM hoeren WHERE konto=?", (lb_konto,)):
        je.setdefault(kuenstler_extern.titel_schluessel(titel), []).append(zeit)
    return lambda zeit, titel: any(abs(z - zeit) <= TOLERANZ
                                   for z in je.get(kuenstler_extern.titel_schluessel(titel), ()))


def listens(con, konto, ab):
    return con.execute(
        "SELECT zeit, artist, album, titel FROM hoeren WHERE konto=? AND zeit>? AND zeit>=? "
        "ORDER BY zeit", (konto, ab, FRUEHESTENS)).fetchall()


def senden(token, zeilen, versuche=6):
    payload = []
    for zeit, artist, album, titel in zeilen:
        info = {"submission_client": "Liner Notes (Last.fm-Import)"}
        meta = {"artist_name": artist, "track_name": titel, "additional_info": info}
        if album:
            meta["release_name"] = album
        payload.append({"listened_at": int(zeit), "track_metadata": meta})
    for v in range(versuche):
        try:
            return scrobbeln.lb_senden(token, "import", payload, timeout=60)
        except scrobbeln.LBFehler as f:
            if f.status == 429 or f.status >= 500:
                time.sleep(2 ** v + 1)
                continue
            raise
    raise RuntimeError("ListenBrainz antwortet nicht")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--konten", required=True, help="Last.fm-Konten, mit Komma")
    ap.add_argument("--schreiben", action="store_true")
    a = ap.parse_args()
    token = os.environ.get("LISTENBRAINZ_TOKEN", "").strip()
    if a.schreiben and not token:
        print("  LISTENBRAINZ_TOKEN fehlt - nichts gesendet")
        return 1
    con = sqlite3.connect(DB, timeout=30)
    datenbank.migrieren(con)
    lb = os.environ.get("LISTENBRAINZ_BENUTZER", "").strip()
    lb_konto = "listenbrainz:" + lb
    if not lb or hoeren._stand(con, "erstlauf_fertig:" + lb_konto) != "1":
        print("  ListenBrainz-Verlauf fehlt (LISTENBRAINZ_BENUTZER, dann lastfm-verlauf.py) -"
              " ohne ihn ist nicht erkennbar, was schon dort liegt")
        return 1
    vorhanden = schon_da(con, lb_konto)
    for name in [k.strip() for k in a.konten.split(",") if k.strip()]:
        konto = "lastfm:" + name
        schl = "lb_import:" + konto
        ab = int(hoeren._stand(con, schl) or 0)
        alle = listens(con, konto, ab)
        zeilen = [z for z in alle if not vorhanden(z[0], z[3])]
        zu_alt = con.execute("SELECT count(*) FROM hoeren WHERE konto=? AND zeit<?",
                             (konto, FRUEHESTENS)).fetchone()[0]
        print("  %s: %d zu senden, %d schon bei ListenBrainz%s%s" % (konto, len(zeilen), len(alle) - len(zeilen),
                                          " (fortgesetzt nach %s)" % time.strftime("%F %T", time.localtime(ab)) if ab else "",
                                          ", %d vor Okt. 2002 ausgelassen" % zu_alt if zu_alt else ""))
        if not a.schreiben:
            continue
        gesendet = 0
        for i in range(0, len(zeilen), STAPEL):
            teil = zeilen[i:i + STAPEL]
            senden(token, teil)
            gesendet += len(teil)
            with con:
                hoeren._stand(con, schl, teil[-1][0])
            if (i // STAPEL) % 20 == 0:
                print("    %d/%d" % (gesendet, len(zeilen)))
        print("    fertig: %d gesendet" % gesendet)
    if not a.schreiben:
        print("\n  PROBELAUF - nichts gesendet. Mit --schreiben ausführen.")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
