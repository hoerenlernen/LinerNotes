"""Tests fuer cover_wahl - ohne Live-Geraete, mit Wegwerf-DB."""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

import cover_wahl  # noqa: E402


class CoverWahl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = sqlite3.connect(":memory:")
        self.con.execute("CREATE TABLE cover (album_id INTEGER PRIMARY KEY, datei TEXT)")
        for i in (1, 2):
            open(os.path.join(self.tmp.name, "%d.jpg" % i), "wb").write(b"x")
        self.con.execute("INSERT INTO cover VALUES (1, NULL)")
        self.con.execute("INSERT INTO cover VALUES (3, NULL)")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_datei_mit_zeile(self):
        self.assertEqual(cover_wahl.nachgeladen(self.con, self.tmp.name, 1),
                         os.path.join(self.tmp.name, "1.jpg"))

    def test_verwaiste_datei_wird_ignoriert(self):
        self.assertIsNone(cover_wahl.nachgeladen(self.con, self.tmp.name, 2))

    def test_zeile_ohne_datei(self):
        self.assertIsNone(cover_wahl.nachgeladen(self.con, self.tmp.name, 3))


if __name__ == "__main__":
    unittest.main()
