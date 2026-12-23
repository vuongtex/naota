# Models & engines

*[Tiếng Việt](../10-models-va-engine.md) · **English***

The **Models** page decides which "brain" Naota thinks with. Here you sign in to AI providers, put them in the order they should be used (the top card is the main model, the ones under it are fallbacks), pick a model and a thinking level for each provider, and pick a cheaper model for background work. In short, this page sets how clever Naota is and whose quota it uses.

New to Naota? Start with [Getting started & first-run setup](01-getting-started.md). To give Naota outside tools, see [Connections & business data](09-connections-and-business-data.md).

## The idea

Naota can run on many "engines" (AI providers). The ones you have connected sit in a single **Order of use** list. The top card is **MAIN**, the model you chat with. The cards below it are **Fallback 1, 2...**, and chat drops to the next one by itself when the card above has used up its quota. Two more settings sit beside that:

- **Behind-the-scenes model**: a cheaper model for the work Naota does while you are away, such as loops, Kanban work, reminders, self-learning and reading in sources.
- **Effort (thinking level)**: how much the model thinks before it answers. Every provider card has its own level, and so does the background model.

The key point: **switching models does NOT take any ability away from Naota.** Every provider gets the same toolkit through Naota's connection hub (MCP Hub): your Connections, reading and writing files in the brain, skills, queueing Kanban work (the `naota_task` tool), and creating agents, workflows, loops and reminders (the `naota_schedule` tool).

| Route | Provider | Naota MCP · brain file tools · skills | Shell commands |
|---|---|---|---|
| Via **Claude Code** | Claude Code | Yes, native MCP and native skills | **Yes** (built in) |
| Via **Codex** | OpenAI OAuth (ChatGPT) | Yes: MCP through the hub (local connections like Zalo/Webcake too), plus Codex's OWN MCP list (servers you added with `codex mcp add`), plus skills through the router (`naota_use_skill` or reading the `skills/` files) | **Yes** (built in) |
| Via **Antigravity CLI** | Google Antigravity CLI (`agy`) | Yes: MCP through the hub (written to `~/.gemini/config/mcp_config.json`, see B1b), plus skills through the router | **Yes** (built in) |
| **Direct API** | OpenRouter | Yes: MCP through the hub, vault file tools, skills through the router | In your own chats, through `naota_terminal` |
| **Direct API** | OpenAI (API) | Yes, the same | The same |
| **Direct API** | Anthropic (API) | Yes, the same | The same |
| **Direct API** | Google Gemini (API) | Yes, the same (the Connections page no longer reports it wrongly) | The same |
| **Direct API** | Groq (API) | Yes, the same | The same |
| **Direct API** | DeepSeek (API) | Yes, the same | The same |
| **Direct API** | Ollama Cloud | Yes, the same | The same |

### What API engines still lack

It is easy to think API engines cannot touch the shell or the web. That is out of date. In your own chats (the dashboard, Telegram, the Coding page, your background work), with the **Full access** permission, an API engine gets a real shell through `naota_terminal`, web search and page reading through `naota_web_search` and `naota_web_fetch`, and tools to read, edit and search files. A chatbot that talks to your customers gets none of these.

What API engines really do not have:

- **Task**, starting several sub-agents that work side by side in one turn.
- **Resuming an earlier CLI session**. An API engine rebuilds its context on every turn.

API engines also have a **limit on tool rounds per turn**. In your own turns it is 500 by default (set `NAOTA_MAX_TOOL_ROUNDS_CODING` from 1 to 2000, or 0 for no limit); a bot talking to customers gets 30 (`NAOTA_MAX_TOOL_ROUNDS`, at most 120). A model that keeps repeating the same calls is stopped earlier than that. Answers stream word by word, just like the CLI engines, even on turns that **call tools**.

Everything else is the same: every connected MCP, reading and writing brain files, reading a file you just attached or pasted into the chat, skills, Kanban work, loops and reminders, creating agents, workflows and skills (they are only `.md` files in the vault), making images and using plugin tools.

> **API engines can read your attachments.** `naota_read_file` used to see only inside the brain, but files you drag or paste into the chat go to `.staging`, which is outside it, so API engines failed and asked you to copy the file into the brain. The tool now also takes the path of a file you just attached. It is still limited to that attachment folder and still read-only: writing stays locked to the brain, and a chatbot talking to your customers cannot see these files.

> **API engines can queue Kanban work.** The old way was `POST /kanban/task`, which needs Bash and curl, so only Claude Code and Codex could do it, although the docs said every brain could. The `naota_task` tool in the hub now makes that true.

Put simply: **the abilities live in Naota, not in the model.** The CLI engines (**Claude Code** on a Claude plan, **Codex** on a ChatGPT plan, **Antigravity CLI** on a Google plan) use a plan you already pay for and have their own shell built in. The API providers only need an API key and do everything else too, including orchestration, loops and skills. In a Workflow, each agent can also pick its own model; see [Agents & Workflows](07-agents-and-workflows.md).

## Finding it

1. Open the Naota dashboard (port `7777` unless you changed it).
2. In the left rail, open the **Setup** group and click **Models**.
3. The **Online models** tab has 2 blocks, in this order: **◆ Order of use** ("providers you're signed in to; the card on top is MAIN") and **◆ Behind-the-scenes model** ("repeating jobs · task board · reminders · learning on its own"). At the bottom is **＋ Add another provider (N)**, which shows the providers you have not connected yet. If no provider is signed in (your first visit), that button moves to the **top** with the list already open. Each block has an (i) button by its name with a short explanation.

> **The Models page is simpler than before.** It used to have 4 blocks (**◆ Main Model**, **◆ Providers**, **◆ Behind-the-scenes model**, **◆ Reasoning**) and a separate Telegram model box. Main Model and Providers became **Order of use**, the single Reasoning level became an **Thinking effort** chip on each card, and Telegram now follows MAIN (to fix a model for one conversation, use `/model`; see [Telegram](11-telegram.md)).

## The providers you can use

**Linked** providers appear in the **Order of use** block, in your order. Providers **not yet connected** are hidden to keep the page tidy: they wait behind **＋ Add another provider (N)** at the bottom (N is how many), and pressing it shows their cards with the usual sign-in or key box. Once connected, a provider is added to the **end** of the Order of use.

| Provider (label on screen) | How it connects | Notes |
|---|---|---|
| **Claude Code** | Press **Link Claude** to get a token for your Claude plan that lasts a year; no key needed | Full MCP, skills and shell. Normally the MAIN card |
| **OpenAI OAuth (ChatGPT)** | Device code (sign in with your ChatGPT plan) | Runs through Codex, gets your Connections through the hub and skills through the router |
| **xAI Grok Build CLI** | Sign in **right on the Models page** (device code); no key needed | Uses your **SuperGrok / X Premium+** plan through the `grok` binary. Full MCP, skills and shell, and it can continue a conversation thread. It is the **only CLI card you can sign in to while Naota runs on a VPS**; see [B1a](#b1a-connecting-grok-build-cli-using-a-supergrok--x-premium-plan) |
| **Google Antigravity CLI** | Run `agy` **once in a terminal**; no key needed | Google's chosen replacement for Gemini CLI, run through the `agy` binary. Full MCP, skills and shell, with **the same model list as the Antigravity IDE** (models from other companies too) |
| **OpenRouter** | Paste an API key | Many models in one place; MCP, file tools and skills through the hub |
| **Anthropic (API)** | Paste an API key | MCP, file tools and skills through the hub (since 0.9) |
| **OpenAI (ChatGPT API)** | Paste an API key | MCP, file tools and skills through the hub |
| **Google Gemini (API)** | Paste an API key | MCP, file tools and skills through the hub |
| **Groq (API)** | Paste an API key | MCP, file tools and skills through the hub. Very fast, a good background model. This key also turns on **voice messages on Telegram and Zalo** (Whisper turns speech into text); see [Telegram](11-telegram.md) and [Zalo Bot channel](26-zalo-bot-channel.md). Adding the key is enough; Groq does not have to be the main model |
| **DeepSeek (API)** | Paste an API key from platform.deepseek.com | MCP, file tools and skills through the hub. Models `deepseek-flash` (cheap, accepts images) and `deepseek-v4-pro`. With thinking depth **Off**, DeepSeek answers straight away; switched on, it thinks first, and if an older conversation does not suit that mode Naota answers in normal mode and says so in one line |
| **Ollama Cloud** | Paste an API key from ollama.com | MCP, file tools and skills through the hub. Big open-source models (gpt-oss, qwen3-coder, deepseek) running on Ollama's servers |

Each card shows **● Linked** or **○ Not linked**, how many models are available, and a label by the name: **MCP/skills** (Claude Code), **Device code** (ChatGPT), **Naota MCP** (API providers). In the Order of use, the top card is marked **MAIN** and the rest **Fallback 1**, **Fallback 2**... (see section D).

> API providers used to be labelled **chat**, which made people think they could only chat. That was wrong: they use your Connections, read and write the brain and run skills just like the CLI engines. The label is now **Naota MCP**, which says what they really do.

## Step by step

### A. Connecting Claude Code (the usual default)

This is the default engine: every tool, skill and memory, plus shell commands. You do not have to use it. Without a Claude plan, go to section B (ChatGPT) or C (API keys) and you get the same features.

**Link Claude** runs **two steps, one after the other**:

- **Step 1: the full claude.ai sign-in** (`claude auth login`). It brings along the Gmail, Calendar, Drive and other connectors you added on claude.ai, and Claude Code runs on it.
- **Step 2: a long-lived token as a backup** (`claude setup-token`). The sign-in can expire in the middle of things, saying it hit its time limit and cannot be renewed. Naota then switches to the token by itself, so bots and background work keep going.

A single sign-in cannot do both, because Anthropic gives a long-lived token chat access only, without the claude.ai connectors. By step 2 you are already signed in to claude.ai, so it is just one press on **Authorize** and a pasted code. On a **Mac** (the sign-in is kept in the Keychain, which Naota cannot read) the token is still the only way in, as before. On **Windows**, **Link Claude** does only step 1, the full claude.ai sign-in, because `setup-token` cannot run from the card there; you make a backup token with a command and paste it (see below).

**An old Claude Code is updated when you sign in.** Signing in from the card needs Claude Code **2.1.126** or newer (the first version that accepts a pasted code at sign-in). On an older one, the card shows an amber "Claude Code ... is too old" line, and **Link Claude** first runs `claude update` (1 to 2 minutes) and then shows the link, even when the **Update Claude Code automatically every day** switch is off. The update runs in the background while the card checks every few seconds, so nothing times out. If it cannot update (Claude Code installed with Homebrew, npm without permission, or a machine set to `NAOTA_CLAUDE_AUTO_UPDATE=0`), the claude.ai sign-in stops and the card shows the exact command to run. Getting the long-lived token still works, because `setup-token` runs on older versions.

1. Open **Models** and find the **Claude Code** card (if it is not connected, it is behind **＋ Connect another provider** at the bottom).
2. If it is not connected, it says **○ Not logged in** and shows an **Account name** box and the buttons **Link Claude**, **Paste the token** and **↻ Look again**. If the machine running Naota has no `claude` command, it says **○ Claude Code not installed**, shows one install box (Docker build: Naota installs Claude Code from Anthropic's official source when it starts and the card says it is installing; if that fails the card gives one command to copy; manual install: one command to copy) and offers only **↻ Look again**.
3. Type a name in **Account name** (say "Work Gmail") so you can tell accounts apart later, then press **Link Claude**. The card shows "**Step 1 of 2: sign in to claude.ai**" with a link.
4. Open the link and sign in to your claude.ai account.
5. If the page shows **a code**, paste it into "Drop the code you got here" and press **Send the code**. On a machine with a browser the page may show no code: just go back to Naota and the card moves on by itself after a few seconds. If the code is refused, press **Request a new link** and start over.
6. The card goes on to "**Step 2 of 2: backup token, lasts a year**" with a new link. Open it, press **Authorize** and paste the code as in step 5. To do it later, press **Later**.
7. Naota then saves the token (encrypted). The card says **● Linked**, with a **Token ••••** line showing the token's last four characters and a **claude.ai connectors are on** line.

If you press **Later** in step 2, Claude Code still works, but the card shows an amber **No backup token yet** line with a **Fetch a spare token** button, and 15 to 25 minutes later Naota reminds you once in the bell. If step 1 fails (no link, the sign-in ended, a code was refused), a **Go with a token** button appears next to the reason: Claude Code then runs on the token, just without the claude.ai connectors. On a Mac, steps 3 to 7 cover only the token: the card says "**1)** Open this link and sign in to claude.ai to make the token:". On Windows there is only step 1, with no "Step 1 of 2" line.

Once it is connected on a token, the card offers **Make a new token**, **Paste the token** and **Unlink**. **Unlink** also makes Naota forget the token. **↻ Look again** only appears while it is not connected, for when you have just done something in a terminal and want Naota to look again.

**A token made on another machine.** The small **Paste the token** button accepts a token made with `claude setup-token` anywhere (it begins with `sk-ant-oat01-`). Paste it and press **Save the token**. On **Windows**, Naota cannot get the token itself: open PowerShell on that machine, run `claude setup-token`, press **Authorize** on the page that opens, copy the token it prints, and press **Paste the token** on the card. (Before 30/11/2026, the Windows card had a Link Claude button that ran `setup-token` and only replied "This machine cannot get the token automatically". That button now does the claude.ai sign-in.)

**The token lasts a year.** Anthropic sets every token to one year and Naota cannot change that. The card shows the expiry date and days left, turns amber in the last two weeks, and from a week before Naota puts one notice a day in the bell. Press **Make a new token** and sign in to claude.ai again for another year. The token still uses your Claude plan, so the note about background work on a plan still applies.

**A machine still on the old sign-in.** If a machine signed in before this change, it keeps working until that sign-in expires. Its card shows **● Linked** with a **Move to a long-lasting token** button, which goes through the same link and code steps to get a one-year token.

**To pay per use with an API key**, use the separate **Anthropic (API)** card (section C). The Claude Code card no longer has the **Powered by** choice (plan or API key). Only a machine that was already set to an API key on the Claude card still sees that old choice, so it can switch back to the plan.

This also works on a VPS with no screen. Running `claude auth login --claudeai` in a terminal still works as a backup, but that is the old kind of sign-in, which can expire in the middle of things.

### B. Connecting ChatGPT on your plan

Use your ChatGPT Plus/Pro plan instead of an API key. It runs through Codex, and Naota hands your connections (a sales POS, for example) to Codex so ChatGPT can use them too.

While it is disconnected, the **OpenAI OAuth (ChatGPT)** card has **two** buttons, one for each way of signing in:

**Way 1, the "Sign into ChatGPT" button (device code, fine for most people):**

1. Press **Sign into ChatGPT**. Naota opens OpenAI's verification page and shows something like "Open &lt;link&gt; · enter code **XXXX-XXXX**, waiting…".
2. Enter that code on the page that opened.
3. Naota keeps checking by itself. When it works, it shows **✓ Connected!** and the card says **● Linked** with your plan.
4. After about 16 minutes Naota gives up with "Time's up, try again."; press **Sign into ChatGPT** again for a new code.

**Way 2, the "Through the browser" button (when your workspace BLOCKS device codes):**

Some ChatGPT workspaces switch off device codes, and the first button then shows an error. Nothing is broken; use this way instead:

1. Press **Through the browser**. Naota opens the ChatGPT sign-in page in a new tab.
2. After you sign in, the browser goes to a **localhost** address and will most likely **fail to load. That is expected**, because Naota does not really listen on that port.
3. **Copy everything in the address bar** (it looks like `http://localhost:1455/auth/callback?code=…`), paste it into the box in Naota and press **OK, go**.
4. Naota takes the code out of that address and swaps it for a token. When it works, it shows **✓ Connected!**.

Because all it needs is a pasted address, this also works when Naota runs on a VPS and your browser is on your own computer.

Once connected, the ChatGPT card is added to the end of the **Order of use**. To chat with it, drag it to the top (or press **⇅ Switch**) to make it MAIN, then pick a model with the model chip on the card (see section D).

To disconnect, press **Unlink** on the card. ChatGPT leaves the Order of use; if it was MAIN, the next card takes over so chat keeps working.

Note: this channel is experimental (Codex runs underneath). For the most stable setup, use Claude Code or OpenRouter.

### B1a. Connecting Grok Build CLI (using a SuperGrok / X Premium+ plan)

This is the **xAI** route on a plan you already pay for, instead of buying an API key. What sets it apart from the other CLI cards: **you finish signing in on the Models page**, even when Naota runs on a VPS with no browser.

1. Install the CLI once on the machine that runs Naota:
   - Linux/macOS: `curl -fsSL https://x.ai/cli/install.sh | bash`
   - Windows PowerShell: `irm https://x.ai/cli/install.ps1 | iex`
   - Docker edition: **skip this**, Naota installs it when it starts. Meanwhile the card says "Naota is installing"; press **Look again** about a minute later.
2. Open **Models**, press **＋ Connect another provider** at the bottom, find the **xAI Grok Build CLI** card and press **Sign in**. It shows a link and a code. Open the link on your own device (a phone is fine), enter the code and confirm. The card changes to **● Logged in** without any more clicks.
3. The newly signed-in card goes to the end of the **Order of use**. Drag it to the top (or press **⇅ Switch**) to make it MAIN, then pick a model with the model chip on the card.

**Which plan you need:** Grok Build comes with **SuperGrok** or **X Premium+**. With only an `XAI_API_KEY` the CLI starts, but access to Grok Build depends on the PLAN, not the key. So when the card says *"the signed-in account has no Grok Build access"*, the problem is the plan, not your setup. Press **Re-check** to be sure: it runs a real chat turn instead of just looking at files.

**Running in the background all day on a personal plan:** xAI has not said whether this is allowed, so the risk is similar to the one described for the Anthropic plan. To be safe, set the background model to an API provider.

Worth knowing:

- **Naota's tools are set up in `<brain>/.grok/config.toml`**, in the `[mcp_servers.naota]` section. Grok reads its settings from the **working folder**, and Naota always starts it in the brain's root folder, so each brain has its own hub and Naota **never changes your personal `~/.grok/config.toml`**. To check in 10 seconds, press **Re-check** on the card: it writes the settings again, **reads that same file back**, and reports *Naota tools wired*, *Naota tools not wired* or *the connection hub is off*.
- **Your `config.toml` is kept safe.** Naota leaves every other section (`[models]`, `[tools]`...) alone. If the file has a mistake Naota cannot read, it **leaves the file as it is**: running without tools is better than ruining your settings, and the card then says the tools are not wired instead of showing green.
- **It continues the CLI's conversation thread** (the Antigravity card does not). `grok` makes its own session id and sends it in its event stream; Naota only reads that id and never invents one, so it never saves a wrong id and later tries to join a thread that does not exist. When a thread gets too long, Naota starts a new one and fills it from the saved history.
- **Naota CHECKS which flags your installed CLI supports instead of guessing.** Before each turn it reads `grok --help` (cached for 5 minutes) and only passes flags the binary lists. An older build without a flag just loses that one feature, instead of the whole turn failing with "unknown flag".
- **The prompt is passed in a file, not on the command line** (`--prompt-file`), for the same reason as on the Antigravity card: Windows allows at most 32767 characters on a command line, and Naota's system prompt is already over 36,000.
- The model list comes from the CLI itself rather than a table written by hand, so when xAI renames models the picker stays up to date.
- **Naota turns off the CLI's self-updater** on every turn (the `--no-auto-update` flag where the CLI has it, and `GROK_DISABLE_AUTOUPDATER=1` always). The reason: Naota runs `grok` with no screen on a VPS and inside containers, and a download in the middle of a turn either prints extra text into the answer and spoils it, or tries to write somewhere read-only and crashes. To let it update itself, set `GROK_DISABLE_AUTOUPDATER=0`; Naota respects your value. You can always update by hand with `grok update`.
- A turn has **no time limit** (press Stop to end it). To set one, use the `NAOTA_GROK_TIMEOUT` environment variable (in seconds). If the binary is somewhere unusual, point to it with `NAOTA_GROK_BIN`.

### B1b. Connecting Antigravity CLI (using your Google plan)

Google chose this route after it cut Gemini CLI off from personal accounts (2026-06-18), and Naota has removed the Gemini CLI engine completely. Its big plus: you get **the same model list as the Antigravity IDE**, including models from other companies.

1. Install the CLI once on the machine that runs Naota:
   - Linux/macOS: `curl -fsSL https://antigravity.google/cli/install.sh | bash`
   - Windows PowerShell: `irm https://antigravity.google/cli/install.ps1 | iex`
   - Docker edition: **skip this**, Naota installs it when it starts. Meanwhile the card says "Naota is installing"; press **Look again** about a minute later.
2. Run `agy` once **in a terminal on the machine that runs Naota** (the **Code** page inside Naota is the safest place, since it runs as the same user as Naota). On a computer with a screen, a browser opens. On a machine without one (VPS, Docker, including Docker on your own Mac), it prints a link: open it in a browser on your computer, sign in to Google, and the browser then goes to an `http://localhost:...` address that **fails to load. That is the right step.** Copy the whole address from the address bar, paste it back into the terminal and press Enter. The sign-in is kept in the system keyring, so you only do this once.

   > Why you have to paste: `agy` picks up the code through a local port on the machine it runs on, and your browser is on a different machine. Naota's terminal says it is a remote session (`SSH_CONNECTION`), so `agy` asks you to paste instead of waiting silently. If your `agy` is older and never asks, open a second terminal and run `curl "<the localhost address you copied>"`. Unusual setups (X11 forwarding, a computer with a screen) can switch this off with `NAOTA_TERMINAL_REMOTE=0`.
3. Go back to **Models**, press **＋ Connect another provider** at the bottom, find the **Google Antigravity CLI** card and press **Re-check** (it runs a real chat turn). The card changes to **● Logged in**.
4. The newly signed-in card goes to the end of the **Order of use**. Drag it to the top (or press **⇅ Switch**) to make it MAIN, then pick a model with the model chip on the card.

The model list **asks `agy models` directly** instead of using a table written by hand, so you see exactly the models your account may use, and renamed models stay up to date. A new model only shows up once `agy` itself is on a version that knows it, so Naota runs `agy update` once a day, Docker included (switch it off with the environment variable `NAOTA_AGY_AUTO_UPDATE=0`). If `agy` is up to date and a model is still missing, your Google account does not have access to it.

**Account risk: read this first.** Google's FAQ for consumer plans says that running `agy` inside another app and switching accounts automatically are not supported. Naota runs the real `agy` binary and never touches its token, but it does call it in the background (loops, Kanban jobs, teams, customer chatbots), so this use is in a grey area. An account that gets flagged loses Antigravity, Gemini CLI and Gemini Code Assist together, and you appeal through the form in Google's email; a second violation locks it for good. To be safe, run background work and customer chatbots on an API key (**Google Gemini (API)** or **OpenRouter**), and if you add more Google accounts (section D1), never use your main one.

Things worth knowing up front, so nothing surprises you:

- **You sign in from the terminal; there is no button on the dashboard.** An earlier version tried to sign in inside the page: Naota ran `agy` in a pseudo-terminal and passed messages between it and your browser. It worked on Linux, but the page showed a terminal box you could not click into, so you still had to open a real terminal, and Windows has no pseudo-terminal, so it never worked there. People who use `agy` already have a terminal open, so one command is better than a half-working screen. The upside: Naota keeps nobody's token; it stays in the system keyring.
- **Read-only mode is lighter here.** On Grok Build, `suggest` turns into `--deny` flags, so the CLI blocks things itself. `agy` has nothing like that, so Naota uses `--sandbox` plus instructions in the system prompt. The guard on money, orders and publishing still sits in the MCP Hub, as for every engine.
- **`auto` mode does NOT pass `--sandbox`.** Tested on agy 1.2.7: `--sandbox` together with `--dangerously-skip-permissions` makes agy's shell tool run as a background job that agy kills 5 seconds after leaving print mode, so Kanban and Loop work in auto mode could not list folders or write files, and no error appeared anywhere. Dropping the flag loses no protection, because the guard on outside actions is in the MCP Hub.
- **It does not continue the CLI conversation thread.** Every turn starts a new thread filled from the saved history, so **nothing is forgotten**, but it uses more tokens.
- Naota does not install `agy` during setup (unlike the three npm engines). Google's installer is a script you download and run, so you run it yourself when you want it.
- **On Windows the prompt no longer goes on the command line.** Windows allows at most 32767 characters there, and Naota's system prompt on an empty brain is already over 36,000. This engine used to be completely broken on Windows, with an error blaming "the conversation is too long", so starting new chats never helped.
- **Naota TESTS how your `agy` version takes a prompt instead of guessing.** This was learned the hard way, twice. An earlier version followed the official docs (CHANGELOG 1.1.1 says `agy` reads stdin when no prompt flag is given) and sent `--print ""`, and the real `agy` answered `Error: empty prompt`, because it checks the flag before it looks at stdin. The docs were right in idea and wrong in detail. Now, on the first run, Naota tries three ways of sending stdin with a tiny prompt carrying a unique marker, keeps whichever one echoes the marker back, and remembers it. If none work, it writes the context to a file and tells the model to read it; if the model cannot read it either, Naota says so plainly instead of quietly answering without the rules.

- **Where Naota's tools are set up, and why there.** Three builds in a row got this wrong without anyone noticing, because this kind of fault gives no error: `agy` still ran and answered smoothly, it just had no Naota tools at all, no MCP, no Kanban, no skills. Two mistakes were stacked:
  - **The wrong field name.** Naota wrote `httpUrl`, which is Gemini CLI's format (an engine that has been removed). `agy` reads `serverUrl` (Google's migration guide says plainly that `url` was renamed to `serverUrl`). An entry with no field it recognises has no address, so it is skipped without a word.
  - **The wrong place.** Naota wrote into the brain. `agy` loads MCP from the **HOME-level** settings: `~/.gemini/config/mcp_config.json` (current, shared with Antigravity 2.0/IDE) and `~/.gemini/antigravity-cli/mcp_config.json` (the old path). The workspace-level `<brain>/.agents/mcp_config.json` is in the docs, but issue #60 in the `antigravity-cli` repository itself says the CLI **finds it and then ignores** `mcpServers` there. Naota now writes to both: HOME so it works today, and the workspace so a version that fixes that issue keeps each brain separate by itself.

  What this means for you: the HOME file is **yours** and shared with the Antigravity IDE, so the IDE sees Naota's tools as well, and if two brains run `agy` at the same time, the later one overwrites the earlier. To keep Naota out of HOME, set `NAOTA_AGY_MCP_HOME=0` (only the workspace file is left, which only works on versions that fixed issue #60). To use a different file, set `NAOTA_AGY_MCP_CONFIG=/path/to/mcp_config.json`. If your `agy` refuses the settings because of an unknown key, set `NAOTA_AGY_MCP_KEY=serverUrl` (or `=url` for older 1.0.x versions) so Naota writes just one key.

  **A 10-second check:** open **Models**, go to the **Google Antigravity CLI** card and press **Re-check**. It writes the settings again, reads the file back, and reports one of three things: *Naota tools wired*, *Naota tools not wired*, or *the connection hub is off*. To look at the file yourself: `cat ~/.gemini/config/mcp_config.json`. It must have an entry called `naota` with a `serverUrl` pointing to `/hub/mcp`.

- **Vietnamese accents no longer get broken on the way.** The old problem: a word like "gồm" came back as `g<?><?>m`, every 3-byte Vietnamese letter turning into exactly 3 `<?>` marks. That pattern means a reader cut the stream in the middle of a letter and decoded each piece on its own. Naota's side was tested and is not the cause (its reader decodes step by step, so a letter split in two is still put back together), so the break is in `agy`'s reader. Naota cannot fix the CLI, but it can choose where its own pieces end: it now sends the prompt in pieces that end exactly between letters, so however the other side reads them, nothing breaks. If text still comes back broken, Naota switches to the file route and tries once more; if it is still broken, it says plainly that the problem is inside the CLI.

- **A model whose name already includes a thinking level gets no separate Reasoning depth.** `agy models` lists names such as `gemini-3.8-flash-medium`, so choosing the model *is* choosing the thinking level, and `agy` refuses to run if it is given a level again: `invalid model selection ... conflicts with --effort=high`, exit code 1, and the whole chat turn is lost, not just weakened. Naota now spots those names, drops the extra flag, and turns your chosen depth into a hint in the prompt. If some `agy` version refuses for another reason, Naota reads the error and runs the turn again at once without the flag.

**If you still get errors on Windows**, set the environment variable `NAOTA_AGY_PROMPT_DAI=file` to force the file route, and please send us the error `agy` printed.

### C. Connecting a provider with an API key (OpenRouter / Anthropic API / OpenAI API / Gemini / Groq / DeepSeek)

1. Open **Models**, press **＋ Connect another provider** at the bottom and find the provider's card.
2. Paste the API key into the box ("Connect by pasting an API key").
3. Press **Connect**.
4. The card says **● Linked** with a model count and goes to the end of the **Order of use**. To chat with it, drag it to the top (or press **⇅ Switch**) to make it MAIN, then pick a model with the model chip on the card.

Ollama Cloud connects the same way, with a key from ollama.com.

**More than one API key per provider.** An API provider's card in the Order of use (OpenRouter, Anthropic API, OpenAI API, Gemini API, Groq, DeepSeek, Ollama Cloud) shows a numbered list of keys 1, 2, 3...:

- Each row shows its number, the key's name, its last 4 characters and its state: **Good to go**, **Switched off**, or **Out of quota, opens again at HH:MM**.
- Change the order with the up/down arrows or by dragging the row. The **⋯** button at the end of a row has **Switch off** / **Switch on**, **Replace key** (paste the new key, then **Save**) and **Take out**.
- **＋ Add a key**: give it a name you will recognise (for example "Project B key"), paste the key and press **Save**. New keys go to the end of the list.
- Naota uses keys **from the top down**: key 1 until it runs out of quota, then key 2, skipping any key that is resting. Only when all of this provider's keys are used up does it move to the next card. Once key 1 has recovered, it is used first again.
- The key in use right now is highlighted: green **Used for chat**, purple **Background work uses it**.
- The card's status line sums it up, for example "Connected · 3 model · 2/2 keys usable".
- Removing the last key disconnects the provider. Naota asks first ("It is the last key: this provider leaves the usage order."), and when you agree, the card leaves the Order of use; if it was MAIN, the next card becomes MAIN.

Providers where you type your own address (OpenAI Compatible, Anthropic Compatible, Ollama Local) keep their single address-and-key form (see C1 and G).

Where to get a key:

- **OpenRouter**: openrouter.ai (one key for many models from many companies).
- **Anthropic (API)**: create the key at console.anthropic.com.
- **OpenAI (ChatGPT API)**: create it at platform.openai.com.
- **Google Gemini (API)**: aistudio.google.com issues the Gemini API key.

### C1. Connecting an Anthropic Compatible gateway (a key bought from a reseller)

Use this when you bought a Claude key (or another model) from a reseller that offers an **endpoint in Anthropic's format**. Many resellers offer both an OpenAI endpoint and an Anthropic one, and often say the Anthropic one is steadier with Claude. The "anthropic" endpoints of DeepSeek, Kimi and MiniMax connect the same way.

**Ask the seller for 3 things** (for the ANTHROPIC endpoint, not the OpenAI one):

- **Base URL**: the address the seller gives for `ANTHROPIC_BASE_URL`, for example `https://api.seller.com` or `https://api.seller.com/anthropic`. It is fine to paste it with `/v1` or `/v1/messages` at the end; Naota removes that.
- **API key**: the string the seller gave you, usually starting with `sk-`.
- **Model name**: for example `claude-sonnet-4-6`. Ask which models your plan includes and copy the names exactly.

**To connect:**

1. Open **Models**, choose the **Online models** tab, press **＋ Connect another provider** at the bottom and find the **Anthropic Compatible** card.
2. Fill in the 3 boxes from top to bottom: Base URL, model names (commas between several), API key.
3. Press **Connect**. Naota first sends the seller one very short test message; if it works, the card shows **● Linked** with a model count.
4. Make it the main model as in section D: the **Anthropic Compatible** card is now at the end of the Order of use, so drag it to the top (or press **⇅ Switch**) and choose the model name with the model chip on the card. Send a test message; a small line under the reply saying "Anthropic Compatible · model-name" means it went the right way.

Naota only saves when the test works, so if you see an error, nothing was saved. You have to type the model name because most of these gateways do not list their models, so Naota cannot know what the seller offers. When a gateway does list them, Naota adds those too.

**Errors when you press Connect:**

| Message | What it means | What to do |
|---|---|---|
| Invalid API key (HTTP 401) or (HTTP 403) | The key is wrong, expired or blocked | Copy the key again (no extra spaces), or ask the seller for a new one |
| This gateway does not list its models | No model name was typed | Type the model name the seller gave you and press Connect again |
| No API found at .../v1/messages | The Base URL is wrong | Ask the seller for the Anthropic endpoint; people often use the OpenAI one by mistake |
| The gateway returned HTTP 400 for model ... | Usually a misspelled model name, or a model your plan does not include | Check the spelling, or ask the seller for the exact name |
| Could not reach ... | The machine running Naota cannot reach that address | Check the Base URL and the network, or ask the seller whether the endpoint is working |

If chat later shows **429** or **529**, the seller is overloaded or you have used up your quota: wait a little and try again, or ask the seller about your plan's limits.

**Good to know:**

- To change the key, type the new key in the API key box and press **Save**. Leaving the key box empty keeps the old key.
- To add or remove models, edit the model name box and press **Save**.
- Changing to a different Base URL means typing the key again: Naota never sends a saved key to a new address.
- To stop using it, press **Unlink** (it clears the address, key and model names). The card leaves the Order of use; if it was MAIN, the next card becomes MAIN.
- Naota sends the key in both forms (`x-api-key` and `Bearer`), so it works whichever one the seller reads.
- This gateway gets MCP, reading and writing the brain, skills, agents, background work and chatbots like the other API engines, and has the same gaps (see "What API engines still lack").

### D. Usage order: choosing MAIN and the fallbacks

The **◆ Order of use** block at the top of the Cloud Model tab holds only providers that are **signed in or connected**, as cards in the order they are used:

- **The top card is MAIN** (marked **MAIN**): the model you chat with.
- The next cards are **Fallback 1**, **Fallback 2**... When MAIN runs out of quota, or fails before doing anything, chat moves to the next card. A fallback card that is carrying chat right now shows a green **IN USE** badge.
- **Once a step has done something, a failure does not switch cards.** If an engine has already called a tool (sent a message, posted an article, created an order...) and then fails, Naota stops and tells you instead of repeating that step on another provider, so nothing is sent or posted twice.
- Falling back only changes the route for that one turn. It **does not change** your saved order or models.

**Changing the order:**

- **Drag a card**: on a computer, hold the mouse anywhere on the top part of the card and drag. On a phone, hold the 6-dot handle at the top of the card, or press and hold the card for about a third of a second, then drag.
- Or press **⇅ Switch** between two cards next to each other to swap them.

Whichever card ends up on top becomes MAIN at once; there is nothing to save.

**Each card's model and Effort.** Every card has the same two chips as the chat box:

- **Model chip** (green dot, model name, ▾): opens a list of that provider's models only, with a search box at the top. The first row, **the default**, means the provider's default model; when Naota knows which model that is, its name follows in brackets, for example **the default (llama-3.3-70b-versatile)**. A plan card (Claude Code, ChatGPT, Grok, Antigravity) with no model set uses whatever the CLI chooses for your plan, shown as **let the CLI pick for your plan**. The list comes from the provider, so a renamed model shows up straight away.
- **Effort chip** (level, ▾): opens a 6-step slider **None**, **Low**, **Moderate**, **Deep**, **Very deep**, **Deepest** (see section F).

Every card remembers its own model and Effort, so changing the order never loses a card's settings. MAIN's Effort is the level shown on the Thinking effort chip of the chat box.

**How it links to the chat box.** Choosing a model on the model chip under the chat fixes it **for the open chat only**. The main model, the order of the cards and your other chats stay as they are, even when you pick a model from another provider. To change the main model everywhere, drag its card on the Models page. The chat box's model list now **shows connected providers only**.

**Plan provider cards** (Claude Code, ChatGPT, Grok Build, Antigravity) keep their connection buttons inside the card: **Link Claude**, **Make a new token**, **Paste the token** and **↻ Get the latest Claude Code** on the Claude card, **Re-check**, **Unlink** and so on, as in sections A, B, B1a and B1b. The ChatGPT, Grok Build and Claude Code cards accept several accounts (see section D1), while Antigravity accepts extra Google accounts only on Linux machines, with its own risk (section D1). API provider cards accept several keys (see section C).

If no provider is signed in yet, the block says "No provider is signed in yet. Press Connect another provider below."

Telegram follows MAIN as well: changing MAIN on the web changes your Telegram chats too, except a chat you fixed yourself with `/model` (see [Telegram](11-telegram.md)).

### D1. Several accounts on one plan

Three plan cards, **ChatGPT (Codex)**, **Grok Build** and **Claude Code**, accept more than one account. When one account runs out of quota, Naota moves on to the next account of the same plan before trying a fallback card. The **Antigravity** card accepts extra Google accounts too, but only on Linux machines (VPS, Docker), and the risk of being locked is higher: read **Antigravity in particular** at the end of this section before adding one.

**Account 1** is the sign-in the machine already has, made with the usual buttons at the top of the card as in sections A, B and B1a. Nothing about it changes.

**Adding an account.** When the card is signed in and in the Order of use, an **＋ Add an account** button appears under the sign-in buttons:

1. Press **＋ Add an account** and type a name for it (for example "Pro plan 2" or "Max 200 plan").
2. Read the short warning: "Several accounts on one plan carry a lock risk, though Naota has no reported case. If it happens, please tell the developer through Issues on Naota's GitHub."
3. Press **Make a sign-in link**, open the link on any device, and sign in with the account you want to add.
   - **ChatGPT** and **Grok Build**: the card shows a link and a code. After you sign in, it finishes by itself: the page checks every 3 seconds for up to 15 minutes.
   - **Claude Code**: the card shows a link. After you sign in, paste the code you are shown into the box on the card and press **OK, go**. An extra account also gets a **long-lived token**, like account 1 (Naota runs `claude setup-token` just for that account), so it is never signed out in the middle of things. The token is stored encrypted in the account's folder, and removing the account removes the token. An extra account on the old sign-in keeps working until it expires; **Sign in again** moves it to a token.
4. To stop a sign-in that has not finished, press **Cancel**.

**The Your accounts list.** With 2 or more accounts, the card shows a **Your accounts** block with an (i) button:

- Each row has a number 1, 2, 3... and a state: **Logged in**, **Not logged in**, **Switched off**, **Out of quota, opens again at HH:MM** or **Locked, card on hold**. A Claude account on a token also shows its expiry date and days left; from a week before, the bell reminds you once a day, naming the account.
- The account doing the work has a green **Used for chat** or purple **Background work uses it** label.
- Change the order with the up / down arrows, or drag the row.
- The **⋯** button at the end of a row: **Turn off** / **Turn on**; accounts other than account 1 also have **Sign in again** and **Remove**. Removing deletes that account's sign-in folder on this machine. Account 1 cannot be removed here.
- The card's status line adds "x/y accounts usable".

**How they take turns:**

- From the top down: an account that reports it is out of quota rests until its reset time and the next one runs; when it comes back, it is used first again.
- All of a card's accounts are used before the next card in the Order of use. The card only counts as out of quota when none of its accounts can run.
- This works the same for chat (web and Telegram) and for background work (each account is its own step in the fallback chain).
- **A locked account stops the rotation.** When the provider says it has locked an account (a line like "disabled in this account for violation of Terms of Service" or `account_deactivated`), Naota pauses **the whole card**: it does not go on to the card's next account. Chat, chatbots, workflows and background work move to the next card in the Order of use, and the bell tells you once. The card runs again when you **Switch off** or **Take out** the locked account (with **⋯**), or choose the card as the main model again. The pause survives a restart. For ChatGPT, the pause also covers the things that use the ChatGPT plan directly outside chat: dictation, reading images, making images and ChatGPT Live calls. While the card is paused they use none of its accounts and move to the next option (another listening ear, another call path) or say plainly that the card is paused.

**Under the hood.** Each extra account has its own sign-in folder on the machine (in the Naota state folder, `accounts/<id>/codex`, `accounts/<id>/grok` or `accounts/<id>/claude`), and the CLI is started pointing at it (`CODEX_HOME`, `GROK_HOME`, `CLAUDE_CONFIG_DIR`). Naota copies account 1's settings into it (the Codex config and the Naota hub profile, Grok's `config.toml`, Claude's `settings.json`), but never the sign-ins. Only the user running Naota can open these folders (mode 700 on Linux and macOS), and `server/accounts/` is never put in git.

**Limits:**

- Changing account in the middle of a conversation starts a new CLI thread for that turn, and Naota loads the history again.
- Usage meters, image making, voice and the ChatGPT features that do not go through the Codex CLI still use account 1. If account 1 is turned off because it was locked, those features still call it and get an error (dictation moves to another listening ear), but they never pause the card again while it runs on the other accounts.
- Antigravity accepts extra accounts only on Linux: macOS and Windows keep a single Google sign-in in the system keyring.
- A machine already set to an Anthropic API key on the Claude Code card has no account list there. For several Anthropic keys, add them to the **Anthropic (API)** card (section C).
- On macOS, a Claude account counts as signed in once Naota has seen the sign-in finish (the token is kept in the Keychain).

**Antigravity in particular (higher risk).** You add an extra Google account with its own sign-in command, run on Naota's Terminal page, and its token is kept in a file in its own folder (`accounts/<id>/agy`). Before adding one, keep in mind:

- Google's FAQ for consumer plans says switching accounts automatically is not supported. Naota still lets you do it, but the risk is yours.
- All the accounts run from one machine, so when one is locked the others can easily follow. A second violation locks for good.
- Only add Google accounts where losing Antigravity would be acceptable. Never add your main account with your Gmail, Drive and photos.
- When an account is locked, Naota pauses the whole Antigravity card by itself (as described above) and does not go on to the next Google account. What you do: appeal through Google's email, then **Turn off** or **Remove** the locked account. To be safer, also turn off the other Google accounts and move background work to an API key card before you use the card again.

### D2. Running out of quota during a chat turn

When the route in use (an account or a key) says it is out of quota **before it has written a word or called a tool**, Naota asks the same question again right away on the next route: first the next account or key on the same card, then the next card in the Order of use. You do not need to send it again.

- A quiet line appears in the chat, for example "Using ChatGPT because Claude Code is out of quota." or "Using ChatGPT (account 2) because account 1 is out of quota.", and the new answer appears under it as usual.
- No more than 3 route changes per question. If no route is left, Naota reports the quota and sets up the automatic retry as before.
- **Out of quota halfway** (part of the answer is already written): the answer stops there, with a card that has an **Ask again now** button. Tapping it asks the same question again on a route that still has quota, and the new answer replaces the half one. Naota never retries this case by itself.
- **Out of quota after a tool call**: Naota stops and tells you, and does not repeat it on another route, so nothing is sent or posted twice.
- Telegram changes route the same way, with the "Using..." line in its status message. A customer chatbot does not: it always runs the model of the Agent it points to.
- Changing route leaves your saved order and models alone. The next turn starts from MAIN again, unless MAIN is still resting.

### E. Choosing the background model

The **◆ Behind-the-scenes model** block sets the model for what Naota does while you are away: **loops · Kanban work · reminders · self-learning · reading in sources**. This is often where quota quietly disappears, so a cheap model here makes a clear difference.

1. The **◆ Behind-the-scenes model** block is just under the Order of use. The big orange line is the model name, the smaller line under it is the provider. Next to it are the background work's own **Thinking effort** chip and a **Swap model ▾** button.
2. Press **Swap model ▾**. On a computer, a two-column picker (provider | model) opens, titled **BEHIND-THE-SCENES MODEL**. On a phone (screen up to 600px wide), a list like the chat box's model chip opens: a search box at the top, provider names in capitals that open and close when tapped, and a ✓ by the current model. Both show **connected providers only**.
3. Choose a provider, then a model.
4. Change the **Thinking effort** chip next to it if you want background work to think more or run faster.

There is no **Back to default** button any more. To go back to a provider's default model, open **Swap model ▾** and choose the row **the default** for that provider.

Good to know:

- **Automatic is the default (since 11/2026).** On Automatic, the background model uses MAIN's provider, and Naota picks two models from that provider's own list: a light one for work Naota starts itself (self-learning, suggestions for your next message, judging) and a middle one for jobs you hand over (reminders, loops, Kanban). The big line says **Automatic**, the small line names the two models in use. Naota has the main model read that provider's model list once to choose, and chooses again only when the list changes (a new model, a better plan); until it can choose, it uses MAIN's model as before. Every choice or change leaves one notice in the bell naming both models.
- **Each background job settles on the model that is just strong enough.** The two models above are only the starting point. If a reminder, a loop or a type of Kanban job fails because the model was too weak, it runs one model stronger next time; after several good runs in a row it tries a lighter one, and goes back if that does not work. Running out of quota, losing a sign-in or losing the connection does not change the model. Every change leaves a notice in the bell with the reason.
- **To adjust it, just tell Naota; there is no switch.** Say "save tokens for me", "the report job must be reliable", "this morning's report was wrong" or "which model is background work running on". Naota notes what you want (for everything or for one job), adjusts, and undoes a change when you ask.
- **A model you pick yourself is never changed.** Press **Swap model ▾** and choose a specific model, and the background model stays on it, even when you change MAIN. To go back, choose **Auto pick (best choice)** at the top of the list. When updating from an older version, a background model still on the starting setting Naota had filled in switches to Automatic; one you had changed stays as it is.
- **Any provider you have connected can be chosen**, not just Claude: Claude Code, ChatGPT/Codex, OpenRouter, OpenAI, Gemini, Anthropic API... Choosing another provider makes background work use that provider's plan or key instead of your Claude quota.
- **When it runs out, it follows the Order of use.** Background work uses the background model first; when that is out of quota, it uses **MAIN**, then **Fallback 1, Fallback 2...**, each card with the model and Effort you picked on it. A card with no model picked runs its provider's default setup. A provider with several API keys tries each key first, and a plan card with several accounts tries each account first too (see section D1). Naota never uses a provider you have not connected.
- **The page only speaks up when it needs to.** The chain above is not shown all the time. Only when the background model is out of quota does a line appear, for example "Haiku 5.5 is out of quota, background work runs on ChatGPT · GPT-5.5 for now." If the background model's provider is not connected, you see "This provider is not connected, background work starts from Fallback 1." When nothing can run, it says "No account can run background work right now."
- **Nothing is done twice.** If an engine has already used a tool (sent a message, posted an article, created an order...) and then breaks, the job stops with an error instead of being run again on another engine.
- **Tools differ between routes.** Claude Code and Codex read and write brain files themselves. API models (OpenRouter, OpenAI, Gemini, Anthropic API) read and write through Naota's vault tools, and in background work with Full access they also get `naota_terminal`. A job that depends on long shell work is still safest on Claude Code or Codex.
- On the API route, the file-writing tool locks itself while a loop is in `suggest` mode, just as on Claude.

### E1. Which model runs where (quick lookup)

There are three places to set a model, and people often ask which one wins. The rule: **the Agent's model** (the Model field in the assistant's settings) beats **the main model**, and **the background model** only matters for background work.

| Where you are | The model that actually runs |
|---|---|
| Normal chat on the dashboard or Telegram | The MAIN card of the Order of use, dropping to Fallback 1, 2... when it is out of quota (or the model fixed for that web session, or for exactly the Telegram chat where you typed `/model`) |
| Chatting with an assistant on the Assistants page | That assistant's model; if left on **Default**, the main model |
| A **Chatbot** answering customers | The model of the assistant the bot points to; if left on **Default**, the main model |
| A step in a workflow | The model of the assistant at that step; if left on **Default**, the **behind-the-scenes model** |
| Loops, Kanban work, reminders, self-learning, reading in sources | The background model |

If the provider an assistant uses loses its key, Naota uses the main model instead, so the assistant or bot does not go silent.

The **Model** field in the assistant's settings uses the same picker as the model bar under the chat: type to search, and providers without an API key still show with a lock; clicking one takes you to the Models page to unlock it. (The picker in the chat box itself now shows connected providers only.)

### F. Setting the thinking level (Effort)

Raise it to make the model think harder before answering: more accurate, but slower and more costly.

1. On a provider card in **◆ Order of use**, press the **Thinking effort** chip (for background work, press the Thinking effort chip in the **◆ Behind-the-scenes model** block).
2. Slide to one of 6 steps: **None**, **Low**, **Moderate**, **Deep**, **Very deep**, **Deepest**.

Every card remembers its own level along with its model. MAIN's Effort is the level on the chat box's Effort chip; changing one changes the other. An assistant (agent) with its own level keeps it.

**The default is High**: a newly connected card, the main chat, background work, Naota Core and any assistant without its own level all run at High. The default used to be Off (Medium for assistants), so many people who never touched this chip got weak answers. That update moved every saved Off to High once; if you choose Off again afterwards, Naota keeps it. A model that has no thinking levels still runs as Off.

> **There is no single Reasoning box any more.** The old **◆ Reasoning** block had 4 buttons, Off, Low, Medium, High, applied to every engine at once. Now each provider has its own level, so when MAIN moves to another provider it does not bring along a level that does not suit the new model.

Good to know:

- **Off** means no thinking setting is sent. A model that must think runs at its own default; a model that cannot think runs as Off.
- If a model does not have the exact step you chose, it runs at the **nearest step** it has (on a tie, the lower one). Your saved choice stays the same, so going back to the old model brings back the old level.

How each engine uses it:

- **Claude API / OpenRouter**: adaptive thinking with the matching effort level.
- **OpenAI**: only for the o-series (o1/o3/o4) and gpt-5; other models ignore it.
- **Gemini**: only for 2.5 and newer (and models with "thinking" in the name). Older models are not sent the setting, to avoid errors.
- **Claude Code**: adds thinking hints to the question (from think up to ultrathink as the level rises).

### G. Local Model: Ollama on your computer or your VPS

The **On-device models** tab (next to Cloud Model) connects Naota to an Ollama you run yourself: open-source models, offline, with no usage limits. In the model picker it is called **Ollama (Local)**, which is different from **Ollama Cloud** on the Cloud tab (the paid service from ollama.com).

**Naota running straight on your computer (Windows/Mac/Linux):** install Ollama with the command the tab shows, then press Connect with the address already filled in, `http://127.0.0.1:11434`. Done.

**Naota running in Docker or on a VPS:** three steps, done over SSH on the real host, not in Naota's own terminal (that terminal is inside the container, has no root, and anything installed there is lost at the next update).

1. Install Ollama on the host: `curl -fsSL https://ollama.com/install.sh | sh`.
2. Make Ollama listen on the Docker bridge address. The Local tab has already found the address and written the command; just copy it. It adds a systemd override with `OLLAMA_HOST=<bridge address>:11434` and restarts. Using that exact address means only containers on that host can reach it, nothing is open to the Internet, and no firewall rule is needed. Only if Naota cannot find the address does the command use `0.0.0.0`, and then you must block port 11434 in the firewall, because Ollama has no password.
3. Press **Connect** (the address is filled in).

Still not connecting after the three steps? On the host, run `ss -ltnp | grep 11434`. No output means Ollama is not running (`systemctl status ollama`); a line with `127.0.0.1` means step 2 did not take effect.

**Choosing a model:** the Recommended list is sorted by what your machine can handle. A machine with no GPU (an ordinary VPS) should prefer **instruct** builds (for example `qwen3:4b-instruct`), which answer directly. Builds that think at length (plain qwen3, deepseek-r1) can spend minutes "thinking" on a CPU before the first letter appears, and the tab says so on each card. Once a model is downloaded, press **Make it the main model** in the installed list: the **Ollama (Local)** card moves to the top of the Order of use as MAIN, and the model picker under the chat updates at once.

## What the Claude engine runs on

Naota's Claude engine now runs **only through the Claude Agent SDK** (Anthropic's own library). The old path that started the `claude` command as a separate process has been removed. Two things matter for you:

- **The machine still NEEDS the `claude` CLI.** The SDK uses that CLI underneath, and both sign-in and native MCP go through it. Without it, the Claude Code card shows an error and the engine does not run; see [Getting started & first-run setup](01-getting-started.md).
- **Tool permissions in background sessions are checked ON EVERY CALL.** When a loop or workflow runs in safe background mode, any attempt to use a tool outside the allowed list is refused right then and logged, not just declared at the start. The refusal says clearly that this is the background session's permission guard and **not** a broken MCP connection, so that line is no reason to sign in to a connector again.

## Claude Code (full tools) compared with a direct API

This is easy to get wrong, so here it is plainly:

- **MAIN = Claude Code**: the strongest choice. Its own file reading and writing, shell commands, MCP calls, its own skills, automatic loops, continuing a session. This gets the most out of NAOTA.
- **MAIN = ChatGPT OAuth (Codex)**: it can use all your Connections (the hub hands them to Codex, local ones like Zalo too), has Codex's own file tools, and uses skills through the router (Naota adds the skill list to the system prompt plus the `naota_use_skill` tool; Codex runs with cwd=brain, so it reads `skills/<slug>/SKILL.md` directly). Codex also loads its OWN MCP list (servers you registered with `codex mcp add`, shown in the folded "◆ Claude Code and Codex built-in connections" block on the Connections page), the same way the Claude engine uses Claude Code's own MCPs.
- **MAIN = OpenRouter / OpenAI (API) / Anthropic (API) / Gemini**: since version 0.9, all four use your Connections through tool-call rounds, with vault tools to read and write files and to load skills (`naota_use_skill`). In your own chats they also get the shell and the web (see "What API engines still lack"). **Background work runs on these providers too** (see section E). What is still different from Claude Code: no Task (parallel sub-agents) and no continuing of a CLI session.

So in practice: for Naota at its most capable, keep the **Claude Code** card on top (MAIN). Use an API provider when you want to try a particular model from another company, or to move background work to a cheaper plan and save your Claude quota.

## Token saving works on plans too

The **Token saving mode** block at the top of the **Usage stats** page makes Naota send less text each turn: it loads only the memories that fit the question, and loads skills when they are needed instead of listing them all.

It helps **all three kinds of brain**, not only API-key brains:

| Kind of brain | Why it is still worth switching on |
|---|---|
| API key (OpenRouter, OpenAI, Anthropic, Gemini, Groq) | Fewer tokens means less money, and fewer errors from per-minute token limits |
| Claude plan (Claude Code) | Fewer tokens means more turns in each 5-hour window |
| ChatGPT plan (Codex) | The same |

The page shows a **Current brain** block: which kind the current brain is, which saving steps apply to it, and which do not and why. Some steps only run on API-key brains on purpose, for example resending the chat history, because Claude Code and Codex already remember their own thread and sending it again would send it twice.

**When a plan runs out of turns**, chat follows your **Order of use**: when MAIN is out of quota, that turn runs on the Fallback 1 card (with that card's model and Effort), then Fallback 2... A plan card with several accounts uses all of them first (see section D1). Naota only uses providers **you connected and put there yourself**, because switching uses another account's quota and can cost real money. To keep a provider from ever stepping in, disconnect it, or for an API provider **Switch off** its keys. Falling back changes nothing you saved: the next turn tries MAIN first again. When no card can run, Naota says so plainly: which plan ran out and about how long until it resets. This kind of limit counts **turns per hour**, not length, so making questions shorter does not help.

When the provider gives the **reset time**, a card saying **"NAOTA will ask this again by itself at HH:MM"** appears under the notice: at that time Naota asks the same question again and answers in the same conversation, even if you closed the tab or turned off your phone. **The computer that runs Naota must stay on**, though: if Naota is installed on your own computer and you shut it down, the booking is lost. If the time has come and the chat is still busy with something else, the card says **"It is time. Waiting for the server to ask again."** The card has a **"Continue by itself when the plan opens"** checkbox (unticked, it only shows the time; your choice is remembered) and an **"Ask again now"** button. Sending a new message while you wait cancels it. Naota only schedules this when it knows the reset time, at most 3 times per question and never more than a day ahead. Shutting down or restarting the computer that runs Naota drops waiting schedules, but your question and the limit notice stay in the conversation: copy the question and send it again.

## Changing model quickly

On the Models page: drag the provider you want to the top of the **Order of use** (or press **⇅ Switch**) and choose a model with the model chip on that card. The top card becomes MAIN at once. The **◆ Behind-the-scenes model** block has its own **Swap model ▾** (which opens **BEHIND-THE-SCENES MODEL**), and the **Thinking effort** chip on each card takes effect as soon as you pick a level.

To switch one chat only, you do not need the Models page: choose a model on the model chip under the chat. That choice applies to the open chat alone.

## Changing model during a conversation

Changing model while you chat keeps the **conversation in one piece**: the new model reads everything said so far and carries on, without asking you to start again. You can switch as often as you like in one conversation.

Naota does this in two ways, depending on the kind of brain:

- **API-key brains** (OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama) remember nothing on their own, so Naota sends the chat history every turn.
- **Plan brains** (Claude Code, ChatGPT/Codex, Grok Build) keep their own thread, and Naota rejoins it because that is cheaper. But as soon as a different brain answers a turn, that thread is **missing exactly that turn**. So after each turn Naota drops the thread links of all the other brains; when you go back to one, it rebuilds the context from the saved history instead of carrying on a thread with a gap in it.

In short: switching back and forth keeps the conversation whole, and only the first turn after a switch costs a little more because the history is sent again.

This used to have a bug: only ChatGPT/Codex threads were dropped, not those of other engines that keep threads, so going back to one of them made it talk as if the turns in between had never happened.

## Buttons and states at a glance

| Button / text | Where | What it means |
|---|---|---|
| **MAIN** | Top card of the Order of use | This provider is the main chat model |
| **Fallback 1**, **Fallback 2**... | The cards below in the Order of use | The order chat moves down when the card above is out of quota |
| **IN USE** (green) | A fallback card | Chat is running on this card for now because the one above cannot run |
| **⇅ Switch** | Between two cards in the Order of use | Swap those two cards |
| 6-dot handle | Top of a card (phone) | Hold to drag a card or a key row |
| Model chip / **Thinking effort** chip | On each card | Choose the model (the row **the default** is the provider's default model) / choose that card's thinking level |
| **● Linked** / **○ Not linked** | Provider card | Its state, with the number of models (a provider with several keys adds something like "2/2 keys usable") |
| **Good to go** / **Switched off** / **Out of quota, opens again at HH:MM** | Key row on an API provider card | The state of each key |
| **Used for chat** (green) / **Background work uses it** (purple) | Key row on an API provider card | The key carrying chat / background work right now |
| **⋯** | End of a key row | Turn off / Turn on, Change key, Remove |
| **＋ Add a key** | API provider card | Add a named key at the end of the list |
| **＋ Add an account** | ChatGPT, Grok Build, Claude Code card (signed in) | Add another account on the same plan (see section D1) |
| **Make a sign-in link** | The add-account box | Get the link (with a code for ChatGPT and Grok) to sign in the new account; for Claude Code, paste the code and press **OK, go** |
| **Your accounts** list | Plan card with 2 or more accounts | Used from the top down; states **Logged in** / **Not logged in** / **Switched off** / **Out of quota, opens again at HH:MM**; **⋯** for Switch off / Switch on, Log in again, Take out |
| **＋ Add another provider (N)** | Bottom of the page | Show the N providers not connected yet, to sign in or paste a key |
| **○ Not logged in** | Claude Code card | Claude Code is not connected on this machine |
| **○ Claude Code not installed** | Claude Code card | The machine running Naota has no `claude` command; follow the install box on the card |
| **Link Claude** | Claude Code card (not connected) | Step 1 is the full claude.ai sign-in (it brings the claude.ai connectors), step 2 is a backup token that lasts a year. Mac: only the token. Windows: only step 1. Claude Code older than 2.1.126 is updated first |
| **Go with a token** | Claude Code card, when step 1 fails | Skips the claude.ai sign-in and gets the long-lived token (it works, just without the claude.ai connectors) |
| **Fetch a spare token** / **Later** | Claude Code card (signed in, no token) | Gets the long-lived token as a backup to the sign-in; Later skips it and the card shows an amber reminder |
| **Send the code** | Claude Code card, after Link Claude | Sends the code the claude.ai page gave you |
| **Paste the token** / **Save the token** | Claude Code card | Paste the token made with `claude setup-token` elsewhere (it begins with `sk-ant-oat01-`) and save it |
| **Token ••••** | Claude Code card (connected on a token) | Running on the long-lived token, with its expiry date and days left |
| **Make a new token** | Claude Code card (connected on a token) | Sign in to claude.ai again for a new token, good for another year |
| **Move to a long-lasting token** | Claude Code card (machine still on the old sign-in) | Get a long-lived token to replace the old sign-in, which can expire in the middle of things |
| **Unlink** | Claude Code card | Disconnects, and Naota forgets the token |
| **↻ Look again** | Claude Code card (only while not connected) | Ask for the connection state again |
| **Sign into ChatGPT** | OpenAI OAuth card | Sign in with a device code |
| **Through the browser** | OpenAI OAuth card | The other way, for when the workspace blocks device codes |
| **Connect** | API provider card not yet connected | Save the first key; the provider goes to the end of the Order of use |
| **Save** / **Unlink** | OpenAI Compatible, Anthropic Compatible card | Save the address, key and models / clear everything and leave the Order of use |
| **Swap model ▾** | Background model | Open the background model picker (**BEHIND-THE-SCENES MODEL** on a computer, a list like the chat box's on a phone) |

## Tips

- If you just want Naota to remember things and work smoothly, keep the Claude Code card on top (MAIN). The other providers are for particular needs.
- Put at least one fallback card under MAIN (an API key provider, for example) so chat keeps going when your main plan runs out instead of making you wait.
- Got several API keys for the same provider? Add them all to its card with **＋ Add a key**: Naota uses them in turn and skips any that are resting.
- Got more than one ChatGPT, Grok or Claude account? Add them to the card with **＋ Add an account** (see section D1): when the top account runs out, the next one carries on before another provider is needed. Read the lock-risk warning first.
- Set the **Behind-the-scenes model** to something cheap so loops, Kanban work, reminders, self-learning and reading in sources do not use up your main plan. To see what uses the most, look at [Usage: tokens & cost](23-usage-and-cost.md).
- Raise the **Thinking effort** chip to Medium or High for hard questions (analysis, strategy); keep it on Off or Light for quick questions so you do not wait.
- OpenRouter is handy if you want to try many models from many companies with one key.
- To let ChatGPT use your sales tools, set up the connection on the [Connections & business data](09-connections-and-business-data.md) page first, and Naota hands it to Codex.

## Common problems

- **The Claude Code card says the Claude CLI is not installed**: the machine has no Claude Code CLI, which the Claude engine needs (the SDK uses it underneath). Install it and press **↻ Re-check**. See [Getting started & first-run setup](01-getting-started.md).
- **Signing in to ChatGPT gives no code, or fails straight away**: your workspace may block device codes. Use the **Through the browser** button in section B.
- **Signing in to ChatGPT says "Time's up, try again."**: Naota waits about 16 minutes before giving up. Press **Sign into ChatGPT** again for a new code.
- **The model chip opens an empty list**: the provider has not sent its model list yet, or has no models. Press **Re-check** or connect that provider again, or add models in `settings.json` (under `model.catalog`). See [.env configuration](16-env-configuration.md).
- **A provider is missing from the Order of use**: it is not connected (or Claude Code is not signed in). Press **＋ Connect another provider** at the bottom of the page.
- **The model gives back nothing**: try again, or choose another model with the model chip on the MAIN card. With the Anthropic API, the message also gives the reason (for example hitting max_tokens: say "continue" and the model keeps writing).
- **The Connections page shows a yellow line saying the Main Model does not support tool calling**: **none of the built-in providers** cause that line now. Before, Google Gemini was missing from the list and was reported wrongly even though MCP through the hub worked fine. The yellow line now only covers unknown providers. Claude Code, OpenRouter, OpenAI, Anthropic API, Gemini and Groq all show GREEN cards; ChatGPT OAuth has its own green card saying it runs through the Codex CLI.

- **A red banner saying "⚠ the claude brain lost its sign-in" on a machine that never used Claude**: fixed. The brain status lights kept their state in memory and nothing cleared it, so a red light from when Claude was the Main Model stayed on forever after you switched to OpenRouter. The lights now only count brains you REALLY chose (the Main Model, plus the background model when its provider is set), and clear as soon as you switch provider instead of waiting for the 10-minute sweep.
- **Disconnecting (or removing the last key of) the provider that is MAIN**: it leaves the Order of use and the next card becomes MAIN, so chat keeps working. That is intended, not a fault.
- **Chat answers from a provider other than MAIN**: MAIN is out of quota (or all its keys are resting), so that turn ran on a fallback card, which shows the **IN USE** badge. The next turn tries MAIN first again.
- **ChatGPT OAuth says the Codex CLI is not installed**: this channel needs the Codex CLI on the machine. Both npm CLI engines (Claude Code, Codex) are installed with Naota by `install.sh` and `setup.bat`; the Docker image carries Codex, and the container installs Claude Code itself when it starts, so this usually means an older installation, and **updating Naota** once fixes it. You can also install it by hand: `npm i -g @openai/codex`.

## See also

- [Connections & business data](09-connections-and-business-data.md) - setting up data sources and tools that every engine shares.
- [Usage: tokens & cost](23-usage-and-cost.md) - which model and which work use the most.
- [Agents & Workflows](07-agents-and-workflows.md) - choosing a model for each agent.
- [Getting started & first-run setup](01-getting-started.md) - installing the Claude Code CLI and the Codex CLI.

Still stuck? See [Troubleshooting & FAQ](17-troubleshooting.md).
