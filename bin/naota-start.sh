#!/bin/bash
# bin/naota-start.sh: the Mac entry point that shows the Naota dashboard (no Docker involved).
# A server that already answers is left running and only the window opens. Otherwise the server
# starts from .venv (./install.sh makes it once) and the window opens as soon as it answers, or
# after about 30 seconds whatever happened. Paths come from where this file sits, so the repo
# can live in any folder.
set -u

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
server="$root/server"
python="$root/.venv/bin/python"
port="${NAOTA_PORT:-7777}"
url="http://127.0.0.1:$port"

# Opened from Finder, the script gets an almost empty PATH, while the server spawns claude,
# node, ffmpeg and rg. The usual install folders go in front, npm's global bin before them.
PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if command -v npm >/dev/null 2>&1; then
  npm_bin="$(npm prefix -g 2>/dev/null)/bin"
  [ -d "$npm_bin" ] && PATH="$npm_bin:$PATH"
fi
export PATH

up() { curl -sf -o /dev/null "$url/" 2>/dev/null; }

# Chromium browsers found in /Applications or ~/Applications, in order of preference.
chromium_apps() {
  local app
  for app in "Google Chrome" "Microsoft Edge" "Brave Browser"; do
    if [ -d "/Applications/$app.app" ] || [ -d "$HOME/Applications/$app.app" ]; then echo "$app"; fi
  done
}

# The dashboard opens as an app window (no address bar, its own Dock icon) in the first
# Chromium browser that agrees, like Edge --app on Windows; the default browser is the fallback.
show_dashboard() {
  local app
  while IFS= read -r app; do
    open -na "$app" --args --app="$url" && return 0
  done < <(chromium_apps)
  open "$url"
}

if up; then
  show_dashboard
  exit 0
fi

if [ ! -x "$python" ]; then
  osascript -e 'display alert "NAOTA" message "Chua cai moi truong. Chay ./install.sh trong thu muc du an truoc."' 2>/dev/null || true
  echo "Missing venv at $python - run ./install.sh first." >&2
  exit 1
fi

cd "$server" || exit 1
NAOTA_STATE_DIR="$server" nohup "$python" -m uvicorn main:app --host 127.0.0.1 --port "$port" \
  > "$server/naota.log" 2>&1 &
echo $! > "$server/naota.pid"

# Up to 30 one-second waits for the server; the window opens either way.
for _ in {1..30}; do
  sleep 1
  up && break
done
show_dashboard
