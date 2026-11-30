# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
lesemodell.py – Kuenstler als eigene Eintraege, abgeleitet aus dem Index.

Tabellen (schema.sql):
  kuenstler(id, name, schluessel UNIQUE, sortname, mbid, erstellt)
  album_kuenstler(album_id, kuenstler_id, rolle, quelle)
      rolle:  album     – Albumkuenstler (albumartist, sonst artist)
              gast      – Trackkuenstler, die nicht Albumkuenstler sind, und
                          Gaeste aus "feat."; bei Samplern (VA) alle
                          Trackkuenstler -> Kuenstlerseite "Erscheint auf"
              komponist – aus composer, siehe unten
      quelle: tag | ordner (Rueckfall, wenn das Album keinen Kuenstlertag hat)

Regeln
- Schluessel = NFKC + casefold + Leerraum vereinheitlicht; Satzzeichen
  bleiben. So bleiben "-M-" und "M" sowie "Michel'le" und "MICHELLE" getrennt,
  "billy woods" und "Billy Woods" werden einer.
- Kuenstler-IDs werden nie geloescht oder neu vergeben (Merkliste, Verlauf und
  spaetere Verweise duerfen sich darauf verlassen). Der Anzeigename ist die
  haeufigste Schreibweise im aktuellen Lauf.
- Keine Trennung an "&" oder "," (Simon & Garfunkel, Earth, Wind & Fire);
  Gaeste nur an feat. / ft. / featuring / with / duet with.
- Sampler: Albumkuenstler aus LINER_VA (Standard: Various Artists, Various
  Interprets, Original Soundtrack, …) bekommen keine Seite.
- Komponisten: nur bei Klassik (Genre in LINER_KOMPONIST_GENRES, Standard
  Classical/Klassik) oder wenn der Komponist auch als Interpret in der
  Bibliothek steht. Sonst entstuenden ~7800 Songwriter-Eintraege ohne Alben.
- Sortname: fuehrender Artikel aus LINER_SORT_ARTIKEL (Standard "The, Die")
  ans Ende: "Beatles, The".

Aufbau komplett in einer Transaktion am Ende von index.py (nur Standard-
bibliothek, liest nur liner.db). album_kuenstler wird jedes Mal neu gefuellt,
kuenstler nur ergaenzt (Upsert).
"""
import collections
import json
import os
import re
import time
import unicodedata

VA_STANDARD = ("Various Artists", "Various Interprets", "Various", "VA",
               "Original Soundtrack", "Soundtrack", "Verschiedene Interpreten",
               "Divers", "Artistes divers")
KOMPONIST_GENRES_STANDARD = ("Classical", "Klassik", "Classique")
ARTIKEL_STANDARD = ("The", "Die")

GAST = re.compile(r"\s*[\(\[]?\s*\b(?:feat\.?|ft\.?|featuring|duet with|with)\s+", re.I)


def schluessel(name):
    s = unicodedata.normalize("NFKC", name or "").casefold()
    return re.sub(r"\s+", " ", s).strip()


def _liste(umgebung, standard):
    roh = os.environ.get(umgebung)
    if roh is None:
        return list(standard)
    return [x.strip() for x in roh.split(",") if x.strip()]


def sortname(name, artikel=None):
    artikel = ARTIKEL_STANDARD if artikel is None else artikel
    for a in artikel:
        if name.lower().startswith(a.lower() + " ") and len(name) > len(a) + 1:
            return "%s, %s" % (name[len(a) + 1:].strip(), name[:len(a)])
    return name


def namen_mit_gaesten(wert):
    """'A feat. B & C' -> ('A', ['B & C']); 'A (feat. B)' -> ('A', ['B'])."""
    teile = GAST.split(wert or "")
    haupt = teile[0].strip().rstrip("([").strip()
    if not haupt:                       # "With Confidence" ist ein Bandname
        return (wert or "").strip(), []
    gaeste = []
    for t in teile[1:]:
        t = t.strip().rstrip(")]").strip()
        if t:
            gaeste.append(t)
    return haupt, gaeste


def ordner_kuenstler(ordner):
    """Rueckfall ohne Kuenstlertag: 'Heatwave - Boogie Nights (2018)' -> 'Heatwave'."""
    basis = os.path.basename((ordner or "").rstrip("/"))
    if " - " in basis:
        return basis.split(" - ", 1)[0].strip()
    return ""


def _werte(tags, *namen):
    for n in namen:
        v = [x.strip() for x in (tags.get(n) or []) if x and x.strip()]
        if v:
            return v
    return []


def aufbauen(con, jetzt=None):
    """Lesemodell neu ableiten. Erwartet, dass schema.sql angewandt ist.
    Gibt eine kleine Statistik zurueck."""
    t0 = time.time()
    jetzt = jetzt or time.time()
    va = {schluessel(x) for x in _liste("LINER_VA", VA_STANDARD)}
    klassik = {schluessel(x) for x in _liste("LINER_KOMPONIST_GENRES", KOMPONIST_GENRES_STANDARD)}
    artikel = _liste("LINER_SORT_ARTIKEL", ARTIKEL_STANDARD)

    schreibweisen = collections.defaultdict(collections.Counter)
    zuordnung = {}               # (album_id, schluessel, rolle) -> quelle
    komponisten = []             # (album_id, schluessel, ist_klassik, albumkuenstler)

    def merken(name, aid, rolle, quelle):
        name = re.sub(r"\s+", " ", name or "").strip()
        k = schluessel(name)
        if not k or k in va:
            return None
        schreibweisen[k][name] += 1
        zuordnung.setdefault((aid, k, rolle), quelle)
        return k

    alben = {}
    for aid, ordner, tj, genre in con.execute(
            "SELECT id, ordner, tags_json, genre FROM album"):
        at = json.loads(tj or "{}")
        werte = _werte(at, "albumderartist", "albumartist") or _werte(at, "artist")[:1]
        quelle = "tag"
        if not werte:
            rueck = ordner_kuenstler(ordner)
            werte, quelle = ([rueck], "ordner") if rueck else ([], "tag")
        eigene, sampler = set(), False
        for w in werte:
            haupt, gaeste = namen_mit_gaesten(w)
            if schluessel(haupt) in va:
                sampler = True
                continue
            k = merken(haupt, aid, "album", quelle)
            if k:
                eigene.add(k)
            for g in gaeste:
                merken(g, aid, "gast", quelle)
        alben[aid] = (eigene, sampler, schluessel(genre or "") in klassik)

    for aid, tj in con.execute("SELECT album_id, tags_json FROM track"):
        if aid not in alben:
            continue
        eigene, _, ist_klassik = alben[aid]
        tt = json.loads(tj or "{}")
        for w in _werte(tt, "artist"):
            haupt, gaeste = namen_mit_gaesten(w)
            for n in [haupt] + gaeste:
                if schluessel(n) not in eigene:
                    merken(n, aid, "gast", "tag")
        for w in _werte(tt, "composer"):
            komponisten.append((aid, w, ist_klassik, eigene))

    interpreten = set(schreibweisen)
    for aid, name, ist_klassik, eigene in komponisten:
        k = schluessel(name)
        if not k or k in eigene:
            continue
        if ist_klassik or k in interpreten:
            merken(name, aid, "komponist", "tag")

    # Kuenstler: ergaenzen, nie loeschen; Name = haeufigste Schreibweise
    ids = dict(con.execute("SELECT schluessel, id FROM kuenstler"))
    neu = 0
    for k, zaehler in schreibweisen.items():
        name = sorted(zaehler.items(), key=lambda x: (-x[1], x[0]))[0][0]
        if k in ids:
            con.execute("UPDATE kuenstler SET name=?, sortname=? WHERE id=? "
                        "AND (name IS NOT ? OR sortname IS NOT ?)",
                        (name, sortname(name, artikel), ids[k], name, sortname(name, artikel)))
        else:
            cur = con.execute("INSERT INTO kuenstler(name, schluessel, sortname, erstellt) "
                              "VALUES (?,?,?,?)", (name, k, sortname(name, artikel), jetzt))
            ids[k] = cur.lastrowid
            neu += 1

    con.execute("DELETE FROM album_kuenstler")
    con.executemany(
        "INSERT INTO album_kuenstler(album_id, kuenstler_id, rolle, quelle) VALUES (?,?,?,?)",
        [(aid, ids[k], rolle, q) for (aid, k, rolle), q in zuordnung.items()])
    rollen = collections.Counter(r for _, _, r in zuordnung)
    import werke
    import mitwirkende
    import suche
    w = werke.aufbauen(con, jetzt)
    m = mitwirkende.aufbauen(con, jetzt)
    s = suche.aufbauen(con)
    return {**w, **m, **s, "kuenstler": len(ids), "neu": neu, "zuordnungen": len(zuordnung),
            "album": rollen["album"], "gast": rollen["gast"],
            "komponist": rollen["komponist"],
            "sampler": sum(1 for e in alben.values() if e[1]),
            "sekunden": round(time.time() - t0, 1)}
