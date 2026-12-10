# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
einreihen.py – Titel in die Playlist des Linn legen, erster Titel sofort.

Der Linn nimmt Titel nur einzeln an (`Playlist/Insert`, je ein SOAP-Aufruf,
verkettet ueber `AfterId`). Ein Album mit 16 Titeln dauerte so laenger, als
die App wartet (8 s): die Wiedergabe lief, die App meldete trotzdem "Keine
Antwort vom Server". Darum:

- ersetzen: `DeleteAll`, ersten Titel einfuegen, `SeekIndex 0`, `Play` -
  dann antworten. Der Rest folgt in einem Hintergrund-Thread.
- Generationszaehler: jeder neue Abspielbefehl erhoeht ihn; ein laufender
  Nachschub prueft ihn vor jedem Titel und bricht ab, wenn er veraltet ist.
- Eine Sperre um jeden einzelnen Linn-Schritt: ein Insert des alten
  Nachschubs kann nicht zwischen `DeleteAll` und dem ersten Titel des neuen
  Albums landen. So mischen sich nie zwei Alben in der Warteschlange.
- Ergebnis des Nachschubs ("16 Titel eingereiht", "12 von 16 eingereiht")
  geht ueber `melden(text, art)` hinaus (in main.py: SSE), statt still
  verloren zu gehen.
- Kappung: die Playlist des Linn hat eine Obergrenze. Sie wird einmal
  lesend ueber `Playlist/TracksMax` ermittelt und gemerkt, nicht angenommen.
  Ersetzen kappt auf die Grenze, Anhaengen auf (Grenze - belegt); dann
  "412 von 640 Titeln (Linn-Grenze)".
- Anhaengen haengt hinter die letzte Id (`IdArray`), nicht an den Anfang.
- Als Naechstes fuegt hinter den laufenden Titel ein (`Playlist/Id`); laeuft
  nichts, kommt der Titel an den Anfang.
- Rest ersetzen (Mix ab hier): wie Als Naechstes, vorher fliegt alles hinter
  dem laufenden Titel raus (`DeleteId` je Eintrag) - der laufende spielt
  weiter, danach kommt nur noch das Neue.

Wird nur mit nachgebildetem Linn getestet (keine Live-Geraete).
"""
import base64
import logging
import struct
import threading

log = logging.getLogger("liner.einreihen")

AUFEINANDER_FEHLER_MAX = 3   # danach ist der Linn vermutlich weg: abbrechen


class Einreiher:
    def __init__(self, linn, melden=None, timeout=5, faden=None):
        self.linn = linn
        self.melden = melden or (lambda text, art: None)
        self.timeout = timeout
        self._sperre = threading.Lock()
        self._generation = 0
        self._faden = faden or self._faden_starten
        self.letzter_faden = None
        self._tracks_max = None

    # -------------------------------------------------------------- intern
    def _faden_starten(self, ziel):
        t = threading.Thread(target=ziel, name="liner-einreihen", daemon=True)
        self.letzter_faden = t
        t.start()

    def _einfuegen(self, nach, eintrag):
        antwort = self.linn.aufruf(
            "Playlist", 1, "Insert",
            {"AfterId": nach, "Uri": eintrag["res_url"],
             "Metadata": eintrag.get("didl") or ""},
            timeout=self.timeout)
        return int((antwort or {}).get("NewId") or nach)

    def tracks_max(self):
        """Obergrenze der Linn-Playlist, einmal gelesen. None = unbekannt."""
        if self._tracks_max is None:
            try:
                wert = int((self.linn.aufruf("Playlist", 1, "TracksMax",
                                             timeout=self.timeout) or {}).get("Value"))
                if wert > 0:
                    self._tracks_max = wert
            except Exception as e:
                log.warning("TracksMax nicht lesbar, ohne Kappung: %s", e)
        return self._tracks_max

    def _ids(self):
        r = self.linn.aufruf("Playlist", 1, "IdArray", timeout=self.timeout) or {}
        roh = base64.b64decode(r.get("Array") or "")
        if len(roh) % 4:
            raise ValueError("IdArray mit %d Bytes" % len(roh))
        return list(struct.unpack(">%dI" % (len(roh) // 4), roh)) if roh else []

    def _rest_entfernen(self, ids):
        """Entfernt die Ids; -> die, die nicht entfernt werden konnten."""
        bleiben = []
        for i in ids:
            try:
                self.linn.aufruf("Playlist", 1, "DeleteId", {"Value": i}, timeout=self.timeout)
            except Exception as e:
                log.warning("DeleteId %s fehlgeschlagen: %s", i, e)
                bleiben.append(i)
        return bleiben

    @staticmethod
    def _fehlertext(eintrag, ex):
        return "%s: %s" % (eintrag.get("titel") or "?", ex)

    # ------------------------------------------------------------- oeffentlich
    @property
    def generation(self):
        return self._generation

    def starten(self, posten, ersetzen=True, hinweis=None, als_naechstes=False, rest_ersetzen=False):
        """Synchroner Teil (im Thread des Aufrufers): bis der erste Titel
        laeuft. Gibt das Ergebnis fuer die HTTP-Antwort zurueck.
        `rest_ersetzen` (mit als_naechstes): alles hinter dem laufenden Titel
        vorher entfernen."""
        posten = [p for p in posten if p and p.get("res_url")]
        angefragt = len(posten)
        if not angefragt:
            return {"ok": False, "eingereiht": 0, "anzahl": 0,
                    "grund": "Nichts zum Einreihen."}
        fehler = []
        grenze = self.tracks_max()
        with self._sperre:
            self._generation += 1
            gen = self._generation
            nach = 0
            if ersetzen:
                try:
                    self.linn.aufruf("Playlist", 1, "DeleteAll", timeout=self.timeout)
                except Exception as e:
                    return {"ok": False, "eingereiht": 0, "anzahl": angefragt,
                            "grund": "Warteschlange nicht leerbar: %s" % e}
                frei = grenze
            else:
                try:
                    ids = self._ids()
                    nach = ids[-1] if ids else 0
                    if als_naechstes:
                        jetzt = int((self.linn.aufruf("Playlist", 1, "Id",
                                                      timeout=self.timeout) or {}).get("Value") or 0)
                        nach = jetzt if jetzt in ids else 0
                        if rest_ersetzen and nach:
                            ids = ids[:ids.index(nach) + 1] + self._rest_entfernen(ids[ids.index(nach) + 1:])
                    frei = None if grenze is None else grenze - len(ids)
                except Exception as e:
                    log.warning("IdArray nicht lesbar, haenge vorn an: %s", e)
                    frei = None
            if frei is not None and frei <= 0:
                return {"ok": False, "eingereiht": 0, "anzahl": angefragt,
                        "grund": "Die Warteschlange des Linn ist voll (%d Titel)." % grenze}
            if frei is not None and angefragt > frei:
                posten = posten[:frei]
                kappung = "%d von %d Titeln (Linn-Grenze)" % (frei, angefragt)
                hinweis = "%s; %s" % (hinweis, kappung) if hinweis else kappung
            gesamt = len(posten)
            gesetzt, i = 0, 0
            while i < gesamt and not gesetzt:
                eintrag = posten[i]
                i += 1
                try:
                    nach = self._einfuegen(nach, eintrag)
                    gesetzt = 1
                except Exception as ex:
                    fehler.append(self._fehlertext(eintrag, ex))
                    if len(fehler) >= AUFEINANDER_FEHLER_MAX:
                        break
            if not gesetzt:
                return {"ok": False, "eingereiht": 0, "anzahl": gesamt,
                        "grund": "Kein Titel einreihbar: %s" % "; ".join(fehler[:3])}
            if ersetzen:
                try:
                    self.linn.aufruf("Playlist", 1, "SeekIndex", {"Value": 0},
                                     timeout=self.timeout)
                    self.linn.steuern("Play")
                except Exception as ex:
                    log.warning("Start nach dem Einreihen fehlgeschlagen: %s", ex)

        rest = posten[i:]
        if rest:
            self._faden(lambda: self._nachschub(gen, nach, rest, gesetzt,
                                                fehler, gesamt, hinweis))
        elif fehler or hinweis:
            self._abschluss(gen, gesetzt, gesamt, fehler, hinweis)
        # Kein Feld "gesetzt": die tvOS-App liest es als Bool (Merken) und
        # verwarf bei einer Zahl die ganze Antwort -> "Keine Antwort vom Server".
        return {"ok": True, "eingereiht": gesetzt, "anzahl": gesamt, "angefragt": angefragt,
                "nachschub": len(rest), "fehler": len(fehler),
                "hinweis": hinweis, "grund": None}

    def _nachschub(self, gen, nach, rest, gesetzt, fehler, gesamt, hinweis):
        in_folge = 0
        for eintrag in rest:
            with self._sperre:
                if gen != self._generation:
                    log.info("Nachschub abgebrochen: neuer Abspielbefehl "
                             "(%d von %d eingereiht)", gesetzt, gesamt)
                    return
                try:
                    nach = self._einfuegen(nach, eintrag)
                    gesetzt += 1
                    in_folge = 0
                except Exception as ex:
                    fehler.append(self._fehlertext(eintrag, ex))
                    in_folge += 1
            if in_folge >= AUFEINANDER_FEHLER_MAX:
                log.warning("Nachschub abgebrochen nach %d Fehlern in Folge", in_folge)
                break
        self._abschluss(gen, gesetzt, gesamt, fehler, hinweis)

    def _abschluss(self, gen, gesetzt, gesamt, fehler, hinweis):
        with self._sperre:
            if gen != self._generation:
                return
        if fehler:
            text = "%d von %d Titeln eingereiht" % (gesetzt, gesamt)
            log.warning("%s; %s", text, "; ".join(fehler[:3]))
            art = "fehler"
        else:
            text = "%d Titel eingereiht" % gesamt
            art = "ok"
        if hinweis:
            text = "%s (%s)" % (text, hinweis)
            art = "fehler" if art == "fehler" else "hinweis"
        try:
            self.melden(text, art)
        except Exception as e:
            log.debug("Meldung nicht zugestellt: %s", e)
