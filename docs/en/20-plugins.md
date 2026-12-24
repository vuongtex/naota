# Plugins: new built-in tools that every engine can use

*[Tiếng Việt](../20-plugins.md) · **English***

Plugins let you give Naota **new tools** without touching its source code. You put a Python folder in the right place, Naota loads it by itself, and from then on every engine (Claude Code, ChatGPT/Codex, OpenRouter, OpenAI, Anthropic, Gemini) can call that tool.

This page explains how to read the plugin list in the dashboard, switch each plugin on or off, what the 11 plugins that come with Naota do, and how to add your own, with the safety rules you need to know first.

## What a plugin is

A plugin is **a single folder** with 2 files:

- `plugin.yaml`: gives the name, slug, description, version, whether it is switched on, the lowest permission level it needs, and the lists of tools and hooks.
- `plugin.py`: the Python code, which must contain a `register(ctx)` function. Inside it you call `ctx.register_tool(...)` to add a tool and/or `ctx.register_hook(...)` to add a hook.

A plugin can give Naota two kinds of thing:

- **A tool**: something an engine can call, such as `naota_now` (what time is it in Vietnam) or `naota_generate_image` (make an image). Plugin tools pass through the MCP Hub, so **every engine can use them**, not just Claude Code.
- **A hook**: code that runs **around every tool call**. This version has two events around tools: `pre_tool_call` (before the tool runs) and `post_tool_call` (after it is done). If no plugin registers a hook, Naota wraps nothing, so it costs nothing. A third event, `chatbot_turn_context`, runs once for each turn of a dedicated bot and lets a plugin add one line of context (see [below](#chatbot-turn-context-hook-chatbot_turn_context)).

Plugin tools **follow Naota's 3 permission levels** just like any other tool, so a loop running read-only cannot call a plugin tool that writes.

## Plugin, Skill or MCP?

People often mix these three up. Ask yourself "what exactly is missing":

| What is missing | Use | What it really is |
|---|---|---|
| Naota does not know **how to do** a kind of work the way you want | **Skill** | A `SKILL.md` file of instructions. No code runs; it only teaches the AI the right steps. See [Skills](06-skills.md). |
| You need a **real action** in Python (a calculation, reshaping data, calling a simple API, reading or writing files by your own rules) that nothing else does | **Plugin** | Real Python code that adds tools and hooks for every engine. |
| You need an **outside data source** that already has a server (POS, ads, calendar, email, notes...) | **Connection (MCP)** | Hook up the existing server on the Connections page; no code needed. See [Connections and business data](09-connections-and-business-data.md). |

In a sentence: a skill is **know-how**, a plugin is **code that really runs**, and an MCP is **a data source that already exists**. If there is already an MCP for what you need, do not write a plugin.

## Where to find it

Open the dashboard (port 7777 unless you changed it). In the left rail, open the **Advanced** group and click **Plugins**. The page title is **Plugins**, with the subtitle "Tools and hooks that run inside Naota, callable by any engine".

Just under the title there are three short blocks:

1. A description: "Plugins add native **tools** (callable by engines) and **hooks** to Naota without touching the core, usable on EVERY engine (Claude Code, Codex, API) through the hub, respecting the 3 permission levels like any other tool."
2. An orange warning (only when this machine blocks your own plugins): "**⚠ This machine has your own plugins locked off.** This machine sets the environment variable `NAOTA_ENABLE_USER_PLUGINS=false` so global and brain plugins do not run. Remove it (or set it to true) and restart Naota. Bundled plugins keep running normally."
3. A grey line telling you where to put plugins: "Drop a GLOBAL plugin (used by EVERY brain) into `<the real path on your machine>` · each plugin is `plugin.yaml` + `plugin.py`. Or tell Naota in the chat box: 'create a plugin ...'."

The path on the third line is the **actual** path on the machine running Naota, so copy it from the screen instead of typing it from this page.

Below come the plugin cards, sorted by where they come from: Bundled first, then Global, then Current brain; inside each group, by name. If there are none at all, the page says "No plugins yet. Drop a plugin folder into `<path>` then reload."

## What a plugin card shows

Each plugin has a card. From top to bottom:

**Top line (left):** the 🧩 icon, the plugin's name, then its **slug** in small grey text (the folder name), then a label saying where it comes from:

| Label | What it means | Where it is kept |
|---|---|---|
| **Bundled** (green) | Comes with the app, published by Naota, trusted | `system/plugins/<slug>/` in the install folder |
| **Global** (blue) | One you added, shared by **every brain** | Naota's state folder, `<NAOTA_STATE_DIR>/plugins/<slug>/` |
| **Current brain** (orange) | One you added, for **one brain** only | `<brain>/plugins/<slug>/` (an older brain may have `<brain>/Naota/plugins/<slug>/`) |

If two have the same slug, the later source wins: a "Current brain" plugin called `datetime-vn` takes the place of the "Bundled" one with that name.

**Top line (right):** its current status (see the table in "Buttons and statuses at a glance").

**Description:** what is written in the `description` field of `plugin.yaml`.

**Details line:** separated by middle dots: "needs permission: ...", then the version (`v1.0.0`), then the author. For example: "needs permission: view only · v1.0.0 · Naota (bundled)".

**Chips:** each tool the plugin offers is a chip with a 🔧 icon and the tool's name; each hook is a 🪝 chip with the event's name. These are exactly the names the engine calls, so if you want Naota to use a certain tool, mention the name on its chip.

**Button at the bottom:** **Enable** or **Disable** (whichever fits its current state).

A plugin that is not running has a greyed card. If it hit an error, the reason is shown in red just below the chips.

## Step by step

### Step 1: see which plugins are running

Go to **Connections > Plugins** and look at the status on the right of each card. Only cards showing **● running** really give tools to the engine. A greyed card cannot be used at the moment.

### Step 2: switch a plugin on or off

1. Find the card you want.
2. Press **Enable** (or **Disable**) at the bottom of it.
3. The list reloads and the status changes straight away.

For a **Bundled** plugin, Naota does not change the app's own files: your choice is saved in a `plugins.json` file in the state folder. That way, updating Naota to a new version **keeps** your choice.

For **Global** and **Current brain** plugins, Naota writes `enabled: true/false` directly into that plugin's `plugin.yaml`.

The change works at once, with no restart: Naota refreshes the hub's cache so the tool appears or disappears at the next chat turn, and the brain's list of capabilities, `Naota/index.md`, is rebuilt as well.

There is one exception: if you switch on a **Global/Current brain** plugin on a machine that sets `NAOTA_ENABLE_USER_PLUGINS=false`, Naota shows a box saying the plugin is switched on in its manifest BUT this machine blocks plugins you installed, and that you need to remove the variable (or set it to true) and restart. The card then shows **⚠ turned off on this machine**.

### Step 3: check the engine can see the tool

Open the chat box and just ask, for example "what time is it" (the `datetime-vn` plugin) or "list my Facebook Pages" (the `meta-pages-graph` plugin). Naota knows which plugins are running because a "Running plugins" list with their tool names is included in every chat turn.

If the permission level blocks a tool, the answer includes the error exactly as it is, beginning with `ERROR: tool '<name>' needs a higher permission level`. If a tool needs a connection you have not set up, the error says which page to go to to set it up.

## The plugins that come with Naota

These come with the app (the **Bundled** label). All of them are on from the start except `tool-audit`.

| Name on the card | slug | Tools | Minimum level | At the start |
|---|---|---|---|---|
| Time and date (timezone picked in Settings) | `datetime-vn` | `naota_now`, `naota_date_add` | read only | On |
| Recurring jobs and reminders | `naota-schedule` | `naota_schedule` | write (safe) | On |
| Queue Kanban work | `naota-task` | `naota_task` | write (safe) | On |
| Attach another MCP | `naota-connect` | `naota_add_mcp` | write (safe) | On |
| Create and view images (ChatGPT) | `image-chatgpt` | `naota_generate_image`, `naota_describe_image` | write (safe); viewing: read only | On |
| Read YouTube videos | `youtube-read` | `naota_youtube_read` | read only | On |
| Meta Ads (Graph API) | `meta-ads-graph` | `meta_ads_accounts`, `meta_ads_insights`, `meta_ads_campaigns`, `meta_ads_get` | read only | On |
| Facebook Pages (Graph API) | `meta-pages-graph` | `fb_pages_list`, `fb_page_posts`, `fb_page_comments`, `fb_page_scheduled`, `fb_page_post`, `fb_page_photo`, `fb_page_album`, `fb_page_video`, `fb_page_edit`, `fb_page_delete`, `fb_page_reply` | full power | On |
| Facebook monitoring (Apify) | `fb-monitor-apify` | `fb_monitor` | read only | On |
| Tool usage log | `tool-audit` | `naota_tool_stats` + the `post_tool_call` hook | read only | **Off** |

In more detail:

- **Queue Kanban work**: puts a background job in the queue straight from chat (`op=add`) and shows how work in progress is going (`op=list`). The old way was `POST /kanban/task`, and calling it meant running machine commands, so only Claude Code and Codex could do it, even though the documentation said every brain could. This tool talks to the queue inside Naota directly and opens no extra HTTP door. Two firm rules: it **cannot create `full`-level jobs** (the level that spends money, creates orders and sends messages, which you have to set yourself on the Work page), and it starts at `suggest`. Moving cards between columns and approving waiting work still happen on the Work page; cancelling a job can also be done from chat (`op=cancel`).
- **Attach another MCP**: lets Naota connect a new MCP source straight from chat, and it **shows up on the Connections page** under "Linked", like an account you added yourself, shared by every brain. Before this plugin, Naota could not write into the connection store, so all it could do was run `claude mcp add`; that server went into Claude Code's own settings, where the other six brains could not see it, and on the Connections page it did not appear under "Linked" but in the folded "Connections already in Claude Code and Codex" section (closed by default), so it looked as if nothing had been added. Three safety rules: the permission level starts at **read only** (raise it yourself on the Connections page if you want it to write); a source that runs a **local command** (stdio) is added **switched off**, so you can read the command before switching it on; and for a service that is already in the Connections catalogue (Gmail, Calendar, POS...), Naota points you to the right card instead of making a second, hand-written copy. If the connection test fails, the entry **stays** on the Connections page with the reason, instead of quietly disappearing.
- **Zalo extras (the `naota.zalo` pack on Naota Store)**: the Zalo tools that fill the gaps in the standard MCP no longer come inside the app, so people who do not use Zalo do not have to carry them. The pack has sending images and files (`zalo_send_image`), tagging the right people, and notes, reminders and polls in a group (`zalo_group_members`, `zalo_send_mention`, `zalo_create_note`, `zalo_create_reminder`, `zalo_create_poll`), and reading images posted in a group (`zalo_read_images`). Naota offers it as soon as you scan the Zalo QR; on a machine that already used Zalo, the Connections page shows an install button. Details in [Zalo](12-zalo-agent-mcp.md).
- **Time and date (VN)**: tells Naota today's date, the time and the day of the week in Vietnam time (UTC+7), and works out dates like "in 3 days" or "last week". It only uses Python's standard library and needs no network. It is also the simplest plugin to read if you want to write your own.
- **Recurring jobs and reminders**: lets you create, list and cancel recurring jobs and reminders **with a sentence in chat**, without typing any YAML. Work that repeats and should last is written to `Naota/loops/<slug>.md` (you can edit it in Obsidian); one-off reminders or cron schedules go into the reminder store. Details in [Recurring jobs and reminders](08-recurring-jobs.md).
- **Create images (ChatGPT)**: makes images from a description using the **ChatGPT plan** you are signed in to (OAuth), without an OpenAI API key. Images are saved in the brain's `attachments/` and shown right in the answer. ChatGPT must be connected on the **Models** page; otherwise the tool says ChatGPT (OAuth) is not connected and tells you to sign in on the Models page and try again.
- **Read YouTube videos**: paste a video link in chat and ask for a summary. The plugin fetches the video's **real subtitles** (the way the YouTube player does), so Naota reads what is actually said instead of guessing from the title. No API key, no YouTube sign-in, and it works on **every engine**, including API engines that cannot open a web address. When YouTube blocks the server, it tries six versions of the player before falling back to yt-dlp, which gets past most "are you a robot" checks. If a video has no subtitles, is private or is blocked by YouTube, the tool says why so Naota does not make anything up. A long video that was cut short carries on when you ask it to "keep reading". Details in [Chat](02-chat-and-voice.md).
- **Per-chat Zalo rules**: set how Naota behaves in each Zalo group or with each customer, in plain words (stay silent, report every message, report on keywords, remind you when a reply is more than N minutes late). The rules are written to `Naota/zalo/<slug>.md`, so you can read and change them.
- **Safe Zalo sending**: sends Zalo messages instead of the raw tool. It sticks to the listening account and can only send to chats on the watch list; when a name fits several people, it refuses and makes Naota ask you which one. These two Zalo plugins are shared with [the Zalo channel](12-zalo-agent-mcp.md).
- **Meta Ads (Graph API)**: reads Facebook/Instagram ad figures (ad accounts, campaigns, results). **Read only; it spends no money.** Needs the "Meta Ads (Facebook & Instagram)" connection on the Connections page.
- **Facebook Pages (Graph API)**: manages Pages. Reading the list of Pages, posts and comments is read-only; posting, uploading photos, albums and videos, editing text, deleting posts and replying to comments are **real, public** actions and need the full-power level. It uses the Pages connected on the Facebook Messenger card on the Connections page (or the store's Facebook Pages connection, if that was installed before).
- **Facebook monitoring (Apify)**: watches **public** Pages and Groups to find posts that are being shared a lot, through the Apify service. Read only, does not touch your own account, and works on a VPS. You need to paste an apify.com Personal API token into the "Facebook monitoring (Apify)" connection.
- **Tool usage log**: counts how many times **each** tool is called by the engine (through the `post_tool_call` hook) and shows you the most used ones. It is there to show how hooks work, so it starts switched off; switch it on on the Plugins page, chat for a few turns that use tools, then ask Naota which tool is used most.

About the "Minimum level" column: that is the level declared for the **whole plugin**, which is what the card shows. Each tool inside still has its own level. For example, `meta-pages-graph` shows "full power" on its card, but its three tools for reading posts and comments only need read-only; only the posting and deleting tools need full power.

## Plugins that come with a Package

A **Package** installed from the **Naota Store** page (Connections group) can bring plugins with it, which means new tools and not just connection services. Their cards show up here with the label **From a package**.

They are different from the other three sources in three ways:

- **You switch them on, off and remove them in the store**, not here. A plugin belongs with its whole package, so switching it on its own would only cause confusion. The card on this page has a button that takes you straight there.
- **`NAOTA_ENABLE_USER_PLUGINS` does not apply to packages.** A package goes through the installer, which means you saw the screen listing every code file before you agreed, and its code fingerprint is checked every time it loads.
- **The package's code is locked to what you agreed to.** When it is installed, Naota records a fingerprint of all the code in the package. Each time it loads, Naota works it out again and compares: if even one byte is different, the plugin **does not run**, and the card says the code in the package has changed since you agreed to install it. To keep using it, reinstall it from the store so you can check and agree again.

A note if you edit by hand: opening a package's `plugin.py` in a Windows editor and saving it is enough to change the fingerprint, because many editors change the line endings. That is not a bug; the file really is different. If you want to change a plugin, do it in your own plugin folder, not inside a package.

A package **may not** bring a plugin with the same name as one of Naota's bundled plugins. The installer refuses at once and names the clash, so no package can secretly replace a core tool.

## Taking a plugin off the list completely

**Disable** keeps the card on the page; **Remove** takes it off the main list. Both take the plugin's tools away from every brain; the only difference is whether you still mean to use it.

Removing **does not delete the files** from the install. Naota just notes your choice in the state folder, so updating Naota does not bring the plugin back, and putting it back takes one click in the **Uninstalled** section at the bottom of the page (folded unless you open it).

This works for **Bundled** plugins that come with Naota too. It is how you tidy up the default set when you do not use one of them.

## Minimum permission levels and run modes

Every plugin tool states the lowest permission level it needs, and every Naota run has a highest level it is allowed. A tool only runs when the run's level is high enough.

| The tool's minimum (the card label) | What it means | Which modes can run it |
|---|---|---|
| `readonly` - "view only" | Only reads or calculates, changes nothing | Every mode |
| `safe` - "can write files" | Writes files or uses up quota | Drafts only and Can do everything |
| `full` - "can do everything" | A real action outside (posting, deleting, sending) | Can do everything only |

The chat box you type in runs at the full level, so all three kinds can be used there. A [recurring job](08-recurring-jobs.md) set to **Suggest only**, on the other hand, can only run read-only tools; when it meets a tool that needs more, it returns `ERROR: tool '<name>' needs a higher permission level (...)` and stops instead of taking a risk. This block is in the code, not just an instruction in the prompt, so no model can talk its way around it.

## Adding your own plugin

### Step 1: choose where it goes

There are two places, depending on whether the plugin should be shared or kept to one brain:

- **Global** (best for most cases): `<NAOTA_STATE_DIR>/plugins/<slug>/`. Every brain sees it and every engine can call it. The real path is already shown on the grey line of the Plugins page, so copy it from there. `NAOTA_STATE_DIR` is the project's `server/` folder unless you changed it; on Docker or a VPS it is usually `/data/state`.
- **One brain only**: `<brain>/plugins/<slug>/`. Only that brain can use it. Good when the plugin is closely tied to one brain's data.

`<slug>` is the folder name and must be lowercase ASCII without accents, start with a letter or a digit, and contain only letters, digits, dots, underscores and hyphens. If you use other characters, Naota skips the plugin and reports "invalid slug".

### Step 2: write plugin.yaml

```yaml
name: Shipping calculator
slug: tinh-tien-ship
version: 1.0.0
description: Works out the delivery fee from the parcel weight with the shop's price list.
author: Your name
enabled: false     # start it switched OFF; switch it on after reading the code again
min_mode: readonly # one of readonly, safe, full
tools: [tinh_tien_ship]
hooks: []          # e.g. [post_tool_call]
```

The `tools` and `hooks` fields here are only used **to show the chips on the card**. What really creates the tool is the code in `plugin.py`, so keep these two lists in line with the code to avoid confusion.

### Step 3: write plugin.py

```python
def register(ctx):
    # args arrives as a dict; give back a string, or "ERROR: ..." when something is wrong
    def tinh_phi(args, ctx):
        can_nang = float((args or {}).get("kg") or 0)
        return f"Delivery fee: {int(can_nang * 5000)} dong"

    ctx.register_tool(
        name="tinh_tien_ship",
        description="Works out the delivery fee from the weight in kg. Call it when a customer asks what shipping costs.",
        handler=tinh_phi,
        min_mode="readonly",
        schema={
            "type": "object",
            "properties": {"kg": {"type": "number", "description": "Weight of the parcel in kg"}},
            "required": ["kg"],
        },
    )
```

Things to keep in mind while writing it:

- A tool's name must begin with a lowercase letter and use only lowercase letters, digits and underscores.
- The `description` is what the engine reads to decide **when** to call the tool, so say clearly when to use it and what it needs. With a vague description, the tool just sits there unused.
- The handler can be a normal function or an `async` one. Returning a string is simplest; if you return a dict, Naota turns it into JSON.
- `ctx` gives you `ctx.slug`, `ctx.vault_root` (the brain being used) and `ctx.data_dir` (a private folder for the plugin's own state, which is **not** inside the brain, so it does not clutter your notes).
- To call another Naota tool (Naota's own, a connection's, another plugin's), use `await ctx.call_tool("inbox_reply", {"conversation_id": 1, "text": "..."})` in an `async` handler; a normal (sync) webhook event handler uses `ctx.call_tool_sync(...)`. The call goes through the same permission check as a call from the AI, at the current turn's level but never higher than the `min_mode` of the tool or handler that is running: a tool declared `readonly` cannot send a message through another tool. A tool name that does not exist is refused; the result is text, and an error begins with `ERROR:`.
- To make a tool refuse to run when something it needs is missing (not signed in, no key), pass `check_fn=`, a function that returns `None` when everything is ready or a sentence explaining what is missing.
- A broken plugin **does not crash Naota**: every loading step, tool call and hook is protected, and the error only shows on that plugin's card.

### Step 4: switch the plugin on

Naota **loads the plugins you add unless told otherwise**: a plugin with `enabled: true` (you pressed **Enable** on its card) runs, with no environment variable needed.

To block your own plugins completely on one machine (for example a shared server):

1. Open the `.env` file in the project's top folder (create it if it is not there; see [.env configuration](16-env-configuration.md)).
2. Add one line: `NAOTA_ENABLE_USER_PLUGINS=false`
3. Save the file and **restart Naota**.

Off can be written `0`, `false`, `no` or `off` (capital letters do not matter). The old name `NAOTA_ENABLE_VAULT_PLUGINS` still works, but if both are set, the new name wins.

## Safety rules (read these before adding a plugin you do not know)

This is the most important part of the page.

- **Plugins you add run real Python code inside Naota's own server process.** They have the same rights as that process: reading and writing files, using the network, reading environment variables. The project owner chose to **load them by default**; what still protects you is each plugin's own **Enable** switch (`enabled: true` in `plugin.yaml`).
- **Only switch a plugin on after you have read its code.** Note: anyone who can write into a `plugins/` folder (the model included, since it can write into the brain) can also write `enabled: true`. On a shared server, or one that runs bots for strangers, set `NAOTA_ENABLE_USER_PLUGINS=false`.
- **Bundled plugins (with the "Bundled" label) ignore this switch**, because they come with the Naota release. They keep working even when the machine sets `false`.
- **A plugin Naota makes from chat is always switched off** (`enabled: false`) and at the `readonly` level. Naota never switches it on for you; you have to read the code and press **Enable** yourself.
- **Do not write plugins that move money, place orders, send messages or publish.** Those belong in MCP connections and the permission system, where the blocks and logs already exist. A plugin should be `min_mode: readonly` unless you really need something else.
- **Do not copy bundled plugins into a brain.** They come with the app and update along with it; a copy in the brain hides the original and stops getting updates.

## Asking Naota to make a plugin

You do not have to write the two files yourself. Open the chat box and say what you want, for example: "Create me a plugin that calculates shipping by weight, 5 thousand per kilo, rounding up below 1 kilo."

Naota first decides what kind of capability fits (if instructions are enough, it writes a skill; if it is a data source that already exists, it suggests connecting an MCP), checks that the brain does not already have something the same, and only then writes the plugin folder. When it is done, it tells you the file names and reminds you that the plugin is switched off and how to unlock it with the environment variable.

Then you do 3 things yourself: open `plugin.py` and read the code (on the **Documents** page if the plugin is inside a brain), set the environment variable if needed, then go to **Plugins** and press **Enable**.

## Hooks: code that runs around each tool call

As well as tools, a plugin can register hooks. This version has two events:

| Event | When it runs | What it gets |
|---|---|---|
| `pre_tool_call` | Right before a tool (any tool) runs | `tool_name`, `args`, `mode`, `vault_root`, `turn` |
| `post_tool_call` | Just after a tool is done | the same plus `result` |

`turn` tells a hook **who is speaking** in that tool call: `kenh` (the channel), `sender_id` (the id of whoever sent this message; in a group it is still the sender, not the group), `chat_type` (`private` or `group`), `chat_id` (the conversation) and `la_chu` (`true` on the dashboard and the owner's admin channels, always `false` for a dedicated bot). When it cannot be known (background work, an engine that cannot pass the turn key yet), `turn` is `None`: a hook that needs to know who it is must treat `None` as "nobody", never as the owner.

A hook wraps **every** tool call, MCP tools and core tools included, not just that plugin's own tools. Use it for logging, counting or alerts. When no plugin registers a hook, Naota wraps nothing, so there is no slowdown. The `tool-audit` plugin is a working example: switch it on and every tool call is counted into a file that belongs to the plugin.

## Chatbot turn context hook (`chatbot_turn_context`)

The third event does not wrap tool calls. It runs **once for each turn of a dedicated bot**, just before the engine writes its reply. It solves something the model cannot do by itself: knowing **which account** is writing. The model only sees a display name, and anyone can type any name ("I'm An's mum"). The channel layer knows the real account id, and this hook passes that id to a plugin, not to the model.

The callback receives these keys (always include `**kwargs`, since more keys may be added later):

| Key | What it is |
|---|---|
| `channel` | The turn's channel: `zalo_personal`, `telegram`, `zalo`, `messenger`... |
| `account_id` | The channel account the bot replies through; empty when the bot has none |
| `bot_id` | Id of the dedicated bot |
| `chat_type` | Either `private` or `group` |
| `chat_id` | Which conversation (in a group, the group's id) |
| `sender_id` | The account id the platform gives the person who sent this message, never a display name. In a group it is still the sender. Empty for a member-joined event |
| `vault_root` | The path of the bot's brain |
| `trial` | `true` on a **Try bot** turn |

The callback returns **one short line** or `None`. Naota adds that line to the system prompt of that turn only, inside a labelled block marked with `<operator_context>`, which says the information comes from the bot owner's system, not from something the person claimed.

```python
KHACH_QUEN = {"zalo-uid-123", "zalo-uid-456"}   # your own list of regular customers

def register(ctx):
    def them_ngu_canh(sender_id="", chat_type="", **kwargs):
        if chat_type == "private" and sender_id in KHACH_QUEN:
            return "Returning customer"
        return None  # in groups, or for anyone else, add nothing
    ctx.register_hook("chatbot_turn_context", them_ngu_canh)
```

Rules Naota enforces that a plugin cannot loosen:

- **If no plugin is listening, the prompt is exactly the same, byte for byte,** as before this hook existed.
- The core **never puts the sender id into the prompt itself**. Only the line a plugin returns is added, so a plugin should return a conclusion ("verified") rather than repeat the id.
- Each line is forced onto **one line**: line breaks, control, bidi and zero-width characters become spaces, and it is cut at **300 characters**. With several plugins, each gives one line, up to **900 characters** in total. The text `<operator_context>` is removed from a line so nobody can close the block early.
- A callback that raises an error or takes longer than **2 seconds** is skipped and logged, and the reply carries on. A synchronous callback runs in a worker thread, so it cannot hold up other chats.
- Each callback gets **its own copy** of the keys: whatever one plugin changes, the next one does not see.

All three kinds of turn run the hook: a live turn, an Inbox **Reply for me / Suggest a reply** turn (the sender is whoever wrote the last message in that chat), and a **Try bot** turn. A try turn has `trial: true` and the try page's made-up sender (`naota-try-user`, chat `naota-try`), the same stand-in a try turn already uses for every check about a person. That id matches no real person, so a plugin that keeps a list of people takes its "stranger" path. A plugin that wants to handle try turns differently reads `trial`.

A plugin using this hook is still under the usual rules: a plugin you installed only runs with `NAOTA_ENABLE_USER_PLUGINS=true`, a Package plugin goes through the installer, and it should declare `min_mode: readonly` when it only reads.

## A plugin's own page and web addresses

A plugin can have web addresses of its own, under `/ext/<slug>/`. Use this for a settings page, or for an outside service to call in (a webhook, an OAuth door). The **Naota Gate** package (`naota.gate`) in the store is a working example.

```python
def register(ctx):
    # the plugin's own page: only a signed-in dashboard can open it
    ctx.register_http("", trang_cai_dat)
    # a door for an outside server to call in
    ctx.register_http("webhook", nhan_su_kien, methods=("POST",), public=True, no_cookie=True)
    # served under /.well-known/
    ctx.register_well_known("oauth-authorization-server", mo_ta_oauth)
```

- **A browser sign-in is needed unless you say otherwise.** An API token cannot open a plugin's page.
- **`public=True`**: no sign-in needed; the plugin checks callers itself (signature, token). Only for the methods listed.
- **`no_cookie=True`** (only together with `public`): not subject to the CSRF block, and Naota removes every cookie before passing the request on.
- **`register_well_known`**: GET only, public, no cookie. If two plugins want the same name, the one loaded first keeps it.
- Put `page: ""` in `plugin.yaml` and the plugin's card gets a **Go to page** button.
- Only bundled plugins, plugins from an installed package and global plugins can have web addresses. **A plugin inside a brain cannot**, because the model can write into the brain.

## Naota Gate: an outside AI posting into a chat

The **Naota Gate** package (`naota.gate`) opens an MCP door with OAuth for ChatGPT, Claude and other AIs. On top of the tools Naota already has, that door has the tools below, which only the outside AI sees (`server/chat_bridge.py`):

| Tool | Purpose | Gate level needed |
|---|---|---|
| `naota_chat_find` | Finds chats by title (accents ignored) or by content | Any |
| `naota_chat_read` | Reads the latest messages of a chat | Any |
| `naota_chat_send` | Posts into a chat as if the owner had typed it (no `id` starts a new chat) and waits for the answer | Full only |
| `naota_chat_result` | Reads the answer when Naota is taking a while | Any |
| `naota_chat_note` | Saves a note from the outside chat: what the owner said and decided | Draft, Full |
| `naota_sync_setup` | Switches on Naota Sync on a coding agent's machine: gives back one install command for the AI to run | Draft, Full |
| `naota_brains` | Lists the brains: name, path, the default brain, the brain used last | Any |

- **Choosing the brain:** claude.ai cannot send a header, so it cannot choose a brain that way. Every Gate tool that reads or writes a brain (files, notes, tasks, reminders...) takes an optional `brain`: a brain's name (capitals and accents ignored) or its path, checked only against the brains on this machine; an unknown name is refused along with the list of valid names. Without `brain`, the Gate uses the **Default brain for Naota Gate** that the owner chooses on the Naota Gate card of the Connections page; "Brain used last" keeps the old behaviour (the brain of the chat used most recently). Every write result says which brain it used, and the Gate's instructions tell the AI to ask the owner which brain to use before writing when there are several. The rules are in `server/gate_brain.py`.

- **A posted message runs just like a typed one:** it goes through the dashboard's own chat loop, so the answer appears live in every open tab, has a Stop button, is saved to History, written to `memory/conversations` and passed to self-learning. Its bubble is labelled **via ChatGPT** or **via Claude**.
- **A chat that is already answering** takes the message as a follow-up, just as when the owner types while Naota is working.
- **Only the owner's chats** (the main chat, assistant chats). Customer chats and team chats cannot be read or posted to.
- **A note does not run Naota:** `naota_chat_note` only saves, so it costs Naota's brain nothing, yet it takes the same route as a chat turn: History, conversation log and self-learning. Each outside chat gets its own conversation **From ChatGPT: <title>** (in the interface language); with an `id`, the note goes into that Naota chat instead. Naota cannot read ChatGPT's or Claude's history, so this is how the outside AI passes on what is worth keeping.
- These tools are **never** part of Naota's own toolset: they only appear when the package's door calls `mcp_hub.tra_loi_jsonrpc(..., gate={"source": "<AI name>"})`.

### Saving Claude Code and Codex sessions automatically (Naota Sync)

A coding agent busy writing code almost never calls `naota_chat_note` on its own. **Naota Sync** (`tools/naota-sync/naota_sync.py`) does it for it: it runs on the machine with Claude Code or Codex, as Claude Code's **Stop hook** and Codex's **notify** program. After each turn it sends the owner's prompt and the agent's final answer (not the tool calls in between) to `POST /chat/external` on Naota.

- Each outside session gets its own conversation: **From Claude Code: <project folder>: <first prompt>** or **From Codex: ...**, saved through the normal chat route, so it ends up in History, `memory/conversations` and self-learning. Naota runs no model for it and uses no quota.
- API keys in the text are hidden before saving. Very long text is cut, with a line saying how much was left out.
- When Naota is off or cannot be reached, turns that were not sent are kept and sent next time; a turn Naota already has is skipped, never saved twice.
- The hook never breaks Claude Code or Codex: failures only go to `~/.naota-sync/sync.log`.

**Setting it up: just connect the Gate.** As soon as Claude Code or Codex connects to Naota Gate, the Gate tells it to ask you once: "Turn on Naota Sync?". Say yes and it calls the `naota_sync_setup` tool, runs the install command on its machine and reports back. No command to type, no token to copy. To switch it on later, tell it "turn on Naota Sync".

- That tool makes a **save-only** token: it can reach `/chat/external` and nothing else; it cannot run a chat turn and cannot read anything. It appears on the **Integrations** page, **API tokens** tab, named "Naota Sync (Claude Code)"; cancel it there.
- It needs the Draft or Full level of the Gate door. Naota's address comes from the domain in **Preferences** (or `DOMAIN_NAME`); if there is none, the AI uses the Gate address it connected to.
- It needs Python 3.8 or newer on that machine. Sessions already open pick up the hook after Claude Code or Codex restarts.

Setting it up by hand (on a machine not connected to the Gate): create a token on the **Integrations** page, **API tokens** tab, then:

```bash
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/tools/naota-sync/naota_sync.py
python3 naota_sync.py install --url https://<your-naota-domain> --token jvs_...
```

`install` tests the connection first and installs nothing if the URL or token is wrong. It copies the script to `~/.naota-sync/`, adds the hook to `~/.claude/settings.json` and a `notify` line to `~/.codex/config.toml` (keeping a `.bak` copy). If Codex already had a notify program, that one keeps running too. For one side only, add `--claude` or `--codex`.

- The first turn in a Claude Code session also sends what was said earlier in it, before the install.
- Status: `python3 ~/.naota-sync/naota_sync.py status`. To remove it: `... uninstall` (puts back Codex's earlier notify).
- To never send one folder, add its path to `"exclude"` in `~/.naota-sync/config.json`. To pause it in one shell: `NAOTA_SYNC_OFF=1`.

## Buttons and statuses at a glance

| What you see | What it means or does |
|---|---|
| **● running** (green) | Loaded, and the engine can use its tools |
| **⚠ turned off on this machine** (orange) | You switched it on, but this machine sets `NAOTA_ENABLE_USER_PLUGINS=false` |
| **⚠ Failed** (red) | The manifest is broken or the code failed to load; the reason is shown below the chips |
| **○ off** (grey) | The plugin is there but switched off, so it offers no tools |
| **● on (never run yet)** (orange) | Rare: switched on but not loaded for some other reason. Reload the page; if it stays, look at the server log |
| The **Bundled** / **Global** / **Current brain** label | Where the plugin comes from (the app / the folder shared by every brain / one brain) |
| A **🔧 name** chip | A tool the plugin offers; the name the engine calls |
| A **🪝 name** chip | One of the plugin's hooks (`pre_tool_call`, `post_tool_call` or `chatbot_turn_context`) |
| "needs permission: view only / can write files / can do everything" | The lowest permission level at which the plugin's tools may run |
| The **Enable** button | Switches the plugin on (the card is off) |
| The **Disable** button | Switches the plugin off (the card is on) |
| A greyed card | The plugin is not running |
| The orange warning at the top | Your own plugins are still blocked; bundled plugins keep working |

## Useful habits

- Before writing a plugin, ask yourself again: is what is missing the **know-how** or the **action**? If it is know-how, write a skill, which is much cheaper and easier to change.
- Start by reading `system/plugins/datetime-vn/plugin.py`: it is short, only uses the standard library, and shows how a reading tool works. For a hook, read `tool-audit`.
- Use **Global** unless there is a clear reason to tie a plugin to one brain. Global does not depend on the brain, so it still works when you switch brains.
- If you are not using a plugin, **switch it off** instead of deleting its folder, so switching it back on later takes one click.
- Switching off plugins you do not use also shortens the list of tools given to the model, which helps it pick the right one.
- To see which capabilities Naota currently sees (agents, skills, workflows, loops, plugins), open the brain's `Naota/index.md` on the **Documents** page; it is rebuilt every time you switch a plugin on or off.

## When something goes wrong

- **The card shows "⚠ turned off on this machine":** this machine sets `NAOTA_ENABLE_USER_PLUGINS=false`. Remove that line from `.env` (or set `true`) and restart Naota. The variable is only read at startup.
- **You set the environment variable and it is still blocked:** check that the `.env` file is in the project's top folder, that the line does not start with `#`, and that the value is `true` (or `1`/`yes`/`on`). On Docker, set the variable in the container's Environment section, not in a file on the host.
- **A plugin you just added does not appear on the page:** the folder must be **directly** inside the plugins folder (not one level deeper) and must contain `plugin.py` (or `__init__.py`). Otherwise Naota does not treat it as a plugin. The folder name must also be a valid slug (lowercase, no accents).
- **The card shows "⚠ Failed" with "plugin.py missing":** the folder only has `plugin.yaml`. Add the code file.
- **The card shows "⚠ Failed" with "manifest error: ...":** `plugin.yaml` is not valid YAML. Most often, a description contains a colon without quotes around it.
- **The card shows "⚠ Failed" with "no register(ctx) function":** `plugin.py` has no `register` function, or it has a different name. It must be called exactly `register` and take one parameter.
- **The card shows "⚠ Failed" with the name of a Python error (`ModuleNotFoundError`, for example):** the plugin uses a library that is not installed in Naota's Python environment. Install it into the virtual environment Naota really runs in, then restart.
- **The plugin is running but the engine cannot see the tool:** most likely the tool's name **clashes** with an existing MCP or core tool. Naota does not let a plugin take a core tool's place, so it skips that tool and writes a line in the server log. Rename the tool in `plugin.py` (a prefix of your own is safest). Core names you cannot reuse: `naota_connections`, `naota_read_file`, `naota_list_dir`, `naota_write_file`, `naota_use_skill`.
- **The tool returns `ERROR: tool '<name>' needs a higher permission level`:** the run has limited permissions. If it is a recurring job, raise that job's mode (see [Recurring jobs and reminders](08-recurring-jobs.md)); if it is your own plugin, check the `min_mode` given in `register_tool`.
- **The tool returns "not connected ...":** the plugin needs a connection you have not set up. Do exactly what the error says, usually going to the **Connections** page (or **Models** for the image plugin).
- **Pressing Enable says "plugin not found":** the list on screen is out of date compared with the disk (you just deleted or renamed the folder). Reload the page.
- **Pressing Enable says "failed to write the manifest":** Naota cannot write to `plugin.yaml`, usually because of folder permissions or because another program has the file locked. See also [Troubleshooting and FAQ](17-troubleshooting.md).

## See also

- [Skills](06-skills.md) - for when what is missing is know-how, not running code.
- [Connections and business data](09-connections-and-business-data.md) - connecting outside data sources; the Meta Ads, Facebook Pages and Apify plugins get their tokens there.
- [Models and engines](10-models-and-engines.md) - how every engine gets plugin tools.
- [Recurring jobs and reminders](08-recurring-jobs.md) - the three permission levels of background work, and the `naota-schedule` plugin.
- [Zalo Agent MCP](12-zalo-agent-mcp.md) - Zalo now uses the MCP of Naota's own `naota-zalo` CLI and no longer has a plugin of its own.
- [.env configuration](16-env-configuration.md) - setting an environment variable and restarting.
- [Agents and Workflows](07-agents-and-workflows.md) - Naota's other kinds of capability.
