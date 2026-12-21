#!/bin/bash
# Finder runs this on a double click: stop NAOTA through bin/naota-stop.sh.
here="$(dirname "$0")"
cd "$here" || exit 1
bash "bin/naota-stop.sh"
printf '\n%s\n' "You can close this window."
