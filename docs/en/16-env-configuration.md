# .env configuration: the settings Naota reads at startup

*[Tiếng Việt](../16-cau-hinh-env.md) · **English***

Here are the environment variables NAOTA reads when it starts: what each does, its default, and when you would change it. The list follows the `env.example` file and the way the server really reads `os.getenv(...)` in its code (`server/config.py`, `server/main.py`, `server/web_security.py`, `server/claude_cli.py`, `server/sessions.py`, `server/plugins_host.py`...).

The main thing to keep in mind: **Naota works with every line left empty**. On your own computer you will hardly ever touch `.env`. People edit it mostly to put Naota on a VPS or public server, or to change the voice, the port or where data is kept.

If you install with **Hostinger Docker Manager**, you do not need the long advanced list below. The Hostinger compose file only puts 3 fields in the Environment box for you: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, plus one optional `NAOTA_AUTO_UPDATE`. The inside variables for ports, state, brains and the working folder are already set in the Docker image.

## What .env is

`.env` is a text file in the **project's top folder** (the one with `env.example`, `docker-compose.yml` and the `server/` folder). Each line is one variable written as `VARIABLE_NAME=value`. When Naota starts, it reads them to find out which port to listen on, whether sign-in is required, where the Second Brain data is, and which voice to use by default.

There are three places for settings, and it helps to keep them apart:

- **The `.env` file**: settings for the whole system, read once at startup. A change only works after Naota is restarted.
- **The ⚙ Settings panel in the app** (the My account, Models, My channels pages...): settings you change on screen while Naota runs, saved into `settings.json`, with no file to edit. For example: changing model, the OpenRouter API key, the Telegram token, your own domain, the logo. More in [Models and engines](10-models-and-engines.md), [Security and accounts](14-security-and-accounts.md), [Branding and domains](15-branding-and-domains.md).
- **A few `settings.json` keys with no screen**: for now, the `media` block (the rules for clearing out images and temporary files). To change them you open the file yourself. See the section about it below.

Put simply: `.env` decides "where it runs, who can get in, where the data is". The app's Settings panel decides "which model, which key, which voice". `settings.json` is where the two meet, and a few rarely used keys can only be changed there.

## How to make and edit it

There is no button for `.env` in the dashboard. It is a file you create and change in a text editor (Notepad, VS Code...).

Making the `.env` file the first time:

1. Open the project's top folder (where you downloaded or unzipped Naota; on Docker that is `/app` inside the image, while `.env` sits next to `docker-compose.yml` on the host).
2. Find the template `env.example` (its name has NO dot at the start on purpose, so Hostinger's Docker Manager does not pick up `.env*` files by itself and copy every comment line into the Environment box).
3. Copy it and rename the copy `.env` (the copy DOES start with a dot, and has no `.txt` at the end).
4. Open `.env` in an editor, remove the `#` in front of the variables you want to use, then fill in their values.
5. Save the file and restart Naota.

The quick way to copy it with a command (run inside the project folder):

- On Windows PowerShell: `Copy-Item env.example .env`
- On Git Bash, Linux or macOS: `cp env.example .env`

About `#`: a line that starts with `#` is a comment and Naota skips it. To use a variable that is commented out, delete the `#` at the start of its line. For example, change `# NAOTA_PORT=7777` into `NAOTA_PORT=8080`.

## All the variables

They are grouped by what they do. "Default" is the value used when you leave it empty or do not write it at all. Groups 1 to 5 are the ones people usually change; groups 6 and 7 are advanced and almost never need editing.

### Group 1: what the workspace shows

| Variable | What it does | Default | When to change it |
|---|---|---|---|
| `WORKSPACE_NAME` | The workspace name shown on the dashboard | `NAOTA` | You want a name of your own. Note: if you have already set a name in the app, the name saved there wins, and this variable is only used when there is none. |
| `USER_NAME` | The user name that is shown | `Bạn` ("you") | You want Naota to call you by your name instead of "you". |

### Group 2: network (port and listening address)

| Variable | What it does | Default | When to change it |
|---|---|---|---|
| `NAOTA_HOST` | The address the server listens on. `127.0.0.1` = only this machine can reach it. `0.0.0.0` = listen on every address (public: anyone with the address can get in) | `127.0.0.1` (the Docker image sets `0.0.0.0`) | Only change it to `0.0.0.0` when running on a VPS or server and you want to reach it from other machines. Sign-in must then be switched on (see group 3). |
| `NAOTA_PORT` | The port the dashboard listens on | `7777` | Port `7777` is already used, or you want a different one. After changing it, open that port in the browser. |

Something important about `NAOTA_HOST`: Naota plays it safe. If the listening address is NOT a loopback address (anything other than `127.0.0.1`, `localhost`, `::1`), the server treats itself as public and **requires sign-in**, so nobody gets in without an account. The reason is that an AI brain runs with full control of the machine, and leaving it open is dangerous.

### Group 3: sign-in and security

| Variable | What it does | Default | When to change it |
|---|---|---|---|
| `NAOTA_REQUIRE_LOGIN` | Turns required sign-in on or off. `1`/`true`/`yes`/`on` = on. `0`/`false`/`no`/`off` = off | Automatic (on when listening publicly) | You run on localhost but open it to the Internet through a tunnel (Cloudflare, ngrok...): set `NAOTA_REQUIRE_LOGIN=1` to keep strangers out. |
| `NAOTA_ADMIN_USER` | The admin username made when deploying | `admin` | Set it together with `NAOTA_ADMIN_PASSWORD` to create the account in advance, so a public server is never without an admin. |
| `NAOTA_ADMIN_PASSWORD` | The admin password made when deploying | (empty) | Public deploy: put a strong password here. If it is set and there is no admin yet, Naota makes the admin at startup and closes the create-account screen completely (the safest choice for a public server). |
| `NAOTA_RESET_2FA` | Removes two-step sign-in ONCE at startup, for when a lost phone or a 2FA someone else set up locks you out. Signs out every session and writes to the security log | (empty) | Set `1`, redeploy, sign in, set up a new 2FA, then remove the variable. Each value only works once, so a forgotten variable never wipes your new 2FA; to use it again, give it a different value (the date, for example). See [If you suspect a takeover](14-security-and-accounts.md#if-you-suspect-a-takeover). |
| `NAOTA_SETUP_2FA` | Opens the two-step sign-in QR screen on the My account page. `1` = open it | Off | You want 2FA from the very first sign-in. This is only a **reminder**: it does NOT switch 2FA on by itself. You still have to scan the QR and type one correct code before it is really on, because switching it on before your app has proved it gives valid codes would lock you out of your own account. You can switch 2FA on or off at any time in Dashboard → Account without this variable. |
| `NAOTA_SECURE_COOKIE` | Only sends the cookie over HTTPS. `1`/`true`/`yes`/`on` = on | Off | Only switch it on when you are SURE you use HTTPS from end to end (your own domain with SSL). Switching it on by mistake behind an HTTP proxy causes a sign-in loop (the right password still sends you back to the sign-in page). |
| `NAOTA_ALLOWED_HOSTS` | Extra hostnames that may call Naota (protection against CSRF and DNS rebinding). Separated by commas | (empty) | You run behind a reverse proxy on a domain the app does not know, with no password set, and get 403 "host not allowed". `localhost`, `127.0.0.1`, `::1` and the domain you set in Settings are already allowed. |
| `NAOTA_ENABLE_USER_PLUGINS` | The switch that turns off plugins you install. `false` stops them being loaded | On | Plugins you install are loaded unless you say otherwise, and each one still only runs after you switch it on in the app. Set `false` to block them on this machine (your own plugins run REAL PYTHON CODE inside the server process). Old name: `NAOTA_ENABLE_VAULT_PLUGINS`. Plugins that come with the app are not affected. See [Plugins](20-plugins.md). |
| `NAOTA_BLOCK_BOTS` | Answers 403 to AI bots, search engines, SEO tools and scanners that name themselves, so a leaked admin link is not read or listed on Google. Webhooks, OAuth callbacks and `/s/` share links are never blocked. `0`/`false`/`no`/`off` = off | On | A service you use is blocked by mistake because its name is on the list. Switching it off only removes the 403 layer; the `noindex` header and `/robots.txt` stay. See [Blocking search engines and AI bots](14-security-and-accounts.md#blocking-search-engines-and-ai-bots). |
| `NAOTA_TERMINAL` | The switch that removes the Command line (Advanced group) completely. `0`/`off`/`false`/`no` = off | On | You do not want anyone to open a command line from a browser. The Terminal is already only open to a SIGNED-IN browser (API tokens cannot reach it), but many people still want it locked at the server. See [Terminal](27-code-terminal.md). |
| `NAOTA_TERMINAL_SHELL` | The shell the Terminal uses | `$SHELL`, then `bash`/`sh`. Windows: `powershell.exe` then `cmd.exe` | You want a different shell (`zsh`, `fish`, `cmd.exe`). |
| `NAOTA_TERMINAL_CWD` | The folder the Terminal opens in | The HOME folder of the user running Naota | You want the shell to start at the top of the brain or in another project folder. |
| `NAOTA_AUTO_INSTALL_CLIS` | The Docker version installs Antigravity CLI (`agy`) and Grok Build (`grok`) at startup if they are missing | `1` (on) | Set `0` when the server cannot reach the Internet or you do not want these two CLIs. They are installed once and kept through updates; the install log is `/data/home/.cli-auto-install/install.log`. It does not touch Claude Code, which has its own switch below. |
| `NAOTA_AUTO_INSTALL_CLAUDE` | The Docker version downloads Claude Code from Anthropic's official source at startup, because the image may not carry it. A new version is downloaded on the side and has to run before it replaces the one in use; if the download fails, the old one keeps working and Naota tries again every hour. The version in use and the one before it stay in `/data/home/.naota-claude` | `1` (on) | Set `0` when you do not use Claude or want to install it yourself. |
| `NAOTA_NPM_REGISTRY` | The npm registry to use instead of `registry.npmjs.org`, for example `https://npm.company.com/`. Claude Code and the connections run through `npx` download from it. When npm is out of reach, Naota also tries `downloads.claude.ai`, Anthropic's official host | (empty) | The server may only reach an internal npm mirror. Behind a proxy, set `HTTPS_PROXY` and `NO_PROXY` as usual. |
| `NAOTA_CLAUDE_BIN` | Path to a `claude` you installed yourself. Both the Claude Code card and the chat run exactly that file, and the Docker version downloads no other | (empty, Naota looks for it) | Your `claude` sits in an unusual place, or you want a specific build. |
| `NAOTA_CLAUDE_INSTALL_WAIT_S` | Seconds a chat turn or a bot reply waits for Claude Code to be installed on the first start. After that the turn says plainly that Claude is not ready. Reminders, Kanban jobs and loops do not stand waiting: they step back 2, 5, 10, then 15 minutes at a time until Claude is there, and each runs once | `1200` (20 minutes) | A very slow connection, or you would rather hear at once. |
| `NAOTA_TERMINAL_REMOTE` | Tells the CLIs in the Terminal that you are at ANOTHER machine (sets `SSH_CONNECTION`) | Automatic: on when the server has no screen (VPS, Docker), off on Windows/macOS and on Linux with a display | Signing in to `agy`, `claude`, `codex`... prints a link and then just waits, because they think the browser is on this machine. Switch it on (`1`) so they ask where to paste the code. Switch it off (`0`) if the server really can open a browser for you (X11 forwarding, for example). See [Terminal](27-code-terminal.md). |
| `NAOTA_BROWSER` | Switch for the Web browser page. `0` = off on this machine | On | A small machine, or you do not want a browser reachable from the dashboard. See [Browser](38-browser.md). |
| `NAOTA_BROWSER_PATH` | Path to the Chromium, Chrome or Edge used by the Web browser page | The build from the Tools page, then an installed Chrome/Edge | You want a different browser build from the one Naota finds. |
| `NAOTA_BROWSER_IDLE_MIN` | Minutes with nobody watching before the Web browser page's browser stops | `10` | Keep the browser open longer, or free the memory sooner. |
| `NAOTA_BROWSER_MAX_TABS` | The most tabs on the Web browser page | `6` | More memory and you want more tabs, or a small machine needs a lower limit. |
| `NAOTA_BROWSER_MAX_DOWNLOAD_MB` | The largest single download from the Web browser page (MB) | `200` | You need bigger files in the brain. |
| `NAOTA_BROWSER_SEARCH` | The search address used by the address bar; `%s` is where the words go | Google | Search with another engine, for example `https://duckduckgo.com/?q=%s`. |

About the first admin account: on a public server with no admin, the app asks only for a username and password the first time it is opened, so **the first person to open the link can make the admin**. That is why you should set `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` in advance (`install.sh` already asks for them) so the server starts with an admin, or create the account straight after deploying. Once signed in, switch on two-step sign-in (2FA). More in [Security and accounts](14-security-and-accounts.md).

About your own domain and HTTPS: on a VPS with Caddy, type the domain in **Preferences → Voice, brand look & access → Web address & SSL** and press **Turn on SSL**. On Hostinger the wizard prepares the `DOMAIN_NAME` variable for you to copy into Docker Manager before a Redeploy. When you open the proper domain over HTTPS, the server switches the Secure cookie on by itself, so you do not need to set `NAOTA_SECURE_COOKIE`. Details in [Branding and domains](15-branding-and-domains.md).

### Group 4: where data is kept (Second Brain and state)

| Variable | What it does | Default | When to change it |
|---|---|---|---|
| `CLAUDE_CWD` | Spare folder for a few side jobs of the Claude engine (source ingest, the terminal before a brain is chosen). **Chat always runs inside the chosen brain's folder** and no longer reads this variable, so files Naota makes from chat end up in the brain | The project's top folder (Docker: `/app`) | Almost never needed. |
| `BRAINS_DIR` | The folder that holds every brain, with one subfolder per Second Brain. The default brain is `<BRAINS_DIR>/Brain Default` | `brains/` in the project (Docker: `/brains`) | You want the brains somewhere else (a separate data disk, a folder backed up by git). |
| `OBSIDIAN_VAULT_PATH` | The path to the main Second Brain vault | `vault/` in the project (Docker: `/data/vault`) | If the server already has a real Obsidian vault, point this at it. If it is empty, Naota uses the sample vault in the repo (so a new machine works straight away). |
| `BRAIN_PATH` | The old brain folder from the days of a single brain. Only kept for moving old data | `brain/` in the project (Docker: `/data/brain`) | Almost never needed. Do not use it for a new install. |
| `SOURCES_PATH` | Where files attached in chat are kept (as sources for the Second Brain) | `brain/01 - Sources/` in the project | You want the sources folder somewhere else. |
| `NAOTA_STATE_DIR` | Where Naota writes its own state: `settings.json`, sign-in sessions, the settings of recurring jobs, the `.secret_key` encryption key, the conversation database | `server/` (Docker: `/data/state`) | On Docker or a VPS this must point to a volume that can be written to (the source code inside the container is read-only). On your own computer, leave it empty. |
| `NAOTA_SESSIONS_DB` | The path to the database file with conversation sessions (`conversations.db`) | Inside `NAOTA_STATE_DIR` | You want the session history file somewhere else. See [Sessions](04-sessions.md). |
| `NAOTA_FILES_ROOT` | How far up the Documents page can go (you cannot press "Up" past it). `brain`/`vault` = kept inside the brain; `drive`/`root` = the whole disk the brain is on; `<path>` = one particular folder (which must contain the brain) | localhost: the whole disk; listening publicly: kept inside the brain | You run publicly (VPS) but still want to browse widely: set `drive` or a parent folder. You want it locked inside the brain even on your own computer: set `brain`. |

About the Second Brain: `BRAINS_DIR` is the folder where your brains really are (not `brain/` at the top of the repo, which is the old path). If it is empty, Naota works straight away with the sample data in the repo. To learn how memory works, read [Second Brain: memory, Wiki, INGEST](13-second-brain.md) and [Knowledge graph](03-knowledge-graph.md).

**A warning about `.secret_key`:** the `NAOTA_STATE_DIR` folder contains a small file called `.secret_key`. It is the key that encrypts the secret fields in `settings.json` (OpenRouter/Anthropic/OpenAI/Gemini API keys, ChatGPT sign-in tokens, the Telegram token, the GitHub backup token, the ElevenLabs key). If you copy `settings.json` to another machine without `.secret_key`, **every key is lost**: Naota cannot decrypt them, gives back empty values, and you have to type each one again. Back up the two together. If the machine does not have the `cryptography` library, Naota cannot encrypt: secrets fall back to the `plain:` prefix and a warning appears in the log; run `pip install cryptography`, restart, and it is fixed. Details in [Security and accounts](14-security-and-accounts.md).

### Group 5: voice (TTS)

| Variable | What it does | Default | When to change it |
|---|---|---|---|
| `TTS_VOICE` | The voice used for reading aloud (with the free Edge TTS) | `en-US-EmmaMultilingualNeural` | You want another voice, for example a male Vietnamese voice or a voice in another language. |
| `TTS_RATE` | How fast it reads, as a percentage up or down | `+5%` | Too fast, so lower it (`+0%` or `-10%`); you want it faster, so raise it (`+15%`). |

Note: these two variables are for the free Edge TTS voice that is used by default. If you choose another voice provider (OpenAI TTS or ElevenLabs), you set that in the app's Settings panel, not in `.env`. How to chat and switch voice on: [Chat and voice](02-chat-and-voice.md).

### Group 6: deploying, domains and updates

| Variable | What it does | Default | When to change it |
|---|---|---|---|
| `DOMAIN_NAME` | The domain the reverse proxy (Hostinger's Traefik) sends to Naota. Naota reads it to compare with the domain you entered in the app and to know whether a Redeploy is needed | (empty; the Hostinger compose sets `localhost`) | Deploying on Hostinger: set it to your domain in Docker Manager, then Redeploy. The wizard in the app has a **Copy the variable** button that prepares this line for you. |
| `NAOTA_DEPLOY_TARGET` | Says plainly what kind of machine this is: `hostinger`, `vps`, `native`, `windows` | Guessed automatically (a `.hstgr.cloud` hostname = hostinger; running in Docker = vps) | You almost never set it yourself. The Hostinger compose already sets `hostinger`. Set it when Naota guesses wrong and the domain wizard shows the wrong instructions. |
| `WATCHTOWER_TOKEN` | The token the "Update right away" button (on the **Releases** page) uses to call Watchtower when running in Docker | In `docker-compose.yml`: `naota-update`. Outside Docker: empty (no variable means Naota assumes Watchtower is not running) | For better security: change it to a random string, with the same value for the app and the watchtower service. |
| `NAOTA_AUTO_UPDATE` | Lets Watchtower look for new versions and rebuild the container by itself, without anyone pressing a button | `false` | Off on purpose: switching it on means the app restarts itself whenever a new version comes out, cutting into background work and any chat in progress. Set it in `.env` (Hostinger: the Environment box) and start the stack again. |
| `NAOTA_AUTO_UPDATE_INTERVAL` | How often Watchtower looks for a new version, in SECONDS | `86400` (24 hours) | Only does anything when `NAOTA_AUTO_UPDATE=true`. Do not make it too short: every new version means another restart. |
| `NAOTA_RESUME_AFTER_RESTART` | Work that was going on when the server restarted (team jobs, chat turns, background jobs) carries on by itself | `1` | Set `0` for the old behaviour, where interrupted work waits for you to press Continue or Retry. A step that had already done something outside (sent, posted) always stops and asks instead of doing it again. |

### Group 7: advanced variables (rarely changed)

| Variable | What it does | Default | When to change it |
|---|---|---|---|
| `NAOTA_MINIFY` | The server shrinks the interface's JS/CSS before sending it to the browser (removes comments and extra spaces, keeps the line numbers). `0` = send the code as it is | `1` | Only when you are debugging the interface and want the exact source in the browser's devtools. With it off, the first load is about 40% heavier. |
| `NAOTA_CLAUDE_IDLE_TIMEOUT` | The longest wait when the engine has started answering and then goes quiet mid-turn with NO tool running, in seconds. `0` = no limit | `0` | With the default there is no limit: an engine going quiet does NOT mean it is stuck (a model thinking at high effort, or writing a long file, can be silent for minutes). Only set a number above zero if you really want turns cut off automatically. |
| `NAOTA_CLAUDE_FIRST_TIMEOUT` | The longest wait for the FIRST characters of a turn, in seconds. `0` = no limit | `0` | Same reason as above: a long conversation has to load all its context on the first turn, and that takes time. |
| `NAOTA_CLAUDE_TOOL_TIMEOUT` | The longest wait while a Claude Code or Codex TOOL is still running (making a video, removing a background, building...), in seconds. `0` = no limit | `0` (no limit) | No limit unless you set one. Give a number above zero to stop tools that run too long. The Stop button always works. |
| `NAOTA_CODEX_SANDBOX` | Whether background work uses Codex's (ChatGPT's) own sandbox. `auto` = yes, matched to the job's permission level (suggest becomes read-only, auto becomes workspace-write). `off` = no separate sandbox | `auto`, but the **Docker image sets `off`**, and `install.sh` writes `off` into `.env` when it finds the machine blocks the sandbox | Codex wraps its file read and write commands in bubblewrap, and bubblewrap cannot start inside a container (a normal user, no CAP_SYS_ADMIN, and Ubuntu 24.04 also blocks user namespaces through AppArmor). So the sandbox is not safer there, just broken: every background job on ChatGPT fails to read a single file. A direct install (no Docker) can hit exactly the same thing: Ubuntu 24.04 blocks user namespaces through AppArmor by default, so a VPS on Ubuntu 24.04 usually needs `off` as well. `install.sh` checks this (it runs `codex sandbox -- true` as the account that runs Naota) and only writes `off` when the sandbox fails; a value the owner has already set is left alone. On a machine installed before this release, add the line `NAOTA_CODEX_SANDBOX=off` to `.env` yourself and restart. To keep the sandbox on Ubuntu 24.04 you have to loosen the machine itself (`sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`, saved under `/etc/sysctl.d/` so it lasts after a reboot), and then every program on the machine can create user namespaces. What `off` costs: Codex has no per-call allow list like Claude, so the `suggest` level loses what stopped it writing files; the limits on money, orders, publishing and messages are NOT affected, because they live in the MCP Hub. A second effect: a Team set to **Needs your approval** refuses members running on ChatGPT, because without the sandbox Naota cannot stop Codex's shell commands before they run. To keep ChatGPT in an approval team on Docker, set `NAOTA_CODEX_SANDBOX=auto` and let the container run bubblewrap (usually `security_opt: [apparmor:unconfined, seccomp:unconfined]` in compose, which loosens the container's own protection), then restart. Otherwise move that member to Claude Code or a brain that uses an API key. |
| `NAOTA_AGY_PROMPT_DAI` | Forces how Naota gives a prompt to Antigravity CLI when it is longer than the command line allows: `stdin` (through a pipe), `file` (write it to a file and tell the model to read it), `argv` (straight on the command line) | (empty: Naota decides, trying stdin first and falling back to file if that fails) | Only for unusual cases on your machine. Windows limits the whole command line to 32767 characters while Naota's system prompt is already over 36,000, so `argv` is sure to fail there. See [Models and engines](10-models-and-engines.md). |
| `NAOTA_AGY_TIMEOUT` | The longest one Antigravity CLI run may take, in seconds. Naota passes the same number to the CLI's own `--print-timeout` | `0` (no limit) | Empty or `0` means no limit in `full`/`auto` mode; `suggest` keeps a 15-minute safety limit because it does not approve tools by itself. Set a number above zero to cut long turns yourself. Naota always passes `agy` a number, because without one it stops itself at minute 5. |
| `NAOTA_AGY_MCP_HOME` | Whether Naota may write the MCP settings into your HOME (`~/.gemini/config/mcp_config.json`, which is where `agy` REALLY loads MCP from). `0` = no, only write `<brain>/.agents/mcp_config.json` | (empty = it does write) | With `0`, Antigravity **loses every Naota tool** on any `agy` build that has not fixed issue #60 (such a build finds the workspace settings and then ignores them). Only set it if you do not want Naota touching a file the Antigravity IDE also uses. |
| `NAOTA_AGY_MCP_CONFIG` | Writes `agy`'s MCP settings into EXACTLY this file instead of the two usual HOME paths | (empty) | Use it when your `agy` build keeps its settings somewhere else. |
| `NAOTA_AGY_MCP_KEY` | The name of the URL key Naota writes into the MCP entry: `serverUrl` (current) or `url` (older 1.0.x builds) | (empty = write both) | Only when your `agy` build refuses an entry with a key it does not know. Both are written so every build understands it; the machine that builds Naota cannot download `agy`, so this has not been tested directly. |
| `NAOTA_GROK_BIN` | A direct path to the `grok` program (Grok Build CLI) | (empty: Naota looks in PATH and `~/.local/bin`) | Only when it was installed somewhere unusual. |
| `GROK_DISABLE_AUTOUPDATER` | Switches off Grok Build CLI's self-updater. Naota sets `1` ITSELF every time it runs `grok` | `1` (set by Naota, but a value you set is kept) | Set `0` if you want the CLI to update itself. Not a good idea: Naota runs it without a screen, and an updater starting mid-turn either adds extra text to the result or writes into a read-only place. Update it yourself with `grok update`. |
| `NAOTA_GROK_TIMEOUT` | The longest one Grok Build CLI run may take, in seconds | `0` (no limit) | Empty or `0` means no limit. A CLI build that does not offer `--permission-mode` still has a 900-second safety limit: Naota cannot pass that flag, a run without a screen that stops to ask for approval would wait silently for ever, and the limit is the only thing that frees it. |
| `NAOTA_BG_MAX_WALL_S` | The longest one background run may take (Kanban, reminders, workflow steps), in seconds | `0` (no limit) | Set a number above zero to stop background work after that many seconds. You can always stop it yourself on the Work page. |
| `NAOTA_TEAM_TURN_TIMEOUT` / `NAOTA_TEAM_STEP_TIMEOUT` | The longest one reply in a Team / one step of a team job may take, in seconds | `0` (no limit) | Set a number above zero to bring back a limit (at least 30 and 60 seconds). |
| `NAOTA_BOT_MAX_IMAGES` | The most images a customer-facing bot sends with ONE reply (Zalo, Messenger, Telegram...). Kept between 1 and 20 | `4` | You need to show a customer many photos at once (a room for rent, product samples). Each image is one more message sent in your name, so do not set it higher than you need. Restart Naota after changing it. |
| `NAOTA_MAX_TOOL_ROUNDS` | The most rounds of tool calls in ONE answer of a **bot talking to customers** on an API-key engine (OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama). Kept between 1 and 120 | `30` | Your own work (your chats, the Code page, background work) does not use this limit; it uses `NAOTA_MAX_TOOL_ROUNDS_CODING` below. It is kept low so a stranger messaging a bot cannot make Naota use up hundreds of rounds of tokens. Claude Code and Codex are NOT affected; they manage their own loops. |
| `NAOTA_MAX_TOOL_ROUNDS_CODING` | The most rounds of tool calls in ONE turn of **your own work** on an API-key engine: all your chats, the Code page, and background work (tasks, loops, workflows, teams). At most 2000; `0` means no limit | `500` | The main protection against a stuck model is noticing repetition with no progress (the same call with the same result: stops at round 5; waiting for a running job: up to 30 times; an A-B-A-B cycle: stops). Long work, such as filling a hundred sheet rows or building a video, runs to the end. The name comes from when only the Code page used it. |
| `NAOTA_TOOL_LOOP_BUDGET_CHARS` | How many characters of tool results ONE turn on an API-key engine may hold. Past that, older results are cut down to their beginning while the newest stay whole | `200000` | Keeps long turns within the model's context window and stops each round costing more than the last. Raise it for models with a large window (1M tokens); lower it if a model with a small window hits its limit mid-turn. `0` switches it off. |
| `NAOTA_TOOL_RESULT_SHAPING` | Switches on the shaping of tool results before a model reads them: a large result is stored in full (encrypted), and the model gets a short view with a reference and reads the rest with `naota_query`. `0` is off; `1` is on even when your saving level is Off | on, unless you chose the Off saving level yourself | Switch it off to compare with the old behaviour. Also `mcp.result_shaping` (`"auto"`, `true`, `false`) in `settings.json` |
| `NAOTA_TOOL_RESULT_INLINE_CHARS` | A tool result up to this many characters (after indentation and empty fields are removed) is given to the model as it is; a longer one is stored and shown as a view. Kept between 2,000 and 200,000 | `8000` | Raise it for a model with a wide context window when you want fewer tool rounds. Higher means more tokens |
| `NAOTA_TOOL_RESULT_PREVIEW_CHARS` | The size of the view the model gets instead of a large result | `6000` | Rarely needs changing |
| `NAOTA_TOOL_RESULT_TTL_HOURS` | How many hours the full copy of a tool result is kept before being deleted. Kept between 1 and 336 | `24` | Raise it for work spread over several days that reads old results again |
| `NAOTA_TOOL_RESULT_STORE_MB` | The size limit of the tool result store (`tool_results.sqlite3` in the state folder). When it is full, the oldest copies go first | `256` | Lower it on a small disk |
| `NAOTA_RESULT_REPEAT_REFS` | Within one turn (any brain), a result exactly the same as before, from the same tool with the same arguments, reaches the model as a one-line reference to the copy it already has. The tool still runs. `0` is off; `1` is on even when your saving level is Off | on, unless you chose the Off saving level yourself | Switch it off to compare before and after with `tools/quality_eval.py`. Also `mcp.result_repeat_refs` (`"auto"`, `true`, `false`) in `settings.json` |
| `NAOTA_SKILL_SECTIONS` | Loads only parts of long, menu-style skills (Naota chooses the parts a request needs before loading, and loads the whole skill when in doubt). `1` switches it on for every owner chat session, `0` switches it off | about 10% of the owner's chat sessions, off at the Off saving level | Raise the share with `context_runtime.skill_sections.allocation_basis_points` (10000 = every session); add a skill you wrote with `sections: select` in its SKILL.md frontmatter, or add it to the list `context_runtime.skill_sections.skills` in `settings.json` |
| `NAOTA_BG_LEAN_PROMPT` | Background jobs (Kanban jobs, loops, reminders that do work) on an API-key engine get a short set of background rules instead of CLAUDE.md. Every rule about acting is kept; subscription engines (Claude Code, ChatGPT, Grok, Antigravity) are unchanged. `1` switches it on for every job, `0` switches it off | about 10% of background jobs, off at the Off saving level | Raise the share with `context_runtime.background_prompt.allocation_basis_points` (10000 = every job) |
| `NAOTA_QUERY_MAX_PAGES` | The most pages `naota_query` reads when it collects data from a reading tool. Kept between 1 and 500 | `200` | Lower it for a source with a strict rate limit |
| `NAOTA_SCOUT` | Switches the scout (`naota_scout`): the main model passes a data-heavy read to the background model and gets back only what was found. `0` is off | on | Switch it off if you do not want the background model called during a chat turn. Also `mcp.scout` in `settings.json` |
| `NAOTA_CODE_MODE` | Switches `naota_code`: the model writes a Python script that strings several tool calls together and only gets back what the script prints. Read-only, except for writes through a custom API connection with Full access. `0` is off | on | Also `mcp.code_mode` in `settings.json` |
| `NAOTA_CODE_MODE_MAX_CALLS` / `NAOTA_CODE_MODE_MAX_WALL_S` / `NAOTA_CODE_MODE_CPU_S` / `NAOTA_CODE_MODE_MEM_MB` | Limits on tool calls, time (seconds), CPU seconds and memory (MB) for one `naota_code` run | `40` / `120` / `30` / `1024` | Over a limit, the run stops and the model calls the tools itself as before |
| `NAOTA_CODE_MODE_MAX_WRITES` | The most write calls through a custom API connection in one `naota_code` run. `0` means scripts may not write | `10` | Also `mcp.code_mode_max_writes` in `settings.json` (0 to 200) |
| `NAOTA_CODE_MODE_WRITES_PER_10MIN` | The most script write calls per connection in 10 minutes, counting all runs | `30` | At the limit, a script's write is refused; the model can still call the tool directly |
| `NAOTA_SCOUT_MAX_WALL_S` / `NAOTA_SCOUT_MAX_PARALLEL` | The time limit of one scout run (seconds) and how many scouts may run at once on the machine | `300` / `2` | Give more time for a slow background model. If time or places run out, the main model does the reading itself as before |
| `NAOTA_RECIPES` | Switches the "recipes" of recurring jobs: after the same run on two different days, Naota fetches the data itself before the model starts. `0` is off | on | Switch it off to have the model work everything out on every run. Also `mcp.recipes`. To forget one recipe, delete its file in `<brain>/Naota/recipes/` |
| `NAOTA_KANBAN_MAX_WORKERS` | How many Kanban jobs run at the same time. Kept between 1 and 8 | `2` | Raise it on a strong VPS with a long queue; set `1` on a weak or busy machine. See [Work (Kanban)](21-kanban-work.md). |
| `NAOTA_MEMORY_INDEX_MAX` | The most characters of the memory index (`MEMORY.md`) loaded into each chat turn. Over that, Naota shortens descriptions little by little instead of dropping memories | `20000` | A very large memory costs tokens on every turn; lower this to keep it tighter. See [Second Brain](13-second-brain.md). |
| `NAOTA_WIKI_RECALL` | The `naota_wiki` tool: Naota searches `wiki/` and `sources/` through an index (the file `wiki_recall.db` in the state folder) instead of reading all of `wiki/index.md` and then every page in full. `0` switches it off | on | Switch it off if you want Naota to read the Wiki the old way. Delete `wiki_recall.db` and it is rebuilt at the next question. See [Second Brain](13-second-brain.md). |
| `NAOTA_CLAUDE_ENGINE` | (Old) The Claude engine always runs through the official Agent SDK, so this variable does nothing; setting `cli`/`sdk-loops` is ignored with a line in the log | `sdk` | Nothing to do. If the Claude engine misbehaves, it reports the error along with the server log. |
| `NAOTA_CODEX_BIN` | The full path to the `codex` program | Found automatically in PATH and the usual install places | You installed the Codex CLI somewhere Naota cannot find it. |
| `CLAUDE_CONFIG_DIR` | Claude Code's settings folder (where `.credentials.json` is). Setting it REPLACES the default completely, as in Claude Code itself | `~/.claude` | You moved Claude Code's settings folder yourself. |
| `CLAUDE_CODE_OAUTH_TOKEN` | Claude Code's long-lasting token (made with `claude setup-token`). Claude Code reads it before its own sign-in | (empty) | Usually not needed: **Link Claude** on the Models page gets the token, stores it encrypted and gives it to Claude Code. Only set it yourself if every `claude` process on the machine should share one token. |
| `NAOTA_CLAUDE_PROJECTS_DIR` | Where Naota reads Claude Code session logs to work out **Usage stats** | `~/.claude/projects` | Claude Code's logs are somewhere else. See [Usage: tokens and cost](23-usage-and-cost.md). |
| `NAOTA_CODEX_SESSIONS_DIR` | Where Naota reads Codex session logs to work out **Usage stats** | `~/.codex/sessions` | Codex's logs are somewhere else. |
| `NAOTA_YOUTUBE_PROXY` | A SEPARATE proxy used only for reading YouTube subtitles, written as `http://user:password@host:port`. Only YouTube traffic goes through it | (empty: direct) | Naota keeps saying YouTube thinks this server is a robot. The real cause is **the IP's reputation**: YouTube flags the IP ranges of server companies (AWS, Google Cloud, Azure, cheap VPSs), so the same code works at home and gets challenged on a VPS. Going through a home (residential) proxy means coming from somewhere else on the Internet. Do not use the system's `HTTPS_PROXY` for this: it sends **all** of Naota's traffic through it, model calls and MCP included, which is slow and gives data away to a third party. See [Chat](02-chat-and-voice.md). |
| `NAOTA_IMAGE_HOST_MODEL` | Fixes the "host" chat model used to call the image tool through the ChatGPT plan | empty (automatic: `gpt-5.5` when the plan has it, otherwise another model from the account's ChatGPT list) | You want one particular model. If it is empty, Naota changes model by itself when the plan answers "model is not supported". |
| `NAOTA_IMAGE_MODEL` | The model that actually makes the images | `gpt-image-2` | As above. |

Note: `NAOTA_ENABLE_USER_PLUGINS` is an advanced variable too, but it is a safety switch, so it is listed in group 3.

## The `media` block in settings.json (no screen for it)

Each brain's `attachments/` and `inbox/` folders are a **cache**, not a place to keep knowledge: images are material on the way through, and once they have been read and turned into `.md`, that is enough. So Naota clears them out by age and by size, checking every six hours. The temporary folder (where a file you paste into the chat box first lands) has its own, much shorter limit.

These rules **have no box in Settings**. To change them, open `settings.json` in the state folder (your own computer: `server/settings.json`; Docker: `/data/state/settings.json`) and change the `media` block:

```json
"media": {"enabled": true, "max_mb": 300, "max_age_days": 30, "staging_days": 3}
```

| Key | What it does | Default |
|---|---|---|
| `enabled` | `false` = nothing is ever cleared | `true` |
| `max_age_days` | Media files older than this many days are deleted. `0` or less = no age rule | `30` |
| `max_mb` | The size limit of each brain's media, in MB. `0` or less = no size rule | `300` |
| `staging_days` | The separate limit for the temporary folder in the state folder | `3` |

Restart Naota after changing it. An image that was cleared but is still used in an old conversation shows as a grey box saying the image has expired, not as a broken icon. To keep images for a long time, connect an outside store (Drive, for example) on the **Connections** page instead of leaving them with Naota.

## About ANTHROPIC_API_KEY

Naota uses the **subscription** you already pay for as its brain (Claude Code for a Claude plan, Codex for a ChatGPT plan), so you do **not** need the `ANTHROPIC_API_KEY` variable in `.env`. MCPs you installed in Claude Code are picked up automatically. If you want models through an API provider (OpenRouter, OpenAI API, Anthropic API, Google Gemini API, Groq API), type the key in the app on the **Models** page, not in `.env`. Keys entered there are encrypted before they are saved into `settings.json`. See [Models and engines](10-models-and-engines.md).

## Short .env examples

Your own computer, only changing the name and how fast it reads, everything else left alone:

```
WORKSPACE_NAME=Trợ lý của Lan
USER_NAME=Lan
TTS_RATE=+0%
```

A public deploy on a VPS, making the admin in advance and opening it to outside access:

```
NAOTA_HOST=0.0.0.0
NAOTA_ADMIN_USER=admin
NAOTA_ADMIN_PASSWORD=put-a-really-strong-password-here
OBSIDIAN_VAULT_PATH=/data/vault
NAOTA_STATE_DIR=/data/state
NAOTA_ALLOWED_HOSTS=naota.yourname.com
```

In the second example, `NAOTA_HOST=0.0.0.0` (public) makes Naota require sign-in by itself, and since `NAOTA_ADMIN_PASSWORD` is set you sign straight in with that account, so the server is never without an admin.

## Useful habits

1. Always keep `env.example` as the original to compare against. Only change `.env`.
2. A change in `.env` only works after Naota is restarted, unlike the app's Settings panel, where a change works at once.
3. If you are not sure what a variable does, leave the `#` (comment) where it is. The defaults already work well.
4. For on/off variables (`NAOTA_REQUIRE_LOGIN`, `NAOTA_SECURE_COOKIE`, `NAOTA_ENABLE_USER_PLUGINS`), on can be `1`, `true`, `yes`, `on`, and off can be `0`, `false`, `no`, `off`.
5. The `.env` file holds passwords and sensitive settings. Never put it anywhere public. On a shared machine, limit who can read it. The `.secret_key` file in the state folder needs the same care, and matters even more: losing it means losing every saved API key.
6. Plugins you install run real Python code inside the server process. Naota loads them by default but only runs the ones you have switched on; only switch a plugin on when you know where it came from, and set `NAOTA_ENABLE_USER_PLUGINS=false` if this machine should run none.

## When something goes wrong

**You changed .env but nothing happened.** You have not restarted Naota. `.env` is only read at startup. Stop the server and start it again.

**After changing the port you cannot open the app.** Your browser is still on the old port. With `NAOTA_PORT=8080`, open `http://localhost:8080`, not `7777`.

**The right password keeps sending you back to the sign-in page.** Most likely you switched on `NAOTA_SECURE_COOKIE=1` while you are really browsing over HTTP (not HTTPS). A Secure cookie is only sent over HTTPS, so the browser cannot keep the session. Delete that line or switch it off, then restart.

**Everything answers 403 "host not allowed".** You reached Naota through a domain that is not on the allowed list, and no password is set. Add the domain to `NAOTA_ALLOWED_HOSTS` (or enter it in Preferences → Web address & SSL), or simply set a password.

**A plugin is switched on in the app but still does not run.** Look in `.env` for `NAOTA_ENABLE_USER_PLUGINS=false`: if it is there, remove it (or set `true`) and restart. The app also says so when you switch on a plugin that is blocked.

**You set the workspace name in .env but the app shows a different one.** The app prefers the name saved in Settings over `WORKSPACE_NAME`. Change the name in the app's Settings panel, or clear the saved name so the app uses the `.env` value.

**You pointed OBSIDIAN_VAULT_PATH at a real vault and Naota sees no data.** Check that the path is right and that Naota may read the folder. On Docker, the volume must be mounted at the path you gave. After fixing it, restart and rebuild the graph (see [Knowledge graph](03-knowledge-graph.md)).

**After restoring a backup, every API key is empty.** You copied `settings.json` without the `.secret_key` from the same folder. They cannot be recovered; type the keys again on the Models and My channels pages.

Still stuck? Read [Troubleshooting and FAQ](17-troubleshooting.md).

## See also

- [Getting started and first setup](01-getting-started.md) - installing Naota the first time.
- [Security and accounts](14-security-and-accounts.md) - sign-in, 2FA and the security switches.
- [Branding and custom domains](15-branding-and-domains.md) - your own domain and HTTPS.
- [Models and engines](10-models-and-engines.md) - API keys and engines, set in the app.
- [Plugins](20-plugins.md) - what `NAOTA_ENABLE_USER_PLUGINS` controls.
- [Usage: tokens and cost](23-usage-and-cost.md) - where the session logs are read for Usage.
