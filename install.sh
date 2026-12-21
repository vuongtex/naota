#!/usr/bin/env bash
# ============================================================================
# NAOTA installer for Linux and macOS, without Docker.
#
#   ./install.sh
#
# Steps: Python 3.10+, git/ripgrep/ffmpeg, Node 22 LTS, the CLI brains (Claude Code,
# Codex, Antigravity, Grok), a venv with the Python libraries, a .env with the admin
# account, then a service that keeps Naota running (LaunchAgent on macOS, systemd on
# Linux, plain nohup when neither is there).
#
# Several copies on one machine: clone each into its own folder and give it a name and a
# port before running, for example
#   NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh
# NAOTA_NAME becomes the systemd unit (naota-shop.service), NAOTA_PORT the listening port.
# Leave both out for the usual naota.service on port 7777.
# ============================================================================
set -euo pipefail

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'; NC='\033[0m'
log()  { echo -e "${CYAN}->${NC} $*"; }
ok()   { echo -e "${GREEN}OK${NC} $*"; }
warn() { echo -e "${YELLOW}!!${NC} $*"; }
err()  { echo -e "${RED}xx${NC} $*" >&2; }
have() { command -v "$1" >/dev/null 2>&1; }

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

# The unit name and port belong to THIS copy. They were fixed values once, so a second copy
# overwrote the first one's /etc/systemd/system/naota.service and both fought over 7777.
SVC="${NAOTA_NAME:-naota}"
PORT="${NAOTA_PORT:-7777}"
if [[ "$SVC" == *[!A-Za-z0-9._-]* ]]; then
  err "NAOTA_NAME may only contain letters, digits, '.', '_' and '-' (got: $SVC)"
  exit 1
fi

SUDO=""
if [ "$(id -u)" -ne 0 ] && have sudo; then SUDO="sudo"; fi

# Which package manager this machine has, looked up once: apt, dnf, brew or none.
PKG=none
if have apt-get; then PKG=apt
elif have dnf; then PKG=dnf
elif have brew; then PKG=brew
fi

# ----------------------------------------------------------------------------
# 1. Python 3.10 or newer, with venv and pip
# ----------------------------------------------------------------------------
# 3.10 is a hard floor: the uvicorn pinned in requirements.txt dropped 3.9 from 0.40 on.
# A bare `python3` cannot be trusted. macOS ships /usr/bin/python3 = 3.9 ahead of Homebrew
# in PATH; the old check printed "OK Python 3.9.6" and pip died 40 lines later with the
# unhelpful "No matching distribution found for uvicorn==0.51.0". So each candidate is
# asked for its real version.
PY_MIN="3.10"
py_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' >/dev/null 2>&1; }

# Order of preference, NOT newest first. requirements.txt pins packages that need compiled
# wheels (fastapi 0.141.1, cryptography, uvloop, watchfiles, pydantic-core). On a very new
# 3.x pip finds no wheel and tries to build from source, which fails on any machine without
# a compiler. 3.12 and 3.11 are the tested choice; a brand-new version is the last resort.
PY_NAMES="python3.12 python3.11 python3.13 python3.10 python3 python3.14 python"
# Homebrew's python can be keg-only (never linked into PATH), so its folders are searched by
# hand too, in the same order. Written out rather than globbed: a glob puts 3.10 before 3.12.
BREW_PY_NAMES="python3.12 python3.11 python3.13 python3.10 python3.14"

PYTHON_BIN=""
find_python() {
  local name dir
  for name in $PY_NAMES; do
    py_ok "$name" && { PYTHON_BIN="$(command -v "$name")"; return 0; }
  done
  for dir in /opt/homebrew/bin /usr/local/bin; do
    for name in $BREW_PY_NAMES; do
      py_ok "$dir/$name" && { PYTHON_BIN="$dir/$name"; return 0; }
    done
  done
  return 1
}

log "Checking Python >= $PY_MIN..."
if ! find_python; then
  log "No Python >= $PY_MIN found - installing..."
  case "$PKG" in
    apt)  $SUDO apt-get update -qq && $SUDO apt-get install -y python3 python3-venv python3-pip ;;
    dnf)  $SUDO dnf install -y python3 python3-pip ;;
    brew) brew install python ;;
    *)    err "Install Python $PY_MIN or newer manually, then re-run."; exit 1 ;;
  esac
  if ! find_python; then
    err "Still no Python >= $PY_MIN after install (found: $(python3 --version 2>&1 || echo none))."
    err "Install it manually (macOS: brew install python), then re-run."
    exit 1
  fi
fi
# Debian and Ubuntu split venv into its own package.
if ! "$PYTHON_BIN" -m venv --help >/dev/null 2>&1 && [ "$PKG" = apt ]; then
  $SUDO apt-get install -y python3-venv
fi
ok "$("$PYTHON_BIN" --version) ($PYTHON_BIN)"

# ----------------------------------------------------------------------------
# 2. git, ripgrep, ffmpeg (nice to have: a failure only warns)
# ----------------------------------------------------------------------------
log "Installing system deps (git, ripgrep, ffmpeg)..."
case "$PKG" in
  apt)  $SUDO apt-get install -y git ripgrep ffmpeg curl >/dev/null 2>&1 || warn "some deps skipped" ;;
  dnf)  $SUDO dnf install -y git ripgrep ffmpeg curl >/dev/null 2>&1 || warn "some deps skipped" ;;
  brew) brew install git ripgrep ffmpeg >/dev/null 2>&1 || warn "some deps skipped" ;;
esac

# ----------------------------------------------------------------------------
# 3. Node.js 22 LTS: from the package manager, or the nodejs.org tarball
# ----------------------------------------------------------------------------
# The first patched release on each supported line, from the Node.js security release of
# 2026-10-21 (it fixes CVE-2026-111497, a Brotli remote code execution). Must match PATCHED
# in server/node_security.py; a test compares the two.
node_floor() {
  case "$1" in
    22) echo 22.23.4;;
    24) echo 24.22.1;;
    26) echo 26.12.1;;
  esac
}
ver_num() { echo "$1" | awk -F. '{ printf "%d%04d%04d\n", $1, $2, $3 }'; }
node_major() { node -v | sed 's/^v//;s/\..*//'; }

# Prints one word: ok, outdated (a supported line without the patch), eol (a line that gets
# no fixes any more) or missing.
node_status() {
  have node || { echo missing; return; }
  local full major floor
  full="$(node -v | sed 's/^v//')"
  major="${full%%.*}"
  floor="$(node_floor "$major")"
  if [ -z "$floor" ]; then
    if [ "$major" -gt 26 ]; then echo ok; else echo eol; fi
  elif [ "$(ver_num "$full")" -lt "$(ver_num "$floor")" ]; then
    echo outdated
  else
    echo ok
  fi
}

# 22 LTS goes in when Node is missing, older than 22, or an unpatched 22. A 24 or 26 the
# owner chose stays and only gets a warning further down: replacing it would be a downgrade.
need_node() {
  case "$(node_status)" in
    missing) return 0 ;;
    ok) return 1 ;;
  esac
  [ "$(node_major)" -le 22 ]
}

# Last resort: unpack the official build into ~/.naota/node and link it into ~/.local/bin.
node_from_tarball() {
  local arch na nos=linux tarball tmp tool
  arch="$(uname -m)"
  case "$arch" in
    x86_64) na=x64 ;;
    aarch64|arm64) na=arm64 ;;
    *) err "unsupported arch $arch"; exit 1 ;;
  esac
  # A Mac without Homebrew ends up here as well (the desktop installer never installs brew),
  # and the Linux build does not run on it, so pick the build for this system.
  [ "$(uname -s)" = "Darwin" ] && nos=darwin
  tarball="$(curl -fsSL https://nodejs.org/dist/latest-v22.x/ | grep -oE "node-v22\.[0-9]+\.[0-9]+-${nos}-${na}\.tar\.xz" | head -1)"
  tmp="$(mktemp -d)"
  curl -fsSL "https://nodejs.org/dist/latest-v22.x/${tarball}" -o "$tmp/n.tar.xz"
  mkdir -p "$HOME/.naota"
  rm -rf "$HOME/.naota/node"
  tar xf "$tmp/n.tar.xz" -C "$tmp"
  mv "$tmp"/node-v22* "$HOME/.naota/node"
  rm -rf "$tmp"
  mkdir -p "$HOME/.local/bin"
  for tool in node npm npx; do
    ln -sf "$HOME/.naota/node/bin/$tool" "$HOME/.local/bin/$tool"
  done
  export PATH="$HOME/.local/bin:$PATH"
}

if need_node; then
  log "Installing Node.js 22 LTS (patched)..."
  # Only apt and Homebrew are tried here. Any other machine, dnf included, takes the tarball.
  if [ "$PKG" = apt ]; then
    curl -fsSL https://deb.nodesource.com/setup_22.x | $SUDO -E bash - >/dev/null 2>&1 && $SUDO apt-get install -y nodejs || true
  elif have brew; then
    brew upgrade node@22 2>/dev/null || brew install node@22 || true
  fi
  if need_node; then node_from_tarball; fi
fi
case "$(node_status)" in
  ok)       ok "Node $(node -v)" ;;
  outdated) warn "Node $(node -v) is missing the 2026-10-21 security fix. Upgrade to $(node_floor "$(node_major)") or newer: https://nodejs.org/en/blog/vulnerability/october-2026-security-releases" ;;
  eol)      warn "Node $(node -v) is end of life and gets no security fixes. Install Node.js 22 LTS (22.23.4 or newer) from https://nodejs.org" ;;
  *)        warn "Node.js not found; Claude Code and Codex need it." ;;
esac

# ----------------------------------------------------------------------------
# 4. The CLI brains
# ----------------------------------------------------------------------------
# Claude Code is required: without it Naota has no default brain, so a failure stops here.
if ! have claude; then
  log "Installing Claude Code CLI globally via npm..."
  if ! npm install -g @anthropic-ai/claude-code >/dev/null 2>&1; then
    warn "global npm install needs sudo; retrying..."
    $SUDO npm install -g @anthropic-ai/claude-code
  fi
fi
ok "Claude CLI $(claude --version 2>/dev/null || echo installed)"

# The other brains are best-effort: a missing one only removes that engine from the Models
# page, so a failure warns and the install goes on (set -e must not end it).
#
# cai_them_cli <npm package> <binary> <label>: install or refresh one brain through npm.
# Codex is always reinstalled, because it provides the live model list and an old CLI shows
# an old list. Any other brain that is already there is left alone.
cai_them_cli() {
  if [ "$2" != "codex" ] && command -v "$2" >/dev/null 2>&1; then return 0; fi
  log "Installing $3 globally via npm (best-effort)..."
  if npm install -g "$1" >/dev/null 2>&1 || $SUDO npm install -g "$1" >/dev/null 2>&1; then
    ok "$3 $("$2" --version 2>/dev/null || echo installed)"
  else
    warn "Could not install $3 - that engine will not show on the Models page. Install it by hand: npm i -g $1"
  fi
}
# Gemini CLI is no longer installed: Google cut off every personal account on 2026-06-18.
cai_them_cli @openai/codex@latest codex "Codex CLI"

# cai_cli_script <binary> <label> <install script URL>: Antigravity (the Google route) and
# Grok Build (the xAI route) do not come from npm. Each vendor publishes its own install
# script. Installing both here saves people from typing two vendors' commands in a terminal,
# which is exactly where a non-technical owner gets stuck on two "CLI not installed" cards.
# A third-party script can fail for many reasons (network, odd machine, a moved URL), so a
# failure is one warning line and nothing more. Signing in stays with the user, on the Models
# page once Naota runs.
cai_cli_script() {
  local bin="$1" label="$2" url="$3"
  if have "$bin"; then ok "$label da co san"; return 0; fi
  log "Installing $label (best-effort, script cua nha cung cap)..."
  if ! curl -fsSL "$url" | bash >/dev/null 2>&1; then
    warn "Could not install $label - that engine will not show on the Models page. Install it by hand: curl -fsSL $url | bash"
    return 0
  fi
  export PATH="$HOME/.local/bin:$PATH"
  if have "$bin"; then
    ok "$label"
  else
    warn "$label: the installer finished but binary '$bin' is not on PATH yet. Open a new terminal and retry: curl -fsSL $url | bash"
  fi
}
cai_cli_script agy "Antigravity CLI (Google)" https://antigravity.google/cli/install.sh
cai_cli_script grok "Grok Build (xAI)" https://x.ai/cli/install.sh

# ----------------------------------------------------------------------------
# 5. The venv and the Python libraries
# ----------------------------------------------------------------------------
log "Creating virtualenv (.venv)..."
# A .venv left by an earlier failed run may be on 3.9. Reusing it brings back the very
# uvicorn error the Python check above is there to prevent, so it is rebuilt.
if [ -d .venv ] && ! py_ok ./.venv/bin/python; then
  warn ".venv runs $(./.venv/bin/python --version 2>&1 || echo 'an unusable Python') - rebuilding with $PYTHON_BIN"
  rm -rf .venv
fi
if [ ! -d .venv ]; then "$PYTHON_BIN" -m venv .venv; fi
./.venv/bin/pip install --upgrade pip -q
./.venv/bin/pip install -r requirements.txt -q
ok "Python deps installed"

# ----------------------------------------------------------------------------
# 6. .env (tokens go in there, so only the owner may read it)
# ----------------------------------------------------------------------------
if [ -f .env ]; then
  chmod 600 .env 2>/dev/null || true
  ok ".env exists"
else
  cp env.example .env
  chmod 600 .env
  ok "Created .env from template"
fi

# ----------------------------------------------------------------------------
# 7. A couple of questions (only when someone is at the keyboard)
# ----------------------------------------------------------------------------
if [ -t 0 ]; then
  read -rp "Vault path [blank = in-repo vault/]: " VP || true
  if [ -n "${VP:-}" ]; then
    if grep -q '^OBSIDIAN_VAULT_PATH=' .env; then
      sed -i.bak "s|^OBSIDIAN_VAULT_PATH=.*|OBSIDIAN_VAULT_PATH=$VP|" .env && rm -f .env.bak
    else
      echo "OBSIDIAN_VAULT_PATH=$VP" >> .env
    fi
  fi
fi
grep -q '^NAOTA_HOST=' .env || echo "NAOTA_HOST=127.0.0.1" >> .env

# --- 7b. The admin account, set during the install ---
#
# Without this step, anyone who opened Naota to the internet met the SETUP CODE: the server
# printed a random string in its log at startup, and the user had to SSH in, read the log and
# paste the code into the browser to create the account. The code has a reason to exist (a
# stranger who only knows the URL must not grab the first admin account), but sending people
# to read logs right after their first install is a poor welcome.
#
# Setting the account here fixes both sides. Whoever runs this script is already on the
# server, so one question costs nothing; and the server starts with an admin in place, so
# setup_token_required() is false and the SETUP CODE never shows.
#
# The code mechanism itself stays: it still guards installs done some other way (a hand-made
# compose file, a bare image). Removing it would leave /auth/setup open to whoever reaches the
# URL before the owner, and what they would get is a machine with Bash, full rights, and the
# owner's POS, ads and email already connected.
_gen_pw() { python3 -c "import secrets,string; a=string.ascii_letters+string.digits; print(''.join(secrets.choice(a) for _ in range(20)))"; }

# _env_set KEY VALUE: write one .env entry. Done in Python, not sed: a password someone types
# can hold | & \ " ' and each of those breaks a typical sed command. The value travels in argv,
# so the shell never interprets it, and it is written double-quoted with escapes so that
# python-dotenv reads back exactly the same string. A commented-out line is left as it is.
_env_set() {
  python3 - "$1" "$2" <<'PY'
import pathlib
import sys

key, value = sys.argv[1], sys.argv[2]
quoted = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
env_file = pathlib.Path(".env")
old_lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
new_lines, written = [], False
for line in old_lines:
    is_entry = not line.lstrip().startswith("#") and line.split("=", 1)[0].strip() == key
    if not is_entry:
        new_lines.append(line)
    elif not written:
        new_lines.append(f"{key}={quoted}")
        written = True
if not written:
    new_lines.append(f"{key}={quoted}")
env_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
PY
}

# _env_has KEY: true when .env gives KEY a real, non-empty value (comments do not count).
_env_has() { grep -qE "^[[:space:]]*$1=[\"']?[^\"'[:space:]]" .env 2>/dev/null; }

ADMIN_PW_SINH=""   # set only when the script made the password up, so it is shown once at the end
if _env_has NAOTA_ADMIN_PASSWORD; then
  ok "Admin account already set in .env - keeping it"
else
  ADMIN_USER="admin"
  ADMIN_PW=""
  if [ -t 0 ]; then
    echo ""
    log "Naota admin account (required: the AI brain runs with full rights on this machine):"
    read -rp "  Username [admin]: " AU || true
    if [ -n "${AU:-}" ]; then ADMIN_USER="$AU"; fi
    while :; do
      read -rsp "  Password (Enter = generate a strong one): " AP || true
      echo ""
      if [ -z "${AP:-}" ]; then
        ADMIN_PW="$(_gen_pw)"; ADMIN_PW_SINH="$ADMIN_PW"
        break
      fi
      # The server refuses fewer than 8 characters too (/auth/setup in main.py). Saying it
      # here tells people while they type, not at their first sign-in with a useless .env.
      if [ "${#AP}" -lt 8 ]; then warn "  At least 8 characters."; continue; fi
      read -rsp "  Repeat it: " AP2 || true
      echo ""
      if [ "$AP" = "${AP2:-}" ]; then ADMIN_PW="$AP"; break; fi
      warn "  The two entries do not match, try again."
    done
  else
    # No keyboard (curl | bash, CI, another script calling this one). Make one up rather than
    # leave it empty: empty would send the user straight back to the read-the-log screen.
    ADMIN_PW="$(_gen_pw)"; ADMIN_PW_SINH="$ADMIN_PW"
  fi
  _env_set NAOTA_ADMIN_USER "$ADMIN_USER"
  _env_set NAOTA_ADMIN_PASSWORD "$ADMIN_PW"
  chmod 600 .env
  ok "Admin account saved in .env"
fi

# --- 7c. Two-factor sign-in: asked here, switched on in the browser ---
#
# Not done in the terminal on purpose. Turning it on means scanning a QR code, and a QR code
# drawn in a terminal looks wrong on half the machines (font, cell shape, light or dark
# background), with the user holding a phone up to an SSH window. A few seconds later they
# open the browser to sign in anyway, and that is the right place for the code.
#
# So this step only records the wish in .env. The server reads the flag and opens the 2FA
# screen on the Account page. The flag is not a security barrier and switches nothing on:
# 2FA becomes active only after the user scans the code and types one correct number.
# Switching it on before they prove their app makes the right numbers would lock them out of
# the machine they just installed.
if ! _env_has NAOTA_SETUP_2FA && [ -t 0 ]; then
  read -rp "  Turn on two-factor sign-in (Google Authenticator)? [y/N]: " TFA || true
  if [[ "${TFA:-}" == [yY]* ]]; then
    _env_set NAOTA_SETUP_2FA 1
    ok "Noted - the first time you open the dashboard, the Account page will show the QR code to scan"
  else
    log "Skipped - you can turn it on any time under Dashboard → Account"
  fi
fi

# --- 7d. Codex's own sandbox: try it once ---
#
# At the lighter levels (suggest, auto) Codex runs each file command of a background job
# inside bubblewrap, which needs an unprivileged user namespace. Ubuntu 24.04 blocks those
# through AppArmor by default, and so do hardened VPS kernels. There, every ChatGPT background
# job reads no file at all (`bwrap: ...` on each command), and the owner only finds out from a
# note under the report. So Codex itself is asked: if its sandbox cannot start here,
# NAOTA_CODEX_SANDBOX=off goes into .env, the same as in the Docker image, and the cost is
# spelled out. A value the owner already set is kept, and any other failure changes nothing.
codex_sandbox_probe() {
  local out
  [ "$(uname -s)" = "Linux" ] || return 0
  grep -qE '^[[:space:]]*NAOTA_CODEX_SANDBOX[[:space:]]*=' .env 2>/dev/null && return 0
  command -v codex >/dev/null 2>&1 || return 0
  command -v timeout >/dev/null 2>&1 || return 0
  if out="$(timeout 60 codex sandbox -- true 2>&1)"; then
    ok "Codex sandbox works on this machine"
    return 0
  fi
  printf '%s' "$out" | grep -qE 'bwrap:|Failed to make / slave' || return 0
  printf '\n# Set by install.sh: Codex (ChatGPT) cannot start its own sandbox on this machine (bubblewrap is blocked).\nNAOTA_CODEX_SANDBOX=off\n' >> .env
  warn "Codex (ChatGPT) cannot start its own sandbox here (the system blocks user namespaces, common on Ubuntu 24.04)."
  warn "Wrote NAOTA_CODEX_SANDBOX=off to .env so ChatGPT background jobs can read and write files, as in Docker."
  warn "Trade-off: a ChatGPT job at the read-only level is no longer stopped from writing files. Money, orders,"
  warn "posting and messaging stay guarded by the MCP Hub. To keep the sandbox instead, see docs/16-cau-hinh-env.md."
}
codex_sandbox_probe

# --- 8. Remind about the one-time Claude sign-in ---
if ! claude auth status >/dev/null 2>&1; then
  warn "Claude CLI is not logged in. Run this ONCE (opens a browser-login URL):"
  echo "      claude auth login --claudeai"
fi

# ----------------------------------------------------------------------------
# 9. Keep Naota running
# ----------------------------------------------------------------------------
# macOS: a LaunchAgent (bin/naota-autostart.sh) rather than nohup. The server starts when the
# user logs in, the dashboard opens in the browser, and it opens once right after this
# install too. NAOTA_NO_AUTOSTART=1 skips that and uses nohup as before, opening nothing.
# A second copy (NAOTA_NAME set) also uses nohup: the LaunchAgent has one shared label,
# com.naota.os, and two copies would overwrite each other.
# Linux: a systemd unit named after this copy. Anything else: nohup.
PY="$APP_DIR/.venv/bin/python"
if [ "$(uname -s)" = "Darwin" ] && [ "${NAOTA_NO_AUTOSTART:-0}" != "1" ] && [ -z "${NAOTA_NAME:-}" ] && [ -f "$APP_DIR/bin/naota-autostart.sh" ]; then
  log "Installing login auto-start (LaunchAgent, port $PORT)..."
  NAOTA_PORT="$PORT" bash "$APP_DIR/bin/naota-autostart.sh" install
  ok "Starts at login and opens the dashboard. Turn off: ./bin/naota-autostart.sh uninstall"
elif command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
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
else
  warn "systemd not available - starting under nohup..."
  (
    cd "$APP_DIR/server" &&
      NAOTA_STATE_DIR="$APP_DIR/server" NAOTA_PORT="$PORT" \
        nohup "$PY" -m uvicorn main:app --host 127.0.0.1 --port "$PORT" > "$APP_DIR/server/naota.log" 2>&1 &
  )
  ok "Started. Logs: $APP_DIR/server/naota.log"
fi

echo ""
ok "NAOTA is up at: http://127.0.0.1:$PORT"
log "Remote access (SSH tunnel): ssh -L $PORT:localhost:$PORT $(whoami)@<vps-ip>"

# A made-up password is printed here and nowhere else, once. It never goes into a service log
# and is not shown again on a later run; .env (chmod 600) keeps it. It comes after the start-up
# lines so it is at the bottom of the screen, where the person is surely still looking.
if [ -n "${ADMIN_PW_SINH:-}" ]; then
  bar="=================================================================="
  printf '\n%s\n' "$bar"
  echo "  ADMIN ACCOUNT (saved in .env, shown only ONCE):"
  echo "      Username:  ${ADMIN_USER:-admin}"
  echo "      Password:  $ADMIN_PW_SINH"
  echo "  Copy it somewhere safe now. You can change it later under Dashboard → Account."
  echo "$bar"
fi
echo ""
log "Remote access through a Cloudflare Tunnel (no open port, HTTPS included):"
echo "    1) Sign in with the admin account above (the AI brain runs with full rights!)."
if have cloudflared; then
  echo "    2) cloudflared tunnel --url http://localhost:$PORT   → open https://<random>.trycloudflare.com"
else
  echo "    2) Install cloudflared:  curl -fsSL https://pkg.cloudflare.com/cloudflared.deb -o /tmp/cf.deb && $SUDO dpkg -i /tmp/cf.deb"
  echo "       Then:  cloudflared tunnel --url http://localhost:$PORT"
fi
