# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
hoeren.py – Hörhistorie von Last.fm, gezählt je Werk.

Last.fm ist die EINZIGE Quelle für „am häufigsten gehört": dorthin scrobbeln
alle Wege (Liner für den Linn, Navidrome, Roon). Liner-Verlauf und Navidrome
obendrauf zu zählen, hieße doppelt zu zählen. Die Historie ist nicht ganz
vollständig: vom 26.03. bis 18.09.2026 stand das Scrobbeln still (siehe
Doku). Für eine Sortierung nach Häufigkeit ist das verschmerzbar.

Mehrere Konten (LASTFM_BENUTZER mit Komma getrennt, z. B. ein altes und
das heutige) werden zusammengezählt; jedes hat seinen eigenen Erstlauf.

Abruf (bin/lastfm-verlauf.py, im Pflegelauf):
  - Erstlauf rückwärts (`to` = älteste gespeicherte Zeit), fortsetzbar: ein
    Abbruch verliert nichts, der nächste Lauf macht beim ältesten Stand
    weiter. Ist das Ende erreicht, wird das vermerkt.
  - Danach nur noch Neues (`from` = jüngste gespeicherte Zeit + 1).

Zuordnung (namensbasiert, also vorsichtig):
  1. Künstler: strenger Schlüssel (wie im Lesemodell), sonst lockerer
     Schlüssel nur bei eindeutigem Treffer. Gezählt werden Album- und
     Gastrollen (ein Duett zählt beim Werk, auf dem es liegt).
  2. Werk über den Albumtitel ohne Zusätze (werke.titel_schluessel).
  3. Sonst über den Titel – nur, wenn er bei genau EINEM Werk des
     Künstlers liegt. Nicht zuordenbare Scrobbles zählen nicht.
"""
import time

import kuenstler_extern
import lesemodell
import werke


def _stand(con, schluessel, wert=None):
    if wert is None:
        z = con.execute("SELECT wert FROM hoeren_stand WHERE schluessel=?", (schluessel,)).fetchone()
        return z[0] if z else None
    con.execute("INSERT INTO hoeren_stand(schluessel, wert) VALUES (?,?) "
                "ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert", (schluessel, str(wert)))


def _seite_lesen(d):
    """recenttracks-Antwort -> ([(zeit, artist, album, titel)], seiten)."""
    rt = (d or {}).get("recenttracks") or {}
    roh = rt.get("track") or []
    if isinstance(roh, dict):
        roh = [roh]
    aus = []
    for t in roh:
        if (t.get("@attr") or {}).get("nowplaying"):
            continue
        try:
            zeit = int((t.get("date") or {}).get("uts"))
        except (TypeError, ValueError):
            continue
        artist = (t.get("artist") or {}).get("#text") or (t.get("artist") or {}).get("name") or ""
        album = (t.get("album") or {}).get("#text") or ""
        titel = t.get("name") or ""
        if artist and titel:
            aus.append((zeit, artist, album, titel))
    try:
        seiten = int((rt.get("@attr") or {}).get("totalPages") or 0)
    except (TypeError, ValueError):
        seiten = 0
    return aus, seiten


def abrufen(con, abrufer, benutzer, hoechstens_seiten=None, melden=print):
    """Holt fehlende Scrobbles. Gibt die Zahl neuer Einträge zurück."""
    neu = 0
    seiten_gesamt = 0

    def lauf(**grenze):
        nonlocal neu, seiten_gesamt
        seite = 1
        while True:
            if hoechstens_seiten and seiten_gesamt >= hoechstens_seiten:
                return False
            d, fehler = abrufer.rufe(method="user.getRecentTracks", user=benutzer,
                                     limit="200", page=str(seite), **grenze)
            if d is None:
                raise RuntimeError(fehler or "Last.fm nicht erreichbar")
            eintraege, seiten = _seite_lesen(d)
            seiten_gesamt += 1
            with con:
                vorher = con.total_changes
                con.executemany("INSERT OR IGNORE INTO hoeren(zeit, artist, album, titel, konto) "
                                "VALUES (?,?,?,?,?)", [e + (benutzer,) for e in eintraege])
                neu += con.total_changes - vorher
            if seite % 25 == 0:
                melde = "  Seite %d/%d, %d neu" % (seite, seiten, neu)
                melden(melde)
            if not eintraege or seite >= seiten:
                return True
            seite += 1

    # Grenzen je Konto (Spalte konto), damit zwei Konten sich nicht stören
    def grenze(fn):
        return con.execute("SELECT %s(zeit) FROM hoeren WHERE konto=?" % fn, (benutzer,)).fetchone()[0]

    fertig_schl = "erstlauf_fertig:" + benutzer
    if _stand(con, fertig_schl) != "1":
        aelteste = grenze("min")
        if lauf(**({"to": str(aelteste - 1)} if aelteste else {})):
            with con:
                _stand(con, fertig_schl, 1)
    if _stand(con, fertig_schl) == "1":
        juengste = grenze("max")
        if juengste:
            lauf(**{"from": str(juengste + 1)})
    return neu


def zuordnen(con):
    """werk_hoeren neu berechnen. Gibt Statistik zurück."""
    # Künstler -> Werke (Album- und Gastrolle)
    werke_von = {}
    for kid, wid in con.execute(
            "SELECT DISTINCT ak.kuenstler_id, aw.werk_id FROM album_kuenstler ak "
            "JOIN album_werk aw ON aw.album_id = ak.album_id WHERE ak.rolle IN ('album', 'gast')"):
        werke_von.setdefault(kid, set()).add(wid)
    streng, locker = {}, {}
    for kid, name, schl in con.execute("SELECT id, name, schluessel FROM kuenstler"):
        if kid in werke_von:
            streng[schl] = kid
            locker.setdefault(kuenstler_extern.lose(name), []).append(kid)
    titel_von = {}           # werk -> Titel-Schlüssel der Alben
    for wid, album in con.execute(
            "SELECT aw.werk_id, a.album FROM album_werk aw JOIN album a ON a.id = aw.album_id"):
        titel_von.setdefault(wid, set()).add(werke.titel_schluessel(album))
    stuecke_von = {}         # werk -> Titel-Schlüssel der Tracks
    for wid, titel in con.execute(
            "SELECT aw.werk_id, t.titel FROM album_werk aw JOIN track t ON t.album_id = aw.album_id"):
        stuecke_von.setdefault(wid, set()).add(kuenstler_extern.titel_schluessel(titel))

    zaehler, zuletzt = {}, {}
    gesamt = zugeordnet = 0
    cache = {}
    for artist, album, titel, n, juengste in con.execute(
            "SELECT artist, album, titel, count(*), max(zeit) FROM hoeren GROUP BY artist, album, titel"):
        gesamt += n
        k = cache.get(artist)
        if k is None and artist not in cache:
            k = streng.get(lesemodell.schluessel(artist))
            if k is None:
                kand = locker.get(kuenstler_extern.lose(artist)) or []
                k = kand[0] if len(kand) == 1 else None
            cache[artist] = k
        if k is None:
            continue
        kandidaten = werke_von.get(k, set())
        ak = werke.titel_schluessel(album) if album else ""
        treffer = [w for w in kandidaten if ak and ak in titel_von.get(w, ())]
        if len(treffer) != 1:
            ts = kuenstler_extern.titel_schluessel(titel)
            treffer = [w for w in kandidaten if ts and ts in stuecke_von.get(w, ())]
        if len(treffer) != 1:
            continue
        w = treffer[0]
        zaehler[w] = zaehler.get(w, 0) + n
        zuletzt[w] = max(zuletzt.get(w, 0), juengste)
        zugeordnet += n
    con.execute("DELETE FROM werk_hoeren")
    con.executemany("INSERT INTO werk_hoeren(werk_id, anzahl, zuletzt) VALUES (?,?,?)",
                    [(w, n, zuletzt[w]) for w, n in zaehler.items()])
    return {"scrobbles": gesamt, "zugeordnet": zugeordnet, "werke": len(zaehler),
            "quote": round(100.0 * zugeordnet / gesamt, 1) if gesamt else 0.0,
            "stand": time.strftime("%F %T")}
