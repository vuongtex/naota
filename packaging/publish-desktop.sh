#!/usr/bin/env bash
# ============================================================
# NAOTA - upload the two desktop installers to the release tagged "desktop".
#
#   bash packaging/publish-desktop.sh <folder with Naota-Setup.exe and Naota-macOS.dmg>
#
# The publish job of .github/workflows/desktop-installers.yml runs this (gh and GH_TOKEN needed).
#
# Why the .exe is not simply replaced every time: it has no code signature yet, so Edge,
# SmartScreen and antivirus engines know it only by its file hash. A new file starts from zero:
# the browser says it "isn't commonly downloaded", and any antivirus vendor's approval (after a
# false-positive report) is gone. The workflow also runs when install.ps1, install.sh or the
# start scripts change. The smoke tests use those, but the .exe does not contain them (it holds
# bootstrap.ps1, the icon and the wizard pictures only), and on 2026-11-12 customers saw the
# download blocked while the file was being swapped for such changes. So the .exe is uploaded
# only when something inside it changed.
#
# Naota-Setup.inputs, stored on the release, records what the live .exe was built from:
#   <fingerprint> <version>
# FORCE=true (the "Run workflow" button) uploads the .exe regardless.
# SIGNED=true|false is part of the fingerprint, so the first signed build always goes out.
# ============================================================
set -euo pipefail

out="${1:?usage: publish-desktop.sh <folder with the two installers>}"
exe="$out/Naota-Setup.exe"
dmg="$out/Naota-macOS.dmg"
fp_file="$out/Naota-Setup.inputs"
version="$(tr -d ' \r\n' < VERSION)"

for installer in "$exe" "$dmg"; do
  if [ ! -f "$installer" ]; then echo "missing: $installer" >&2; exit 1; fi
done

# The fingerprint is built from the git blob ids of every file naota-setup.iss packs. Those ids
# are the same on any runner, whatever the line endings or checkout time, while an Inno build
# itself is not byte-for-byte repeatable.
fingerprint() {
  local listing tab=$'\t' need
  listing="$(git ls-tree -r HEAD -- packaging/windows/naota-setup.iss packaging/windows/bootstrap.ps1 packaging/assets | grep -v '\.icns$')"
  # If one of these moved, the listing would quietly shrink to a value that never changes and
  # the .exe would never be published again. Stop instead.
  for need in packaging/windows/naota-setup.iss packaging/windows/bootstrap.ps1 packaging/assets/naota.ico; do
    if ! grep -q "${tab}${need}\$" <<< "$listing"; then
      echo "installer input not found in git: $need" >&2
      return 1
    fi
  done
  printf '%s\nsigned=%s\n' "$listing" "${SIGNED:-false}" | git hash-object --stdin
}
want="$(fingerprint)"

# What the release holds now.
release_exists=0
live_fp=""
live_version=""
live_has_exe=0
if gh release view desktop >/dev/null 2>&1; then
  release_exists=1
  record="$(gh release download desktop --pattern Naota-Setup.inputs --output - 2>/dev/null | head -n 1 || true)"
  live_fp="${record%% *}"
  live_version="${record#* }"
  if gh release view desktop --json assets --jq '.assets[].name' | grep -qx 'Naota-Setup.exe'; then
    live_has_exe=1
  fi
fi

# Keep the live .exe only if nobody forced it, its fingerprint matches, and it is really there.
replace_exe=1
exe_version="$version"
if [ "${FORCE:-false}" != "true" ] && [ -n "$live_fp" ] && [ "$live_fp" = "$want" ] && [ "$live_has_exe" = 1 ]; then
  replace_exe=0
  exe_version="$live_version"
  echo "Naota-Setup.exe: nothing inside it changed since ${exe_version}, keeping the published file (same hash)"
else
  echo "Naota-Setup.exe: publishing the build from ${version}"
fi

notes="Desktop installers for NAOTA. They install the newest Naota on first run.

- Windows 10/11: Naota-Setup.exe (built from ${exe_version})
- macOS 11+: Naota-macOS.dmg (built from ${version})

Steps: QUICKSTART.md (Tiếng Việt) or QUICKSTART.en.md (English)."
if [ "$release_exists" = 1 ]; then
  gh release edit desktop --notes "$notes"
else
  gh release create desktop --title "NAOTA - Windows & macOS installers" --notes "$notes" --latest=false
fi

gh release upload desktop "$dmg" --clobber
if [ "$replace_exe" = 1 ]; then
  gh release upload desktop "$exe" --clobber
  # The record goes up last, after the .exe. If the .exe upload fails, no new record may tell
  # the next run to keep the old file.
  printf '%s %s\n' "$want" "$version" > "$fp_file"
  gh release upload desktop "$fp_file" --clobber
fi

if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  if [ "$replace_exe" = 1 ]; then
    summary="Published both installers from ${version}"
  else
    summary="Published the macOS installer from ${version}; kept the Windows installer from ${exe_version} (unchanged)"
  fi
  echo "$summary" >> "$GITHUB_STEP_SUMMARY"
fi
