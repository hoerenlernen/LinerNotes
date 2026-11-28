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

Wird nur mit nachgebildetem Linn getestet (keine Live-Geraete).
"""
import logging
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

    @staticmethod
    def _fehlertext(eintrag, ex):
        return "%s: %s" % (eintrag.get("titel") or "?", ex)

    # ------------------------------------------------------------- oeffentlich
    @property
    def generation(self):
        return self._generation

    def starten(self, posten, ersetzen=True, hinweis=None):
        """Synchroner Teil (im Thread des Aufrufers): bis der erste Titel
        laeuft. Gibt das Ergebnis fuer die HTTP-Antwort zurueck."""
        posten = [p for p in posten if p and p.get("res_url")]
        gesamt = len(posten)
        if not gesamt:
            return {"ok": False, "eingereiht": 0, "anzahl": 0,
                    "grund": "Nichts zum Einreihen."}
        fehler = []
        with self._sperre:
            self._generation += 1
            gen = self._generation
            if ersetzen:
                try:
                    self.linn.aufruf("Playlist", 1, "DeleteAll", timeout=self.timeout)
                except Exception as e:
                    return {"ok": False, "eingereiht": 0, "anzahl": gesamt,
                            "grund": "Warteschlange nicht leerbar: %s" % e}
            nach, gesetzt, i = 0, 0, 0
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
        return {"ok": True, "eingereiht": gesetzt, "anzahl": gesamt,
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
