#!/bin/bash
# ============================================================
# Makes dist/Naota-macOS.dmg. The disk holds "NAOTA.app" and a link to Applications, so
# installing is the usual Mac gesture: drag the app onto Applications.
#
#   bash packaging/macos/build-dmg.sh          # macOS only (uses hdiutil)
#   NO_DMG=1 bash packaging/macos/build-dmg.sh # any OS: build the .app folder only (the tests do this)
#
# The app itself is small: launcher.sh, bootstrap.sh and the icon. On first launch it clones
# the current Naota into ~/Naota (bootstrap.sh does that), so a .dmg never ships old code.
# There is no Apple Developer ID signature. macOS asks once, and the person allows it under
# System Settings > Privacy & Security > Open Anyway (QUICKSTART walks through it).
# ============================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HERE="${ROOT}/packaging/macos"
ICON="${ROOT}/packaging/assets/naota.icns"
DIST="${ROOT}/dist"
VERSION="$(tr -d ' \r\n' < "${ROOT}/VERSION")"
STAGE="${DIST}/dmg-stage"
APP="${STAGE}/NAOTA.app"
CONTENTS="${APP}/Contents"
DMG="${DIST}/Naota-macOS.dmg"
RW="${DIST}/rw.dmg"

# --- 1. The .app folder -------------------------------------
rm -rf "${STAGE}"
mkdir -p "${CONTENTS}/MacOS" "${CONTENTS}/Resources"

cp "${HERE}/launcher.sh" "${CONTENTS}/MacOS/naota"
cp "${HERE}/bootstrap.sh" "${CONTENTS}/Resources/bootstrap.sh"
cp "${ICON}" "${CONTENTS}/Resources/naota.icns"
chmod +x "${CONTENTS}/MacOS/naota" "${CONTENTS}/Resources/bootstrap.sh"

cat > "${CONTENTS}/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>NAOTA</string>
    <key>CFBundleDisplayName</key><string>NAOTA</string>
    <key>CFBundleIdentifier</key><string>ai.vuong.naota</string>
    <key>CFBundleVersion</key><string>${VERSION}</string>
    <key>CFBundleShortVersionString</key><string>${VERSION}</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleExecutable</key><string>naota</string>
    <key>CFBundleIconFile</key><string>naota</string>
    <key>LSMinimumSystemVersion</key><string>11.0</string>
    <key>LSUIElement</key><true/>
    <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

if [ "${NO_DMG:-0}" = "1" ]; then
  echo "Assembled ${APP} (NO_DMG=1, no .dmg built)"
  exit 0
fi

# --- 2. Seal it ---------------------------------------------
# An ad-hoc signature is no Developer ID, but a bundle with a valid seal makes macOS say
# "unidentified developer" (allowed once in Settings) rather than "damaged".
codesign --force --deep --sign - "${APP}" || echo "codesign skipped"

# --- 3. The disk image --------------------------------------
# The mounted disk shows the Naota icon in Finder's sidebar and on the desktop, not the plain
# drive picture. That needs the volume's custom-icon flag, and the flag can only be set while
# the image is writable: make it read-write, set the flag, then compress. Without SetFile the
# disk only keeps the plain picture, nothing else breaks.
ln -s /Applications "${STAGE}/Applications"
cp "${ICON}" "${STAGE}/.VolumeIcon.icns"
rm -f "${DMG}" "${RW}"
hdiutil create -volname "NAOTA" -srcfolder "${STAGE}" -ov -format UDRW "${RW}"
MNT="$(hdiutil attach -nobrowse -readwrite "${RW}" | awk -F'\t' '/\/Volumes\//{print $NF}')"
if SETFILE="$(xcrun --find SetFile 2>/dev/null)" && [ -n "${MNT}" ]; then
  "${SETFILE}" -a C "${MNT}" && echo "Volume icon set"
else
  echo "SetFile not found: disk image keeps the generic icon"
fi
if [ -n "${MNT}" ]; then hdiutil detach "${MNT}"; fi
hdiutil convert "${RW}" -format UDZO -o "${DMG}"
rm -f "${RW}"
rm -rf "${STAGE}"
echo "Built ${DMG}"
