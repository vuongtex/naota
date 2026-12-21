#!/bin/bash
# What a double-click on NAOTA.app runs (the app bundle shipped in Naota-macOS.dmg).
#
# Naota already installed: hand over to bin/naota-start.sh. That script opens the window, and
# starts the server first only if it is not running yet. A running server is never restarted.
#
# Not installed yet: open Terminal on bootstrap.sh, which checks the Mac, installs whatever is
# missing and starts Naota. It is Terminal on purpose. The first install runs for minutes and
# may ask for the Mac password once, so the person has to see what is going on.
#
# This bundle may sit in /Applications. It finds the code through NAOTA_HOME (~/Naota when
# unset). The other "NAOTA.app" in the repo is different: it only works from inside the repo.
NAOTA_HOME="${NAOTA_HOME:-$HOME/Naota}"
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
start_script="${NAOTA_HOME}/bin/naota-start.sh"

installed=1
[ -d "${NAOTA_HOME}/.git" ] || installed=0
[ -x "${NAOTA_HOME}/.venv/bin/python" ] || installed=0
[ -x "$start_script" ] || installed=0
if [ "$installed" = 1 ]; then
  exec "${NAOTA_HOME}/bin/naota-start.sh"
fi

# The first time, macOS asks whether "NAOTA" may control Terminal. A click on Don't Allow, or a
# prompt that never appears, makes osascript fail, and then nothing at all would happen. So the
# fallback copies the command to the clipboard, opens Terminal and asks for a paste.
# `open -a Terminal bootstrap.sh` is not used: a script copied out of a downloaded .dmg keeps the
# quarantine flag, and Gatekeeper blocks it when LaunchServices opens it.
if ! osascript - "${RES}/bootstrap.sh" "${NAOTA_HOME}" <<'APPLESCRIPT' >/dev/null 2>&1
on run argv
  set bootScript to item 1 of argv
  set naotaHome to item 2 of argv
  tell application "Terminal"
    activate
    do script "NAOTA_HOME=" & quoted form of naotaHome & " bash " & quoted form of bootScript
  end tell
end run
APPLESCRIPT
then
  # %q quotes spaces and odd characters in a way both bash and zsh (Terminal's default) read back.
  printf 'NAOTA_HOME=%q bash %q\n' "${NAOTA_HOME}" "${RES}/bootstrap.sh" | pbcopy
  open -a Terminal
  note="Terminal is open. Paste (Cmd+V) and press Enter to install NAOTA.\n\nTerminal da mo. Dan (Cmd+V) roi bam Enter de cai NAOTA."
  osascript -e "display alert \"NAOTA\" message \"$note\"" >/dev/null 2>&1 || true
fi
