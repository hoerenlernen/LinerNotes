# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""Scrobbeln an Last.fm und ListenBrainz - fuer alles, was der Linn spielt.

Ziele: LINER_SCROBBELN_AN=lastfm,listenbrainz (beliebig viele, leer = aus;
nicht gesetzt = lastfm wie bisher). Jede Wiedergabe steht EINMAL in der
Tabelle `scrobble`, je Ziel gibt es eine Zeile in `scrobble_versand` mit
eigenem Stand und eigenen Wiederholungen: faellt ListenBrainz aus, wartet
nur dieser Teil, Last.fm geht weiter. Ein Ziel ohne Zugang sammelt nur -
sobald der Zugang da ist, wird nachgesendet.

Gezaehlt (Hoerzahlen) wird NICHT hier, sondern aus genau einer Quelle
(LINER_HOERDATEN, siehe hoeren.py) - sonst stuende jede Wiedergabe doppelt.

Warum dieser Dienst das tut und nicht Navidrome: Navidrome scrobbelt nur,
was durch seine eigenen Clients laeuft (Feishin, play:sub, Amperfy). Der
Hauptweg - Linn ueber Kazoo und MinimServer - kommt dort nie vorbei. Ohne
diesen Baustein besteht das Last.fm-Profil aus einer kleinen, schiefen
Stichprobe, und Empfehlungen, die darauf beruhen, taugen nichts.

Zugang: Der Session-Key gehoert zu GENAU dem ApiKey/Secret-Paar, mit dem
er erzeugt wurde (hier: der Zugang, den Navidrome benutzt). Mit einem
anderen Key ist er ungueltig - darum liegen drei getrennte Werte in der
Umgebung: LASTFM_SCROBBLE_KEY, LASTFM_SCROBBLE_SECRET,
LASTFM_SESSION_KEY.

Wann ein Titel zaehlt (Last.fm-Regel, hier bewusst genauso):
  - Laufzeit mindestens 30 Sekunden
  - gehoert mindestens die Haelfte, oder mindestens 4 Minuten

Gemessen wird an der Abspielposition des Linn, nicht an der Wanduhr.
Damit zaehlt eine halbe Stunde Pause nicht als Hoeren, und ein Sprung
nach vorn taeuscht nichts vor.

Fehlgeschlagene Sendungen bleiben in der Warteschlange und werden beim
naechsten Durchgang erneut versucht. Nichts geht verloren, wenn Last.fm
kurz nicht erreichbar ist oder der Dienst neu startet.
"""

import hashlib
import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

from roon import ist_roon_quelle

log = logging.getLogger("liner.scrobbeln")

ENDPUNKT = "https://ws.audioscrobbler.com/2.0/"

# Last.fm nimmt bis zu 50 Scrobbles pro Anfrage.
STAPEL = 50

# Schwellen der Last.fm-Regel.
MINDESTLAUFZEIT = 30
SPAETESTENS_NACH = 240

SCHEMA = """
CREATE TABLE IF NOT EXISTS scrobble (
  id             INTEGER PRIMARY KEY,
  artist         TEXT NOT NULL,
  titel          TEXT NOT NULL,
  album          TEXT,
  albumkuenstler TEXT,
  dauer_s        INTEGER,
  tracknummer    INTEGER,
  mbid           TEXT,
  zeitstempel    INTEGER NOT NULL,
  gesendet       INTEGER NOT NULL DEFAULT 0,
  versuche       INTEGER NOT NULL DEFAULT 0,
  fehler         TEXT,
  quelle         TEXT,
  UNIQUE(artist, titel, zeitstempel)
);
CREATE INDEX IF NOT EXISTS i_scrobble_offen
  ON scrobble(gesendet, zeitstempel);
CREATE TABLE IF NOT EXISTS scrobble_versand (
  scrobble_id  INTEGER NOT NULL,
  ziel         TEXT NOT NULL,
  erledigt     INTEGER NOT NULL DEFAULT 0,
  versuche     INTEGER NOT NULL DEFAULT 0,
  fehler       TEXT,
  gesendet_um  INTEGER,
  PRIMARY KEY (scrobble_id, ziel)
);
CREATE INDEX IF NOT EXISTS i_versand_offen ON scrobble_versand(ziel, erledigt);
"""

# Spalten, die nach der ersten Fassung dazukamen (MBIDs fuer ListenBrainz).
SPALTEN_SPAETER = (("release_mbid", "TEXT"), ("artist_mbids", "TEXT"))

LB_BASIS = "https://api.listenbrainz.org"
LB_STAPEL = 100              # ListenBrainz nimmt bis 1000 je Anfrage
MAX_VERSUCHE = 12
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


# --------------------------------------------------------------------------
# Last.fm-Protokoll
# --------------------------------------------------------------------------

class Zugang:
    """Die drei Werte, die eine Sendung unterschreiben."""

    def __init__(self, key=None, secret=None, session=None):
        self.key = key or os.environ.get("LASTFM_SCROBBLE_KEY", "")
        self.secret = secret or os.environ.get("LASTFM_SCROBBLE_SECRET", "")
        self.session = session or os.environ.get("LASTFM_SESSION_KEY", "")

    @property
    def vollstaendig(self):
        return bool(self.key and self.secret and self.session)


def _unterschreiben(felder, secret):
    """Last.fm-Signatur: alle Felder nach Namen sortiert aneinander, dann
    das Secret anhaengen, dann md5. `format` und `callback` bleiben aussen
    vor - so steht es in der Schnittstellenbeschreibung."""
    roh = "".join(k + str(felder[k]) for k in sorted(felder)
                  if k not in ("format", "callback"))
    return hashlib.md5((roh + secret).encode("utf-8")).hexdigest()


def _senden(methode, zugang, felder, timeout=25):
    felder = dict(felder)
    felder["method"] = methode
    felder["api_key"] = zugang.key
    felder["sk"] = zugang.session
    felder["api_sig"] = _unterschreiben(felder, zugang.secret)
    felder["format"] = "json"
    daten = urllib.parse.urlencode(
        {k: v for k, v in felder.items() if v not in (None, "")}).encode("utf-8")
    anfrage = urllib.request.Request(
        ENDPUNKT, data=daten,
        headers={"User-Agent": "liner-notes/1.0 (+lokal)"})
    with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:
        return json.loads(antwort.read().decode("utf-8"))


def jetzt_melden(zugang, artist, titel, album=None, dauer_s=None):
    """„Läuft gerade" - kein Scrobble, nur die Anzeige auf Last.fm."""
    felder = {"artist": artist, "track": titel}
    if album:
        felder["album"] = album
    if dauer_s:
        felder["duration"] = int(dauer_s)
    return _senden("track.updateNowPlaying", zugang, felder)


def stapel_senden(zugang, eintraege):
    """Bis zu 50 Scrobbles in einer Anfrage.

    Rueckgabe: (angenommen, ignoriert, gruende) - `gruende` sammelt die
    Begruendungen, die Last.fm zu ignorierten Titeln mitschickt. Die sind
    aufschlussreich: Code 1 heisst „Kuenstler unbekannt", Code 3
    „Zeitstempel zu alt"."""
    felder = {}
    for i, e in enumerate(eintraege):
        felder["artist[%d]" % i] = e["artist"]
        felder["track[%d]" % i] = e["titel"]
        felder["timestamp[%d]" % i] = int(e["zeitstempel"])
        if e.get("album"):
            felder["album[%d]" % i] = e["album"]
        if e.get("albumkuenstler") and e["albumkuenstler"] != e["artist"]:
            felder["albumArtist[%d]" % i] = e["albumkuenstler"]
        if e.get("dauer_s"):
            felder["duration[%d]" % i] = int(e["dauer_s"])
        if e.get("tracknummer"):
            felder["trackNumber[%d]" % i] = int(e["tracknummer"])
        if e.get("mbid"):
            felder["mbid[%d]" % i] = e["mbid"]

    antwort = _senden("track.scrobble", zugang, felder)
    block = antwort.get("scrobbles") or {}
    attr = block.get("@attr") or {}
    angenommen = int(attr.get("accepted") or 0)
    ignoriert = int(attr.get("ignored") or 0)

    gruende = []
    liste = block.get("scrobble") or []
    if isinstance(liste, dict):
        liste = [liste]
    for s in liste:
        i = s.get("ignoredMessage") or {}
        if (i.get("code") or "0") != "0":
            gruende.append("%s: %s (Code %s)" % (
                (s.get("track") or {}).get("#text", "?"),
                i.get("#text") or "ohne Angabe", i.get("code")))
    return angenommen, ignoriert, gruende


# --------------------------------------------------------------------------
# ListenBrainz-Protokoll (Submit-API, Token im Kopf)
# --------------------------------------------------------------------------

class LBFehler(Exception):
    """Antwort von ListenBrainz mit HTTP-Status (400 = Eintrag ungueltig)."""

    def __init__(self, status, text):
        super().__init__("HTTP %s: %s" % (status, text[:160]))
        self.status = status


def _uuid(x):
    x = (x or "").strip().lower()
    return x if _UUID.match(x) else None


def lb_listen(e, mit_zeit=True):
    """Ein Eintrag der Warteschlange als ListenBrainz-Listen. MBIDs nur,
    wenn sie wie MBIDs aussehen - ein ungueltiger Wert laesst ListenBrainz
    die ganze Anfrage ablehnen."""
    info = {"submission_client": "Liner Notes", "media_player": "Linn"}
    if e.get("dauer_s"):
        info["duration_ms"] = int(e["dauer_s"]) * 1000
    if e.get("tracknummer"):
        info["tracknumber"] = int(e["tracknummer"])
    if _uuid(e.get("mbid")):
        info["recording_mbid"] = _uuid(e["mbid"])
    if _uuid(e.get("release_mbid")):
        info["release_mbid"] = _uuid(e["release_mbid"])
    kuenstler = [m for m in (_uuid(x) for x in (e.get("artist_mbids") or "").split(",")) if m]
    if kuenstler:
        info["artist_mbids"] = kuenstler
    meta = {"artist_name": e["artist"], "track_name": e["titel"], "additional_info": info}
    if e.get("album"):
        meta["release_name"] = e["album"]
    aus = {"track_metadata": meta}
    if mit_zeit:
        aus["listened_at"] = int(e["zeitstempel"])
    return aus


def lb_senden(token, art, listens, basis=LB_BASIS, timeout=25):
    """art: single | import | playing_now. Wirft LBFehler bei HTTP-Fehlern."""
    daten = json.dumps({"listen_type": art, "payload": listens}).encode("utf-8")
    anfrage = urllib.request.Request(
        basis.rstrip("/") + "/1/submit-listens", data=daten, method="POST",
        headers={"Authorization": "Token " + token, "Content-Type": "application/json",
                 "User-Agent": "liner-notes/1.0 (+lokal)"})
    try:
        with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:
            return json.loads(antwort.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as f:
        try:
            text = f.read().decode("utf-8", "replace")
        except Exception:
            text = ""
        raise LBFehler(f.code, text) from None


# --------------------------------------------------------------------------
# Ziele
# --------------------------------------------------------------------------

class LastfmZiel:
    name = "lastfm"
    stapel = STAPEL

    def __init__(self, zugang=None):
        self.zugang = zugang or Zugang()

    @property
    def bereit(self):
        return self.zugang.vollstaendig

    def jetzt(self, j):
        jetzt_melden(self.zugang, j["artist"], j["titel"], j.get("album"), j.get("dauer_s"))

    def senden(self, eintraege):
        """-> (angenommen, abgelehnt, gruende)"""
        return stapel_senden(self.zugang, eintraege)


class ListenbrainzZiel:
    name = "listenbrainz"
    stapel = LB_STAPEL

    def __init__(self, token=None, basis=None):
        self.token = (token if token is not None else os.environ.get("LISTENBRAINZ_TOKEN", "")).strip()
        self.basis = basis or os.environ.get("LISTENBRAINZ_URL", LB_BASIS)

    @property
    def bereit(self):
        return bool(self.token)

    def jetzt(self, j):
        lb_senden(self.token, "playing_now", [lb_listen(
            {"artist": j["artist"], "titel": j["titel"], "album": j.get("album"),
             "dauer_s": j.get("dauer_s")}, mit_zeit=False)], self.basis)

    def senden(self, eintraege):
        """Ganzer Stapel; lehnt ListenBrainz ihn als ungueltig ab (400),
        einzeln nachsenden, damit ein kaputter Eintrag nicht alle aufhaelt."""
        art = "single" if len(eintraege) == 1 else "import"
        try:
            lb_senden(self.token, art, [lb_listen(e) for e in eintraege], self.basis)
            return len(eintraege), 0, []
        except LBFehler as f:
            if f.status != 400:
                raise
            if len(eintraege) == 1:
                return 0, 1, ["%s: %s" % (eintraege[0]["titel"], f)]
        ok, nein, gruende = 0, 0, []
        for e in eintraege:
            a, i, g = self.senden([e])
            ok, nein, gruende = ok + a, nein + i, gruende + g
        return ok, nein, gruende


ZIELE = {"lastfm": LastfmZiel, "listenbrainz": ListenbrainzZiel}


def ziele_aus_umgebung():
    """LINER_SCROBBELN_AN lesen. Nicht gesetzt = lastfm (bisheriges
    Verhalten), leer = aus. Unbekannte Namen werden gemeldet, nicht geraten."""
    roh = os.environ.get("LINER_SCROBBELN_AN")
    if roh is None:
        roh = "lastfm"
    aus = []
    for n in [x.strip().lower() for x in roh.split(",") if x.strip()]:
        if n in ZIELE and n not in [z.name for z in aus]:
            aus.append(ZIELE[n]())
        elif n not in ZIELE:
            log.warning("LINER_SCROBBELN_AN: unbekanntes Ziel %r (bekannt: %s)", n, ", ".join(ZIELE))
    return aus


# --------------------------------------------------------------------------
# Beobachtung des laufenden Titels
# --------------------------------------------------------------------------

class Scrobbler:
    """Verfolgt den laufenden Titel und reiht faellige Scrobbles ein.

    `beobachten()` ist billig und macht keine Netzanfrage - es wird bei
    jeder Zustandsaenderung aufgerufen. Gesendet wird getrennt davon in
    `abschicken()`, das in einem eigenen Thread laufen darf.
    """

    def __init__(self, db_pfad, zugang=None, ziele=None):
        self.db_pfad = db_pfad
        if ziele is None:
            ziele = ziele_aus_umgebung()
            if zugang is not None:
                ziele = [LastfmZiel(zugang) if z.name == "lastfm" else z for z in ziele]
        self.ziele = list(ziele)
        self.aktuell = None
        self.jetzt_offen = None      # was noch als „läuft gerade" zu melden ist
        self.anlegen()

    @property
    def zugang(self):
        """Last.fm-Zugang (fuer Werkzeuge, die nur Last.fm kennen)."""
        for z in self.ziele:
            if z.name == "lastfm":
                return z.zugang
        return Zugang("", "", "")

    @property
    def bereit(self):
        return any(z.bereit for z in self.ziele)

    # -- Datenbank ---------------------------------------------------------

    def _con(self):
        con = sqlite3.connect(self.db_pfad, timeout=10)
        con.execute("PRAGMA journal_mode=WAL")
        return con

    def anlegen(self):
        try:
            with self._con() as con:
                con.executescript(SCHEMA)
                da = {r[1] for r in con.execute("PRAGMA table_info(scrobble)")}
                for spalte, typ in SPALTEN_SPAETER:
                    if spalte not in da:
                        con.execute("ALTER TABLE scrobble ADD COLUMN %s %s" % (spalte, typ))
                # Uebergang: was vor der Versandtabelle fuer Last.fm offen war,
                # bleibt fuer Last.fm offen. Gesendetes bekommt keine neuen Ziele -
                # die Vergangenheit kommt per Import, nicht per Nachsenden.
                if any(z.name == "lastfm" for z in self.ziele):
                    con.execute(
                        "INSERT OR IGNORE INTO scrobble_versand (scrobble_id, ziel, versuche, fehler)"
                        " SELECT id, 'lastfm', versuche, fehler FROM scrobble WHERE gesendet=0")
        except Exception as e:
            log.warning("Scrobble-Tabelle nicht anlegbar: %s", e)

    def _einreihen(self, eintrag, ziele=None):
        """Eine Wiedergabe einreihen - fuer jedes Ziel (oder nur `ziele`)."""
        namen = [z.name for z in self.ziele if ziele is None or z.name in ziele]
        try:
            with self._con() as con:
                cur = con.execute(
                    "INSERT OR IGNORE INTO scrobble (artist, titel, album,"
                    " albumkuenstler, dauer_s, tracknummer, mbid, release_mbid,"
                    " artist_mbids, zeitstempel, quelle) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (eintrag["artist"], eintrag["titel"], eintrag.get("album"),
                     eintrag.get("albumkuenstler"), eintrag.get("dauer_s"),
                     eintrag.get("tracknummer"), eintrag.get("mbid") or None,
                     eintrag.get("release_mbid") or None,
                     ",".join(eintrag.get("artist_mbids") or []) or None,
                     int(eintrag["zeitstempel"]), eintrag.get("quelle") or "linn"))
                if cur.rowcount:
                    con.executemany(
                        "INSERT OR IGNORE INTO scrobble_versand (scrobble_id, ziel) VALUES (?,?)",
                        [(cur.lastrowid, n) for n in namen])
            log.info("Scrobble eingereiht: %s - %s (%s)", eintrag["artist"], eintrag["titel"],
                     ", ".join(namen) or "kein Ziel")
            return True
        except Exception as e:
            log.warning("Scrobble nicht einreihbar: %s", e)
            return False

    # -- Beobachtung -------------------------------------------------------

    @staticmethod
    def _tracknummer(daten):
        try:
            return int(str(daten.get("tracknummer") or "").lstrip("0") or 0) or None
        except (TypeError, ValueError):
            return None

    def beobachten(self, daten):
        """Einen Messpunkt verarbeiten. Kein Netz, kein Blockieren."""
        if not daten:
            return
        # Roon scrobbelt selbst zu Last.fm. Ohne diese Ausnahme stuende
        # jeder ueber Roon gehoerte Titel doppelt dort (Absprache 2026-11-22).
        if ist_roon_quelle(daten.get("quelle")):
            self.aktuell = None
            return
        artist = (daten.get("artist") or "").strip()
        titel = (daten.get("titel") or "").strip()
        # Ohne Kuenstler und Titel nimmt Last.fm nichts an - Radio ohne
        # Metadaten, ein analoger Eingang, AirPlay ohne Angaben.
        if not artist or not titel:
            self.aktuell = None
            return

        zeit = daten.get("zeit") or {}
        position = zeit.get("position_s") or 0
        dauer = zeit.get("dauer_s") or 0
        # Wenn der Linn keine Laufzeit meldet, aus der Titelliste holen.
        if not dauer:
            for t in daten.get("tracks") or []:
                if (t.get("titel") or "").strip() == titel and t.get("dauer_s"):
                    dauer = int(t["dauer_s"])
                    break

        schluessel = (artist, titel, daten.get("album") or "")
        if not self.aktuell or self.aktuell["schluessel"] != schluessel:
            # Neuer Titel. Beginn zurueckrechnen, damit der Zeitstempel den
            # Anfang meint und nicht den Moment, in dem wir hinsehen.
            self.aktuell = {
                "schluessel": schluessel,
                "beginn": time.time() - min(position, dauer or position),
                "hoechste_position": position,
                "dauer": dauer,
                "gesendet": False,
                "daten": daten,
            }
            if daten.get("laeuft"):
                self.jetzt_offen = {
                    "artist": artist, "titel": titel,
                    "album": daten.get("album"), "dauer_s": dauer or None}
            return

        lauf = self.aktuell
        lauf["daten"] = daten
        if dauer and not lauf["dauer"]:
            lauf["dauer"] = dauer
        if position > lauf["hoechste_position"]:
            lauf["hoechste_position"] = position

        if lauf["gesendet"]:
            return

        dauer = lauf["dauer"]
        if not dauer or dauer < MINDESTLAUFZEIT:
            return
        schwelle = min(dauer / 2.0, SPAETESTENS_NACH)
        if lauf["hoechste_position"] < schwelle:
            return

        lauf["gesendet"] = True
        self._einreihen({
            "artist": artist,
            "titel": titel,
            "album": daten.get("album"),
            "albumkuenstler": daten.get("artist"),
            "dauer_s": int(dauer),
            "tracknummer": self._tracknummer(daten),
            "mbid": (daten.get("mbids") or {}).get("recording") or None,
            "release_mbid": (daten.get("mbids") or {}).get("release") or None,
            "artist_mbids": (daten.get("mbids") or {}).get("artists") or [],
            "zeitstempel": int(lauf["beginn"]),
            "quelle": (daten.get("quelle") or {}).get("typ") or "linn",
        })

    # -- Senden ------------------------------------------------------------

    def offen(self, ziel=None):
        try:
            with self._con() as con:
                if ziel:
                    return con.execute("SELECT count(*) FROM scrobble_versand"
                                       " WHERE erledigt=0 AND ziel=?", (ziel,)).fetchone()[0]
                return con.execute("SELECT count(DISTINCT scrobble_id) FROM scrobble_versand"
                                   " WHERE erledigt=0").fetchone()[0]
        except Exception:
            return 0

    def status(self):
        """Fuer die Einstellungen: je Ziel bereit, offen, zuletzt gesendet."""
        aus = []
        try:
            with self._con() as con:
                for z in self.ziele:
                    offen, zuletzt = con.execute(
                        "SELECT sum(erledigt=0), max(gesendet_um) FROM scrobble_versand"
                        " WHERE ziel=?", (z.name,)).fetchone()
                    fehler = con.execute(
                        "SELECT fehler FROM scrobble_versand WHERE ziel=? AND erledigt=0"
                        " AND fehler IS NOT NULL ORDER BY rowid DESC LIMIT 1", (z.name,)).fetchone()
                    aus.append({"ziel": z.name, "bereit": z.bereit, "offen": offen or 0,
                                "zuletzt_gesendet": zuletzt, "fehler": fehler[0] if fehler else None})
        except Exception as e:
            log.debug("Scrobble-Status: %s", e)
        return aus

    def abschicken(self, hoechstens=STAPEL * 4):
        """Warteschlange je Ziel leeren. Laeuft im Thread, darf blockieren.

        Rueckgabe: (angenommen, abgelehnt, uebrig) ueber alle Ziele.
        """
        # „Läuft gerade" zuerst - das ist zeitkritisch, ein Scrobble nicht.
        if self.jetzt_offen:
            j, self.jetzt_offen = self.jetzt_offen, None
            for z in self.ziele:
                if z.bereit:
                    try:
                        z.jetzt(j)
                    except Exception as e:
                        log.debug("Meldung „laeuft gerade“ an %s nicht abgesetzt: %s", z.name, e)

        angenommen = ignoriert = 0
        for z in self.ziele:
            if z.bereit:
                a, i = self._ziel_leeren(z, hoechstens)
                angenommen, ignoriert = angenommen + a, ignoriert + i
        if angenommen or ignoriert:
            log.info("Scrobbles gesendet: %d angenommen, %d abgelehnt, %d offen",
                     angenommen, ignoriert, self.offen())
        return angenommen, ignoriert, self.offen()

    def _ziel_leeren(self, ziel, hoechstens):
        angenommen = ignoriert = 0
        felder = ("id", "artist", "titel", "album", "albumkuenstler", "dauer_s",
                  "tracknummer", "mbid", "release_mbid", "artist_mbids", "zeitstempel")
        while hoechstens > 0:
            with self._con() as con:
                zeilen = con.execute(
                    "SELECT s.id, s.artist, s.titel, s.album, s.albumkuenstler, s.dauer_s,"
                    " s.tracknummer, s.mbid, s.release_mbid, s.artist_mbids, s.zeitstempel"
                    " FROM scrobble_versand v JOIN scrobble s ON s.id = v.scrobble_id"
                    " WHERE v.ziel=? AND v.erledigt=0 AND v.versuche < ?"
                    " ORDER BY s.zeitstempel LIMIT ?",
                    (ziel.name, MAX_VERSUCHE, min(ziel.stapel, hoechstens))).fetchall()
            if not zeilen:
                break
            hoechstens -= len(zeilen)
            eintraege = [dict(zip(felder, z)) for z in zeilen]
            ids = [e["id"] for e in eintraege]
            platz = ",".join("?" * len(ids))
            try:
                a, i, gruende = ziel.senden(eintraege)
            except Exception as e:
                # Netz weg, Token falsch, Gegenstelle launisch: Versuch zaehlen,
                # spaeter erneut. Nach zwoelf Versuchen ruht der Eintrag - dann
                # stimmt etwas grundsaetzlich nicht, und stures Wiederholen hilft nicht.
                with self._con() as con:
                    con.execute("UPDATE scrobble_versand SET versuche = versuche + 1, fehler = ?"
                                " WHERE ziel=? AND scrobble_id IN (%s)" % platz,
                                [str(e)[:200], ziel.name] + ids)
                    if ziel.name == "lastfm":
                        con.execute("UPDATE scrobble SET versuche = versuche + 1, fehler = ?"
                                    " WHERE id IN (%s)" % platz, [str(e)[:200]] + ids)
                log.warning("Scrobble-Stapel an %s fehlgeschlagen (%d Titel): %s",
                            ziel.name, len(ids), e)
                break
            angenommen += a
            ignoriert += i
            for g in gruende:
                log.info("%s hat abgelehnt - %s", ziel.name, g)
            # Angenommen wie abgelehnt gelten als erledigt: ein Titel, den die
            # Gegenstelle nicht will, will sie auch beim zehnten Mal nicht.
            with self._con() as con:
                con.execute("UPDATE scrobble_versand SET erledigt=1, gesendet_um=?"
                            " WHERE ziel=? AND scrobble_id IN (%s)" % platz,
                            [int(time.time()), ziel.name] + ids)
                if ziel.name == "lastfm":
                    con.execute("UPDATE scrobble SET gesendet=1 WHERE id IN (%s)" % platz, ids)
        return angenommen, ignoriert
