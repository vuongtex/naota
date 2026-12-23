# Recurring jobs and reminders

*[Tiếng Việt](../08-viec-dinh-ky.md) · **English***

Recurring jobs are the work Naota does while you are away from the computer: jobs that come back on a cycle (Naota calls them **loops**) and reminders set for a particular time. A loop wakes up when its cycle comes round, carries out the one task you described, checks its own work, writes a line in the log and sends you the result on Telegram.

The list brings together the jobs of **every brain**, not only the brain picked in the sidebar.

## Two kinds of job

The same list holds both kinds:

| Kind | How it behaves | Where it is kept |
|---|---|---|
| 🔁 **Loop** | Wakes up every N minutes, does one job, then stops. Keeps going until you switch it off. | An `.md` file in the brain's `Naota/loops/` |
| ⏰ **Reminder** | One moment ("in 30 minutes", "8:30"), or a cron schedule that repeats at a fixed time ("7am every day"). | The brain's `Naota/reminders.json` |

What separates them: a loop measures the **gap** between runs, a reminder looks at the **clock**. "Check orders every 2 hours" is a loop; "send the revenue report at 7am every day" is a reminder with cron.

You can have **many loops at once**, each in its own file. They still take turns: across the whole system, only one run happens at any moment. Naota's scheduler looks every 30 seconds and each time picks **one** loop, the one most overdue. That is why the real start time can be a few dozen seconds off the cycle you set, and why several loops that fall due together wait in line instead of running on top of each other.

A loop **can read real data through MCP** (POS, ads, calendar, analytics...) to do its job. Whether it may also write files or take real actions outside depends on the **permission level** you choose; see "The three permission levels" below.

You can change a loop by opening its `.md` file in Obsidian or on the [File manager](05-file-manager.md) page. How it has been running (last run, runs today, run of errors) is kept apart in `Naota/loop-state.json`, which belongs to the server, so editing the job file never clashes with it.

## Where to find it

1. Open the Naota dashboard (`http://localhost:7777` unless you changed it).
2. In the left rail, click **Tasks** near the top.
3. Stay on the **Naota's tasks** tab and pick the **Repeating** view in the list of views.

There is no separate Recurring jobs page any more. It now lives inside **Tasks**, and old links to it open this view.

What the view shows, from top to bottom:

- A line saying **Scheduled jobs run on this machine.**, with a **Stop on this machine** button (or **Switch on again** once it is off). Turning it off only stops scheduled jobs on this machine; any other machine that still has them on keeps running them.
- One row per repeating job of the brain chosen in the sidebar: loops, repeating reminders and page watches.
- If there are none, "Nothing repeats yet."

The search box at the top of the page (**Find a task by name or assistant...**) also narrows this view: only rows whose name contains what you typed stay on screen.

## Making a job

A **loop** is made in chat (see "Setting up a schedule in chat" below): tell Naota what to do and how often, and it writes the loop file. The dashboard form makes **reminders**, one-off or repeating.

1. Press the round **+** button (**Create a task**) at the bottom right of the Tasks page. On the **Naota's tasks** tab the form opens as **Give Naota a task**.
2. **What needs doing?**: write the job in full. It runs when nobody is around, so make it complete on its own: say what to read, what to do and where to put the result. For example:

   > Read today's order count through the POS MCP, and if it is low, draft one promotional caption into 05 - Projects.

3. **Who's on it?**: keep **Naota**. Choosing **Myself** turns it into one of your own tasks instead.
4. **How Naota does it**: **Do it, then tell me** (Naota starts the engine at that time, does the job and sends the result) or **Just remind** (Naota only sends you the text at that time; no model is called and no tokens are used).
5. **When**: press it and pick the day and the time. Left empty, the job is queued for **When Naota is free** instead of being scheduled.
6. **Repeat**: press it to open the repeat picker: **Repeat every** [number] [minutes, hours, days, weeks, months or years]. For weeks you can tick the days. **Don't repeat** makes it one-off again; **Done** closes the picker. Without a repeat the reminder runs once.
7. For **Do it, then tell me** you also choose the **Access level** (**Suggest only**, **Drafts only** or **Can do everything**, see below) and three boxes: **Phone me when it is due**, **Say it out loud (with a voice message)** and **Compare with the previous run and report only changes**. **Just remind** keeps the call and voice boxes.
8. Press **Hand it off**. "Given to Naota." appears and the row shows up in **Repeating** (or in the one-off lists if it does not repeat).

If no reporting channel is connected, Naota stops and asks **Create anyway?** first; see "No Telegram, no schedule" below.

### Editing a loop

Open a loop row's **...** menu (**Other actions**) and press **Change**. The **Change loop** form has four fields:

- **Loop name**: the short name on the row.
- **What Naota does each round**: the task. This is the body of the `.md` file.
- **Access level**: **Suggest only**, **Drafts only** or **Can do everything**. A line under the buttons explains the level you picked.
- **Repeat every (minutes, 5 or more)**: the gap between two runs. Anything below 5 is raised to 5.

Press **Save it**. A **loop made in chat always starts switched off**: read its task once, then flip its switch on the row. Until then it never runs.

## The three permission levels (loop modes)

| Button on the form | Label in the details | What Naota is allowed to do |
|---|---|---|
| **Can do everything** | Can do everything | Everything: every tool and every MCP, with **real outside actions** and no asking (create orders, run ads, publish posts, send messages). **This is the default.** |
| **Drafts only** | Drafts only | Reads MCP and **may write files** in the brain (making or changing draft notes). The hub blocks outside actions. A self-check runs after every run. |
| **Suggest only** | Suggest only | Only reading tools, real data through MCP included. **No files are written.** Each run ends with 2 or 3 concrete suggested actions. |

By default Naota acts by itself: background jobs can spend money, create orders, publish or message customers without asking. The two lighter levels are there for any loop you want to keep to reading or to drafts. A full-power loop runs on its schedule with nobody approving each step, so give its task clear limits.

## Times you can give in chat

The dashboard form uses a date picker and a repeat picker. In chat, the `naota_schedule` tool also understands times written as text, in four shapes:

| What you type | How Naota reads it |
|---|---|
| `in 30 minutes`, `in 2 hours`, `1.5 hours`, `3 days` | A countdown from now, in minutes, hours or days. |
| `8h30`, `8:30`, `8h` | A time of day. If that time has already passed today, it means **tomorrow**. |
| `2026-07-20 09:00` | An exact date and time. |
| `0 7 * * *` | A cron expression with 5 fields (minute, hour, day, month, weekday). This one **repeats**: it runs at that time and then works out the next one. `0 7 * * *` means 7am every day. `@daily`, `@hourly`, `@weekly` and `@monthly` also work. |

Every time is Vietnam time (UTC+7). The first three are **one-off** (after running, they leave the waiting list); cron keeps going until you cancel it. A one-off cannot be set more than about a year ahead.

## The Repeating list

Each row is one repeating job of the brain chosen in the sidebar. To see another brain's jobs, switch brain in the sidebar.

### What a row shows

- On the left, a **▶** button (**Run it now**). While the job is running it turns into a **■** button (**Halt**). The ▶ button is greyed out while the job is switched off.
- The job's name, then how often it repeats (for example "Daily", "Once every 2 hours", "Once every 30 min"), then **Next run: ...** with the next run, **In progress** while it runs, or **Paused** when it is switched off. A switched-off row is greyed.
- A switch on the right: **Hold** turns the job off, **Continue** turns it back on. "On hold." or "Running again." confirms it, with a way to undo.
- A **...** button (**Other actions**) with the rest of the actions.

Click the name to open the job's details: how often it repeats, the assistant, **How Naota does it**, the **Access level**, the **Type** (**Loop job**, **Reminder note** or **Watch a page**) and an **Active** switch.

### The Other actions menu

What the menu offers depends on the kind of job:

- **Change**: for a loop, the **Change loop** form above; for a reminder, the same form you made it with. A repeating reminder keeps its schedule: the **Repeat** picker is locked while you edit it, so you change the text, the way it runs and the options.
- **Skip the next one** (repeating reminders only): the next run is skipped and the one after it happens as normal. "The next run is skipped." confirms it.
- **Hold** / **Continue**: the same as the switch on the row.
- **Move to a different brain** (only when you have more than one brain): moves the job with its file and its settings. If that brain already has a job with the same name, Naota refuses instead of overwriting it.
- **Remove**: removes the job. For a loop that is its `Naota/loops/<slug>.md` file. "Removed." appears with a short chance to undo.

### Failed runs and History

Two more views on **Naota's tasks** belong with recurring work:

- **Failed runs** lists what is **Stopped or close to failing** and the **Failures over the past 7 days**. **Sorted** closes an item. A line "Naota retries it on its own." marks an error Naota will try again by itself. "No errors right now." means all is well.
- **History** lists recent runs, newest first, each with a tick or a warning sign, its name and its time. Click a run to read what it did. The search box narrows this list too.

## No Telegram, no schedule

A reminder or a "do it, then tell me" job is only useful if it can **tell somebody** when the time comes, and for now the only reporting channel is Telegram. If the Telegram bot is off, has no token, or has no allowed Chat ID, Naota **will not create** the job; it says what is missing and links to the [My channels](11-telegram.md) page so you can connect it.

This used to cause the most confusion: Naota would set up a "report my email and calendar every morning" job, the job would run on time, and the result reached no one, with nothing to say Telegram was missing.

If you want it anyway (because you plan to connect Telegram later), answer yes to **Create anyway?**. The job runs on time and its result is stored in Naota; it is just not sent anywhere.

When there is no reporting channel at all, the Tasks page shows a **Nowhere to send results yet** strip with a **Go to My channels** button, because jobs made earlier still run on time and their results still reach no one.

The same rule applies when you schedule something in chat: Naota must first check whether the data sources are connected and whether there is somewhere to report to. If something is missing, it says so and asks, rather than creating a job just to have created one.

## Run it now and stopping a run

**▶ Run it now** on a row does one run straight away, without waiting for the time. "Running now." confirms it. It runs what is saved in the file, not a form you still have open. Running a loop by hand also lifts an automatic pause, because you did it on purpose.

While a job runs, its button turns into **■ Halt**. Pressing it stops **that run only**: "Stopped. The repeat schedule is kept." The job is **not** switched off, so it runs again at its next time. To stop it for good, turn its switch off (**Hold**).

To stop every scheduled job on one machine, use **Stop on this machine** at the top of the **Repeating** view.

While a run is going on, the page refreshes every few seconds so you can watch the status change.

## The self-check

In **Drafts only** and **Can do everything**, once the work is done Naota runs a separate check: a reviewer starts by assuming the result is WRONG, then reads the files involved again to compare. This check **only ever reads**, even for full-power jobs.

There is no check if the run failed, or if the result says there was nothing new to do.

What is checked depends on the kind of job:

- Ordinary jobs: does the result fit the goal, does it make sense and can it be done, did it invent anything or damage a file.
- Jobs that touch business data: are the suggestions based on real numbers, are they doable and specific enough, were any figures made up.
- Jobs that build up the Wiki: do they follow the Wiki rules, is anything invented or missing a source, were any links broken.
- Jobs on the `code` tool profile (only set in the `.md` file): `python -m py_compile` or `node --check` must be run on every changed file and all must pass, and the change must be small (under about 80 lines).

In **Suggest only** and **Drafts only** there is one more strict rule: any sign of a money, order, ad, publishing or messaging action through MCP is an **instant fail**. In **Can do everything** (the default), real actions are allowed, so the rule becomes: fail only if it did the wrong thing, went beyond the task, caused clear harm, or touched something you did not mean it to.

The result shows as **✓ Pass** or **✗ Fail** with a short reason in the log.

## Paused after 3 failures

If a loop fails **3 times in a row** (engine errors, or a ✗ Fail check), Naota locks it and notes why, for example "Auto-paused 20/07 14:35: 3 consecutive failures or failed verifications". The job stops running until you step in.

The reason is stored in the run state, and your `.md` file is **not** changed. To start it again, turn its switch back on or press **▶ Run it now** on its row; either one removes the lock and resets the count of failures. Read the log first to see what went wrong.

## Reports on Telegram

By default, **every finished run sends its result to Telegram**, to the person who asked for the job. The message begins `✅ Loop '<job name>' just ran...` (or `⚠` if it failed), followed by the summary and the check line.

Who gets it:

- A job made in chat carries the chat_id of whoever was speaking, so the report goes back to that person.
- A job made on the dashboard does not know who you are, so it reports to the **Naota Core** chat of the brain, to the bell, and to your Telegram when it is connected.

If one job is too chatty, open `Naota/loops/<slug>.md` and put `notify: false` in its frontmatter.

Reminders also go through Telegram. A reminder made on the dashboard has no particular recipient, so it goes to **every ID** on the allowed list; a reminder set in chat goes to the person who set it.

Both need the bot to be switched on; see [The Telegram channel](11-telegram.md). Without it, jobs still run and still write their log; they just send no message.

## Recent log

The **History** view on **Naota's tasks** shows the latest runs. Each one opens to show what it did, including the **Verification** line when there is one.

The log is also kept as real files in the brain: `Naota/loop-log/YYYY-MM-DD.md`, one per day. Each entry begins with a heading such as `## [2026-07-20 14:35] doc-source · loop (custom/auto) - scheduled`: `scheduled` means it ran on its schedule, `manual` means you pressed **▶ Run it now**. Open these files in the [File manager](05-file-manager.md) to go further back than the view shows.

## Setting up a schedule in chat

You do not need this list at all. Tell Naota in [Chat](02-chat-and-voice.md) or on Telegram, for example:

- "Every 2 hours, look for new orders and send me a summary."
- "At 7am each day, remind me to look at yesterday's revenue."
- "In 30 minutes, remind me to call the customer back."
- "Is any job running right now?"
- "Stop the order scanning job."

Naota uses the `naota_schedule` tool (a plugin that comes with Naota) to put the job in the right place: anything on an interval becomes a file in `Naota/loops/`; fixed repeating times and one-offs go to the reminder store. The tool gives it a proper slug and **refuses duplicate names**: if a job with that name already exists, it says so and tells you to change the old one instead of making a copy.

Two safety rules on this path that no setting can change:

- A loop made in chat is **always** `enabled: false`, and starts as `mode: full` (say "read only" or "drafts only" if you want it lighter). It only runs for real after you open **Repeating** and turn its switch on.
- If the cycle is not clear (you said "every morning" without a time), the tool returns an error and asks you; it never guesses.

## Webhooks: let other systems start work in Naota

Reminders follow the clock. A webhook follows an **event**: a customer has just filled in the form on a landing page, has just paid, or another app has new data, and Naota starts at once instead of waiting for the next scheduled time.

**To make a webhook:** webhooks have their own page. In the left rail, open the **Advanced** group, click **Integrations**, then **+ New webhook**. Give it a name, choose a brain, then choose what it runs:

- **Run a workflow**: one of the brain's workflows. The event data becomes the workflow's input.
- **A job you write**: say what to do, for example "Call the customer back within 5 minutes and log them in the CRM".
- **Call a tool directly**: choose one tool Naota can call (Naota's own, a connection's, or an enabled plugin's) and write its arguments as JSON. `{{payload}}` is the whole event, `{{payload.a.b}}` a single field; Naota puts each value in its place, so text inside the event cannot break the JSON. No AI is used, so it finishes in a second or two, costs no tokens and does not count towards the AI runs per hour. It suits events that always look the same, such as an Uptime Kuma DOWN/UP alert sent to a Zalo group. Press **Test with sample data** to see the arguments filled in from the last event (or from data you paste), then **Do it for real** to test sending.

Choose the permission level as you would for a reminder (View only, Can write files, Can do everything), then **Save**.

**The secret is shown only once**, straight after you save, together with a `curl` command to test it. The other system sends it in the `Authorization: Bearer <token>` header or the `X-Naota-Token` header. A token at the end of the link (`?token=`) only works for webhooks made in older versions; new ones refuse it. Naota only keeps a hash, so if you lose it, press **Replace token**; the old one stops working immediately.

**Where results go:** as with a reminder, to the brain's Naota Core chat, the inbox (bell) and your Telegram. A result that begins or ends with `[SILENT]` is not reported.

**Safety rules:**

- A wrong token, a webhook that is switched off and one that does not exist all get the same refusal, so nobody can feel their way in.
- The event data reaches the brain as **data**, never as instructions. At most 256 KB per call by default; a bigger one gets code 413.
- Naota stores the event, answers with code 202 at once, and does the work after that. Each webhook runs one job at a time and the rest queue up. When far too many pile up the sender gets code 429 and should try again later.
- By default a webhook uses at most 30 AI runs an hour. Work beyond that waits for its turn and is not lost.
- When the sender tries again after a network hiccup (sending an `Idempotency-Key` header; webhooks made in older versions also take `X-Request-Id`), Naota accepts it without running it twice.

**The link has to be reachable from the Internet.** On a VPS with a domain it works as it is. On a home computer you need a tunnel (Cloudflare Tunnel, Tailscale Funnel) pointing to Naota.

## Background health: Naota Core deals with incidents

When a background run breaks (a Kanban job, a loop that paused itself, a Do it, then tell me reminder, a webhook), the brain's **Naota Core** is told first and picks one of three things:

- **Try it again once** for a passing problem (a network hiccup, a timeout, a busy machine). Only for Kanban jobs and reminders; loops and webhooks are not run again by themselves.
- **Tell you**, in one or two sentences, when only you can fix it: a sign-in, an API key, a permission, a plan out of quota, a connection not set up, a job switched off.
- **Say nothing** when it has already sorted itself out.

The background model decides using text only (no tools), but Naota keeps firm rules: a sign-in or key error is never retried, each incident is retried at most once, and a retry that fails again sends exactly one message. If no model is ready, Naota sorts the error by its text.

The **Failed runs** view lists what is stopped or about to fail (press **Sorted** to close one) and the errors of the last 7 days. To stop sending incidents to Naota Core, set `incidents.enabled` to `false` in the settings.

**When Naota will not open at all:** run `python tools/sentinel.py` on the server. It only reads data, calls no model, and prints the failures grouped by cause; add `--json` for a copy a machine can read, and `--out <folder>` to save a report (the folder must be outside Naota's data folder).

## Reminders that remember the last result

A **Do it, then tell me** reminder has a **Compare with the previous run and report only changes** box. When it is ticked, each run is given the previous report (up to 2,000 characters), so it only reports what is new or different. Useful for keeping an eye on a competitor's prices, a figure, or an inbox.

A cron schedule always knows its next run, shown as **Next run: ...** on its row. A run missed because the machine was off still happens once when the machine is back, and Naota is told that it is late so it works from the time it is now.

## Extra fields (only in the .md file)

The dashboard form is kept short on purpose. For the fields below you open `Naota/loops/<slug>.md` and change the frontmatter (in the [File manager](05-file-manager.md) or Obsidian). As soon as you save, the dashboard reads it again; no restart is needed.

| Field | What it does |
|---|---|
| `quiet_hours` | Hours with no runs, written like `23-07` (nothing from 23:00 to 07:00, Vietnam time). Whole hours only. |
| `max_runs_per_day` | The most runs per day. `0` means no limit. |
| `workspace` | `vault` (the default, runs in the brain) or the full path of a folder. If the folder does not exist, the run fails at once. |
| `tools_profile` | `vault-safe` (the default) or `code`. `code` allows Bash, WebFetch and WebSearch and works inside `workspace`, but **switches off every MCP**. It is meant for a loop that changes source code in a folder you choose, and it really does change files there, so think before using it. |
| `ambient_mcp` | Off unless you set it. `true` lets the loop see connectors installed on the machine (Gmail, Drive, calendar via claude.ai). Even then, Bash, WebFetch and WebSearch stay blocked. |
| `owner_chat` | The Telegram chat_id that gets the reports. Empty means the first ID on the allowed list. |
| `notify` | `false` stops the report after every run, for this job only. |
| `goal` | The kind of task. The default, and what the dashboard always uses, is `custom`: each run does exactly what the file body says. The older values `business`, `brain` and `product` still work in hand-written files, |

The **file body** (everything after the second `---`) is exactly what **What Naota does each round** shows in the **Change loop** form.

## Buttons and statuses at a glance

| What you see | What it means or does |
|---|---|
| **Tasks → Naota's tasks → Repeating** | Where recurring jobs live |
| **Stop on this machine** / **Switch on again** | Stops or restarts every scheduled job on this machine only |
| Round **+** button (**Create a task**) | Opens the form; on Naota's tab it is **Give Naota a task** |
| **Do it, then tell me** / **Just remind** | Runs the job at that time and reports, or only sends the text |
| **When** / **Repeat** | When it first runs, and how often it comes back |
| **Suggest only** / **Drafts only** / **Can do everything** | The access level. **Can do everything** is the default |
| **Hand it off** / **Save it** / **Never mind** | Creates the job, saves an edit, or closes the form |
| **Find a task by name or assistant...** | Narrows the rows by name |
| **▶** (**Run it now**) | One run straight away; also lifts an automatic pause |
| **■** (**Halt**) | Stops the run going on, without switching the job off |
| Switch (**Hold** / **Continue**) | Turns the job off or on |
| **...** (**Other actions**) | **Change**, **Skip the next one**, **Hold**/**Continue**, **Move to a different brain**, **Remove** |
| **Next run: ...** / **In progress** / **Paused** | When it runs next, that it is running now, or that it is switched off |
| **Failed runs** | What is failing now and the errors of the last 7 days, with **Sorted** |
| **History** | Recent runs, newest first |
| ✓ Pass / ✗ Fail | The result of the self-check |
| **Create anyway?** | Creates the job even though no reporting channel is connected |

## Useful habits

- **Not sure about a new loop? Put it on Suggest only first.** Let it run a few times, read the log to judge its suggestions, then put it back on **Can do everything**.
- **Do not make the cycle too short.** A run every 5 to 10 minutes uses up tokens and real machine power. Most needs are covered by a few hours. Keep an eye on the cost in [Usage: tokens and cost](23-usage-and-cost.md).
- **Run background work on a cheap model.** The [Models and engines](10-models-and-engines.md) page has a "Behind-the-scenes model" card used by loops, Kanban work, reminders and self-learning. A cheap model there saves a lot.
- **Give night-time jobs `quiet_hours`.** With Telegram reports on, a job that runs at 3am will wake you. Add `quiet_hours: 23-07` to the file, or set `notify: false`.
- **One job, one task.** A description with several jobs packed in makes each run do a bit of each. Separate loops, each with its own cycle, also make the log much easier to read.
- **Do not use a model where no thinking is needed.** A **Just remind** reminder uses no tokens at all.

## When something goes wrong

**You made a job and it never runs.** Loops made in chat start **off**. Look at its row: if it says **Paused** and is greyed, turn its switch on.

**▶ Run it now seems to do nothing.** There are three likely reasons. First, another run is going on somewhere (only one runs in the whole system), so your request was quietly skipped; wait a little and press it again. Second, the run takes a while; wait, then look at the **History** view. Third, the engine is not ready; see below.

**A loop paused itself.** It failed 3 times running. Read the reason in the **History** or **Failed runs** view, make the task clearer, then turn its switch back on or press **▶ Run it now** to unlock it.

**The check keeps saying ✗ Fail.** The self-check is not happy with the result (made-up figures, Wiki rules not followed, work beyond the task). Read the reason in the log and open the files involved in the [File manager](05-file-manager.md). Usually the task description is too vague, so each run understands it differently.

**The result says the Claude CLI is not installed.** The brain is not set up on the machine. See [Getting started and first-run setup](01-getting-started.md) and [Troubleshooting and FAQ](17-troubleshooting.md).

**Running on ChatGPT gives `bwrap: Failed to make / slave: Permission denied`.** Codex (ChatGPT) wraps every file read and write in bubblewrap, and bubblewrap cannot start inside a Docker container, so the background job cannot read any file. The Docker image turns that sandbox off (`NAOTA_CODEX_SANDBOX=off`), so **updating to a newer build** fixes it. A direct install with `install.sh` (no Docker) can also hit it, especially on Ubuntu 24.04, where the system blocks user namespaces and bubblewrap cannot run. From this release `install.sh` checks for this and writes `NAOTA_CODEX_SANDBOX=off` into `.env` when needed. On a machine installed before that, add the line `NAOTA_CODEX_SANDBOX=off` to the `.env` file in the Naota folder yourself and restart (`sudo systemctl restart naota`). If you build your own container, put that variable under `environment` in compose. If you want to keep the sandbox, run background work on the Claude brain instead. More in [.env configuration](16-env-configuration.md).

**A loop says there is no business data.** It can only read real figures after you connect a source. Go to [Connections and business data](09-connections-and-business-data.md) to connect a POS, an ads account or a sales channel. Without a source, the run stops and says so in one line.

**You made a job on Telegram and cannot find it on the dashboard.** It went into a different brain. Switch brain in the sidebar and look in **Repeating** again. To put it where it belongs, use **Other actions → Move to a different brain** on its row.

**No Telegram messages come through.** Check that the bot is on and that your Chat ID is on the allowed list; see [The Telegram channel](11-telegram.md). Also check whether the job file has `notify: false`.

**You changed the .md file and the loop disappeared from Repeating.** The frontmatter is broken (a missing `---` pair, or YAML that does not parse), so Naota skips the file. Open it again, compare it with a loop file that works, and fix its shape.

## See also

- [Work (Kanban)](21-kanban-work.md) - the queue of one-off jobs the AI runs, which is different from the loops here.
- [Self-learning](22-self-learning.md) - the background work for memory and the Wiki, with the Curator and Wiki LINT.
- [The Telegram channel](11-telegram.md) - switching on the bot to get run reports and reminders.
- [Connections and business data](09-connections-and-business-data.md) - connecting sources so background work can read real figures.
- [Models and engines](10-models-and-engines.md) - choosing a cheap model for background work.
- [File manager](05-file-manager.md) - opening job files and log files.
- [Chat and voice](02-chat-and-voice.md) - making jobs and reminders by asking in words.
- [Plugins](20-plugins.md) - how `naota_schedule` and the other bundled tools work.
