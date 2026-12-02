# Mitmachen / Contributing

Beiträge zu Geräten, Dokumentation, Fehlern und Übersetzungen sind willkommen. Bitte beschreibe Problem und Änderung in einem Issue oder Pull Request. Für neue Player sind konkrete Modelle, Schnittstellen und Tests mit echter Hardware wichtig; siehe `doku/geraeteanbindung.md`.

Contributions to device support, documentation, fixes and translations are welcome. Describe the problem and change in an issue or pull request. Include exact device models, interfaces and real hardware checks for new integrations. Contributions to this repository are under GPL-3.0-only; retain existing notices. Hören-Lernen content belongs in its separate repository under its own licence.

Never commit credentials, local configuration, databases, music files or personal signing settings. Report bugs with revision, OS, player, playback source and reproduction steps. German or English is fine.

## Übersetzungen / Translations

Eine neue Sprache braucht keine Programmierkenntnisse: Issue mit der Vorlage „Translation“ öffnen, die Datei `uebersetzung-<code>.json` ausfüllen (eine Datei für App und Server) und anhängen. Wer selbst einträgt: `python3 bin/uebersetzung.py vorlage <code>`, ausfüllen, `python3 bin/uebersetzung.py einlesen uebersetzung-<code>.json`, dann die Tests laufen lassen. Gewünscht: Französisch, Italienisch, Spanisch – jede Sprache ist willkommen.

A new language needs no programming: open an issue with the “Translation” template, fill in `uebersetzung-<code>.json` (one file for app and server) and attach it. To add it yourself: `python3 bin/uebersetzung.py vorlage <code>`, translate, `python3 bin/uebersetzung.py einlesen uebersetzung-<code>.json`, then run the tests (`tests/test_sprache.py` checks that no key is missing). App texts live in `tvos/LinerNotes/Localizable.xcstrings` (base language English), server texts in `app/sprachen/` (`en.json`: German source → English; other languages: English → language, template `_vorlage.json`). New UI texts in Swift are written in English; server texts shown in the app go through `sprache.t()` and need an entry in `en.json`.

## Checks

Local checks (no real player required):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q app bin
```

For tvOS changes, also build the simulator target described in `tvos/README.md`. Automated tests mock hardware and do not prove compatibility with an untested streamer.
