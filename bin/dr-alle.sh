#!/usr/bin/env bash
# Vollstaendige DR-Erstmessung. Unterbrechbar und fortsetzbar: bereits
# gemessene Alben werden ueber Pfad + mtime erkannt und uebersprungen.
#
# Bewusst nur 2 parallele Dekodierungen von 8 Kernen, dazu nice 19 und
# ionice -c3 an jedem ffmpeg-Aufruf - die Wiedergabe ueber MinimServer hat
# Vorrang. Die Messung darf lange dauern; sie darf nur nicht stoeren.
set -u
cd .
exec nice -n 19 ionice -c3 python3 bin/dr-scan.py --jobs 2
