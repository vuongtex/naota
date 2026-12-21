#!/usr/bin/env bash
# ============================================================================
# NAOTA - chó canh cho máy Mac chạy Naota dưới launchd.
#
# Lý do có file này là một kiểu treo: tiến trình vẫn sống, vẫn giữ cổng 7777, hệ điều hành vẫn
# nhận kết nối, nhưng vòng sự kiện đứng im. /health không trả lời, SIGTERM bị lờ, chỉ kill -9
# mới dừng được. KeepAlive của launchd chỉ bật lại tiến trình đã CHẾT, không cứu tiến trình
# treo. Script này gọi /health mỗi phút; hỏng đủ NGUONG lần liền nhau thì chạy
# `launchctl kickstart -k`, launchd tự hạ tiến trình cũ (SIGKILL nếu cần) rồi bật bản mới.
# Không ai phải dậy lúc 4 giờ sáng gõ lệnh.
#
#   ./watchdog.sh install     cài LaunchAgent com.naota.watchdog, kiểm mỗi 60 giây
#   ./watchdog.sh uninstall   gỡ LaunchAgent đó
#   ./watchdog.sh check       kiểm một lần (launchd gọi lệnh này; chạy tay cũng được)
#   ./watchdog.sh status      đã cài chưa, đang đếm bao nhiêu lần hỏng, vài dòng log cuối
#
# Chỉnh bằng biến môi trường hoặc .env cùng thư mục: NAOTA_PORT (7777), NAOTA_LAUNCHD_LABEL
# (com.naota.os), NAOTA_STATE_DIR (./server), NAOTA_WATCHDOG_FAILS (3).
# ============================================================================
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# Đọc .env giống update.sh, vì mỗi bản Naota trên cùng máy có cổng và nhãn riêng.
# Biến môi trường truyền vào được ưu tiên: `:=` chỉ gán khi biến còn trống.
if [ -f .env ]; then
  _env() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env | tail -1; }
  : "${NAOTA_PORT:=$(_env NAOTA_PORT)}"
  : "${NAOTA_LAUNCHD_LABEL:=$(_env NAOTA_LAUNCHD_LABEL)}"
  : "${NAOTA_STATE_DIR:=$(_env NAOTA_STATE_DIR)}"
fi
PORT="${NAOTA_PORT:-7777}"
LABEL="${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
STATE_DIR="${NAOTA_STATE_DIR:-$PWD/server}"
TARGET="gui/$(id -u)/$LABEL"
NGUONG="${NAOTA_WATCHDOG_FAILS:-3}"
DEM_FILE="$STATE_DIR/watchdog-fails"
LOG="$STATE_DIR/watchdog.log"
SELF_LABEL="com.naota.watchdog"
SELF_TARGET="gui/$(id -u)/$SELF_LABEL"
PLIST="$HOME/Library/LaunchAgents/$SELF_LABEL.plist"
# Lệnh "đá" nằm trong biến để test thay được bằng `echo`. Ngoài test không ai cần đổi nó.
KICK_CMD="${NAOTA_WATCHDOG_KICK_CMD:-launchctl kickstart -k $TARGET}"

ghi() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

so_lan_hong() { cat "$DEM_FILE" 2>/dev/null || echo 0; }
dat_so_lan_hong() { echo "$1" > "$DEM_FILE"; }

# Bộ cập nhật đang chạy thì /health đỏ là bình thường (nó tự lo quay về bản cũ nếu hỏng), đá
# ngang lúc đó chỉ làm hỏng lượt cập nhật. Nhưng update_state.json chỉ được tin khi còn mới
# (dưới 15 phút): một trạng thái kẹt từ lâu không được làm chó canh im lặng mãi.
dang_cap_nhat() {
  local us="$STATE_DIR/update_state.json"
  [ -f "$us" ] || return 1
  grep -qE '"phase":[[:space:]]*"(preparing|pulling|installing|restarting|health_check|rolling_back)"' "$us" || return 1
  [ -n "$(find "$us" -mmin -15 2>/dev/null)" ]
}

# launchd đổ log vào file này (StandardOutPath), nên tự cắt khi quá 1 MB, giữ 100 KB cuối.
cat_bot_log() {
  [ -f "$LOG" ] || return 0
  [ "$(wc -c < "$LOG")" -gt 1000000 ] || return 0
  if tail -c 100000 "$LOG" > "$LOG.tmp"; then mv "$LOG.tmp" "$LOG"; fi
}

check() {
  mkdir -p "$STATE_DIR"
  cat_bot_log
  if dang_cap_nhat; then
    ghi "đang có lượt cập nhật (update_state.json) - bỏ qua nhát kiểm này"
    dat_so_lan_hong 0
    return 0
  fi
  if curl -sf -m 10 -o /dev/null "http://127.0.0.1:$PORT/health"; then
    if [ -s "$DEM_FILE" ] && [ "$(cat "$DEM_FILE")" != "0" ]; then
      ghi "/health xanh trở lại"
    fi
    dat_so_lan_hong 0
    return 0
  fi
  local dem
  dem=$(( $(so_lan_hong) + 1 ))
  dat_so_lan_hong "$dem"
  ghi "/health cổng $PORT KHÔNG trả lời (lần $dem/$NGUONG liên tiếp)"
  [ "$dem" -ge "$NGUONG" ] || return 0
  ghi "quá ngưỡng → $KICK_CMD"
  # Đếm lại từ 0 trước khi đá, để không đá liên tục mỗi phút.
  dat_so_lan_hong 0
  if ! $KICK_CMD; then
    ghi "kick LỖI - job $TARGET có tồn tại không? Soi bằng: launchctl print $TARGET"
  fi
}

install() {
  if [ "$(uname)" != "Darwin" ]; then
    echo "install chỉ dành cho Mac (launchd). Linux dùng systemd: WatchdogSec / Restart=always."
    exit 1
  fi
  mkdir -p "$HOME/Library/LaunchAgents" "$STATE_DIR"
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
  launchctl bootout "$SELF_TARGET" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  ghi "đã cài: kiểm /health cổng $PORT mỗi 60 giây, $NGUONG lần hỏng liên tiếp → kickstart $TARGET"
  ghi "log tại: $LOG"
}

uninstall() {
  launchctl bootout "$SELF_TARGET" 2>/dev/null || true
  rm -f "$PLIST"
  echo "đã gỡ watchdog ($SELF_LABEL)."
}

status() {
  if launchctl print "$SELF_TARGET" >/dev/null 2>&1; then
    echo "watchdog ĐANG chạy: kiểm /health cổng $PORT mỗi 60 giây, ngưỡng $NGUONG lần → kickstart $TARGET"
  else
    echo "watchdog CHƯA cài. Cài bằng: ./watchdog.sh install"
  fi
  echo "đếm hỏng liên tiếp hiện tại: $(so_lan_hong)"
  [ -f "$LOG" ] || return 0
  echo "--- log cuối ---"
  tail -n 5 "$LOG"
}

case "${1:-status}" in
  install)   install ;;
  uninstall) uninstall ;;
  check)     check ;;
  status)    status ;;
  *) echo "cách dùng: ./watchdog.sh install | uninstall | check | status"; exit 1 ;;
esac
