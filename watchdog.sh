#!/usr/bin/env bash
# watchdog.sh: restarts a Naota that froze on a Mac, where launchd runs it.
#   What it catches: the process is alive and its port is open, but the event loop is stuck.
#   /health hangs, SIGTERM is ignored, and only kill -9 gets rid of it. launchd's KeepAlive
#   restarts processes that EXIT, so a frozen one never gets restarted. This script asks /health
#   once a minute; when FAIL_LIMIT answers in a row are missing it runs
#   `launchctl kickstart -k`, and launchd kills the stuck process (with SIGKILL if it must) and
#   starts a fresh one, with nobody at the keyboard.
# Commands:
#   ./watchdog.sh install     add the com.naota.watchdog LaunchAgent (one check every 60 s)
#   ./watchdog.sh uninstall   take that LaunchAgent away
#   ./watchdog.sh check       run one check (launchd calls this; running it by hand is fine)
#   ./watchdog.sh status      is it installed, how many misses so far, the last log lines
# Settings, from the environment first and then from the .env beside this script:
#   NAOTA_PORT (7777)  NAOTA_LAUNCHD_LABEL (com.naota.os)  NAOTA_STATE_DIR (./server)
#   NAOTA_WATCHDOG_FAILS (3)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# Several Naota copies can share a Mac, each with its own port and label in its own .env, read
# the same way update.sh reads it (last matching line wins). A value already exported wins.
env_file_value() {
  if [ -f .env ]; then sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env | tail -1; fi
}
for setting in NAOTA_PORT NAOTA_LAUNCHD_LABEL NAOTA_STATE_DIR; do
  if [ -z "${!setting:-}" ]; then printf -v "$setting" '%s' "$(env_file_value "$setting")"; fi
done

PORT="${NAOTA_PORT:-7777}"
FAIL_LIMIT="${NAOTA_WATCHDOG_FAILS:-3}"
STATE_DIR="${NAOTA_STATE_DIR:-$PWD/server}"
MISSES="$STATE_DIR/watchdog-fails"
WLOG="$STATE_DIR/watchdog.log"

DOMAIN="gui/$(id -u)"
TARGET="$DOMAIN/${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
AGENT=com.naota.watchdog
AGENT_JOB="$DOMAIN/$AGENT"
AGENT_PLIST="$HOME/Library/LaunchAgents/$AGENT.plist"
# The kick is a variable so the tests can swap in `echo`.
KICK_CMD="${NAOTA_WATCHDOG_KICK_CMD:-launchctl kickstart -k $TARGET}"

stamp() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
misses_now() { cat "$MISSES" 2>/dev/null || echo 0; }
set_misses() { echo "$1" > "$MISSES"; }

# During an update /health is red on purpose (the updater rolls back by itself if it fails),
# so a kick would only break the update. update_state.json only counts while it is under 15
# minutes old: a stale file from some old run must not silence the watchdog forever.
update_running() {
  local file="$STATE_DIR/update_state.json"
  local busy='"phase":[[:space:]]*"(preparing|pulling|installing|restarting|health_check|rolling_back)"'
  [ -f "$file" ] && grep -qE "$busy" "$file" && [ -n "$(find "$file" -mmin -15 2>/dev/null)" ]
}

# launchd keeps appending to the log (StandardOutPath). Past 1 MB only the newest 100 KB stay.
trim_log() {
  if [ -f "$WLOG" ] && [ "$(wc -c < "$WLOG")" -gt 1000000 ]; then
    tail -c 100000 "$WLOG" > "$WLOG.tmp" && mv "$WLOG.tmp" "$WLOG"
  fi
}

health_up() { curl -sf -m 10 -o /dev/null "http://127.0.0.1:$PORT/health"; }

check_once() {
  local count
  mkdir -p "$STATE_DIR"
  trim_log || true
  if update_running; then
    stamp "đang có lượt cập nhật (update_state.json) - bỏ qua nhát kiểm này"
    set_misses 0
    return 0
  fi
  if health_up; then
    if [ -s "$MISSES" ] && [ "$(misses_now)" != "0" ]; then stamp "/health xanh trở lại"; fi
    set_misses 0
    return 0
  fi
  count=$(( $(misses_now) + 1 ))
  set_misses "$count"
  stamp "/health cổng $PORT KHÔNG trả lời (lần $count/$FAIL_LIMIT liên tiếp)"
  # Below the limit the miss is only counted. A FAIL_LIMIT that is not a number makes the test
  # error out, which also lands on `return 0`: a broken setting never triggers a kick.
  [ "$count" -ge "$FAIL_LIMIT" ] || return 0
  stamp "quá ngưỡng → $KICK_CMD"
  # Back to zero before kicking, so a server that stays down is kicked once per FAIL_LIMIT
  # minutes instead of every minute.
  set_misses 0
  # shellcheck disable=SC2086  # KICK_CMD is meant to split into words
  $KICK_CMD || stamp "kick LỖI - job $TARGET có tồn tại không? Soi bằng: launchctl print $TARGET"
}

write_agent_plist() {
  cat > "$AGENT_PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$AGENT</string>
  <key>ProgramArguments</key><array>
    <string>/bin/bash</string>
    <string>$PWD/watchdog.sh</string>
    <string>check</string>
  </array>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$WLOG</string>
  <key>StandardErrorPath</key><string>$WLOG</string>
</dict></plist>
PLIST
}

install_agent() {
  [ "$(uname)" = "Darwin" ] || {
    echo "install chỉ dành cho Mac (launchd). Linux dùng systemd: WatchdogSec / Restart=always."
    exit 1
  }
  mkdir -p "$HOME/Library/LaunchAgents" "$STATE_DIR"
  write_agent_plist
  launchctl bootout "$AGENT_JOB" 2>/dev/null || true
  launchctl bootstrap "$DOMAIN" "$AGENT_PLIST"
  stamp "đã cài: kiểm /health cổng $PORT mỗi 60 giây, $FAIL_LIMIT lần hỏng liên tiếp → kickstart $TARGET"
  stamp "log tại: $WLOG"
}

remove_agent() {
  launchctl bootout "$AGENT_JOB" 2>/dev/null || true
  rm -f "$AGENT_PLIST"
  echo "đã gỡ watchdog ($AGENT)."
}

show_status() {
  local state="watchdog CHƯA cài. Cài bằng: ./watchdog.sh install"
  launchctl print "$AGENT_JOB" >/dev/null 2>&1 \
    && state="watchdog ĐANG chạy: kiểm /health cổng $PORT mỗi 60 giây, ngưỡng $FAIL_LIMIT lần → kickstart $TARGET"
  echo "$state"
  echo "đếm hỏng liên tiếp hiện tại: $(misses_now)"
  [ -f "$WLOG" ] || return 0
  printf '%s\n' "--- log cuối ---"
  tail -n 5 "$WLOG"
}

case "${1:-status}" in
  install) install_agent ;;
  uninstall) remove_agent ;;
  check) check_once ;;
  status) show_status ;;
  *) echo "cách dùng: ./watchdog.sh install | uninstall | check | status"; exit 1 ;;
esac
