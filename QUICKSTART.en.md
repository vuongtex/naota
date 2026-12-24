# NAOTA - Quick start

***English** · [Tiếng Việt](QUICKSTART.md) · [简体中文](docs/i18n/zh/QUICKSTART.md) · [Español](docs/i18n/es/QUICKSTART.md) · [日本語](docs/i18n/ja/QUICKSTART.md) · [हिन्दी](docs/i18n/hi/QUICKSTART.md) · [Português](docs/i18n/pt-BR/QUICKSTART.md) · [한국어](docs/i18n/ko/QUICKSTART.md) · [Русский](docs/i18n/ru/QUICKSTART.md) · [Deutsch](docs/i18n/de/QUICKSTART.md) · [Français](docs/i18n/fr/QUICKSTART.md) · [Bahasa Indonesia](docs/i18n/id/QUICKSTART.md)*

This page takes you from nothing to a working NAOTA in a few minutes. Every feature has its own guide in [docs/en/](docs/en/README.md).

## Personal computer (Windows, macOS) - download the installer

On a computer you use every day, NAOTA installs like a normal app. You run one file, and from then on a NAOTA icon opens it. The installer looks at what the machine already has (Git, Python, Node, the AI brains) and adds only what is missing.

- **Windows 10/11:** get [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe), double-click it and keep pressing Next. Each install step appears inside the Setup window, with no extra black window, and the whole thing takes a few minutes. At the end you have a NAOTA icon on the Desktop and in the Start menu.
- **macOS 11 or newer:** open **Terminal** (from Launchpad, type Terminal), paste the line below and press Enter. macOS shows no warning for an app installed this way:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  The script downloads NAOTA, puts **NAOTA** in **Applications** and finishes the install in that Terminal window. It may ask once for a NAOTA admin account and for your Mac password. Then start NAOTA from Launchpad.

  You can also use a file: get [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), open it, drag **NAOTA** into **Applications** and start it from Launchpad. The app has no Apple Developer ID signature yet, so macOS refuses the first launch; see the "blocked" notes below to let it through.

The icon opens NAOTA in a window of its own, without an address bar. NAOTA also starts by itself when the computer starts, and the **Update** button inside the app works as on any other install. Your data is kept in the `Naota` folder inside your user folder, and removing the app leaves that folder in place.

**Windows: the way without a warning screen (recommended).** The Windows installer has no code signature yet, so a browser blocks it the first time you download it. A one-line command fetches the same installer, NAOTA logo included, without the block. Press Start, type `PowerShell`, open it, paste this line and press Enter:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

When a browser download was blocked:
- Edge or Chrome says "Naota-Setup.exe isn't commonly downloaded" and keeps nothing: in the Downloads list, point at that line, press the three dots, pick **Keep**, then **Show more** and **Keep anyway**.
- Windows says "Windows protected your PC": press **More info**, then **Run anyway**.
- The antivirus removes the file, or Windows blocks it and offers no **Run anyway** (Smart App Control is on): skip the .exe. Install [Git](https://git-scm.com/download/win), open PowerShell, paste this line and press Enter. Once it finishes, NAOTA is at http://localhost:7777 and starts with the computer:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS refuses to open the app: open **System Settings → Privacy & Security**, scroll to the bottom, press **Open Anyway**, and start NAOTA again.

## Option 1 - A Hostinger VPS with Docker Manager (one click)

> 🛒 **No VPS yet?** [A Hostinger VPS is available here](https://www.hostinger.com?REFERRALCODE=VUONGTEX). It ships with Docker Manager, which installs NAOTA in one click. When the VPS is ready, follow the steps below.

1. In hPanel, go to VPS → **Docker Manager** → **Compose** → **Compose from URL**.
2. Paste this address:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (Optional, for a domain with HTTPS) put this in the **Environment** box:
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (The hostname is listed under hPanel → VPS, for example `naota.srv1234567.hstgr.cloud`.)
4. Press **Deploy** and give it 1 to 3 minutes. The **Open** button (or `https://<DOMAIN_NAME>`) then opens the app.
5. The first screen asks you to make an admin account. After that, sign Claude Code in once from the container terminal: `claude auth login --claudeai`.

On a VPS with **Ubuntu 26**, or a plain system without Hostinger's Traefik, paste the same address and leave `DOMAIN_NAME` empty if you like. **Open** then sends you to `https://naota.srvXXXX.hstgr.cloud` or `https://srvXXXX.hstgr.cloud`, and **Settings → General → Domain & SSL** tells you when that address is live. The `naota-gateway` container in the stack gets an HTTPS certificate for `DOMAIN_NAME` as long as ports 80 and 443 are free, so open both in the firewall.

Updating: press **Update now** on the Changelog page of the app, or **Redeploy** in Docker Manager (the image is `:latest` with `pull_policy: always`). The brain's data stays in its volume either way.

## Option 2 - Docker on any computer or VPS

> 🛒 **Looking for a VPS?** This option also runs on a [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```
docker compose -f docker-compose.yml up -d
```
Then open http://localhost:7777. Add `-f docker-compose.https.yml` to the command for HTTPS through Caddy.

## Option 3 - Straight on Windows, without Docker

1. Install Python 3.12 and Node 22.
2. Run `setup.bat` once in the project folder. It makes the .venv, installs the dependencies and also installs the two CLI engines, Claude Code and Codex.
3. Run `start-naota.bat` to start NAOTA in the background, and `stop-naota.bat` to stop it.
4. Go to http://localhost:7777 in a browser.

## After it starts

- **Choose an engine and a model** on the **Models** page (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Connect your data** (POS, ads, calendar, Zalo...) on the **Connections** page, so reports use real numbers. See [docs/09](docs/en/09-connections-and-business-data.md).
- **Back up the brain to GitHub** on the **Memory** page, so no data is lost. See [docs/18](docs/en/18-github-backup.md).
- **Keep an eye on token use** in the **Usage** tab of **Settings**. See [docs/23](docs/en/23-usage-and-cost.md).

## All the guides

[docs/en/README.md](docs/en/README.md) lists one guide per feature: chat and voice, the knowledge graph, skills, agents, workflows, recurring jobs, Kanban, self-learning, connections, Telegram, Zalo, plugins, security, backup and more. The Vietnamese guides are in [docs/README.md](docs/README.md).

## Frequent problems

- **The Update button does nothing on Hostinger.** It relies on the `naota-watchtower` container, which comes in the stack. If the stack says "Partially running", read that container's log. If it cannot be fixed, update with **Redeploy** in Docker Manager.
- **ChatGPT/Codex answers "model not supported".** Choose a Codex model on the Models page, such as `gpt-5.5`. `gpt-5-mini` and `gpt-4o` are API models, and a Codex account cannot run them.
- Anything else: [docs/17 - Troubleshooting](docs/en/17-troubleshooting.md).
