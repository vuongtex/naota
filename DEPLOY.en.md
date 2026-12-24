# Putting NAOTA on a server or VPS

*[Tiếng Việt](DEPLOY.md) · **English***

NAOTA is a personal AI agent with a Second Brain. You choose its brain on the **Models** page:
Claude Code, ChatGPT through Codex, Grok Build, Antigravity CLI, or an API key from one of several
providers. This guide signs in Claude Code because the Docker container installs it on first start (from
Anthropic's official npm package; it is Anthropic's software, not part of the image), and the ChatGPT
section at the end covers Codex. Pick one of the four ways below.

> ⚠️ **Safety first:** the brain gets full control of the machine. So when Naota listens publicly
> (Docker, VPS, Hostinger) it **requires a login on its own**: the first screen you see is
> **create an admin / sign in**, and nobody can use it before a password exists. For a purely
> internal setup you can switch that off with `NAOTA_REQUIRE_LOGIN=0`.

---

## Way 1: Hostinger Docker Manager (one click, quickest) ⚡

> 🛒 **No VPS yet?** [Get a Hostinger VPS here](https://www.hostinger.com?REFERRALCODE=VUONGTEX). It comes with Docker Manager, so Naota goes in with one click. When the VPS is ready, continue below.

In the Hostinger VPS panel open **Docker Manager → Compose → URL**, paste this link and press **Deploy**:
```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
```
Hostinger pulls the image and starts it. Browse to `http://<vps-ip>:7777` (the IP is shown in
hPanel → VPS) and the **create admin account** screen appears.

> 🌐 **Want your own HTTPS link, without `:7777`, so the mic and voice work, and without buying
> a domain?** Deploy `docker-compose.hostinger.yml` instead and set
> `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. The steps are under **"A domain and HTTPS on
> Hostinger"** further down. The plain compose file above only answers on IP:7777.

**Three one-time chores:**
1. **Make the GHCR image Public:** on GitHub open the `naota` repo → **Packages** → `naota` →
   *Package settings* → Visibility = **Public**. Hostinger can then pull it without a registry
   login. CI rebuilds the image on every push to `main` (see the update section).
2. **Create the admin account safely.** The brain has full power, so account creation must not
   stay open to the world:
   - **Option A (recommended):** fill in the two fields the Hostinger compose already has,
     `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD`. The admin is created at startup, and opening
     the app goes **straight to sign-in**.
   - **Option B:** leave them empty, then open the app **as soon as the deploy finishes** and pick
     a username and password (8 characters or more). While no admin exists, **the first person to
     open the link can create one**, so never leave a public server in that state for long.
   - After you are in, **turn on 2FA** on the **Account** page.
3. **Sign the Claude brain in once:** open the **App terminal** and run
   `claude auth login --claudeai`, open the link it prints and paste the code back. The token is
   kept in a volume, so updates do not lose it.

---

## Way 2: Docker on any VPS (pull the image, no clone)

> 🛒 **Need a VPS?** A [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) works for this option too.

You need Docker. Without it, install it with `curl -fsSL https://get.docker.com | sh`.
```bash
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

# Sign Claude in once (it prints a link, you paste back a code)
docker compose run --rm naota claude auth login --claudeai
# Pull the GHCR image and start it
docker compose up -d
```
Browse to `http://<vps-ip>:7777` (or the tunnel URL, see below) to reach the create-admin screen.
To build from source rather than pull, fetch `docker-compose.build.yml` with `curl -O` and run
`docker compose -f docker-compose.build.yml up -d --build`.

Day-to-day commands:
```bash
# Follow what Naota is doing
docker compose logs -f
# Restart it
docker compose restart
# Stop it
docker compose down
# Update: pull the newer image, then recreate the container
docker compose pull && docker compose up -d
```

Notes, vaults and settings all sit in Docker volumes (`naota-data`, `claude-auth`), so a restart or
an update **keeps everything**.

### 🔒 HTTPS without effort

> ⚠️ **Voice and the microphone only work over HTTPS.** Browsers grant mic and camera access only
> on `https://` pages (or on localhost). On `http://<ip>:7777` the mic is always blocked, and there
> is no setting to override it. Certificates are **never issued for a bare IP**, so you need one of
> the options below: a domain or a tunnel.
>
> **Quickest, no domain at all: a Cloudflare Tunnel.**
> ```bash
> docker compose --profile tunnel up -d
> docker compose logs tunnel | grep trycloudflare
> ```
> Open the `https://...trycloudflare.com` address it prints and the mic and voice work. That
> address changes on each restart. For a fixed one, use a *named tunnel* with `TUNNEL_TOKEN`
> (see the Cloudflare Tunnel section below).

#### 🌐 A domain and HTTPS on Hostinger (no domain to buy)

Hostinger gives every VPS **wildcard DNS** for `*.<vps-hostname>.hstgr.cloud`, and its **Traefik**
issues SSL certificates by itself. So you get a private HTTPS link for free. **Verified gotcha:**
Hostinger fills in `TRAEFIK_HOST` only for apps from its Catalog, never for a compose you paste by
hand. That is why **you must set `DOMAIN_NAME` yourself**:

1. Look up the **VPS hostname** in hPanel → VPS (it looks like `srv1234567.hstgr.cloud`).
2. In Docker Manager → Compose → URL, paste:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. The **Environment** box of this template has just 3 fields that matter:
   - `DOMAIN_NAME`: `naota.<vps-hostname>.hstgr.cloud` (say `naota.srv1234567.hstgr.cloud`), or
     your own domain with an A record pointing at the VPS IP.
   - `NAOTA_ADMIN_USER`: the login name, `admin` unless you change it.
   - `NAOTA_ADMIN_PASSWORD`: a strong password of your choice. Leave it empty and you create the
     account yourself on the first-run screen right after deploying, where whoever arrives first
     can claim the admin.

   Older technical fields (`NAOTA_HOST`, `NAOTA_PORT`, the state and brain paths, `CLAUDE_CWD`)
   are gone from the form. The Docker image still sets the correct values.
4. Press **Deploy**, give Traefik 1 to 3 minutes to obtain the certificate, then open
   `https://<DOMAIN_NAME>`.

> **A working link straight after install:** on a VPS with no Traefik (plain Ubuntu 26) you can
> leave `DOMAIN_NAME` empty. The gateway reads the VPS name (`srvXXXX.hstgr.cloud`) and requests
> HTTPS for both `naota.srvXXXX.hstgr.cloud` and `srvXXXX.hstgr.cloud`. Whichever name points at
> the machine gets a certificate. **Settings → General → Domain & SSL** tells you whether the link is live yet or
> still waiting for its certificate. **Open** goes to `http://<ip>:7777`, and the page jumps to the
> HTTPS link once that link works and answers as this same Naota. Add `?stay=1` to the IP link if
> you want to stay on it. Apps from Hostinger's Catalog (for instance
> `omniroute-xxxx.srv....hstgr.cloud`) learn the VPS name when they are installed. A "Compose from
> URL" deploy does not, so its Open button cannot know that link. On the Ubuntu 24 template, which
> has Traefik, set `DOMAIN_NAME` once: open Naota by IP and **Settings → General → Domain & SSL** shows the exact
> line to copy.
>
> **Hostinger VPS on Ubuntu 26, or any plain OS without Traefik:** paste the SAME link, nothing
> changes. The compose includes a `naota-gateway` container running Caddy. When ports 80 and 443
> are free, it requests and renews the Let's Encrypt certificate for `DOMAIN_NAME` itself. On a VPS
> where Hostinger's Traefik is present, it stays idle and lets Traefik do HTTPS. You need two
> things: Docker (Docker Manager installs it, or run `curl -fsSL https://get.docker.com | sh`), and
> ports 80 and 443 open in the firewall. Before you deploy, confirm the name resolves to the VPS:
> `ping naota.<vps-hostname>.hstgr.cloud` must answer from the VPS IP (for your own domain, an A
> record to that IP). The `naota-gateway` log explains what it is doing.
>
> **Traefik plays no part in updates.** Traefik or Caddy only serve HTTPS for the domain. Updates
> come from the bundled `naota-watchtower` container, so the **Update now** button behaves the
> same on Ubuntu 24 and 26.

> If you skip `DOMAIN_NAME`, the deploy still works: Naota runs on `:7777` without HTTPS for now,
> and **Open** leads to `http://<vps-ip>:7777` rather than `localhost`. (Open follows the domain in
> the Traefik label, which used to read `localhost`.) Not sure of the VPS hostname? Open Naota by IP
> and go to **Settings → General → Domain & SSL**: Naota looks it up and shows the line
> `DOMAIN_NAME=naota.srvXXXX.hstgr.cloud` with a copy button. No Environment box on your screen?
> Click **Manage → edit the .yaml** and set the two label lines to `- traefik.enable=true` and
> `- traefik.http.routers.naota.rule=Host(\`naota.srv1234567.hstgr.cloud\`)`.
> **What matters most:** the Traefik labels sit directly on the service, with **NO `networks:` or
> `external: traefik-proxy` block**. That block is what used to make deploys fail with "network
> not found".
> **Do not stack `docker-compose.https.yml` on Hostinger.** It publishes ports 80 and 443 and
> collides with Hostinger's Traefik. The Hostinger compose already has a Caddy gateway that wakes
> up only when Traefik is missing.
> Unsure about all this? A **Cloudflare Tunnel** (below) gives you an HTTPS address and never
> touches Hostinger's proxy.

**Your own domain on any VPS, with automatic Let's Encrypt, set up INSIDE THE APP (recommended):**

There is no `DOMAIN` to pass at startup any more. Turn Caddy on once, then enter the domain in the
interface.
1. Turn on Caddy (On-Demand TLS): `docker compose -f docker-compose.yml -f docker-compose.https.yml up -d`
   *(this needs Docker Compose v2.23.1 or newer; check with `docker compose version`)*
2. Open `http://<vps-ip>:7777` → **Settings → General → Domain & SSL**, type
   `naota.yourname.com` and press **Save & check**.
3. The wizard shows the DNS record to create (A: `naota.yourname.com → <vps-ip>`) with a copy
   button. Add it at your DNS host and wait for it to spread.
4. Open `https://naota.yourname.com`. On that first visit Caddy **gets the certificate and keeps
   renewing it**, and the Secure cookie switches on by itself. That is all.

> Why this is safe: before asking for a certificate, Caddy checks with the backend (`/tls-check`),
> so it issues **only** for the domain you typed into the app. Pointing random DNS names at the IP
> cannot make the server request stray certificates and burn through the Let's Encrypt rate limit.
> To change or drop the domain, edit it in ⚙ Settings. **No** compose command needs to run again.

**No domain?** Use the Cloudflare Tunnel just below, which also gives you an HTTPS address.

---

## 🏢 SEVERAL Naota instances on one VPS (one link each)

A single VPS can host as many Naota instances as you like. Each gets its own subdomain and its own
data, and none of them can see another's brain or accounts.

**Three values must be DIFFERENT for every instance.** The one that collides is the one that breaks:

| Variable | Why it must be unique | What happens on a clash |
|---|---|---|
| `NAOTA_NAME` | Container names are global on the machine | `name is already in use`, so the second instance never starts |
| `NAOTA_HOST_PORT` | A host port belongs to one container only | `port is already allocated` |
| `DOMAIN_NAME` | A link has to lead to exactly one instance | Two instances fight over the same link |

With all three left empty you get `naota` on port `7777`, **identical to the old single install**,
so one instance needs no change at all.

### With Hostinger Docker Manager

Deploy `docker-compose.hostinger.yml` **again** as a second stack, with its own Environment values:

```
Stack 1:  DOMAIN_NAME=shop.srv1234567.hstgr.cloud     (NAOTA_NAME, NAOTA_HOST_PORT left empty)
Stack 2:  DOMAIN_NAME=canhan.srv1234567.hstgr.cloud   NAOTA_NAME=naota-canhan   NAOTA_HOST_PORT=7778
```

The `*.hstgr.cloud` wildcard DNS already exists, so every subdomain resolves at once, and Traefik
handles SSL on its own.

### On a VPS you run yourself (Docker plus one shared proxy)

A machine has **only one port 443**, so Caddy has to live OUTSIDE the instances. Start the proxy
**once for the whole machine**:

```bash
docker network create naota-web
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.proxy.yml
docker compose -f docker-compose.proxy.yml -p naota-proxy up -d
```

Then every instance gets **a folder of its own**:

```bash
mkdir -p ~/naota-shop && cd ~/naota-shop
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.multi.yml
cat > .env <<'EOF'
NAOTA_NAME=naota-shop
NAOTA_HOST_PORT=7777
NAOTA_BIND=127.0.0.1
DOMAIN_NAME=shop.yourname.com
NAOTA_ADMIN_USER=admin
NAOTA_ADMIN_PASSWORD=your-strong-password
EOF
chmod 600 .env

CF="-f docker-compose.yml -f docker-compose.multi.yml"
# Sign Claude in for THIS instance only
docker compose $CF run --rm naota claude auth login --claudeai
docker compose $CF up -d
```

Repeat for the next instance in `~/naota-canhan`, with `.env` set to `naota-canhan`, `7778` and
`canhan.yourname.com`. Point an A record for each subdomain at the VPS IP and you are finished. The
proxy **finds new instances through their Docker labels**, so you never edit or restart it.

> Every instance has its own admin, so put `NAOTA_ADMIN_*` in **each** `.env`, with different
> passwords. If you leave them empty, that instance opens on the create-account screen and the
> first visitor can claim the admin, so create it right after starting.

> `NAOTA_BIND=127.0.0.1` keeps the port on loopback, since the proxy takes care of HTTPS. While DNS
> is still spreading you can reach an instance for debugging with
> `ssh -L 7777:localhost:7777 user@<vps-ip>`.

**To update**, run `./update.sh` inside each folder. The script reads the `.env` of the folder you
are in, so it touches only that instance. If your first instance uses `docker-compose.https.yml`
(Caddy inside the project), move it to `docker-compose.multi.yml` before you add the second one.
Otherwise two Caddys will fight over port 443.

### Native install (no Docker)

Clone into a separate folder and set two variables when you run the installer:

```bash
NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh
```

The systemd unit is then called `naota-shop.service` (`journalctl -u naota-shop -f`), so it does
not overwrite the first instance's `naota.service`. HTTPS comes from whatever nginx or Caddy the
machine already runs.

### What each instance keeps to itself

**Private per instance:** the brain, notes, settings, admin account, MCP connections, background
work, and **the Claude and ChatGPT login tokens**. Each instance needs its own `claude auth login`.

**Shared between instances:** nothing. You can point two instances at the same `claude-auth` volume
so they share one Claude login. It works, but it is your call, since both will draw on the same
quota.

---

### 🌐 Reaching Naota remotely with a Cloudflare Tunnel (Hostinger or any VPS)

This lets you open Naota from another machine with NO open ports and NO domain:

1. **Set a password FIRST, this is required:** open Naota (through the SSH tunnel mentioned above),
   go to **Account** and set the admin password. The brain has full power on the machine, so Naota
   must NEVER be on the Internet without one. The server also prints a warning when it runs
   publicly without a password.
2. Start the tunnel: `docker compose --profile tunnel up -d`
3. Find its address with `docker compose logs tunnel | grep trycloudflare`, open
   `https://<random>.trycloudflare.com` in any browser and sign in. You can now see and drive
   Naota from anywhere.

**A fixed address (your own domain, `*.hstgr.cloud` style):** in Cloudflare Zero Trust (free)
create a *named tunnel* and copy its token. Put `TUNNEL_TOKEN=...` in `.env`, switch the `tunnel`
service's `command` line to the `run --token` form (it is commented out in `docker-compose.yml`),
and route it to `http://naota:7777`. A quick tunnel gets a new address on every restart; a named
tunnel keeps the same one.

---

## Way 3: Straight onto Linux or macOS (no Docker)

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

The script installs Python and Node, the four CLI brains (Claude Code, Codex, Antigravity CLI,
Grok Build), a venv with the dependencies, and a systemd service that starts at boot. At the end it
prints the address to open. If it says Claude is not signed in, run this once:
```bash
claude auth login --claudeai
```
To manage the service: `journalctl -u naota -f` · `sudo systemctl restart naota`

---

## Way 4: Windows (your own computer)

Double-click `setup.bat` to run it with a visible window, or `start-naota.vbs` to run it in the
background. `stop-naota.bat` stops it. Then open http://localhost:7777

---

## Environment variables (`.env`)

| Variable | What it does | Default |
|---|---|---|
| `NAOTA_HOST` | Address to listen on. `127.0.0.1` = this machine only; `0.0.0.0` = every interface (Docker sets this for you) | `127.0.0.1` |
| `NAOTA_PORT` | Port to listen on | `7777` |
| `NAOTA_STATE_DIR` | Where Naota stores its state (settings, sessions, loop setup) | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Parent folder that holds every brain | `brains/` in the repo (Docker: `/brains`) |
| `OBSIDIAN_VAULT_PATH` | An existing Second Brain vault of your own | `vault/` in the repo (Docker: `/data/vault`) |
| `BRAIN_PATH` | Old single-brain folder, only read to migrate old data | `brain/` in the repo (Docker: `/data/brain`) |
| `CLAUDE_CWD` | Fallback folder for the Claude CLI (chat itself runs inside the brain folder) | the repo root |

The full list, with an explanation for each variable, is in [docs/16-cau-hinh-env.md](docs/16-cau-hinh-env.md).

---

## 🔄 Updating to new code

> **Easiest, from inside the app:** press **Updates** at the foot of the left rail to open the **Changelog** page. The **NAOTA** panel shows
> the version you run and asks GitHub whether a newer one exists. If it does, press **Update
> now**: the app pulls the new version and restarts in about 20 to 40 seconds, no terminal needed.
> - **Docker or VPS:** the button works through the **watchtower** service, which is **included by
>   default** in both `docker-compose.yml` and `docker-compose.hostinger.yml`, so a fresh install
>   has a working button from day one. If yours lacks it, you are on an older compose file, where
>   Watchtower sat under `profiles: ["update"]` and `docker compose up -d` never started it. Fetch
>   the current file and start again:
>   ```bash
>   curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
>   docker compose up -d --pull always
>   ```
>   Not ready to replace the compose file? You can start it alone:
>   `docker compose --profile update up -d`.
>   Only Watchtower gets the Docker socket; the Naota app does NOT, and that is what keeps this
>   safe. Running without Watchtower is fine as well: the panel then only *tells you a new version
>   exists* and explains how to update by hand.
> - **The button shows but does nothing, and `naota-watchtower` keeps restarting:** stacks made
>   from an older compose file use the `containrrr/watchtower` image, which is no longer
>   maintained. Its log says `client version 1.25 is too old`, and newer Docker refuses it.
>   Redeploy ONCE from the current compose (Hostinger: Docker Manager, paste the compose URL again,
>   Deploy; VPS: the two commands above). That file uses the maintained fork
>   `ghcr.io/nicholas-fedor/watchtower:1`, which agrees on an API version with Docker.
> - **You update and stay on the old version, and `image:` in your compose file has an odd name**
>   (such as `naota-cwi:pc-1.0.0`, with no `ghcr.io/...` in front): that is a home-built image. It
>   often happens when an AI moved Naota from a computer to a VPS with `docker save` and
>   `docker load`. No registry holds it, so pulling or redeploying brings back the same old version
>   (the Changelog page warns about this). Switch to the official image ONCE. Your data is safe,
>   because it lives in the mounted folders:
>   ```bash
>   # Go to the folder that holds the compose file
>   cd /opt/naota
>   # Keep a backup (the file may be named docker-compose.yml)
>   cp compose.yml compose.yml.bak
>   # The paths listed must be /data, /brains, /home/naota/.claude, /home/naota/.codex
>   docker compose config | grep -A1 "target:"
>   sed -i 's#^\(\s*image:\s*\).*#\1ghcr.io/vuongtex/naota:latest#' compose.yml
>   docker compose up -d --pull always
>   ```
>   That `sed` line rewrites EVERY `image:` line in the file, so use it only when the file has one
>   service. With several services, edit Naota's line by hand. For the in-app update button, add the
>   `watchtower` service exactly as it appears in [`docker-compose.yml`](docker-compose.yml). If you
>   get write errors after switching, the mounted folders must belong to the container user 10001:
>   `sudo chown -R 10001:10001 brains data claude-auth codex-auth`.
> - **Want updates with no button at all:** set `NAOTA_AUTO_UPDATE=true` in `.env` (on Hostinger,
>   in the Environment box) and start the stack again. It is off by default, because auto-update
>   restarts the app whenever a new version appears, cutting into background work. Set the
>   interval in seconds with `NAOTA_AUTO_UPDATE_INTERVAL`.
> - **Native or Windows:** the button runs `update.sh` (git pull, then restart) for you.

Both the repo and the GHCR image are **Public**, so `git clone`, `git pull` and `docker pull` work
without logging in.

After you push new code, this is all the VPS needs:

```bash
cd naota && ./update.sh
```

The script runs `git pull`, then works out how Naota was installed:
- **Docker:** `docker compose pull` then `docker compose up -d`. Data in the volumes is NOT lost.
- **Native (systemd):** `pip install -r requirements.txt`, then `systemctl restart naota`.

To force a mode: `./update.sh docker` or `./update.sh native`. Doing it by hand:
```bash
# Docker
docker compose pull && docker compose up -d
# Native
git pull && ./.venv/bin/pip install -r requirements.txt && sudo systemctl restart naota
```

From your Windows computer, pushing code to GitHub is `git add -A && git commit -m "..." && git push`.

Variables you leave empty fall back to the defaults in the repo, so a new machine runs right away
without editing anything.

---

## Signing in a brain is the only required step

With the Docker image, the ready-made brain is the Claude Code CLI. Its login token lives in
`~/.claude` (in Docker, the `claude-auth` volume). Sign in once and it survives every restart and
update. Already signed in on another machine? You can copy the `~/.claude` folder over. Prefer an
API key? Paste it on the **Models** page instead, no CLI login needed.

## (Optional) Chatting through your ChatGPT plan

The **OpenAI OAuth (ChatGPT)** provider talks through the **Codex CLI**, which is already in the
image. Sign in once: open the **App terminal**, run `codex login`, open the link and log into
ChatGPT. The token is kept in `~/.codex` (in Docker, the `codex-auth` volume) and survives updates.
Check the install with `codex --version`, then choose **Models → Change model → ChatGPT** and start
chatting. If you would rather have more models behind one key, use **OpenRouter**, or stay with
Claude.
