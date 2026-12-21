#!/usr/bin/env bash
# ============================================================================
# NAOTA - kéo bản mới nhất từ GitHub về rồi chạy lại.
#   ./update.sh            tự xem máy đang chạy Docker hay chạy thẳng (native)
#   ./update.sh docker     coi như Docker
#   ./update.sh native     coi như chạy thẳng (systemd, launchd hoặc nohup)
# ============================================================================
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
MODE="${1:-auto}"
SUDO=""
if [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi

# Tên của bản Naota nằm ở thư mục này. Một VPS chạy nhiều bản thì mỗi bản có .env riêng.
# Không đọc .env ở đây thì ./update.sh của bản này sẽ khởi động lại container hay dịch vụ
# của bản khác.
if [ -z "${NAOTA_NAME:-}" ] && [ -f .env ]; then
  NAOTA_NAME="$(sed -n 's/^[[:space:]]*NAOTA_NAME[[:space:]]*=[[:space:]]*//p' .env | tail -1)"
fi
NAME="${NAOTA_NAME:-naota}"

# Máy chạy Docker khi có lệnh docker, có docker-compose.yml, và có container mang đúng tên
# bản này (kể cả container đang dừng).
is_docker() {
  command -v docker >/dev/null 2>&1 && [ -f docker-compose.yml ] || return 1
  docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qx "$NAME"
}

update_docker() {
  echo "==> Docker → pulling the new image from GHCR and restarting..."
  # Những file compose phụ đang dùng phải giữ nguyên, không thì lượt cập nhật gỡ mất chúng.
  local files=""
  # HTTPS bằng Caddy.
  if docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qx "$NAME-caddy"; then
    files="-f docker-compose.yml -f docker-compose.https.yml"
    echo "==> Caddy (HTTPS) detected → keeping the HTTPS setup."
  fi
  # Proxy dùng chung cho nhiều bản (mỗi bản một tên miền). Bỏ file multi là bản này mất nhãn
  # Caddy và rơi khỏi proxy. Có proxy chung thì file này thay cho file https ở trên.
  if [ -f docker-compose.multi.yml ] && docker network inspect naota-web >/dev/null 2>&1; then
    files="-f docker-compose.yml -f docker-compose.multi.yml"
    echo "==> Shared proxy (naota-web) detected → keeping the multi-instance setup."
  fi
  # Cổng 8000 cho đăng nhập Google Workspace (docker-compose.google.yml) đang mở thì giữ.
  if [ -f docker-compose.google.yml ] && docker port "$NAME" 8000 >/dev/null 2>&1; then
    files="${files:--f docker-compose.yml} -f docker-compose.google.yml"
    echo "==> Google sign-in port (8000) detected → keeping it."
  fi
  # $files cố ý để trần: nó là danh sách cờ, cần tách theo khoảng trắng.
  docker compose $files pull
  docker compose $files up -d
  echo "==> Done. Follow the logs:  docker compose logs -f"
}

# Chỉ cập nhật thư viện Python thì danh sách model ChatGPT vẫn nằm trên Codex CLI cũ.
update_codex() {
  if ! command -v npm >/dev/null 2>&1; then
    echo "[!] npm not found; update Codex by hand to get the newest ChatGPT models."
    return
  fi
  if ! npm install -g @openai/codex@latest && ! $SUDO npm install -g @openai/codex@latest; then
    echo "[!] Could not update Codex; the ChatGPT model list may be out of date."
  fi
}

restart_native() {
  local label="${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
  if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files 2>/dev/null | grep -q "^$NAME\.service"; then
    $SUDO systemctl restart "$NAME"
    echo "==> Restarted. Follow the logs:  journalctl -u $NAME -f"
  elif [ "$(uname)" = "Darwin" ] && launchctl print "gui/$(id -u)/$label" >/dev/null 2>&1; then
    # Trên Mac, launchd giữ Naota sống (KeepAlive). Tự kill rồi chạy nohup sẽ giành cổng với
    # bản launchd vừa bật lại ([Errno 48]), nên nhờ launchd tự thay bằng kickstart -k.
    local target="gui/$(id -u)/$label"
    echo "==> launchd ($target) detected → kickstart -k..."
    launchctl kickstart -k "$target"
    echo "==> Asked launchd to restart Naota. Logs: server/naota.log"
  else
    # Không có systemd hay launchd: dừng tiến trình đang giữ cổng rồi chạy nền lại, giống install.sh.
    local port="${NAOTA_PORT:-7777}" pids
    pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
    if [ -n "$pids" ]; then
      echo "==> Stopping the old process (PID: $pids)..."
      kill $pids 2>/dev/null || true
      sleep 2
    fi
    (
      cd server &&
        NAOTA_STATE_DIR="$PWD" nohup ../.venv/bin/python -m uvicorn main:app \
          --host "${NAOTA_HOST:-127.0.0.1}" --port "$port" > naota.log 2>&1 &
    )
    echo "==> Restarted (nohup). Logs: server/naota.log"
  fi
}

update_native() {
  echo "==> Native → updating Python libraries and restarting the service..."
  if [ -d .venv ]; then ./.venv/bin/pip install -r requirements.txt -q || true; fi
  update_codex
  restart_native
}

echo "==> Pulling the latest code from GitHub..."
git pull --ff-only

if [ "$MODE" = "docker" ] || { [ "$MODE" = "auto" ] && is_docker; }; then
  update_docker
else
  update_native
fi
