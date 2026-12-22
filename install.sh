#!/usr/bin/env bash
# ----------------------------------------------------------------------------
# NAOTA, native install on Linux or macOS (no Docker involved).
#
#     ./install.sh
#
# What it sets up, in this order:
#   Python 3.10+  ->  git, ripgrep, ffmpeg  ->  Node 22 LTS  ->  the AI command-line tools
#   (Claude Code, Codex, Antigravity, Grok)  ->  .venv + requirements  ->  .env with an
#   admin account  ->  something that keeps Naota alive (LaunchAgent on a Mac, systemd on
#   Linux, nohup as the fallback).
#
# Running more than one Naota on a machine: clone each one into its own folder and give it
# a name and a port, e.g.
#     NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh
# The name becomes the systemd unit (naota-shop.service). With neither variable set you get
# naota.service on port 7777.
# ----------------------------------------------------------------------------
set -euo pipefail

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'; NC='\033[0m'
# One printer, four moods. err goes to stderr, the others to stdout.
say()  { local colour="$1" mark="$2"; shift 2; echo -e "${colour}${mark}${NC} $*"; }
log()  { say "$CYAN" "->" "$@"; }
ok()   { say "$GREEN" "OK" "$@"; }
warn() { say "$YELLOW" "!!" "$@"; }
err()  { say "$RED" "xx" "$@" >&2; }
have() { command -v "$1" >/dev/null 2>&1; }

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

# This copy's own unit name and port. Both used to be constants, so installing a second copy
# replaced the first one's /etc/systemd/system/naota.service and the two fought over 7777.
SVC="${NAOTA_NAME:-naota}"
PORT="${NAOTA_PORT:-7777}"
case "$SVC" in
  *[!A-Za-z0-9._-]*)
    err "NAOTA_NAME may only contain letters, digits, '.', '_' and '-' (got: $SVC)"
    exit 1 ;;
esac

SUDO=""
[ "$(id -u)" -eq 0 ] || { have sudo && SUDO="sudo"; } || true

# The package manager, decided once for the whole script.
if have apt-get; then PKG=apt
elif have dnf; then PKG=dnf
elif have brew; then PKG=brew
else PKG=none
fi

# ============================================================================
# Step 1 - a Python that is at least 3.10 (with venv and pip)
# ============================================================================
# Why 3.10: the uvicorn version in requirements.txt no longer installs on 3.9.
# Why not trust `python3`: on a Mac /usr/bin/python3 is 3.9 and sits before Homebrew in PATH.
# The old check said "OK Python 3.9.6" and pip failed much later with "No matching
# distribution found for uvicorn==0.51.0", which tells nobody anything. So every candidate
# is asked what it really is.
PY_MIN="3.10"
py_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' >/dev/null 2>&1; }

# Candidates in the order we WANT them, which is not newest first: fastapi, cryptography,
# uvloop, watchfiles and pydantic-core need prebuilt wheels, and a just-released Python often
# has none yet, so pip would try to compile and fail on a machine without a compiler.
# Homebrew's keg-only pythons never reach PATH, so their folders are listed explicitly (a glob
# would sort 3.10 ahead of 3.12).
python_candidates() {
  local dir ver
  printf '%s\n' python3.12 python3.11 python3.13 python3.10 python3 python3.14 python
  for dir in /opt/homebrew/bin /usr/local/bin; do
    for ver in 3.12 3.11 3.13 3.10 3.14; do echo "$dir/python$ver"; done
  done
}

PYTHON_BIN=""
find_python() {
  local cand
  while read -r cand; do
    if py_ok "$cand"; then PYTHON_BIN="$(command -v "$cand")"; return 0; fi
  done < <(python_candidates)
  return 1
}

install_python() {
  case "$PKG" in
    apt)  $SUDO apt-get update -qq && $SUDO apt-get install -y python3 python3-venv python3-pip ;;
    dnf)  $SUDO dnf install -y python3 python3-pip ;;
    brew) brew install python ;;
    *)    err "Install Python $PY_MIN or newer manually, then re-run."; exit 1 ;;
  esac
}

log "Checking Python >= $PY_MIN..."
if ! find_python; then
  log "No Python >= $PY_MIN found - installing..."
  install_python
  find_python || {
    err "Still no Python >= $PY_MIN after install (found: $(python3 --version 2>&1 || echo none))."
    err "Install it manually (macOS: brew install python), then re-run."
    exit 1
  }
fi
# Debian and Ubuntu ship venv as a separate package.
if [ "$PKG" = apt ] && ! "$PYTHON_BIN" -m venv --help >/dev/null 2>&1; then
  $SUDO apt-get install -y python3-venv
fi
ok "$("$PYTHON_BIN" --version) ($PYTHON_BIN)"

# ============================================================================
# Step 2 - git, ripgrep, ffmpeg (useful, not required: failure is only a warning)
# ============================================================================
log "Installing system deps (git, ripgrep, ffmpeg)..."
case "$PKG" in
  apt)  sys_deps=($SUDO apt-get install -y git ripgrep ffmpeg curl) ;;
  dnf)  sys_deps=($SUDO dnf install -y git ripgrep ffmpeg curl) ;;
  brew) sys_deps=(brew install git ripgrep ffmpeg) ;;
  *)    sys_deps=() ;;
esac
if [ "${#sys_deps[@]}" -gt 0 ]; then
  "${sys_deps[@]}" >/dev/null 2>&1 || warn "some deps skipped"
fi

# ============================================================================
# Step 3 - Node.js 22 LTS (package manager first, the nodejs.org tarball last)
# ============================================================================
# Lowest safe release per supported line after the Node.js security release of 2026-10-21
# (CVE-2026-111497, remote code execution through Brotli). server/node_security.py holds the
# same table as PATCHED, and a test checks that both agree.
node_floor() {
  case "$1" in
    22) echo 22.23.4;;
    24) echo 24.22.1;;
    26) echo 26.12.1;;
  esac
}
# "22.23.4" -> 2200230004, so two versions compare as plain integers.
ver_num() {
  local a b c
  IFS=. read -r a b c <<< "$1"
  printf '%d%04d%04d\n' "$((10#${a:-0}))" "$((10#${b:-0}))" "$((10#${c:-0}))"
}
node_version() { local v; v="$(node -v)"; echo "${v#v}"; }
node_major() { local v; v="$(node_version)"; echo "${v%%.*}"; }

# One word out: ok, outdated (supported line, patch missing), eol (line no longer fixed),
# or missing.
node_status() {
  have node || { echo missing; return; }
  local full floor
  full="$(node_version)"
  floor="$(node_floor "${full%%.*}")"
  if [ -n "$floor" ]; then
    if [ "$(ver_num "$full")" -ge "$(ver_num "$floor")" ]; then echo ok; else echo outdated; fi
  elif [ "${full%%.*}" -gt 26 ]; then
    echo ok
  else
    echo eol
  fi
}

# Install 22 when Node is absent, below 22, or an unpatched 22. A 24 or 26 picked by the
# owner is kept (only warned about below), because swapping it for 22 is a downgrade.
need_node() {
  local state
  state="$(node_status)"
  [ "$state" = missing ] && return 0
  [ "$state" = ok ] && return 1
  [ "$(node_major)" -le 22 ]
}

# The fallback: the official build unpacked into ~/.naota/node, linked from ~/.local/bin.
# A Mac without Homebrew lands here too (the desktop installer never adds brew), so the build
# has to match the system, not just the CPU.
node_from_tarball() {
  local na nos=linux feed=https://nodejs.org/dist/latest-v22.x name scratch home_node="$HOME/.naota/node" bin
  case "$(uname -m)" in
    x86_64) na=x64 ;;
    aarch64|arm64) na=arm64 ;;
    *) err "unsupported arch $(uname -m)"; exit 1 ;;
  esac
  case "$(uname -s)" in Darwin) nos=darwin ;; esac
  name="$(curl -fsSL "$feed/" | grep -oE "node-v22\.[0-9]+\.[0-9]+-${nos}-${na}\.tar\.xz" | head -1)"
  scratch="$(mktemp -d)"
  curl -fsSL "$feed/$name" -o "$scratch/n.tar.xz"
  tar xf "$scratch/n.tar.xz" -C "$scratch"
  mkdir -p "$HOME/.naota" "$HOME/.local/bin"
  rm -rf "$home_node"
  mv "$scratch"/node-v22* "$home_node"
  rm -rf "$scratch"
  for bin in node npm npx; do ln -sf "$home_node/bin/$bin" "$HOME/.local/bin/$bin"; done
  export PATH="$HOME/.local/bin:$PATH"
}

if need_node; then
  log "Installing Node.js 22 LTS (patched)..."
  # Only apt and Homebrew get a package attempt; everything else (dnf too) uses the tarball.
  case "$PKG" in
    apt) curl -fsSL https://deb.nodesource.com/setup_22.x | $SUDO -E bash - >/dev/null 2>&1 && $SUDO apt-get install -y nodejs || true ;;
    *)   if have brew; then brew upgrade node@22 2>/dev/null || brew install node@22 || true; fi ;;
  esac
  if need_node; then node_from_tarball; fi
fi
case "$(node_status)" in
  ok)       ok "Node $(node -v)" ;;
  outdated) warn "Node $(node -v) is missing the 2026-10-21 security fix. Upgrade to $(node_floor "$(node_major)") or newer: https://nodejs.org/en/blog/vulnerability/october-2026-security-releases" ;;
  eol)      warn "Node $(node -v) is end of life and gets no security fixes. Install Node.js 22 LTS (22.23.4 or newer) from https://nodejs.org" ;;
  *)        warn "Node.js not found; Claude Code and Codex need it." ;;
esac

# ============================================================================
# Step 4 - the AI command-line tools ("brains")
# ============================================================================
# Claude Code is the default brain, so it is the one tool whose failure ends the install.
if ! have claude; then
  log "Installing Claude Code CLI globally via npm..."
  npm install -g @anthropic-ai/claude-code >/dev/null 2>&1 || {
    warn "global npm install needs sudo; retrying..."
    $SUDO npm install -g @anthropic-ai/claude-code
  }
fi
ok "Claude CLI $(claude --version 2>/dev/null || echo installed)"

# Every other brain is optional. Missing one only hides that engine on the Models page, so a
# failure warns and the script carries on.
#
# cai_them_cli <npm package> <binary> <label>
# Codex is reinstalled every time: the model list comes from the CLI itself, and an old CLI
# means an old list. Any other tool that is already present is left untouched.
cai_them_cli() {
  local pkg="$1" bin="$2" label="$3"
  if [ "$bin" != "codex" ] && command -v "$bin" >/dev/null 2>&1; then return 0; fi
  log "Installing $label globally via npm (best-effort)..."
  if ! { npm install -g "$pkg" >/dev/null 2>&1 || $SUDO npm install -g "$pkg" >/dev/null 2>&1; }; then
    warn "Could not install $label - that engine will not show on the Models page. Install it by hand: npm i -g $pkg"
    return 0
  fi
  ok "$label $("$bin" --version 2>/dev/null || echo installed)"
}
# (Gemini CLI is gone: Google closed it to every personal account on 2026-06-18.)
cai_them_cli @openai/codex@latest codex "Codex CLI"

# cai_cli_script <binary> <label> <vendor install script URL>
# Antigravity (Google) and Grok Build (xAI) are not on npm; each vendor ships a script. Doing
# it here spares a non-technical owner from pasting two vendor commands into a terminal.
# Those scripts can break for reasons outside our control, so any failure is a single warning.
# Signing in is left to the owner, from the Models page.
cai_cli_script() {
  local bin="$1" label="$2" url="$3" hint
  hint="curl -fsSL $url | bash"
  if have "$bin"; then ok "$label da co san"; return 0; fi
  log "Installing $label (best-effort, script cua nha cung cap)..."
  curl -fsSL "$url" | bash >/dev/null 2>&1 || {
    warn "Could not install $label - that engine will not show on the Models page. Install it by hand: $hint"
    return 0
  }
  export PATH="$HOME/.local/bin:$PATH"
  if have "$bin"; then ok "$label"; return 0; fi
  warn "$label: the installer finished but binary '$bin' is not on PATH yet. Open a new terminal and retry: $hint"
}
cai_cli_script agy "Antigravity CLI (Google)" https://antigravity.google/cli/install.sh
cai_cli_script grok "Grok Build (xAI)" https://x.ai/cli/install.sh

# ============================================================================
# Step 5 - .venv and the Python packages
# ============================================================================
log "Creating virtualenv (.venv)..."
# A .venv from an earlier, failed run can still be on 3.9; reusing it would bring back the
# exact uvicorn failure step 1 exists to avoid. Throw it away and build a fresh one.
if [ -d .venv ] && ! py_ok ./.venv/bin/python; then
  warn ".venv runs $(./.venv/bin/python --version 2>&1 || echo 'an unusable Python') - rebuilding with $PYTHON_BIN"
  rm -rf .venv
fi
[ -d .venv ] || "$PYTHON_BIN" -m venv .venv
VENV_PIP=./.venv/bin/pip
"$VENV_PIP" install --upgrade pip -q
"$VENV_PIP" install -r requirements.txt -q
ok "Python deps installed"

# ============================================================================
# Step 6 - .env (it will hold tokens, so it is readable by the owner only)
# ============================================================================
if [ ! -f .env ]; then
  cp env.example .env
  chmod 600 .env
  ok "Created .env from template"
else
  chmod 600 .env 2>/dev/null || true
  ok ".env exists"
fi

# ============================================================================
# Step 7 - questions, asked only when a person is at the keyboard
# ============================================================================
# Point OBSIDIAN_VAULT_PATH at the given folder, replacing the line or adding one.
set_vault_path() {
  if ! grep -q '^OBSIDIAN_VAULT_PATH=' .env; then
    echo "OBSIDIAN_VAULT_PATH=$1" >> .env
    return
  fi
  sed -i.bak "s|^OBSIDIAN_VAULT_PATH=.*|OBSIDIAN_VAULT_PATH=$1|" .env && rm -f .env.bak
}
if [ -t 0 ]; then
  read -rp "Vault path [blank = in-repo vault/]: " VP || true
  [ -z "${VP:-}" ] || set_vault_path "$VP"
fi
grep -q '^NAOTA_HOST=' .env || echo "NAOTA_HOST=127.0.0.1" >> .env

# --- 7b. Admin account, chosen right here ---
#
# The server guards a fresh install with a SETUP CODE that it prints to its log: whoever only
# knows the URL must not be able to create the first admin. The price was that a new owner had
# to SSH in and dig through logs before they could even log in. Whoever runs this script is
# already on the box, so asking them costs nothing, and a server that boots with an admin in
# .env never needs the code (setup_token_required() is false), so it never appears.
#
# The code itself is NOT removed. Installs made another way (own compose file, bare image)
# still rely on it; without it /auth/setup would belong to the first visitor, and that visitor
# would get Bash with full rights plus the owner's shop, ads and mail connections.
_gen_pw() { python3 -c 'import secrets, string; print("".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20)))'; }

# _env_set KEY VALUE - write one entry into .env.
# Python rather than sed, since a typed password may contain | & \ " ' and any of those breaks
# a sed expression. The value arrives as an argument (the shell never parses it) and is stored
# double-quoted and escaped, so python-dotenv returns exactly what was typed. The entry takes
# the place of the first live line for KEY, later live copies are dropped, and commented-out
# lines are never touched.
_env_set() {
  python3 - "$1" "$2" <<'PY'
import sys
from pathlib import Path

name, raw = sys.argv[1], sys.argv[2]
entry = name + '="' + raw.replace('\\', '\\\\').replace('"', '\\"') + '"'
path = Path('.env')
lines = path.read_text(encoding='utf-8').splitlines() if path.exists() else []


def defines_name(line):
    if line.lstrip().startswith('#'):
        return False
    return line.split('=', 1)[0].strip() == name


hits = [i for i, line in enumerate(lines) if defines_name(line)]
kept = [line for line in lines if not defines_name(line)]
kept.insert(hits[0] if hits else len(kept), entry)
path.write_text('\n'.join(kept) + '\n', encoding='utf-8')
PY
}

# _env_has KEY - true when .env gives KEY a real, non-empty value (comments do not count).
_env_has() { grep -qE "^[[:space:]]*$1=[\"']?[^\"'[:space:]]" .env 2>/dev/null; }

# Asks for a name and a password. An empty password (plain Enter) leaves ADMIN_PW empty,
# which means "make one up".
ask_admin() {
  echo ""
  log "Naota admin account (required: the AI brain runs with full rights on this machine):"
  read -rp "  Username [admin]: " AU || true
  ADMIN_USER="${AU:-admin}"
  while :; do
    read -rsp "  Password (Enter = generate a strong one): " AP || true
    echo ""
    [ -n "${AP:-}" ] || return 0
    # Same 8-character floor as /auth/setup on the server, said while they type instead of at
    # their first failed sign-in.
    if [ "${#AP}" -lt 8 ]; then warn "  At least 8 characters."; continue; fi
    read -rsp "  Repeat it: " AP2 || true
    echo ""
    if [ "$AP" = "${AP2:-}" ]; then ADMIN_PW="$AP"; return 0; fi
    warn "  The two entries do not match, try again."
  done
}

ADMIN_PW_SINH=""   # filled only for a made-up password, which is then printed once at the very end
if _env_has NAOTA_ADMIN_PASSWORD; then
  ok "Admin account already set in .env - keeping it"
else
  ADMIN_USER="admin"
  ADMIN_PW=""
  # Without a keyboard (curl | bash, CI, a parent script) nothing is asked. A blank password
  # is never stored: it would send the owner straight back to the read-the-log screen.
  if [ -t 0 ]; then ask_admin; fi
  if [ -z "$ADMIN_PW" ]; then ADMIN_PW="$(_gen_pw)"; ADMIN_PW_SINH="$ADMIN_PW"; fi
  _env_set NAOTA_ADMIN_USER "$ADMIN_USER"
  _env_set NAOTA_ADMIN_PASSWORD "$ADMIN_PW"
  chmod 600 .env
  ok "Admin account saved in .env"
fi

# --- 7c. Two-factor sign-in: the wish is noted here, the setup happens in the browser ---
#
# Enrolling means scanning a QR code, and a QR code printed in a terminal is unreliable (font,
# cell shape, dark or light theme). The owner opens the browser a minute later anyway, so the
# Account page is where the code is shown. This flag only opens that screen; it protects
# nothing by itself. Two-factor becomes active after the owner scans and enters one correct
# code, never before, because enforcing it untested could lock them out of their own server.
if [ -t 0 ] && ! _env_has NAOTA_SETUP_2FA; then
  read -rp "  Turn on two-factor sign-in (Google Authenticator)? [y/N]: " TFA || true
  case "${TFA:-}" in
    [yY]*)
      _env_set NAOTA_SETUP_2FA 1
      ok "Noted - the first time you open the dashboard, the Account page will show the QR code to scan" ;;
    *)
      log "Skipped - you can turn it on any time under Dashboard → Account" ;;
  esac
fi

# --- 7d. Can Codex start its own sandbox here? ---
#
# At the suggest and auto levels Codex wraps every file command of a background job in
# bubblewrap, which needs unprivileged user namespaces. Ubuntu 24.04 (AppArmor) and many
# hardened VPS kernels refuse them, and then every ChatGPT background job fails to read any
# file (`bwrap: ...`), something the owner only learns from a footnote in a report. So Codex
# is tried once. If its sandbox cannot start, .env gets NAOTA_CODEX_SANDBOX=off (what the
# Docker image uses) and the trade-off is printed. An owner's own value is never overridden,
# and any other kind of failure leaves .env alone.
codex_sandbox_probe() {
  local tool said
  [ "$(uname -s)" = "Linux" ] || return 0
  if grep -qE '^[[:space:]]*NAOTA_CODEX_SANDBOX[[:space:]]*=' .env 2>/dev/null; then return 0; fi
  for tool in codex timeout; do
    command -v "$tool" >/dev/null 2>&1 || return 0
  done
  if said="$(timeout 60 codex sandbox -- true 2>&1)"; then
    ok "Codex sandbox works on this machine"
    return 0
  fi
  case "$said" in
    *bwrap:* | *"Failed to make / slave"*) ;;
    *) return 0 ;;
  esac
  {
    echo ""
    echo "# Set by install.sh: Codex (ChatGPT) cannot start its own sandbox on this machine (bubblewrap is blocked)."
    echo "NAOTA_CODEX_SANDBOX=off"
  } >> .env
  warn "Codex (ChatGPT) cannot start its own sandbox here (the system blocks user namespaces, common on Ubuntu 24.04)."
  warn "Wrote NAOTA_CODEX_SANDBOX=off to .env so ChatGPT background jobs can read and write files, as in Docker."
  warn "Trade-off: a ChatGPT job at the read-only level is no longer stopped from writing files. Money, orders,"
  warn "posting and messaging stay guarded by the MCP Hub. To keep the sandbox instead, see docs/16-cau-hinh-env.md."
}
codex_sandbox_probe

# --- 8. The one-time Claude sign-in ---
claude auth status >/dev/null 2>&1 || {
  warn "Claude CLI is not logged in. Run this ONCE (opens a browser-login URL):"
  echo "      claude auth login --claudeai"
}

# ============================================================================
# Step 9 - keep Naota running
# ============================================================================
# Mac: a LaunchAgent (bin/naota-autostart.sh) starts the server at login, opens the dashboard,
# and opens it once now. NAOTA_NO_AUTOSTART=1 opts out and falls back to nohup without opening
# anything. A named second copy (NAOTA_NAME) also uses nohup, because the LaunchAgent label
# com.naota.os is shared and two copies would clobber each other.
# Linux: a systemd unit named after this copy. Anything else: nohup.
PY="$APP_DIR/.venv/bin/python"

run_with_launchagent() {
  log "Installing login auto-start (LaunchAgent, port $PORT)..."
  NAOTA_PORT="$PORT" bash "$APP_DIR/bin/naota-autostart.sh" install
  ok "Starts at login and opens the dashboard. Turn off: ./bin/naota-autostart.sh uninstall"
}

run_with_systemd() {
  log "Installing systemd service ($SVC.service, port $PORT)..."
  $SUDO tee "/etc/systemd/system/$SVC.service" >/dev/null <<UNIT
[Unit]
Description=NAOTA ($SVC)
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=$APP_DIR/server
Environment="NAOTA_HOST=127.0.0.1"
Environment="NAOTA_PORT=$PORT"
Environment="NAOTA_STATE_DIR=$APP_DIR/server"
Environment="PATH=$APP_DIR/.venv/bin:/usr/local/bin:/usr/bin:/bin"
ExecStart=$PY -m uvicorn main:app --host 127.0.0.1 --port $PORT
Restart=always
RestartSec=5
KillSignal=SIGTERM
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
UNIT
  $SUDO systemctl daemon-reload
  $SUDO systemctl enable --now "$SVC.service"
  ok "Service installed. Logs: journalctl -u $SVC -f"
}

run_with_nohup() {
  local logfile="$APP_DIR/server/naota.log"
  warn "systemd not available - starting under nohup..."
  (
    cd "$APP_DIR/server" &&
      NAOTA_STATE_DIR="$APP_DIR/server" NAOTA_PORT="$PORT" \
        nohup "$PY" -m uvicorn main:app --host 127.0.0.1 --port "$PORT" > "$logfile" 2>&1 &
  )
  ok "Started. Logs: $logfile"
}

if [ "$(uname -s)" = "Darwin" ] && [ "${NAOTA_NO_AUTOSTART:-0}" != "1" ] && [ -z "${NAOTA_NAME:-}" ] && [ -f "$APP_DIR/bin/naota-autostart.sh" ]; then
  run_with_launchagent
elif command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
  run_with_systemd
else
  run_with_nohup
fi

echo ""
ok "NAOTA is up at: http://127.0.0.1:$PORT"
log "Remote access (SSH tunnel): ssh -L $PORT:localhost:$PORT $(whoami)@<vps-ip>"

# A generated password is shown here, once, and nowhere else: never in a service log, never
# on a later run (.env, mode 600, keeps it). It comes after the start-up lines so it ends up
# at the bottom of the screen, where the owner is still looking.
show_generated_admin() {
  local rule="=================================================================="
  printf '\n%s\n' "$rule"
  echo "  ADMIN ACCOUNT (saved in .env, shown only ONCE):"
  echo "      Username:  ${ADMIN_USER:-admin}"
  echo "      Password:  $ADMIN_PW_SINH"
  echo "  Copy it somewhere safe now. You can change it later under Dashboard → Account."
  echo "$rule"
}
[ -z "${ADMIN_PW_SINH:-}" ] || show_generated_admin

echo ""
log "Remote access through a Cloudflare Tunnel (no open port, HTTPS included):"
echo "    1) Sign in with the admin account above (the AI brain runs with full rights!)."
if have cloudflared; then
  echo "    2) cloudflared tunnel --url http://localhost:$PORT   → open https://<random>.trycloudflare.com"
else
  echo "    2) Install cloudflared:  curl -fsSL https://pkg.cloudflare.com/cloudflared.deb -o /tmp/cf.deb && $SUDO dpkg -i /tmp/cf.deb"
  echo "       Then:  cloudflared tunnel --url http://localhost:$PORT"
fi
