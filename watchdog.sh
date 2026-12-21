#!/usr/bin/env bash
# NAOTA watchdog for a Mac that runs Naota under launchd.
#
# Why it exists: Naota can hang in a way launchd cannot see. The process is alive and still holds
# port 7777, the system still accepts connections, but the event loop has stopped: /health never
# answers, SIGTERM is ignored and only kill -9 ends it. launchd's KeepAlive restarts a process that
# DIED, not one that hangs. So once a minute this script asks /health, and after FAIL_LIMIT misses
# in a row it runs `launchctl kickstart -k`, which makes launchd stop the old process (with SIGKILL
# when it has to) and start a fresh one. Nobody has to get up at 4am to do it by hand.
#
#   ./watchdog.sh install     add the com.naota.watchdog LaunchAgent, one check every 60 seconds
#   ./watchdog.sh uninstall   remove that LaunchAgent
#   ./watchdog.sh check       one check (what launchd runs; fine to run by hand)
#   ./watchdog.sh status      installed or not, the current miss count, the last log lines
#
# Settings, from the environment or a .env beside this file: NAOTA_PORT (7777), NAOTA_LAUNCHD_LABEL
# (com.naota.os), NAOTA_STATE_DIR (./server), NAOTA_WATCHDOG_FAILS (3).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# Several Naota copies on one Mac each have their own port and label in .env, read the same way
# update.sh reads it. A value passed in the environment wins, because `:=` only fills an empty one.
if [ -f .env ]; then
  env_value() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env | tail -1; }
  : "${NAOTA_PORT:=$(env_value NAOTA_PORT)}"
  : "${NAOTA_LAUNCHD_LABEL:=$(env_value NAOTA_LAUNCHD_LABEL)}"
  : "${NAOTA_STATE_DIR:=$(env_value NAOTA_STATE_DIR)}"
fi

PORT="${NAOTA_PORT:-7777}"
LABEL="${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
STATE_DIR="${NAOTA_STATE_DIR:-$PWD/server}"
FAIL_LIMIT="${NAOTA_WATCHDOG_FAILS:-3}"
UID_NOW="$(id -u)"
TARGET="gui/$UID_NOW/$LABEL"
FAIL_FILE="$STATE_DIR/watchdog-fails"
LOG="$STATE_DIR/watchdog.log"
SELF_LABEL="com.naota.watchdog"
SELF_TARGET="gui/$UID_NOW/$SELF_LABEL"
PLIST="$HOME/Library/LaunchAgents/$SELF_LABEL.plist"
# The restart command is a variable only so the test can swap in `echo`.
KICK_CMD="${NAOTA_WATCHDOG_KICK_CMD:-launchctl kickstart -k $TARGET}"

log_line() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }
misses() { cat "$FAIL_FILE" 2>/dev/null || echo 0; }
set_misses() { echo "$1" > "$FAIL_FILE"; }

# A red /health is normal while the updater works (it rolls back on its own if the update fails),
# and a kick at that moment would only spoil the update. update_state.json is trusted only while it
# is fresh, under 15 minutes old, so a state left stuck long ago cannot silence the watchdog forever.
update_running() {
  local state_file="$STATE_DIR/update_state.json"
  local busy='preparing|pulling|installing|restarting|health_check|rolling_back'
  [ -f "$state_file" ] || return 1
  grep -qE "\"phase\":[[:space:]]*\"($busy)\"" "$state_file" || return 1
  [ -n "$(find "$state_file" -mmin -15 2>/dev/null)" ]
}

# launchd appends to this log (StandardOutPath), so past 1 MB it is cut down to its last 100 KB.
trim_log() {
  [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 1000000 ] || return 0
  if tail -c 100000 "$LOG" > "$LOG.tmp"; then mv "$LOG.tmp" "$LOG"; fi
}

health_ok() { curl -sf -m 10 -o /dev/null "http://127.0.0.1:$PORT/health"; }

check() {
  mkdir -p "$STATE_DIR"
  trim_log
  if update_running; then
    log_line "đang có lượt cập nhật (update_state.json) - bỏ qua nhát kiểm này"
    set_misses 0
    return 0
  fi
  if health_ok; then
    if [ -s "$FAIL_FILE" ] && [ "$(cat "$FAIL_FILE")" != "0" ]; then
      log_line "/health xanh trở lại"
    fi
    set_misses 0
    return 0
  fi
  local count
  count=$(( $(misses) + 1 ))
  set_misses "$count"
  log_line "/health cổng $PORT KHÔNG trả lời (lần $count/$FAIL_LIMIT liên tiếp)"
  # Below the limit: count only. (Written as `|| return 0` so a limit that is not a number also
  # ends here rather than kicking.)
  [ "$count" -ge "$FAIL_LIMIT" ] || return 0
  log_line "quá ngưỡng → $KICK_CMD"
  # Back to zero before the kick, so a server that stays down is not kicked every minute.
  set_misses 0
  if ! $KICK_CMD; then
    log_line "kick LỖI - job $TARGET có tồn tại không? Soi bằng: launchctl print $TARGET"
  fi
}

write_plist() {
  cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$SELF_LABEL</string>
  <key>ProgramArguments</key><array>
    <string>/bin/bash</string>
    <string>$PWD/watchdog.sh</string>
    <string>check</string>
  </array>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict></plist>
PLIST
}

install() {
  if [ "$(uname)" != "Darwin" ]; then
    echo "install chỉ dành cho Mac (launchd). Linux dùng systemd: WatchdogSec / Restart=always."
    exit 1
  fi
  mkdir -p "$HOME/Library/LaunchAgents" "$STATE_DIR"
  write_plist
  launchctl bootout "$SELF_TARGET" 2>/dev/null || true
  launchctl bootstrap "gui/$UID_NOW" "$PLIST"
  log_line "đã cài: kiểm /health cổng $PORT mỗi 60 giây, $FAIL_LIMIT lần hỏng liên tiếp → kickstart $TARGET"
  log_line "log tại: $LOG"
}

uninstall() {
  launchctl bootout "$SELF_TARGET" 2>/dev/null || true
  rm -f "$PLIST"
  echo "đã gỡ watchdog ($SELF_LABEL)."
}

status() {
  if launchctl print "$SELF_TARGET" >/dev/null 2>&1; then
    echo "watchdog ĐANG chạy: kiểm /health cổng $PORT mỗi 60 giây, ngưỡng $FAIL_LIMIT lần → kickstart $TARGET"
  else
    echo "watchdog CHƯA cài. Cài bằng: ./watchdog.sh install"
  fi
  echo "đếm hỏng liên tiếp hiện tại: $(misses)"
  if [ -f "$LOG" ]; then
    echo "--- log cuối ---"
    tail -n 5 "$LOG"
  fi
}

# The command word is also the name of the function that does it.
action="${1:-status}"
case "$action" in
  install | uninstall | check | status) "$action" ;;
  *)
    echo "cách dùng: ./watchdog.sh install | uninstall | check | status"
    exit 1
    ;;
esac
