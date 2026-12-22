# The Naota CLI: talking to Naota from a terminal

*[Tiếng Việt](../24-cli-terminal.md) · **English***

The Naota CLI is a small program for your terminal. With it you can type `naota "how is revenue this week"` and get an answer. No browser needed. The answer comes from your own Naota: the same brain, the same memory, the same connected MCPs and the same chat history.

> **Read this first:** the CLI **is not Naota**. It only carries your messages to Naota. A Naota server must be running somewhere, on this computer or on a VPS. With no server, the CLI can do nothing. It tells you so in plain words, not with a confusing network error.

## What it gives you

- **Another way in.** The web dashboard and Telegram are two ways to reach Naota. The terminal is one more. Behind all of them is the same Naota.
- **Quick questions or long chats.** Ask once and quit with `naota "..."`. Or keep talking with `naota chat`.
- **Several Naotas.** Keep one profile for your home machine and one for your VPS. Pick one with `--profile`.
- **Work without leaving the terminal.** Queue Kanban jobs, look inside the brain, list loops, check the server.
- **Clean output for scripts.** The answer goes to stdout. Everything else goes to stderr. So `naota "summarise this week" > report.md` saves only the answer.
- **Answers made for a terminal.** Naota knows it is talking to a terminal. It skips markdown tables and pictures, and it writes full file paths you can copy.

## Install it

You need Python 3.9 or newer. The CLI needs only **one** library (`httpx`). It installs fine on a computer that has never had Naota.

```bash
pip install naota-cli

# or, inside a cloned Naota repo, install from the source folder:
pip install ./cli
```

You now have a `naota` command. Run `naota --help` to check.

## Step 1: make a token in the dashboard

The server only listens to outside programs that show a token. **A new Naota has no tokens at all.** So nobody gets in this way until you make one.

1. Open the account menu at the bottom of the left rail. Under **Advanced**, open **Integrations**. Pick the **API token to use the CLI** tab. It sits next to webhooks, because both let another program talk to Naota.
2. Give the token a name you will know later, like "my laptop". If you ever turn it off, you will know which one it is.
3. Pick **What it can do**:
   - **Just for chat**: the token can reach `/chat`, `/version`, `/health` and `/sessions`. That is enough to ask questions and read past chats. Pick this if you only want to ask.
   - **Can do everything**: the same as being signed in on a browser. You need it for `naota task add`, `naota brain` and `naota loops`.
4. Click **New token**. Copy it right away. You see it **only once**. The server keeps only a scrambled fingerprint (a hash) of it, so it can never show it again.

Lost a token? Nobody can look it up. Make a new one and revoke the old one. This is on purpose.

## Step 2: tell the CLI where your Naota is

```bash
naota login https://your-naota.com                     # the CLI asks for the token
naota login https://your-naota.com --token nts_xxxxx   # or give it on the same line
```

When the CLI asks, paste the token in.

Before it saves anything, the CLI **really connects once**. A wrong address or a bad token shows up now, not later at your first question.

The settings go into `~/.naota/config.json`. The file has `600` permissions, so only you, the owner of the computer, can read it. It holds your token, so keep it out of code repos and public backups.

### More than one Naota

```bash
naota login http://localhost:7777 --name home
naota login https://naota.company.com --name company --brain brain-company
naota --profile company "how is the company side this week"
naota profiles          # every saved profile; * marks the default
```

### Environment variables (for CI, Docker, servers)

These win over the config file. Use them when you do not want the token saved on disk.

| Variable | What it holds |
|---|---|
| `NAOTA_URL` | the Naota server address |
| `NAOTA_TOKEN` | the API token |
| `NAOTA_BRAIN` | the brain to use when you do not name one |
| `NAOTA_PROFILE` | the profile to use when you do not name one |

## Everyday use

### Ask one question

```bash
naota "how is revenue this week"
naota "summarise last week's notes"
```

No extra word to remember. Just type the question. In a normal terminal you also see what Naota is doing before the answer, such as which MCP it calls or which file it reads.

### Keep a conversation going

```bash
naota chat
```

Type, press Enter, read, type again. The whole chat keeps one conversation id, so Naota remembers what you said. Ask "and last month?" and it knows what you mean. To leave, press `Ctrl+D` or type `/thoat` (`/quit` and `/exit` work too).

Want to come back to the same chat later? Give it a name:

```bash
naota chat --session sales-august
```

### Use it in scripts

This is where the CLI shines. The answer goes to stdout and the progress lines go to stderr. So when you send the output to a file, the file stays clean:

```bash
naota "write a summary of this week's sales" > weekly-report.md
naota -q "how are things today" | mail -s "Naota" boss@company.com
```

`-q` hides the progress lines too. When something fails, the CLI ends with a non-zero exit code and **prints nothing to stdout**. So `&&` in a script behaves the way you expect.

### Check the server

```bash
naota status
```

You see the Naota version, whether a newer version is out, which brain engine is running, the token saving level, and how much it saved in the last 24 hours.

### Queue work, look at the brain, list loops

These need a **Can do everything** token.

```bash
naota task add "draft a post about the new product"     # put one job on the Kanban board
naota task add "run the monthly report" --mode auto     # levels: suggest (default), auto, full
naota tasks                                              # each job and its column

naota brain ls                                           # the top of the brain
naota brain ls "05 - Data Cache"
naota brain cat "Memory/MEMORY.md"

naota loops                                              # loops that are on, with their level
```

Queued work runs in the background on the server. The result comes back to the place you queued it from. Watch it on the **Tasks** page of the dashboard, or run `naota tasks` again.

### Start Naota on this computer

Is Naota itself installed here (the repo cloned on this machine)? Then run:

```bash
naota up
```

The CLI looks for the install in three places: the `NAOTA_HOME` variable, the folder you are in, and `~/naota`. It starts Naota and saves a `local` profile, so next time a plain `naota "..."` just works. If Naota is already running, it sees that and does not start a second one.

If it finds no install, it says so clearly: **`naota up` has no server inside it**. You can then:

- set `NAOTA_HOME` to the Naota folder;
- run the command from inside the Naota folder;
- or use `naota login` to reach a Naota on another machine.

## Taking care of tokens

Open **Integrations**, tab **API token to use the CLI**. Each token shows its name, its first 12 characters, its scope and when it was **last used**. See a token you do not know that keeps being used? Cancel it now.

**Cancel token** turns a token off at once. Every machine that uses it is cut off. You cannot undo this.

How Naota keeps tokens safe:

- **It stores only a hash (SHA-256).** Even someone who reads the server's settings file cannot get the token back.
- **A token cannot make new tokens.** Only a signed-in browser can. So if a token leaks, the person who has it cannot make more. Revoke it and the problem is over.
- **A token can revoke itself.** Lost your laptop and no browser nearby? You can still shut that token down.
- **Too many wrong tokens get blocked.** More than 10 bad tokens in 5 minutes locks that IP out for 15 minutes. Every failure goes into `auth_audit.jsonl` with only the first 12 characters, because log files often get shared in bug reports. Someone guessing tokens gets noticed fast.

## Problems and fixes

**"Not connected to any Naota"**: run `naota login <address>` first.

**Error 401 or "invalid token"**: the token is wrong or was revoked. Make a new one in Integrations and run `naota login` again.

**Error 403 on `naota task add` or `naota brain ls`**: your token is **Just for chat**. These commands need **Can do everything**.

**Blocked for a while**: too many wrong tokens in a row. Wait 15 minutes, or restart the Naota server.

**Cannot connect**: check that the Naota server is running (`naota status`, or open the dashboard in a browser). On a VPS, check the port and the domain.

**Vietnamese letters look broken on Windows**: run `chcp 65001` in the terminal first, or use Windows Terminal instead of the old cmd.exe.

More help: [17 - Troubleshooting and FAQ](17-troubleshooting.md).

## Why the CLI needs a server

You may ask: why not make the terminal a full agent on its own?

Because much of what Naota does needs a program that **keeps running**:

- loops that come back on a timer;
- reminders that wait for their time;
- the MCP Hub, which keeps its links to your POS and ad accounts open;
- the capability store and its list of what is installed;
- the token saver, which learns from one turn to the next.

A command that stops when you stop typing cannot do any of this.

A second, separate Naota inside the CLI would mean copying all of it. The two copies would slowly drift apart, and the one used less would pile up bugs. So the CLI talks to **the very same core** as the dashboard and Telegram. The good part: anything new in Naota works in the CLI right away, and nothing has to be fixed twice.

## See also

- [02 - Chat and voice](02-chat-and-voice.md): chatting in the web dashboard.
- [11 - The Telegram channel](11-telegram.md): Naota in your phone's chat app.
- [14 - Security and accounts](14-security-and-accounts.md): passwords, signing in, encrypted secret keys.
- [21 - Work (Kanban)](21-kanban-work.md): where the jobs from `naota task add` really run.
