# Security and accounts: keeping NAOTA safe online

*[Tiếng Việt](../14-bao-mat-tai-khoan.md) · **English***

This page explains how NAOTA protects itself once it is on a network, and how to use the dashboard's **My account** page to set a password, sign out, switch login off and rename the workspace.

## Why it matters, and the layers of protection

Naota runs an AI brain with **full control of your computer or VPS**: it can read files, run commands and use tools. If the dashboard were open to the Internet without a password, anyone who knew the address would control your machine.

Naota guards against this in 7 layers:

1. **Login is switched on automatically when Naota is public.** When the server listens beyond this machine, Naota blocks everything until you sign in. On your own computer (localhost) nothing is forced, and you use it as before.
2. **Make the admin early, then switch on two-step sign-in.** The first-run screen only asks for a username and password, so on a public server **the first person to open the link before an admin exists can make one**. Set the admin through environment variables (or create the account straight after deploying), then switch on 2FA (TOTP) on the **My account** page.
3. **Protection against password guessing.** Too many wrong tries lock that IP address for a while, and every wrong try is slowed down.
4. **Stopping other websites from giving Naota orders (CSRF), and stopping strange domains aimed at your machine (DNS rebinding).** See the section on this below.
5. **Secret keys in `settings.json` are encrypted.** API keys, Telegram tokens, GitHub tokens and the like are not kept on disk as plain text.
6. **API tokens for the CLI and scripts, with NONE existing at first.** The login cookie only works in a browser; to call Naota from a terminal you must make a token yourself, choose what it may do, and you can cancel it at any time. See the section on this below.
7. **Blocking search engines and AI bots.** If the admin link leaks, Google does not list it and AI bots read nothing, not even the sign-in screen. See the section on this below.

## Where to find it

All account actions are under **My account** in the **Setup** group of the left rail. The **Preferences** page has a short block with the three most common actions (change password, sign out, switch login off) and a line showing whether two-step sign-in is on; switching two-step sign-in on and the sign-in history are on the **Safety** tab of the **My account** page. API tokens for the CLI and scripts are on the **Integrations** page (**Advanced** group), tab **API token**.

There are 2 tabs on the **My account** page.

On the **My account** tab:

- **Workspace**: change the workspace name that is shown.
- **Sign-in details**: set a password, sign out, switch login off.

The **Safety** tab:

- **Overview**: whether 2FA is on, which devices are signed in, the last sign-in (time, IP, device), failed sign-ins in the last 7 days, and API tokens. A red line if the settings file was ever changed outside Naota, an amber line while `NAOTA_ADMIN_PASSWORD` or `NAOTA_RESET_2FA` is still in the environment.
- **Two-step sign-in**: switch on, switch off, make new recovery codes.
- **Devices currently signed in**: one row per browser (device, IP, last activity). Sign one out, or press **Sign out everywhere else** without changing the password.
- **Sign-in and security log**: every sign-in that worked or failed, sign-out, username or password change, 2FA change, new token, reset from the environment, outside change to the settings file, and AI assistant call blocked near a secret file. Filter by Logins, Edits, Alerts.

## When Naota insists on a login

Whether Naota insists on a login depends on how the server runs:

| Situation | Login required? |
|---|---|
| On your own computer, listening on `127.0.0.1` / `localhost` (or `::1`) | No (unless you set a password yourself) |
| In public (Docker/VPS/Hostinger), listening on `0.0.0.0`, `::` or a LAN IP | Yes, switched on automatically |
| A password has been set on the My account page | Yes, in every case |

You can override this either way with the `NAOTA_REQUIRE_LOGIN` environment variable:

- `NAOTA_REQUIRE_LOGIN=1` : always require login, even on localhost. Use this when you put Naota online through a tunnel (Cloudflare Tunnel, ngrok...) from your own computer.
- `NAOTA_REQUIRE_LOGIN=0` : do not require login.

The rule is to fail safe: if the server listens on any address that is **not** purely localhost, Naota treats it as public and switches login on. More on environment variables in [.env configuration](16-env-configuration.md).

## Step by step

### A. Making the first admin account on a VPS or public server

The first time you open the dashboard on a public server without an admin, Naota shows the **create account** screen, which only asks for a username and password. Whoever opens the link first can make the admin, so do not leave that gap open. There are 2 ways:

**Way 1 - set the admin with environment variables (best):**

1. In your deploy settings (the Hostinger compose file, for example), add 2 variables:
   - `NAOTA_ADMIN_PASSWORD` : the admin password you choose.
   - `NAOTA_ADMIN_USER` : the username (optional; `admin` if left out).
2. Start Naota. As it starts it makes the admin from these two variables and **closes** the create-account screen completely. Opening the app takes you straight to sign-in.
3. Sign in with the username and password you just set.

**Way 2 - make the account straight after deploying:**

1. Open the dashboard as soon as the deploy is done.
2. On the create-account screen, type a username and a password (**8 characters or more**).
3. Press the create-account button. Naota makes the admin and signs you in right away.

Either way, **switch on two-step sign-in (2FA)** on the **My account** page after your first sign-in.

### B. Setting a password (on your own computer, with no password yet)

If you run Naota at home and want to lock it before moving to a VPS:

1. Go to **My account** in the left rail.
2. In the **Sign-in details** block, type the **Login name** (empty means `admin`).
3. Type the **Login password**.
4. Press **Make a password**.
5. Naota saves the account and gives you a session at once (it never locks you out).

The password must be at least **8 characters**, and the page checks that exact number before sending, so you do not press Save only to find out it was too short.

### C. Changing your password or username

Once a password exists, the **Sign-in details** block shows "🔒 Password in place · account: <your name>", adds a **Your current password** box, and the button becomes **Update password**.

1. Go to **My account** in the left rail (or to the **Sign-in details** block on the **Preferences** page; both do the same).
2. Type the **Your current password**. It is needed even while you are signed in, so that a machine left with the dashboard open cannot change the password and lock the owner out.
3. Type the **Your new password** (8 characters or more). To change only the username, leave this empty and change only the **Login name** box.
4. Press **Update password**.

After that, **every other session is ended** (other machines, other browsers, phones), while the machine you are using gets a new session at once so you stay signed in. Two-step sign-in and the recovery codes stay as they were; there is no QR to scan again.

Changing only the username leaves other sessions signed in, since the password did not change.

**If you forget the current password**, there is no back door inside the dashboard: it is done on the machine that runs Naota. Just under **Update password**, a **Can't remember your current password?** line shows the way for your install:

- **Windows and Mac, using Naota on that same computer:** clicking it opens the install folder with **`reset-auth.bat`** (Mac: **`reset-auth.command`**) already selected. Double-click that file. The old password is removed for good, two-step sign-in too, and every device is signed out. Open Naota again, go to **My account** and set a new password as you did the first time. Naota only opens the folder and never runs the file itself, so a signed-in machine left alone cannot lose its password unless someone is at the keyboard.
- **Naota opened from another device (a phone, through a tunnel):** the line explains the steps in its (i) popup: go to the computer that runs Naota and double-click the file as above.
- **Docker, Hostinger, VPS:** the line lists the environment-variable steps given below.

The script does not bring back the first-run wizard (models, channels and API keys stay). It also removes `NAOTA_ADMIN_PASSWORD` and `NAOTA_ADMIN_USER` from the install's `.env` (a Mac installed with `install.sh` has both), because otherwise Naota would put the old password back at the next start.

By hand on a server:

1. Stop the container (or stop Naota).
2. Remove (or empty) the `"auth"` block of `settings.json` in the state folder (on Docker: `/data/state/settings.json`).
3. Set `NAOTA_ADMIN_PASSWORD` (and `NAOTA_ADMIN_USER` if you like) and restart. Naota makes the admin again from those variables as it starts.

If you skip step 3, the account form **stays closed to other devices**. On a machine that already had an owner, a missing password lets only a browser on the machine running Naota create the next account, or any device for 24 hours after you run `python tools/reset_auth.py` on the server. This way, a password that goes missing does not let a stranger in (incident of 2026-11-22). Each blocked attempt raises an alert in the security log, with the real IP of whoever tried.

### D. Signing yourself out

1. Open **My account**.
2. Press **Sign out**.
3. Naota ends the current session and reloads the page. Next time you have to sign in again.

Signing out only ends the session in this browser; it does not remove the password.

### E. Switching login off (removing the password)

Only do this on your own computer, never on a VPS.

1. Open the **My account** page.
2. Press **Disable login**.
3. Confirm in the box that warns that anyone opening the dashboard will be able to use it.
4. Naota removes the password and **signs out every open session**.

Note: if the server is still public (or you set `NAOTA_REQUIRE_LOGIN=1`), removing the password does **not** leave the dashboard open; it goes back to the create-account screen that must be filled in. Login is only really off when the server listens on localhost and login is not required.

### F. Giving the workspace a new name

1. Open the **My account** page.
2. In the **Workspace** block, change the **Workspace name**.
3. Press **Save**. The new name appears at the top of the dashboard straight away.

## The security log and alerts

Naota writes each security event as one line in `security_log.jsonl` in the state folder (Docker: `/data/state`), so the log **survives updates and redeploys**, unlike container logs. Each line has the time, IP, browser, the username that was typed, and details. Passwords, 2FA codes and tokens are never written down. Behind Caddy or Traefik, the IP is the visitor's real address, not the proxy's.

These events are **sent to the owner straight away** (bell, push notification, the owner's Telegram):

- A sign-in from a network never seen before (the same /24 does not count as new, so a phone moving between masts does not keep setting off alerts).
- A sign-in that used a 2FA recovery code.
- A username or password change, 2FA switched on or off, new recovery codes made, an API token created, login switched off.
- The account created or reset from the environment, 2FA removed with `NAOTA_RESET_2FA`.
- **The settings file changed outside Naota** (below).

### Noticing an outside change to the settings file

Every time Naota itself writes the account (a password change, 2FA...), it saves a fingerprint of the account block in `.auth_stamp.json`. If the username, password or 2FA in `settings.json` changes WITHOUT going through Naota (someone editing the file in a server terminal), Naota notices the difference within seconds, **signs out every device**, logs it and tells the owner. Before, such a change signed nobody out, so the owner could miss it completely.

It notices; it does not prevent: anyone who can write files on the server can still change it. It tells you AT ONCE so you can follow "If you suspect a takeover" below. If you change the file yourself over SSH (removing 2FA by hand, for example), you are signed out once as well; just sign in again.

### Secret files are off limits to the AI assistant

The assistant runs commands on the server and reads messages from outside (Zalo, Telegram, webhooks). A planted message could ask it to change the settings file. So at **every permission level**, Naota refuses a shell command or tool call that touches: `settings.json` in the state folder, `.secret_key`, the session and token files, the security log, `~/.claude/.credentials.json`, `~/.codex/auth.json`, `authorized_keys`. This covers Claude Code (refused before the tool runs) and the terminal of the API engines. Every refusal is logged. Codex, Grok Build and Antigravity run in their own sandboxes and do not have this layer yet.

It stops an ordinary request; it is not a wall: code running as the same system user can still build the path bit by bit. To read or change those files, use the My account page or a real server terminal (SSH, hPanel).

## If you suspect a takeover

Signs: a username you do not know, the right password reported as wrong, your 2FA codes no longer accepted, a "settings file changed outside Naota" alert, or an unknown device on the Safety tab. Do this, in this order:

1. **Take the account back.** On Hostinger, add `NAOTA_ADMIN_USER` and `NAOTA_ADMIN_PASSWORD` (a NEW password) in the Environment box and redeploy. Naota resets the account, keeps 2FA and signs out every old session.
2. **The 2FA is not yours?** Add `NAOTA_RESET_2FA=1` in the same step. Naota removes 2FA once as it starts. It works once per value; to use it again later, give it a different value, such as the date (`NAOTA_RESET_2FA=2026-11-09`).
3. **Sign in and open My account > Safety.** Read the sign-in history (IP, device, time) and press **Sign out everywhere else**.
4. **Switch 2FA on again** with your phone, and keep the 8 recovery codes somewhere safe.
5. **Remove `NAOTA_ADMIN_PASSWORD` and `NAOTA_RESET_2FA` from the Environment box** and redeploy. The account stays as it is. The password is written there as plain text, so do not leave it.
6. **Find out how they got in.** Whoever changed the settings file had access to the server. Look for SSH keys you do not know (`cat /root/.ssh/authorized_keys`), change the root password (`passwd`), change your Hostinger account password and switch on its 2FA, and block port 7777 in the firewall once an HTTPS domain works.
7. **Replace the connection keys** stored in Naota (POS, Cloudflare, Gmail, Zalo, API keys), starting with those for money and customer data: someone on the server may have read them.
8. **Look for anything left behind**: recurring jobs, reminders, agents, plugins or MCP servers you do not recognise; on the server, run `crontab -l`.

From this version, the Hostinger compose closes port 7777 to the Internet once `DOMAIN_NAME` is set (HTTPS through the domain only). Without a domain the port stays open as before, since it is the only way in.

## Stopping CSRF and DNS rebinding

This layer runs in the background and needs nothing switched on, but it is worth knowing because it sometimes explains a puzzling 403.

The problem: the dashboard listens on `localhost:7777`. When you have **not** set a password, any web page open in your browser can still send a POST request to `http://localhost:7777/...`. The browser stops that page from READING the answer, but not from sending the request, so the action still happens. An attacker can also point one of their domains at `127.0.0.1` to get past origin checks.

Naota closes both routes with a check that sits in front of the login check itself:

| Case | What happens |
|---|---|
| A WRITE request (POST/PUT/DELETE/PATCH) whose `Origin` differs from Host and is not on the allowed list | Blocked: 403 with "cross-origin request blocked" |
| A request with an unknown domain (Host) while the login check is **not** on | Blocked: 403 with "host not allowed" |
| Same origin (Origin matches Host) | Let through |
| A client that is not a browser (no `Origin` sent, for example the CLI, curl, MCP) | Let through |
| Host is an IP address | No Host check is done |

The allowed list holds `localhost`, `127.0.0.1`, `::1`, `0.0.0.0`, the custom domain you set in **Preferences → Web address & SSL**, and every name in the `NAOTA_ALLOWED_HOSTS` environment variable (separated by commas).

When you may need to change this: running Naota behind a reverse proxy on a domain that is not declared in the app, while **no** password is set. Naota then treats the domain as unknown and answers 403. The fix: set a password (with the login check on, the Host check steps aside), or add the domain to `NAOTA_ALLOWED_HOSTS`.

## Blocking search engines and AI bots

This layer also runs in the background and needs nothing switched on. It is for the day the admin link gets out: pasted into a group chat by mistake, listed in public SSL certificate logs, or found by an Internet scanner. Google then keeps the page out of its results, and AI bots read nothing, not even the sign-in screen.

| Layer | Effect |
|---|---|
| `X-Robots-Tag: noindex` header | Sent with EVERY reply from Naota (sign-in page, share links, error pages), so any page a search engine does reach is left out of its results. |
| `/robots.txt` | Tells AI bots (GPTBot, ClaudeBot, PerplexityBot, CCBot...), SEO tools and every unknown robot not to fetch anything. |
| 403 reply | A request that calls itself an AI bot, search engine, SEO tool or scanner (Shodan, Censys), or signs itself as a bot (`Signature-Agent`), gets 403 and sees nothing of the page. |

Never blocked: real people's browsers (including those inside Zalo, Facebook and Coc Coc), link previews when a link is pasted into Zalo, Telegram, Facebook, Slack or Discord, webhooks and OAuth callbacks from outside services, share links `/s/...` (they still carry `noindex`, so they never reach Google), Naota Gate (ChatGPT and Claude calling into Naota), the CLI, `curl` and tools running on this machine.

Why `robots.txt` does not block Google: Google can only drop a page it is able to read. If `robots.txt` blocks it, Google never reads the page, never sees `noindex`, and can still show the bare link when another page points to it. Letting Google in and answering 403 with `noindex` is what removes the link for good.

A quick test against your server (put in your domain):

```bash
curl -s -o /dev/null -w "%{http_code}\n" -A GPTBot https://your-domain/
```

It has to print `403`. A browser still opens the page normally.

This layer only catches bots that GIVE their name. A bot pretending to be Chrome still only sees the sign-in screen, so the password and 2FA stay your main protection. If a service you use gets blocked by mistake because its name is on the list, set `NAOTA_BLOCK_BOTS=0` and restart: only the 403 layer goes off, and the `noindex` header and `robots.txt` stay.

## API tokens: the door for the CLI and scripts

The login cookie only works in a browser. When you want [the Naota CLI](24-cli.md) or a script to call Naota, you need a different key: an **API token**, made at **Integrations > API token to use the CLI** (Advanced group, the same page as webhooks: both are doors for another program to call Naota).

The key point: **there are no tokens to begin with**. Until you create one yourself, no token exists and the only way in is the browser. Opening another door to the Internet has to be something you do on purpose.

How Naota handles tokens:

| Rule | Reason |
|---|---|
| Two levels: **chat access only** and **can do everything** | Chat only follows an ALLOWED list (`/chat`, `/version`, `/health`, `/sessions`). An allowed list, not a blocked list, because with a blocked list every new endpoint added to Naota would be open to the narrow token automatically. |
| Only a SHA-256 hash is kept on disk | Someone who can read the server's settings file still cannot get the token. The real string is shown exactly once, when it is made. |
| Compared with `compare_digest` | A normal string comparison stops at the first different character, and that tiny time difference is enough to guess a token one character at a time. |
| The token goes in the `Authorization` header, never in the query string | Query strings end up in the logs of every proxy on the way. |
| **A token cannot make a token** | Making a token needs a browser session. Without this rule, one leaked token would let its holder make new tokens for ever, and cancelling the leaked one would be pointless. |
| But a token **can cancel itself** | If you lose a laptop and cannot open a browser, you still need to be able to take that key away immediately. |
| More than 10 failures in 5 minutes blocks that IP for 15 minutes | Written to `auth_audit.jsonl` with only the first 12 characters (log files are often attached to bug reports). An attempt to guess a token shows up instead of going on quietly for months. |

The token list shows when each token was **last used**. If you see a token you do not recognise being used regularly, cancel it straight away; cancelling works at once and cannot be undone.

## Encrypted secrets in settings.json

Sensitive fields in `settings.json` are not kept as plain text. Naota encrypts them with Fernet (AES-128-CBC + HMAC) before writing to disk and decrypts them when reading. An encrypted value starts with `enc:`.

Fields that are encrypted:

| Field | What it holds |
|---|---|
| `model.openrouter_key` | The OpenRouter API key |
| `model.anthropic_api_key` | The Anthropic API key |
| `model.openai_api_key` | The OpenAI API key |
| `model.gemini_api_key` | The Google Gemini API key |
| `model.openai_oauth.access_token` / `refresh_token` / `id_token` | The tokens from signing in to ChatGPT |
| `telegram.token` | The Telegram bot token |
| `backup.token` | The GitHub PAT used for backing up the brain |
| `voice.elevenlabs_key` | The ElevenLabs API key |

The encryption key is in the **`.secret_key`** file in the state folder (`NAOTA_STATE_DIR`; on Docker, `/data/state/.secret_key`). The file is made once and never goes into git.

What this means in practice:

- **Copy `settings.json` to another machine without `.secret_key` and every key is lost.** Naota sees `enc:` but cannot decrypt it, so it gives back an empty value and you have to type every key in again. This is on purpose: better to make you type them again than to leave keys exposed.
- **Back up the two together**, `settings.json` and `.secret_key`, and keep both equally private.
- If the machine does not have the `cryptography` library, Naota cannot encrypt: secrets fall back to the `plain:` prefix and the server writes a warning in the log. Install it with `pip install cryptography` and restart to get encryption back.
- Older values with no prefix (saved before encryption existed) are still read normally and are wrapped in `enc:` the next time they are written.

## How the protection works (for the curious)

| Mechanism | What really happens |
|---|---|
| Storing the password | The real password is never kept. Naota hashes it with PBKDF2-HMAC-SHA256 (120,000 rounds) and a random salt. |
| Login session | Given through the `naota_session` cookie, marked `httponly` (JavaScript cannot read it) and `samesite=lax`. |
| How long a session lasts | At most **30 days**, then it expires and you have to sign in again. |
| Sessions after a restart | Sessions are saved to a file, so **restarting the server does not sign you out**. |
| Protection against guessing | Failures are counted per IP. Enough failures in a row (8) lock that IP for about 5 minutes, and every failure is slowed by half a second. While locked, Naota says there were too many failed attempts and asks you to try again in a few minutes. |
| Secure cookie over HTTPS | When you use a **custom domain** with HTTPS on (Caddy On-Demand TLS), the cookie is marked `secure` (only sent over HTTPS). |
| CORS | Only open to `localhost` / `127.0.0.1` / `::1` (handy while developing). Other web pages cannot read the API from a browser. |
| The CSRF check | Blocks write requests from other origins, and blocks unknown Hosts while login is off (see the section above). |
| Blocking bots | `noindex` on every reply, `/robots.txt`, and 403 for AI bots, search engines, SEO tools and scanners that name themselves (see the section above). |
| Secrets on disk | API keys and tokens in `settings.json` are encrypted with Fernet using `.secret_key` in the state folder. |

About the `secure` cookie: by default Naota does **not** require it, so it works over both HTTP and HTTPS (this avoids a sign-in loop behind an HTTP proxy that serves paths like `http://host/PORT/`). If you are sure you use HTTPS from end to end, set `NAOTA_SECURE_COOKIE=1` in the environment (see [.env configuration](16-env-configuration.md)). When you use the proper custom domain, Naota switches `secure` on by itself without that variable (based on the Host matching the domain, not guessed from `X-Forwarded-Proto`).

## Buttons and messages at a glance

| Button or message | Where it is | Result |
|---|---|---|
| **Make a password** | My account → Sign-in details (when there is no password) | Makes the admin account and gives you a session at once |
| **Update password** | The same place, once a password exists | Changes the password and/or the username. The current password is needed; afterwards every other session is signed out |
| **Sign out** | My account → Sign-in details | Ends this browser's session and reloads the page |
| **Disable login** | My account → Sign-in details | Removes the password and signs out every session (asks you first) |
| **Save** | My account → Workspace | Changes the workspace name that is shown |
| 🔒 Password in place · account: ... | Sign-in details | An admin exists; the username comes right after the colon |
| No password set, anyone opening the dashboard can use it. Set a password before putting it on a VPS. | Sign-in details | There is no admin yet |
| ✅ Your account is saved. | Sign-in details | The password was set |
| ⚠ The password needs 8 characters or more. | Sign-in details | The page stops it before sending, at the same limit as the server |
| ⚠ Current password is wrong. | Sign-in details | The password in **Your current password** was typed wrong, and nothing was changed |
| **Lost your password?** | Sign-in screen | Clicking it explains how to run `reset-auth.bat` (Mac: `reset-auth.command`), or how to change `NAOTA_ADMIN_PASSWORD` on a server |
| **Can't remember your current password?** | My account, below Update password | Windows/Mac: opens the folder with the reset file already selected. Server: explains the steps in the (i) popup |

## Good habits

- **Always make the admin before going public.** The surest way is to set `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` when you deploy, so the server is never without an admin.
- **Use a password that is long enough.** At least 8 characters; a long phrase that is hard to guess is better.
- **Use HTTPS when connecting from outside.** Use a custom domain (a Hostinger `*.hstgr.cloud` name, for example) or Cloudflare Tunnel instead of opening port 7777 to the Internet. How to point a domain and switch on HTTPS: [Branding and custom domains](15-branding-and-domains.md).
- **Localhost with a tunnel you run yourself means setting `NAOTA_REQUIRE_LOGIN=1`.** When the machine only listens on localhost but you run a tunnel (cloudflared, ngrok...) outside Naota, Naota cannot tell it is public, so require login yourself. The **Use from anywhere** section in Preferences does not need this: Naota knows its own tunnel is on, requires login, and only starts it once a password is set.
- **Switch on two-step sign-in (2FA) right after your first sign-in.** If the password leaks, a stranger still does not have the TOTP code on your phone.
- **Back up `.secret_key` together with `settings.json`.** If either is missing, you will have to type every API key in again.

## When something goes wrong

**Pressing Update password says "an account already exists, please sign in".**
This was a bug in earlier versions and is now fixed. If the open page still has the old version cached in the browser, reload with Ctrl+F5 (Cmd+Shift+R on a Mac) and repeat section C.

**After changing the password, your phone (or another machine) asks you to sign in again.**
That is intended. Changing the password ends every old session, so someone who borrowed your machine cannot keep using it. Sign in again with the new password and you are done.

**The right username and password still send you back to the sign-in screen (a sign-in loop).**
Usually the `secure` cookie is on while you connect over HTTP (many proxies serve HTTP with paths like `http://host/PORT/`). Do not set `NAOTA_SECURE_COOKIE` unless you are sure of HTTPS from end to end. If you already set it, remove the variable and restart the server.

**You see "too many failed attempts, try again in a few minutes".**
You (or someone on the same IP) typed the wrong password too many times. Wait about 5 minutes and try again. Restarting the server also resets the count.

**Everything answers 403 "host not allowed".**
You are reaching Naota through a domain it does not know, and no password is set. Add that domain to `NAOTA_ALLOWED_HOSTS`, or enter it under **Preferences → Web address & SSL**, or simply set a password.

**Everything answers 403 "cross-origin request blocked".**
You are calling the Naota API from another page (a script, a browser extension, someone else's iframe). This is the CSRF layer doing its job. If it is your own tool, add its hostname to `NAOTA_ALLOWED_HOSTS`.

**The password is forgotten.**
On Docker or Hostinger: change `NAOTA_ADMIN_PASSWORD` (and `NAOTA_ADMIN_USER` if you like) in the Environment box and redeploy. When it starts, Naota sees that the value is different from last time and resets the admin to it; 2FA stays on and every old session is signed out. If you leave the value unchanged, nothing happens, so a password you set in the dashboard is not overwritten at every restart.

On a VPS installed directly with `install.sh` (systemd): SSH in, change the `NAOTA_ADMIN_PASSWORD` line in the `.env` file in the Naota install folder to the new password (add it if it is not there), then run `sudo systemctl restart naota`. Naota resets the account to the new value, just as on Hostinger.

On Windows and Mac, the Naota install folder comes with **`reset-auth.bat`** (Windows) and **`reset-auth.command`** (Mac). Double-click it and the old password is gone; open Naota again and set a new one on the My account page. Still signed in? Go to **My account** and press **Can't remember your current password?** so Naota opens the right folder. If the script cannot be used: edit or delete the `auth` section of `settings.json` in the state folder (Docker: `/data/state`) and restart; or set the admin again with `NAOTA_ADMIN_PASSWORD` after deleting the old `auth` section. If you delete it by hand without `NAOTA_ADMIN_PASSWORD`, only a browser on the machine running Naota can create the new account (see section C).

**Every API key is empty after moving to a new machine or restoring a backup.**
You copied `settings.json` without `.secret_key`. They cannot be recovered: type the keys again on the Models page, the My channels page and Preferences. Next time, bring both files.

**Login is switched off but it still asks for an account.**
The server is still public (or `NAOTA_REQUIRE_LOGIN=1` is set). In that case Naota does not let login go away completely; it makes you create the account again. To run without a password, the server must listen only on localhost.

## See also

- [Getting started and first setup](01-getting-started.md) - setting Naota up and making the first admin.
- [Branding and custom domains](15-branding-and-domains.md) - pointing a domain and switching on HTTPS automatically.
- [.env configuration](16-env-configuration.md) - the security environment variables (`NAOTA_HOST`, `NAOTA_REQUIRE_LOGIN`, `NAOTA_ADMIN_USER/PASSWORD`, `NAOTA_SECURE_COOKIE`, `NAOTA_ALLOWED_HOSTS`, `NAOTA_STATE_DIR`).
- [Plugins](20-plugins.md) - why plugins you install yourself have to be allowed through an environment variable.
- [The Naota CLI (terminal)](24-cli.md) - using an API token to call Naota from another machine.
- [Troubleshooting and FAQ](17-troubleshooting.md) - more errors people often meet.
