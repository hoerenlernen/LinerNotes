# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""
werke.py – Ausgaben desselben Albums zu einem Werk zusammenfassen.

Ein WERK ist "das Album" (Master of Reality), eine AUSGABE eine konkrete
Pressung (Original, Deluxe 2009, Remaster). Eine Ausgabe kann aus mehreren
Alben-Einträgen bestehen, wenn ihre Discs in eigenen Ordnern liegen
("Past Lives (CD1)", "Past Lives (CD2)") – diese TEILE spielen zusammen.

Regeln (Plan C-1, gemessen 28.11.: 3873 Alben -> 3834 Werke):
- Werk-Schlüssel = Albumkünstler-IDs (Sampler: VA-Name) + Titel ohne
  Zusätze (Remaster, Deluxe, Expanded, Edition, Version, Jahr/Katalog-
  nummer in Klammern, HD/bit/kHz, Disc-Angaben), nur Buchstaben/Ziffern:
  "Vol. 4" = "Vol.4". Nummern bleiben (Soul Music 01 ≠ 02).
- Verschiedene Jahre trennen, wenn (a) beide aus `originaldate` stammen,
  oder (b) keine der beiden Ausgaben einen Zusatz (Deluxe, Remaster …) im
  Titel oder Ordner trägt: zwei gleichnamige Alben ohne Zusatz aus
  verschiedenen Jahren sind verschiedene Werke (Fleetwood Mac 1968 und das
  1975er Album in der Ausgabe 2018). Mit Zusatz ist die spätere eine
  Neuausgabe (Sabbath Bloody Sabbath 1973 / „(1986 …)").
- Ausgabe = gleicher Titel und Ordner, wenn man nur die Disc-Angabe
  weglässt. Teile sortiert nach Disc-Nummer.
- Hauptausgabe: Titel ohne Zusatz vor Zusatz, dann meiste Titel, dann
  Auflösung, dann kleinste Album-ID.
- Einzelfälle in einer Datei (LINER_WERK_AUSNAHMEN, Standard
  data/werk-ausnahmen.json), nicht im Code:
      {"zusammen": [["Ordner A", "Ordner B"]], "getrennt": [["Ordner C"]]}
  "getrennt" macht jeden genannten Ordner zu einem eigenen Werk.
- LINER_WERKE=0: jedes Album ist sein eigenes Werk (Ausgaben einzeln).
- Werk-IDs werden nie gelöscht oder neu vergeben (wie Künstler-IDs).

Nur Standardbibliothek; läuft im Index (auch unter musik_master).
"""
import json
import os
import re
import time
import unicodedata

DISC = re.compile(r"\b(?:cd|disc|disk)\s*[-_.]?\s*(\d+)\b", re.I)
# "(CD1)" als eigene Klammer, sonst nur die Angabe selbst ("…, CD1)" behält die Klammer)
DISC_KLAMMER = re.compile(r"\s*[\(\[]\s*(?:cd|disc|disk)\s*[-_.]?\s*\d+\s*[\)\]]", re.I)
DISC_INNEN = re.compile(r"[,;]?\s*\b(?:cd|disc|disk)\s*[-_.]?\s*\d+\b", re.I)
ZUSATZ = re.compile(
    r"\s*[\(\[][^\)\]]*(remaster|edition|version|deluxe|expanded|anniversary|bonus|reissue|"
    r"mono|stereo|explicit|clean|\bhd\b|\d+\s*bit|khz|legacy|collector|special|super|"
    r"\b(19|20)\d\d\b|\b[a-z]{2,5}[\s-]?\d{3,}\b)[^\)\]]*[\)\]]"
    r"|\s+-\s+(\d+(th|st|nd|rd)\s+anniversary|deluxe|expanded|remaster(ed)?|special)\b.*$", re.I)


def _ascii(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()


def ohne_disc(titel):
    t = DISC_INNEN.sub("", DISC_KLAMMER.sub(" ", titel or ""))
    return re.sub(r"\s{2,}", " ", t).strip(" -–")


def disc_nummer(titel, ordner=""):
    for quelle in (titel or "", os.path.basename(ordner or "")):
        m = DISC.search(quelle)
        if m:
            return int(m.group(1))
    return None


def titel_schluessel(titel):
    t = ZUSATZ.sub("", ohne_disc(titel))
    return re.sub(r"[^a-z0-9]+", "", _ascii(t).lower())


FORMAT = re.compile(r"\s*\[\d+B-[\d.]+kHz\]|\s*\((19|20)\d\d\)\s*$", re.I)


def hat_zusatz(titel):
    """Trägt der Titel (oder Ordnername) einen Ausgaben-Zusatz? Format- und
    Jahresangabe am Ende eines Ordnernamens zählen nicht."""
    t = FORMAT.sub("", ohne_disc(titel))
    t = FORMAT.sub("", t)
    return bool(ZUSATZ.search(t))


def _trennen(a, b):
    if not (a["jahr"] and b["jahr"]) or a["jahr"] == b["jahr"]:
        return False
    if a["orig"] and b["orig"]:
        return True
    return not (a["zusatz"] or b["zusatz"])


def _ausnahmen():
    pfad = os.environ.get("LINER_WERK_AUSNAHMEN") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "werk-ausnahmen.json")
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        return ([list(g) for g in d.get("zusammen", [])], {o for g in d.get("getrennt", []) for o in g})
    except FileNotFoundError:
        return [], set()


def aufbauen(con, jetzt=None, originaljahr=None, tags=None):
    """Werke neu ableiten. Erwartet, dass das Lesemodell (album_kuenstler)
    schon aufgebaut ist. `originaljahr`/`tags` von katalog (Injektion
    vermeidet den Import-Kreis). Gibt eine kleine Statistik zurück."""
    import katalog
    originaljahr = originaljahr or katalog._originaljahr
    tags = tags or katalog._tags
    jetzt = jetzt or time.time()
    zusammen, getrennt = _ausnahmen()
    einzeln = os.environ.get("LINER_WERKE", "1") == "0"

    kuenstler = {}
    for aid, kid in con.execute("SELECT album_id, kuenstler_id FROM album_kuenstler WHERE rolle='album'"):
        kuenstler.setdefault(aid, []).append(kid)

    alben = []
    for aid, ordner, album, artist, jahr, tj, n, bits, rate in con.execute(
            "SELECT id, ordner, album, artist, jahr, tags_json, tracks, bits, samplerate FROM album"):
        t = tags(tj)
        k = ",".join(str(x) for x in sorted(kuenstler.get(aid, [])))
        k = ("k:" + k) if k else ("va:" + re.sub(r"[^a-z0-9]+", "", _ascii(artist).lower()))
        ts = titel_schluessel(album) or re.sub(r"[^a-z0-9]+", "", _ascii(album).lower()) or ("leer%d" % aid)
        alben.append({
            "id": aid, "ordner": ordner, "album": album or "", "tracks": n or 0,
            "guete": (bits or 0) * (rate or 0), "jahr": originaljahr(t, jahr),
            "orig": any(t.get(x) for x in ("originaldate", "originalyear")),
            "schluessel": ("a:%d" % aid) if einzeln else "%s|t:%s" % (k, ts),
            "zusatz": hat_zusatz(album) or hat_zusatz(os.path.basename(ordner or "")),
            "ausgabe": "%s|%s" % (ohne_disc(album).lower(), ohne_disc(os.path.basename(ordner or "")).lower()),
            "disc": disc_nummer(album, ordner)})

    # Gruppen nach Schlüssel, Trennung nach Originaljahr
    gruppen = {}
    for a in sorted(alben, key=lambda x: x["id"]):
        if a["ordner"] in getrennt:
            a["schluessel"] = "o:" + a["ordner"]
        gruppen.setdefault(a["schluessel"], []).append(a)
    werke = {}
    for schl, liste in gruppen.items():
        teile = []
        for a in liste:
            for g in teile:
                if any(_trennen(a, b) for b in g):
                    continue
                g.append(a)
                break
            else:
                teile.append([a])
        for i, g in enumerate(teile):
            key = schl if len(teile) == 1 else "%s|j:%s" % (schl, g[0]["jahr"] if g[0]["orig"] else "x%d" % i)
            werke[key] = g

    # Ausnahmen "zusammen": alle genannten Ordner in das Werk des ersten
    ordner_werk = {a["ordner"]: k for k, g in werke.items() for a in g}
    for satz in zusammen:
        ziele = [ordner_werk[o] for o in satz if o in ordner_werk]
        if len(ziele) < 2:
            continue
        haupt = ziele[0]
        for k in ziele[1:]:
            if k != haupt and k in werke:
                werke[haupt].extend(werke.pop(k))
                for a in werke[haupt]:
                    ordner_werk[a["ordner"]] = haupt

    # Werk-IDs: ergänzen, nie löschen
    ids = dict(con.execute("SELECT schluessel, id FROM werk"))
    neu = 0
    zeilen = []
    for key, g in werke.items():
        ausgaben = {}
        for a in g:
            ausgaben.setdefault(a["ausgabe"], []).append(a)
        def wahl(teile):
            vertreter = min(teile, key=lambda x: (x["disc"] or 0, x["id"]))
            return (hat_zusatz(vertreter["album"]), -sum(x["tracks"] for x in teile),
                    -max(x["guete"] for x in teile), min(x["id"] for x in teile))
        haupt_teile = min(ausgaben.values(), key=wahl)
        haupt = min(haupt_teile, key=lambda x: (x["disc"] or 0, x["id"]))
        titel = ohne_disc(haupt["album"]) or haupt["album"]
        jahr = min((a["jahr"] for a in g if a["jahr"]), default=None)
        if key in ids:
            con.execute("UPDATE werk SET titel=?, jahr=?, haupt_album_id=? WHERE id=?",
                        (titel, jahr, haupt["id"], ids[key]))
        else:
            ids[key] = con.execute(
                "INSERT INTO werk(schluessel, titel, jahr, haupt_album_id, erstellt) VALUES (?,?,?,?,?)",
                (key, titel, jahr, haupt["id"], jetzt)).lastrowid
            neu += 1
        for teile in ausgaben.values():
            vertreter = min(teile, key=lambda x: (x["disc"] or 0, x["id"]))
            for a in teile:
                zeilen.append((a["id"], ids[key], vertreter["id"], a["disc"]))

    con.execute("DELETE FROM album_werk")
    con.executemany("INSERT INTO album_werk(album_id, werk_id, ausgabe, teil) VALUES (?,?,?,?)", zeilen)
    mehr = sum(1 for g in werke.values() if len({a["ausgabe"] for a in g}) > 1)
    return {"werke": len(werke), "neu_werke": neu, "mit_ausgaben": mehr}


# ------------------------------------------------------------ Lesen
def werk_von_album(con, album_id):
    z = con.execute("SELECT werk_id, ausgabe FROM album_werk WHERE album_id=?", (album_id,)).fetchone()
    return (z[0], z[1]) if z else (None, None)


def teile_der_ausgabe(con, album_id):
    """Album-IDs der Ausgabe, zu der album_id gehört, in Disc-Reihenfolge
    (ein Album ohne Teile: nur es selbst)."""
    z = con.execute("SELECT ausgabe FROM album_werk WHERE album_id=?", (album_id,)).fetchone()
    if not z:
        return [album_id]
    return [r[0] for r in con.execute(
        "SELECT album_id FROM album_werk WHERE ausgabe=? ORDER BY COALESCE(teil, 0), album_id", (z[0],))]


def haupt_album(con, werk_id):
    z = con.execute("SELECT haupt_album_id FROM werk WHERE id=?", (werk_id,)).fetchone()
    return z[0] if z else None
