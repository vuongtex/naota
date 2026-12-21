#!/bin/bash
# Finder runs this on a double click: start NAOTA (bin/naota-start.sh also opens the dashboard).
here="$(dirname "$0")"
cd "$here" || exit 1
bash "bin/naota-start.sh"
printf '\n%s\n%s\n' \
  "NAOTA is running at http://127.0.0.1:7777" \
  "This window can be closed - the server keeps running in the background."
