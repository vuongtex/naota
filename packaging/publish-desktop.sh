#!/usr/bin/env bash
# ------------------------------------------------------------
# NAOTA: put the two desktop installers on the GitHub release tagged "desktop".
#
#   bash packaging/publish-desktop.sh <folder holding Naota-Setup.exe and Naota-macOS.dmg>
#
# Called by the publish job in .github/workflows/desktop-installers.yml (needs gh + GH_TOKEN).
#
# The .dmg is uploaded every time. The .exe is NOT, and here is why. It is not code-signed yet,
# so Edge, SmartScreen and antivirus engines recognise it only by its file hash. Every new
# file starts with no reputation: the browser warns that it "isn't commonly downloaded" and
# any approval an antivirus vendor gave after a false-positive report no longer applies. The
# workflow also fires for changes to install.ps1, install.sh and the start scripts, which the
# smoke tests need but which are not inside the .exe (it only packs bootstrap.ps1, the icon
# and the wizard images). On 2026-11-12 customers had the download blocked right after such
# a pointless swap. So the .exe goes up only when something packed into it changed.
#
# The release keeps a small file, Naota-Setup.inputs, saying what the live .exe came from:
#   <fingerprint> <version>
# FORCE=true (the "Run workflow" button) uploads the .exe no matter what.
# SIGNED=true|false is part of the fingerprint, so the first signed build always replaces the
# unsigned one.
# ------------------------------------------------------------
set -euo pipefail

out="${1:?usage: publish-desktop.sh <folder with the two installers>}"
exe="$out/Naota-Setup.exe"
dmg="$out/Naota-macOS.dmg"
fp_file="$out/Naota-Setup.inputs"
version="$(tr -d ' \r\n' < VERSION)"
TAG=desktop

# Nothing is uploaded unless both installers are really there.
for installer in "$exe" "$dmg"; do
  [ -f "$installer" ] || { echo "missing: $installer" >&2; exit 1; }
done

# The fingerprint hashes the git blob ids of everything naota-setup.iss packs. Blob ids are
# the same on every runner whatever the line endings or checkout time, whereas an Inno Setup
# build is not reproducible byte for byte.
fingerprint() {
  local listing tab=$'\t' f
  listing="$(git ls-tree -r HEAD -- packaging/windows/naota-setup.iss packaging/windows/bootstrap.ps1 packaging/assets | grep -v '\.icns$')"
  # Should one of these move, the listing would silently shrink to something that never
  # changes, and the .exe would never be published again. Better to stop here.
  for f in packaging/windows/naota-setup.iss packaging/windows/bootstrap.ps1 packaging/assets/naota.ico; do
    grep -q "${tab}${f}\$" <<< "$listing" || { echo "installer input not found in git: $f" >&2; return 1; }
  done
  printf '%s\nsigned=%s\n' "$listing" "${SIGNED:-false}" | git hash-object --stdin
}
want="$(fingerprint)"

# ---- what the release holds right now
release_exists=0 live_fp="" live_version="" live_has_exe=0
if gh release view "$TAG" >/dev/null 2>&1; then
  release_exists=1
  record="$(gh release download "$TAG" --pattern Naota-Setup.inputs --output - 2>/dev/null | head -n 1 || true)"
  live_fp="${record%% *}"
  live_version="${record#* }"
  gh release view "$TAG" --json assets --jq '.assets[].name' | grep -qx 'Naota-Setup.exe' && live_has_exe=1
fi

# ---- keep the live .exe? Only when nobody forced it, the fingerprint matches, and it exists.
keep_exe=0
if [ "${FORCE:-false}" != "true" ] && [ -n "$live_fp" ] && [ "$live_fp" = "$want" ] && [ "$live_has_exe" = 1 ]; then
  keep_exe=1
fi
if [ "$keep_exe" = 1 ]; then
  exe_version="$live_version"
  echo "Naota-Setup.exe: nothing inside it changed since ${exe_version}, keeping the published file (same hash)"
else
  exe_version="$version"
  echo "Naota-Setup.exe: publishing the build from ${version}"
fi

# ---- release text
notes="Desktop installers for NAOTA. They install the newest Naota on first run.

- Windows 10/11: Naota-Setup.exe (built from ${exe_version})
- macOS 11+: Naota-macOS.dmg (built from ${version})

Steps: QUICKSTART.md (Tiếng Việt) or QUICKSTART.en.md (English)."
if [ "$release_exists" = 1 ]; then
  gh release edit "$TAG" --notes "$notes"
else
  gh release create "$TAG" --title "NAOTA - Windows & macOS installers" --notes "$notes" --latest=false
fi

# ---- uploads: the .dmg always; the .exe and then its record only when replaced
gh release upload desktop "$dmg" --clobber
if [ "$keep_exe" = 0 ]; then
  gh release upload desktop "$exe" --clobber
  # The record is written after the .exe is up. Should that upload fail, no fresh record may
  # tell the next run to keep the old file.
  printf '%s %s\n' "$want" "$version" > "$fp_file"
  gh release upload desktop "$fp_file" --clobber
fi

# ---- one line for the job summary on GitHub
[ -n "${GITHUB_STEP_SUMMARY:-}" ] || exit 0
if [ "$keep_exe" = 0 ]; then
  echo "Published both installers from ${version}" >> "$GITHUB_STEP_SUMMARY"
else
  echo "Published the macOS installer from ${version}; kept the Windows installer from ${exe_version} (unchanged)" >> "$GITHUB_STEP_SUMMARY"
fi
