#!/bin/bash
# Runs when someone double-clicks NAOTA.app (the bundle inside Naota-macOS.dmg).
#
# Two cases:
#   - Naota is installed: pass over to bin/naota-start.sh, which opens the window and starts
#     the server only when it is not running. A running server is left alone.
#   - Not installed yet: open Terminal on bootstrap.sh, which checks the Mac, fills in what is
#     missing and starts Naota. Terminal is deliberate: the first install takes minutes and
#     can ask for the Mac password once, so the person must be able to watch it.
#
# The bundle can live in /Applications; it reaches the code through NAOTA_HOME (default
# ~/Naota). The NAOTA.app checked into the repo is another thing and only runs from the repo.
NAOTA_HOME="${NAOTA_HOME:-$HOME/Naota}"
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
BOOT="${RES}/bootstrap.sh"

is_installed() {
  [ -d "${NAOTA_HOME}/.git" ] &&
    [ -x "${NAOTA_HOME}/.venv/bin/python" ] &&
    [ -x "${NAOTA_HOME}/bin/naota-start.sh" ]
}

if is_installed; then
  exec "${NAOTA_HOME}/bin/naota-start.sh"
fi

# The very first time, macOS asks whether "NAOTA" may control Terminal. If the answer is
# Don't Allow, or the question never shows, osascript fails and nothing would happen at all.
# The fallback then puts the command on the clipboard, opens Terminal and asks for a paste.
# (`open -a Terminal bootstrap.sh` is not an option: a script copied off a downloaded .dmg
# keeps its quarantine flag, and Gatekeeper refuses it when LaunchServices opens it.)
if ! osascript - "${BOOT}" "${NAOTA_HOME}" <<'APPLESCRIPT' >/dev/null 2>&1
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
  # %q escapes spaces and odd characters so that bash and zsh (Terminal's default) both read
  # the command back exactly.
  printf 'NAOTA_HOME=%q bash %q\n' "${NAOTA_HOME}" "${BOOT}" | pbcopy
  open -a Terminal
  message="Terminal is open. Paste (Cmd+V) and press Enter to install NAOTA.\n\nTerminal da mo. Dan (Cmd+V) roi bam Enter de cai NAOTA."
  osascript -e "display alert \"NAOTA\" message \"${message}\"" >/dev/null 2>&1 || true
fi
