#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 Goran Ristic and contributors
#
# Haelt den Index mit der Bibliothek in Deckung (z. B. naechtlich per Timer).
#
# Reihenfolge:
#   1. index.py     - neue und geaenderte Alben in den Index (Pflicht)
#   2. dr-scan.py   - DR fuer alles, was noch keins hat
#   3. enrich-alle  - externe Angaben fuer neue Alben, NUR mit
#                     LINER_PFLEGE_ANREICHERN=1 (ruft MusicBrainz, Cover Art
#                     Archive, Wikipedia, Last.fm ab; Standard: aus)
#   4. kuenstler-lastfm - aehnliche Kuenstler und Top-Songs (Last.fm), ebenfalls
#                     nur mit LINER_PFLEGE_ANREICHERN=1; je Lauf hoechstens
#                     LINER_PFLEGE_KUENSTLER_MAX Kuenstler (Standard 800)
#   5. lastfm-verlauf - Hoerhistorie (Erstlauf ganz, dann nur Neues) und
#                     Wiedergaben je Werk; ebenfalls nur mit ANREICHERN=1
#
# Jeder Schritt laeuft mit niedrigster Prioritaet: die Wiedergabe hat Vorrang.
# Musikdateien werden ausschliesslich gelesen.
#
# Schalter (Umgebung oder liner.env):
#   LINER_PFLEGE_DR=0           DR-Messung auslassen
#   LINER_PFLEGE_ANREICHERN=1   Anreicherung einschalten
#   LINER_PFLEGE_LOG=<pfad>     Protokoll (Standard data/pflege.log); "-" = nur stdout
set -uo pipefail
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HIER" || exit 1
PYTHON="${LINER_PYTHON:-$HIER/.venv/bin/python}"

# Schalter aus liner.env, ohne die Datei als Shell auszufuehren
schalter() {
    local name="$1" standard="$2" wert="${!1:-}"
    if [ -z "$wert" ]; then
        wert="$("$PYTHON" -c 'import sys; sys.path.insert(0,"app"); import os, umgebung; umgebung.laden(); print(os.environ.get(sys.argv[1], ""))' "$name" 2>/dev/null)"
    fi
    echo "${wert:-$standard}"
}
DR="$(schalter LINER_PFLEGE_DR 1)"
ANREICHERN="$(schalter LINER_PFLEGE_ANREICHERN 0)"
LOG="$(schalter LINER_PFLEGE_LOG "$HIER/data/pflege.log")"
KMAX="$(schalter LINER_PFLEGE_KUENSTLER_MAX 800)"
[ "$LOG" = "-" ] && LOG=""

V=(nice -n 19)
command -v ionice >/dev/null 2>&1 && V+=(ionice -c3)

melde() {
    local zeile; zeile="$(date '+%F %T') $*"
    echo "$zeile"
    [ -n "$LOG" ] && echo "$zeile" >> "$LOG"
}
lauf() {
    if [ -n "$LOG" ]; then "${V[@]}" "$@" >> "$LOG" 2>&1; else "${V[@]}" "$@"; fi
}
alben() {
    "$PYTHON" - <<'EOF' 2>/dev/null || echo 0
import os, sqlite3, sys
sys.path.insert(0, "app")
import umgebung; umgebung.laden()
db = os.environ.get("LINER_DB", os.path.join("data", "liner.db"))
try:
    print(sqlite3.connect("file:%s?mode=ro" % db, uri=True).execute("SELECT COUNT(*) FROM album").fetchone()[0])
except Exception:
    print(0)
EOF
}

[ -n "$LOG" ] && mkdir -p "$(dirname "$LOG")"
melde "--- Pflegelauf beginnt ---"

vorher="$(alben)"
if lauf "$PYTHON" bin/index.py; then
    melde "Index fertig: $vorher -> $(alben) Alben"
else
    melde "FEHLER: index.py fehlgeschlagen"
    exit 1
fi

if [ "$DR" = "1" ]; then
    if lauf "$PYTHON" bin/dr-scan.py --jobs 2; then
        melde "DR-Messung fertig"
    else
        melde "WARNUNG: dr-scan.py mit Fehler beendet"
    fi
fi

if [ "$ANREICHERN" = "1" ]; then
    if lauf bash bin/enrich-alle.sh; then
        melde "Anreicherung fertig"
    else
        melde "WARNUNG: Anreicherung mit Fehler beendet"
    fi
    if lauf "$PYTHON" bin/kuenstler-lastfm.py --hoechstens "$KMAX"; then
        melde "Kuenstler (Last.fm) fertig"
    else
        melde "WARNUNG: kuenstler-lastfm.py mit Fehler beendet"
    fi
    if lauf "$PYTHON" bin/lastfm-verlauf.py; then
        melde "Hoerverlauf (Last.fm) fertig"
    else
        melde "WARNUNG: lastfm-verlauf.py mit Fehler beendet"
    fi
fi

# Protokoll nicht endlos wachsen lassen (5 MB)
if [ -n "$LOG" ] && [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 5242880 ]; then
    tail -n 2000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
    melde "Log gekuerzt"
fi

melde "--- Pflegelauf beendet ---"
