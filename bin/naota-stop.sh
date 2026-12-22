#!/bin/bash
# Stops the Naota that bin/naota-start.sh started on this Mac.
# The PID written to server/naota.pid goes first. The pid file can be stale or missing (a crash,
# a server started some other way), so whatever still listens on the port is stopped after it.
set -u

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pid_file="$root/server/naota.pid"

stop_recorded_pid() {
  [ -f "$pid_file" ] || return 0
  kill "$(cat "$pid_file")" 2>/dev/null
  rm -f "$pid_file"
}

stop_port_holder() {
  local holders
  holders="$(lsof -ti "tcp:${NAOTA_PORT:-7777}" 2>/dev/null)"
  # shellcheck disable=SC2086  # one PID per word
  [ -z "$holders" ] || kill $holders 2>/dev/null || true
}

stop_recorded_pid
stop_port_holder
echo "NAOTA stopped."
