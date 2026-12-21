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
2. In the left rail, open the **Work** group and click **Tasks**.
3. Switch to the **Recurring** view. The old separate Recurring jobs page now lives here, and old links to it open this view.

The list has the subtitle "Recurring jobs and pending reminders". From top to bottom: a short introduction, the **+ Add job** and **■ Stop the running iteration** buttons, a search box, the job cards grouped by brain, and the **Recent log** block at the end.

The form for creating or editing a job stays hidden until you press **+ Add job**, or **Edit** on a card.

## Step by step

### Step 1: press "+ Add job"

The form opens just below the row of buttons.

### Step 2: choose the kind of job

**Job kind** has two buttons, **🔁 Loop** (already chosen) and **⏰ Reminder**. Press one to switch. The fields underneath change to match.

Note: when you press **Edit** on a card that already exists, these two buttons are greyed out and locked. The form only edits loops; a reminder can only be cancelled or moved to another brain from its card.

### Step 3: give it a name and a task

- **Name**: the short name on the card, for example "Read email every 2 hours". If you leave it empty, Naota says "Enter a name".
- **Task description (each iteration, Naota does exactly this)**: this box **must** be filled in, and it matters more than anything else on the form. Naota does not make up work: each run, it does exactly what you wrote and then stops. If you leave it empty, Naota tells you it needs to know what each run should do.

When you choose **⏰ Reminder**, the box is renamed "Reminder content (Naota will remind you or do exactly this)", and leaving it empty gives "Enter the reminder content".

Be as precise as you can: say what to read, what to do and where to save it. Make the text complete on its own instead of leaning on the chat you are in, because it runs when nobody is around. For example:

> Each iteration, read 1 unprocessed source in 06 - Sources and propose which Wiki page to create.

> Read today's order count through the POS MCP, and if it is low, draft one promotional caption into 05 - Projects.

### Step 4a (loops): choose the mode and the cycle

- **Mode**: three buttons, **Suggest (read-only)**, **Auto (drafts)** and **Full power**. A new job starts on **Full power**. Read "The three permission levels" below if you want something lighter.
- **Cycle (minutes, minimum 5)**: the minutes between two runs. It starts filled in with **120**. The server raises anything below 5 to 5.

A line under the form sums up the modes: Full power (default) does everything itself, outside actions included; Auto writes draft files and reads MCP, with no outside actions; Suggest only reads and suggests.

### Step 4b (reminders): fill in "When" and "Type"

- **When**: the time. All the forms it accepts are in "What the When box understands" below. If you leave it empty you get an error with examples such as "in 30 minutes", "8:30", "0 7 * * *".
- **Type**: two buttons, **⏰ Remind only** (already chosen) and **🤖 Do it and report**.
  - **⏰ Remind only**: at that time Naota sends a Telegram message that begins "⏰ Reminder: " followed by your text. No model is called and no tokens are used.
  - **🤖 Do it and report**: at that time Naota starts the engine to really **carry out** the job, then sends the result to Telegram.
- **What it may do** (only for 🤖 Do it and report): three levels, **Full power** unless you change it.
  - **Read only**: reads real data through MCP and reads files, then reports. It writes nothing and does nothing outside.
  - **Write files**: may also write draft files in the brain. At this level the hub still blocks outside actions.
  - **Full power** (default): every tool you have connected, outside actions included. Only this level can do things like "send the message at that time", "publish at that time" or "book the calendar slot at that time".

  Why Full power is the default: a reminder does **just the one thing you wrote and scheduled**; it is a chat instruction moved to later. If it had fewer rights than you have while chatting, you could say "send this for me at 10am tomorrow" and learn at 10am that it was not allowed to send. The card shows a **full power** label so you can see it at a glance. It runs with nobody beside it, so write the task clearly.

### Step 5: choose the brain

**Brain (where the job is stored)** decides which brain keeps the job; it starts on the brain in your sidebar. While you **edit** a loop that already exists, this box is locked to that loop's brain. To move a job, use **Move to brain…** on its card instead of changing it while editing.

### Step 6: save

Press **💾 Save**. The button says "Saving..." and then goes back to normal. If it worked, the form closes and the list reloads. If not, an orange "⚠ ..." line appears next to the button.

### Step 7: switch the job on

**A loop made on the dashboard always starts OFF.** This is a safety step on purpose: read the task once more, then press **Enable** on its card. Until then it never runs.

Reminders work differently: as soon as they are created they are already waiting in line, with nothing to switch on.

## The three permission levels (loop modes)

| Button on the form | Label on the card | What Naota is allowed to do |
|---|---|---|
| **Full power** | full power | Everything: every tool and every MCP, with **real outside actions** and no asking (create orders, run ads, publish posts, send messages). **This is the default.** |
| **Auto (drafts)** | auto (drafts) | Reads MCP and **may write files** in the brain (making or changing draft notes). The hub blocks outside actions. A self-check runs after every run. |
| **Suggest (read-only)** | suggest | Only reading tools, real data through MCP included. **No files are written.** Each run ends with 2 or 3 concrete suggested actions. |

By default Naota acts by itself: background jobs can spend money, create orders, publish or message customers without asking. The two lighter levels are there for any loop you want to keep to reading or to drafts. A full-power loop runs on its schedule with nobody approving each step, so give its task clear limits.

## What the "When" box understands

It takes four kinds of input; the grey example text shows `in 30 minutes · 8:30 · 0 7 * * * · 2026-07-20 09:00`:

| What you type | How Naota reads it |
|---|---|
| `in 30 minutes`, `in 2 hours`, `1.5 hours`, `3 days` | A countdown from now, in minutes, hours or days. |
| `8h30`, `8:30`, `8h` | A time of day. If that time has already passed today, it means **tomorrow**. |
| `2026-07-20 09:00` | An exact date and time. |
| `0 7 * * *` | A cron expression with 5 fields (minute, hour, day, month, weekday). This one **repeats**: it runs at that time and then works out the next one. `0 7 * * *` means 7am every day. `@daily`, `@hourly`, `@weekly` and `@monthly` also work. |

Every time is Vietnam time (UTC+7). The first three are **one-off** (after running, they leave the waiting list); cron keeps going until you cancel it. A one-off cannot be set more than about a year ahead.

## The list of jobs

### Three tabs: Jobs, Incidents, Log

Three tabs sit just below **+ Add job**. **Jobs** is the list, with the number of jobs next to it. **Incidents** shows the health of background work, with a red number while an incident is still open. **Log** is the recent log. Naota remembers which tab you last had open.

### Choosing a brain

The picker at the top of Jobs shows the jobs of **one brain**, normally the one in your sidebar (marked **viewing**). Each brain shows how many jobs it has, for example `Brain Default (14)`. Choose **All brains** to see all of them; each card then has a small line saying which brain it belongs to. Naota remembers this choice.

Beside it are three filters: **All**, **Repeating job** and **Reminder**.

### Pages

**10 cards** per page, with **← Previous** and **Next →** and a line such as "Page 1/2 · 14 items". Changing the brain, the filter or the search takes you back to page one.

A brain with no jobs shows "No jobs in this brain yet. Click **+ Add job**, or tell Naota in chat."

### Searching

The **🔍 Find a job by name...** box narrows the cards as you type and **does not care about Vietnamese accents**: "kho" still finds "khô", and "email" still finds "Email". It looks in the chosen brain (or in all of them). If nothing matches you see "No job matches."

### What a loop card shows

The card starts with `🔁 <job name>`, with its slug (the file name) in grey beside it, and a status at the top right:

| Status | What it means |
|---|---|
| ⏳ running | A run of this job is going on right now |
| ⚠ auto-paused | It failed 3 times in a row and Naota locked it; see "Paused after 3 failures" |
| ● on | Switched on and running on its cycle |
| ○ off | Switched off and not running (the card is greyed) |

The second line shows the mode and cycle, for example `auto (safe) · every 120 minutes`, plus extra details when they apply: the old task type (when it is not "Custom"), `quiet 23-07`, `max 3/day (1 used)`, `⚙ code · <folder>`.

The third line is a short history: `last HH:MM` (or `never run`), the latest check (` · ok` when all is well, or `· ✓ Pass: ...` / `· ✗ Fail: ...`), and `· next ~HH:MM` when it is switched on. A paused job adds a `⚠` line with the reason and the time.

### What a reminder card shows

Reminder cards are smaller: the name (or the text when there is no name), then a second line with the time and type. The type is `remind` (remind only), `do + report`, or `script`. `do + report` also shows its permission label (`read only`, `may write files` or `full power`).

The time always tells you **when it will run**, so you never have to decode cron:

- A one-off: `once, next tomorrow 08:30 (in 14 hours)`.
- A cron schedule: the schedule in words, then the next run, for example `7:00 every day · next tomorrow 07:00 (in 14 hours)`. The expression itself, `0 7 * * *`, is still printed beside it for anyone who wants to check.
- Repeating by interval: `repeats every 60 minutes · next today 15:20 (in 12 minutes)`.

A time today reads `today HH:MM`, tomorrow reads `tomorrow HH:MM`, later dates read `HH:MM DD/MM`.

If the last run went wrong (for example, the message could not be sent), the card adds a `⚠ previous run failed: ...` line, so you can deal with it instead of it failing quietly for ever.

### Buttons on a card

Each button works on the card's own brain, not the brain chosen in the sidebar.

On a loop card:

- **Enable** / **Disable**: switches it on or off. Enabling also lifts an automatic pause.
- **▶ Run now**: does one run straight away, without waiting for the cycle. The button says "Running..." and the list reloads after about 2.5 seconds. Note: it does **not** save a form you have open; it runs what is saved in the file. Running now also lifts an automatic pause, because you did it on purpose.
- **Edit**: opens the form again with this job filled in.
- **Delete**: asks you to confirm, then removes `Naota/loops/<slug>.md` completely.
- **Move to brain…**: a picker that moves the job to another brain together with its file and run state. If that brain already has a job with the same name, Naota refuses and shows the error instead of overwriting it. A job that is running cannot be moved; try again later.

On a reminder card:

- **Edit**: opens the form with this reminder filled in. You can change the name, text, type and time. For a cron schedule, the "When" box already holds the old expression, and saving works out the next run at once. For a one-off, the box is empty and shows the current time as grey example text: **leaving it empty keeps the time it has**, so only type in it when you want a new time.
- **Cancel**: stops it from running but keeps it in the history.
- **Delete**: removes it completely; this cannot be undone.
- **Move to brain…**: moves it to another brain, keeping its id and all its settings.

## No Telegram, no schedule

A reminder or a "do it and report" job is only useful if it can **tell somebody** when the time comes, and for now the only reporting channel is Telegram. If the Telegram bot is off, has no token, or has no allowed Chat ID, Naota **will not create** the job; it says what is missing and links to the [Admin channels](11-telegram.md) page so you can connect it.

This used to cause the most confusion: Naota would set up a "report my email and calendar every morning" job, the job would run on time, and the result reached no one, with nothing to say Telegram was missing.

If you want it anyway (because you plan to connect Telegram later), press **Create anyway** beside the warning. The job runs on time and its result is stored in Naota; it is just not sent anywhere.

When the list sees that there is no reporting channel at all, it shows a warning strip at the top, because jobs made earlier are still running and still not reaching you.

The same rule applies when you schedule something in chat: Naota must first check whether the data sources are connected and whether there is somewhere to report to. If something is missing, it says so and asks, rather than creating a job just to have created one.

## Run now and stopping a run

**■ Stop the running iteration** at the top cuts off whatever run is **going on anywhere in the system**, whichever job it belongs to. As only one runs at a time, you do not need to pick a job. It only stops that run and **does not switch the job off**: at the next cycle it runs again. To stop it for good, press **Disable** on its card.

This button does not affect a "🤖 Do it and report" reminder that is running.

While a run is going on, the list refreshes every 5 seconds so you can watch the status change.

## The self-check

In **Auto (drafts)** and **Full power**, once the work is done Naota runs a separate check: a reviewer starts by assuming the result is WRONG, then reads the files involved again to compare. This check **only ever reads**, even for full-power jobs.

There is no check if the run failed, or if the result says there was nothing new to do.

What is checked depends on the kind of job:

- Ordinary jobs: does the result fit the goal, does it make sense and can it be done, did it invent anything or damage a file.
- Jobs that touch business data: are the suggestions based on real numbers, are they doable and specific enough, were any figures made up.
- Jobs that build up the Wiki: do they follow the Wiki rules, is anything invented or missing a source, were any links broken.
- Jobs on the `code` tool profile (only set in the `.md` file): `python -m py_compile` or `node --check` must be run on every changed file and all must pass, and the change must be small (under about 80 lines).

In **Suggest** and **Auto (drafts)** there is one more strict rule: any sign of a money, order, ad, publishing or messaging action through MCP is an **instant fail**. In **Full power** (the default), real actions are allowed, so the rule becomes: fail only if it did the wrong thing, went beyond the task, caused clear harm, or touched something you did not mean it to.

The result shows as **✓ Pass** or **✗ Fail** with a short reason, both on the card and in the log.

## Paused after 3 failures

If a loop fails **3 times in a row** (engine errors, or a ✗ Fail check), Naota locks it and notes why, for example "Auto-paused 20/07 14:35: 3 consecutive failures or failed verifications". The card changes to **⚠ auto-paused** and the job stops running until you step in.

The reason is stored in the run state, and your `.md` file is **not** changed. To start it again, press **Enable** or **▶ Run now** on the card; either one removes the lock and resets the count of failures. Read the log first to see what went wrong.

## Reports on Telegram

By default, **every finished run sends its result to Telegram**, to the person who asked for the job. The message begins `✅ Loop '<job name>' just ran...` (or `⚠` if it failed), followed by the summary and the check line.

Who gets it:

- A job made in chat carries the chat_id of whoever was speaking, so the report goes back to that person.
- A job made on the dashboard does not know who you are, so it reports to the **first Telegram ID** on the allowed list.

If one job is too chatty, open `Naota/loops/<slug>.md` and put `notify: false` in its frontmatter.

Reminders also go through Telegram. A reminder made on the dashboard has no particular recipient, so it goes to **every ID** on the allowed list; a reminder set in chat goes to the person who set it.

Both need the bot to be switched on; see [The Telegram channel](11-telegram.md). Without it, jobs still run and still write their log; they just send no message.

## Recent log

It is on the **Log** tab. A picker next to the title lets you filter:

- **Log for the brain you are viewing**: every loop in the brain chosen in the sidebar.
- Or a single job, shown as `<job name> · <brain name>`.

Naota loads the latest 200 entries and shows them **10 per page**, with **← Previous** and **Next →** and a count such as "Page 1/5 · 47 entries". When there is nothing yet it says "No log entries."

Each entry begins with a heading such as `## [2026-07-20 14:35] doc-source · loop (custom/auto) - scheduled`. `scheduled` means it ran on its schedule, `manual` means you pressed **▶ Run now**. Underneath come a summary of what it did, a **Verification** line when there is one, and a warning line if this run is what paused the job.

The log is also kept as real files in the brain: `Naota/loop-log/YYYY-MM-DD.md`, one per day. Open them in the [File manager](05-file-manager.md) to go back further than 200 entries.

## Setting up a schedule in chat

You do not need this list at all. Tell Naota in [Chat](02-chat-and-voice.md) or on Telegram, for example:

- "Create a job that scans new orders every 2 hours and summarises them."
- "Remind me every day at 7am to check yesterday's revenue."
- "Remind me in 30 minutes to call the customer."
- "Is anything still running?"
- "Cancel the order scanning job."

Naota uses the `naota_schedule` tool (a plugin that comes with Naota) to put the job in the right place: anything on an interval becomes a file in `Naota/loops/`; fixed repeating times and one-offs go to the reminder store. The tool gives it a proper slug and **refuses duplicate names**: if a job with that name already exists, it says so and tells you to change the old one instead of making a copy.

Two safety rules on this path that no setting can change:

- A loop made in chat is **always** `enabled: false`, and starts as `mode: full` (say "read only" or "drafts only" if you want it lighter). It only runs for real after you open the list and press **Enable**.
- If the cycle is not clear (you said "every morning" without a time), the tool returns an error and asks you; it never guesses.

## Webhooks: let other systems start work in Naota

Reminders follow the clock. A webhook follows an **event**: a customer has just filled in the form on a landing page, has just paid, or another app has new data, and Naota starts at once instead of waiting for the next scheduled time.

**To make a webhook:** webhooks have their own page. In the left rail, open the **Advanced** group, click **Integrations**, then **+ Add webhook**. Give it a name, choose a brain, then choose what it runs:

- **A workflow**: one of the brain's workflows. The event data becomes the workflow's input.
- **A written job**: say what to do, for example "Call the customer back within 5 minutes and log them in the CRM".
- **Run a tool directly**: choose one tool Naota can call (Naota's own, a connection's, or an enabled plugin's) and write its arguments as JSON. `{{payload}}` is the whole event, `{{payload.a.b}}` a single field; Naota puts each value in its place, so text inside the event cannot break the JSON. No AI is used, so it finishes in a second or two, costs no tokens and does not count towards the AI runs per hour. It suits events that always look the same, such as an Uptime Kuma DOWN/UP alert sent to a Zalo group. Press **Try with sample data** to see the arguments filled in from the last event (or from data you paste), then **Run it for real** to test sending.

Choose the permission level as you would for a reminder (Read only, Can write files, Full access), then **Save**.

**The secret is shown only once**, straight after you save, together with a `curl` command to test it. The other system sends it in the `Authorization: Bearer <token>` header (or the `X-Naota-Token` header, or `?token=` at the end of the link if it cannot set headers). Naota only keeps a hash, so if you lose it, press **New token**; the old one stops working immediately.

**Where results go:** as with a reminder, to the brain's Naota Core chat, the inbox (bell) and your Telegram. A result that begins or ends with `[SILENT]` is not reported.

**Safety rules:**

- A wrong token, a webhook that is switched off and one that does not exist all get the same refusal, so nobody can feel their way in.
- The event data reaches the brain as **data**, never as instructions. At most 32 KB per call.
- Each webhook runs one job at a time, keeps at most 5 waiting, and runs at most 30 times an hour.
- When the sender tries again after a network hiccup (sending an `Idempotency-Key` or `X-Request-Id` header), Naota accepts it without running it twice.

**The link has to be reachable from the Internet.** On a VPS with a domain it works as it is. On a home computer you need a tunnel (Cloudflare Tunnel, Tailscale Funnel) pointing to Naota.

## Background health: Naota Core deals with incidents

When a background run breaks (a Kanban job, a loop that paused itself, a Do it and report reminder, a webhook), the brain's **Naota Core** is told first and picks one of three things:

- **Try it again once** for a passing problem (a network hiccup, a timeout, a busy machine). Only for Kanban jobs and reminders; loops and webhooks are not run again by themselves.
- **Tell you**, in one or two sentences, when only you can fix it: a sign-in, an API key, a permission, a plan out of quota, a connection not set up, a job switched off.
- **Say nothing** when it has already sorted itself out.

The background model decides using text only (no tools), but Naota keeps firm rules: a sign-in or key error is never retried, each incident is retried at most once, and a retry that fails again sends exactly one message. If no model is ready, Naota sorts the error by its text.

The **Incidents** tab lists open incidents (press **Done** to close one) and the failures of the last 24 hours grouped by cause. To stop sending incidents to Naota Core, set `incidents.enabled` to `false` in the settings.

**When Naota will not open at all:** run `python tools/sentinel.py` on the server. It only reads data, calls no model, and prints the failures grouped by cause; add `--json` for a copy a machine can read, and `--out <folder>` to save a report (the folder must be outside Naota's data folder).

## Reminders that remember the last result

A **Do it and report** reminder has a **Remember the last result** box. When it is ticked, each run is given the previous report (up to 2,000 characters), so it only reports what is new or different. Useful for keeping an eye on a competitor's prices, a figure, or an inbox.

A cron schedule also lists its **next three runs** on the card. A run missed because the machine was off still happens once when the machine is back, and Naota is told that it is late so it works from the time it is now.

## Extra fields (only in the .md file)

The dashboard form is kept short on purpose. For the fields below you open `Naota/loops/<slug>.md` and change the frontmatter (in the [File manager](05-file-manager.md) or Obsidian). As soon as you save, the dashboard reads it again; no restart is needed.

| Field | What it does |
|---|---|
| `quiet_hours` | Hours with no runs, written like `23-07` (nothing from 23:00 to 07:00, Vietnam time). Whole hours only. |
| `max_runs_per_day` | The most runs per day. `0` means no limit. The card shows `max N/day (M used)`. |
| `workspace` | `vault` (the default, runs in the brain) or the full path of a folder. If the folder does not exist, the run fails at once. |
| `tools_profile` | `vault-safe` (the default) or `code`. `code` allows Bash, WebFetch and WebSearch and works inside `workspace`, but **switches off every MCP**. It is meant for a loop that changes source code in a folder you choose, and it really does change files there, so think before using it. |
| `ambient_mcp` | Off unless you set it. `true` lets the loop see connectors installed on the machine (Gmail, Drive, calendar via claude.ai). Even then, Bash, WebFetch and WebSearch stay blocked. |
| `owner_chat` | The Telegram chat_id that gets the reports. Empty means the first ID on the allowed list. |
| `notify` | `false` stops the report after every run, for this job only. |
| `goal` | The kind of task. The default, and what the dashboard always uses, is `custom`: each run does exactly what the file body says. The older values `business`, `brain` and `product` still work in hand-written files, and anything other than `custom` adds a small label to the card. |

The **file body** (everything after the second `---`) is exactly the "Task description" you type in the form.

## Buttons and statuses at a glance

| What you see | What it means or does |
|---|---|
| **+ Add job** | Opens the form for a new job |
| **■ Stop the running iteration** | Stops the run going on anywhere in the system, without switching the job off |
| **🔁 Loop** / **⏰ Reminder** | Chooses the kind of job (locked while editing) |
| **Full power** | Real outside actions. The default |
| **Auto (drafts)** | Writes draft files in the brain; the hub blocks outside actions |
| **Suggest (read-only)** | Reads only, writes no files |
| **⏰ Remind only** | Sends "⏰ Reminder: ..." at the time you set |
| **🤖 Do it and report** | Starts the engine at the time you set and reports the result |
| **What it may do** | The permission level for Do it and report: Read only / Write files / Full power (default) |
| **💾 Save** / **Cancel** | Saves, or closes the form |
| The **🔍 Find a job by name...** box | Narrows the cards by name, ignoring accents |
| **Enable** / **Disable** | Switches a loop's background running on or off |
| **▶ Run now** | One run straight away; also lifts an automatic pause |
| **Edit** / **Delete** | Changes the loop file, or removes it for good |
| **Move to brain…** | Moves the job to another brain |
| **Edit** (on a reminder card) | Changes the name, text, type, time or cron expression |
| **Cancel** (on a reminder card) | Stops it running but keeps it in the history |
| **Delete** (on a reminder card) | Removes it completely, with no undo |
| **Create anyway** | Creates the schedule even though no reporting channel is connected |
| ⏳ running | A run of this job is going on |
| ⚠ auto-paused | Failed 3 times in a row and was locked automatically |
| ● on / ○ off | Whether it runs on its cycle |
| ✓ Pass / ✗ Fail | The result of the self-check |
| **← Previous** / **Next →** | Moves through the log, 10 per page |

## Useful habits

- **Not sure about a new loop? Put it on Suggest (read-only) first.** Let it run a few times, read the log to judge its suggestions, then put it back on **Full power**.
- **Do not make the cycle too short.** A run every 5 to 10 minutes uses up tokens and real machine power. Most needs are covered by a few hours. Keep an eye on the cost in [Usage: tokens and cost](23-usage-and-cost.md).
- **Run background work on a cheap model.** The [Models and engines](10-models-and-engines.md) page has a "Background model" card used by loops, Kanban work, reminders and self-learning. A cheap model there saves a lot.
- **Give night-time jobs `quiet_hours`.** With Telegram reports on, a job that runs at 3am will wake you. Add `quiet_hours: 23-07` to the file, or set `notify: false`.
- **One job, one task.** A description with several jobs packed in makes each run do a bit of each. Separate loops, each with its own cycle, also make the log much easier to read.
- **Do not use a model where no thinking is needed.** An "⏰ Remind only" reminder uses no tokens at all.

## When something goes wrong

**You made a job and it never runs.** Loops made on the dashboard (and in chat) start **off**. Look at the card: if it shows **○ off**, press **Enable**.

**▶ Run now seems to do nothing.** There are three likely reasons. First, another run is going on somewhere (only one runs in the whole system), so your request was quietly skipped; wait a little and press it again. Second, the run takes a while; wait, reload, and look at **Recent log**. Third, the engine is not ready; see below.

**The card shows ⚠ auto-paused.** The job failed 3 times running. Open the log, filter to that job and read the reason. Make the task description clearer, then press **Enable** or **▶ Run now** to unlock it.

**The check keeps saying ✗ Fail.** The self-check is not happy with the result (made-up figures, Wiki rules not followed, work beyond the task). Read the reason in the log and open the files involved in the [File manager](05-file-manager.md). Usually the task description is too vague, so each run understands it differently.

**The result says the Claude CLI is not installed.** The brain is not set up on the machine. See [Getting started and first-run setup](01-getting-started.md) and [Troubleshooting and FAQ](17-troubleshooting.md).

**Running on ChatGPT gives `bwrap: Failed to make / slave: Permission denied`.** Codex (ChatGPT) wraps every file read and write in bubblewrap, and bubblewrap cannot start inside a Docker container, so the background job cannot read any file. Since version 0.25.9 the Docker image turns that sandbox off (`NAOTA_CODEX_SANDBOX=off`), so **updating to a newer build** fixes it. A direct install with `install.sh` (no Docker) can also hit it, especially on Ubuntu 24.04, where the system blocks user namespaces and bubblewrap cannot run. From this release `install.sh` checks for this and writes `NAOTA_CODEX_SANDBOX=off` into `.env` when needed. On a machine installed before that, add the line `NAOTA_CODEX_SANDBOX=off` to the `.env` file in the Naota folder yourself and restart (`sudo systemctl restart naota`). If you build your own container, put that variable under `environment` in compose. If you want to keep the sandbox, run background work on the Claude brain instead. More in [.env configuration](16-env-configuration.md).

**A loop says there is no business data.** It can only read real figures after you connect a source. Go to [Connections and business data](09-connections-and-business-data.md) to connect a POS, an ads account or a sales channel. Without a source, the run stops and says so in one line.

**The list of jobs will not load.** You see "Could not load the job list (slow network or timeout)" with a **Retry** link. On a weak VPS or a very large brain, the first load can take too long; Naota has already tried once more before showing this. Press **Retry**.

**You made a job on Telegram and cannot find it on the dashboard.** It went into a different brain. Choose **All brains** in the brain picker, or type the job's name in the search box. To put it where it belongs, use **Move to brain…** on its card.

**No Telegram messages come through.** Check that the bot is on and that your Chat ID is on the allowed list; see [The Telegram channel](11-telegram.md). Also check whether the job file has `notify: false`.

**You changed the .md file and the loop disappeared from the list.** The frontmatter is broken (a missing `---` pair, or YAML that does not parse), so Naota skips the file. Open it again, compare it with a loop file that works, and fix its shape.

## See also

- [Work (Kanban)](21-kanban-work.md) - the queue of one-off jobs the AI runs, which is different from the loops here.
- [Self-learning](22-self-learning.md) - the background work for memory and the Wiki, with the Curator and Wiki LINT.
- [The Telegram channel](11-telegram.md) - switching on the bot to get run reports and reminders.
- [Connections and business data](09-connections-and-business-data.md) - connecting sources so background work can read real figures.
- [Models and engines](10-models-and-engines.md) - choosing a cheap model for background work.
- [File manager](05-file-manager.md) - opening job files and log files.
- [Chat and voice](02-chat-and-voice.md) - making jobs and reminders by asking in words.
- [Plugins](20-plugins.md) - how `naota_schedule` and the other bundled tools work.
