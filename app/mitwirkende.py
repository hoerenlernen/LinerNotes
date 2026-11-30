# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
mitwirkende.py – Mitwirkende je Titel aus den Datei-Tags (Lesemodell, Stufe D).

Tabelle (schema.sql):
  mitwirkung(track_id, kuenstler_id, rolle, gruppe, roh, quelle)
      rolle:  deutsche Bezeichnung aus rollen.json, sonst wie getaggt
      gruppe: musik | komposition | produktion | technik | gestaltung | sonstiges
      quelle: tag:<feld>, aus dem die Angabe stammt (wird angezeigt)

Formate in den Tags (gemessen 30.11.2026 an der eigenen Bibliothek):
  personnel   "Name - Rolle, Rolle"                   (Qobuz, aufbereitet)
              "Name, Rolle, Rolle - Name, Rolle"      (Qobuz, roh)
              "Name – Rolle; Name – Rolle [Detail]"   (Discogs, oft für das ganze Album)
  performer   "Name (Instrument)"                     (Picard)
  involvedpeople "Name (Rolle)"
  composer, lyricist, arranger, conductor, orchestra, producer, engineer,
  mixer, remixer: Namenslisten (producer auch im Discogs-Format).

Personen: eine Person, eine ID – Musiker landen in der Tabelle kuenstler,
dieselbe ID wie als Albumkünstler (Dave Grohl ist beides). Geraten wird
nicht. Zusammengeführt werden nur Schreibvarianten desselben Namens:
  - Groß/klein, Akzente (Björk/Bjork), Apostroph- und Anführungszeichen-Formen
  - Jr./Sr. mit oder ohne Komma und Punkt, "L.Gore" / "L. Gore"
  - Discogs-Zähler "(4)" und "*" (Namensvariante) am Ende
  - Spitzname in Anführungszeichen nur, wenn der Name ohne ihn genau EINE
    Spitznamen-Form hat (Donald "Duck" Dunn = Donald Dunn; James "D Train"
    Williams und James "Diamond" Williams bleiben getrennt)
  - alles Weitere über die Aliasdatei (LINER_PERSONEN_ALIAS, Standard
    data/personen-alias.json: {"Variante": "Hauptname"}), z. B. Initialen.
Restrisiko bis Phase 2 (MBIDs): gleichnamige verschiedene Personen werden
eine.

LINER_MITWIRKENDE=0 lässt die Tabelle leer (Anzeige entfällt).
"""
import collections
import json
import os
import re
import unicodedata

import lesemodell

HIER = os.path.dirname(os.path.abspath(__file__))
_ROLLEN = None

QUELLEN_RANG = ("performer", "personnel", "involvedpeople", "conductor", "orchestra",
                "composer", "lyricist", "arranger", "producer", "remixer", "engineer", "mixer")
FESTE_ROLLE = {"composer": "composer", "lyricist": "lyricist", "arranger": "arranger",
               "conductor": "conductor", "orchestra": "orchestra", "producer": "producer",
               "engineer": "engineer", "mixer": "mixer", "remixer": "remixer"}
GRUPPEN_RANG = {"musik": 0, "komposition": 1, "produktion": 2, "technik": 3, "gestaltung": 4, "sonstiges": 5}
KURZ_GRUPPEN = ("musik", "komposition")
KLASSIK_ZUERST = ("Dirigent", "Orchester", "Solist", "Chor", "Konzertmeister")

ANF = "\"“”„‟'‘’‚«»"
_SPITZ = re.compile(r"\s*[%s][^%s]{1,40}[%s]\s*" % (ANF, ANF, ANF))
_DISCOGS = re.compile(r"\s*\(\d+\)\s*$")
_JR = re.compile(r",?\s+(jr|sr)\.?$", re.I)


# ------------------------------------------------------------------ Rollen

def _rollen():
    global _ROLLEN
    if _ROLLEN is None:
        with open(os.path.join(HIER, "rollen.json"), encoding="utf-8") as f:
            d = json.load(f)
        _ROLLEN = (d["rollen"], set(d["ignorieren"]))
    return _ROLLEN


def rollen_schluessel(roh):
    r = re.sub(r"\[.*?\]", "", (roh or "").lower()).strip()
    r = re.sub(r"\s+by$", "", r)
    return re.sub(r"[^a-z0-9äöüéè]", "", r)


def rolle(roh):
    """-> (Bezeichnung, Gruppe) oder None (ignorieren)."""
    tabelle, ignorieren = _rollen()
    k = rollen_schluessel(roh)
    if not k or k in ignorieren:
        return None
    if k in tabelle:
        return tuple(tabelle[k])
    detail = re.sub(r"\s*\[.*?\]", "", roh or "").strip()
    return (detail[:1].upper() + detail[1:], "sonstiges") if detail else None


# ------------------------------------------------------------------ Tags lesen

def _name(n):
    n = re.sub(r"\s+", " ", n or "").strip().rstrip("*").strip()
    n = _DISCOGS.sub("", n).strip()
    if not n or n.isdigit() or len(n) > 80:
        return ""
    return n


def _ist_rolle(text):
    tabelle, ignorieren = _rollen()
    k = rollen_schluessel(text)
    return k in tabelle or k in ignorieren


def _qobuz_teilen(segment):
    """'Earth, Wind & Fire, MainArtist, Producer' -> ('Earth, Wind & Fire', [...]):
    der Name reicht bis zum ersten Teil, der eine bekannte Rolle ist."""
    teile = segment.split(", ")
    for i in range(1, len(teile)):
        if _ist_rolle(teile[i]):
            return ", ".join(teile[:i]), teile[i:]
    return segment, []


QUALIFIZIERER = {"additional", "other", "co", "assistant"}


def _rollenliste(text):
    """'Bass [2-string, Slide], Additional, Keyboard' -> ['Bass [2-string, Slide]', 'Keyboard'].
    Kommas in [..] trennen nicht; reine Zusätze (additional ...) sind keine Rolle."""
    teile, tiefe, akt = [], 0, ""
    for c in text or "":
        tiefe += (c == "[") - (c == "]")
        if c == "," and tiefe <= 0:
            teile.append(akt)
            akt = ""
        else:
            akt += c
    teile.append(akt)
    aus = [t.strip() for t in teile if t.strip()]
    rest = [t for t in aus if t.lower() not in QUALIFIZIERER]
    return rest or aus


def eintraege(tags):
    """Tags eines Titels -> [(name, roh_rolle, quelle)] in Quellen-Rangfolge."""
    aus = []
    for v in tags.get("personnel") or []:
        if ";" in v or " – " in v:
            for t in v.split(";"):
                t = t.strip()
                sep = " – " if " – " in t else (" - " if " - " in t else None)
                if sep:
                    n, r = t.rsplit(sep, 1)
                    for x in _rollenliste(r):
                        aus.append((n, x, "personnel"))
                elif t:
                    aus.append((t, None, "personnel"))
        elif " - " in v:
            segs = v.split(" - ")
            # Qobuz roh nur, wenn nach dem ersten Komma eine bekannte Rolle steht -
            # sonst ist das Komma Teil des Namens ("Earth, Wind & Fire - performer")
            if ", " in segs[0] and _qobuz_teilen(segs[0])[1]:
                for s in segs:                              # Qobuz roh
                    n, rollen = _qobuz_teilen(s)
                    for x in rollen or [None]:
                        aus.append((n, x, "personnel"))
            else:
                n, r = v.rsplit(" - ", 1) if len(segs) > 2 else segs
                for x in _rollenliste(r):
                    aus.append((n, x, "personnel"))
        elif ", " in v and _qobuz_teilen(v)[1]:
            n, rollen = _qobuz_teilen(v)
            for x in rollen:
                aus.append((n, x, "personnel"))
        else:
            aus.append((v, None, "personnel"))
    for feld in ("performer", "involvedpeople"):
        for v in tags.get(feld) or []:
            m = re.match(r"(.+?) \((.+)\)$", v.strip())
            if m:
                for x in _rollenliste(m.group(2)):
                    aus.append((m.group(1), x, feld))
            elif v.strip():
                aus.append((v, None, feld))
    for feld, fest in FESTE_ROLLE.items():
        for v in tags.get(feld) or []:
            if " – " in v or ";" in v:                       # Discogs-Form auch hier
                for t in v.split(";"):
                    t = t.strip()
                    if " – " in t:
                        n, r = t.rsplit(" – ", 1)
                        for x in _rollenliste(r):
                            aus.append((n, x, feld))
                    elif t:
                        aus.append((t, fest, feld))
            else:
                for n in re.split(r"\s+/\s+", v):
                    aus.append((n, fest, feld))
    aus.sort(key=lambda e: QUELLEN_RANG.index(e[2]) if e[2] in QUELLEN_RANG else 99)
    return aus


# ------------------------------------------------------------------ Namen

def _ohne_akzente(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def vergleichsform(name):
    """Schreibvarianten desselben Namens auf eine Form bringen (ohne Spitzname)."""
    n = unicodedata.normalize("NFKC", name or "")
    n = re.sub("[’‘‚`´]", "'", n)
    n = re.sub("[“”„‟«»]", '"', n)
    n = _JR.sub(lambda m: " " + m.group(1).lower() + ".", n)
    n = re.sub(r"\.(?=\S)", ". ", n)
    return re.sub(r"\s+", " ", _ohne_akzente(n).casefold()).strip()


def _spitzname(form):
    m = _SPITZ.search(form)
    if not m:
        return form, None
    return re.sub(r"\s+", " ", _SPITZ.sub(" ", form)).strip(), m.group(0).strip().strip(ANF).strip()


def alias_laden():
    pfad = os.environ.get("LINER_PERSONEN_ALIAS") or os.path.join(
        os.path.dirname(HIER), "data", "personen-alias.json")
    try:
        with open(pfad, encoding="utf-8") as f:
            roh = json.load(f)
    except (OSError, ValueError):
        return {}
    return {vergleichsform(k): v for k, v in roh.items() if isinstance(v, str) and not k.startswith("_")}


def personen_gruppieren(namen, alias=None):
    """Rohnamen -> {rohname: gruppenschluessel}. Siehe Modulkopf."""
    alias = alias or {}
    form = {}
    for n in namen:
        f = vergleichsform(n)
        f = vergleichsform(alias[f]) if f in alias else f
        form[n] = f
    spitz = collections.defaultdict(set)               # basis -> {spitzname}
    for f in set(form.values()):
        basis, s = _spitzname(f)
        if s:
            spitz[basis].add(s)
    aus = {}
    for n, f in form.items():
        basis, s = _spitzname(f)
        aus[n] = basis if s and len(spitz[basis]) == 1 else f
    return aus


# ------------------------------------------------------------------ Aufbau

def aufbauen(con, jetzt):
    """mitwirkung neu füllen; Personen in kuenstler ergänzen (nie löschen)."""
    con.execute("DELETE FROM mitwirkung")
    if os.environ.get("LINER_MITWIRKENDE", "1") == "0":
        return {"mitwirkungen": 0, "personen": 0}
    va = {lesemodell.schluessel(x) for x in lesemodell._liste("LINER_VA", lesemodell.VA_STANDARD)}
    roh = []                                            # (track_id, name, bezeichnung, gruppe, rohrolle, quelle)
    for tid, tj in con.execute("SELECT id, tags_json FROM track"):
        try:
            tags = {k.lower(): v for k, v in json.loads(tj or "{}").items()}
        except ValueError:
            continue
        for name, r, quelle in eintraege(tags):
            name = _name(name)
            if not name or lesemodell.schluessel(name) in va:
                continue
            if r is None:
                bez, gruppe = "Mitwirkend", "sonstiges"
            else:
                rg = rolle(r)
                if rg is None:
                    continue
                bez, gruppe = rg
            roh.append((tid, name, bez, gruppe, r, quelle))

    gruppe_von = personen_gruppieren({z[1] for z in roh}, alias_laden())
    # vorhandene Künstler über dieselbe Vergleichsform finden; mehrere -> der mit Alben
    mit_alben = {r[0] for r in con.execute("SELECT DISTINCT kuenstler_id FROM album_kuenstler WHERE rolle='album'")}
    vorhanden = {}
    for kid, name in con.execute("SELECT id, name FROM kuenstler"):
        g = personen_gruppieren([name], alias_laden())[name]
        alt = vorhanden.get(g)
        if alt is None or (kid in mit_alben and alt not in mit_alben):
            vorhanden[g] = kid
    schreibweisen = collections.defaultdict(collections.Counter)
    for z in roh:
        schreibweisen[gruppe_von[z[1]]][z[1]] += 1
    ids = dict(con.execute("SELECT schluessel, id FROM kuenstler"))
    namen_von = dict(con.execute("SELECT id, name FROM kuenstler"))
    pid, neu = {}, 0
    for g, zaehler in schreibweisen.items():
        # Anzeigename: häufigste Schreibweise, aber nicht ganz in Großbuchstaben,
        # wenn es eine andere gibt (Qobuz liefert oft "MICK JAGGER")
        name = sorted(zaehler.items(), key=lambda x: (x[0].isupper(), -x[1], x[0]))[0][0]
        if g in vorhanden:
            kid = pid[g] = vorhanden[g]
            # Personen ohne eigene Alben: Großschreibung ersetzen (Albumkünstler
            # behalten ihre Schreibweise - ABBA, MGMT)
            alt = namen_von.get(kid) or ""
            if kid not in mit_alben and alt.isupper() and not name.isupper() \
                    and lesemodell.schluessel(name) == lesemodell.schluessel(alt):
                con.execute("UPDATE kuenstler SET name=?, sortname=? WHERE id=?", (name, name, kid))
            continue
        k = lesemodell.schluessel(name)
        if k in ids:
            pid[g] = ids[k]
            continue
        cur = con.execute("INSERT INTO kuenstler(name, schluessel, sortname, erstellt) VALUES (?,?,?,?)",
                          (name, k, name, jetzt))
        ids[k] = pid[g] = cur.lastrowid
        neu += 1
    gesehen, zeilen = set(), []
    for tid, name, bez, gruppe, r, quelle in roh:
        kid = pid[gruppe_von[name]]
        if (tid, kid, bez) in gesehen:
            continue
        gesehen.add((tid, kid, bez))
        zeilen.append((tid, kid, bez, gruppe, r, "tag:" + quelle))
    con.executemany("INSERT INTO mitwirkung(track_id, kuenstler_id, rolle, gruppe, roh, quelle) "
                    "VALUES (?,?,?,?,?,?)", zeilen)
    return {"mitwirkungen": len(zeilen), "personen": len(pid), "personen_neu": neu}


# ------------------------------------------------------------------ Lesen

def _personen(zeilen):
    """[(kid, name, rolle, gruppe, quelle)] -> je Person {id, name, rollen, gruppe, quellen}."""
    je = collections.OrderedDict()
    for kid, name, r, gruppe, quelle in zeilen:
        p = je.setdefault(kid, {"id": kid, "name": name, "rollen": [], "gruppe": gruppe, "quellen": [],
                                "_rg": []})
        if r not in p["rollen"]:
            p["rollen"].append(r)
            p["_rg"].append((r, gruppe))
        if GRUPPEN_RANG.get(gruppe, 9) < GRUPPEN_RANG.get(p["gruppe"], 9):
            p["gruppe"] = gruppe
        q = quelle.split(":", 1)[-1]
        if q not in p["quellen"]:
            p["quellen"].append(q)
    for p in je.values():
        # Rollen nach Gruppe ordnen: Musik vor Komposition vor Produktion ...
        p["_rg"].sort(key=lambda x: GRUPPEN_RANG.get(x[1], 9))
        p["rollen"] = [r for r, _ in p["_rg"]]
    return list(je.values())


def _nur_kurz(p):
    """Kopie für die Kurzanzeige: nur Rollen aus Musik und Komposition."""
    return {k: v for k, v in p.items() if k != "_rg"} | {
        "rollen": [r for r, g in p["_rg"] if g in KURZ_GRUPPEN] or p["rollen"]}


def _ohne_intern(p):
    return {k: v for k, v in p.items() if k != "_rg"}


def _ordnen(personen, klassik=False):
    def rang(p):
        k = 0 if klassik and any(r in KLASSIK_ZUERST for r in p["rollen"]) else 1
        return (k, GRUPPEN_RANG.get(p["gruppe"], 9), p["name"].casefold())
    return sorted(personen, key=rang)


def fuer_album(con, track_ids, klassik=False, kurz=3):
    """Kurzanzeige je Titel und Block „Auf allen Titeln".
    -> ({track_id: {"kurz": [...], "weitere": n}}, [auf_allen])"""
    if not track_ids:
        return {}, []
    platz = ",".join("?" * len(track_ids))
    je_titel = collections.defaultdict(list)
    for tid, kid, name, r, gruppe, quelle in con.execute(
            "SELECT m.track_id, m.kuenstler_id, k.name, m.rolle, m.gruppe, m.quelle FROM mitwirkung m "
            "JOIN kuenstler k ON k.id = m.kuenstler_id WHERE m.track_id IN (%s) ORDER BY m.rowid" % platz,
            list(track_ids)):
        je_titel[tid].append((kid, name, r, gruppe, quelle))
    personen = {tid: _personen(z) for tid, z in je_titel.items()}
    # auf allen Titeln (mit Mitwirkenden) in Musik/Komposition – nur bei mehr als einem Titel
    mit = [tid for tid in track_ids if personen.get(tid)]
    allen = set()
    if len(mit) > 1:
        allen = set.intersection(*[{p["id"] for p in personen[t] if p["gruppe"] in KURZ_GRUPPEN} for t in mit])
    block = {}
    for t in mit:
        for p in personen[t]:
            if p["id"] in allen and p["gruppe"] in KURZ_GRUPPEN:
                k = _nur_kurz(p)
                b = block.setdefault(p["id"], {**k, "rollen": []})
                for r in k["rollen"]:
                    if r not in b["rollen"]:
                        b["rollen"].append(r)
    aus = {}
    for tid in track_ids:
        ps = [_nur_kurz(p) for p in personen.get(tid, []) if p["gruppe"] in KURZ_GRUPPEN and p["id"] not in allen]
        ps = _ordnen(ps, klassik)
        aus[tid] = {"kurz": ps[:kurz], "weitere": max(0, len(personen.get(tid, [])) - len(ps[:kurz])),
                    "gesamt": len(personen.get(tid, []))}
    return aus, _ordnen(list(block.values()), klassik)


def liste(con, track_ids):
    """Volle Liste, nach Gruppe: [{gruppe, personen}]."""
    if not track_ids:
        return []
    platz = ",".join("?" * len(track_ids))
    zeilen = con.execute(
        "SELECT m.kuenstler_id, k.name, m.rolle, m.gruppe, m.quelle FROM mitwirkung m "
        "JOIN kuenstler k ON k.id = m.kuenstler_id WHERE m.track_id IN (%s) ORDER BY m.rowid" % platz,
        list(track_ids)).fetchall()
    je = collections.defaultdict(list)
    for z in zeilen:
        je[z[3]].append(z)
    return [{"gruppe": g, "personen": sorted([_ohne_intern(p) for p in _personen(je[g])],
                                             key=lambda p: p["name"].casefold())}
            for g in sorted(je, key=lambda g: GRUPPEN_RANG.get(g, 9))]
