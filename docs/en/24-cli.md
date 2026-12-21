# The Naota CLI: talking to Naota from a terminal

*[Tiếng Việt](../24-cli-terminal.md) · **English***

Install one small package on your computer and you can type `naota "how is revenue this week"` straight into a terminal, with no browser at all. The answer still comes from your own Naota, with the same brain, memory, connected MCPs and conversation history.

> **Before anything else:** the Naota CLI **does not contain Naota**. It only speaks for you. On the other end there has to be a running Naota server, on this computer or on a VPS. Without a server the CLI cannot do anything, and it tells you that in plain words instead of showing a vague network error.

## What you get

- **One more channel** next to the web dashboard and Telegram. It is the same Naota; you are just reaching it from somewhere else.
- Ask a single question and exit (`naota "..."`), or keep a conversation going (`naota chat`).
- Talk to more than one Naota: one profile for the home machine, one for the VPS, chosen with `--profile`.
- Queue Kanban work, browse the brain, list loops and check the server, all without leaving the terminal.
- **Works inside scripts.** The answer is written to stdout and everything else to stderr. `naota "summarise this week" > report.md` therefore gives you only the content, with no status lines mixed in.
- Naota knows when it is talking through a terminal and answers to suit: no markdown tables, no embedded pictures, and full file paths so you can copy and use them.

## Installing

You need Python 3.9 or later. The package depends on exactly **one** library (`httpx`), so it installs cleanly even on a machine that has never seen Naota.

```bash
pip install naota-cli
```

To install from source, if you cloned the Naota repo:

```bash
pip install ./cli
```

You now have a `naota` command. Try `naota --help` to make sure.

## Step 1: make a token in the dashboard

The Naota server ignores commands from outside unless they carry a token. **There are no tokens to begin with**, so this door stays shut until you make one yourself.

1. In the dashboard, open **Integrations** (in the **Advanced** group of the left rail) and choose the **API token (for the CLI)** tab. It shares a page with webhooks, since both let another program call Naota.
2. Name it so you will recognise it, "my laptop" for instance. Then, if you ever revoke it, there is no doubt which one you mean.
3. Pick the scope:
   - **Chat only** - covers `/chat`, `/version`, `/health`, `/sessions`. That is enough to ask questions and look at history. Pick this if asking is all you will do.
   - **Full power** - the same as being signed in through a browser. Needed for `naota task add`, `naota brain` and `naota loops`.
4. Press **Create token**. The token is shown **one time only**: the server keeps just a hash of it and cannot show it again. Copy it right away.

A lost token cannot be looked up. You can only make a new one and revoke the old one. That is intentional.

## Step 2: point the CLI at your Naota

```bash
naota login https://your-naota.com
```

It asks you for the token; paste it in. You can also pass it on the command line:

```bash
naota login https://your-naota.com --token nts_xxxxx
```

The CLI **tries the connection for real** before it saves anything. A wrong address or a bad token shows up now, not at your first question.

Settings are written to `~/.naota/config.json` with `600` permissions, so only the owner of the machine can read the file. It contains the token: keep it out of repos and public backups.

### More than one Naota

```bash
naota login http://localhost:7777 --name home
naota login https://naota.company.com --name company --brain brain-company
naota --profile company "how is the company side this week"
naota profiles          # show every saved profile; * is the default one
```

### Using environment variables instead (CI, Docker, servers)

These variables win over the config file. Handy when you would rather not keep the token on disk:

| Variable | Holds |
|---|---|
| `NAOTA_URL` | the address of the Naota server |
| `NAOTA_TOKEN` | the API token |
| `NAOTA_BRAIN` | the brain to use by default |
| `NAOTA_PROFILE` | the profile to use by default |

## Day to day

### One question

```bash
naota "how is revenue this week"
naota "summarise last week's notes"
```

There is no subcommand to remember: type the question and it runs. In an interactive terminal you also see progress lines (which MCP Naota is calling, which file it is reading) before the answer.

### A running conversation

```bash
naota chat
```

Type, press Enter, read the reply, type again. The whole session uses one conversation id, so Naota follows the thread: a follow-up like "and last month?" is understood in the context of what you just asked. Leave with `Ctrl+D` or `/thoat`.

To pick up the same thread next time, choose the session id yourself:

```bash
naota chat --session sales-august
```

### Inside scripts

This is where the CLI earns its place. Answers go to stdout and progress to stderr, so redirecting gives you a clean file:

```bash
naota "write a summary of this week's sales" > weekly-report.md
naota -q "how are things today" | mail -s "Naota" boss@company.com
```

`-q` also hides the progress lines. If something fails, the CLI exits with a non-zero code and **writes nothing to stdout**, so `&&` works as expected in a script.

### Server status

```bash
naota status
```

This shows the Naota version, whether an update is available, which brain engine is running, the current token saving level, and how much it saved in the last 24 hours.

### Queueing work, browsing the brain, listing loops

These need a **full power** token.

```bash
naota task add "draft a post about the new product"     # put one job on the Kanban board
naota task add "run the monthly report" --mode auto     # levels: suggest (default), auto, full
naota tasks                                              # jobs and the column each one sits in

naota brain ls                                           # what is at the top of the brain
naota brain ls "05 - Data Cache"
naota brain cat "Memory/MEMORY.md"

naota loops                                              # loops that are on, and their level
```

Queued work runs in the background on the server. The result comes back to wherever you queued it from. Follow progress on the **Work** page of the dashboard, or run `naota tasks` again.

### Starting Naota on this same machine

If Naota itself is installed here (the repo is cloned):

```bash
naota up
```

The CLI locates the install (via the `NAOTA_HOME` variable, the current folder, or `~/naota`), starts it, and saves a `local` profile so plain `naota "..."` works next time. If Naota is already running, it notices and does not start a second copy.

If no install can be found, it says so directly: **`naota up` does not carry the server inside it**. You then have three options: set `NAOTA_HOME`, run it from inside the Naota folder, or use `naota login` to reach a Naota elsewhere.

## Looking after tokens

Open **Integrations > API tokens** in the dashboard (Advanced group). Each token is listed with its name, its first 12 characters, its scope and when it was **last used**. If a token you do not recognise keeps getting used, revoke it at once.

**Revoke** kills a token on the spot. Every machine using it is cut off immediately, and this cannot be undone.

How Naota protects tokens:

- **Only a hash (SHA-256) is stored.** Someone who can read the server's config file still cannot recover the token.
- **A token cannot make another token.** New tokens need a signed-in browser. If one leaks, the holder cannot create more, so revoking it ends the problem.
- **A token can revoke itself, though.** If you lose a laptop and cannot get to a browser, you can still shut that credential down.
- **More than 10 bad tokens within 5 minutes locks that IP out for 15 minutes.** Every failure is logged in `auth_audit.jsonl`, with only the first 12 characters, since log files often end up attached to bug reports. Someone guessing tokens gets noticed instead of trying quietly for months.

## Problems and fixes

**"Not connected to any Naota"** - run `naota login <address>` first.

**A 401 or "invalid token"** - the token is wrong or has been revoked. Make a new one under Integrations > API tokens and run `naota login` again.

**A 403 on `naota task add` or `naota brain ls`** - you are using a **chat only** token. These commands need a **full power** token.

**Temporarily blocked** - too many bad tokens in a row. Wait 15 minutes or restart the Naota server.

**Cannot connect** - make sure the Naota server is still up (`naota status`, or open the dashboard in a browser). For a VPS, check the port and the domain.

**Vietnamese characters look broken on Windows** - run `chcp 65001` in the terminal first, or use Windows Terminal rather than the old cmd.exe.

More in [17 - Troubleshooting and FAQ](17-troubleshooting.md).

## Why the CLI does not run on its own

A reasonable question: why not make the terminal a complete agent with no server behind it?

Because most of what makes Naota useful needs a process that **stays alive**: loops that come round on a timer, reminders waiting for their moment, the MCP Hub keeping connections open to the POS and the ad platform, the capability store holding its registry, the token-saving runtime learning from turn to turn. A command that exits the moment you stop typing cannot host any of that.

A second, separate implementation would mean copying all of it and watching the two copies drift, with the less-used one quietly collecting bugs. So the CLI talks to **the exact same core** that the dashboard and Telegram use. The benefit: whatever is added to Naota shows up in the CLI straight away, and nothing has to be fixed twice.

## See also

- [02 - Chat and voice](02-chat-and-voice.md) - chatting in the web dashboard.
- [11 - The Telegram channel](11-telegram.md) - Naota in your phone's messenger.
- [14 - Security and accounts](14-security-and-accounts.md) - passwords, sign-in, encrypted secret keys.
- [21 - Work (Kanban)](21-kanban-work.md) - where the jobs queued by `naota task add` actually run.
