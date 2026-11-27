#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
#
# Bereitstellung auf dem Server, in dieser Reihenfolge:
#   1. Arbeitsbaum sauber (keine unversionierten Aenderungen an versionierten Dateien)
#   2. Abhaengigkeiten in .venv
#   3. Tests - isoliert von der echten Konfiguration (eigenes HOME, keine Geraete)
#   4. Dienst neu starten
#   5. /api/health muss antworten, sonst Abbruch mit Hinweis auf den Rueckweg
#
# Einstellungen: LINER_DIENST (systemd-Unit, Standard liner),
#                LINER_PORT (Standard 5060), LINER_PYTHON (Standard .venv).
set -euo pipefail
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HIER"
DIENST="${LINER_DIENST:-liner}"
PORT="${LINER_PORT:-5060}"
PYTHON="${LINER_PYTHON:-$HIER/.venv/bin/python}"

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Abbruch: Arbeitsbaum hat Aenderungen an versionierten Dateien:" >&2
    git status --short --untracked-files=no >&2
    exit 1
fi
echo "Stand: $(git rev-parse --short HEAD) ($(git rev-parse --abbrev-ref HEAD))"

[ -x "$PYTHON" ] || python3 -m venv "$HIER/.venv"
"$PYTHON" -m pip install -q -r requirements.txt

PRUEF_HOME="$(mktemp -d)"
trap 'rm -rf "$PRUEF_HOME"' EXIT
if ! env -u LINER_ENV HOME="$PRUEF_HOME" "$PYTHON" -m unittest discover -s tests >"$PRUEF_HOME/tests.log" 2>&1; then
    tail -30 "$PRUEF_HOME/tests.log" >&2
    echo "Abbruch: Tests fehlgeschlagen, Dienst NICHT neu gestartet." >&2
    exit 1
fi
echo "Tests: $(grep -E '^Ran ' "$PRUEF_HOME/tests.log")"

sudo systemctl restart "$DIENST"
for _ in $(seq 30); do
    if curl -fsS -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
        echo "Dienst $DIENST laeuft, /api/health ok."
        exit 0
    fi
    sleep 1
done
echo "FEHLER: /api/health antwortet nicht. Journal: journalctl -u $DIENST -n 50" >&2
echo "Rueckweg: vorherigen Stand auschecken und dieses Skript erneut starten." >&2
exit 1
