"""Albumauflösung per Pfadabgleich - ohne Netz und ohne Geraete.

MinimServer wird nachgebildet (Items mit res-URL wie im Betrieb, *XX-kodiert).
Faelle aus dem Live-Betrieb 28.11.: Making Movies (zwei Ausgaben, gleicher
Albumtag), Willie's Stash (Titel-Interpret != Albuminterpret, Apostroph),
Christone "Kingfish" Ingram (Anfuehrungszeichen im Namen).
"""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import aufloesung  # noqa: E402
import bibliothek  # noqa: E402
import notes  # noqa: E402

SICHER = set(b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._/()")


def url(rel, wurzel="Musik"):
    roh = ("%s/%s" % (wurzel, rel)).encode("utf-8")
    return "http://192.0.2.10:9790/minimserver/*/" + "".join(
        chr(b) if b in SICHER else "*%02x" % b for b in roh)


def item(rel, titel, album, artist, nr):
    return {"res_url": url(rel), "titel": titel, "album": album,
            "artist": artist, "nr": nr, "didl": "<DIDL-Lite/>"}


class FalscheBibliothek:
    def __init__(self, items):
        self.items = items
        self.anfragen = []

    def album_items(self, album):
        self.anfragen.append(("album", album))
        return [i for i in self.items if i["album"] == album]

    def titel_items(self, titel):
        self.anfragen.append(("titel", tuple(titel)))
        return [i for i in self.items if i["titel"] in titel]

    def album_titel(self, album, artist=None):
        return [i for i in self.items if i["album"] == album
                and (not artist or artist in (i["artist"] or ""))]


def db(alben):
    """alben: [(id, artist, album, bits, rate, [(pfad, disc, nr, titel)])]"""
    con = sqlite3.connect(":memory:")
    con.executescript(
        "CREATE TABLE album (id INTEGER PRIMARY KEY, artist TEXT, album TEXT, bits INTEGER, samplerate INTEGER);"
        "CREATE TABLE track (id INTEGER PRIMARY KEY, album_id INTEGER, pfad TEXT, disc INTEGER, nr INTEGER, titel TEXT);")
    for aid, artist, album, bits, rate, tracks in alben:
        con.execute("INSERT INTO album VALUES (?,?,?,?,?)", (aid, artist, album, bits, rate))
        for pfad, disc, nr, titel in tracks:
            con.execute("INSERT INTO track (album_id, pfad, disc, nr, titel) VALUES (?,?,?,?,?)",
                        (aid, pfad, disc, nr, titel))
    return con


def making_movies(bits_zweite=16):
    a = "Dire Straits - Making Movies (1980)"
    b = "Dire Straits - Making Movies (1980) [16B-44.1kHz]"
    titel = ["Tunnel Of Love", "Romeo And Juliet", "Skateaway", "Expresso Love",
             "Hand In Hand", "Solid Rock", "Les Boys"]
    alben = [(2008, "Dire Straits", "Making Movies", 16, 44100,
              [("%s/%02d. %s.flac" % (a, i + 1, t), 1, i + 1, t) for i, t in enumerate(titel)]),
             (3367, "Dire Straits", "Making Movies", bits_zweite, 44100,
              [("%s/%02d. %s.flac" % (b, i + 1, t), 1, i + 1, t) for i, t in enumerate(titel)])]
    items = []
    for ordner in (a, b):     # MinimServer liefert beide Ausgaben gemischt
        for i, t in enumerate(titel):
            items.append(item("%s/%02d. %s.flac" % (ordner, i + 1, t), t,
                              "Making Movies", "Dire Straits", i + 1))
    items.sort(key=lambda x: x["nr"])
    return db(alben), FalscheBibliothek(items)


class Pfad(unittest.TestCase):
    def test_relpfad_wurzel_und_kodierung(self):
        u = url("Christone Kingfish Ingram - Kingfish (2019)/12. That's Fine By Me.flac")
        self.assertEqual(notes.url_zu_relpfad(u, "Musik"),
                         "Christone Kingfish Ingram - Kingfish (2019)/12. That's Fine By Me.flac")
        self.assertIsNone(notes.url_zu_relpfad(u, "Andere"))
        self.assertEqual(notes.url_zu_relpfad(url("Björk - Post/01.flac")), "Björk - Post/01.flac")

    def test_relpfad_lehnt_ausbruch_und_fremde_urls_ab(self):
        for u in [url("../geheim.flac"), url("a/../../b.flac"), url("a//b.flac"),
                  "http://192.0.2.10:9790/minimserver/*/Musik/*2e*2e/x.flac",
                  "http://192.0.2.10/anderes/Musik/a.flac", "", None]:
            self.assertIsNone(notes.url_zu_relpfad(u, "Musik"), u)


class Aufloesung(unittest.TestCase):
    def test_making_movies_genau_eine_ausgabe(self):
        con, bib = making_movies()
        r = aufloesung.album_waehlen(bib, con, "Making Movies", "Dire Straits", "Musik")
        self.assertEqual(r["album_id"], 2008)            # Gleichstand -> kleinste ID
        self.assertEqual(len(r["posten"]), 7)
        ordner = {os.path.dirname(notes.url_zu_relpfad(p["res_url"])) for p in r["posten"]}
        self.assertEqual(len(ordner), 1)
        self.assertEqual([p["nr"] for p in r["posten"]], list(range(1, 8)))
        # Albumsuche nur einmal, obwohl zwei Kandidaten geprueft werden
        self.assertEqual([a for a in bib.anfragen if a[0] == "album"], [("album", "Making Movies")])

    def test_making_movies_bessere_qualitaet_gewinnt(self):
        con, bib = making_movies(bits_zweite=24)
        r = aufloesung.album_waehlen(bib, con, "Making Movies", "Dire Straits", "Musik")
        self.assertEqual(r["album_id"], 3367)

    def test_willies_stash_anderer_titelinterpret_und_apostroph(self):
        o = "Lukas Nelson - Willie and the Boys Willie's Stash Vol. 2 (2017) [24B-96kHz]"
        al = "Willie and the Boys: Willie's Stash Vol. 2"
        t = ["Move It On Over", "Mind Your Own Business", "Why Don't You Love Me"]
        con = db([(1296, "Lukas Nelson", al, 16, 44100,
                   [("%s/%02d. %s.flac" % (o, i + 1, x), 1, i + 1, x) for i, x in enumerate(t)])])
        bib = FalscheBibliothek([item("%s/%02d. %s.flac" % (o, i + 1, x), x, al, "Willie Nelson", i + 1)
                                 for i, x in enumerate(t)])
        for artist in ("Lukas Nelson", "Willie Nelson", None):
            r = aufloesung.album_waehlen(bib, con, al, artist, "Musik")
            self.assertEqual((r["album_id"], len(r["posten"])), (1296, 3), artist)

    def test_fehlender_titel_ueber_titelsuche_mit_apostroph(self):
        o = "Christone Kingfish Ingram - Kingfish (2019) [16B-44.1kHz]"
        t = ["Outside Of This Town", "Fresh Out", "That's Fine By Me"]
        con = db([(3814, 'Christone "Kingfish" Ingram', "Kingfish", 16, 44100,
                   [("%s/%02d. %s.flac" % (o, i + 1, x), 1, i + 1, x) for i, x in enumerate(t)])])
        items = [item("%s/%02d. %s.flac" % (o, i + 1, x), x, "Kingfish",
                      'Christone "Kingfish" Ingram', i + 1) for i, x in enumerate(t)]
        items[2]["album"] = "Kingfish (Bonus)"    # Albumtag weicht ab -> nur per Titel
        bib = FalscheBibliothek(items)
        r = aufloesung.album_aufloesen(bib, con, 3814, "Musik")
        self.assertEqual([p["titel"] for p in r["posten"]], t)
        self.assertIn(("titel", ("That's Fine By Me",)), bib.anfragen)

    def test_mehrdisc_reihenfolge_aus_der_db(self):
        o = "X - Doppel (2000)"
        tracks = [("%s/CD2/01. B1.flac" % o, 2, 1, "B1"), ("%s/CD1/10. A10.flac" % o, 1, 10, "A10"),
                  ("%s/CD1/02. A2.flac" % o, 1, 2, "A2")]
        con = db([(7, "X", "Doppel", 16, 44100, tracks)])
        bib = FalscheBibliothek([item(p, t, "Doppel", "X", nr) for p, _, nr, t in tracks])
        r = aufloesung.album_aufloesen(bib, con, 7, "Musik")
        self.assertEqual([p["titel"] for p in r["posten"]], ["A2", "A10", "B1"])

    def test_teilweise_und_keine_treffer(self):
        o = "Y - Teil (2001)"
        tracks = [("%s/%02d. T%d.flac" % (o, i, i), 1, i, "T%d" % i) for i in range(1, 5)]
        con = db([(8, "Y", "Teil", 16, 44100, tracks)])
        bib = FalscheBibliothek([item(p, t, "Teil", "Y", nr) for p, _, nr, t in tracks[:3]])
        r = aufloesung.album_aufloesen(bib, con, 8, "Musik")
        self.assertEqual((len(r["posten"]), r["gesamt"]), (3, 4))
        self.assertEqual(aufloesung.album_waehlen(FalscheBibliothek([]), con, "Teil", "Y")["posten"], [])
        self.assertEqual(aufloesung.album_aufloesen(bib, con, 999)["posten"], [])

    def test_rueckfall_ohne_index_nimmt_einen_ordner(self):
        con = db([])
        bib = FalscheBibliothek(
            [item("A - Z (1990)/01. a.flac", "a", "Z", "A", 1), item("A - Z (1990)/02. b.flac", "b", "Z", "A", 2),
             item("A - Z (2010)/01. a.flac", "a", "Z", "A", 1)])
        r = aufloesung.album_waehlen(bib, con, "Z", "A", "Musik")
        self.assertEqual([p["titel"] for p in r["posten"]], ["a", "b"])


class Suchkriterium(unittest.TestCase):
    """Maskierung und Seiten bei der echten Bibliothek-Klasse (SOAP nachgebildet)."""

    def _bib(self, seiten):
        b = bibliothek.Bibliothek(basis="http://192.0.2.10:9791", udn="x")
        gesendet = []

        def soap(aktion, args):
            gesendet.append(args)
            start = int(args["StartingIndex"])
            items = seiten[start:start + int(args["RequestedCount"])]
            didl = "".join('<item id="%d"><dc:title>T%d</dc:title><upnp:album>A</upnp:album>'
                           '<upnp:originalTrackNumber>%d</upnp:originalTrackNumber>'
                           '<res duration="0:03:00">http://192.0.2.10:9790/minimserver/*/Musik/A/%d.flac</res></item>'
                           % (n, n, n, n) for n in items)
            esc = didl.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            return "<Result>%s</Result><TotalMatches>%d</TotalMatches>" % (esc, len(seiten))
        b._soap = soap
        return b, gesendet

    def test_anfuehrungszeichen_maskiert_apostroph_bleibt(self):
        b, gesendet = self._bib([1])
        b.album_titel("Kingfish", 'Christone "Kingfish" Ingram')
        self.assertIn('upnp:artist contains "Christone \\"Kingfish\\" Ingram"', gesendet[0]["SearchCriteria"])
        b.titel_items(["That's Fine By Me", 'Say "Hi"'])
        k = gesendet[-1]["SearchCriteria"]
        self.assertIn('dc:title = "That\'s Fine By Me"', k)
        self.assertIn('dc:title = "Say \\"Hi\\""', k)
        self.assertIn(" or ", k)

    def test_mehr_als_200_titel_seitenweise(self):
        b, gesendet = self._bib(list(range(1, 257)))
        items = b.album_items("A")
        self.assertEqual(len(items), 256)
        self.assertEqual([g["StartingIndex"] for g in gesendet], ["0", "200"])


if __name__ == "__main__":
    unittest.main()
