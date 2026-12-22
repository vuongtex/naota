#!/usr/bin/env bash
# NAOTA installer for Linux and macOS, straight onto the machine (Docker is a separate path).
#   ./install.sh
# The run goes top to bottom and stops at the first hard failure:
#   1 Python 3.10 or newer      2 git, ripgrep, ffmpeg      3 Node.js 22 LTS
#   4 the AI CLIs (Claude Code, Codex, Antigravity, Grok)   5 .venv with requirements.txt
#   6 .env                      7 questions, admin account, 2FA wish, Codex sandbox probe
#   8 Claude sign-in hint       9 keep the server running (LaunchAgent, systemd or nohup)
# Two or more copies on one machine: each lives in its own folder and gets its own name and
# port, for example
#     NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh
# NAOTA_NAME is the systemd unit (naota-shop.service). Leave both out for naota.service on 7777.
set -euo pipefail

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'; NC='\033[0m'
# Every progress line is "<coloured mark> <text>"; only errors go to stderr.
_line() { local paint="$1" tag="$2"; shift 2; echo -e "${paint}${tag}${NC} $*"; }
log()  { _line "$CYAN" "->" "$@"; }
ok()   { _line "$GREEN" "OK" "$@"; }
warn() { _line "$YELLOW" "!!" "$@"; }
err()  { _line "$RED" "xx" "$@" >&2; }
# die LINE... prints each argument as an error line, then stops the install.
die()  { local said; for said in "$@"; do err "$said"; done; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

# Unit name and port belong to this copy. When they were fixed values, a second copy wrote
# over the first one's naota.service and both tried to listen on 7777.
SVC="${NAOTA_NAME:-naota}"
PORT="${NAOTA_PORT:-7777}"
case "$SVC" in *[!A-Za-z0-9._-]*) die "NAOTA_NAME may only contain letters, digits, '.', '_' and '-' (got: $SVC)" ;; esac

# Root needs no prefix; anyone else borrows sudo when the machine has it.
SUDO=""
if [ "$(id -u)" -ne 0 ] && have sudo; then SUDO="sudo"; fi

# apt, dnf, brew or none: looked up once, used by every step below.
if have apt-get; then PKG=apt; elif have dnf; then PKG=dnf; elif have brew; then PKG=brew; else PKG=none; fi

# ---------------------------------------------------------------------------- step 1
# Python 3.10 or newer, with venv and pip.
# 3.10 is the floor because the pinned uvicorn will not install on 3.9. A bare `python3` is
# not trusted: macOS keeps a 3.9 in /usr/bin ahead of Homebrew, and that once looked fine here
# and then broke pip with "No matching distribution found for uvicorn==0.51.0". So each
# candidate below is run and asked for its version.
PY_FLOOR="3.10"
py_ok() { "$1" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' >/dev/null 2>&1; }

# Preferred order, deliberately not newest first: fastapi, cryptography, uvloop, watchfiles and
# pydantic-core ship compiled wheels, and a Python that came out last month may have none yet,
# which sends pip into a source build that fails without a compiler. Homebrew's keg-only
# interpreters are not on PATH, so their two folders are spelled out (a glob would put 3.10
# before 3.12).
python_candidates() {
  local folder minor
  printf '%s\n' python3.12 python3.11 python3.13 python3.10 python3 python3.14 python
  for folder in /opt/homebrew/bin /usr/local/bin; do
    for minor in 12 11 13 10 14; do printf '%s/python3.%s\n' "$folder" "$minor"; done
  done
}

PYTHON_BIN=""
pick_python() {
  local candidate
  while IFS= read -r candidate; do
    py_ok "$candidate" && { PYTHON_BIN="$(command -v "$candidate")"; return 0; }
  done < <(python_candidates)
  return 1
}

python_from_packages() {
  case "$PKG" in
    apt)  $SUDO apt-get update -qq && $SUDO apt-get install -y python3 python3-venv python3-pip ;;
    dnf)  $SUDO dnf install -y python3 python3-pip ;;
    brew) brew install python ;;
    *)    die "Install Python $PY_FLOOR or newer manually, then re-run." ;;
  esac
}

log "Checking Python >= $PY_FLOOR..."
if ! pick_python; then
  log "No Python >= $PY_FLOOR found - installing..."
  python_from_packages
  pick_python || die "Still no Python >= $PY_FLOOR after install (found: $(python3 --version 2>&1 || echo none))." \
    "Install it manually (macOS: brew install python), then re-run."
fi
# On Debian and Ubuntu the venv module is its own package.
if [ "$PKG" = apt ] && ! "$PYTHON_BIN" -m venv --help >/dev/null 2>&1; then $SUDO apt-get install -y python3-venv; fi
ok "$("$PYTHON_BIN" --version) ($PYTHON_BIN)"

# ---------------------------------------------------------------------------- step 2
# git, ripgrep and ffmpeg. Nice to have, so a failed install is only a warning.
log "Installing system deps (git, ripgrep, ffmpeg)..."
case "$PKG" in
  apt)  extras=($SUDO apt-get install -y git ripgrep ffmpeg curl) ;;
  dnf)  extras=($SUDO dnf install -y git ripgrep ffmpeg curl) ;;
  brew) extras=(brew install git ripgrep ffmpeg) ;;
  *)    extras=() ;;
esac
if [ "${#extras[@]}" -gt 0 ] && ! "${extras[@]}" >/dev/null 2>&1; then warn "some deps skipped"; fi

# ---------------------------------------------------------------------------- step 3
# Node.js 22 LTS: from the package manager when possible, else the nodejs.org tarball.
# First safe release of each supported line since the Node.js security release of 2026-10-21
# (CVE-2026-111497, remote code execution through Brotli). PATCHED in server/node_security.py
# is the same table and a test compares the two.
node_floor() {
  case "$1" in
    22) echo 22.23.4;;
    24) echo 24.22.1;;
    26) echo 26.12.1;;
  esac
}
# Turns 22.23.4 into 2200230004 so versions compare with plain -lt.
ver_key() {
  local IFS=.
  local -a part
  read -r -a part <<< "$1"
  printf '%d%04d%04d\n' "$((10#${part[0]:-0}))" "$((10#${part[1]:-0}))" "$((10#${part[2]:-0}))"
}
node_version() { local raw; raw="$(node -v)"; echo "${raw#v}"; }
node_major() { local full; full="$(node_version)"; echo "${full%%.*}"; }

# Prints one word: ok, outdated (supported line without the fix), eol (line no longer
# maintained) or missing.
node_status() {
  have node || { echo missing; return; }
  local full major floor
  full="$(node_version)"
  major="${full%%.*}"
  floor="$(node_floor "$major")"
  if [ -z "$floor" ]; then [ "$major" -gt 26 ] && echo ok || echo eol; return; fi
  [ "$(ver_key "$full")" -lt "$(ver_key "$floor")" ] && echo outdated || echo ok
}

# Yes when Node is missing, older than 22, or a 22 without the fix. An owner's 24 or 26 is
# left in place and only warned about further down, since trading it for 22 is a downgrade.
need_node() {
  local state
  state="$(node_status)"
  [ "$state" != ok ] || return 1
  [ "$state" = missing ] || [ "$(node_major)" -le 22 ]
}

# Last resort: the official build unpacked into ~/.naota/node with links in ~/.local/bin. A Mac
# without Homebrew ends up here too (the desktop installer does not add brew), so the build is
# chosen by operating system as well as by CPU.
node_from_tarball() {
  local feed=https://nodejs.org/dist/latest-v22.x target="$HOME/.naota/node"
  local nos=linux na build workdir tool
  case "$(uname -m)" in
    x86_64) na=x64 ;;
    aarch64 | arm64) na=arm64 ;;
    *) die "unsupported arch $(uname -m)" ;;
  esac
  if [ "$(uname -s)" = Darwin ]; then nos=darwin; fi
  build="$(curl -fsSL "$feed/" | grep -oE "node-v22\.[0-9]+\.[0-9]+-${nos}-${na}\.tar\.xz" | head -1)"
  workdir="$(mktemp -d)"
  curl -fsSL "$feed/$build" -o "$workdir/n.tar.xz"
  tar xf "$workdir/n.tar.xz" -C "$workdir"
  mkdir -p "$HOME/.naota" "$HOME/.local/bin"
  rm -rf "$target"
  mv "$workdir"/node-v22* "$target"
  rm -rf "$workdir"
  for tool in node npm npx; do ln -sf "$target/bin/$tool" "$HOME/.local/bin/$tool"; done
  export PATH="$HOME/.local/bin:$PATH"
}

if need_node; then
  log "Installing Node.js 22 LTS (patched)..."
  # apt tries NodeSource and Homebrew tries node@22; dnf and the rest go to the tarball.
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

# ---------------------------------------------------------------------------- step 4
# The AI command-line tools, one per brain on the Models page.
# Claude Code is the default brain: if it cannot be installed, neither can Naota.
if ! have claude; then
  log "Installing Claude Code CLI globally via npm..."
  npm install -g @anthropic-ai/claude-code >/dev/null 2>&1 \
    || { warn "global npm install needs sudo; retrying..."; $SUDO npm install -g @anthropic-ai/claude-code; }
fi
ok "Claude CLI $(claude --version 2>/dev/null || echo installed)"

# cai_them_cli <npm package> <binary> <label>
# The other brains are optional: without one, only that engine is missing from the Models
# page, so a failure warns and the install goes on. Codex is installed again on every run
# because its model list comes from the CLI and an old CLI shows an old list; any other tool
# already on PATH is kept.
cai_them_cli() {
  local pkg="$1" bin="$2" label="$3"
  case "$bin" in
    codex) ;;
    *) command -v "$bin" >/dev/null 2>&1 && return 0 ;;
  esac
  log "Installing $label globally via npm (best-effort)..."
  npm install -g "$pkg" >/dev/null 2>&1 || $SUDO npm install -g "$pkg" >/dev/null 2>&1 || {
    warn "Could not install $label - that engine will not show on the Models page. Install it by hand: npm i -g $pkg"
    return 0
  }
  ok "$label $("$bin" --version 2>/dev/null || echo installed)"
}
# Gemini CLI is not installed: Google shut it for all personal accounts on 2026-06-18.
cai_them_cli @openai/codex@latest codex "Codex CLI"

# cai_cli_script <binary> <label> <vendor install script URL>
# Antigravity (Google) and Grok Build (xAI) come from the vendors' own scripts, not npm.
# Running them here saves an owner from pasting vendor commands into a terminal. Their
# scripts can fail for reasons on the vendor side, so a failure is one warning and nothing
# more. Signing in happens later, from the Models page.
cai_cli_script() {
  local bin="$1" label="$2" url="$3"
  local by_hand="curl -fsSL $url | bash"
  have "$bin" && { ok "$label da co san"; return 0; }
  log "Installing $label (best-effort, script cua nha cung cap)..."
  curl -fsSL "$url" | bash >/dev/null 2>&1 || {
    warn "Could not install $label - that engine will not show on the Models page. Install it by hand: $by_hand"
    return 0
  }
  export PATH="$HOME/.local/bin:$PATH"
  have "$bin" && { ok "$label"; return 0; }
  warn "$label: the installer finished but binary '$bin' is not on PATH yet. Open a new terminal and retry: $by_hand"
}
cai_cli_script agy "Antigravity CLI (Google)" https://antigravity.google/cli/install.sh
cai_cli_script grok "Grok Build (xAI)" https://x.ai/cli/install.sh

# ---------------------------------------------------------------------------- step 5
# .venv and requirements.txt.
log "Creating virtualenv (.venv)..."
# A .venv left by an older failed run may still be on 3.9, which brings back the uvicorn
# failure step 1 is there to prevent. Such a .venv is removed and built again.
venv_py=./.venv/bin/python
if [ -d .venv ] && ! py_ok "$venv_py"; then
  warn ".venv runs $("$venv_py" --version 2>&1 || echo 'an unusable Python') - rebuilding with $PYTHON_BIN"
  rm -rf .venv
fi
if [ ! -d .venv ]; then "$PYTHON_BIN" -m venv .venv; fi
./.venv/bin/pip install --upgrade pip -q
./.venv/bin/pip install -r requirements.txt -q
ok "Python deps installed"

# ---------------------------------------------------------------------------- step 6
# .env will hold tokens, so only the owner may read it.
if [ -f .env ]; then
  chmod 600 .env 2>/dev/null || true
  ok ".env exists"
else
  cp env.example .env
  chmod 600 .env
  ok "Created .env from template"
fi

# ---------------------------------------------------------------------------- step 7
# Questions. They are only asked when someone is at the keyboard.

# Sets OBSIDIAN_VAULT_PATH, editing the existing line or appending one.
set_vault_path() {
  grep -q '^OBSIDIAN_VAULT_PATH=' .env || { echo "OBSIDIAN_VAULT_PATH=$1" >> .env; return 0; }
  sed -i.bak "s|^OBSIDIAN_VAULT_PATH=.*|OBSIDIAN_VAULT_PATH=$1|" .env && rm -f .env.bak
}
if [ -t 0 ]; then
  read -rp "Vault path [blank = in-repo vault/]: " VP || true
  if [ -n "${VP:-}" ]; then set_vault_path "$VP"; fi
fi
grep -q '^NAOTA_HOST=' .env || echo "NAOTA_HOST=127.0.0.1" >> .env

# --- 7b. The admin account, set while the installer is still running ---
# A server with no admin yet would hand the first visitor the owner's seat: Bash with full
# rights, plus the shop, ads and mail the owner connects later. The person running this script
# is already on the machine, so the account is created here and written to .env, and the
# server boots with it in place (config.py reads NAOTA_ADMIN_USER / NAOTA_ADMIN_PASSWORD).
# A generated password is 20 random letters and digits: nothing that Docker Compose's .env
# parser could trip on.
_gen_pw() {
  python3 -c 'import secrets, string; pool = string.ascii_letters + string.digits; print("".join(secrets.choice(pool) for _ in range(20)))'
}

# _env_set KEY VALUE stores one entry in .env.
# This is done in Python, not sed: a typed password can hold | & \ " ' and each of those
# breaks a sed expression. The value is passed as an argument, so the shell never reads it,
# and it is written in double quotes with \ and " escaped, which python-dotenv reads back
# unchanged. The first uncommented KEY line is replaced, later uncommented ones are removed,
# commented lines stay as they are, and with no KEY line the entry goes at the end.
_env_set() {
  python3 - "$1" "$2" <<'PY'
import sys
from pathlib import Path

key, value = sys.argv[1], sys.argv[2]
escaped = value.replace('\\', '\\\\').replace('"', '\\"')
wanted = '%s="%s"' % (key, escaped)
env_file = Path('.env')
before = env_file.read_text(encoding='utf-8').splitlines() if env_file.exists() else []

after = []
written = False
for row in before:
    commented = row.lstrip().startswith('#')
    if commented or row.split('=', 1)[0].strip() != key:
        after.append(row)
    elif not written:
        after.append(wanted)
        written = True
if not written:
    after.append(wanted)
env_file.write_text('\n'.join(after) + '\n', encoding='utf-8')
PY
}

# _env_has KEY succeeds when .env gives KEY a non-empty value on a line that is not a comment.
_env_has() { grep -qE "^[[:space:]]*$1=[\"']?[^\"'[:space:]]" .env 2>/dev/null; }

# Asks for a username and a password. Pressing Enter at the password leaves ADMIN_PW empty,
# and the caller then generates one.
ask_admin() {
  local typed again
  echo ""
  log "Naota admin account (required: the AI brain runs with full rights on this machine):"
  read -rp "  Username [admin]: " typed || true
  ADMIN_USER="${typed:-admin}"
  while true; do
    typed=""
    again=""
    read -rsp "  Password (Enter = generate a strong one): " typed || true
    echo ""
    [ -n "$typed" ] || return 0
    # The server's /auth/setup wants 8 characters too; better to hear it now than at sign-in.
    if [ "${#typed}" -lt 8 ]; then warn "  At least 8 characters."; continue; fi
    read -rsp "  Repeat it: " again || true
    echo ""
    [ "$typed" = "$again" ] && { ADMIN_PW="$typed"; return 0; }
    warn "  The two entries do not match, try again."
  done
}

# Creates the account: asks when there is a keyboard, generates the password otherwise (curl |
# bash, CI, another script calling this one). An empty password is never saved, since the
# owner would then have no way to sign in.
save_admin() {
  ADMIN_USER="admin"
  ADMIN_PW=""
  if [ -t 0 ]; then ask_admin; fi
  if [ -z "$ADMIN_PW" ]; then ADMIN_PW="$(_gen_pw)"; ADMIN_PW_SINH="$ADMIN_PW"; fi
  _env_set NAOTA_ADMIN_USER "$ADMIN_USER"
  _env_set NAOTA_ADMIN_PASSWORD "$ADMIN_PW"
  chmod 600 .env
  ok "Admin account saved in .env"
}

ADMIN_PW_SINH=""   # set only for a generated password, which is printed once at the very end
if _env_has NAOTA_ADMIN_PASSWORD; then ok "Admin account already set in .env - keeping it"; else save_admin; fi

# --- 7c. Two-factor sign-in: only the wish is written here, the setup is in the browser ---
# Turning it on means scanning a QR code, and terminals draw QR codes badly (fonts, cell
# shapes, light or dark themes). The browser opens a minute later anyway, so the Account page
# shows the code. NAOTA_SETUP_2FA=1 only brings that screen up; it guards nothing by itself.
# Two-factor starts to apply once the owner has scanned and typed one correct code, never
# earlier, because an untested second factor could lock the owner out of the server.
if [ -t 0 ] && ! _env_has NAOTA_SETUP_2FA; then
  read -rp "  Turn on two-factor sign-in (Google Authenticator)? [y/N]: " TFA || true
  case "${TFA:-}" in
    [yY]*) _env_set NAOTA_SETUP_2FA 1
           ok "Noted - the first time you open the dashboard, the Account page will show the QR code to scan" ;;
    *)     log "Skipped - you can turn it on any time under Dashboard → Account" ;;
  esac
fi

# --- 7d. Does Codex's own sandbox start on this machine? ---
# For suggest and auto jobs Codex runs file commands inside bubblewrap, and bubblewrap needs
# unprivileged user namespaces. Ubuntu 24.04 (AppArmor) and plenty of locked-down VPS kernels
# say no, after which every ChatGPT background job fails to read files (`bwrap: ...`) and the
# owner only finds out from a line at the bottom of a report. One trial run settles it: if the
# sandbox will not start, .env gets NAOTA_CODEX_SANDBOX=off (the Docker image's setting) and
# the cost is spelled out. A value the owner already set wins, and any other error leaves .env
# untouched.
codex_sandbox_probe() {
  local said
  [ "$(uname -s)" = "Linux" ] || return 0
  grep -qE '^[[:space:]]*NAOTA_CODEX_SANDBOX[[:space:]]*=' .env 2>/dev/null && return 0
  command -v codex >/dev/null 2>&1 && command -v timeout >/dev/null 2>&1 || return 0
  said="$(timeout 60 codex sandbox -- true 2>&1)" && { ok "Codex sandbox works on this machine"; return 0; }
  [[ "$said" == *bwrap:* || "$said" == *"Failed to make / slave"* ]] || return 0
  printf '\n%s\n%s\n' \
    "# Set by install.sh: Codex (ChatGPT) cannot start its own sandbox on this machine (bubblewrap is blocked)." \
    "NAOTA_CODEX_SANDBOX=off" >> .env
  warn "Codex (ChatGPT) cannot start its own sandbox here (the system blocks user namespaces, common on Ubuntu 24.04)."
  warn "Wrote NAOTA_CODEX_SANDBOX=off to .env so ChatGPT background jobs can read and write files, as in Docker."
  warn "Trade-off: a ChatGPT job at the read-only level is no longer stopped from writing files. Money, orders,"
  warn "posting and messaging stay guarded by the MCP Hub. To keep the sandbox instead, see docs/16-cau-hinh-env.md."
}
codex_sandbox_probe

# --- 8. Claude needs one sign-in, done by the owner ---
claude auth status >/dev/null 2>&1 || {
  warn "Claude CLI is not logged in. Run this ONCE (opens a browser-login URL):"
  echo "      claude auth login --claudeai"
}

# ---------------------------------------------------------------------------- step 9
# Keep the server running.
#   macOS: a LaunchAgent (bin/naota-autostart.sh) that starts Naota at login, opens the
#          dashboard then, and opens it once right now. NAOTA_NO_AUTOSTART=1 skips it and uses
#          nohup without opening anything. A named copy (NAOTA_NAME) uses nohup as well: the
#          LaunchAgent label com.naota.os is shared, so two copies would overwrite each other.
#   Linux: a systemd unit named after this copy.
#   Anything else: nohup.
PY="$APP_DIR/.venv/bin/python"

start_launchagent() {
  log "Installing login auto-start (LaunchAgent, port $PORT)..."
  NAOTA_PORT="$PORT" bash "$APP_DIR/bin/naota-autostart.sh" install
  ok "Starts at login and opens the dashboard. Turn off: ./bin/naota-autostart.sh uninstall"
}

start_systemd() {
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
StandardOutput=journal
StandardError=journal
KillSignal=SIGTERM
Restart=always
RestartSec=5
ExecStart=$PY -m uvicorn main:app --host 127.0.0.1 --port $PORT

[Install]
WantedBy=multi-user.target
UNIT
  $SUDO systemctl daemon-reload
  # The unit file is loaded; start it now and on every boot from here on.
  $SUDO systemctl enable --now "$SVC.service"
  ok "Service installed. Logs: journalctl -u $SVC -f"
}

start_nohup() {
  local out="$APP_DIR/server/naota.log"
  warn "systemd not available - starting under nohup..."
  # The whole cd-and-start list goes to the background inside a subshell, so this script
  # neither waits for the server nor changes its own folder.
  ( cd "$APP_DIR/server" && NAOTA_STATE_DIR="$APP_DIR/server" NAOTA_PORT="$PORT" \
      nohup "$PY" -m uvicorn main:app --host 127.0.0.1 --port "$PORT" > "$out" 2>&1 & )
  ok "Started. Logs: $out"
}

if [ "$(uname -s)" = "Darwin" ] && [ "${NAOTA_NO_AUTOSTART:-0}" != "1" ] && [ -z "${NAOTA_NAME:-}" ] && [ -f "$APP_DIR/bin/naota-autostart.sh" ]; then start_launchagent
elif command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then start_systemd
else start_nohup
fi

echo ""
ok "NAOTA is up at: http://127.0.0.1:$PORT"
log "Remote access (SSH tunnel): ssh -L $PORT:localhost:$PORT $(whoami)@<vps-ip>"

# A generated password appears here and nowhere else: not in a service log, not on a later run
# (.env, mode 600, keeps it). Printing it after the start-up lines leaves it at the bottom of
# the screen, where the owner is looking.
if [ -n "${ADMIN_PW_SINH:-}" ]; then
  bar="=================================================================="
  printf '\n%s\n' "$bar"
  printf '  %s\n' "ADMIN ACCOUNT (saved in .env, shown only ONCE):"
  # One format, two pairs: prints the Username line, then the Password line.
  printf '      %s  %s\n' 'Username:' "${ADMIN_USER:-admin}" 'Password:' "$ADMIN_PW_SINH"
  printf '  %s\n' "Copy it somewhere safe now. You can change it later under Dashboard → Account."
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
