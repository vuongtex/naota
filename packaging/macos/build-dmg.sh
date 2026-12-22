#!/bin/bash
# Builds dist/Naota-macOS.dmg: a disk with "NAOTA.app" next to a shortcut to Applications,
# so installing is the familiar Mac move of dragging one onto the other.
#   bash packaging/macos/build-dmg.sh           # needs macOS (hdiutil)
#   NO_DMG=1 bash packaging/macos/build-dmg.sh  # any system: only the .app folder (tests use this)
# The app is tiny (launcher.sh, bootstrap.sh, the icon). Its first launch clones the current
# Naota into ~/Naota through bootstrap.sh, so a .dmg can never hand out stale code.
# It carries no Apple Developer ID signature: macOS asks once, and the person allows it under
# System Settings > Privacy & Security > Open Anyway (QUICKSTART shows the way).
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

# Info.plist, written from two lists: KEY=VALUE pairs that become <string> entries, then the
# keys that are simply <true/> (a menu-bar style app with no Dock tile, sharp on Retina).
info_plist() {
  local pair
  cat <<'HEAD'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
HEAD
  for pair in CFBundleIdentifier=ai.vuong.naota CFBundleName=NAOTA CFBundleDisplayName=NAOTA \
    CFBundlePackageType=APPL CFBundleExecutable=naota CFBundleIconFile=naota \
    "CFBundleShortVersionString=${VERSION}" "CFBundleVersion=${VERSION}" LSMinimumSystemVersion=11.0 \
    "NSHumanReadableCopyright=© 2026 Hoàng Ngọc Vương"; do
    printf '    <key>%s</key><string>%s</string>\n' "${pair%%=*}" "${pair#*=}"
  done
  printf '    <key>%s</key><true/>\n' LSUIElement NSHighResolutionCapable
  printf '%s\n' '</dict>' '</plist>'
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

# NO_DMG=1 stops after step 1: the bundle alone, which any system can build.
assemble_app
case "${NO_DMG:-0}" in
  1) echo "Assembled ${APP} (NO_DMG=1, no .dmg built)" ;;
  *) seal_app; make_dmg ;;
esac
