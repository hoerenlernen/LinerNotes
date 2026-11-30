# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
suche.py – gegliederte Suche über das Lesemodell (Stufe E).

Ein Suchfeld, Ergebnisse in Gruppen: Künstler · Alben (Werke) · Titel ·
Mitwirkende · Genres. Gruppen ohne Treffer entfallen.

INDEX
=====
Virtuelle FTS5-Tabelle `suche`, neu aufgebaut am Ende jedes
Lesemodell-Laufs (nach Werken und Mitwirkenden), in derselben Transaktion:
lesende Verbindungen sehen bis zum Commit den alten Index.

  art      kuenstler | werk | titel | mitwirkende | genre
  ref      ID (Künstler, Werk, Track) bzw. Genre-Name
  text     wonach in erster Linie gesucht wird (Name, Werk-, Songtitel)
  zusatz   Kontext, der mitgefunden werden soll (Interpret, Album, Rollen)
  gewicht  Hörzahl/Umfang für die Reihenfolge bei Gleichstand
  daten    was die App anzeigt (JSON), damit die Abfrage ohne Joins auskommt

Tokenizer `unicode61 remove_diacritics 2`: Björk = Bjork, Motörhead =
Motorhead; Satzzeichen trennen (AC/DC = ac dc). Alben stehen je WERK einmal
im Index, Titel nur aus der Hauptausgabe – sonst stünde ein Song so oft da,
wie es Ausgaben gibt.

Rückfall ohne Treffer: `suche_tri` (trigram) über `text`, Kandidaten über
gemeinsame Dreiergruppen, dann Ähnlichkeit in Python (Tippfehler wie
„Motorhed“). Solche Treffer sind als `aehnlich` markiert.

ABFRAGE
=======
Die Eingabe wird nie als FTS-Syntax ausgewertet: nur Wörter (\\w+), jedes in
Anführungszeichen, das letzte als Präfix (Tippen, Diktat). „und“, „and“
und „&“ fallen weg (Titel schreiben mal das eine, mal das andere).
Titel und Mitwirkende brauchen ein Suchwort im Namen selbst (Kontext allein
reicht dort nicht). Reihenfolge je Gruppe: exakter Name, dann Wortanfang, dann alle Wörter im
Namen, dann Treffer nur im Kontext; bei Gleichstand Gewicht, dann bm25.

Nur Standardbibliothek; läuft auch unter musik_master.
"""
import difflib
import json
import os
import re
import unicodedata

GRUPPEN = ("kuenstler", "alben", "titel", "mitwirkende", "genres")
ART = {"kuenstler": "kuenstler", "alben": "werk", "titel": "titel",
       "mitwirkende": "mitwirkende", "genres": "genre"}
FUELLWORTE = {"und", "and", "&"}
# Titel und Mitwirkende brauchen mindestens ein Wort im Namen selbst: sonst
# füllt „dylan“ die Titelgruppe mit jedem Dylan-Song (Interpret im Kontext)
# und „schlagzeug“ die Mitwirkenden mit allen Schlagzeugern.
NUR_IM_NAMEN = ("titel", "mitwirkende")
KANDIDATEN = 300
AEHNLICH_AB = 0.8


# ------------------------------------------------------------------ Aufbau

def _norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return " ".join(re.findall(r"\w+", s))


def _tags(tj):
    try:
        t = json.loads(tj or "{}")
    except ValueError:
        return {}
    return t if isinstance(t, dict) else {}


def _erster(t, schluessel):
    v = t.get(schluessel)
    if isinstance(v, list):
        v = v[0] if v else None
    return v if isinstance(v, str) and v.strip() else None


def _jahr(w):
    m = re.match(r"\d{4}", str(w or ""))
    return int(m.group(0)) if m else None


def aufbauen(con):
    """Index neu füllen. Läuft in der Transaktion des Aufrufers. -> Statistik."""
    try:
        con.execute("DROP TABLE IF EXISTS suche")
        con.execute("DROP TABLE IF EXISTS suche_tri")
        con.execute("CREATE VIRTUAL TABLE suche USING fts5(art UNINDEXED, ref UNINDEXED, text, zusatz, "
                    "gewicht UNINDEXED, daten UNINDEXED, "
                    "tokenize = 'unicode61 remove_diacritics 2', prefix = '2 3')")
        con.execute("CREATE VIRTUAL TABLE suche_tri USING fts5(text, tokenize = 'trigram remove_diacritics 1')")
    except Exception as e:                       # SQLite ohne FTS5: Suche bleibt beim alten Weg
        return {"suche": 0, "suche_fehler": str(e)}

    zeilen = []
    hoeren = dict(con.execute("SELECT werk_id, anzahl FROM werk_hoeren"))
    werk_von = dict(con.execute("SELECT album_id, werk_id FROM album_werk"))
    album_k = {}
    for aid, kid in con.execute("SELECT album_id, kuenstler_id FROM album_kuenstler WHERE rolle='album' "
                                "ORDER BY album_id, kuenstler_id"):
        album_k.setdefault(aid, []).append(kid)

    # Künstler mit eigenen Alben (Albumrolle)
    titel_mit = dict(con.execute("SELECT kuenstler_id, count(DISTINCT track_id) FROM mitwirkung "
                                 "GROUP BY kuenstler_id"))
    for kid, name, alben, werke in con.execute(
            "SELECT k.id, k.name, count(DISTINCT ak.album_id), "
            "group_concat(DISTINCT aw.werk_id) FROM kuenstler k "
            "JOIN album_kuenstler ak ON ak.kuenstler_id = k.id AND ak.rolle = 'album' "
            "LEFT JOIN album_werk aw ON aw.album_id = ak.album_id GROUP BY k.id"):
        ws = [int(w) for w in (werke or "").split(",") if w]
        n_werke = len(ws) or alben
        gewicht = sum(hoeren.get(w, 0) for w in ws) + n_werke
        d = {"id": kid, "name": name, "alben": n_werke}
        if titel_mit.get(kid):
            d["titel_mit"] = titel_mit[kid]
        zeilen.append(("kuenstler", kid, name, "", gewicht, d))

    # Mitwirkende ohne eigene Alben
    eigene = {k for ids in album_k.values() for k in ids}
    rollen = {}
    for kid, rolle, n in con.execute("SELECT kuenstler_id, rolle, count(*) FROM mitwirkung "
                                     "GROUP BY kuenstler_id, rolle ORDER BY kuenstler_id, count(*) DESC"):
        rollen.setdefault(kid, []).append(rolle)
    for kid, name in con.execute("SELECT id, name FROM kuenstler WHERE id IN "
                                 "(SELECT DISTINCT kuenstler_id FROM mitwirkung)"):
        if kid in eigene:
            continue
        r = rollen.get(kid, [])[:3]
        zeilen.append(("mitwirkende", kid, name, " ".join(r), titel_mit.get(kid, 0),
                       {"id": kid, "name": name, "rollen": r, "titel": titel_mit.get(kid, 0)}))

    # Werke (je Werk eine Zeile, Hauptausgabe zeigt), sonst Alben ohne Werk
    import werke as werke_mod
    alben = {r[0]: r for r in con.execute(
        "SELECT id, album, artist, jahr, tags_json, tracks, dauer_s FROM album")}
    ausgaben = dict(con.execute("SELECT werk_id, count(DISTINCT ausgabe) FROM album_werk GROUP BY werk_id"))
    haupt_ausgabe = {}
    for wid, titel, jahr, haupt in con.execute("SELECT id, titel, jahr, haupt_album_id FROM werk "
                                               "WHERE id IN (SELECT werk_id FROM album_werk)"):
        a = alben.get(haupt)
        if not a:
            continue
        name = werke_mod.ohne_disc(a[1] or "") or titel or a[1]
        ks = album_k.get(haupt, [])
        d = {"werk_id": wid, "album_id": haupt, "album": name, "artist": a[2], "jahr": jahr or _jahr(a[3]),
             "ausgaben": ausgaben.get(wid, 1), "kuenstler_id": ks[0] if ks else None}
        zeilen.append(("werk", wid, name, a[2] or "", hoeren.get(wid, 0), d))
        haupt_ausgabe[wid] = haupt
    for aid, a in alben.items():
        if aid in werk_von:
            continue
        ks = album_k.get(aid, [])
        d = {"werk_id": None, "album_id": aid, "album": a[1], "artist": a[2], "jahr": _jahr(a[3]),
             "ausgaben": 1, "kuenstler_id": ks[0] if ks else None}
        zeilen.append(("werk", "a%d" % aid, a[1] or "", a[2] or "", 0, d))

    # Titel nur aus der Hauptausgabe (mit ihren Disc-Teilen)
    ausgabe_von = dict(con.execute("SELECT album_id, ausgabe FROM album_werk"))
    haupt_ausgaben = {ausgabe_von.get(h, h) for h in haupt_ausgabe.values()}
    for tid, aid, disc, nr, titel, dauer, tj, pfad in con.execute(
            "SELECT id, album_id, disc, nr, titel, dauer_s, tags_json, pfad FROM track"):
        if aid in werk_von and ausgabe_von.get(aid, aid) not in haupt_ausgaben:
            continue
        a = alben.get(aid)
        if not a or not titel:
            continue
        artist = _erster(_tags(tj), "artist") or a[2] or ""
        album = werke_mod.ohne_disc(a[1] or "") or a[1] or ""
        ks = album_k.get(aid, [])
        d = {"track_id": tid, "album_id": aid, "disc": disc or 1, "nr": nr, "titel": titel,
             "artist": artist, "album": album, "dauer_s": dauer, "kuenstler_id": ks[0] if ks else None,
             "pfad": pfad}
        zeilen.append(("titel", tid, titel, "%s %s" % (artist, album), hoeren.get(werk_von.get(aid), 0), d))

    # Genres
    for genre, n in con.execute("SELECT genre, count(*) FROM album WHERE coalesce(genre, '') <> '' "
                                "GROUP BY genre"):
        zeilen.append(("genre", genre, genre, "", n, {"genre": genre, "alben": n}))

    con.executemany("INSERT INTO suche(art, ref, text, zusatz, gewicht, daten) VALUES (?,?,?,?,?,?)",
                    [(art, str(ref), text, zusatz, gewicht, json.dumps(d, ensure_ascii=False))
                     for art, ref, text, zusatz, gewicht, d in zeilen])
    con.execute("INSERT INTO suche_tri(rowid, text) SELECT rowid, text FROM suche")
    zahl = {}
    for art, *_ in zeilen:
        zahl[art] = zahl.get(art, 0) + 1
    return {"suche": len(zeilen), "suche_je_art": zahl}


# ------------------------------------------------------------------ Abfrage

def woerter(text):
    return [w for w in _norm(text).split() if w not in FUELLWORTE]


def ausdruck(text):
    """Sichere FTS5-Abfrage aus freiem Text, oder None."""
    w = woerter(text)
    if not w:
        return None
    teile = ['"%s"' % x for x in w[:-1]] + ['"%s"*' % w[-1]]
    return " ".join(teile)


KLAMMER = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")


def _kern(text):
    """Text ohne Klammerzusätze: „London Calling (Remastered)“ -> „london calling“."""
    return _norm(KLAMMER.sub(" ", text or "")) or _norm(text)


def _stufe(text, q_woerter):
    t = _kern(text)
    q = " ".join(q_woerter)
    if t == q:
        return 0
    if t.startswith(q):
        return 1
    tw = t.split()
    if all(any(x.startswith(w) for x in tw) for w in q_woerter):
        return 2
    return 3


def _gruppe(con, art, expr, q_woerter, anzahl, ab=0):
    zeilen = con.execute(
        "SELECT text, gewicht, daten, bm25(suche, 0, 0, 10.0, 1.0) FROM suche "
        "WHERE suche MATCH ? AND art = ? ORDER BY rank LIMIT ?", (expr, art, KANDIDATEN)).fetchall()
    if art in NUR_IM_NAMEN:
        zeilen = [z for z in zeilen if _im_namen(z[0], q_woerter)]
    zeilen.sort(key=lambda z: (_stufe(z[0], q_woerter), -(z[1] or 0), bool(KLAMMER.search(z[0] or "")), z[3]))
    return len(zeilen), [json.loads(z[2]) for z in zeilen[ab:ab + anzahl]]


def _im_namen(text, q_woerter):
    """Mindestens ein tragendes Wort (ab 3 Zeichen, sonst irgendeins) im Namen."""
    tragend = [w for w in q_woerter if len(w) >= 3] or q_woerter
    tw = _norm(text).split()
    return any(x.startswith(w) for w in tragend for x in tw)


def _aehnlich(con, text, je):
    w = woerter(text)
    q = " ".join(w)
    drei = sorted({x[i:i + 3] for x in w if len(x) >= 3 for i in range(len(x) - 2)})
    if not drei:
        return {}
    expr = " OR ".join('"%s"' % d for d in drei)
    ids = [r[0] for r in con.execute("SELECT rowid FROM suche_tri WHERE suche_tri MATCH ? "
                                     "ORDER BY rank LIMIT ?", (expr, KANDIDATEN))]
    if not ids:
        return {}
    platz = ",".join("?" * len(ids))
    treffer = []
    for art, text_z, gewicht, daten in con.execute(
            "SELECT art, text, gewicht, daten FROM suche WHERE rowid IN (%s)" % platz, ids):
        t = _norm(text_z)
        tw = t.split()
        n = len(w)
        fenster = [" ".join(tw[i:i + n]) for i in range(max(1, len(tw) - n + 1))] + [t]
        guete = max(difflib.SequenceMatcher(None, q, f).ratio() for f in fenster)
        if guete >= AEHNLICH_AB:
            treffer.append((art, -guete, -(gewicht or 0), json.loads(daten)))
    treffer.sort(key=lambda x: (x[1], x[2]))
    aus = {}
    for gruppe, art in ART.items():
        liste = [d for a, _, _, d in treffer if a == art][:je]
        if liste:
            aus[gruppe] = liste
    return aus


def suchen(con, text, je=8):
    """-> {gruppe: [...], "gesamt": {gruppe: n}, "aehnlich": bool}; leere Gruppen fehlen."""
    expr = ausdruck(text)
    if not expr:
        return {"gesamt": {}}
    q = woerter(text)
    aus, gesamt = {}, {}
    for gruppe, art in ART.items():
        n, liste = _gruppe(con, art, expr, q, je)
        if liste:
            aus[gruppe] = liste
            gesamt[gruppe] = n
    if not aus:
        aus = _aehnlich(con, text, je)
        if aus:
            aus["aehnlich"] = True
            gesamt = {g: len(v) for g, v in aus.items() if g in GRUPPEN}
    aus["gesamt"] = gesamt
    return aus


def gruppe(con, name, text, ab=0, anzahl=50):
    """Eine Gruppe vollständig (für „Alle zeigen“). -> {treffer, gesamt} oder None."""
    if name not in ART:
        return None
    expr = ausdruck(text)
    if not expr:
        return {"treffer": [], "gesamt": 0}
    n, liste = _gruppe(con, ART[name], expr, woerter(text), max(1, min(anzahl, 200)), max(0, ab))
    return {"treffer": liste, "gesamt": n}


def an():
    return os.environ.get("LINER_SUCHE", "liner").strip().lower() != "minim"
