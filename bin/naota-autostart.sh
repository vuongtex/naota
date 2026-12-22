#!/bin/bash
# bin/naota-autostart.sh: Naota comes up by itself whenever this Mac user logs in.
#   ./bin/naota-autostart.sh install     (or no argument) write and load the LaunchAgents
#   ./bin/naota-autostart.sh uninstall   unload and delete them
# Both property lists are written at install time from the real paths on this machine; the
# repo holds no fixed locations.
#   <label>.plist        the server; launchd restarts it whenever it stops (KeepAlive)
#   <label>.open.plist   runs once per login: waits for /health, then opens the dashboard
# The browser has its own agent on purpose. Tied to the KeepAlive agent it would open another
# tab each time launchd restarts the server (an update, a crash).
# NAOTA_AUTOSTART_OPEN=0 installs the server agent only.
set -u

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
server_dir="$root/server"
python="$root/.venv/bin/python"
port="${NAOTA_PORT:-7777}"
agents_dir="$HOME/Library/LaunchAgents"

# server/updater.py and watchdog.sh look for this same label by default (com.naota.os). Under
# another label the updater would miss launchd, kill the PID and start nohup, and KeepAlive
# would then bring the old server back to fight over the port.
label="${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
open_label="$label.open"
server_plist="$agents_dir/$label.plist"
open_plist="$agents_dir/$open_label.plist"

# ---- writing property lists ----
# Values go inside <string>, so &, < and > are turned into entities. Walked one character at a
# time on purpose: since bash 5.2 an "&" in the replacement half of ${var//pat/rep} stands for
# the matched text (patsub_replacement), so "&amp;" there would come out as "&amp" glued to the
# match on new bash and as "&amp;" on the bash 3.2 that macOS ships.
esc() {
  local text="$1" out="" ch i
  for ((i = 0; i < ${#text}; i++)); do
    ch="${text:i:1}"
    case "$ch" in
      '&') out="$out&amp;" ;;
      '<') out="$out&lt;" ;;
      '>') out="$out&gt;" ;;
      *) out="$out$ch" ;;
    esac
  done
  printf '%s' "$out"
}
begin_plist() {
  cat <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
XML
}
end_plist() { printf '%s\n' '</dict>' '</plist>'; }
# key_string KEY VALUE   /   key_true KEY
key_string() { printf '    <key>%s</key><string>%s</string>\n' "$1" "$(esc "$2")"; }
key_true() { printf '    <key>%s</key><true/>\n' "$1"; }
# program_args ARG...: the command launchd runs.
program_args() {
  local arg
  printf '    <key>ProgramArguments</key>\n    <array>\n'
  for arg in "$@"; do printf '        <string>%s</string>\n' "$(esc "$arg")"; done
  printf '    </array>\n'
}
# environment NAME VALUE [NAME VALUE ...]
environment() {
  printf '    <key>EnvironmentVariables</key>\n    <dict>\n'
  while [ "$#" -ge 2 ]; do
    printf '        <key>%s</key><string>%s</string>\n' "$1" "$(esc "$2")"
    shift 2
  done
  printf '    </dict>\n'
}

server_plist_text() {
  local search_path npm_bin=""
  # launchd hands its jobs a bare PATH, and the server still has to find `claude` in npm's
  # global bin.
  command -v npm >/dev/null 2>&1 && npm_bin="$(npm prefix -g 2>/dev/null)/bin"
  search_path="$npm_bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
  begin_plist
  key_string Label "$label"
  program_args "$python" -m uvicorn main:app --host 127.0.0.1 --port "$port"
  key_string WorkingDirectory "$server_dir"
  environment NAOTA_STATE_DIR "$server_dir" PATH "$search_path"
  key_true RunAtLoad
  key_true KeepAlive
  key_string StandardOutPath "$server_dir/naota.log"
  key_string StandardErrorPath "$server_dir/naota.log"
  end_plist
}

# The opener polls /health for at most 60 seconds and opens the browser either way: an error
# page tells the owner more than a login where nothing shows up.
open_plist_text() {
  local url="http://127.0.0.1:$port"
  begin_plist
  key_string Label "$open_label"
  program_args /bin/sh -c "for i in \$(seq 1 60); do curl -sf -m 2 -o /dev/null $url/health && break; sleep 1; done; open $url"
  key_true RunAtLoad
  end_plist
}

# ---- the two commands ----
uninstall_agents() {
  local plist
  for plist in "$server_plist" "$open_plist"; do launchctl unload "$plist" 2>/dev/null || true; done
  rm -f "$server_plist" "$open_plist"
  echo "NAOTA auto-start removed."
}

install_agents() {
  [ -x "$python" ] || { echo "Missing venv at $python - run ./install.sh first." >&2; exit 1; }
  mkdir -p "$agents_dir"

  server_plist_text > "$server_plist"
  launchctl unload "$server_plist" 2>/dev/null || true
  launchctl load "$server_plist"
  echo "NAOTA auto-start installed -> http://127.0.0.1:$port"

  launchctl unload "$open_plist" 2>/dev/null || true
  case "${NAOTA_AUTOSTART_OPEN:-1}" in
    0)
      rm -f "$open_plist" ;;
    *)
      open_plist_text > "$open_plist"
      # The agent has RunAtLoad, so loading it runs it once now: the browser opens right away.
      launchctl load "$open_plist"
      echo "Dashboard opens in the browser at every login (NAOTA_AUTOSTART_OPEN=0 to turn off)." ;;
  esac
  echo "Remove with: ./bin/naota-autostart.sh uninstall"
}

if [ "${1:-install}" = uninstall ]; then uninstall_agents; else install_agents; fi
