#!/bin/bash
# Start NAOTA every time this Mac user logs in (launchd LaunchAgent).
#
#   ./bin/naota-autostart.sh install      set it up (also the default with no argument)
#   ./bin/naota-autostart.sh uninstall    take it away again
#
# The plist files are written at install time with this machine's real paths, so the repo
# itself carries no hard-coded locations.
#
# Two agents are written:
#   <label>.plist       the server, kept alive by launchd (KeepAlive)
#   <label>.open.plist  runs once per login: waits for /health, then opens the dashboard
# They are separate on purpose. Hanging the browser on the KeepAlive agent would open one more
# tab every time launchd restarts the server (after an update, after a crash).
# NAOTA_AUTOSTART_OPEN=0 writes only the server agent.
set -u

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVER_DIR="${APP_DIR}/server"
PY="${APP_DIR}/.venv/bin/python"
PORT="${NAOTA_PORT:-7777}"
AGENTS="${HOME}/Library/LaunchAgents"

# This label has to equal the default that server/updater.py and watchdog.sh look for
# (com.naota.os). With any other label the updater would not see launchd, would kill the PID and
# start nohup, and launchd's KeepAlive would then bring the old one back to fight for the port.
LABEL="${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
OPEN_LABEL="${LABEL}.open"
PLIST="${AGENTS}/${LABEL}.plist"
OPEN_PLIST="${AGENTS}/${OPEN_LABEL}.plist"

# Text placed inside a plist <string> must not carry raw &, < or >.
xml() {
  local s="$1"
  s="${s//&/&amp;}"
  s="${s//</&lt;}"
  printf '%s' "${s//>/&gt;}"
}

plist_head() {
  cat <<'HEAD'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
HEAD
}

server_agent() {
  local logfile path_list npm_bin=""
  logfile="$(xml "${SERVER_DIR}/naota.log")"
  # launchd starts with a bare PATH; the server must still find `claude` in npm's global bin.
  if command -v npm >/dev/null 2>&1; then npm_bin="$(npm prefix -g 2>/dev/null)/bin"; fi
  path_list="${npm_bin}:${HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
  plist_head
  cat <<BODY
    <key>Label</key><string>$(xml "${LABEL}")</string>
    <key>ProgramArguments</key>
    <array>
        <string>$(xml "${PY}")</string>
        <string>-m</string><string>uvicorn</string><string>main:app</string>
        <string>--host</string><string>127.0.0.1</string>
        <string>--port</string><string>$(xml "${PORT}")</string>
    </array>
    <key>WorkingDirectory</key><string>$(xml "${SERVER_DIR}")</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>NAOTA_STATE_DIR</key><string>$(xml "${SERVER_DIR}")</string>
        <key>PATH</key><string>$(xml "${path_list}")</string>
    </dict>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
    <key>StandardOutPath</key><string>${logfile}</string>
    <key>StandardErrorPath</key><string>${logfile}</string>
</dict>
</plist>
BODY
}

# Up to 60 seconds of waiting for /health, then the browser opens either way: an error page
# tells the owner more than nothing appearing at all.
opener_agent() {
  local url="http://127.0.0.1:${PORT}" wait_then_open
  wait_then_open="for i in \$(seq 1 60); do curl -sf -m 2 -o /dev/null ${url}/health && break; sleep 1; done; open ${url}"
  plist_head
  cat <<BODY
    <key>Label</key><string>$(xml "${OPEN_LABEL}")</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/sh</string><string>-c</string>
        <string>$(xml "${wait_then_open}")</string>
    </array>
    <key>RunAtLoad</key><true/>
</dict>
</plist>
BODY
}

remove_agents() {
  local f
  for f in "${PLIST}" "${OPEN_PLIST}"; do launchctl unload "$f" 2>/dev/null || true; done
  rm -f "${PLIST}" "${OPEN_PLIST}"
  echo "NAOTA auto-start removed."
}

add_agents() {
  if [ ! -x "${PY}" ]; then
    echo "Missing venv at ${PY} - run ./install.sh first." >&2
    exit 1
  fi
  mkdir -p "${AGENTS}"

  server_agent > "${PLIST}"
  launchctl unload "${PLIST}" 2>/dev/null || true
  launchctl load "${PLIST}"
  echo "NAOTA auto-start installed -> http://127.0.0.1:${PORT}"

  launchctl unload "${OPEN_PLIST}" 2>/dev/null || true
  if [ "${NAOTA_AUTOSTART_OPEN:-1}" = "0" ]; then
    rm -f "${OPEN_PLIST}"
  else
    opener_agent > "${OPEN_PLIST}"
    # RunAtLoad means loading it runs it once right now, so the browser opens straight away.
    launchctl load "${OPEN_PLIST}"
    echo "Dashboard opens in the browser at every login (NAOTA_AUTOSTART_OPEN=0 to turn off)."
  fi
  echo "Remove with: ./bin/naota-autostart.sh uninstall"
}

case "${1:-install}" in
  uninstall) remove_agents ;;
  *)         add_agents ;;
esac
