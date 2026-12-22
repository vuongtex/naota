#!/bin/bash
# NAOTA first run on a Mac. NAOTA.app opens Terminal on this file.
#   bash bootstrap.sh        # installs into ~/Naota; NAOTA_HOME picks another folder
# It adds only what the Mac lacks, and works without Homebrew (most Macs have none):
#   A  Git, through Apple's Command Line Tools (macOS shows its own Install dialog).
#   B  Python 3.10 or newer. macOS ships 3.9, so when nothing newer exists, uv (astral.sh)
#      downloads a private Python 3.12 into the home folder. No admin password, nothing
#      changed for the rest of the system.
#   C  Naota, as a git clone in ~/Naota. A plain copy would not do: the Update button in the
#      app works through git (server/updater.py).
#   D  install.sh for the rest: Node (the nodejs.org build when brew is missing), the four AI
#      command-line tools, .venv, .env, the admin account, start at login, then open Naota.
# Running it again is harmless; whatever is already done gets skipped.
set -u

NAOTA_HOME="${NAOTA_HOME:-$HOME/Naota}"
REPO="${NAOTA_REPO:-https://github.com/vuongtex/naota.git}"
BRANCH="${NAOTA_BRANCH:-main}"

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'; NC='\033[0m'
step() { printf '\n'; echo -e "${CYAN}[$1]${NC} $2"; }
# Lines under a step: four spaces, a coloured tag, a gap, then the text.
_under() { local colour="$1" tag="$2" gap="$3"; shift 3; echo -e "    ${colour}${tag}${NC}${gap}$*"; }
ok()   { _under "$GREEN" "OK" "  " "$@"; }
warn() { _under "$YELLOW" "[!]" " " "$@"; }
# Prints the problem plus how to carry on, then stops. A second run skips finished steps.
fail() {
  _under "$RED" "[LOI]" " " "$@"
  printf '\n%s\n%s\n' \
    "Cai dat chua xong. Sua xong thi mo lai NAOTA, cac buoc da xong se duoc bo qua." \
    "Setup did not finish. Fix the line above, then open NAOTA again."
  exit 1
}

# Folders where uv, Naota's own Node and Homebrew (when present) keep their programs.
export PATH="$HOME/.local/bin:$HOME/.naota/node/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

printf '\n%s\n%s\n%s\n%s\n' \
  " ==========================================" \
  "  NAOTA - kiem tra va cai nhung gi may con thieu" \
  "  Thu muc cai: $NAOTA_HOME" \
  " =========================================="

# ---------------------------------------------------------------- A: git
have_git() { xcode-select -p >/dev/null 2>&1 && git --version >/dev/null 2>&1; }

step_git() {
  step A "Git (Command Line Tools cua Apple)"
  if ! have_git; then
    warn "May chua co Command Line Tools. macOS se hien hop thoai: bam Install (Cai dat) va cho tai xong."
    warn "This Mac lacks Apple's Command Line Tools. Click Install in the dialog macOS shows."
    xcode-select --install >/dev/null 2>&1 || true
    # That download normally takes 5 to 15 minutes. Look every 5 seconds for up to 45 minutes.
    for _ in $(seq 1 540); do
      have_git && break
      sleep 5
    done
  fi
  git --version >/dev/null 2>&1 || fail "Chua co Git. Chay: xcode-select --install, cai xong roi mo lai NAOTA."
  ok "$(git --version)"
}

# ---------------------------------------------------------------- B: python
# Echoes the first Python on PATH that is 3.10 or newer, best choice first; fails if none.
modern_python() {
  local name
  for name in python3.12 python3.11 python3.13 python3.10 python3; do
    command -v "$name" >/dev/null 2>&1 || continue
    "$name" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' >/dev/null 2>&1 || continue
    echo "$name"
    return 0
  done
  return 1
}

# Python 3.12 just for Naota, through uv, without touching the system.
python_via_uv() {
  local found
  command -v uv >/dev/null 2>&1 ||
    curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh >/dev/null 2>&1 || true
  command -v uv >/dev/null 2>&1 || return 0
  uv python install 3.12 >/dev/null 2>&1 || true
  # A recent uv links python3.12 into ~/.local/bin itself; an older one only prints the path,
  # so the link is made here in that case.
  found="$(uv python find 3.12 2>/dev/null || true)"
  if [ -n "$found" ] && [ ! -x "$HOME/.local/bin/python3.12" ]; then
    mkdir -p "$HOME/.local/bin" && ln -sf "$found" "$HOME/.local/bin/python3.12"
  fi
}

step_python() {
  local py
  step B "Python 3.10 tro len"
  if ! modern_python >/dev/null; then
    warn "Chua co Python 3.10+ (macOS chi kem 3.9). Dang tai Python 3.12 rieng cho Naota (uv)..."
    python_via_uv
  fi
  py="$(modern_python)" || fail "Chua cai duoc Python 3.12. Tai o https://www.python.org/downloads/macos/ roi mo lai NAOTA."
  ok "$("$py" --version) ($(command -v "$py"))"
}

# ---------------------------------------------------------------- C: the code
step_clone() {
  step C "Tai Naota ve may"
  if [ -d "$NAOTA_HOME/.git" ]; then
    ok "Da co ban Naota o $NAOTA_HOME, giu nguyen (cap nhat bang nut Cap nhat trong app)"
    return
  fi
  if [ -e "$NAOTA_HOME" ] && [ -n "$(ls -A "$NAOTA_HOME" 2>/dev/null)" ]; then
    fail "Thu muc $NAOTA_HOME da co file nhung khong phai ban Naota tai bang git. Doi ten no roi mo lai NAOTA."
  fi
  # blob:none keeps the whole commit history (the updater merges and rolls back on it) while
  # file contents are only fetched when they are needed.
  git clone --filter=blob:none --branch "$BRANCH" "$REPO" "$NAOTA_HOME" || fail "Khong tai duoc Naota (kiem tra mang Internet)."
  ok "Da tai ve $NAOTA_HOME"
}

# ---------------------------------------------------------------- D: install.sh
step_install() {
  step D "Cai Node, cac bo nao AI, thu vien va tu khoi dong (vai phut)"
  cd "$NAOTA_HOME" || fail "Khong vao duoc $NAOTA_HOME"
  bash ./install.sh || fail "install.sh bao loi, doc cac dong phia tren."
}

step_git
step_python
step_clone
step_install

echo ""
ok "Xong. Lan sau mo Naota bang NAOTA trong Launchpad hoac thu muc Applications."
echo "    Done. Next time, open NAOTA from Launchpad or Applications. You can close this window."
