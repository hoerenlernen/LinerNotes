"""Deutsches Zahlenformat und Textbloecke eines Albums."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import notes  # noqa: E402


class Format(unittest.TestCase):
    def test_deutsch_ueberall_gleich(self):
        self.assertEqual(notes.format_deutsch(16, 44100), "16 Bit / 44,1 kHz")
        self.assertEqual(notes.format_deutsch(24, 96000), "24 Bit / 96 kHz")
        self.assertEqual(notes.format_deutsch(24, 88200), "24 Bit / 88,2 kHz")
        self.assertEqual(notes.Aufloeser._qualitaet({"bits": 16, "samplerate": 44100, "codec": "FLAC",
                                                    "lossless": True}, None),
                         "16 Bit / 44,1 kHz · FLAC · verlustfrei")


class Texte(unittest.TestCase):
    def test_textbloecke_aus_tags(self):
        tags = {"description": ["Ein langer Text über das Album, wie er im Booklet steht. " * 3],
                "personnel": ["Doyle Bramhall II - guitar"]}
        b = notes.textbloecke(tags, "Out Of The Blues", "Boz Scaggs")
        self.assertEqual([x["feld"] for x in b], [f for f, _ in notes.EIGENE_FELDER if f in tags])
        self.assertTrue(all(x["text"] for x in b))
        self.assertEqual(notes.textbloecke({}, "X", "Y"), [])


if __name__ == "__main__":
    unittest.main()
