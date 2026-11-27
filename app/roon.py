"""
roon.py – Transportsteuerung über Roon, wenn Roon die Quelle des Linn ist.

WARUM
=====
Roon spielt per Songcast auf den Linn (Quelle vom Typ `Scd`). Die
Warteschlange liegt dann in Roon, nicht im Linn: der Linn meldet
CanSkipNext/CanSkipPrevious/CanSeek = 0, und ein Pause am Linn hält nur den
Empfänger an, nicht Roon. Damit ⏮ ⏭, Springen und Pause in Liner trotzdem
das Richtige tun, meldet sich Liner als Roon-Extension beim Core an und
schickt diese Befehle an Roons Zone.

Umfang bewusst klein (Absprache 2026-11-22): NUR Transport – weiter,
zurück, play/pause, stop, springen. Stöbern, Warteschlange, Zufall und
Radio bleiben in Roon bzw. TV:Remote. Die Lautstärke bleibt beim Linn.

Einmalig nötig: Roon → Einstellungen → Erweiterungen → "Liner Notes"
aktivieren. Bis dahin (und wenn der Core nicht erreichbar ist) gilt
`verbunden()` als falsch, und alles läuft wie zuvor über den Linn.

Die Bibliothek `roonapi` (pyroon, Apache-2.0) liegt unverändert unter
app/_vendor/roonapi – reines Python, ihre Abhängigkeiten (websocket-client,
requests, ifaddr, six) sind auf dem Server ohnehin vorhanden.
"""
import logging
import os
import threading
import time

log = logging.getLogger("liner.roon")

# Roon bindet die Freigabe ("Einstellungen -> Erweiterungen") an die
# extension_id. Wer die Anbindung schon unter einer anderen ID freigegeben hat,
# setzt sie per ROON_EXTENSION_ID, sonst muss Roon neu freigeben.
APPINFO = {
    "extension_id": os.environ.get("ROON_EXTENSION_ID", "io.github.hoerenlernen.linernotes"),
    "display_name": "Liner Notes",
    "display_version": "1.0",
    "publisher": "Liner Notes",
    "email": "liner@localhost",
}

# Liner-Befehl -> Roon-Steuerbefehl
BEFEHLE = {
    "play": "play",
    "pause": "pause",
    "stop": "stop",
    "weiter": "next",
    "zurueck": "previous",
    "umschalten": "playpause",
}

# Roon-Zustand -> Transportzustand in der Schreibweise des Linn, damit
# Anzeige und Scrobbler nichts Neues lernen müssen.
TRANSPORT = {
    "playing": "Playing",
    "paused": "Paused",
    "loading": "Buffering",
    "stopped": "Stopped",
}


def ist_roon_quelle(quelle):
    """Ob die aktive Linn-Quelle Roon ist (Songcast-Quelle namens "Roon").

    Der Typ allein reicht nicht: `Scd` ist Songcast allgemein, es könnte
    auch ein anderer Sender sein. Der Name ist bei Goran "Roon"; mit
    ROON_QUELLE lässt er sich anpassen."""
    if not quelle:
        return False
    name = os.environ.get("ROON_QUELLE", "Roon").strip().lower()
    return (quelle.get("typ") == "Scd"
            and (quelle.get("name") or "").strip().lower() == name)


def _api_fabrik(appinfo, token, host, port):
    from _vendor.roonapi import RoonApi
    return RoonApi(appinfo, token, host, port, blocking_init=False)


class RoonSteuerung:
    """Verbindung zum Roon-Core und Steuerung einer Zone.

    `api_fabrik` ist für Tests austauschbar; im Betrieb baut sie eine
    RoonApi, die ihre Verbindung selbst hält und nach einem Abbruch neu
    aufbaut. Diese Klasse sorgt nur für Token, Zonenwahl und eine ruhige
    Protokollierung (eine Zeile je Wechsel, kein Rauschen bei Ausfall)."""

    def __init__(self, token_pfad, host="127.0.0.1", port=9330, zone_name="",
                 bei_aenderung=None, api_fabrik=_api_fabrik, pruef_abstand=5):
        self.token_pfad = token_pfad
        self.host = host
        self.port = port
        self.zone_name = (zone_name or "").strip()
        self.bei_aenderung = bei_aenderung
        self.api_fabrik = api_fabrik
        self.pruef_abstand = pruef_abstand
        self.api = None
        self._zone_id = None
        self._war_verbunden = False
        self._ende = threading.Event()
        self._zonen_gemeldet = False

    # -- Lebenszyklus -------------------------------------------------------

    def starten(self):
        # Die Bibliothek meldet jeden Wiederverbindungsversuch als Warnung;
        # die Zustandswechsel protokolliert diese Klasse selbst.
        logging.getLogger("roonapi").setLevel(logging.ERROR)
        threading.Thread(target=self._lauf, name="roon", daemon=True).start()

    def stoppen(self):
        self._ende.set()
        if self.api:
            try:
                self.api.stop()
            except Exception:
                pass

    def _lauf(self):
        # Erster Aufbau mit Wiederholung: Startet Liner vor dem Core (nach
        # einem Stromausfall), soll die Anbindung trotzdem zustande kommen.
        # Danach hält die Bibliothek die Verbindung selbst.
        gemeldet = False
        while self.api is None and not self._ende.is_set():
            try:
                api = self.api_fabrik(APPINFO, self._token_lesen(),
                                      self.host, self.port)
                api.register_state_callback(self._zonen_geaendert,
                                            event_filter=["zones_changed"])
                self.api = api
            except Exception as e:
                if not gemeldet:
                    log.warning("Roon-Core nicht erreichbar (%s) – versuche es weiter", e)
                    gemeldet = True
                self._ende.wait(60)
        if self._ende.is_set():
            return
        log.info("Roon: verbinde mit %s:%s – falls neu, in Roon unter "
                 "Einstellungen → Erweiterungen \"Liner Notes\" aktivieren",
                 self.host, self.port)
        while not self._ende.is_set():
            self._pruefen()
            self._ende.wait(self.pruef_abstand)

    def _pruefen(self):
        jetzt = self.verbunden()
        if jetzt and not self._war_verbunden:
            self._token_speichern()
            self._zonen_auffrischen()
            zone = self._zone()
            if zone:
                log.info("Roon verbunden (%s), Zone \"%s\"",
                         getattr(self.api, "core_name", "?"), zone.get("display_name"))
            elif not self._zonen_gemeldet:
                namen = sorted(z.get("display_name", "?")
                               for z in (self.api.zones or {}).values())
                log.warning("Roon verbunden, aber keine passende Zone (ROON_ZONE=%r). "
                            "Vorhanden: %s", self.zone_name, ", ".join(namen) or "keine")
                self._zonen_gemeldet = True
        elif not jetzt and self._war_verbunden:
            log.info("Roon getrennt – Steuerung läuft bis zur Rückkehr über den Linn")
            self._zone_id = None
        self._war_verbunden = jetzt

    # -- Token --------------------------------------------------------------

    def _token_lesen(self):
        try:
            with open(self.token_pfad) as f:
                return f.read().strip() or None
        except OSError:
            return None

    def _token_speichern(self):
        token = getattr(self.api, "token", None)
        if not token or token == self._token_lesen():
            return
        try:
            os.makedirs(os.path.dirname(self.token_pfad), exist_ok=True)
            neu = self.token_pfad + ".neu"
            fd = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(token)
            os.replace(neu, self.token_pfad)
        except OSError as e:
            log.warning("Roon-Token nicht speicherbar: %s", e)

    # -- Zone ---------------------------------------------------------------

    def _zonen_auffrischen(self):
        """Zonen nach dem Verbinden einmal frisch holen.

        Mit blocking_init=False fragt roonapi die Zonen schon im Konstruktor
        ab, noch vor der Anmeldung. Kommt das Zonen-Abo dazwischen, überschreibt
        die leere Antwort die gefüllte Liste, und es bleiben nur Zonen, die sich
        später ändern (beobachtet 2026-11-23: nur "System Output")."""
        holen = getattr(self.api, "_get_zones", None)
        if holen is None or self._zone() is not None:
            return
        try:
            zonen = holen()
        except Exception as e:
            log.debug("Roon-Zonen nicht abrufbar: %s", e)
            return
        if zonen:
            self.api._zones = zonen

    def verbunden(self):
        return bool(self.api is not None and getattr(self.api, "ready", False))

    def _zone(self):
        """Die gesteuerte Zone: per ROON_ZONE (Zonen- oder Ausgangsname),
        sonst die einzige Zone, deren Name "Linn" enthält."""
        if not self.verbunden():
            return None
        zonen = self.api.zones or {}
        if self._zone_id in zonen:
            return zonen[self._zone_id]

        def namen(z):
            yield z.get("display_name") or ""
            for o in z.get("outputs") or []:
                yield o.get("display_name") or ""

        if self.zone_name:
            ziel = self.zone_name.lower()
            treffer = [z for z in zonen.values()
                       if any(n.lower() == ziel for n in namen(z))]
        else:
            treffer = [z for z in zonen.values()
                       if any("linn" in n.lower() for n in namen(z))]
        if len(treffer) == 1:
            self._zone_id = treffer[0].get("zone_id")
            return treffer[0]
        return None

    def zustaendig(self, quelle):
        """Ob Befehle gerade an Roon gehen: Linn-Quelle ist Roon, die
        Extension ist verbunden und die Zone gefunden."""
        return ist_roon_quelle(quelle) and self._zone() is not None

    def _zonen_geaendert(self, ereignis, ids):
        if self.bei_aenderung and self._zone_id and self._zone_id in (ids or []):
            try:
                self.bei_aenderung()
            except Exception as e:
                log.debug("Roon-Rückmeldung: %s", e)

    # -- Abfragen -----------------------------------------------------------

    def faehigkeiten(self):
        """Was die Zone gerade erlaubt, in den Feldnamen von Liner."""
        z = self._zone() or {}
        return {"kann_weiter": bool(z.get("is_next_allowed")),
                "kann_zurueck": bool(z.get("is_previous_allowed")),
                "kann_springen": bool(z.get("is_seek_allowed")),
                "kann_pausieren": bool(z.get("is_pause_allowed"))}

    def transport(self):
        z = self._zone() or {}
        return TRANSPORT.get(z.get("state"), "")

    # -- Befehle ------------------------------------------------------------

    def steuern(self, befehl):
        """Liner-Befehl an die Zone. Antwort wie Linn.steuern: (ok, grund)."""
        zone = self._zone()
        if zone is None:
            return False, "Roon ist nicht verbunden."
        aktion = BEFEHLE.get(befehl)
        if aktion is None:
            return False, "Unbekannter Befehl."
        try:
            self.api.playback_control(zone["zone_id"], aktion)
        except Exception as e:
            log.warning("Roon-Befehl %s fehlgeschlagen: %s", aktion, e)
            return False, "Roon hat den Befehl nicht angenommen."
        return True, ""

    def springen(self, sekunde):
        zone = self._zone()
        if zone is None:
            return False, "Roon ist nicht verbunden."
        if not zone.get("is_seek_allowed"):
            return False, "Diese Quelle erlaubt kein Springen."
        try:
            self.api.seek(zone["zone_id"], int(sekunde), "absolute")
        except Exception as e:
            log.warning("Roon-Springen fehlgeschlagen: %s", e)
            return False, "Roon hat den Sprung nicht angenommen."
        return True, ""


class _Aus:
    """Platzhalter ohne LINER_ROON=1: nie zuständig, nie verbunden."""
    def starten(self): pass
    def stoppen(self): pass
    def verbunden(self): return False
    def zustaendig(self, quelle): return False


def aus_umgebung(datendir, bei_aenderung=None):
    # Optionales Modul, standardmaessig aus (F1): nur LINER_ROON=1 schaltet ein.
    if os.environ.get("LINER_ROON", "0") != "1":
        return _Aus()
    return RoonSteuerung(
        token_pfad=os.environ.get("ROON_TOKEN", os.path.join(datendir, "roon_token")),
        host=os.environ.get("ROON_HOST", "127.0.0.1"),
        port=int(os.environ.get("ROON_PORT", "9330")),
        zone_name=os.environ.get("ROON_ZONE", ""),
        bei_aenderung=bei_aenderung)
