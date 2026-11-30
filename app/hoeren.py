# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
hoeren.py – Hörhistorie, gezählt je Werk.

Quelle der Hörzahlen: LINER_HOERDATEN = lastfm | listenbrainz | lokal
(genau EINE; Standard lokal). Last.fm und ListenBrainz enthalten dieselben
Wiedergaben, wenn an beide gescrobbelt wird - zusammengezählt stünde alles
doppelt. Abgerufen werden darf beides (zum Vergleich), gezählt wird nur die
gewählte Quelle. „lokal" sind die eigenen Wiedergaben des Servers (Tabelle
scrobble, also nur der Linn).

Mehrere Konten je Dienst (LASTFM_BENUTZER mit Komma, z. B. ein altes und
das heutige) werden zusammengezählt; jedes hat seinen eigenen Erstlauf.
Zeilen in `hoeren` tragen das Konto als "lastfm:<name>" bzw.
"listenbrainz:<name>".

Die Last.fm-Historie ist nicht vollständig: vom 26.03. bis 18.09.2026 stand
das Scrobbeln still (siehe Doku).

Abruf (bin/lastfm-verlauf.py, im Pflegelauf):
  - Erstlauf rückwärts, fortsetzbar: ein Abbruch verliert nichts, der
    nächste Lauf macht beim ältesten Stand weiter. Ist das Ende erreicht,
    wird das vermerkt.
  - Danach nur noch Neues.

Zuordnung:
  0. Aufnahme-MBID (ListenBrainz, eigene Scrobbles), wenn sie genau bei
     einem Werk liegt (Tag musicbrainz_trackid).
  1. Künstler: strenger Schlüssel (wie im Lesemodell), sonst lockerer
     Schlüssel nur bei eindeutigem Treffer. Gezählt werden Album- und
     Gastrollen (ein Duett zählt beim Werk, auf dem es liegt).
  2. Werk über den Albumtitel ohne Zusätze (werke.titel_schluessel).
  3. Sonst über den Titel – nur, wenn er bei genau EINEM Werk des
     Künstlers liegt. Nicht zuordenbare Wiedergaben zählen nicht.
"""
import json
import os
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


QUELLEN = ("lastfm", "listenbrainz", "lokal")


def quelle_aus_umgebung():
    q = (os.environ.get("LINER_HOERDATEN") or "lokal").strip().lower()
    return q if q in QUELLEN else "lokal"


def abrufen(con, abrufer, benutzer, hoechstens_seiten=None, melden=print):
    """Holt fehlende Last.fm-Scrobbles. Gibt die Zahl neuer Einträge zurück."""
    konto = "lastfm:" + benutzer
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
                                "VALUES (?,?,?,?,?)", [e + (konto,) for e in eintraege])
                neu += con.total_changes - vorher
            if seite % 25 == 0:
                melde = "  Seite %d/%d, %d neu" % (seite, seiten, neu)
                melden(melde)
            if not eintraege or seite >= seiten:
                return True
            seite += 1

    # Grenzen je Konto (Spalte konto), damit zwei Konten sich nicht stören
    def grenze(fn):
        return con.execute("SELECT %s(zeit) FROM hoeren WHERE konto=?" % fn, (konto,)).fetchone()[0]

    fertig_schl = "erstlauf_fertig:" + konto
    if _stand(con, fertig_schl) != "1":
        aelteste = grenze("min")
        if lauf(**({"to": str(aelteste - 1)} if aelteste else {})):
            with con:
                _stand(con, fertig_schl, 1)
    if _stand(con, fertig_schl) == "1":
        juengste = grenze("max")
        if juengste:
            lauf(**{"from": str(juengste + 1)})
    with con:
        _stand(con, "abgleich:" + konto, int(time.time()))
    return neu


# ---------------------------------------------------------------- ListenBrainz

def _lb_lesen(d):
    """listens-Antwort -> [(zeit, artist, album, titel, mbid)]"""
    aus = []
    for l in ((d or {}).get("payload") or {}).get("listens") or []:
        m = l.get("track_metadata") or {}
        try:
            zeit = int(l.get("listened_at"))
        except (TypeError, ValueError):
            continue
        artist, titel = m.get("artist_name") or "", m.get("track_name") or ""
        mbid = ((m.get("mbid_mapping") or {}).get("recording_mbid")
                or (m.get("additional_info") or {}).get("recording_mbid") or None)
        if artist and titel:
            aus.append((zeit, artist, m.get("release_name") or "", titel, mbid))
    return aus


def lb_abrufen(con, holen, benutzer, hoechstens_seiten=None, melden=print):
    """ListenBrainz-Verlauf holen. `holen(pfad, **params)` -> JSON (oder
    wirft). Immer rückwärts über max_ts (unabhängig davon, wie der Dienst
    min_ts sortiert): Erstlauf ab dem ältesten Stand bis zum Anfang, danach
    von jetzt zurück bis zum jüngsten Stand."""
    konto = "listenbrainz:" + benutzer
    neu = seiten = 0
    fertig_schl = "erstlauf_fertig:" + konto

    def grenze(fn):
        return con.execute("SELECT %s(zeit) FROM hoeren WHERE konto=?" % fn, (konto,)).fetchone()[0]

    def lauf(bis, stopp):
        """Rückwärts ab `bis` (exklusiv); stoppt bei Zeiten <= stopp."""
        nonlocal neu, seiten
        while True:
            if hoechstens_seiten and seiten >= hoechstens_seiten:
                return False
            p = {"count": "1000"}
            if bis:
                p["max_ts"] = str(bis)
            eintraege = _lb_lesen(holen("/1/user/%s/listens" % benutzer, **p))
            seiten += 1
            if stopp is not None:
                eintraege = [e for e in eintraege if e[0] > stopp]
            if eintraege:
                with con:
                    vorher = con.total_changes
                    con.executemany("INSERT OR IGNORE INTO hoeren(zeit, artist, album, titel, mbid, konto) "
                                    "VALUES (?,?,?,?,?,?)", [e + (konto,) for e in eintraege])
                    neu += con.total_changes - vorher
            if seiten % 20 == 0:
                melden("  Seite %d, %d neu" % (seiten, neu))
            if not eintraege:
                return True
            bis = min(e[0] for e in eintraege)

    if _stand(con, fertig_schl) != "1":
        if lauf(grenze("min"), None):
            with con:
                _stand(con, fertig_schl, 1)
    elif grenze("max"):
        lauf(None, grenze("max"))
    with con:
        _stand(con, "abgleich:" + konto, int(time.time()))
    return neu


def _wiedergaben(con, quelle):
    """(artist, album, titel, mbid, anzahl, juengste) der gewählten Quelle."""
    if quelle == "lokal":
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='scrobble'").fetchone():
            return []
        return con.execute("SELECT artist, coalesce(album, ''), titel, max(mbid), count(*), max(zeitstempel) "
                           "FROM scrobble GROUP BY artist, album, titel").fetchall()
    return con.execute("SELECT artist, album, titel, max(mbid), count(*), max(zeit) FROM hoeren "
                       "WHERE konto LIKE ? GROUP BY artist, album, titel", (quelle + ":%",)).fetchall()


def _werke_je_aufnahme(con):
    """Aufnahme-MBID (Tag musicbrainz_trackid) -> Werke."""
    aus = {}
    for mbid, wid in con.execute(
            "SELECT lower(json_extract(t.tags_json, '$.musicbrainz_trackid[0]')), aw.werk_id "
            "FROM track t JOIN album_werk aw ON aw.album_id = t.album_id "
            "WHERE json_extract(t.tags_json, '$.musicbrainz_trackid[0]') IS NOT NULL"):
        aus.setdefault(mbid, set()).add(wid)
    return aus


def zuordnen(con, quelle=None):
    """werk_hoeren aus der gewählten Quelle neu berechnen. Gibt Statistik zurück."""
    quelle = quelle or quelle_aus_umgebung()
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

    je_aufnahme = _werke_je_aufnahme(con)

    zaehler, zuletzt = {}, {}
    gesamt = zugeordnet = ueber_mbid = 0
    cache = {}
    for artist, album, titel, mbid, n, juengste in _wiedergaben(con, quelle):
        gesamt += n
        w = je_aufnahme.get((mbid or "").lower()) or ()
        if len(w) == 1:
            w = next(iter(w))
            zaehler[w] = zaehler.get(w, 0) + n
            zuletzt[w] = max(zuletzt.get(w, 0), juengste)
            zugeordnet += n
            ueber_mbid += n
            continue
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
    r = {"quelle": quelle, "scrobbles": gesamt, "zugeordnet": zugeordnet, "ueber_mbid": ueber_mbid,
         "werke": len(zaehler), "quote": round(100.0 * zugeordnet / gesamt, 1) if gesamt else 0.0,
         "stand": int(time.time())}
    _stand(con, "zuordnung", json.dumps(r))
    return r


def status(con):
    """Für die Einstellungen: Quelle, Konten mit letztem Abgleich, Quote."""
    quelle = quelle_aus_umgebung()
    try:
        z = json.loads(_stand(con, "zuordnung") or "{}")
    except ValueError:
        z = {}
    if z.get("quelle") != quelle:
        z = {}                                  # Zahl stammt aus einer anderen Quelle
    konten = []
    for konto, n in con.execute("SELECT konto, count(*) FROM hoeren GROUP BY konto ORDER BY konto"):
        st = _stand(con, "abgleich:" + konto)
        konten.append({"konto": konto, "wiedergaben": n, "gezaehlt": konto.startswith(quelle + ":"),
                       "abgeglichen": int(st) if st else None})
    return {"quelle": quelle, "konten": konten, "quote": z.get("quote"), "zugeordnet": z.get("zugeordnet"),
            "wiedergaben": z.get("scrobbles"), "werke": z.get("werke"), "zugeordnet_am": z.get("stand")}
