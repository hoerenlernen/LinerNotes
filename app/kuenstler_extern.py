# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
kuenstler_extern.py – Last.fm je Kuenstler: aehnliche Kuenstler, Top-Songs.

Abruf (bin/kuenstler-lastfm.py, im Pflegelauf mit Anreicherung):
  artist.getSimilar   -> kuenstler_extern(quelle='lastfm_aehnlich')
  artist.getTopTracks -> kuenstler_extern(quelle='lastfm_top')
Cache in liner.db: ok 30 Tage, leer 7 Tage, Fehler 1 Tag. Hoechstens 4
Anfragen je Sekunde, Wiederholung mit wachsender Pause bei 429/5xx und bei
Last.fm-Fehler 29 (Rate-Limit). Nur Kuenstler mit eigener Seite (Rolle
album), die mit den meisten Alben zuerst.

Auswertung (beim Lesen der Kuenstlerseite, nur lesend):
  aehnliche()  - nur Kuenstler, die in der Bibliothek eine Seite haben,
                 Reihenfolge nach Last.fm-match.
  top_songs()  - nur Titel, die beim Kuenstler in der Bibliothek liegen;
                 je Titel die beste Fassung (Studio vor Live/Compilation,
                 dann hoehere Aufloesung, dann aelteres Originaljahr).
Ohne LASTFM_API_KEY gibt es keine Daten - die Zeilen entfallen.

Namensgleichheit: Last.fm wird ueber den NAMEN gefragt (ohne autocorrect).
Ein gleichnamiger anderer Kuenstler ist moeglich ("M", "Heatwave", "Grego").
Darum werden die Daten nur gezeigt, wenn Last.fm-Top-Songs tatsaechlich beim
Kuenstler in der Bibliothek liegen (Bestaetigung): sonst einer; bei
Ein-Wort-Namen zwei, ausser der Kuenstler hat weniger als fuenf Titel; bei
sehr kurzen Namen ("M", "U2", "T.I.") immer drei. Lieber nichts als etwas
Falsches.
Sauber wird es erst mit den MusicBrainz-IDs (Phase 2).

Die Texte stammen von Last.fm und werden so ausgewiesen (`quelle`).
"""
import json
import random
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import katalog
import lesemodell

API = "https://ws.audioscrobbler.com/2.0/"
QUELLEN = ("lastfm_aehnlich", "lastfm_top")
GUELTIG = {"ok": 30 * 86400, "leer": 7 * 86400, "fehler": 86400}
ANZAHL = 50


# ------------------------------------------------------------ Normalisieren
def lose(name):
    """Lockerer Vergleich fuer Last.fm-Namen: ohne Akzente, & = and, ohne
    fuehrendes "The", nur Buchstaben/Ziffern. Nur genutzt, wenn der strenge
    Schluessel nichts findet UND das Ergebnis eindeutig ist."""
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"^the\s+", "", s.strip())
    return re.sub(r"[^a-z0-9]+", "", s)


_TITEL_ZUSATZ = re.compile(
    r"\s*[\(\[][^\)\]]*(remaster|version|mix|edit|mono|stereo|live|demo|take|bonus|"
    r"feat\.?|ft\.|with |single|deluxe|explicit)[^\)\]]*[\)\]]"
    r"|\s+-\s+.*(remaster|version|mix|edit|mono|stereo|live|demo|single).*$", re.I)


def titel_schluessel(titel):
    s = _TITEL_ZUSATZ.sub("", titel or "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "", s)


# ------------------------------------------------------------ Abruf
class Abrufer:
    def __init__(self, api_key, user_agent="LinerNotes", pause=0.25, versuche=4,
                 oeffnen=None, schlafen=time.sleep):
        self.key = api_key
        self.ua = user_agent
        self.pause = pause
        self.versuche = versuche
        self._oeffnen = oeffnen or self._http
        self._schlafen = schlafen
        self._letzte = 0.0
        self.anfragen = 0

    def _http(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": self.ua})
        with urllib.request.urlopen(req, timeout=20) as f:
            return json.loads(f.read().decode("utf-8"))

    def rufe(self, **parameter):
        """Allgemeiner GET mit Drossel und Wiederholung -> (daten, fehler).
        Last.fm-Fehler 6 ("nicht gefunden") gibt ({}, None)."""
        url = API + "?" + urllib.parse.urlencode(
            dict(parameter, api_key=self.key, format="json"))
        letzter = None
        for n in range(self.versuche):
            warte = self.pause - (time.time() - self._letzte)
            if warte > 0:
                self._schlafen(warte)
            self._letzte = time.time()
            self.anfragen += 1
            try:
                d = self._oeffnen(url)
            except urllib.error.HTTPError as e:
                letzter = "HTTP %s" % e.code
                if e.code in (429, 500, 502, 503, 504) and n < self.versuche - 1:
                    self._schlafen(2 ** n + random.random())
                    continue
                return None, letzter
            except Exception as e:
                letzter = str(e)[:200]
                if n < self.versuche - 1:
                    self._schlafen(2 ** n + random.random())
                    continue
                return None, letzter
            if isinstance(d, dict) and d.get("error"):
                if d["error"] == 6:
                    return {}, None
                letzter = "Last.fm %s: %s" % (d.get("error"), d.get("message"))
                if d["error"] in (8, 11, 16, 29) and n < self.versuche - 1:
                    self._schlafen(2 ** n + random.random())
                    continue
                return None, letzter
            return d, None
        return None, letzter

    def hole(self, methode, artist):
        """-> (status, daten). status ok | leer | fehler."""
        url = API + "?" + urllib.parse.urlencode(
            {"method": methode, "artist": artist, "api_key": self.key,
             "format": "json", "autocorrect": "0", "limit": str(ANZAHL)})
        letzter = None
        for n in range(self.versuche):
            warte = self.pause - (time.time() - self._letzte)
            if warte > 0:
                self._schlafen(warte)
            self._letzte = time.time()
            self.anfragen += 1
            try:
                d = self._oeffnen(url)
            except urllib.error.HTTPError as e:
                letzter = "HTTP %s" % e.code
                if e.code in (429, 500, 502, 503, 504) and n < self.versuche - 1:
                    self._schlafen(2 ** n + random.random())
                    continue
                return "fehler", {"grund": letzter}
            except Exception as e:
                letzter = str(e)[:200]
                if n < self.versuche - 1:
                    self._schlafen(2 ** n + random.random())
                    continue
                return "fehler", {"grund": letzter}
            if isinstance(d, dict) and d.get("error"):
                if d["error"] == 6:                     # Kuenstler unbekannt
                    return "leer", None
                letzter = "Last.fm %s: %s" % (d.get("error"), d.get("message"))
                if d["error"] in (8, 11, 16, 29) and n < self.versuche - 1:
                    self._schlafen(2 ** n + random.random())
                    continue
                return "fehler", {"grund": letzter}
            return auswerten(methode, d)
        return "fehler", {"grund": letzter}


def auswerten(methode, d):
    """Last.fm-Antwort -> (status, schlanke Daten)."""
    if methode == "artist.getSimilar":
        roh = ((d or {}).get("similarartists") or {}).get("artist") or []
        if isinstance(roh, dict):
            roh = [roh]
        aus = []
        for a in roh:
            try:
                aus.append({"name": a.get("name"), "match": round(float(a.get("match") or 0), 4),
                            "mbid": a.get("mbid") or None})
            except (TypeError, ValueError):
                continue
        aus = [a for a in aus if a["name"]]
        return ("ok", aus) if aus else ("leer", None)
    roh = ((d or {}).get("toptracks") or {}).get("track") or []
    if isinstance(roh, dict):
        roh = [roh]
    aus = []
    for i, t in enumerate(roh):
        rang = ((t.get("@attr") or {}).get("rank")) or i + 1
        try:
            aus.append({"titel": t.get("name"), "rang": int(rang),
                        "playcount": int(t.get("playcount") or 0)})
        except (TypeError, ValueError):
            continue
    aus = [t for t in aus if t["titel"]]
    return ("ok", aus) if aus else ("leer", None)


def kurz(name):
    """Hoechstens zwei Buchstaben/Ziffern ("M", "-M-", "U2", "The xx"): dort
    ist eine Verwechslung bei Last.fm am wahrscheinlichsten -> strengste
    Bestaetigung. Ganz ohne Buchstaben/Ziffern wird nicht gefragt."""
    return len(lose(name)) <= 2


def faellig(con, jetzt=None, hoechstens=None):
    """Kuenstler mit Seite, deren Daten fehlen oder abgelaufen sind:
    [(kuenstler_id, name, [quellen])], meiste Alben zuerst."""
    jetzt = jetzt or time.time()
    stand = {}
    for kid, quelle, status, geholt in con.execute(
            "SELECT kuenstler_id, quelle, status, geholt_am FROM kuenstler_extern"):
        stand[(kid, quelle)] = (status, geholt)
    aus = []
    for kid, name, _ in con.execute(
            "SELECT k.id, k.name, count(*) n FROM kuenstler k "
            "JOIN album_kuenstler ak ON ak.kuenstler_id = k.id AND ak.rolle = 'album' "
            "GROUP BY k.id ORDER BY n DESC, k.sortname"):
        if not lose(name):
            continue
        offen = []
        for q in QUELLEN:
            s = stand.get((kid, q))
            if not s or jetzt - s[1] > GUELTIG.get(s[0], 86400):
                offen.append(q)
        if offen:
            aus.append((kid, name, offen))
        if hoechstens and len(aus) >= hoechstens:
            break
    return aus


def speichern(con, kid, quelle, status, daten, jetzt=None):
    con.execute(
        "INSERT INTO kuenstler_extern(kuenstler_id, quelle, status, geholt_am, daten) "
        "VALUES (?,?,?,?,?) ON CONFLICT(kuenstler_id, quelle) DO UPDATE SET "
        "status=excluded.status, geholt_am=excluded.geholt_am, daten=excluded.daten",
        (kid, quelle, status, jetzt or time.time(),
         json.dumps(daten, ensure_ascii=False) if daten is not None else None))


# ------------------------------------------------------------ Auswertung
def _daten(con, kid, quelle):
    z = con.execute("SELECT status, daten FROM kuenstler_extern WHERE kuenstler_id=? "
                    "AND quelle=?", (kid, quelle)).fetchone()
    if not z or z[0] != "ok" or not z[1]:
        return None
    try:
        return json.loads(z[1])
    except ValueError:
        return None


def _seiten_index(con):
    """Kuenstler mit Seite: strenger und lockerer Schluessel -> [ids]."""
    streng, locker = {}, {}
    for kid, name, schl in con.execute(
            "SELECT DISTINCT k.id, k.name, k.schluessel FROM kuenstler k "
            "JOIN album_kuenstler ak ON ak.kuenstler_id = k.id AND ak.rolle = 'album'"):
        streng[schl] = (kid, name)
        locker.setdefault(lose(name), []).append((kid, name))
    return streng, locker


def aehnliche(con, kid, grenze=12, index=None):
    liste = _daten(con, kid, "lastfm_aehnlich")
    if not liste:
        return []
    streng, locker = index or _seiten_index(con)
    aus, gesehen = [], {kid}
    for a in liste:
        treffer = streng.get(lesemodell.schluessel(a["name"]))
        if not treffer:
            kandidaten = locker.get(lose(a["name"])) or []
            treffer = kandidaten[0] if len(kandidaten) == 1 else None
        if treffer and treffer[0] not in gesehen:
            gesehen.add(treffer[0])
            aus.append({"id": treffer[0], "name": treffer[1], "match": a.get("match"),
                        "quelle": "Last.fm"})
            if len(aus) >= grenze:
                break
    return aus


_TYP_RANG = {"studio": 0, "ep_single": 1, "soundtrack": 2, "live": 3, "compilation": 4, "sonstiges": 5}


def _top_treffer(con, kid):
    """-> (Treffer in Last.fm-Rangfolge, Anzahl Bibliothekstitel des Kuenstlers)."""
    liste = _daten(con, kid, "lastfm_top")
    if not liste:
        return [], 0
    # Alle Titel der Alben, auf denen der Kuenstler Album- oder Gastkuenstler ist
    fassungen = {}
    zeilen = con.execute(
        "SELECT t.titel, t.disc, t.nr, t.dauer_s, t.bits, t.samplerate, a.id, a.album, "
        "a.jahr, a.tags_json, ak.rolle FROM album_kuenstler ak "
        "JOIN album a ON a.id = ak.album_id JOIN track t ON t.album_id = a.id "
        "WHERE ak.kuenstler_id = ? AND ak.rolle IN ('album', 'gast')", (kid,)).fetchall()
    sampler = katalog._sampler_ids(con, list({z[6] for z in zeilen}))
    for titel, disc, nr, dauer, bits, rate, aid, album, jahr, tj, rolle in zeilen:
        k = titel_schluessel(titel)
        if not k:
            continue
        typ, _ = katalog.albumtyp(album, aid in sampler)
        oj = katalog._originaljahr(katalog._tags(tj), jahr)
        guete = (0 if rolle == "album" else 1, _TYP_RANG.get(typ, 9),
                 -((bits or 0) * (rate or 0)), oj or 9999, aid)
        bisher = fassungen.get(k)
        if not bisher or guete < bisher[0]:
            fassungen[k] = (guete, {"titel": titel, "album_id": aid, "album": album,
                                    "disc": disc or 1, "nr": nr, "dauer_s": dauer, "typ": typ})
    aus, gesehen = [], set()
    for t in sorted(liste, key=lambda x: x.get("rang") or 999):
        k = titel_schluessel(t["titel"])
        if k in fassungen and k not in gesehen:
            gesehen.add(k)
            eintrag = dict(fassungen[k][1])
            eintrag.update({"rang": t.get("rang"), "playcount": t.get("playcount"),
                            "quelle": "Last.fm"})
            aus.append(eintrag)
    return aus, len(fassungen)


def bestaetigt(name, treffer, titel_in_bibliothek):
    """Gehoeren die Last.fm-Daten zu DIESEM Kuenstler? Belegt durch
    Top-Songs, die in der Bibliothek beim Kuenstler liegen."""
    if not lose(name):
        return False
    if kurz(name):
        noetig = 3
    elif len((name or "").split()) == 1 and titel_in_bibliothek >= 5:
        noetig = 2
    else:
        noetig = 1
    return len(treffer) >= noetig


def top_songs(con, kid, grenze=10, name=None):
    treffer, n = _top_treffer(con, kid)
    if name is not None and not bestaetigt(name, treffer, n):
        return []
    return treffer[:grenze]


def fuer_seite(con, kid, name):
    """Beide Zeilen fuer die Kuenstlerseite - oder keine, wenn nicht bestaetigt."""
    treffer, n = _top_treffer(con, kid)
    if not bestaetigt(name, treffer, n):
        return {"aehnlich": [], "top_songs": [], "lastfm_bestaetigt": False}
    return {"aehnlich": aehnliche(con, kid), "top_songs": treffer[:10],
            "lastfm_bestaetigt": True}
