#!/bin/bash
# ------------------------------------------------------------
# Builds dist/Naota-macOS.dmg: a disk with "NAOTA.app" next to a shortcut to Applications,
# so installing is the familiar Mac move of dragging one onto the other.
#
#   bash packaging/macos/build-dmg.sh           # needs macOS (hdiutil)
#   NO_DMG=1 bash packaging/macos/build-dmg.sh  # any system: only the .app folder (tests use this)
#
# The app is tiny (launcher.sh, bootstrap.sh, the icon). Its first launch clones the current
# Naota into ~/Naota through bootstrap.sh, so a .dmg can never hand out stale code.
# It carries no Apple Developer ID signature: macOS asks once, and the person allows it under
# System Settings > Privacy & Security > Open Anyway (QUICKSTART shows the way).
# ------------------------------------------------------------
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="${ROOT}/packaging/macos"
ICON="${ROOT}/packaging/assets/naota.icns"
OUT="${ROOT}/dist"
STAGE="${OUT}/dmg-stage"
APP="${STAGE}/NAOTA.app"
VERSION="$(tr -d ' \r\n' < "${ROOT}/VERSION")"
FINAL="${OUT}/Naota-macOS.dmg"
SCRATCH="${OUT}/rw.dmg"

# ---- 1. the bundle -------------------------------------------
assemble_app() {
  local c="${APP}/Contents"
  rm -rf "${STAGE}"
  mkdir -p "${c}/MacOS" "${c}/Resources"
  cp "${SRC}/launcher.sh" "${c}/MacOS/naota"
  cp "${SRC}/bootstrap.sh" "${c}/Resources/bootstrap.sh"
  cp "${ICON}" "${c}/Resources/naota.icns"
  chmod +x "${c}/MacOS/naota" "${c}/Resources/bootstrap.sh"
  info_plist > "${c}/Info.plist"
}

info_plist() {
  cat <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleIdentifier</key><string>ai.vuong.naota</string>
    <key>CFBundleName</key><string>NAOTA</string>
    <key>CFBundleDisplayName</key><string>NAOTA</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleExecutable</key><string>naota</string>
    <key>CFBundleIconFile</key><string>naota</string>
    <key>CFBundleShortVersionString</key><string>${VERSION}</string>
    <key>CFBundleVersion</key><string>${VERSION}</string>
    <key>LSMinimumSystemVersion</key><string>11.0</string>
    <key>LSUIElement</key><true/>
    <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
}

# ---- 2. ad-hoc seal ------------------------------------------
# Not a Developer ID, but with an intact seal macOS reports "unidentified developer" (which
# can be allowed once in Settings) instead of calling the app "damaged".
seal_app() {
  codesign --force --deep --sign - "${APP}" || echo "codesign skipped"
}

# ---- 3. the disk image ---------------------------------------
# Mounted, the disk should show the Naota icon in the Finder sidebar and on the desktop. That
# takes the volume's custom-icon flag, which can only be set on a writable image: so build it
# read-write, flag it, then compress. Without SetFile the disk keeps the stock drive picture
# and everything else still works.
make_dmg() {
  local volume setfile
  ln -s /Applications "${STAGE}/Applications"
  cp "${ICON}" "${STAGE}/.VolumeIcon.icns"
  rm -f "${FINAL}" "${SCRATCH}"
  hdiutil create -volname "NAOTA" -srcfolder "${STAGE}" -ov -format UDRW "${SCRATCH}"
  volume="$(hdiutil attach -nobrowse -readwrite "${SCRATCH}" | awk -F'\t' '/\/Volumes\//{print $NF}')"
  setfile="$(xcrun --find SetFile 2>/dev/null || true)"
  if [ -n "${setfile}" ] && [ -n "${volume}" ]; then
    "${setfile}" -a C "${volume}" && echo "Volume icon set"
  else
    echo "SetFile not found: disk image keeps the generic icon"
  fi
  [ -z "${volume}" ] || hdiutil detach "${volume}"
  hdiutil convert "${SCRATCH}" -format UDZO -o "${FINAL}"
  rm -f "${SCRATCH}"
  rm -rf "${STAGE}"
  echo "Built ${FINAL}"
}

assemble_app
if [ "${NO_DMG:-0}" = "1" ]; then
  echo "Assembled ${APP} (NO_DMG=1, no .dmg built)"
  exit 0
fi
seal_app
make_dmg
