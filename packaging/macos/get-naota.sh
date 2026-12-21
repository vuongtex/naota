#!/bin/bash
# ============================================================
# NAOTA - install on macOS with one line, without the "cannot be opened" warning
#
#   curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
#
# Fetches the same Naota-macOS.dmg the website offers, puts NAOTA.app in Applications, and
# runs the first-time setup in this same Terminal window.
# Why Gatekeeper stays quiet: it only inspects files that carry the quarantine flag, which a
# browser adds when it saves a download. curl adds no flag, and the app has no Apple
# Developer ID signature yet, so a browser download would be stopped while this one is not.
# ============================================================
set -euo pipefail

URL="https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg"
if [ "$(uname -s)" != "Darwin" ]; then
  echo "This installer is for macOS. On Linux run ./install.sh from the repo."
  exit 1
fi

TMP="$(mktemp -d)"
DMG="${TMP}/Naota-macOS.dmg"
MNT=""
# Always unmount the image and drop the download, whichever way the script ends.
cleanup() {
  if [ -n "${MNT}" ]; then hdiutil detach -quiet "${MNT}" 2>/dev/null; fi
  rm -rf "${TMP}"
}
trap cleanup EXIT

echo ""
echo "  NAOTA: dang tai bo cai... (downloading)"
curl -fL --progress-bar -o "${DMG}" "${URL}"
MNT="$(hdiutil attach -nobrowse -readonly "${DMG}" | awk -F'\t' '/\/Volumes\//{print $NF}')"
if [ ! -d "${MNT}/NAOTA.app" ]; then
  echo "The disk image has no NAOTA.app"
  exit 1
fi

# An admin account can write to /Applications; anyone else gets ~/Applications.
DEST="/Applications"
if [ ! -w "${DEST}" ]; then
  DEST="${HOME}/Applications"
  mkdir -p "${DEST}"
fi
APP="${DEST}/NAOTA.app"
# Only the app bundle is swapped. The brain sits in ~/Naota and this script never touches it.
rm -rf "${DEST}/NAOTA.app"
cp -R "${MNT}/NAOTA.app" "${DEST}/"
xattr -dr com.apple.quarantine "${APP}" 2>/dev/null || true
echo "  Da chep NAOTA vao ${DEST} (copied to ${DEST})"

if [ -d "${HOME}/Naota/.git" ] && [ -x "${HOME}/Naota/.venv/bin/python" ]; then
  echo "  Naota da cai san, dang mo... (already installed, opening)"
  open "${APP}"
  exit 0
fi
# First install, in this window. Our stdin is the curl pipe, so hand the keyboard back to the
# installer: install.sh asks for the Naota admin account and may ask for the Mac password.
bash "${APP}/Contents/Resources/bootstrap.sh" < /dev/tty
