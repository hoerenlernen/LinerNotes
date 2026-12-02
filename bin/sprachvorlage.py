#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
"""Erzeugt app/sprachen/_vorlage.json aus en.json: alle englischen Texte als
Schlüssel mit leerem Wert. Für eine neue Sprache die Vorlage nach <code>.json
kopieren (z. B. fr.json) und die Werte ausfüllen. --pruefen: nur prüfen, ob
die Vorlage aktuell ist (Exit 1, wenn nicht)."""
import json
import os
import sys

ORDNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "sprachen")


def vorlage():
    en = json.load(open(os.path.join(ORDNER, "en.json"), encoding="utf-8"))
    return {"_hinweis": "Template for a new language: copy to <code>.json (e.g. fr.json for French), "
                        "translate each value from the English key. Keep %s and %d as they are. "
                        "Leave a value empty to fall back to English.",
            "rollen": {v: "" for v in sorted(set(en["rollen"].values()))},
            "texte": {v: "" for v in sorted(set(en["texte"].values()))}}


if __name__ == "__main__":
    ziel = os.path.join(ORDNER, "_vorlage.json")
    neu = json.dumps(vorlage(), ensure_ascii=False, indent=2) + "\n"
    if "--pruefen" in sys.argv:
        alt = open(ziel, encoding="utf-8").read() if os.path.exists(ziel) else ""
        sys.exit(0 if alt == neu else 1)
    open(ziel, "w", encoding="utf-8").write(neu)
    print(ziel)
