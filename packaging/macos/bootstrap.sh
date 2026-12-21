#!/bin/bash
# ============================================================
# NAOTA - first-time setup on a Mac. NAOTA.app opens Terminal and runs this file.
#
#   bash bootstrap.sh            # installs into ~/Naota (set NAOTA_HOME for another folder)
#
# It fills in whatever the Mac is missing, and needs no Homebrew (most Macs have none):
#   A. Git, from Apple's Command Line Tools. macOS puts up its own "Install" dialog.
#   B. Python 3.10 or newer. macOS only comes with 3.9, so when nothing newer is found, uv
#      (astral.sh) fetches a standalone Python 3.12 into the home folder: no admin password,
#      nothing changed system wide.
#   C. Naota itself, cloned into ~/Naota. It must be a git clone and not a plain copy, since
#      the app's Update button works through git (server/updater.py).
#   D. install.sh for everything else: Node (the nodejs.org build when brew is absent), the
#      four CLI brains, the venv, .env, the admin account, starting at login, then opening Naota.
# Safe to run again: a step that is already done is skipped.
# ============================================================
set -u

NAOTA_HOME="${NAOTA_HOME:-$HOME/Naota}"
REPO="${NAOTA_REPO:-https://github.com/vuongtex/naota.git}"
BRANCH="${NAOTA_BRANCH:-main}"
# Python names to try, best first.
PYTHONS="python3.12 python3.11 python3.13 python3.10 python3"

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'; NC='\033[0m'
step() { echo ""; echo -e "${CYAN}[$1]${NC} $2"; }
ok()   { echo -e "    ${GREEN}OK${NC}  $*"; }
warn() { echo -e "    ${YELLOW}[!]${NC} $*"; }
fail() {
  echo -e "    ${RED}[LOI]${NC} $*"
  echo ""
  echo "Cai dat chua xong. Sua xong thi mo lai NAOTA, cac buoc da xong se duoc bo qua."
  echo "Setup did not finish. Fix the line above, then open NAOTA again."
  exit 1
}

# Where uv, the Naota-owned Node and Homebrew (if any) put their programs.
export PATH="$HOME/.local/bin:$HOME/.naota/node/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

echo ""
echo " =========================================="
echo "  NAOTA - kiem tra va cai nhung gi may con thieu"
echo "  Thu muc cai: $NAOTA_HOME"
echo " =========================================="

# ---------------------------------------------------------------- [A] git
git_ready() { xcode-select -p >/dev/null 2>&1 && git --version >/dev/null 2>&1; }

step A "Git (Command Line Tools cua Apple)"
if ! git_ready; then
  warn "May chua co Command Line Tools. macOS se hien hop thoai: bam Install (Cai dat) va cho tai xong."
  warn "This Mac lacks Apple's Command Line Tools. Click Install in the dialog macOS shows."
  xcode-select --install >/dev/null 2>&1 || true
  # The dialog's download usually takes 5 to 15 minutes. Poll every 5 seconds, give up after 45.
  for _ in $(seq 1 540); do
    git_ready && break
    sleep 5
  done
fi
git --version >/dev/null 2>&1 || fail "Chua co Git. Chay: xcode-select --install, cai xong roi mo lai NAOTA."
ok "$(git --version)"

# ---------------------------------------------------------------- [B] python
# Prints the first Python on PATH that is 3.10 or newer; fails when there is none.
find_py() {
  local name
  for name in $PYTHONS; do
    command -v "$name" >/dev/null 2>&1 || continue
    if "$name" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' >/dev/null 2>&1; then
      echo "$name"
      return 0
    fi
  done
  return 1
}

step B "Python 3.10 tro len"
if ! find_py >/dev/null; then
  warn "Chua co Python 3.10+ (macOS chi kem 3.9). Dang tai Python 3.12 rieng cho Naota (uv)..."
  command -v uv >/dev/null 2>&1 ||
    curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh >/dev/null 2>&1 || true
  if command -v uv >/dev/null 2>&1; then
    uv python install 3.12 >/dev/null 2>&1 || true
    # Recent uv links python3.12 into ~/.local/bin by itself. Older uv only reports the path,
    # so make the link here.
    UVPY="$(uv python find 3.12 2>/dev/null || true)"
    if [ -n "$UVPY" ] && [ ! -x "$HOME/.local/bin/python3.12" ]; then
      mkdir -p "$HOME/.local/bin" && ln -sf "$UVPY" "$HOME/.local/bin/python3.12"
    fi
  fi
fi
PY="$(find_py)" || fail "Chua cai duoc Python 3.12. Tai o https://www.python.org/downloads/macos/ roi mo lai NAOTA."
ok "$("$PY" --version) ($(command -v "$PY"))"

# ---------------------------------------------------------------- [C] source
step C "Tai Naota ve may"
if [ -d "$NAOTA_HOME/.git" ]; then
  ok "Da co ban Naota o $NAOTA_HOME, giu nguyen (cap nhat bang nut Cap nhat trong app)"
else
  if [ -e "$NAOTA_HOME" ] && [ -n "$(ls -A "$NAOTA_HOME" 2>/dev/null)" ]; then
    fail "Thu muc $NAOTA_HOME da co file nhung khong phai ban Naota tai bang git. Doi ten no roi mo lai NAOTA."
  fi
  # blob:none still brings every commit (the updater merges and rolls back on them) but only
  # downloads file contents as they are needed.
  git clone --filter=blob:none --branch "$BRANCH" "$REPO" "$NAOTA_HOME" || fail "Khong tai duoc Naota (kiem tra mang Internet)."
  ok "Da tai ve $NAOTA_HOME"
fi

# ---------------------------------------------------------------- [D] install.sh
step D "Cai Node, cac bo nao AI, thu vien va tu khoi dong (vai phut)"
cd "$NAOTA_HOME" || fail "Khong vao duoc $NAOTA_HOME"
bash ./install.sh || fail "install.sh bao loi, doc cac dong phia tren."

echo ""
ok "Xong. Lan sau mo Naota bang NAOTA trong Launchpad hoac thu muc Applications."
echo "    Done. Next time, open NAOTA from Launchpad or Applications. You can close this window."
