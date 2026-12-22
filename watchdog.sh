#!/usr/bin/env bash
# Health watchdog for a Mac where launchd keeps Naota running.
#
# The failure it covers: Naota is still a live process and still listens on its port, yet its
# event loop is stuck. /health never replies, SIGTERM goes unanswered, only kill -9 helps.
# launchd's KeepAlive brings back a process that exited; a frozen one looks fine to it. This
# script is launchd's eyes: once a minute it asks /health, and after FAIL_LIMIT misses in a row
# it calls `launchctl kickstart -k`, so launchd kills the old process (SIGKILL if need be) and
# starts a new one without anyone getting out of bed.
#
# Usage:
#   ./watchdog.sh install     register the com.naota.watchdog LaunchAgent (a check every 60 s)
#   ./watchdog.sh uninstall   remove it again
#   ./watchdog.sh check       a single check; this is what launchd runs, also fine by hand
#   ./watchdog.sh status      installed or not, the current miss count, the latest log lines
#
# Settings come from the environment, else from a .env next to this file:
#   NAOTA_PORT (7777)  NAOTA_LAUNCHD_LABEL (com.naota.os)  NAOTA_STATE_DIR (./server)
#   NAOTA_WATCHDOG_FAILS (3)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# Each Naota copy on the Mac keeps its own port and label in its .env (read like update.sh
# reads it). Anything already set in the environment is left as it is.
dotenv_get() {
  [ -f .env ] || return 0
  sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env | tail -1
}
for key in NAOTA_PORT NAOTA_LAUNCHD_LABEL NAOTA_STATE_DIR; do
  [ -n "${!key:-}" ] || printf -v "$key" '%s' "$(dotenv_get "$key")"
done

PORT="${NAOTA_PORT:-7777}"
FAIL_LIMIT="${NAOTA_WATCHDOG_FAILS:-3}"
STATE_DIR="${NAOTA_STATE_DIR:-$PWD/server}"
COUNT_FILE="$STATE_DIR/watchdog-fails"
LOG="$STATE_DIR/watchdog.log"

GUI="gui/$(id -u)"
NAOTA_JOB="$GUI/${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
SELF_LABEL="com.naota.watchdog"
SELF_JOB="$GUI/$SELF_LABEL"
PLIST="$HOME/Library/LaunchAgents/$SELF_LABEL.plist"
# Kept in a variable so the test can put `echo` in its place.
KICK_CMD="${NAOTA_WATCHDOG_KICK_CMD:-launchctl kickstart -k $NAOTA_JOB}"

note() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
miss_count() { cat "$COUNT_FILE" 2>/dev/null || echo 0; }
save_count() { echo "$1" > "$COUNT_FILE"; }

# While the updater works a red /health is expected (it rolls back by itself on failure), and
# kicking then would only wreck the update. update_state.json counts only while it is younger
# than 15 minutes, so a state file left behind long ago cannot mute the watchdog for good.
updater_busy() {
  local state="$STATE_DIR/update_state.json"
  [ -f "$state" ] || return 1
  grep -qE '"phase":[[:space:]]*"(preparing|pulling|installing|restarting|health_check|rolling_back)"' "$state" || return 1
  [ -n "$(find "$state" -mmin -15 2>/dev/null)" ]
}

# launchd appends to the log (StandardOutPath); beyond 1 MB keep only the last 100 KB.
shrink_log() {
  [ -f "$LOG" ] || return 0
  [ "$(wc -c < "$LOG")" -gt 1000000 ] || return 0
  tail -c 100000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
}

health_answers() { curl -sf -m 10 -o /dev/null "http://127.0.0.1:$PORT/health"; }

do_check() {
  local n
  mkdir -p "$STATE_DIR"
  shrink_log || true
  if updater_busy; then
    note "đang có lượt cập nhật (update_state.json) - bỏ qua nhát kiểm này"
    save_count 0
    return 0
  fi
  if health_answers; then
    if [ -s "$COUNT_FILE" ] && [ "$(miss_count)" != "0" ]; then note "/health xanh trở lại"; fi
    save_count 0
    return 0
  fi
  n=$(( $(miss_count) + 1 ))
  save_count "$n"
  note "/health cổng $PORT KHÔNG trả lời (lần $n/$FAIL_LIMIT liên tiếp)"
  # Under the limit we only count. A FAIL_LIMIT that is not a number makes `[` fail, which
  # lands on the same `return 0`, so a bad setting can never cause a kick.
  [ "$n" -ge "$FAIL_LIMIT" ] || return 0
  note "quá ngưỡng → $KICK_CMD"
  # Reset first: a server that stays down gets one kick per FAIL_LIMIT minutes, not one a minute.
  save_count 0
  # shellcheck disable=SC2086  # the command is a word list on purpose
  $KICK_CMD || note "kick LỖI - job $NAOTA_JOB có tồn tại không? Soi bằng: launchctl print $NAOTA_JOB"
}

plist_text() {
  cat <<PLIST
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

do_install() {
  [ "$(uname)" = "Darwin" ] || {
    echo "install chỉ dành cho Mac (launchd). Linux dùng systemd: WatchdogSec / Restart=always."
    exit 1
  }
  mkdir -p "$HOME/Library/LaunchAgents" "$STATE_DIR"
  plist_text > "$PLIST"
  launchctl bootout "$SELF_JOB" 2>/dev/null || true
  launchctl bootstrap "$GUI" "$PLIST"
  note "đã cài: kiểm /health cổng $PORT mỗi 60 giây, $FAIL_LIMIT lần hỏng liên tiếp → kickstart $NAOTA_JOB"
  note "log tại: $LOG"
}

do_uninstall() {
  launchctl bootout "$SELF_JOB" 2>/dev/null || true
  rm -f "$PLIST"
  echo "đã gỡ watchdog ($SELF_LABEL)."
}

do_status() {
  if launchctl print "$SELF_JOB" >/dev/null 2>&1; then
    echo "watchdog ĐANG chạy: kiểm /health cổng $PORT mỗi 60 giây, ngưỡng $FAIL_LIMIT lần → kickstart $NAOTA_JOB"
  else
    echo "watchdog CHƯA cài. Cài bằng: ./watchdog.sh install"
  fi
  echo "đếm hỏng liên tiếp hiện tại: $(miss_count)"
  [ -f "$LOG" ] || return 0
  echo "--- log cuối ---"
  tail -n 5 "$LOG"
}

case "${1:-status}" in
  install)   do_install ;;
  uninstall) do_uninstall ;;
  check)     do_check ;;
  status)    do_status ;;
  *)
    echo "cách dùng: ./watchdog.sh install | uninstall | check | status"
    exit 1 ;;
esac
