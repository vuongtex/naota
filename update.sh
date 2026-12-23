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
# Giá trị không nằm trong ngoặc kép thì phần " # ghi chú" ở cuối dòng không thuộc về nó.
dotenv_get() {
  [ -f .env ] || return 0
  sed -E -n "s/^[[:space:]]*(export[[:space:]]+)?$1[[:space:]]*=[[:space:]]*//p" .env | tail -1 | tr -d '\r' |
    sed -e "s/^\(\"[^\"]*\"\)[[:space:]]*#.*$/\1/" -e "s/^\('[^']*'\)[[:space:]]*#.*$/\1/" \
      -e "/^[^\"']/s/[[:space:]]#.*$//" -e 's/^#.*$//' -e 's/[[:space:]]*$//' -e "s/^\"\(.*\)\"$/\1/" -e "s/^'\(.*\)'$/\1/"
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

# Container Caddy của file https có tên cố định, nên bản mang tên khác phải nhìn thư mục compose.
has_own_caddy() {
  container_names | grep -qx "$NAME-caddy" && return 0
  local folder
  folder="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' \
    naota-caddy 2>/dev/null)" || return 1
  [ -n "$folder" ] && [ "$folder" -ef "$PWD" ]
}

# Có mạng naota-web trên máy chưa đủ: chính bản này phải đang nối vào nó.
on_shared_proxy() {
  docker inspect -f '{{range $name, $_ := .NetworkSettings.Networks}}{{println $name}}{{end}}' \
    "$NAME" 2>/dev/null | grep -qx naota-web
}

# ---------------------------------------------------------------- Docker
update_docker() {
  echo "==> Docker → pulling the new image from GHCR and restarting..."
  # Lượt cập nhật phải dùng lại đúng các file compose phụ đang chạy, nếu không chúng bị gỡ mất.
  # Không có file phụ nào thì để compose tự chọn file như lúc cài (không truyền -f).
  local overlay="" args=()
  if has_own_caddy; then
    overlay=docker-compose.https.yml
    echo "==> Caddy (HTTPS) detected → keeping the HTTPS setup."
  fi
  # Proxy chung cho nhiều bản, mỗi bản một tên miền. Thiếu file multi thì bản này mất nhãn
  # Caddy và rời khỏi proxy, nên khi có proxy chung thì file này thay chỗ file https.
  if [ -f docker-compose.multi.yml ] && on_shared_proxy; then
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

# install.sh luôn chạy nohup với server/, kể cả khi .env ghi chỗ khác. Vì vậy .env chỉ được theo khi dữ
# liệu nằm ở đó mà server/ không có gì. Hai nơi đều có thì không đoán: vẫn dùng server/ và báo ra.
has_data() { [ -f "$1/settings.json" ] || [ -f "$1/conversations.db" ]; }

data_folder() {
  local named="${NAOTA_STATE_DIR:-}" usual="$PWD/server"
  if [ -z "$named" ]; then
    named="$(dotenv_get NAOTA_STATE_DIR)"
    case "$named" in
      ""|/*) ;;
      *) named="$usual/$named" ;;
    esac
    if [ -z "$named" ] || [ "$named" -ef "$usual" ] || ! has_data "$named"; then
      named="$usual"
    elif has_data "$usual"; then
      echo "!! Data found in both $usual and $named (.env)." >&2
      echo "   Keeping $usual, as before. To use the other: NAOTA_STATE_DIR=\"$named\" ./update.sh" >&2
      named="$usual"
    fi
  fi
  printf '%s\n' "$named"
}

# Không có systemd hay launchd: tắt tiến trình đang giữ cổng rồi chạy nền lại như install.sh.
restart_with_nohup() {
  local port state host pids
  port="${NAOTA_PORT:-$(dotenv_get NAOTA_PORT)}"
  port="${port:-7777}"
  # Không lấy từ .env: install.sh chỉ mở cho máy này, cập nhật không được tự mở ra ngoài.
  host="${NAOTA_HOST:-127.0.0.1}"
  state="$(data_folder)"
  # Chỉ bên đang nghe ở cổng: trình duyệt đang mở app cũng nối vào cổng này.
  pids="$(lsof -ti tcp:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    echo "==> Stopping the old process (PID: $pids)..."
    # shellcheck disable=SC2086  # một PID mỗi từ
    kill $pids 2>/dev/null || true
    sleep 2
  fi
  (
    cd server &&
      NAOTA_STATE_DIR="$state" nohup ../.venv/bin/python -m uvicorn main:app \
        --host "$host" --port "$port" > naota.log 2>&1 &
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

# ---------------------------------------------------------------- lấy mã mới
# Mốc bản phát hành mà server/updater.py cũng dùng (RELEASE_REF, OLD_HISTORY_REF_PREFIX).
RELEASE_REF=refs/naota/ban-phat-hanh
OLD_HISTORY_PREFIX=refs/naota/lich-su-cu-

commit_of() { git rev-parse -q --verify "$1^{commit}" 2>/dev/null || true; }

# Đường dẫn bản mới thêm vào mà máy đang có file riêng (chưa theo dõi hay bị bỏ qua) khác nội
# dung. git reset --keep ghi đè lặng lẽ file bị bỏ qua (.env, dữ liệu), nên phải dò trước.
blocking_paths() {
  local new="$1" rel parent rc=0
  # 0 or 1 is a real answer; anything else means git could not compare, so refuse.
  git diff --quiet --no-renames --diff-filter=A HEAD "$new" || rc=$?
  [ "$rc" -le 1 ] || return 1
  while IFS= read -r -d '' rel; do
    parent=$(dirname -- "$rel")
    while [ "$parent" != "." ] && [ "$parent" != "/" ]; do
      if [ -e "$parent" ] && [ ! -d "$parent" ] && [ -z "$(git ls-files -- "$parent")" ]; then
        printf '%s\n' "$parent"
      fi
      parent=$(dirname -- "$parent")
    done
    if [ -L "$rel" ] || [ -d "$rel" ]; then
      printf '%s\n' "$rel"
    elif [ -e "$rel" ] && [ "$(git hash-object -- "$rel")" != "$(git rev-parse "$new:$rel")" ]; then
      printf '%s\n' "$rel"
    fi
  done < <(git diff --name-only -z --no-renames --diff-filter=A HEAD "$new")
}

# Nhánh phát hành bắt đầu lại từ một commit gốc mới: chỉ chuyển khi máy không có commit riêng và
# không có file riêng nằm chắn đường. Lịch sử cũ giữ ở refs/naota/lich-su-cu-<giờ>.
switch_to_new_history() {
  local new="$1"; shift
  local own blocked backup
  if [ "$#" -eq 0 ]; then
    echo "!! The new release starts a fresh git history, but this copy has no record of its"
    echo "   previous release. Nothing was changed."
    return 1
  fi
  own=$(git rev-list --count HEAD --not "$@") || return 1
  if [ "$own" != "0" ]; then
    echo "!! The new release starts a fresh git history and this copy has $own commit(s) of"
    echo "   its own. Nothing was changed. By hand:"
    echo "     git branch naota-rieng HEAD && git reset --keep $new"
    echo "   then cherry-pick your commits back from naota-rieng."
    return 1
  fi
  blocked=$(blocking_paths "$new") || return 1
  if [ -n "$blocked" ]; then
    echo "!! The new release needs paths where this copy has files of its own:"
    printf '%s\n' "$blocked" | head -5 | sed 's/^/     /'
    echo "   Nothing was changed. Rename those files, then run ./update.sh again."
    return 1
  fi
  backup="$OLD_HISTORY_PREFIX$(date +%Y%m%d-%H%M%S)"
  git update-ref "$backup" HEAD || return 1
  # --keep keeps uncommitted edits to files the release did not change, and refuses (changing
  # nothing) when an edited file differs in the release.
  git reset --keep "$new" || return 1
  echo "==> Switched to the new release history; the old one is kept at $backup"
}

pull_release() {
  local known=() oid new rc=0
  # Read before the pull: it moves origin/main and FETCH_HEAD to the new release.
  for oid in "$(commit_of "$RELEASE_REF")" "$(commit_of refs/remotes/origin/main)" \
    "$(commit_of FETCH_HEAD)"; do
    [ -z "$oid" ] || known+=("$oid")
  done
  # Old HEADs an earlier switch kept: checked clean then, and where a rollback lands.
  for oid in $(git for-each-ref --format='%(objectname)' "$OLD_HISTORY_PREFIX*"); do
    known+=("$oid")
  done
  if git pull --ff-only; then
    new=$(commit_of FETCH_HEAD)
    [ -z "$new" ] || git update-ref "$RELEASE_REF" "$new"
    return 0
  fi
  new=$(commit_of FETCH_HEAD)
  [ -n "$new" ] || exit 1
  # Exit code 1 means git found no common commit; any other failure stays a failure.
  git merge-base HEAD "$new" >/dev/null 2>&1 || rc=$?
  [ "$rc" = "1" ] || exit 1
  switch_to_new_history "$new" ${known[@]+"${known[@]}"} || exit 1
  git update-ref "$RELEASE_REF" "$new"
}

# ---------------------------------------------------------------- chạy
echo "==> Pulling the latest code from GitHub..."
pull_release

case "$MODE" in
  docker) update_docker ;;
  auto)   if is_docker; then update_docker; else update_native; fi ;;
  *)      update_native ;;
esac
