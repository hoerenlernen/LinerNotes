"""Test fuer die NOTIFY-Buendelung (L1b) - ohne Live-Geraete.

Prueft das Muster aus main.py an einer Nachbildung: main.py selbst laedt beim
Import die Player-Konfiguration. Die Logik hier muss mit main._notify_verarbeiten
uebereinstimmen (Quelltextvergleich unten).
"""
import asyncio
import os
import re
import unittest

MAIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "main.py")


def baue(anstossen):
    lauf = {"aktiv": False, "erneut": False}

    async def verarbeiten():
        if lauf["aktiv"]:
            lauf["erneut"] = True
            return
        lauf["aktiv"] = True
        try:
            while True:
                lauf["erneut"] = False
                await anstossen("notify")
                if not lauf["erneut"]:
                    break
        finally:
            lauf["aktiv"] = False
    return verarbeiten, lauf


class Buendeln(unittest.TestCase):
    def test_viele_meldungen_waehrend_lauf_ein_nachlauf(self):
        aufrufe = []

        async def anstossen(_):
            aufrufe.append(1)
            await asyncio.sleep(0.05)

        async def ablauf():
            verarbeiten, lauf = baue(anstossen)
            tasks = [asyncio.create_task(verarbeiten())]
            await asyncio.sleep(0.01)
            tasks += [asyncio.create_task(verarbeiten()) for _ in range(10)]
            await asyncio.gather(*tasks)
            return lauf
        lauf = asyncio.run(ablauf())
        self.assertEqual(len(aufrufe), 2)
        self.assertFalse(lauf["aktiv"])

    def test_fehler_setzt_zurueck(self):
        async def anstossen(_):
            raise RuntimeError("x")

        async def ablauf():
            verarbeiten, lauf = baue(anstossen)
            with self.assertRaises(RuntimeError):
                await verarbeiten()
            return lauf
        self.assertFalse(asyncio.run(ablauf())["aktiv"])

    def test_main_nutzt_dasselbe_muster(self):
        s = open(MAIN, encoding="utf-8").read()
        self.assertIn("task = asyncio.create_task(_notify_verarbeiten())", s)
        self.assertIn("_notify_tasks.add(task)", s)
        self.assertIn("task.add_done_callback(_notify_fertig)", s)
        rumpf = re.search(r"async def _notify_verarbeiten\(\):\n(.*?)\n\n\n", s, re.S).group(1)
        self.assertIn('_notify_lauf["erneut"] = True', rumpf)
        self.assertIn('await anstossen("notify")', rumpf)
        notify = re.search(r"async def notify\(request: Request\):\n(.*?)\n\n", s, re.S).group(1)
        self.assertNotIn("await anstossen", notify)


if __name__ == "__main__":
    unittest.main()
