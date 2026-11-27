"""Einordnen eingehender UPnP-NOTIFY vom Linn (L1c, 2026-11-27).

Der Time-Dienst meldet etwa sekuendlich die Laufzeit und traegt sie im Rumpf
(Seconds, Duration, TrackCount). Dafuer muss der Linn nicht erneut gefragt
werden - genau dafuer gibt es Eventing. Info und Transport sind die seltenen,
wichtigen Meldungen (Titel, Play/Pause) und loesen eine volle Aktualisierung
aus. Laesst sich ein Rumpf nicht lesen, bleibt die gedrosselte Aktualisierung.

Die Absender sind durch nginx und nftables auf den Linn beschraenkt; der
Rumpf ist trotzdem in der Groesse begrenzt (nginx client_max_body_size) und
wird nur auf drei Zahlenfelder ausgewertet.
"""
import xml.etree.ElementTree as ET

TIME_FELDER = {"Seconds": "position_s", "Duration": "dauer_s", "TrackCount": "trackcount"}

# Erst "nicht erreichbar" melden, wenn seit dem letzten erfolgreichen Abruf
# so viele Sekunden vergangen sind - unabhaengig davon, wie oft abgefragt wird.
NICHT_ERREICHBAR_NACH_S = 15.0

# Rueckfall fuer unlesbare Rumpfe: hoechstens eine volle Aktualisierung je Abstand.
DROSSEL_S = 5.0


def einordnen(rumpf, ist_time_abo=False):
    """Liefert ("zeit", {position_s, ...}), ("voll", None) oder ("drossel", None).

    rumpf: bytes oder str des NOTIFY. ist_time_abo: SID gehoert zum Time-Abo
    (dann ist ein Rumpf ohne lesbares Seconds ein Fall fuer die Drossel, nicht
    fuer eine sofortige volle Aktualisierung)."""
    if not rumpf:
        return ("drossel", None)
    try:
        wurzel = ET.fromstring(rumpf)
    except (ET.ParseError, ValueError, TypeError):
        return ("drossel", None)
    gefunden = {}
    for el in wurzel.iter():
        name = el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""
        if name in TIME_FELDER:
            gefunden[TIME_FELDER[name]] = (el.text or "").strip()
    if "position_s" in gefunden:
        try:
            return ("zeit", {k: int(v) for k, v in gefunden.items()})
        except ValueError:
            return ("drossel", None)
    if ist_time_abo:
        return ("drossel", None)
    return ("voll", None)


def zeit_anwenden(daten, zeit):
    """Neuer Zustand mit der gemeldeten Laufzeit oder None, wenn eine volle
    Aktualisierung noetig ist (kein laufender Titel, kein Zeitfeld, oder der
    TrackCount hat sich geaendert = Titelwechsel)."""
    if not daten or not daten.get("laeuft") or not isinstance(daten.get("zeit"), dict):
        return None
    alt = daten["zeit"]
    if "trackcount" in zeit and alt.get("trackcount") not in (None, zeit["trackcount"]):
        return None
    neu = dict(daten)
    neu["zeit"] = {**alt, **zeit}
    return neu


def nicht_erreichbar_melden(letzter_erfolg, jetzt, grenze=NICHT_ERREICHBAR_NACH_S):
    """True, wenn ein Fehlschlag als "nicht erreichbar" angezeigt werden soll."""
    return (jetzt - letzter_erfolg) > grenze


class Drossel:
    """Hoechstens ein Lauf je `abstand` Sekunden, ein Nachzuegler wird geplant.

    pruefen(jetzt) -> ("jetzt", 0) | ("planen", wartezeit) | ("nichts", 0).
    Nach einem geplanten Lauf ausgefuehrt() aufrufen."""

    def __init__(self, abstand=DROSSEL_S):
        self.abstand = abstand
        self.letzt = None
        self.geplant = False

    def pruefen(self, jetzt):
        if self.letzt is None or jetzt - self.letzt >= self.abstand:
            self.letzt = jetzt
            return ("jetzt", 0)
        if self.geplant:
            return ("nichts", 0)
        self.geplant = True
        return ("planen", self.abstand - (jetzt - self.letzt))

    def ausgefuehrt(self, jetzt):
        self.letzt = jetzt
        self.geplant = False
