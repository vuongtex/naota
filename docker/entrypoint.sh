#!/bin/sh
# Container start script. Before the server command runs, it moves the HOME folders that outside
# CLIs write to onto the /data volume, then hands over to that command (uvicorn).
#
# The problem it solves: only /data, /brains, ~/.claude and ~/.codex live on volumes. The rest of
# HOME belongs to the container, and every image update makes a new container with an empty HOME.
# Anything a CLI keeps there (the binary the user installed, the sign-in, its settings) would be
# gone after each update, and the user would install and sign in again, every time.
#
# The fix: on every start, each folder in KEEP below becomes a link into $PERSIST_ROOT on the /data
# volume. /data already exists in every compose file, so a new image is all it takes. The first
# start with this script moves whatever is already in HOME onto the volume before linking, so a
# CLI installed in the running container is not lost.
#
# Nothing here may stop the server. Every step swallows its own error: if /data cannot be written,
# the links are skipped and the server still starts, only without keeping these folders.
set -u

PERSIST_ROOT="${NAOTA_HOME_PERSIST:-/data/home}"

# What each kept folder holds:
#   .local                ~/.local/bin, where `agy` and `grok` are installed.
#   .antigravity, .config the Antigravity CLI sign-in.
#   .gemini               `agy` MCP settings (~/.gemini/config/mcp_config.json, where Naota plugs in
#                         its hub) and the MCP OAuth tokens. Without it every update drops the MCP
#                         connections the user added, even though the Google sign-in survives.
#   .grok                 the Grok Build sign-in (~/.grok/auth.json) and its settings. It was missing
#                         once: the `grok` binary sat in ~/.local/bin and survived, the Models card
#                         still said the CLI was installed, and only the sign-in vanished after each
#                         update. Adding a name here is the whole fix; compose needs no change.
#   .google_workspace_mcp the Google Workspace MCP sign-in.
#   .npm, .cache          the packages `npx` and `uvx` fetch for MCP sources (~/.npm/_npx,
#                         ~/.cache/uv). Lost on each update, every source re-installed its packages
#                         at once while the server was starting; on a small VPS that filled the disk
#                         and the memory, pages froze, the health check failed and the container was
#                         taken down (owner report 2026-11-13). On the volume, a source starts after
#                         an update the way it starts after a plain restart.
# tests/python/test_docker_giu_home_va_cli.py reads the `for d in` line below, so keep it on one line.
for d in .local .antigravity .config .gemini .grok .google_workspace_mcp .npm .cache; do
    home_dir="$HOME/$d"
    kept_dir="$PERSIST_ROOT/$d"
    # A link means an earlier start already did the work.
    if [ -L "$home_dir" ]; then
        continue
    fi
    mkdir -p "$kept_dir" 2>/dev/null || continue
    if [ -d "$home_dir" ]; then
        # Move what this container already has, but never overwrite the volume copy: that one is
        # the copy that has lived through updates.
        cp -an "$home_dir/." "$kept_dir/" 2>/dev/null || true
        rm -rf "$home_dir" 2>/dev/null || continue
    fi
    ln -sfn "$kept_dir" "$home_dir" 2>/dev/null || true
done

# Packages under ~/.npm/_npx can contain code built for one Node major version. When the image
# brings a different major, remove them so npx installs them afresh instead of failing to load
# them. The download cache beside them is kept, so the reinstall needs little or no network.
node_major="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || true)"
node_mark="$PERSIST_ROOT/.npm/.naota-node-major"
if [ -n "$node_major" ] && [ -d "$PERSIST_ROOT/.npm" ]; then
    last_major=""
    [ -f "$node_mark" ] && last_major="$(cat "$node_mark" 2>/dev/null)"
    if [ -f "$node_mark" ] && [ "$last_major" != "$node_major" ]; then
        rm -rf "$PERSIST_ROOT/.npm/_npx" 2>/dev/null || true
    fi
    echo "$node_major" > "$node_mark" 2>/dev/null || true
fi

# ~/.claude.json holds Claude Code's global settings (user-level MCP servers, onboarding state,
# saved choices). It is a FILE beside the ~/.claude volume, not inside it, so it used to vanish on
# every rebuild. It is linked to a copy on the volume. Claude Code writes through the link; if it
# ever replaces the link with a real file, the next start moves that file to the volume and links
# again, so at most the changes made between two starts are at stake.
claude_cfg="$HOME/.claude.json"
kept_cfg="$PERSIST_ROOT/.claude.json"
if [ ! -L "$claude_cfg" ] && mkdir -p "$PERSIST_ROOT" 2>/dev/null; then
    if [ -f "$claude_cfg" ]; then
        # The volume copy wins. It is only overwritten when the file in HOME is newer, which means
        # Claude Code has just written a real file in place of the link in this container.
        if [ ! -f "$kept_cfg" ] || [ "$claude_cfg" -nt "$kept_cfg" ]; then
            cp -p "$claude_cfg" "$kept_cfg" 2>/dev/null || true
        fi
        if [ -f "$kept_cfg" ]; then
            rm -f "$claude_cfg" 2>/dev/null
        fi
    fi
    # A brand-new machine: put an empty but valid config on the volume so the link works at once.
    if [ ! -e "$claude_cfg" ] && [ ! -f "$kept_cfg" ]; then
        printf '{}\n' > "$kept_cfg" 2>/dev/null || true
    fi
    if [ ! -e "$claude_cfg" ] && [ -f "$kept_cfg" ]; then
        ln -sfn "$kept_cfg" "$claude_cfg" 2>/dev/null || cp -p "$kept_cfg" "$claude_cfg" 2>/dev/null || true
    fi
fi

# Antigravity CLI (`agy`) and Grok Build (`grok`) are installed here when missing.
#
# Unlike claude and codex they are not on npm: Google and xAI publish them through their own
# install scripts, and baking their binaries into a public GHCR image would mean redistributing
# their software. So the image ships without them and the container fetches them at run time,
# the same way install.sh and install.ps1 do on a plain machine. Before this, Docker users saw
# "CLI not installed" on the Models page with a command to type, and a Hostinger user has almost
# nowhere to type it.
#
#   - It runs in the background: the server starts at once, without waiting for two downloads.
#     The Models card reads the state files (server/cli_autoinstall.py) and says "installing".
#   - It runs once: agy goes to ~/.local/bin and grok to ~/.grok/bin, both linked onto /data by the
#     loop above, so they survive every update. A later start finds them and does nothing.
#   - A failure is only written down (blocked network, a moved URL...) so the card can tell the
#     truth; the next start tries again. It never holds the server back.
#   - NAOTA_AUTO_INSTALL_CLIS=0 turns it off (no Internet, or the owner does not want these CLIs).
cli_state="$PERSIST_ROOT/.cli-auto-install"

has_cli() {   # <binary> <default install path>
    command -v "$1" >/dev/null 2>&1 || [ -x "$2" ] || [ -x "$HOME/.local/bin/$1" ]
}

mark_cli() {   # <binary> <word>: one line "<word> <unix time>" that the Models card reads
    echo "$2 $(date +%s)" > "$cli_state/$1" 2>/dev/null
}

install_cli() {   # <binary> <default install path> <install script URL>
    if has_cli "$1" "$2"; then
        mark_cli "$1" ok
        return 0
    fi
    mark_cli "$1" installing
    echo "[$(date -u +%FT%TZ)] cài $1 từ $3" >> "$cli_state/install.log" 2>/dev/null
    if curl -fsSL --max-time 300 "$3" | bash >> "$cli_state/install.log" 2>&1 && has_cli "$1" "$2"; then
        mark_cli "$1" ok
    else
        mark_cli "$1" failed
    fi
}

# Two nested subshells on purpose. The outer one exits at once, so the inner one is orphaned and
# adopted by tini (PID 1), which reaps it when it ends. With a single level it would become a child
# of uvicorn after `exec`, and Python does not reap children it did not start: a zombie is left.
if [ "${NAOTA_AUTO_INSTALL_CLIS:-1}" != "0" ] && mkdir -p "$cli_state" 2>/dev/null; then
    ( (
        install_cli agy "$HOME/.local/bin/agy" https://antigravity.google/cli/install.sh
        install_cli grok "$HOME/.grok/bin/grok" https://x.ai/cli/install.sh
    ) </dev/null >/dev/null 2>&1 & )
fi

exec "$@"
