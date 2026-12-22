#!/bin/bash
# Open NAOTA on a Mac, starting the server first when it is not up yet (no Docker needed).
#
# A server that already answers is never restarted: this only opens the window. Every path is
# worked out from where this file lives, so the repo can sit in any folder. ./install.sh has
# to have run once, because the server lives in its .venv.
set -u

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVER_DIR="${APP_DIR}/server"
PY="${APP_DIR}/.venv/bin/python"
URL="http://127.0.0.1:${NAOTA_PORT:-7777}"

# Started from Finder (LaunchServices) the PATH is nearly empty, yet the server needs `claude`
# and node, ffmpeg and rg. Add the usual install folders, npm's global bin first.
export PATH="${HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:${PATH}"
if command -v npm >/dev/null 2>&1; then
  npm_global="$(npm prefix -g 2>/dev/null)/bin"
  if [ -d "${npm_global}" ]; then export PATH="${npm_global}:${PATH}"; fi
fi

server_answers() { curl -sf -o /dev/null "${URL}/" 2>/dev/null; }

# With a Chromium browser around, show the dashboard as its own app window (no address bar,
# its own Dock icon), like the Windows launcher does with Edge --app. Else the default browser.
open_ui() {
  local browser where
  for browser in "Google Chrome" "Microsoft Edge" "Brave Browser"; do
    for where in /Applications "${HOME}/Applications"; do
      [ -d "${where}/${browser}.app" ] || continue
      open -na "${browser}" --args --app="${URL}" && return 0
      break
    done
  done
  open "${URL}"
}

if server_answers; then
  open_ui
  exit 0
fi

if [ ! -x "${PY}" ]; then
  osascript -e 'display alert "NAOTA" message "Chua cai moi truong. Chay ./install.sh trong thu muc du an truoc."' 2>/dev/null || true
  echo "Missing venv at ${PY} - run ./install.sh first." >&2
  exit 1
fi

cd "${SERVER_DIR}" || exit 1
NAOTA_STATE_DIR="${SERVER_DIR}" nohup "${PY}" -m uvicorn main:app --host 127.0.0.1 --port "${NAOTA_PORT:-7777}" \
  > "${SERVER_DIR}/naota.log" 2>&1 &
echo $! > "${SERVER_DIR}/naota.pid"

# Give it up to about 30 seconds to come up, then open the window whatever happened.
tries=30
while [ "${tries}" -gt 0 ]; do
  sleep 1
  server_answers && break
  tries=$((tries - 1))
done
open_ui
