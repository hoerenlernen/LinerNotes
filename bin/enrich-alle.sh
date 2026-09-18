#!/usr/bin/env bash
# Vollstaendiger Anreicherungslauf. Fortsetzbar: bereits geholte Quellen
# werden uebersprungen, ein Abbruch ist daher unkritisch.
set -u
cd .
# Zugangsdaten (Last.fm u.a.). Ort ueber LINER_ENV aenderbar.
set -a; . "${LINER_ENV:-$HOME/.config/liner/liner.env}"; set +a
exec python3 bin/enrich.py --quellen musicbrainz,coverart,wikipedia,lastfm
