# Getting started: the first-run setup

*[Tiếng Việt](../01-bat-dau-thiet-lap.md) · **English***

This page follows you from the very first time you open Naota until it is ready to talk: making an admin account, choosing the AI provider that serves as its "brain", picking a model, and reading the system status on the Preferences page.

## The big picture

NAOTA is an AI layer that runs your work, installed on your own computer or on a VPS. Its brain is whatever AI provider you plug in: Claude Code, ChatGPT (through Codex), Antigravity CLI, OpenRouter, OpenAI API, Anthropic API, Google Gemini, Groq or Ollama Cloud. The first-run wizard **ticks** Claude Code for you because it is the recommended one, but Naota is not tied to any provider.

To be usable, Naota needs three things:

1. An admin account, so strangers stay out (a must when it runs in public on a VPS).
2. An AI provider that is signed in, or has an API key pasted in.
3. A main model that answers your conversations.

The first time you open the app, a wizard guides you through exactly these three. You can change all of it later on the management pages.

## Where to open it

- On your own computer, go to `http://localhost:7777` in a browser (7777 is the default port).
- On a VPS or with Docker, use the address your provider gave you, for example `http://<vps-ip>:7777`, or an HTTPS address such as `https://<app>.<vps>.hstgr.cloud`.

After setup, the related pages are in the rail on the left. The rail is split into groups, and **you must open a group to see what is inside it**:

| Group | Entry | What it is for |
|---|---|---|
| Setup | **Models** | Changing the main model, signing providers in and out (see [Models & engines](../10-models-va-engine.md)) |
| Setup | **Preferences** | Holds five tabs: Basics, Speech, Avatar, Amount used, Updates |
| Advanced | **Shared links** | Seeing, copying and cancelling public links |
| Setup | **My account** | Changing the password, signing out, turning login off (see [Security & accounts](../14-bao-mat-tai-khoan.md)) |

## The setup, one step at a time

### Step 1: open the app and meet the wizard

Go to `http://localhost:7777` (or your VPS address). On a first run with no account yet, Naota shows a **Welcome to Naota** window with numbered sections.

On your own computer (localhost), the password is optional and can stay empty. When Naota runs in public (VPS/Docker), it insists on a username and password before letting you in, and shows this under the button: "Set a username and password (at least 8 characters) to protect Naota on a public server. Once inside, turning on 2FA is recommended."

### Step 2: name your workspace

In **1. Workspace**, type a name in the **Shown name** box, such as your shop's name or your own. If you leave it empty, Naota uses "NAOTA". It is only a label and you can change it whenever you like.

### Step 3: make the admin account

In **2. The admin account**:

1. Type a username in the **Login name** box (it suggests `admin`).
2. Type a password in the **Password** box, at least 8 characters long.
3. If Naota runs in public, do this **as soon as it is deployed**, then switch on two-factor authentication (2FA) on the **My account** page (see "Public server: make the admin early and switch on 2FA" below).

On your own computer, an empty password means Naota makes no account, and anyone who can open the link on that computer can use it. Only do this if nobody else uses the machine.

### Step 4: choose the AI provider (the brain)

In **3. AI provider (brain)**, choose one of three cards:

| Card | What the card says | What you need |
|---|---|---|
| **🧠 Claude Code** (ticked already) | "Sign in with a Claude subscription → full MCP, skills, file read/write, self-improvement loops. The strongest, most complete option." | One sign-in with a Claude subscription (no API key) |
| **💬 ChatGPT (subscription)** | "Sign in with ChatGPT Plus/Pro (through Codex) → still reaches every Naota MCP." | Signing in to ChatGPT on the Models page |
| **🌐 OpenRouter** | "Many cheap models in one place, still with full Naota MCP + skills + brain file access. Only needs an API key - no sign-in." | An OpenRouter API key (paste it now, or later on Models) |

Whichever you choose, Naota can do everything: all three reach the connection store (MCP), read and write files in the brain, run skills, queue work and set up loops. The one difference is **running shell commands**, which only the CLI engines (Claude Code, Codex, Antigravity CLI) do. The wizard keeps it short with three cards; the **Models** page also offers OpenAI API, Google Gemini, Anthropic API, Groq and Ollama, and you can switch any time.

If you choose **OpenRouter**, an **OpenRouter API key** box appears. Paste the key now, or leave it empty and add it later on the Models page. Under the cards, a hint line changes with your choice; for ChatGPT, for example, it says "Once inside: **Models** → sign in to ChatGPT".

The last section is **4. Local time**, already filled in from the timezone of the device you are using. Naota uses it to know what today, yesterday and tomorrow are, to time reminders, and to choose date ranges when it fetches report figures. A VPS clock is usually on UTC, so make sure this box matches where you really live. The line below shows the current time there so you can compare.

Press **Start using Naota →** to save and go in. The wizard also picks a default model for your provider: `sonnet` for Claude Code, `gpt-5.5` for ChatGPT, `openai/gpt-4o-mini` for OpenRouter. You can change it on the Models page at any time.

### Step 5: connect Claude as the brain

If you picked Claude Code, this step matters. The wizard only remembers which provider you chose; Claude itself is connected on the **Models** page (**Setup** group):

1. Open **Models** in the left rail.
2. Find the **Claude Code** card. It begins at "○ Not logged in".
3. Type a name in the **Account name** box so you never mix it up later, then press **Link Claude**. Naota runs `claude setup-token` for you.
4. Naota shows a link. Open it in a new tab and sign in at claude.ai.
5. If the page then gives you a code, paste it into the **Drop the code you got here** box and press **Send the code**. On a computer with a browser there may be no code at all: just go back to Naota and the card finishes on its own within a few seconds.
6. When it is done, Naota stores the token (encrypted) and the card says "● Linked".

You do not need an API key. The token is valid for **one year** (set by Anthropic) and, unlike the old sign-in, never logs you out in the middle of work. Near the end Naota reminds you in the bell; press **Make a new token** on the card and sign in once more for another year. This also works on a VPS without a screen.

Already made a token elsewhere with `claude setup-token` (it starts with `sk-ant-oat01-`)? Press the small **Paste the token** button, paste it and press **Save the token**. On **Windows** the automatic way is not offered: open a terminal, run `claude setup-token`, and paste the token into the card this way.

While the card is not connected, **↻ Look again** reloads its status. **Unlink** unlinks Claude from Naota and forgets the token. Running `claude auth login --claudeai` in the server terminal still works as a fallback, but that is the old sign-in, which can expire in the middle of work.

Naota's Claude engine runs through the **Claude Agent SDK**, but the SDK still calls the `claude` CLI on the machine. So `claude` must be installed on the machine running Naota for sign-in and native MCP to work.

### Step 6: choose the main model and the background model

Once you are signed in, look at the **Models** page and choose your models:

- **◆ Main Model** shows the model that answers conversations. Press **Swap model ▾** to pick a different one.
- **◆ Providers** lists every provider: Claude Code, OpenAI OAuth (ChatGPT), xAI Grok Build CLI, Google Antigravity CLI, OpenRouter, Anthropic (API), OpenAI (ChatGPT API), Google Gemini (API), Groq (API) and Ollama Cloud. Cards that need a key have a key box with **Link up** / **Swap key** / **Unlink** buttons.
- **◆ Background-work model** (subtitle "loops · Kanban work · reminders · self-learning · source ingestion") lets you choose a cheap model for background work so your allowance lasts. Until you change it, the status line says "Claude Code default". Press **Swap model ▾** to choose, **Reset to default** to undo. If you choose a provider that is not connected, it warns "⚠ this provider is not connected - background work will fall back to Claude".
- **◆ Reasoning** sets how much it thinks before answering: **Off**, **Low**, **Medium**, **High**. The default is Off, for quick answers.

Background work runs on API providers as well, not only on Claude. The real difference lies elsewhere: Claude Code and Codex read and write the brain's files directly and can run shell commands, while API models read and write through Naota's vault tools and cannot run shell commands. That suits reading, summarising and writing notes.

Each provider and model is covered in [Models & engines](../10-models-va-engine.md).

## The Preferences page and its five tabs

Open **Preferences** (**Setup** group in the rail). It has five tabs: **Basics**, **Speech**, **Avatar**, **Amount used**, **Updates**. Shared links and My account are separate entries in the rail. On a phone, swipe the row of tabs sideways to reach the others.

### The Machine status part of the Basics tab

Under the subtitle "See how things stand, and jump straight to the advanced sections" are four status boxes:

| Box | What it shows |
|---|---|
| **Engine** | The provider behind the main model, for example "Claude Code", "OpenRouter", "Google Gemini (API)" |
| **Model** | Which main model is in use, or "Standard" |
| **Workspace** | The workspace name you gave in the wizard |
| **Telegram** | Whether it is "On" or "Off" (see [Telegram](../11-telegram.md)) |

Below them are two shortcuts: **Models** and **My channels**.

### The Look & brain part of the Basics tab

Subtitle: "How smooth the graph runs and how data is laid out". There are three cards.

**The Brain map card** shows whether the knowledge graph is on or off.

- Press **Hide the map** to keep the load as low as possible; while it is off, the button reads **Show the map**.
- On a narrow screen (under 860px, meaning a phone), Naota switches to light mode by itself: the graph does not run even if the switch is on. The app still opens on the Naota screen as on a computer. That screen already has the chat box; it just does not draw the brain picture.

More about the graph: [Knowledge graph](../03-do-thi-tri-thuc.md).

**The Tidy up the brain card** gathers the selected brain's `agents`, `workflows`, `memory` and `skills` folders into one flat layout. Press **Bring the selected brain up to standard** to run it.

It is safe: it only moves a folder when the destination does not exist yet, never overwrites, and does no harm if run again (examples: `Naota/agents` moves to `agents`, `Memory` to `memory`). Afterwards Naota tells you what it moved, or says "Already normalised, nothing to move.".

**The Mark pictures made by AI card** shows that images Naota generates always carry a provenance mark (Content Credentials, the C2PA standard). The corner label reads "Always kept".

- Images carry a record that they were AI-generated. Facebook reads it and labels posts "AI-generated content".
- There is no button to strip the mark: Vietnam's AI Law (Law 134/2025, articles 7 and 11) forbids removing or breaking it. A machine that chose to strip it before keeps the mark from version 1.161.0 like every other.
- The `vuong.ai` author tag is only written into images without a C2PA mark, so the mark's signature stays valid. When you post an image, you should still say it was made by AI.

### The Language and local time part of the Basics tab

The **Language and local time** block has two boxes: the interface language and **Local time**. The language box only changes the words on screen. Naota always answers in the language you write in; if you want one language every time, tell Naota once and it remembers (the "Naota replies in" box was removed on 2026-11-15). A new timezone is saved straight away, and from the next chat turn Naota uses it for today, yesterday, tomorrow, reminders and reports. The timezone box starts with a **Suggested** group (the current zone, your device's, and some common ones), then the full list sorted by UTC offset. A repeating reminder set up before the change may fire once more at the old time before it follows the new one.

### The Speech tab, and branding in Basics

The **Speech** tab is a single card for voice calls. Every field saves itself as soon as you change it; there is no Save button. Interface language, avatar and domain are under **Basics**:

- The **Using** line: which call path is in use (ChatGPT Live, Live using an API key, or Simple), and if Naota had to fall back to a lower path, why and what to do.
- **Naota's voice**: the voices for that call path. Choosing a voice also chooses its provider (Edge, OpenAI or ElevenLabs), and **▶ Hear it** plays a sample. OpenAI voices need an OpenAI API key on the **Models** page.
- **More options**, with **Calling route**, **Fast-answer model** and its **AI model** (Simple path only), **Reading speed** (Simple path only), and the ElevenLabs API key and Voice ID (only when an ElevenLabs voice is chosen). The language Naota listens for follows the interface language.
- **PROFILE PICTURE**: the buttons **Pick a picture** and **Back to default**.
- **WEB ADDRESS & SSL**: type a domain, press **Save, then check**, watch the `DNS:` and `SSL:` labels, then press **Turn on SSL** or **Look again**.

More in [Chat & voice](../02-tro-chuyen-va-giong-noi.md) and [Branding & domains](../15-thuong-hieu-ten-mien.md).

### The Open when Windows starts part of the Basics tab

This group **appears only on the Windows build**; the Docker/Linux build does not show it at all. The **Auto-start Naota** card shows its state ("Enabled" or "Disabled") and has one button: **Enable autostart** or **Stop autostart**. When it is on, Naota starts in the background as soon as you sign in to Windows, and `localhost:7777` is ready.

#### If the card says "Switched on, yet not running"

If after starting the computer `localhost:7777` gives **ERR_CONNECTION_REFUSED**, open this page again. Naota checks three possible causes and writes the one it finds right under the card, because none of them leaves an error message anywhere else:

- **Windows is blocking this startup entry.** Pressing Disable in the **Startup** tab of Task Manager deletes nothing; it just sets a flag telling Windows to skip the entry. Many "clean up your PC, faster boot" tools set the same flag without asking. Pressing **Enable autostart** again removes the flag.
- **The install folder was moved**, and the startup command still points at the old place. Press enable again to fix the path.
- **`start-naota.vbs` or `.venv\Scripts\python.exe` is missing.** Run `setup.bat` again to rebuild what is missing.

If the card says **Enabled** with no warning and Naota still does not come up at boot, open `server\naota.log` in the install folder. That is where the server writes errors when it starts but stops halfway.

For the Second Brain (memory, Wiki, vault layout), see [Second Brain: memory, Wiki, INGEST](../13-second-brain-bo-nho-wiki.md).

## Updating to a new version

This is under **Setup → Preferences → Updates**. The NAOTA panel at the top shows the version you run and whether GitHub has a newer one.

- When there is a new version: "🆕 New version **v...** available (running v...)" with a label for your setup (`Windows`, `Linux`, `macOS` or `Docker / VPS`) and a "What's new" block with up to the two latest releases.
- When you are up to date: "✅ Running the latest version (v...)".
- Press **Look again** whenever you want to compare with the latest version.

### When you get the "⬆ Update right away" button

**⬆ Update right away** only shows up when Naota is able to update itself where it runs. Naota does not guess from the hosting company's name; it **really checks** whether a Watchtower container is listening.

| How Naota runs | Update with one press? |
|---|---|
| Windows | Yes, always |
| Linux / macOS, installed directly | Yes |
| Docker with Watchtower running | Yes, while it runs |
| Docker started from an older compose file (no Watchtower) | No; the panel explains why and how to get the new file |

**Watchtower is included by default** in both `docker-compose.yml` and `docker-compose.hostinger.yml`, so a new install has the button right away, with no extra command to remember.

**Why one machine has the button and another does not.** Watchtower used to be inside `profiles: ["update"]`, so the usual `docker compose up -d` **did not start it**, and the Hostinger stack came without it. A machine that still lacks the button is running one of those older files. Get the new one and bring the stack up again, in the folder that holds the compose file:

```bash
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
docker compose up -d --pull always
```

On Hostinger, open Docker Manager and press **Redeploy** (the stack reads the compose file from its URL again). Not ready to replace the compose file? You can also start just Watchtower: `docker compose --profile update up -d`.

Reload the page and the button is there. If you prefer not to use Watchtower, you can still update by hand: `docker compose up -d --pull always`.

**To have Naota update itself without any button**, add `NAOTA_AUTO_UPDATE=true` to `.env` (on Hostinger, the Environment box) and bring the stack up again. It is off by default on purpose: automatic updating means the app restarts whenever a new version comes out, interrupting background work. By default it checks every 24 hours; change that with `NAOTA_AUTO_UPDATE_INTERVAL` (in seconds).

The Updates panel tells these cases apart and shows the right steps for your machine.

### The progress bar and its six steps

Press **⬆ Update right away** and Naota asks for confirmation ("Update Naota to the latest version? The app will restart; on failure the system will try to roll back."). Once you agree, a progress bar moves through six steps:

The steps are **Getting ready → Getting the new code → Setting up libraries → Starting up again → Making sure it runs → All finished**.

The current step shows ⏳ and finished steps show ✅. While it runs, the status line says "⏳ Updating… do not close this page." If the local source has changes of its own, Naota reports "📦 Local changes stashed in git." (put aside, not deleted). At the end you see "✅ Update complete. Reloading…" and the app reloads after about 1.5 seconds.

### If the new version is broken: going back

Naota keeps a way back, so you are never stuck on a broken version:

- **Automatic rollback:** if the new version fails the health check, Naota goes back to the old one. The progress bar shows "↩ New build failed, rolling back…", then "↩ New build failed, **rolled back automatically**."
- **Going back by hand on Docker:** if the version still has not changed after a while, Naota says "⚠ The new build has not come up - it may have failed." and shows a **Rolling back on Docker:** block with `docker compose pull && docker compose up -d`, plus a tip to pin `ghcr.io/vuongtex/naota:<old-version>` and Redeploy.
- **Other errors:** the panel names the exact error and points you to `update.log`. If the server is not back after about 3 minutes, the panel says "The server has not come back after about 3 minutes - try reloading the page."

Under the update panel is the changelog: what each release added, in pages, with your installed version marked.

## Public server: make the admin early and switch on 2FA

When Naota runs in public (listening on `0.0.0.0`, as on a VPS, Docker or Hostinger) and has no admin account yet, the first-run screen only asks for a username and a password. So **anyone who opens the link before an admin exists can become the admin**, and the brain runs with full rights on the machine. Therefore:

- **Best:** set the environment variables `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD` when you deploy (`install.sh` already asks for both). Naota creates the admin on startup, and opening the app takes you to a sign-in screen, leaving no gap at all. Details: [.env configuration](../16-cau-hinh-env.md).
- **If you did not set them:** open the app and create the account right after deploying. Never leave a public server without an admin.
- **After your first sign-in:** switch on two-factor authentication (2FA) on the **My account** page. See [Security & accounts](../14-bao-mat-tai-khoan.md).

## Buttons and states at a glance

| Button or label | Where you find it | What it does |
|---|---|---|
| **Start using Naota →** | Wizard | Saves the workspace, account and provider, then opens the app |
| **Link Claude** | Models, Claude Code card | Naota runs `claude setup-token` and shows the claude.ai link for a long-lived token |
| **Send the code** | Models, after pressing Link Claude | Sends the code you got from claude.ai |
| **Paste the token** | Models, Claude Code card | Lets you paste a token made elsewhere with `claude setup-token` |
| **Make a new token** | Models, Claude Code card (when connected) | Sign in to claude.ai again for a token valid one more year |
| **↻ Look again** | Models, Claude Code card | Loads the status again while not connected |
| **Unlink** | Models | Signs the provider out of Naota |
| **Swap model ▾** | Models, Main Model and Background-work model | Opens the model list |
| **Reset to default** | Models, Background-work model | Puts background work back on the Claude Code default |
| "○ Not logged in" / "● Linked" | Models | The provider's status |
| **Show the map** / **Hide the map** | Preferences, Brain map card | Switches the knowledge graph on or off |
| **Bring the selected brain up to standard** | Preferences, Tidy up the brain card | Flattens the brain's folder layout |
| **Enable autostart** / **Stop autostart** | Preferences, Open when Windows starts | Starts Naota in the background when you sign in to Windows |
| **Look again** | Updates | Compares your version with GitHub |
| **⬆ Update right away** | Updates (only when self-update is possible) | Goes through the six update steps, then reloads |

## Useful habits

- If you only use Naota on your own computer and do not worry about strangers, leave the password empty in the wizard to get in quickly. You can add one later on the **My account** page.
- If, once inside, the app says Claude is not signed in, go back to **Models** and press **Link Claude** once.
- Avatar and domain are under **Preferences → Basics**; voice and speed are under **Preferences → Speech**.
- If the interface looks the same after an update, press Ctrl+Shift+R for a clean reload.
- Pick a cheap **Background-work model** from day one: loops, Kanban work, reminders, self-learning and source ingestion run often, and on an expensive model they use up your allowance fast. See the real figures on the [Usage](../23-muc-dung-token.md) page.

## When something goes wrong

- **"The password needs at least 8 characters":** choose a password of 8 characters or more.
- **"There is already an account - sign in instead.":** an admin was made earlier (for example through environment variables). Sign in with those details.
- **Claude says it is not signed in:** go to **Models**, press **Link Claude** on the Claude Code card, open the link, paste the code if the page gives one and press **Send the code**. If the machine still uses the old sign-in, press **Move to a long-lasting token**. Fallback: run `claude auth login --claudeai` in the server terminal.
- **Claude says the token will expire soon or has expired:** go to **Models**, find the Claude Code card, press **Make a new token** and sign in to claude.ai again.
- **You forgot the admin password:** press "Lost your password?" on the sign-in screen for instructions. On Windows, double-click `reset-auth.bat` in the Naota install folder (on a Mac: `reset-auth.command`); the old password is removed, so open Naota again and set a new one on the My account page. On a server, change `NAOTA_ADMIN_PASSWORD` and restart. See [Security & accounts](../14-bao-mat-tai-khoan.md).
- **Too many wrong sign-ins, "Too many attempts":** Naota locks for a short while to stop password guessing. Wait a few minutes and try again.
- **Updating says "Already updating, hold on.":** another update is running. Let it finish, then try again.
- **Docker/VPS says the Docker image is still being packaged:** the new version has just come out, and its image is usually ready 2 to 5 minutes later. Try again in a few minutes. If Watchtower finishes without changing the version, the page explains why and the button works again straight away.
- **There is no "⬆ Update right away" button:** you are on Docker without Watchtower running, meaning the stack was started from an older compose file. The Updates panel says exactly what your machine lacks. On a VPS you manage yourself, get the current `docker-compose.yml` and run `docker compose up -d --pull always`; on Hostinger, press Redeploy in Docker Manager. Keeping the old file? `docker compose --profile update up -d` starts just Watchtower.
- **The port is right but nothing loads:** make sure the address really is `http://localhost:7777` (or the VPS IP with port 7777). If you just changed code, restart the server and try again.

Still not working? Read [Troubleshooting & FAQ](../17-khac-phuc-su-co.md).

## See also

- [Chat & voice](../02-tro-chuyen-va-giong-noi.md) - the first thing to try once setup is done.
- [Models & engines](../10-models-va-engine.md) - every provider in detail, and how to change model.
- [Connections & business data](../09-mcp-va-so-lieu.md) - plugging data sources in on the **Connections** page.
- [Plugins](../20-plugins.md) - adding native tools for every engine.
- [Work / Kanban](../21-viec-kanban.md) - handing over one-off background work.
- [Recurring jobs & reminders](../08-viec-dinh-ky.md) - repeating work and reminders at a set time.
- [Self-learning](../22-tu-hoc.md) - tidying memory and checking the Wiki's health.
- [Usage: tokens & cost](../23-muc-dung-token.md) - how much you used each day and with each provider.
- [Security & accounts](../14-bao-mat-tai-khoan.md) - locking access down before moving to a VPS.
