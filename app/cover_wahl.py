"""Auswahl des nachgeladenen Covers (L2, 2026-11-27).

Eine Datei data/cover/<id>.jpg gilt nur, wenn die Tabelle cover fuer diese
Album-ID eine Zeile hat. Album-IDs werden nach dem Loeschen eines Albums neu
vergeben; eine liegengebliebene Datei gehoerte sonst ungeprueft zum neuen
Album (so trug "Whitney" das Cover von "Baduizm")."""
import os


def nachgeladen(con, coverdir, album_id):
    """Pfad des nachgeladenen Covers oder None."""
    if not con.execute("SELECT 1 FROM cover WHERE album_id=?", (album_id,)).fetchone():
        return None
    pfad = os.path.join(coverdir, "%d.jpg" % album_id)
    return pfad if os.path.isfile(pfad) else None
