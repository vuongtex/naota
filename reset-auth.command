#!/bin/bash
# Finder runs this on a double click. It makes Naota forget its login password; you then pick
# a new one in the app. The work is done by tools/reset_auth.py, the same file reset-auth.bat
# calls on Windows.
here="$(dirname "$0")"
cd "$here" || exit 1

# The install's own venv first, any python3 on PATH otherwise.
python_bin=".venv/bin/python"
if [ ! -x "$python_bin" ]; then
  python_bin="$(command -v python3)"
fi
if [ -z "$python_bin" ]; then
  echo "Chua co Python - cai Naota cho xong truoc. / No Python yet - finish installing Naota first."
  exit 1
fi

"$python_bin" tools/reset_auth.py
printf '\n%s\n' "Dong cua so nay duoc roi. / You can close this window."
