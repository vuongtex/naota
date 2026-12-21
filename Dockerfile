# syntax=docker/dockerfile:1
# ============================================================================
# NAOTA container image
#
# The app is FastAPI under uvicorn; the default brain is the Claude Code CLI, installed with
# npm. The code in the image never changes at run time. Everything that does change sits on
# volumes: /data, /brains and the CLI sign-in folders under the home directory.
# Node is copied from the official Node image, because Debian's own package trails the LTS.
# tini is PID 1 so that stop signals reach uvicorn and the CLI children get reaped.
# ============================================================================

# ---------- Stage 1: where Node 22 LTS comes from ----------
# An exact, patched tag on purpose. A loose `node:22` can be served from the GitHub build cache
# long after a security release. 22.23.4 is the Node.js security release of 2026-10-21
# (CVE-2026-111497, Brotli remote code execution, plus nine others).
# Change it together with PATCHED in server/node_security.py; a test compares the two.
FROM node:22.23.4-bookworm-slim AS node_source

# ---------- Stage 2: the image that runs ----------
FROM python:3.12-slim

# Standard OCI labels. Hostinger's Docker Manager and the registry read them to fill the
# Guide column (documentation, quick start, source), so they point at the docs on GitHub.
LABEL org.opencontainers.image.title="NAOTA" \
      org.opencontainers.image.description="AI operating layer: chat + voice + second brain + tự động hoá, xây trên CLI của nhà cung cấp AI (Claude Code, ChatGPT/Codex)." \
      org.opencontainers.image.url="https://github.com/vuongtex/naota" \
      org.opencontainers.image.source="https://github.com/vuongtex/naota" \
      org.opencontainers.image.documentation="https://github.com/vuongtex/naota/blob/main/docs/README.md" \
      org.opencontainers.image.licenses="LicenseRef-Proprietary" \
      com.hostinger.documentation="https://github.com/vuongtex/naota/blob/main/docs/README.md" \
      com.hostinger.quickstart="https://github.com/vuongtex/naota/blob/main/QUICKSTART.md"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Packages from Debian:
#   ca-certificates  TLS for every outgoing call
#   curl, git        used by the CLIs and their tools
#   ripgrep          the fast search behind Claude's Grep tool
#   ffmpeg           turns edge-tts output into mp3
#   tini             PID 1, reaps the node processes the CLIs start
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git ripgrep ffmpeg tini \
    && rm -rf /var/lib/apt/lists/*

# Node from stage 1. In that image npm and npx are symlinks, so they are linked again here.
COPY --from=node_source /usr/local/bin/node /usr/local/bin/node
COPY --from=node_source /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# System libraries that Chromium needs, for the Playwright checks of web pages.
#
# They have to be in the image. The container runs as the plain user `naota` on read-only code,
# so nothing inside it can run `apt-get` later, not even a button in the app.
#
# The browser itself is not in the image: it is large and most people never use it. The Tools
# page has a button that downloads it into `<state>/browsers`, which lives on the mounted volume
# and so survives every update. When nothing is there on first start, the server downloads it
# on its own (server/optional_tools.py), and NAOTA_BROWSER_DEPS tells it whether these libraries
# are present, because without them the browser cannot start.
#
# One layer of its own, so `docker history` shows what it costs and
# `--build-arg WITH_BROWSER_DEPS=0` can leave it out of a minimal image.
ARG WITH_BROWSER_DEPS=1
ENV NAOTA_BROWSER_DEPS=${WITH_BROWSER_DEPS}
RUN if [ "$WITH_BROWSER_DEPS" = "1" ]; then \
        npx -y playwright@latest install-deps chromium \
        && rm -rf /var/lib/apt/lists/* /root/.npm; \
    fi

# Claude Code, the default brain, installed globally. The version is a build-arg.
ARG CLAUDE_CLI_VERSION=latest
RUN npm install -g "@anthropic-ai/claude-code@${CLAUDE_CLI_VERSION}" \
    && npm cache clean --force \
    && claude --version

# Codex CLI, the brain for a ChatGPT plan. People sign in once on the Models page and the token
# is kept on the .codex volume.
#
# A failed install fails the build. It used to be swallowed with `|| echo`, and an image really
# went out without codex: the ChatGPT sign-in turned green (Naota runs that OAuth itself and
# needs no binary) and the first chat then broke with no hint why. A red build is better.
# The release workflow passes the real latest version, so a new Codex changes this layer's
# cache key even when the Dockerfile is untouched.
ARG CODEX_CLI_VERSION=0.153.4
RUN npm install -g @openai/codex@${CODEX_CLI_VERSION} && npm cache clean --force && codex --version

# What is deliberately not installed here:
# - Gemini CLI. Google stopped serving it to every personal account on 2026-06-18 (free, AI Pro
#   and Ultra all get UNSUPPORTED_CLIENT), so it would only make the image bigger and show a
#   card that looks ready but cannot work. That engine is gone from the code.
# - Antigravity CLI (`agy`, the Google route on a personal plan) and Grok Build (`grok`, the
#   xAI route on SuperGrok or X Premium+). Both come from the vendor's own install script, and
#   shipping their binaries in a public image would mean redistributing their software.
#   docker/entrypoint.sh installs them when the container starts, into folders linked onto the
#   /data volume, so it happens once. NAOTA_AUTO_INSTALL_CLIS=0 turns that off.

WORKDIR /app

# Requirements first, so a code change does not rerun pip.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# The app.
COPY . .

# COPY keeps the modes the files had in the build context. A machine that clones with umask
# 077 hands over files only root can read (`-rw-------`, `drwx------`); after `USER naota`
# (uid 10001) tini then cannot run entrypoint.sh and the container restarts forever.
# `a+rX` adds read everywhere and execute only on folders and files that already had it. It
# adds no write, so the code stays owned by root and read-only for naota. It comes before
# compileall so the bytecode written next is readable as well.
RUN chmod -R a+rX /app && chmod 755 /app/docker/entrypoint.sh

# Compile server/ to bytecode once, here. With PYTHONDONTWRITEBYTECODE=1 and a read-only /app
# the running server can never save a .pyc, so before this step every start compiled all of
# server/ again (534 modules, a 36,000-line main.py). On a 2 vCPU machine `import main` took
# 20.4 s from source and 7.2 s from bytecode: about 13 s less of "dashboard unreachable" on each
# restart and update. compileall writes the files no matter what PYTHONDONTWRITEBYTECODE says
# (that switch only affects imports). A syntax error fails the build here, and
# tests/python/test_image_bytecode.py fails if this step disappears.
RUN python -m compileall -q server

# The unprivileged user that runs the app. The code stays root-owned and read-only.
RUN useradd -u 10001 -m -d /home/naota naota \
    && mkdir -p /data/state /data/vault /brains /home/naota/.claude /home/naota/.codex \
    && chown -R naota:naota /data /brains /home/naota

# State is written under /data. Every second brain lives under /brains, a mount of its own,
# so it can be backed up to git separately.
ENV NAOTA_HOST=0.0.0.0 \
    NAOTA_PORT=7777 \
    NAOTA_STATE_DIR=/data/state \
    BRAIN_PATH=/data/brain \
    BRAINS_DIR=/brains \
    OBSIDIAN_VAULT_PATH=/data/vault \
    CLAUDE_CWD=/app \
    HOME=/home/naota \
    PATH=/usr/local/bin:$PATH

# Codex's own sandbox is switched off inside the container, and the container is the fence.
#
# Codex (ChatGPT) runs each of its file commands inside bubblewrap. bubblewrap must create a
# user namespace and change how `/` propagates. Here the process is a plain user without
# CAP_SYS_ADMIN, and Ubuntu 24.04 also blocks unprivileged user namespaces through AppArmor.
# So the sandbox is not stricter in a container, it does not start at all: every ChatGPT
# background job got `bwrap: Failed to make / slave: Permission denied` on each command and
# read no file (this happened for real).
#
# The cost, stated plainly: Codex has no per-call allowlist like Claude, so with this flag a
# `suggest` (read-only) loop on Codex is no longer stopped from writing files in the container.
# The guards on money, orders, posting and messaging are untouched, because they live in the
# MCP Hub and not in the sandbox. To get the sandbox back, set NAOTA_CODEX_SANDBOX=auto and
# give the container the rights bubblewrap needs (for example
# `security_opt: [apparmor:unconfined]`).
ENV NAOTA_CODEX_SANDBOX=off

# The release workflow fills in where the image is published (ghcr.io/vuongtex/naota). An
# image built anywhere else, say `docker build` on a PC then `docker save` and `docker load`
# onto a VPS, leaves it empty, and the Update page then says a pull cannot update it rather
# than telling the owner to Redeploy (one VPS sat on an old version that way). It comes last
# so that the stamp never invalidates the layers above.
ARG NAOTA_IMAGE_SOURCE=""
ENV NAOTA_IMAGE_SOURCE=${NAOTA_IMAGE_SOURCE}

USER naota

# Kept across updates: state (/data), brains (/brains), Claude sign-in, Codex (ChatGPT) sign-in.
VOLUME ["/data", "/brains", "/home/naota/.claude", "/home/naota/.codex"]

EXPOSE 7777

# Asks the public /health endpoint using only the standard library (curl is not needed).
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request,os,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+os.getenv('NAOTA_PORT','7777')+'/health',timeout=4).status==200 else 1)" || exit 1

# tini reaps the node children. entrypoint.sh first links ~/.local, ~/.antigravity and
# ~/.config into /data/home, so a CLI the user installed (agy) and its sign-in survive an
# update; before that HOME was on no volume and every new image meant installing and signing
# in again. uvicorn gets --app-dir server because main.py is loaded as "main:app" and imports
# its neighbours directly (`from claude_cli import ...`).
ENTRYPOINT ["/usr/bin/tini", "--", "/app/docker/entrypoint.sh"]
CMD ["sh", "-c", "python -m uvicorn main:app --app-dir server --host ${NAOTA_HOST} --port ${NAOTA_PORT}"]
