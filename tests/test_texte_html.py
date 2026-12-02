"""Albumtexte mit HTML (Qobuz-Beschreibungen) werden zu Fließtext – ohne Netz."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import notes  # noqa: E402


class HtmlZuText(unittest.TestCase):
    def test_qobuz_beschreibung(self):
        # Ausgedachter Text (keine echte Beschreibung im öffentlichen Repo).
        roh = ("<p>Die Band spielt hier lauter als je zuvor. „<em>Endlich wieder Strom.</em>“ Ein Satz."
               "<br /><br />Die Orgel bleibt im Hintergrund.<br/>Neue Zeile &amp; mehr.</p><p>Zweiter Absatz.</p>")
        t = notes._entities_aufloesen(notes._html_zu_text(roh))
        self.assertEqual(t, "Die Band spielt hier lauter als je zuvor. „Endlich wieder Strom.“ Ein Satz.\n\n"
                            "Die Orgel bleibt im Hintergrund.\nNeue Zeile & mehr.\n\nZweiter Absatz.")

    def test_ohne_html_unveraendert(self):
        for t in ["Rock & Roll < 1960 > 1950", "a <b ist kein Tag", "Text\n\nmit Absatz"]:
            self.assertEqual(notes._html_zu_text(t), t)

    def test_im_textblock(self):
        b = notes.textbloecke({"description": ["<p>Über <em>Testalbum</em>.</p>"]}, "Testalbum",
                              "Testband")
        self.assertEqual(b[0]["text"], "Über Testalbum.")


if __name__ == "__main__":
    unittest.main()
