# Troubleshooting and FAQ

*[Tiếng Việt](../17-khac-phuc-su-co.md) · **English***

Here are the problems NAOTA users run into most, with the way out of each. Most of them are solved by one of two moves: restarting the server, or reloading the browser with Ctrl+Shift+R. Some frequent questions are answered at the end.

Just installed Naota for the first time? Read [Getting started and first setup](01-getting-started.md) first. Changing environment variables? See [.env configuration](16-env-configuration.md).

## Try these two things first

Lots of errors go away after one of these, so do them before you worry:

1. **Restart the server** when you, or an update, just changed Python `.py` code.
   - **Windows**: run `stop-naota.bat` to stop it, then start it again with `start-naota.vbs` (runs hidden) or `setup.bat` (opens a window).
   - **Docker / VPS**: `docker compose restart`.
   - **Linux (systemd)**: `sudo systemctl restart naota`.
2. **Reload the page without the cache** when the screen looks wrong, a button is missing, or you just changed the interface. Press **Ctrl+Shift+R** in the browser (Cmd+Shift+R on a Mac). This hard refresh makes the browser fetch every interface file again instead of using what it saved earlier.

> Easy way to remember: core code changed (a `.py` file), **restart the server**; the page shows something wrong, **Ctrl+Shift+R**.

## Quick table of common problems

| What you see | What to do |
|---|---|
| You changed code (or just updated) and **nothing is different** | A `.py` file changed: **restart the server** (Windows: `stop-naota.bat` then `start-naota.vbs`; Docker: `docker compose restart`). Only the interface changed: press **Ctrl+Shift+R**. |
| **Port 7777 is taken** and the new version will not start | Stop the old process BEFORE starting again. Windows: run `stop-naota.bat`, or `taskkill /F /PID <pid>` using the PID that holds the port. Docker: `docker compose down` and then `docker compose up -d`. |
| **Hostinger cannot pull the image** | Make the GHCR package **Public** (on GitHub: the repo, Packages, choose `naota`, Package settings, Visibility = Public). Then let the GitHub Action build finish (the repo's Actions tab) and Deploy again. |
| A public server opens on the **create-admin screen** | There is no admin yet, so the first person to open the link can make one. Create the account straight away (password of 8 characters or more), or next time set `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD` when deploying and sign in directly. Turn on 2FA once you are in. |
| **Claude says it is not signed in** (Naota gives no answer) | Connect the Claude "brain" once. In the app, open **Models**, press **Link Claude** on the Claude Code card, open the link, paste the code if the page gives you one and press **Send the code**. As a fallback you can run `claude auth login --claudeai` (on Docker, in the App terminal), but that kind of sign-in can expire in the middle of work. |
| **The Claude token is about to expire, or has expired** | The long-lived Claude token lasts one year. Open **Models**, press **Make a new token** on the Claude Code card and sign in to claude.ai again for another year. |
| **The Documents page fails at "One moment..."** | The server does not have the Documents endpoint yet (a 404). **Restart the server** so it loads, then press **Ctrl+Shift+R**. |
| Old conversations show a grey **Image expired** box instead of a picture | That is intended: `attachments/` and `inbox/` are a cache, and files older than 30 days (or beyond the 300MB limit) are cleared. "Old images and files disappear" below explains how to keep them or stop the clearing. |
| Voice or the microphone will not switch on | Browsers only allow the microphone over **HTTPS** (or on localhost). Opening `http://<ip>:7777` is always blocked. Use an `https://` address (Hostinger `*.hstgr.cloud`, Cloudflare Tunnel, or your own domain with SSL). See [Branding and custom domains](15-branding-and-domains.md). |
| You updated in the app but **the version number stayed the same** | Give it a little longer. If it still shows the old version, look at the update log: `update.log` in the state folder (`server/update.log` on a normal install, `/data/state/update.log` on Docker), or `docker compose logs`. |
| **`naota` answers 401** or "invalid token" | The token is wrong or was revoked. Make a new one under **Integrations > Existing API tokens** and run `naota login <address>` again. See [The Naota CLI](24-cli.md). |
| **`naota task add` or `naota brain ls` answer 403** | Your token is the **chat access only** kind. These commands need a **can do everything** token; make one under Integrations > API token to use the CLI. |
| **`naota up` says it cannot find a Naota install** | It means exactly that: the CLI package does NOT include the server. Set `NAOTA_HOME` to the Naota folder, run the command from inside that folder, or use `naota login <address>` to talk to a Naota running somewhere else. |

Each row is explained in more detail below.

## You changed code and nothing is different

Naota has two parts that run in different ways, so each needs its own kind of refresh:

1. **Core changes (Python `.py` files in `server/`)**: the running server still has the old code in memory. You have to **stop the server and start it again**:
   - Windows: run `stop-naota.bat`, wait a few seconds, then run `start-naota.vbs`.
   - Docker / VPS: `docker compose restart`.
   - Linux systemd: `sudo systemctl restart naota`.
2. **Interface changes (HTML/CSS/JS in `dashboard/`)**: no restart is needed, but the browser often keeps the old files in its cache. Press **Ctrl+Shift+R** to reload them cleanly.

If neither works, check that you are on the right port and in the right brain.

## Port 7777 is taken and the new version will not start

Naota listens on port **7777** by default. If an old process is still running when you start a new version, the new one fails because the port is in use. Fix it in this order:

1. Stop the old process. Windows: run `stop-naota.bat`. If that does not do it, find the PID that holds the port and run `taskkill /F /PID <pid>`. Docker: `docker compose down`.
2. Start again. Windows: `start-naota.vbs`. Docker: `docker compose up -d`.

To use a different port (when 7777 clashes with another program), set `NAOTA_PORT` in the `.env` file; see [.env configuration](16-env-configuration.md).

## Hostinger cannot pull the image

If Hostinger Docker Manager cannot download the image when you deploy, there are usually two reasons:

1. **The image is Private.** On GitHub, open the repo, choose **Packages**, choose `naota`, open **Package settings** and set **Visibility = Public**. Hostinger can then pull it without a registry login.
2. **The image is still being built.** Each push to the `main` branch starts a new GitHub Action build. Open the repo's **Actions** tab, wait for the newest build to finish (green tick), and Deploy again on Hostinger.

## A public server opens on the create-admin screen

When Naota runs in public (Docker/VPS/Hostinger) and no admin exists yet, the first visit shows the account creation screen, which only asks for a username and a password. So **the first person to open the link can become the admin**, and the engine runs with full power on the machine. Therefore:

1. **Set the admin when you deploy (best)**: put the two variables `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD` in the compose file or in `.env`. Opening the app then goes straight to the sign-in screen.
2. **If you did not set them**: create the account immediately after deploying, with a password of at least 8 characters.
3. **Once you are in**: switch on two-factor authentication (2FA) on the **My account** page.

Security details and setting a password: [Security and accounts](14-security-and-accounts.md).

## Claude says it is not signed in

For the Claude engine, Naota runs Claude Code with a **long-lived token** from the Claude Code card. You connect once and it lasts a year, through every restart and update, without being signed out in the middle of work. If Naota does not answer, or says it is not signed in:

1. **From the interface:** open **Models** (in the **Setup** group of the left rail). The Claude Code card says **○ Not logged in**. Press **Link Claude** and the app shows a link; open it and sign in to claude.ai. If the page gives you a code, paste it into the box and press **Send the code** (on a machine with a browser there may be no code, and the card completes on its own after a few seconds). When it is done, the status changes to **● Linked**. **↻ Look again** refreshes the status.
2. **With a token made on another machine:** run `claude setup-token` on any computer (on Windows this is the way to get a long-lived token, in PowerShell). Then press **Paste the token** on the Claude Code card, paste the token (it starts with `sk-ant-oat01-`) and press **Save the token**.
3. **Fallback with a command:** run `claude auth login --claudeai` once (on Docker, in the **App terminal**), open the link and paste the code. This is the older kind of sign-in and it can run out in the middle of work.

**Link Claude says "This machine cannot get the token automatically"** (on Windows): update Naota. Since that was fixed, the button does the whole claude.ai sign-in on Windows instead of running `setup-token`.

**The card says "Claude Code ... is too old"**, or sign-in never completes even though the code was right: the Claude Code on the machine is older than 2.1.126. Press **Link Claude** and Naota updates it before giving you the link (1 to 2 minutes). If the card says the update failed, open a terminal on the machine that runs Naota (PowerShell on Windows), run `claude update` (if it was installed with npm: `npm install -g @anthropic-ai/claude-code@latest`), then press **Link Claude** again. On the Docker build, update Naota: a new image pins a newer Claude Code, and the container installs that version when it starts.

**Docker: the card says the server cannot reach `registry.npmjs.org`, or that the disk is nearly full.** Since version 1.175.0 the Docker image does not carry Claude Code, so the container has to download it once and needs about 800 MB of free space. On a server whose outgoing network is blocked, pick one:

- Let the server reach `https://registry.npmjs.org` or `https://downloads.claude.ai`. One of the two is enough.
- With an internal npm mirror, set `NAOTA_NPM_REGISTRY`. Behind a proxy, set `HTTPS_PROXY`. Add the line under `environment` of the Naota service in the compose file, then run `docker compose up -d` again.
- Download the Linux `claude` file on another machine, mount it into the container, for example `- ./claude:/opt/claude:ro` under `volumes`, and set `NAOTA_CLAUDE_BIN=/opt/claude`.
- Use another brain (ChatGPT, an API key...) on the **Models** page meanwhile.

The Claude sign-in is kept. Scheduled work that needs Claude is kept too and runs once Claude is installed.

If a machine still uses the old sign-in, the card shows a **Move to a long-lasting token** button. Press it so work is not interrupted. Naota stores the token, encrypted, in its own settings, so updates do not remove it. See also [Models and engines](10-models-and-engines.md).

**The token is about to expire, or has expired.** Anthropic makes each token valid for one year. The Claude Code card always shows the expiry date and turns amber in the last two weeks; from one week before, Naota puts one notice a day in the bell. Press **Make a new token** on the card and sign in to claude.ai again for another year.

## The Documents page fails at "One moment..."

If you open **Documents** (in the **Your brain** group) and get an error instead of the file list, the server is usually running an older version that has no Documents endpoint (a 404). The page tells you this itself: **restart the server** (Windows: `stop-naota.bat` then `start-naota.vbs`) and **reload the page** with Ctrl+Shift+R.

If it says your session expired (a 401), reload the page and sign in again. The full Documents guide is in [File manager](05-file-manager.md).

## Old images and files disappear (the grey "Image expired" box)

You scroll back through an old conversation and find only a grey box saying **Image expired**, or a file you uploaded will not open any more. This is intended, not a bug.

A brain's `attachments/` and `inbox/` folders (pictures Naota made, files you sent through chat or Telegram) count as a **cache**, not as knowledge; the knowledge is the `.md` files. Naota clears them by these rules:

| Rule | Default | What it means |
|---|---|---|
| File age | 30 days | Files in `attachments/` + `inbox/` older than this are deleted. |
| Size limit | 300 MB | If the whole cache area grows past this, the oldest files are deleted until it is back under. |
| Temporary staging folder | 3 days | Where files you paste or upload into the chat box wait before the engine reads them (`.staging` in the state folder). Here `.md` files are cleared too. |

Clearing runs in the background **every 6 hours**. `.md` files that end up in `attachments/` and `inbox/` are **never deleted** (only the staging folder clears `.md` too).

**To keep something for good**, do not leave it in the cache area. After it has been read, put its content into an `.md` note in the brain, move the file into another folder of the brain (only `attachments/`, its variants, and `inbox/` are cleared), or store it somewhere else.

**To stop clearing completely**, open `settings.json` in the state folder (`server/settings.json` on a normal install, `/data/state/settings.json` on Docker) and add a `media` block:

```json
"media": { "enabled": false }
```

With `"enabled": false` nothing is cleared at all. To relax the rules instead of turning them off, change the numbers: `"max_age_days": 90`, `"max_mb": 2000`, `"staging_days": 7`. Setting `max_age_days` or `max_mb` to 0 switches off only that rule. **Restart the server** after the change.

If you use GitHub sync: `attachments/` and `inbox/` ARE synced, so whatever is cleared is also removed from the backup repo and from other machines at the next sync. See [Backing the brain up to GitHub](18-github-backup.md).

## The provider reports a rate limit

Free plans from API providers (Groq most of all) limit **four separate things at once**, and each needs a different reaction. Naota reads the error and sorts it, so the notice in the chat tells you which limit you reached:

- **Tokens per minute, and this one turn is too big.** Naota trims the context itself and sends again. If it still does not fit, choose the **Optimised** level at the top of the Usage stats page, or ask a shorter question.
- **Tokens per minute, and the minute is already full.** Earlier turns still count. Naota waits the exact number of seconds the provider gives and sends again. A shorter question does not help.
- **Requests per minute.** Too many calls too quickly. Wait a moment and ask again.
- **A DAILY limit** (tokens or requests). Today's allowance is used up, and a shorter question will not help at all. Wait for the next day, switch to another brain for now on the **Models** page, or move to a bigger plan with the provider.

When Naota cannot tell which one it is, it shows the **provider's own error message unchanged** instead of guessing. Putting that exact sentence in a bug report makes it much easier to track down.

To run into this far less: choose the **Optimised** or **Ultra-saving** level at the top of the **Usage stats** page (new machines start on Ultra-saving). After the first refusal, Naota remembers that account's real limits (as the provider itself states them) and keeps later turns under them, without you setting anything.

### When the provider trips once, Naota simply asks again

If a model call fails with a **temporary** error (429 too many calls, 5xx overloaded, a network hiccup), Naota tries again by itself, up to three times, a few seconds apart. If the provider sends `Retry-After`, Naota waits exactly that many seconds. Usually you notice nothing except the answer arriving a second or two later.

There are two cases where Naota **chooses not** to retry:

- **Part of the answer is already on screen.** A retry would make you read the answer twice.
- **The turn has already used tools** (sent a message, written a file, scheduled something). Repeating the whole round would do those things a second time, so reporting the error is safer.

If all three tries fail, Naota shows the provider's error unchanged with the note *(retried 3 times)*, so you know it was more than a brief hiccup. Errors that are **not** temporary (a wrong key, a wrong model name, a used-up daily allowance, going over the context size) are reported on the first try, since repeating the same call would only spend another request to get the same error.

## Where to find the logs

It depends on what you want to see:

1. **Naota's background work log**: in the **Jobs** group on the left rail, open **Tasks**, go to the **Repeating** list and scroll down to **Recent log**. Every time Naota wakes up to do a job it is written here, and you can filter by loop. See [Recurring jobs and reminders](08-recurring-jobs.md).
2. **The self-learning log**: the **Memory** page (in the **Your brain** group) has two panels, **What Naota taught itself (latest commit)** and **What it learned**. See [Self-learning](22-self-learning.md).
3. **The Releases page** (in the **Setup** group; its title is **Update history**): shows the version you are running and what each release added. There is no separate "Logs" or "Activity log" page any more; the `logs` entry in the rail is this page.
4. **The server's technical log**, for digging into an error:
   - Windows, running hidden through `start-naota.vbs`: the log is `server\naota.log`.
   - Docker / VPS: `docker compose logs naota` (add `-f` to keep watching: `docker compose logs -f`).
   - Linux systemd: `journalctl -u naota -f`.
5. **The update log** written when you press the update button in the app: `update.log` in the state folder, that is `server/update.log` on a normal install and `/data/state/update.log` on Docker (the location follows `NAOTA_STATE_DIR`). You rarely need to open it: if an update fails, the page already tells you, and the app reads the last 50 lines of this file to report what happened.

## Frequently asked questions

### Do I lose data when I update?

Not on Docker. All notes, brains, settings and even the Claude login token are kept in **Docker volumes** (`naota-data`, `claude-auth`), separate from the image. An update (pressing **⬆ Update right away** on the **Releases** page, a Redeploy on Hostinger, or `./update.sh` on a VPS) replaces the image but leaves the volumes alone, so **nothing** is lost. On a direct install the data lives in the repo's `brains/` folder, which `git pull` does not delete either.

### How does updating from the app work?

Open **Setup → Preferences → New versions**. The **NAOTA** card shows the version you run and checks GitHub for a newer one. If there is one, the status line says **🆕 A new version is out** with a **New in this version:** panel, and the **⬆ Update right away** button appears when your setup allows it. Press it and confirm. The app then goes through the 6 steps on the progress bar (Getting ready, Getting the new code, Setting up libraries, Starting up again, Making sure it runs, All finished) and reloads the page. If the new version is broken, Naota **goes back to the old one by itself** and shows **↩ The new version broke, so Naota went back to the previous one**. Under the card is a timeline of released versions.

A direct install (Windows, Linux, macOS) can always update itself. The Docker build only updates in place when the **Watchtower** container is running.

Watchtower **is included by default** in both the VPS compose file and the Hostinger one, so a new install has the button. If it is missing, the stack was started from an older compose file: Watchtower used to be under `profiles: ["update"]` (which `docker compose up -d` does not start), and the Hostinger stack did not include it. The fix is to get the new compose file and bring the stack up again. On a VPS, run `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml` and then `docker compose up -d --pull always`; on Hostinger, press **Redeploy** in Docker Manager. Not ready to replace the file? `docker compose --profile update up -d` starts Watchtower on its own. The Updates panel tells you which situation your machine is in.

**The stack says "Partially running" after you changed the compose file**: nearly always the `<name>-watchtower` container cannot reach the host's Docker socket (this has happened on Hostinger). The Naota app itself is fine: it is a separate container and keeps running. You only lose the "Update right away" button and go back to using Redeploy. The real reason is in the log: `docker logs naota-watchtower`.

**After an update the domain gives 404 and the Naota container is gone from Docker**: Watchtower stops Naota, removes the old container and only then creates the new one. On a VPS with a slow disk, removing can take longer than Watchtower's time limit (the `naota-watchtower` log shows `Failed to remove container ... context deadline exceeded`). Watchtower then gives up without creating the new container, while Docker still finishes removing the old one. Since the release that added the `naota-guard` container, this repairs itself: when Naota has been missing or half-stopped for 2 minutes, `naota-guard` creates it again (on the new version) or starts it again; `docker logs naota-guard` shows what it did. A machine without `naota-guard` needs one **Redeploy** (on a VPS: get the new compose file as above, then `docker compose up -d --pull always`), which brings back Naota and adds `naota-guard` for the future. Data is in the volumes, so nothing is lost.

**A compose command that says `not found`** comes in three forms with three quite different causes:

| Error | Why | What to do |
|---|---|---|
| `no configuration file provided: not found` | You are in the wrong folder. Its name depends on how you cloned: `naota` if you used the command in DEPLOY.md, `naota` if you cloned without renaming | `cd` into the folder that contains `docker-compose.yml`. If you have forgotten where that is, ask Docker: `docker ps --format '{{.Names}}\t{{.Label "com.docker.compose.project.working_dir"}}'` |
| `docker: command not found` | You are typing **inside** the Naota container (the app's terminal), not on the host | SSH into the VPS and type it there |
| `docker: 'compose' is not a docker command` | An old Compose (v1) | Use the hyphenated form: `docker-compose --profile update up -d` |

### Can I have more than one brain (second brain)?

Yes. Naota keeps several brains in the `brains/` folder. From the brain dropdown in the interface you can:

1. Make a new brain: press the add-brain button and give it a name when asked.
2. Switch brains: choose another one in the dropdown; the Documents page, the graph and the memory all follow the selected brain.
3. Delete a brain: select it and press the delete button. To guard against accidents, you have to **type the brain's name exactly** to confirm. The **default brain** cannot be deleted.

More in [Second Brain: memory, Wiki, INGEST](13-second-brain.md).

### Can I get back a brain I deleted?

Yes, within 30 days. Deleting a brain is not final: Naota moves the whole brain folder into a **local trash** called `brain-trash` inside the state folder (`server/brain-trash` on a normal install, `/data/state/brain-trash` on Docker), named `<brain name>__<date time>`. That copy is kept for 30 days before it is removed, and it is **not** sent to the sync repo. To get the brain back, copy the folder back into `brains/` and reload the page.

On the other hand, the deletion **does reach other machines** that sync the same repo (Naota writes a "tombstone" so another machine does not bring the deleted brain back). So if you want it back, act soon, and do it on the machine that still has the trash copy.

### Are uploaded pictures and files kept for ever?

No. `attachments/` and `inbox/` are a cache: by default, files older than **30 days**, or anything over the **300 MB** limit, are cleared, and the staging folder after **3 days**. A cleared picture shows as a grey **Image expired** box in the old conversation. How to keep them or stop the clearing is in "Old images and files disappear" above.

### How do I change Naota's voice?

The default voice is `en-US-EmmaMultilingualNeural` (multilingual Edge TTS) at `+5%` speed. To change the voice or the speed, set two variables in `.env` and restart the server:

| Variable | What it sets | Default |
|---|---|---|
| `TTS_VOICE` | Which voice | `en-US-EmmaMultilingualNeural` |
| `TTS_RATE` | How fast it reads | `+5%` |

Setting variables is explained in [.env configuration](16-env-configuration.md). The speaker button in the interface only switches reading answers aloud on or off; it does not change the voice. Using voice in a conversation: [Chat and voice](02-chat-and-voice.md).

### Why won't the microphone work when I connect from outside?

Browsers only allow the microphone over **HTTPS** (except on localhost). Opening the app on a bare IP such as `http://<ip>:7777` always blocks the microphone, and you cannot override it by hand. The fix is an `https://` address: through Hostinger (`*.hstgr.cloud`), Cloudflare Tunnel (which gives you a `https://...trycloudflare.com` address), or your own domain with SSL. See [Branding and custom domains](15-branding-and-domains.md).

## Still not working?

1. Get the server log (see "Where to find the logs" above) to find the exact error.
2. Try, in this order: restart the server, then Ctrl+Shift+R.
3. Check that the environment variables in `.env` are right; see [.env configuration](16-env-configuration.md).
4. Check that the "brain" is still signed in (on **Models**, the card of the engine you use must say **● Linked**).
