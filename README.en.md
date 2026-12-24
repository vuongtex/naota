<div align="center">

<img src="dashboard/logo.svg" width="88" alt="NAOTA logo">

# NAOTA

### An AI that works for you, on your own machine. You pick the brain. Your notes and memory stay yours.

Made by **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

Built by Hoàng Ngọc Vương; code written with AI (Claude). It includes some open-source code used as its licences allow, listed in [LICENSE](LICENSE).

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<strong>🌐 Available in 12 languages</strong><br><br>
<img src="docs/assets/flags/gb.svg" alt="English" title="English" width="30">
<a href="docs/i18n/vi/README.md" title="Tiếng Việt"><img src="docs/assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="docs/i18n/zh/README.md" title="简体中文"><img src="docs/assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="docs/i18n/es/README.md" title="Español"><img src="docs/assets/flags/es.svg" alt="Español" width="30"></a>
<a href="docs/i18n/ja/README.md" title="日本語"><img src="docs/assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="docs/i18n/hi/README.md" title="हिन्दी"><img src="docs/assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="docs/i18n/pt-BR/README.md" title="Português"><img src="docs/assets/flags/br.svg" alt="Português" width="30"></a>
<a href="docs/i18n/ko/README.md" title="한국어"><img src="docs/assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="docs/i18n/ru/README.md" title="Русский"><img src="docs/assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="docs/i18n/de/README.md" title="Deutsch"><img src="docs/assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="docs/i18n/fr/README.md" title="Français"><img src="docs/assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="docs/i18n/id/README.md" title="Bahasa Indonesia"><img src="docs/assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

🇬🇧 **English** · [🇻🇳 Tiếng Việt](docs/i18n/vi/README.md) · [🇨🇳 简体中文](docs/i18n/zh/README.md) · [🇪🇸 Español](docs/i18n/es/README.md) · [🇯🇵 日本語](docs/i18n/ja/README.md) · [🇮🇳 हिन्दी](docs/i18n/hi/README.md) · [🇧🇷 Português](docs/i18n/pt-BR/README.md) · [🇰🇷 한국어](docs/i18n/ko/README.md) · [🇷🇺 Русский](docs/i18n/ru/README.md) · [🇩🇪 Deutsch](docs/i18n/de/README.md) · [🇫🇷 Français](docs/i18n/fr/README.md) · [🇮🇩 Bahasa Indonesia](docs/i18n/id/README.md) · [🌍 Help translate](CONTRIBUTING.md#translations)

</div>

## Install it

Pick the line for your machine and paste it into a terminal. That one line does the whole job.

| Your machine | Paste this |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux or macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Prefer not to type? Open Claude Code or Codex, give it the link to this repo, and say *"install NAOTA for me"*. It runs the same line.

When it finishes, open **http://localhost:7777**. The installer brings in Python, a `.env` file and four brains that run on plans you may already pay for: `claude`, `codex`, `agy` and `grok`. You sign in to each one on the **Models** page. No more commands.

Want a normal app icon instead? The desktop installers for Windows and macOS are in [QUICKSTART.en.md](QUICKSTART.en.md).

> **Good to know:** Added a new CLI while NAOTA was already running? **Restart Naota.** A running program only knows the PATH it started with, so it will not find the new CLI until it starts again.

![A terminal plays the one-line install: Python, four subscription brains and a .env go in, then NAOTA says it is live at http://localhost:7777](docs/assets/diagrams/install-terminal.svg)

## What NAOTA is

NAOTA is not a chat box. It is an AI that gets work done. It reads and writes files. It calls your connected services. It runs skills. It takes jobs that run in the background, and it can put things on a schedule.

You use it from one dashboard. You can type or talk. Behind it sits a **Second Brain**: a folder of notes, memory and wiki pages that grows each time you use it.

Three ideas run through everything:

- **You choose the brain, and you can change it any day.** Use a Claude, ChatGPT, Grok or Google plan you already have, or just an API key.
- **The skills belong to NAOTA, not to the model.** Every brain gets the same tools. Switching costs you nothing.
- **Real numbers only.** Connect your sales app, ads, calendar or email, and NAOTA reports from them. If a source is not connected, it says so instead of guessing.

![A chat message enters NAOTA, which chooses the lightest way to finish it: a plain answer, a queued task, a new agent, a workflow, a reminder or a loop](docs/assets/diagrams/chat-to-action.svg)

## Your work stays yours

Most AI apps keep what you build inside them. Your chats, the memory about you, your custom instructions and your automations all live on their servers. When a better model shows up somewhere else, you start again from zero. When prices go up or a model is retired, you have nowhere to go.

NAOTA flips this. You rent the model. You own the brain. Everything you build is a file on your own disk:

| What you build up | Where it is kept | Kind of file |
|---|---|---|
| Chat history | `conversations.db` on your machine or VPS, shared by every brain | SQLite with full-text search |
| Memory about you | `memory/` inside your brain: `MEMORY.md` plus one file per fact | Markdown |
| Knowledge | the Wiki and Sources folders of your brain | Markdown that Obsidian can open |
| Skills | `skills/<name>/SKILL.md` | Markdown |
| Agents and workflows | `agents/*.md` and `workflows/*.md` | Markdown with front matter |
| Loops and reminders | `Naota/loops/*.md` and `Naota/reminders.json` | Markdown and JSON |

What you get from that:

- **A new model comes out? Switch on the Models page and carry on.** The new brain reads the same memory and runs the same skills, agents and workflows.
- **Mix brains.** A strong model for chat, a cheaper one for background jobs, a local Ollama model for private notes. All of them work on one brain.
- **You can read it without NAOTA.** It is plain markdown. If NAOTA vanished tomorrow, your notes would still be there.
- **Every change can be undone.** Each learning pass is a git commit. The whole brain can sync to your own private GitHub repo, so your laptop and your VPS share it.
- **No NAOTA cloud in the middle.** A request goes only to the model provider you picked. With a local Ollama model, nothing leaves your machine.

## Brains you can plug in

NAOTA works with **15 providers** today. You choose on the **Models** page.

![The NAOTA core sits in the middle with its tools around it: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Brains plug in one after another and every tool stays on](docs/assets/diagrams/swappable-brain.svg)

**On a plan you already pay for** (no API key to buy):

- **Claude Code**: your Claude plan, or an Anthropic API key if you prefer.
- **ChatGPT through Codex**: your ChatGPT plan.
- **Grok Build**: your SuperGrok or X Premium+ plan.
- **Antigravity CLI**: your Google plan, with the same model list as the Antigravity IDE, Claude models included.

**With an API key:** OpenRouter (hundreds of models behind one key), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek and Ollama Cloud.

**Other ways in:** Ollama on your own machine (free), any endpoint that speaks the OpenAI or Anthropic format, and Muse by Meta through Muse Gateway (an unofficial route that uses a pasted cookie).

Every brain can use your connections, read and write your brain, run skills, queue jobs, and create agents, workflows, loops and reminders. API brains get a real shell and web search through NAOTA's own tools. The CLI brains add their native shell, web tools and parallel sub-agents, and they can pick up an earlier session.

> ⚠️ **Before you let a subscription run jobs all day.** Anthropic sells Claude Pro and Max for normal personal use. Non-stop background work (loops, reminders, task queues, chatbots), running on a VPS, or several people on one account go beyond that. The account could be locked, though no NAOTA user has reported it so far. If it happens to you, please tell us through [Issues](https://github.com/vuongtex/naota/issues/new/choose). NAOTA does not read your login token; it runs the real `claude` program. That still does not make 24/7 use allowed. For peace of mind, switch Claude Code to an **API key** on the Models page, or send background work to another provider. The same care applies to the xAI plan. See `server/claude_auth.py`.

## What it does

![A knowledge graph fills in: notes and links appear one at a time as the Second Brain grows from a few notes to over a thousand](docs/assets/diagrams/second-brain-grows.svg)

**Talk to it**

- Speak and it answers out loud, hands free. Edge TTS is free and on by default; OpenAI and ElevenLabs voices also work.
- Chats are saved, can be reopened, and can be searched word by word. Long chats get summarised instead of cut off.
- Reach the same NAOTA from the web dashboard, Telegram, Slack, WhatsApp, Zalo or a terminal ([Slack and WhatsApp setup](docs/en/29-slack-whatsapp.md)).
- It replies in whatever language you write in. The screens come in English and Vietnamese.

**Remember things**

- Your brain is a markdown folder with long-term memory, a Wiki and raw Sources. Obsidian can open it.
- A knowledge graph shows how your notes link through `[[wikilink]]`. It works offline.
- After each chat, NAOTA writes down what is worth keeping: memories, wiki pages, skills. Each pass is a git commit, so one tap undoes it.
- Back up every brain to a private GitHub repo, both ways.

**Work while you are away**

- **Tasks**: describe a goal in plain words. The AI writes it up, picks who does it, runs it in the background and only asks you when something is off.
- **Loops and reminders**: jobs on a timer, at a set time, or on a cron schedule. Each one checks its own result.
- **Agents and workflows**: helpers with their own memory, chained into steps that check each other.
- **Chatbots**: put an agent in front of your customers on Telegram, Slack, WhatsApp, Lark or Zalo. Their chats land in one inbox, and you can take over any time.

**Connect your tools**

- A store of connections. One service can hold several accounts, each with its own permission level, and NAOTA blocks anything above that level.
- Add know-how as a skill, or a real Python tool as a plugin. Every brain can use both.
- Make images with the ChatGPT plan you are signed in to.
- See tokens and cost per day and per provider, with your own chats kept apart from background work.

![A task board at night: cards move from Queued to Running to Review to Done on their own, and a report reaches Telegram by morning](docs/assets/diagrams/background-work.svg)

**How the parts fit**

```mermaid
flowchart TB
    In["You: dashboard, voice, Telegram, Zalo, CLI"] --> Core["NAOTA server (FastAPI)"]
    Jobs["Tasks, loops, reminders"] --> Core
    Core --> Pick{"Which brain?"}
    Pick --> Plans["Plan CLIs: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["API brains: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: one toolbox for every brain"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: memory, wiki, sources")]
    Hub --> Apps["Your services: sales, ads, calendar, email"]
```

The server lives in `server/`. The dashboard is plain HTML, CSS and JavaScript in `dashboard/`, with no build step, so it stays light on a small VPS. Screen text sits in `dashboard/i18n/`. Each brain is a folder in `brains/<brain name>/`.

## Other ways to install

> 🔒 The AI brain has **full rights** on the machine it runs on. So when NAOTA is reachable from the internet (Docker, VPS, Hostinger), it **always asks for a login**. The first screen asks you to create an account or sign in.

### Hostinger Docker Manager: your own domain and HTTPS in one click

> 🛒 **No VPS yet?** [Get a Hostinger VPS here](https://www.hostinger.com?REFERRALCODE=VUONGTEX). It comes with Docker Manager, so NAOTA goes on in one click.

On the VPS, open **Docker Manager → Compose → URL**, paste this link and press **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

The **Environment** box needs three fields: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD`. You can add `NAOTA_AUTO_UPDATE=true` if you want NAOTA to update itself each day.

`DOMAIN_NAME` lets Hostinger's Traefik give you HTTPS:

- **Free address:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Find the hostname in hPanel → VPS, for example `naota.srv1234567.hstgr.cloud`.
- **Your own domain:** `DOMAIN_NAME=example.com`, then point an A record at the VPS IP.

Give it one to three minutes for the certificate, then open `https://<DOMAIN_NAME>`. A plain Ubuntu VPS with no Traefik can use the same link: the bundled `naota-gateway` (Caddy) gets the certificate itself when ports 80 and 443 are free.

Do these three things once:

1. **Make the image public:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Create the admin:** fill in `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD`, or open the app right after deploying and make one. Until an admin exists, whoever opens the link first can create it. Then turn on 2FA ([Security and accounts](docs/en/14-security-and-accounts.md)).
3. **Connect a brain:** open the **Models** page and sign in.

More help: [DEPLOY.en.md](DEPLOY.en.md).


### Docker on any VPS, nothing to clone

> 🛒 **Need a VPS?** A [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) works for this too.

```bash
# Needs Docker. No Docker yet?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # optional: sign in to Claude once
docker compose up -d                                          # pull the image and start
```

Open `http://<vps-ip>:7777` and set the admin name and password straight away (8 characters or more). You can also set `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD` ahead of time. Then turn on 2FA.

No domain but want to reach it from outside? Run `docker compose --profile tunnel up -d`, then `docker compose logs tunnel | grep trycloudflare` shows an HTTPS link.


### Linux or macOS without Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

The script installs Python, Node and the CLI brains, makes a venv, sets NAOTA to start with the machine, and prints the address to open.

🍎 **On a Mac, open it like an app:** double-click `NAOTA.app` (or `Start NAOTA.command`). `./install.sh` also makes NAOTA start when you log in and open the dashboard. To stop that: `./bin/naota-autostart.sh uninstall`. More in [bin/README.md](bin/README.md).


### Windows, on your own PC

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` does everything in one go: Python, the venv and libraries, the four plan brains (`claude`, `codex`, `agy`, `grok`), the `.env` file, freeing port 7777 and starting the server. At the end it shows a table of which brains are ready. If your PC has no `winget`, install Python 3.12 (tick "Add python.exe to PATH") and Node.js LTS yourself, then run it again.

```
Start with a window and a live log:  setup.bat
Start quietly after that:            start-naota.vbs   (log in server\naota.log)
Stop:                                stop-naota.bat
Dashboard:                           http://localhost:7777
```

🪟 **Open it like an app:** after the first run, double-click **`NAOTA.bat`**. The server starts out of sight and the dashboard opens in **its own window** with its own taskbar button. The installer also makes NAOTA start when you log in. To stop that, run `naota-autostart.bat uninstall` or use the button in Settings.


### More than one NAOTA on the same VPS

Each copy keeps its own brains, settings and accounts. Only three values change from one copy to the next: `NAOTA_NAME`, `NAOTA_HOST_PORT` and `DOMAIN_NAME`.

- **Hostinger:** deploy `docker-compose.hostinger.yml` again as a new stack and fill in those three.
- **Your own VPS:** start the shared proxy `docker-compose.proxy.yml` once for the whole machine. Then give each copy its own folder with `docker-compose.multi.yml`. The proxy finds new copies and gets their SSL on its own.
- **Without Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

The full walk-through is in [DEPLOY.en.md](DEPLOY.en.md).


## First steps after install

The first time you open NAOTA, a short setup guide walks you through four steps, in your browser's language:

1. **Admin account.** Required on a public server, so strangers stay out.
2. **Pick a brain.** Sign in once with a plan, or paste an API key. The Claude Code card has a **Powered by** switch: your signed-in plan, or an Anthropic API key.
3. **Pick a model.** You can change provider later and keep every feature.
4. **Add connections** if you like. Open **Connections**, choose a service, then paste a key or scan a QR code. From then on NAOTA reports real numbers from it.

## Finding your way around

The pages you open most sit at the top of the left side, and **6 groups** follow below. The less common ones (Saved logins, Shared links) wait under **Advanced** at the end. To set it up your way, press **Arrange menu** at the bottom: drag to move a page, press the eye to hide or show it. Each page has a guide in [docs/en/](docs/en/README.md).

| Group | Pages in it | Read more |
|---|---|---|
| Daily (at the top) | Brain map, Chat, Chatbots, Tasks | [Chat and voice](docs/en/02-chat-and-voice.md) · [Knowledge graph](docs/en/03-knowledge-graph.md) · [Sessions](docs/en/04-sessions.md) · [Chatbots](docs/en/25-chatbots.md) · [Customer conversations](docs/en/28-customer-conversations.md) · [Tasks](docs/en/21-kanban-work.md) · [Recurring jobs and reminders](docs/en/08-recurring-jobs.md) |
| **Your team** | Assistants, Team chats, Know-how, Office | [Agents and workflows](docs/en/07-agents-and-workflows.md) · [Skills](docs/en/06-skills.md) |
| **Knowledge** | Documents, Memory | [Files](docs/en/05-file-manager.md) · [Self-learning](docs/en/22-self-learning.md) |
| **Connections** | Connections, My channels, Naota Store, Plugins, Integrations | [Connections and business data](docs/en/09-connections-and-business-data.md) · [Telegram](docs/en/11-telegram.md) · [Zalo](docs/en/12-zalo-agent-mcp.md) · [Plugins](docs/en/20-plugins.md) |
| **Tools** | Web browser, Command line | [Browser](docs/en/38-browser.md) · [Terminal](docs/en/27-code-terminal.md) |
| **Setup** | Models, Preferences, My account | [Models and engines](docs/en/10-models-and-engines.md) · [Getting started](docs/en/01-getting-started.md) · [Security and accounts](docs/en/14-security-and-accounts.md) · [Usage and cost](docs/en/23-usage-and-cost.md) · [NAOTA CLI](docs/en/24-cli.md) |
| **Advanced** | Saved logins, Shared links | [Login vault](docs/en/33-login-vault.md) |

Also worth a look: [Second Brain: memory, Wiki and INGEST](docs/en/13-second-brain.md) · [GitHub backup](docs/en/18-github-backup.md) · [Tasks and Dataview in notes](docs/en/19-tasks-and-dataview.md) · [Branding and your own domain](docs/en/15-branding-and-domains.md) · [Troubleshooting](docs/en/17-troubleshooting.md)

Some things to try on day one:

- **Ask about numbers:** *"How are sales today next to yesterday?"* NAOTA asks the right connection and answers with real figures and a suggestion or two.
- **Feed it a file:** drop in a document or a note. NAOTA sums it up, pulls out the key points, adds them to the Wiki and suggests next steps.
- **Hand over a job:** on **Tasks**, press **Give Naota a task** and write something like *"sum up this week's sales, find slow stock, draft three posts to move it"*. It plans the work, runs it and reports back.
- **Set a reminder:** *"every weekday at 8:30, remind me to check the ad budget"*. Say it in chat; you will find it in the recurring list on the Tasks page.
- **Use your voice:** press the mic, or turn on hands-free, and just talk.

## Settings in .env

NAOTA runs with every line left empty. Copy `env.example` to `.env` and add only what you need. Every variable is explained in [docs/en/16-env-configuration.md](docs/en/16-env-configuration.md).

| Variable | What it does | Default |
|---|---|---|
| `NAOTA_HOST` | Address to listen on. `127.0.0.1` = this machine only, `0.0.0.0` = open to the network | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` or `0` to force the login on or off (by default it is on when the server is public) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Create the admin when you deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Extra host names to accept (guards against CSRF and DNS rebinding) | localhost + your domain |
| `NAOTA_STATE_DIR` | Where settings, sessions and the encryption key are kept | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | The folder that holds every brain | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` turns off plugins you added yourself (they run real Python in the server) | *(on)* |
| `TTS_VOICE` / `TTS_RATE` | Which Edge TTS voice speaks, and how fast | `en-US-EmmaMultilingualNeural` / `+5%` |

## Keeping it safe

- On a public server, nothing works until you log in, because the brain has full rights on the machine.
- 2FA with an authenticator app, limits on failed logins, passwords of 8 characters or more, `Secure` cookies under HTTPS, and sessions that end after 30 days.
- Write requests from an unknown origin are refused (CSRF and DNS rebinding protection).
- API keys, OAuth tokens and bot tokens in `settings.json` are encrypted with a key unique to the machine.
- Plugins you add load by default, but each one stays off until you switch it on in the app. `NAOTA_ENABLE_USER_PLUGINS=false` turns them all off.
- Permission levels on connections are enforced by NAOTA itself, not left to the model. A read-only account cannot send, pay or post.

Found a security hole? Please follow [SECURITY.md](SECURITY.md) rather than opening a public issue.

## Updates

In the app, press the version number at the bottom of the left side to open **Releases**, then press **Update right away**. You see a progress bar, and you can roll back if the new version has a problem. On a VPS: `cd naota && ./update.sh` pulls the new image and restarts. Your data in the volumes stays.

## When something goes wrong

| What you see | What to do |
|---|---|
| The Models page says a CLI is missing, but you installed it | **Restart NAOTA.** The running program still has its old PATH. |
| Port 7777 is busy and the new version will not start | Stop the old one first (`stop-naota.bat`, or end its process), then start again. |
| Hostinger cannot pull the image | Make the GHCR package **Public** and wait for the GitHub build to finish. |
| A brain says it is not signed in | Go to **Models**, open that provider's card and sign in. |

More fixes in [docs/en/17-troubleshooting.md](docs/en/17-troubleshooting.md).

## What is in this repo

```
naota/
├── server/          # The backend: brains, connections, background jobs, channels, memory
├── dashboard/       # The screens (plain JavaScript, no build step)
│   └── i18n/        # Screen text, one JSON file per language
├── brains/          # Every Second Brain (the first one is brains/Brain Default)
├── system/          # Shipped with the app: built-in plugins, system skills, the connection list
├── docs/            # Guides: English in docs/en/, translations in docs/i18n/
├── tests/           # Python and JavaScript tests (python tests/run.py)
├── install.sh, install.ps1, update.sh   # install and update scripts
├── Dockerfile, docker-compose*.yml      # the container setup
└── CLAUDE.md        # The system prompt NAOTA runs on
```

## Languages

| Part | Languages |
|---|---|
| **NAOTA's replies** | Any language. It answers in the language you write in, or the one you set in Preferences |
| **Screens and server messages** | 🇬🇧 English · 🇻🇳 Tiếng Việt, chosen per device until you pick one |
| **Connection list, plugins, starter files of a new brain** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **This page and the quick start** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Full guides** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

A new language needs data, not code: one entry in `server/lang_registry.py` and one `dashboard/i18n/<code>.json`, plus `system/mcp-catalog.<code>.json` if you want. Anything not yet translated shows in English. Want to help? See [CONTRIBUTING.md](CONTRIBUTING.md#translations).

## Helping out

Bug reports, ideas, translations and pull requests are welcome, in English or Vietnamese.

- [CONTRIBUTING.md](CONTRIBUTING.md): set up a dev copy, run the tests (`python tests/run.py`), follow the code style.
- [ARCHITECTURE.md](ARCHITECTURE.md): how the parts connect, with a map of the server modules.
- [Issue forms](https://github.com/vuongtex/naota/issues/new/choose): report a bug, ask for a feature, offer a translation.

Please keep to the [Code of Conduct](CODE_OF_CONDUCT.md), and report security problems privately as [SECURITY.md](SECURITY.md) explains.

If NAOTA helps you, a ⭐ on the repo helps others find it.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## License

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). All rights reserved. Members of the NAOTA community may download, install and use NAOTA for free. See [LICENSE](LICENSE).

NAOTA talks to brains and tools made by others: [Claude Code](https://claude.com/claude-code) and the [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) from Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) from OpenAI, [Grok Build](https://x.ai) from xAI, [Antigravity](https://antigravity.google) from Google, and the APIs of [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) and [Ollama](https://ollama.com). Every connection runs on the [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Made with ☕ in Vietnam by <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
