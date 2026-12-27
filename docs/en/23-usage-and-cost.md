# Usage: how many tokens, and what they cost

*[Tiếng Việt](../23-muc-dung-token.md) · **English***

The **Usage stats** page answers two linked questions: *how many tokens did I use* and *how can I use fewer*. Naota works these numbers out itself from the real logs on your machine instead of asking the provider. That way you also see something Claude and ChatGPT never show you: how much Naota's own background work used.

At the top of the page sits the **Token saving mode** block with three buttons. It used to be its own "Saving" page in the sidebar. The two were put together because, while they were apart, people read the whole bill and never noticed the switch.

This page explains how to pick a saving level, what each card, chart and table means, and how to use them to find what is using up your allowance.

## What the page gives you

Naota sees the input and output tokens of **every** answer, whichever engine produced it (Claude Code, ChatGPT/Codex, OpenRouter, OpenAI, Anthropic). So the figures here are measured the same way for everyone, **whether or not the provider publishes any quota**.

Keep two things in mind before reading any number:

- **It shows what YOU HAVE USED, not what is left of a subscription.** Most providers do not offer their quota through an API. This page counts what has gone through, and cannot know how much of your plan remains. OpenRouter is the only exception (see below).
- **The cost shown is a CONVERSION, not money you paid.** On a Claude or ChatGPT subscription, the dollar figure only tells you "what this would have cost at API prices". Only OpenRouter shows real money.

On the page you will find: filters for 8 periods and 4 providers, summary cards compared with the previous period, a chart of tokens per day, three breakdown bar charts (who used it / what kind of work / which provider), two ranking tables (models and projects), and a list of saving suggestions written for you.

## How to get there

Open the dashboard (port 7777 by default). In the left rail, open the **Setup** group (fixed at the bottom of the rail) and choose **Preferences → Amount used**.

The **Amount used** tab holds the filters, the token figures and the costs.

## Token saving mode, the block at the top of the page

On every chat turn, Naota has to send the model a load of background: who it is, what tools it has, what it remembers about you, what was said before. That load costs money and uses up allowance. The three buttons set how big it is.

- **Off** - the Full mode. Everything, on every turn. Safest and most expensive.
- **Optimised** - only what has to do with the question just asked: memory chosen to fit, skills loaded when needed.
- **Ultra-saving** - the same as Optimised, plus a shortcut for simple questions that need no lookup. **This is the default.**

Each button shows how much it saves as a percentage and how many tokens per turn are left. That figure is **measured on your own brain and memory**, not a sales number, so two machines show different figures.

If a level does not work with the brain you are using, its button says so plainly: *"not applicable to the brain in use"*. For example, the Ultra-saving shortcut only works on API-key brains, so on a subscription plan it is the same as Optimised.

Once enough turns have run in both modes within 24 hours, a block of **measured** figures appears just below the three buttons: tokens per turn in Full mode, tokens per turn while saving, and the percentage saved. These are actual figures, not estimates.

**A new level applies straight away**, without a restart. If Naota's answers get worse, pressing **Off** puts things back as they were at once.

### Why Ultra-saving is the default

The default used to be **Off**, and hardly anyone switched it on, so most people were paying for the most expensive mode without knowing. On a sample brain, Off sent about 8,900 fixed tokens per turn and Ultra-saving about 460.

It is a safe default, not a gamble: every path in this mode is **fail-closed**. If something it needs is missing, that turn falls back to Full mode instead of giving a wrong answer.

Once you **press a level yourself**, Naota keeps that choice and no update changes it, even if what you pressed was **Off**. The line under the three buttons tells you whether you are on the default or on your own choice.

## Step by step

### Step 1: open the page and let the first scan run

When the page opens it says "Working out token figures...". The first time, Naota **scans the logs again** before drawing anything, which can take a few seconds if you have months of use. After that, changing a filter only reads the index without scanning, so it is very quick.

If you see "Token figures didn't load.", the server sent nothing back; see "When something looks wrong" below.

### Step 2: pick the period

The first row has 8 period buttons: **So far today**, **Yesterday**, **Current week**, **Previous week**, **Current month**, **Previous month**, **Past 3 months**, **Current year**. The chosen one is highlighted. The page starts on **Current month**.

Every period is compared with the matching period before it, and the comparison is shown just below the "All tokens" card.

### Step 3: filter by provider

To the right of the period buttons is a group of 4 joined buttons: **All** (the default), **Claude Code**, **ChatGPT**, **API**. Press one to see only that source.

This filter applies to the summary cards, the chart and the breakdown tables. The **Tips** section at the bottom always counts every provider and ignores the filter.

### Step 4: read the summary cards

The row of cards below the filters:

| Card | The big number | The small line underneath |
|---|---|---|
| **All tokens** | All tokens in the period (including tokens read from cache) | "▲ x%" or "▼ x%" with "vs last period"; without an earlier figure it says "nothing from last period to compare" |
| **Tokens/day** | The average per day over the period | "average in the period" |
| **Saved by cache** | What share of input tokens were read from cache | "context reuse (high = cheap)" |
| **Chat sessions** | Sessions that used tokens in the period | "about ... per session" - the average tokens per session |
| **Converted cost** | Money worked out at API list prices | "at API prices" |
| **OpenRouter left** | The real balance left (shown only when an OpenRouter key is set) | "real money spent $..." |

Watch the arrow colours: **▲ (up) is red, ▼ (down) is green**. On this page, going up is bad news.

About **Saved by cache**: "All tokens" includes tokens read from cache, so it looks very big. A high cache hit means most of that big number is just re-reading old context (very cheap), not loading anything new. Read these two cards together.

### Step 5: look at the chart of tokens per day

The **Tokens per day** section draws one bar for each day. Each bar is split into 3 colours by provider, with a legend underneath:

- **Claude** - the interface's accent colour
- **ChatGPT** - shown in green
- **API** - shown in blue

The horizontal axis shows the days of the month. Point at a bar to see a note like "2026-07-29: 12.3M tokens". Long periods (Past 3 months, Current year) make the chart scroll sideways.

### Step 6: find what is using the tokens

Under the chart are three horizontal bar charts, the most useful part of the page:

- **Consumption source (you vs Naota)** - two rows: "Typed by you" and "Naota (running itself)".
- **What ran** - split into four rows: "Chat", "Background (loops/schedules)", "Subagent", "Asked by you".
- **Provider** - split into "Claude Code", "ChatGPT/Codex", "API (OpenRouter...)".

What each label means is explained in [Consumption source and activity type](#consumption-source-and-activity-type) below.

Then come two ranking tables of up to 8 rows each:

- **Costliest models**: columns Model, Tokens and Converted. Model names are shortened to fit (the `claude-` / `gpt-` prefix dropped, long endings cut). The Converted column shows "-" when the model is missing from the price table.
- **Costliest brains**: columns Brain or project, Tokens and Session count. "Brain or project" is the brain's name when Naota knows which brain the session belonged to, and otherwise the name of the working folder.

### Step 7: read the Suggestions

When a figure passes a threshold, Naota adds suggestion cards at the bottom of the page. An ⚠️ card with an orange border is something you should act on; a 💡 card with a blue border is a hint. The thresholds are listed under [Saving suggestions](#saving-suggestions).

No cards means everything is within normal range, not that something is broken.

## The 8 periods at a glance

All day boundaries use Vietnam time (UTC+7).

| Button | What is shown | Compared with |
|---|---|---|
| **So far today** | The current day | Yesterday |
| **Yesterday** | Yesterday | The day before yesterday |
| **Current week** | Monday until today | The same days of last week |
| **Previous week** | Last week, Monday to Sunday | The week before |
| **Current month** | The 1st until today | The same number of first days of last month |
| **Previous month** | All of last month | All of the month before |
| **Past 3 months** | The last 90 days | The 90 days just before those |
| **Current year** | 1 January until today | 1 January last year until the same date last year |

The way "Current week" and "Current month" are compared is on purpose: a period that is still running is compared only with **the same part** of the previous period, not the whole of it. Otherwise, on the 3rd of every month you would see a 90% drop.

## Consumption source and activity type

This is where you find out **what is using up your allowance**, which is exactly what the provider's own figures do not tell you.

**Consumption source** has two parts:

| Label | Meaning |
|---|---|
| **Typed by you** | Sessions where you ran `claude` in a terminal yourself, outside Naota |
| **Naota (running itself)** | Sessions Naota started through the Agent SDK: dashboard chat, Telegram chat, background work, workflows |

**What ran** has four parts:

| Label | Meaning |
|---|---|
| **Chat** | Turns that belong to a real conversation in your history |
| **Background (loops/schedules)** | Turns Naota ran without a conversation: recurring jobs, reminders, Kanban work, digesting sources, self-learning |
| **Subagent** | Turns from a helper agent the engine started for a side task |
| **Asked by you** | Turns from sessions you typed yourself outside Naota |

A growing **Background (loops/schedules)** bar is the clearest sign that loops run too often. Check them in the **Repeating** view of the **Tasks** page ([Recurring jobs and reminders](08-recurring-jobs.md)) or on the **Tasks** page ([Work / Kanban](21-kanban-work.md)).

One limit to know about: **this split is only exact for Claude Code.** For ChatGPT/Codex, Naota cannot yet tell background apart from chat, so every turn is counted as "Naota (running itself)" + "Chat". The API side works the same way.

## Converted cost compared with real money

The **Converted cost** card and the **Converted** column in the model table are calculated from a fixed price table (USD per million tokens) that comes with the app, at `server/usage_pricing.json`. Right now it has prices for the `claude-opus`, `claude-sonnet`, `claude-haiku`, `claude-fable`, `gpt-5` and `gpt-4o` families. A model is matched by the longest matching prefix; **a model not in the table is counted at 0** and shows "-".

So the converted figure is always an estimate, and it is always too low if you use a model the table does not list. To make it more accurate, edit that file yourself and restart the server.

**OpenRouter's real balance** is the only real money on this page. The "OpenRouter left" card only appears after you save an OpenRouter key on the **Models** page (Setup group). Naota asks OpenRouter directly how much credit was bought and how much was used, then shows what is left with the line "real money spent $...". Without a key there is no card, and no other provider gives a similar figure.

## Saving suggestions

These are worked out from the figures of the period you are looking at. The thresholds are set in `server/usage_reports.py`:

| Suggestion | Shown when | Level |
|---|---|---|
| **Low cache hit (x%)** | Cache hit is under 50% and the period is big enough (200,000 input tokens or more) | ⚠️ |
| **Background activity takes x% of tokens** | "Background (loops/schedules)" reaches 25% of all tokens | ⚠️ |
| **Opus takes x% of tokens** | `claude-opus` models reach 50% of all tokens | 💡 |
| **A session has ballooned (x input tokens)** | A single session loaded 1 million input tokens or more | ⚠️ |
| **Tokens/day up x% against the previous period** | Tokens per day in this period are 1.5 times the previous period or more | ⚠️ |

Each card suggests a concrete action. The low-cache card suggests `/compact` or splitting the session, and the Opus card suggests a lighter model for easy work. The 200,000-token threshold for the cache warning keeps the page from complaining after only a few minutes of use.

## The tools you use most are pinned

When a brain has many sources connected, Naota hides most of their tools and only looks one up when needed, so each question stays light. The cost is that a tool you use every day needs an extra "search, then call" round every time.

From this version, Naota counts which tools each brain calls most and **pins** a few of them (up to 4 by default; Naota Core goes up to 8 when needed). A pinned tool is called directly, saving that extra round each time. Background work such as loops gains the most.

- Nothing to set up. The first pins, and each pin added later, are announced in the bell.
- A tool you stop using drops off the list by itself. A brain's list changes no more than once a day.
- Ask Naota "which tools are pinned" to see them. Say "stop pinning tools" to turn it off.
- Permissions stay the same: a pinned tool still follows the permission level of its connection and of the job that is running.

## Big tool results: stored whole, the model reads only what it needs

Data sources often send back much more than a model should read. On a real install, ten shop orders came to 99,000 to 183,000 characters, and ten website posts to 242,000. A model on an API key used to get that cut down to 8,000 characters (start and end kept, the middle thrown away), so it saw the number of orders but not a single complete order. Subscription brains got everything and paid for it in plan allowance.

From this version the hub shapes each result before the model reads it, in the same way for every brain:

- **Errors and small results** are passed on unchanged.
- **Medium results** only lose their indentation, never a field. A slightly bigger one that fits once the column names are written only once is shown whole, as a table.
- **Large results** are stored whole (encrypted, deleted after 24 hours). The model gets an overview: the totals, the field names, a few complete records and a reference.
- **Reading back or calculating** is done with the `naota_query` tool: choose fields, go page by page, or run one read-only SQL query over all records. It can also page through a read tool by itself and calculate, so a full monthly report no longer has to go through the context.

Three things come with this:

- **Scout (`naota_scout`).** The main model can give a read across several sources to the **background model** you picked on the Models page. A scout can only read, and only its findings come back to the chat. If it cannot run, the main model does the reading itself as before.
- **Read-only scripts (`naota_code`).** The model writes a short Python script that strings several read calls together (paging, looking up each order, joining two sources), calculates, and prints only the answer. The raw data never goes through the chat. The script runs in a separate process without keys, files or network, and can only call tools that clearly just read.
- **Recipes for recurring jobs.** After the same job has run on two different days, Naota fetches the data itself before the model starts. It only does this when every way of reading the dates gives the same result that day; otherwise the job runs as before. Only calls that clearly just read are repeated, and a job whose period is not written as `YYYY-MM-DD` (a month `2026-11`, a week number, `01/11/2026`) never becomes a recipe. If the model still has to call a source again after the data was fetched for it, the recipe is dropped after two such runs. Each recipe is a file in `<brain>/Naota/recipes/`; delete the file to make Naota forget it.

Within a long turn, two more savings cost the model nothing:

- **Repeated results.** When the model calls the same tool with the same arguments and gets the same result (reading a file again, listing the same data again), it receives a one-line reference to the copy it already has instead of the whole text again. The tool still runs every time, so changed data reaches the model in full. When a turn gets long enough that Naota trims old results, the full text goes back into the newest reference. Claude Code and Codex keep a conversation Naota cannot see, so for them this happens at the hub, for Naota's own tools and connections: a call right after a reference gets the full text, and when they compact their conversation Naota forgets that turn's record. Claude Code deals with re-reading an unchanged file itself.
- **Compact JSON.** A JSON result with indentation, or with Vietnamese letters written as `\u1ec7`, is rewritten compactly with the same content. File reads, terminal output, web pages and skills are left exactly as they are, because the model may need to copy them exactly in order to edit.

A long skill that works like a "menu" (each request needs just one part, as in `naota-builder`: an agent OR a loop OR a plugin) is loaded **in parts**. Naota decides what to load before loading it. It scores each section against the request in any language (Latin script, Cyrillic, Arabic, Hindi, Chinese, Japanese, Korean, Thai...), always includes the rules and process sections, adds any part the chosen one says to create first (a workflow brings the agent template with it), and lists the other sections so the model can fetch one with a single call. When it is unsure, it loads the whole skill as before. A skill that is one continuous procedure is always loaded whole, since a general request needs all of it. Naota learns as it goes: a section the model keeps fetching is loaded from the start next time. It is switched on for about 10% of the owner's chat sessions and follows the **Off** level; see `NAOTA_SKILL_SECTIONS` in [Environment configuration](16-env-configuration.md).

Background jobs (Kanban jobs, loops, reminders that do work) on an **API-key** engine get a **short set of background rules** instead of the whole CLAUDE.md, which makes the fixed part sent with every tool call about 60% smaller. The short set keeps every rule about taking action: do exactly the job within its permission level, never make up numbers, report to whoever gave the job, no empty promises, no jobs nobody asked for, new plugins always off. Subscription engines (Claude Code, ChatGPT, Grok, Antigravity) keep the full rules because they are not charged per token. It is switched on for about 10% of background jobs and follows the **Off** level; see `NAOTA_BG_LEAN_PROMPT` in [Environment configuration](16-env-configuration.md).

The **Tips** section at the bottom includes a line telling you what share of tool results was kept out of the conversation in the last 7 days, counting both savings above. To switch this off, choose the **Off** saving level, or see `NAOTA_TOOL_RESULT_*`, `NAOTA_RESULT_REPEAT_REFS`, `NAOTA_SCOUT` and `NAOTA_RECIPES` in [Environment configuration](16-env-configuration.md).

## Where the figures come from

Naota does not call any provider's API for statistics. It **reads the raw logs on your own machine again** and builds its own index:

| Source | Location | What it provides |
|---|---|---|
| Claude Code logs | `~/.claude/projects/**/*.jsonl` | The Claude column, with cache, sorted into chat/background/subagent |
| Codex logs | `~/.codex/sessions/**/rollout-*.jsonl` | The ChatGPT column, with one file for each session |
| The internal journal | `usage-events.jsonl` in the state folder | The API column, and the backup source for Claude/ChatGPT |
| The conversation store | `conversations.db` in the state folder | Used to tell real chat turns apart from background runs |

All of it is merged into one SQLite database, `usage_index.db`, also in the state folder (which is set by the `NAOTA_STATE_DIR` variable; see [.env configuration](16-env-configuration.md)).

The scan only looks at what changed: a file with the same size and modification time as before is skipped completely. That is why the first scan is slow and later ones are very quick, even with thousands of log files.

The API side has no raw log to read, so its figures only start **from the moment you upgraded to the version with this feature**. Claude and Codex have history back to when you first used them, because their logs were already on the machine.

If the install cannot read the raw logs (usually the Docker build on a VPS, where your `~/.claude` folder is not inside the container), Naota builds the figures from the internal journal instead, so the page still shows numbers instead of the zeros it showed before. On days with both sources, the raw log wins so nothing is counted twice. How to tell: in the "Costliest brains" table, a row called `(events)` comes from the internal journal, and an `(api)` row is a turn through an API provider.

## Buttons and states at a glance

| What you see | What it means or does |
|---|---|
| The 8 period buttons (**So far today** ... **Current year**) | Change the period shown; the highlighted one is selected |
| The **All / Claude Code / ChatGPT / API** group | Shows one provider only, or all |
| **↻ Refresh** | Scans the logs again and redraws; while it works the button says "Counting..." |
| "Working out token figures..." | The first load is still running |
| "Token figures didn't load." | Naota could not reach the server |
| "Nothing recorded yet." | That spot has no figure for the chosen period |
| "nothing from last period to compare" | The previous period was 0, so no percentage change can be shown |
| ▲ red / ▼ green | Up / down compared with the previous period |
| An ⚠️ card with an orange border | A suggestion at warning level |
| A 💡 card with a blue border | A suggestion at hint level |

## Useful habits

- Start with **Current month** to see the trend, then press **So far today** to look at one day. The other way round is alarming, because a single day always looks unusual.
- If you think loops run too often, filter to **Claude Code** and look at the "Background (loops/schedules)" bar under What ran. It is the one number that tells you directly how much Naota spends while you are away from the machine.
- A low cache hit together with a high token total means the problem is how long sessions get, not how many turns you chat. Splitting the session is the cheapest fix.
- The "Costliest brains" table quickly shows which brain costs the most when you use several.
- Only press **↻ Refresh** right after something big, when you want to see it immediately. Normally, opening the page already scans.

## When something looks wrong

- **Everything shows zero.** Usually the install cannot read the raw logs, most often on Docker/VPS, because your `~/.claude` and `~/.codex` folders are not inside the container. Recent versions fall back to the internal journal so figures still appear, but only from your upgrade on. If it is still zero after upgrading, no chat turn has been recorded since then: chat a few messages and press **↻ Refresh**.
- **The numbers seem much lower than expected.** Check whether a provider filter is on, and which period is selected. Also, the "Typed by you" share can only be counted when you run Claude Code on the **same machine** as Naota.
- **You set a Google Gemini key but the API column does not change.** Gemini turns go into the internal journal, but the index builder only takes OpenRouter, OpenAI and Anthropic into the API column for now, so Gemini does not show in this chart yet.
- **There is no "OpenRouter left" card.** The card only shows when an OpenRouter key is in the model settings and OpenRouter answers. Go to the **Models** page (Setup group) and check the key; see [Models and engines](10-models-and-engines.md).
- **The page shows a simple "Today / Added up so far" table instead of the period filters.** That is the fallback view, used when the new interface file could not load. Reload the page, clearing the browser cache if needed.
- **The converted cost shows "-" for your model.** That model is not in the `server/usage_pricing.json` price table. The table is kept up to date by hand, so add a row for your model and restart the server.
- **You just upgraded Naota but the page looks the same.** This page has a server part, so after an update you need to **restart the server** before reloading the page.

## See also

- [Models and engines](10-models-and-engines.md) - changing models, adding an OpenRouter key, where each engine records its figures.
- [Recurring jobs and reminders](08-recurring-jobs.md) - where to slow loops down when the "Background (loops/schedules)" bar grows.
- [Work / Kanban](21-kanban-work.md) - background work also counts towards "Naota (running itself)".
- [.env configuration](16-env-configuration.md) - the `NAOTA_STATE_DIR` variable decides where the token index is kept.
- [Troubleshooting and FAQ](17-troubleshooting.md) - errors in the dashboard in general.
