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
#     Claude Code has its own switch, NAOTA_AUTO_INSTALL_CLAUDE.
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

# Claude Code (`claude`) is installed here too.
#
# It is Anthropic's proprietary software ("All rights reserved", used under Anthropic's Commercial
# Terms), and those terms grant no right to pass it on. A public GHCR image that carried it would be
# redistribution, so the image ships without it and each container fetches it from Anthropic's own
# npm package, the same source install.sh and install.ps1 use on a plain machine. When npm's host is
# out of reach it takes the same version from downloads.claude.ai, where Anthropic's own installer
# (https://claude.ai/install.sh) gets it, and checks it against the checksum published there.
#
# A server that may only reach a mirror or a proxy: NAOTA_NPM_REGISTRY names the npm mirror, and
# HTTPS_PROXY / NO_PROXY and npm's own npm_config_* variables are honoured as usual.
#
# Layout. Every version has a folder of its own and is never changed in place:
#   $claude_store/versions/<version>/   a complete npm prefix (on the /data volume)
#       .verified                       `claude --version` answered with exactly this version
#       .used                           touched on every start that uses it
#   $claude_home/current                link to the version THIS container runs. It is in the
#                                       container's own layer, so two containers on one volume can
#                                       run two versions. <it>/bin is on PATH, ahead of ~/.local/bin.
#
# Why not simply `npm install -g`: the package is a small shell, the 350 MB program is an optional
# dependency, and npm exits 0 when that part does not arrive. It also moves the old version away
# before it downloads the new one. So a slow or broken network used to take a working Claude away and
# still report success. Here the new version is downloaded beside the old one, has to answer
# `claude --version`, and only then the link moves, in one rename.
#
# Which version: NAOTA_CLAUDE_CLI_VERSION, filled by the release build (one Claude Code per Naota
# image). With "latest" (local builds) it looks for a new one once per Naota version.
#
# A Claude Code the owner installed (native installer, ~/.local/bin/claude) is never touched. It is
# simply behind ours on PATH, and it keeps the machine going until ours is ready.
#
# Skipped when NAOTA_CLAUDE_BIN names a working binary, when an image built on top of this one brings
# its own /usr/local/bin/claude, or with NAOTA_AUTO_INSTALL_CLAUDE=0. NAOTA_AUTO_INSTALL_CLIS=0 does
# NOT skip it: people set that to refuse agy and grok while Claude Code was still inside the image.
claude_home="$HOME/.naota-claude"
claude_current="$claude_home/current"
claude_store="$PERSIST_ROOT/.naota-claude"
claude_naota="$(cat /app/VERSION 2>/dev/null || echo dev)"

can_write() {   # <folder>: create it and prove a file can be written there
    mkdir -p "$1" 2>/dev/null && ( : > "$1/.write-test" ) 2>/dev/null && rm -f "$1/.write-test" 2>/dev/null
}

if ! can_write "$cli_state"; then
    # The volume refuses writes. Keep the notes inside the container, so the Models card can say so.
    cli_state="$HOME/.naota-cli-state"
    mkdir -p "$cli_state" 2>/dev/null
    export NAOTA_CLI_STATE_DIR="$cli_state"
    echo "[naota] $PERSIST_ROOT is not writable: Claude Code goes inside this container and is downloaded again for every new one" >&2
fi
if ! can_write "$claude_store/versions"; then
    claude_store="$claude_home/store"
    mkdir -p "$claude_store/versions" 2>/dev/null
fi

claude_log() {
    echo "[$(date -u +%FT%TZ)] claude: $*" >> "$cli_state/install.log" 2>/dev/null
}

# Why the last attempt failed, "<reason> <hosts>", for the Models card (server/cli_autoinstall.py).
# In a file because attempts run in a subshell.
claude_blame() {   # <reason> <hosts, comma separated>
    echo "$1 $2" > "$cli_state/.claude.why" 2>/dev/null
}

mark_claude() {   # <word>: "<word> <time> <start of this install> <reason or -> <hosts or ->"
    why="- -"
    case "$1" in
        ok | off) rm -f "$cli_state/.claude.why" 2>/dev/null ;;
        *) read -r why 2>/dev/null < "$cli_state/.claude.why" || why="- -" ;;
    esac
    echo "$1 $(date +%s) ${claude_began:-0} $why" > "$cli_state/.claude.$$" 2>/dev/null &&
        mv -f "$cli_state/.claude.$$" "$cli_state/claude" 2>/dev/null
}

# Runs `<binary> --version`; true when it answers with a version (the wanted one, if given). The
# placeholder npm leaves behind when the real program is missing does not pass this.
claude_runs() {   # <binary> [version] [seconds]
    [ -x "$1" ] || return 1
    claude_said="$(timeout -k 5 "${3:-60}" "$1" --version 2>/dev/null </dev/null)" || return $?
    claude_said="${claude_said%% *}"
    case "$claude_said" in
        [0-9]*.[0-9]*.[0-9]*) [ -z "${2:-}" ] || [ "$claude_said" = "$2" ] ;;
        *) return 1 ;;
    esac
}

# The same question for a version that was installed before, asked with patience: a small server that
# just started may need minutes for it. 0: it runs. 1: it answered every time, and wrongly: broken.
# 2: slow or killed at least once, which says nothing about the file.
claude_verdict() {   # <binary> <version>
    verdict=1
    for limit in ${NAOTA_CLAUDE_CHECK_LIMITS:-60 120 240}; do
        claude_runs "$1" "$2" "$limit" && return 0
        case $? in 124 | 13[0-9] | 14[0-9]) verdict=2 ;; esac
        sleep "${NAOTA_CLAUDE_CHECK_PAUSE:-5}"
    done
    return "$verdict"
}

claude_use() {   # <version folder>: point this container at it, atomically
    mkdir -p "$claude_home" 2>/dev/null
    ln -sfn "$1" "$claude_home/.next" 2>/dev/null && mv -Tf "$claude_home/.next" "$claude_current" 2>/dev/null
    touch "$1/.used" 2>/dev/null
}

claude_wanted() {   # the version this image asks for; empty when "latest" was not looked up yet
    pin="${NAOTA_CLAUDE_CLI_VERSION:-latest}"
    if [ "$pin" != "latest" ]; then
        echo "$pin"
        return
    fi
    read -r for_naota known 2>/dev/null < "$claude_store/latest" || return 0
    if [ "$for_naota" = "$claude_naota" ]; then echo "$known"; fi
}

claude_verified() {   # verified version folders, most recently used first
    ls -1td "$claude_store"/versions/*/.used 2>/dev/null | while IFS= read -r used; do
        if [ -e "${used%/.used}/.verified" ]; then echo "${used%/.used}"; fi
    done
}

# The version to start with, decided before the server runs: the wanted one, else the last good one.
claude_start_with() {
    wanted="$(claude_wanted)"
    if [ -n "$wanted" ] && [ -e "$claude_store/versions/$wanted/.verified" ]; then
        claude_use "$claude_store/versions/$wanted"
        return
    fi
    last_good="$(claude_verified | head -n 1)"
    if [ -n "$last_good" ]; then claude_use "$last_good"; fi
}

host_of() {   # <url>: its host, without a password somebody put in the address
    echo "$1" | sed -e 's|^[a-z]*://||' -e 's|/.*$||' -e 's|^.*@||'
}

# The one word that says what is wrong, read from what npm or curl printed.
claude_reason() {   # <file>
    if grep -qE 'ENOSPC|No space left' "$1"; then echo nospace
    elif grep -qE 'EACCES|EROFS|EPERM|Read-only file system|Permission denied' "$1"; then echo nowrite
    elif grep -qE 'SELF_SIGNED|UNABLE_TO_(VERIFY|GET)|CERT_|certificate' "$1"; then echo cert
    elif grep -qE 'E40[137]|HTTP (401|403|407)|error: 40[137]' "$1"; then echo refused
    elif grep -qE 'ENOTFOUND|EAI_AGAIN|ETIMEDOUT|ECONN|ENETUNREACH|EHOSTUNREACH|ERR_SOCKET|network|Could not resolve|Failed to connect|timed out|Connection|curl: \((5|6|7|28|35|52|56)\)' "$1"; then echo network
    else echo other
    fi
}

claude_from_npm() {   # <pin> <staging folder>: prints the version it got ready in <staging>/bin
    # npm writes its cache here, not in ~/.npm: it is thrown away once the version is proven, and
    # after a broken download the next attempt finds what already arrived.
    timeout 3600 npm install -g --prefix "$2" --cache "$claude_store/.npm-cache" --include=optional \
        --no-fund --no-audit "@anthropic-ai/claude-code@$1" >> "$attempt_log" 2>&1 || return 1
    package="$2/lib/node_modules/@anthropic-ai/claude-code"
    got="$1"
    if [ "$1" = "latest" ]; then
        got="$(node -p 'require(process.argv[1]).version' "$package/package.json" 2>/dev/null)"
        [ -n "$got" ] || return 1
    fi
    if ! claude_runs "$2/bin/claude" "$got"; then
        # npm may have been told not to run install scripts; this one puts the program in place.
        ( cd "$package" && timeout 300 node install.cjs ) >> "$attempt_log" 2>&1
        if ! claude_runs "$2/bin/claude" "$got"; then
            echo "the program did not arrive or does not run" >> "$attempt_log"
            return 1
        fi
    fi
    echo "$got"
}

claude_from_anthropic() {   # <pin> <staging folder>: same contract, from downloads.claude.ai
    base="${NAOTA_CLAUDE_RELEASES:-https://downloads.claude.ai/claude-code-releases}"
    fetch="curl -fsS --connect-timeout 20 --retry 2"
    got="$1"
    if [ "$1" = "latest" ]; then got="$($fetch --max-time 60 "$base/latest" 2>> "$attempt_log")" || return 1; fi
    case "$got" in [0-9]*.[0-9]*.[0-9]*) ;; *) return 1 ;; esac
    case "$(uname -m)" in aarch64 | arm64) platform=linux-arm64 ;; *) platform=linux-x64 ;; esac
    sum="$($fetch --max-time 60 "$base/$got/manifest.json" 2>> "$attempt_log" |
        node -e 'const m = JSON.parse(require("fs").readFileSync(0)); console.log(m.platforms[process.argv[1]].checksum)' "$platform" 2>/dev/null)"
    [ "${#sum}" = 64 ] || return 1
    mkdir -p "$2/bin" &&
        $fetch --max-time 3600 -o "$2/bin/claude" "$base/$got/$platform/claude" 2>> "$attempt_log" || return 1
    if ! echo "$sum  $2/bin/claude" | sha256sum -c - >> "$attempt_log" 2>&1; then return 1; fi
    chmod 755 "$2/bin/claude"
    claude_runs "$2/bin/claude" "$got" || return 1
    echo "$got"
}

claude_attempt() {   # download, prove, then switch. False: nothing changed for the running Claude.
    pin="${NAOTA_CLAUDE_CLI_VERSION:-latest}"
    staging="$claude_store/.staging"
    attempt_log="$cli_state/.claude.attempt"
    ready=""
    npm_reason=nospace
    npm_host=""
    rm -rf "$staging" "$claude_store/.npm-cache" "$claude_store"/.old.* 2>/dev/null
    if ! claude_room "$claude_need_npm" && [ -e "$claude_current/.verified" ]; then
        claude_clean 0  # earlier versions give way first; the one in use never does
    fi
    for source in npm anthropic; do
        need="$claude_need_npm"
        if [ "$source" = anthropic ]; then need="$claude_need_file"; fi
        if ! claude_room "$need"; then
            claude_log "$source needs $need MB, $free MB free: not downloaded"
            if [ "$source" = npm ]; then continue; fi
            if [ "$npm_reason" = nospace ]; then
                claude_blame nospace "$claude_need_npm,$free"
                return 1
            fi
            break
        fi
        rm -rf "$staging" 2>/dev/null
        : > "$attempt_log" 2>/dev/null
        mkdir -p "$staging" 2>> "$attempt_log" || { claude_blame "$(claude_reason "$attempt_log")" -; return 1; }
        claude_log "$pin from $source"
        ready="$("claude_from_$source" "$pin" "$staging")"
        cat "$attempt_log" >> "$cli_state/install.log" 2>/dev/null
        if [ -n "$ready" ]; then break; fi
        reason="$(claude_reason "$attempt_log")"
        rm -rf "$staging" "$claude_store/.npm-cache" 2>/dev/null
        if [ "$reason" = nospace ]; then
            # It fitted by the numbers and did not: ask for more next time instead of filling the disk
            # again every hour (install_claude waits longer after this).
            touch "$cli_state/.claude.filled" 2>/dev/null
            claude_blame nospace "$claude_need_npm,$(claude_free_mb)"
            return 1
        fi
        if [ "$source" = npm ] || [ "$npm_reason" = nospace ]; then npm_reason="$reason"; fi
        if [ "$source" = npm ]; then npm_host="$(host_of "$(npm config get registry 2>/dev/null)")"; fi
        if [ "$reason" = nowrite ]; then break; fi
    done
    if [ -z "$ready" ]; then
        claude_log "no source worked ($npm_reason)"
        hosts="${npm_host:-}"  # empty when npm was skipped for lack of room
        if [ "$source" = anthropic ]; then
            hosts="${hosts:+$hosts,}$(host_of "${NAOTA_CLAUDE_RELEASES:-https://downloads.claude.ai}")"
        fi
        claude_blame "$npm_reason" "${hosts:--}"
        return 1
    fi
    version_dir="$claude_store/versions/$ready"
    touch "$staging/.used" "$staging/.verified" || return 1
    if [ -e "$version_dir" ]; then mv "$version_dir" "$claude_store/.old.$$" || return 1; fi
    mv "$staging" "$version_dir" || return 1
    if [ "$pin" = "latest" ]; then echo "$claude_naota $ready" > "$claude_store/latest"; fi
    claude_use "$version_dir"
    claude_log "$ready ready"
}

# Keeps the version in use and one before it. A version another container still runs is locked by
# that container's claude_hold and stays. Runs only while the version in use is known to work.
claude_clean() {   # [how many earlier versions to keep]
    rm -rf "$claude_store/.npm-cache" "$claude_store/.staging" "$claude_store"/.old.* 2>/dev/null
    in_use="$(readlink "$claude_current" 2>/dev/null)"
    spare="${1:-1}"
    for dir in "$claude_store"/versions/*/; do
        dir="${dir%/}"
        # Without its mark a folder is a version that proved broken.
        if [ -d "$dir" ] && [ ! -e "$dir/.verified" ] && [ "$dir" != "$in_use" ]; then rm -rf "$dir" 2>/dev/null; fi
    done
    claude_verified | while IFS= read -r dir; do
        if [ "$dir" = "$in_use" ]; then continue; fi
        if [ "$spare" -gt 0 ]; then spare=$((spare - 1)); continue; fi
        if ( flock -n 7 ) 7< "$dir/.verified"; then rm -rf "$dir" 2>/dev/null; fi
    done
}

# Free space, asked before anything is downloaded: a full /data stops Naota from saving its own data.
# npm needs the compressed package, the unpacked one and room to spare; the direct download is a
# single file. Megabytes.
claude_need_npm="${NAOTA_CLAUDE_NEED_NPM_MB:-800}"
claude_need_file="${NAOTA_CLAUDE_NEED_FILE_MB:-450}"
claude_free_mb() {   # empty when nobody can tell
    left="$(df -Pm "$claude_store" 2>/dev/null | awk 'NR == 2 { print $4 }')"
    case "$left" in
        '' | *[!0-9]*) return ;;
        0)
            # Some network drives always report 0. A disk that takes 8 MB is not full.
            probe="$claude_store/.room"
            if dd if=/dev/zero of="$probe" bs=1048576 count=8 2>/dev/null && sync "$probe" 2>/dev/null; then left=""; fi
            rm -f "$probe" 2>/dev/null
            ;;
    esac
    echo "$left"
}
claude_room() {   # <MB>: true when that much is free, or when df cannot tell
    free="$(claude_free_mb)"
    [ -z "$free" ] || [ "$free" -ge "$1" ]
}

# One at a time per volume. flock lives in the kernel, so a killed container never leaves it locked.
# On a file system without locks (exit code other than 1) the work goes on unlocked.
claude_locked() {   # <function>
    (
        flock -w 3600 9
        if [ $? = 1 ]; then exit 1; fi
        "$1"
    ) 9> "$claude_store/.lock"
}

claude_settle() {   # with the lock held: the wanted version is there and really runs, or get it
    wanted="$(claude_wanted)"
    keep=""
    unsure=""
    # What is already on the disk comes first, marked or not: no network, no download.
    for dir in ${wanted:+"$claude_store/versions/$wanted"} "$claude_store"/versions/*/; do
        dir="${dir%/}"
        [ -d "$dir" ] || continue
        [ "$dir" != "$keep" ] || continue
        # Behind the wanted version only the newest working one matters.
        if [ -n "$keep" ] && [ "$(ls -1td "$dir/.used" "$keep/.used" 2>/dev/null | head -n 1)" = "$keep/.used" ]; then continue; fi
        claude_verdict "$dir/bin/claude" "${dir##*/}"
        case $? in
            0)
                touch "$dir/.verified" 2>/dev/null
                if [ "${dir##*/}" = "$wanted" ]; then
                    claude_use "$dir"
                    claude_clean
                    return 0
                fi
                keep="$dir"
                ;;
            1)
                claude_log "${dir##*/} is broken"
                rm -f "$dir/.verified" 2>/dev/null
                ;;
            *)
                # Slow or killed: the server was busy. It keeps its mark and stays in use.
                claude_log "${dir##*/} did not answer in time, asked again later"
                if [ "${dir##*/}" = "$wanted" ]; then
                    claude_use "$dir"
                    return 1
                fi
                unsure="$dir"
                ;;
        esac
    done
    # Meanwhile run the best one there is. With only broken ones, drop the link: a Claude that is
    # missing is handled everywhere, one that breaks on every message is not.
    keep="${keep:-$unsure}"
    if [ -n "$keep" ]; then
        claude_use "$keep"
    else
        rm -f "$claude_current" 2>/dev/null
    fi
    if claude_attempt; then
        claude_clean
        return 0
    fi
    rm -rf "$claude_store/.staging" "$claude_store/.npm-cache" 2>/dev/null  # give the space back now
    return 1
}

claude_beat() {   # <pid>: keeps "installing" fresh for as long as the install itself is alive
    while sleep 30 && kill -0 "$1" 2>/dev/null; do mark_claude installing; done
}

# Holds a shared lock on the version in use until the server ends, so another container on the same
# volume does not clean it away.
claude_hold() {
    [ -e "$claude_current/.verified" ] || return 0
    flock -s 8
    while kill -0 $$ 2>/dev/null; do sleep 10 8<&-; done
} 8< "$claude_current/.verified"

install_claude() {
    claude_pid="$(exec sh -c 'echo $PPID')"
    claude_beat "$claude_pid" &
    beat=$!
    result=1
    rm -f "$cli_state/.claude.filled" 2>/dev/null
    for pause in 0 ${NAOTA_CLAUDE_RETRY_DELAYS-20 60 180 600}; do
        sleep "$pause"
        if claude_locked claude_settle; then
            result=0
            break
        fi
        mark_claude installing  # at once with the reason, not at the next beat
        if [ -e "$cli_state/.claude.filled" ]; then break; fi
    done
    kill "$beat" 2>/dev/null
    wait "$beat" 2>/dev/null
    if [ "$result" = 0 ]; then
        mark_claude ok
        claude_hold 2>/dev/null
        return
    fi
    if claude_runs "$claude_current/bin/claude"; then
        claude_log "upgrade failed, still on $claude_said"
        mark_claude kept
        claude_hold 2>/dev/null &
    else
        mark_claude failed
    fi
    # The network may come back while the server stays up for weeks: keep trying, quietly.
    # A download that filled the disk is repeated after twice the time, up to a day.
    every="${NAOTA_CLAUDE_RETRY_EVERY:-3600}"
    pause="$every"
    while sleep "$pause" && kill -0 $$ 2>/dev/null; do
        rm -f "$cli_state/.claude.filled" 2>/dev/null
        if claude_locked claude_settle; then
            mark_claude ok
            claude_hold 2>/dev/null
            return
        fi
        if claude_runs "$claude_current/bin/claude"; then mark_claude kept; else mark_claude failed; fi
        if [ -e "$cli_state/.claude.filled" ]; then
            pause=$((pause * 2))
            if [ "$pause" -gt 86400 ]; then pause=86400; fi
        else
            pause="$every"
        fi
    done
}

case ":$PATH:" in
    *":$claude_current/bin:"*) ;;
    *) export PATH="$claude_current/bin:$PATH" ;;
esac
claude_began="$(date +%s)"
rm -f "$cli_state/.claude.why" 2>/dev/null
if [ -n "${NAOTA_NPM_REGISTRY:-}" ]; then
    export npm_config_registry="$NAOTA_NPM_REGISTRY"  # for the MCP sources npx fetches as well
fi
claude_start_with
claude_job=install_claude
if [ -n "${NAOTA_CLAUDE_BIN:-}" ] && claude_runs "$NAOTA_CLAUDE_BIN"; then
    claude_job=""
    mark_claude ok
elif claude_runs /usr/local/bin/claude; then
    claude_job=""
    mark_claude ok
elif [ "${NAOTA_AUTO_INSTALL_CLAUDE:-1}" = "0" ]; then
    claude_job=""
    mark_claude off
else
    mark_claude installing
fi

# Two nested subshells on purpose. The outer one exits at once, so the inner one is orphaned and
# adopted by tini (PID 1), which reaps it when it ends. With a single level it would become a child
# of uvicorn after `exec`, and Python does not reap children it did not start: a zombie is left.
# Claude Code runs in its own background job, beside agy and grok rather than before them: it is the
# default brain and the biggest download, and the other two should not wait behind it.
if [ -n "$claude_job" ]; then
    ( ( "$claude_job" ) </dev/null >/dev/null 2>&1 & )
fi
if [ "${NAOTA_AUTO_INSTALL_CLIS:-1}" != "0" ] && mkdir -p "$cli_state" 2>/dev/null; then
    ( (
        install_cli agy "$HOME/.local/bin/agy" https://antigravity.google/cli/install.sh
        install_cli grok "$HOME/.grok/bin/grok" https://x.ai/cli/install.sh
    ) </dev/null >/dev/null 2>&1 & )
fi

# `docker compose run --rm naota claude auth login` on a fresh volume (DEPLOY.md): the command IS
# claude, so there is nothing to start until it is here. A server never waits.
if [ "${1:-}" = "claude" ] && [ -n "$claude_job" ] && ! command -v claude >/dev/null 2>&1; then
    echo "[naota] Đang tải Claude Code từ nguồn chính thức, mất vài phút. / Downloading Claude Code from the official source, a few minutes." >&2
    while ! command -v claude >/dev/null 2>&1; do
        case "$(cut -d' ' -f1 "$cli_state/claude" 2>/dev/null)" in
            failed) break ;;
        esac
        sleep 1
    done
    if ! command -v claude >/dev/null 2>&1; then
        echo "[naota] Chưa tải được Claude Code, xem nhật ký / could not download Claude Code, see the log: $cli_state/install.log" >&2
        exit 1
    fi
fi

exec "$@"
