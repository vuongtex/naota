#!/usr/bin/env bash
# ----------------------------------------------------------------------------
# NAOTA: lấy mã mới nhất trên GitHub về và chạy lại.
#
#   ./update.sh          tự nhận ra máy đang chạy Naota bằng Docker hay chạy thẳng
#   ./update.sh docker   bắt buộc đi đường Docker
#   ./update.sh native   bắt buộc đi đường chạy thẳng (systemd, launchd, hoặc nohup)
# ----------------------------------------------------------------------------
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

MODE="${1:-auto}"
SUDO=""
[ "$(id -u)" -eq 0 ] || ! command -v sudo >/dev/null 2>&1 || SUDO="sudo"

# Giá trị cuối cùng của một khoá trong .env ở thư mục này (trống nếu không có).
dotenv_get() {
  [ -f .env ] || return 0
  sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" .env | tail -1
}

# Mỗi bản Naota trên cùng một VPS có .env riêng, và tên bản nằm trong đó. Bỏ qua bước này thì
# chạy ./update.sh ở thư mục bản này lại đi khởi động lại container hoặc dịch vụ của bản khác.
: "${NAOTA_NAME:=$(dotenv_get NAOTA_NAME)}"
NAME="${NAOTA_NAME:-naota}"

# Tên mọi container trên máy, kể cả container đang dừng.
container_names() { docker ps -a --format '{{.Names}}' 2>/dev/null; }

# Coi là Docker khi: có lệnh docker, có docker-compose.yml, và có container đúng tên bản này.
is_docker() {
  command -v docker >/dev/null 2>&1 || return 1
  [ -f docker-compose.yml ] || return 1
  container_names | grep -qx "$NAME"
}

# ---------------------------------------------------------------- Docker
update_docker() {
  echo "==> Docker → pulling the new image from GHCR and restarting..."
  # Lượt cập nhật phải dùng lại đúng các file compose phụ đang chạy, nếu không chúng bị gỡ mất.
  # Không có file phụ nào thì để compose tự chọn file như lúc cài (không truyền -f).
  local overlay="" args=()
  if container_names | grep -qx "$NAME-caddy"; then
    overlay=docker-compose.https.yml
    echo "==> Caddy (HTTPS) detected → keeping the HTTPS setup."
  fi
  # Proxy chung cho nhiều bản, mỗi bản một tên miền. Thiếu file multi thì bản này mất nhãn
  # Caddy và rời khỏi proxy, nên khi có proxy chung thì file này thay chỗ file https.
  if [ -f docker-compose.multi.yml ] && docker network inspect naota-web >/dev/null 2>&1; then
    overlay=docker-compose.multi.yml
    echo "==> Shared proxy (naota-web) detected → keeping the multi-instance setup."
  fi
  [ -z "$overlay" ] || args=(-f docker-compose.yml -f "$overlay")
  # Container đang mở cổng 8000 (đăng nhập Google Workspace) thì giữ file mở cổng đó.
  if [ -f docker-compose.google.yml ] && docker port "$NAME" 8000 >/dev/null 2>&1; then
    [ "${#args[@]}" -gt 0 ] || args=(-f docker-compose.yml)
    args+=(-f docker-compose.google.yml)
    echo "==> Google sign-in port (8000) detected → keeping it."
  fi
  docker compose ${args[@]+"${args[@]}"} pull
  docker compose ${args[@]+"${args[@]}"} up -d
  echo "==> Done. Follow the logs:  docker compose logs -f"
}

# ---------------------------------------------------------------- chạy thẳng
# Thư viện Python mới mà Codex CLI vẫn cũ thì danh sách model ChatGPT vẫn là danh sách cũ.
update_codex() {
  command -v npm >/dev/null 2>&1 || {
    echo "[!] npm not found; update Codex by hand to get the newest ChatGPT models."
    return
  }
  npm install -g @openai/codex@latest || $SUDO npm install -g @openai/codex@latest ||
    echo "[!] Could not update Codex; the ChatGPT model list may be out of date."
}

restart_with_systemd() {
  $SUDO systemctl restart "$NAME"
  echo "==> Restarted. Follow the logs:  journalctl -u $NAME -f"
}

# launchd giữ Naota sống (KeepAlive). Tự kill rồi nohup thì đụng cổng với bản launchd vừa bật
# lại ([Errno 48]); kickstart -k để launchd tự thay tiến trình.
restart_with_launchd() {
  local job="$1"
  echo "==> launchd ($job) detected → kickstart -k..."
  launchctl kickstart -k "$job"
  echo "==> Asked launchd to restart Naota. Logs: server/naota.log"
}

# Không có systemd hay launchd: tắt tiến trình đang giữ cổng rồi chạy nền lại như install.sh.
restart_with_nohup() {
  local port="${NAOTA_PORT:-7777}" pids
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    echo "==> Stopping the old process (PID: $pids)..."
    # shellcheck disable=SC2086  # một PID mỗi từ
    kill $pids 2>/dev/null || true
    sleep 2
  fi
  (
    cd server &&
      NAOTA_STATE_DIR="$PWD" nohup ../.venv/bin/python -m uvicorn main:app \
        --host "${NAOTA_HOST:-127.0.0.1}" --port "$port" > naota.log 2>&1 &
  )
  echo "==> Restarted (nohup). Logs: server/naota.log"
}

has_systemd_unit() {
  command -v systemctl >/dev/null 2>&1 || return 1
  systemctl list-unit-files 2>/dev/null | grep -q "^$NAME\.service"
}

restart_native() {
  local job="gui/$(id -u)/${NAOTA_LAUNCHD_LABEL:-com.naota.os}"
  if has_systemd_unit; then
    restart_with_systemd
  elif [ "$(uname)" = "Darwin" ] && launchctl print "$job" >/dev/null 2>&1; then
    restart_with_launchd "$job"
  else
    restart_with_nohup
  fi
}

update_native() {
  echo "==> Native → updating Python libraries and restarting the service..."
  [ ! -d .venv ] || ./.venv/bin/pip install -r requirements.txt -q || true
  update_codex
  restart_native
}

# ---------------------------------------------------------------- chạy
echo "==> Pulling the latest code from GitHub..."
git pull --ff-only

case "$MODE" in
  docker) update_docker ;;
  auto)   if is_docker; then update_docker; else update_native; fi ;;
  *)      update_native ;;
esac
