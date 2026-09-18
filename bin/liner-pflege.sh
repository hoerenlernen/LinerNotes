#!/bin/bash
# Haelt den Liner-Index mit der Bibliothek in Deckung.
#
# WARUM ES DAS BRAUCHT
# ====================
# Der Index lief bisher nur von Hand. Am 17.9.2026 standen dadurch 102
# gekaufte Alben nicht in der Anzeige - ein Album, das abends gekauft und
# abends gehoert wurde, erschien als "nicht in der Bibliothek", samt
# fehlendem Album-DR und fehlendem Bitperfekt-Vergleich.
#
# REIHENFOLGE
# ===========
#   1. index.py    - neue und geaenderte Alben in den Index
#   2. dr-scan.py  - DR fuer alles, was noch keins hat
#   3. enrich.py   - externe Angaben fuer neue Alben
#
# Jeder Schritt laeuft mit nice/ionice: die Wiedergabe ueber MinimServer
# hat immer Vorrang. Musikdateien werden ausschliesslich gelesen.
set -u
cd . || exit 1
export PATH=/usr/local/bin:/usr/bin:/bin

LOG=./data/pflege.log
V="nice -n 19 ionice -c3"

melde() { echo "$(date '+%F %T') $*" >> "$LOG"; }

melde "--- Pflegelauf beginnt ---"

vorher=$(sqlite3 data/liner.db 'SELECT COUNT(*) FROM album;' 2>/dev/null || echo 0)

if $V python3 bin/index.py >> "$LOG" 2>&1; then
    nachher=$(sqlite3 data/liner.db 'SELECT COUNT(*) FROM album;' 2>/dev/null || echo 0)
    melde "Index fertig: $vorher -> $nachher Alben"
else
    melde "FEHLER: index.py fehlgeschlagen"
    exit 1
fi

# DR nur fuer Ungemessene (ohne --neu). Bei vielen neuen Alben kann das
# dauern - darum ohne Zeitbegrenzung, aber mit niedrigster Prioritaet.
if $V python3 bin/dr-scan.py >> "$LOG" 2>&1; then
    melde "DR-Messung fertig"
else
    melde "WARNUNG: dr-scan.py mit Fehler beendet"
fi

# Anreicherung, falls das Skript eine Begrenzung kennt
if [ -x bin/enrich-alle.sh ]; then
    if $V bash bin/enrich-alle.sh >> "$LOG" 2>&1; then
        melde "Anreicherung fertig"
    else
        melde "WARNUNG: Anreicherung mit Fehler beendet"
    fi
fi

# Log nicht endlos wachsen lassen
if [ -f "$LOG" ] && [ "$(stat -c%s "$LOG")" -gt 5242880 ]; then
    tail -n 2000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
    melde "Log gekuerzt"
fi

melde "--- Pflegelauf beendet ---"
