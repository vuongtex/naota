#!/bin/bash
# ------------------------------------------------------------
# NAOTA for macOS in one line, with no "cannot be opened" warning:
#
#   curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
#
# It downloads the same Naota-macOS.dmg as the website, copies NAOTA.app into Applications
# and runs the first-time setup right here in this Terminal window.
#
# Why Gatekeeper says nothing: it only checks files marked with the quarantine flag, and that
# flag is set by the browser when it saves a download. curl does not set it. The app has no
# Apple Developer ID signature yet, so a browser download gets stopped and this one does not.
# ------------------------------------------------------------
set -euo pipefail

URL="https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg"

[ "$(uname -s)" = "Darwin" ] || {
  echo "This installer is for macOS. On Linux run ./install.sh from the repo."
  exit 1
}

WORK="$(mktemp -d)"
DMG="${WORK}/Naota-macOS.dmg"
MNT=""
# However the script ends: detach the image if it is mounted, and delete the download.
finish() {
  [ -z "${MNT}" ] || hdiutil detach -quiet "${MNT}" 2>/dev/null || true
  rm -rf "${WORK}"
}
trap finish EXIT

echo ""
echo "  NAOTA: dang tai bo cai... (downloading)"
curl -fL --progress-bar -o "${DMG}" "${URL}"
MNT="$(hdiutil attach -nobrowse -readonly "${DMG}" | awk -F'\t' '/\/Volumes\//{print $NF}')"
[ -d "${MNT}/NAOTA.app" ] || { echo "The disk image has no NAOTA.app"; exit 1; }

# /Applications when this account may write there (an admin), otherwise ~/Applications.
DEST="/Applications"
[ -w "${DEST}" ] || { DEST="${HOME}/Applications"; mkdir -p "${DEST}"; }
APP="${DEST}/NAOTA.app"

# Only the bundle is replaced. The brain lives in ~/Naota and is never touched from here.
rm -rf "${DEST}/NAOTA.app"
cp -R "${MNT}/NAOTA.app" "${DEST}/"
xattr -dr com.apple.quarantine "${APP}" 2>/dev/null || true
echo "  Da chep NAOTA vao ${DEST} (copied to ${DEST})"

if [ -d "${HOME}/Naota/.git" ] && [ -x "${HOME}/Naota/.venv/bin/python" ]; then
  echo "  Naota da cai san, dang mo... (already installed, opening)"
  open "${APP}"
  exit 0
fi

# A first install, in this window. stdin is still the curl pipe, so give the keyboard back:
# install.sh asks for the Naota admin account and may ask for the Mac password.
bash "${APP}/Contents/Resources/bootstrap.sh" < /dev/tty
