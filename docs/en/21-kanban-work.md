# Work (Kanban): give the AI a goal and let it run in the background

*[Tiếng Việt](../21-viec-kanban.md) · **English***

The **Work** board is where you hand Naota a goal and let it get on with it in the background, without you watching the chat box. You write one sentence about what needs to be done; the AI turns it into a clear specification, decides what kind of worker it needs, picks the job up and runs it. When it is finished, the result goes to whoever handed it over.

The thing people most often get wrong: this is **not a Trello board you drag cards around on**. You do not move cards and you do not start each card by hand. This screen is for **keeping an eye on the queue and dealing with exceptions**; the dispatcher does the running.

## How a job moves along

Naota uses the work queue as a place where the AI runs jobs. Each job goes through these stages:

1. **You hand over a goal** (on the Work board, by saying it in chat, or as a suggestion from the Memory page).
2. **The AI writes the specification (triage)**: a short run of the background model reads the raw goal and returns JSON with a clear intent, a **capability** (`files`, `research`, `mcp-read`, `code`, `external-write`), an **execution_mode** (`suggest`, `auto`, `full`) and a list of **completion conditions**. Nothing is carried out at this step.
3. **It joins the queue**: the job becomes ready and waits for its turn.
4. **The dispatcher picks it up**: each job is held by exactly one worker (locked with an SQLite transaction), with a 90-second lease and a heartbeat every 20 seconds.
5. **The worker runs it**: a headless AI process works inside the brain, checks its own result and writes a short report.
6. **The end**: done, or stopped to wait for you (missing information, missing permission, or because you ticked "Check the result once it's done").

Workers use the same **background engine** as the other background features, so Claude Code, ChatGPT/Codex and the API providers (OpenRouter, OpenAI, Anthropic, Google Gemini) can all run this queue. See [Models and engines](10-models-and-engines.md).

Three things with similar names are easy to mix up:

| Thing | What it is | Where it is explained |
| --- | --- | --- |
| **Work** (this page) | The queue of ONE-OFF jobs the AI runs in the background | here |
| **Repeating** (a view on the **Tasks** page) | Loops that repeat on a cycle, and reminders at a set time | [Recurring jobs and reminders](08-recurring-jobs.md) |
| `- [ ]` tick boxes in notes | Tasks you tick yourself in a markdown file | [Tasks and Dataview in notes](19-tasks-and-dataview.md) |

## How to get there

In the left rail, open the **Jobs** group and click **Tasks**. The board's title is **Work (Kanban)**, with the subtitle "The AI specifies, dispatches and runs background tasks".

The board belongs to the **brain selected** at the top of the dashboard. Switch brains and you switch boards: one queue per brain.

Just below the title you see a dot and one line about the dispatcher:

- "Dispatcher running · up to 2 workers" (a bright dot): the server's dispatching process is alive.
- "Dispatcher not running" (a dark dot): the dispatching process has not started.

Important: that line only tells you whether the process is alive, **not** whether this brain's board runs by itself. That is decided by the **Dispatcher mode** just below.

## Step by step

### Step 1: choose the dispatcher mode

There are 3 buttons in the **Dispatcher mode** block:

| Button | What it really means |
| --- | --- |
| **Off** | How a new board starts. The AI picks nothing up. |
| **Observe** | The AI picks nothing up either. Use it when you want to line jobs up first and then run them yourself. |
| **AI runs itself** | The dispatcher looks through the queue and runs work by itself. |

Only **AI runs itself** makes work run automatically. With the other two, the dispatcher does nothing for this brain. What makes the difference is the **Pause AI** button: it sets the mode to **Off** AND cancels every worker running for the current brain.

A new mode takes effect at once, without a restart.

### Step 2: hand over a goal

Click **+ Hand over a goal** at the top right to open the form (click again to close it). The form has:

- **Goal**: a short sentence saying what needs to be done. The example text suggests "Analyse this week's best sellers and draft 3 posts". If you leave it empty, Naota says "Enter a title".
- **Context and desired output**: a box with several lines where you can write normally. Say here what you want to end up with (which file, where, how long, where the figures should come from). If you leave it empty, Naota uses the Goal again.
- **Route**: choose **Let the AI pick the worker** (the default) to let the AI decide, or pick a **Workflow: `<name>`** entry to send the job through that workflow. The workflows listed come from the selected brain; see [Agents and Workflows](07-agents-and-workflows.md).
- **Priority**: **🔺 High**, **🔼 Medium** (the default), **🔽 Low**. When the queue is busy, high-priority work is picked up first.
- **Exception**: the **Check the result once it's done** tick box. It does NOT ask for approval before the job runs; the job still runs as soon as its turn comes. When ticked, a finished job does not close itself but stops at "Result waiting for your review", so you read the result before it counts as done.

Press **Hand to the AI** to create the job, or **Cancel** to close the form without it.

To prevent copies: if the board still has an unfinished job with the same title (compared after removing accents and special characters), Naota gives you that job back instead of making a second one.

### Step 3: read the board

The row of figures at the top has 4 numbers:

| Figure | What it counts |
| --- | --- |
| **Workers running** | How many workers are really running for this brain |
| **Waiting** | All work waiting to be specified, waiting for other jobs, or waiting for its turn |
| **Needs you** | Blocked work plus work waiting for your approval |
| **Completed in 24h** | Work that became completed in the last 24 hours |

Under the figures are 4 panels:

- **Active** (small label "N workers"): work running at this moment.
- **AI queue** (small label "N tasks"): work waiting to be specified, waiting for other jobs, or waiting for its turn.
- **Needs you** (small label "N exceptions"): blocked work and work waiting for approval. When it is empty it says "No exceptions. The AI is running normally."
- **Recent history** (small label "24 hours and latest"): completed and cancelled work, up to 20 cards.

An empty panel says "No tasks yet."

Each card shows the priority icon and title, a status label at the top right, an information line (capability, "attempt 1/3", when it last changed as "just now" / "12 minutes" / "3 hours"), then the reason it is blocked (in orange) or the first 240 characters of the result, and last a row of buttons.

The board refreshes itself every 3 seconds, so you never have to click anything to see progress.

### Step 4: open the details of one job

Click the body of a card to open its details in a drawer that slides in from the side of the screen. It shows:

- The whole intent (the version the AI wrote, not the sentence you typed).
- A line of details: status, capability, "mode `<suggest|auto|full>`", "priority `<1|2|3>`".
- The same buttons as on the card.
- **Why it is blocked** (if it is).
- **The full result** (if there is one).
- **Runs (N)**: every time a worker held the job, with each run's status and start time, and any error.
- **The lifecycle log**: everything that happened to the job, for example `created`, `claimed`, `specified`, `retry_scheduled`, `blocked`, `completed`, `operator_move`, `auto_archive`.

Close the drawer with the **×** at the top, the **Esc** key, or by clicking the dark area behind it.

### Step 5: deal with exceptions

Depending on the status, the card (and the details drawer) has these buttons:

| Button | When it shows | What it does |
| --- | --- | --- |
| **✓ Accept the result** | the job's result is waiting for review | Marks it completed |
| **Reply** | the job has stopped to ask you something (it has an answer box) | The job goes back to the queue and continues with your answer |
| **↻ Retry** | the job is blocked or waiting for approval (but not when it is asking you) | Puts it back in the queue to run again |
| **Stop task** | the job is running | Cancels the worker running it |
| **Remove from board** | any job that is not running | Archives it, taking it off the board without losing its history |

### When a job stops to ask you

When a worker meets something only you know (which customer to send it to, whether the price includes VAT, what time to post), it does not guess. It stops and asks exactly one question. The question shows up in the chat where you handed over the job (Telegram and Zalo included) and on the job's card in the **Needs you** area.

You can answer in any of three places; they all work the same:

- In the web chat, type in the box just below the question and press **Send**.
- Type in the answer box on the job's card on the Work board and press **Reply**.
- Simply reply in chat (Telegram or Zalo too), saying which job you mean. Naota passes the answer to the right job.

Once you answer, the job goes back to the queue and continues. The next run reads the question, your answer and what the previous run already finished, so it does not start again from the beginning or ask the same thing again. Asking and answering does **not** use up an attempt. If a job asks several times, every round is kept under **Questions and answers** in the details drawer.

**Remove from board** asks you first, explaining that the task will be archived so no history is lost. A running job has to be stopped with **Stop task** before it can be removed. If an action fails, Naota shows the server's error as it is, or "Could not update the task".

### Running again never sends twice

A background job can run more than once: a passing error is retried, a server restart in the middle puts the job back in the queue, or you press Retry. Every run used to start from zero, so a Zalo message, a post or an order could go out twice.

Now Naota keeps a record of every outside action a job takes (sending, posting, creating an order through a connection or a plugin), filed under the job, the tool and the exact content:

- **Already done in an earlier run:** the new run skips it; the worker gets the earlier result back and carries on with the rest.
- **Not sure whether it went through** (the server stopped, or the connection dropped while sending): Naota does not send it again by itself. The job stops and asks you, naming the action. Answer **"sent"** and Naota skips it; answer **"not sent"** and Naota does it again, exactly once. Any answer that does not begin with "not" or "resend" counts as sent, so a customer never gets it twice.
- **The service gave a clear error** (wrong recipient, missing permission): treated as not sent, so the next run may try again.

Normal chat is not affected: the record only applies to background jobs on the Work board.

Limits: the record lives in the Naota hub, so it only sees actions that go through the hub. Connectors tied to your Claude account (Gmail, Drive on claude.ai) and an engine's own shell commands go around the hub and are not recorded. Grok Build and Antigravity CLI cannot yet pass the job id to the hub, so jobs on those two engines do not have this protection yet.

## The states a job can be in

This table explains every word that can appear on the status label.

| Words on screen | Internal state | What it means |
| --- | --- | --- |
| **AI is specifying** | `triage` | A new job waiting to be (or being) turned into a specification that can run |
| **Waiting on dependencies** | `todo` | The job depends on other jobs and has to wait for them |
| **In the queue** | `ready` | Specified, waiting for a worker to pick it up |
| **Working** | `running` | A worker has it and is working on it |
| **Result waiting for your review** | `review` | The work is done and waits for you to read and approve it |
| **Needs attention** | `blocked` | Stuck: missing information, missing permission, or an error that used up all the retries |
| **Completed** | `done` | All done |
| **Cancelled** | `cancelled` | You stopped it, or the worker was cancelled part-way |
| (not shown on the board) | `archived` | Archived: either you clicked Remove from board, or it was cleared automatically 3 days after it finished |

Some paths worth knowing:

- After the specification step, the job is **not** counted as having used an attempt; the count is reset so the real work gets all 3 attempts.
- A passing error (timeout, rate limit, 429, lost network, a busy engine) sends the job **back** to the queue by itself, up to 3 times, logging `retry_scheduled`. Only when the attempts run out does it go to "Needs attention".
- If a worker dies without sending a heartbeat, its job is taken back into the queue with a `reclaimed` event, so nothing stays stuck at "Working" for ever.
- A worker that finds it is missing a decision or some data returns a result starting with `[[NEEDS_INPUT]]` and exactly one question. The job goes to "Needs attention" and waits for your answer (see "When a job stops to ask you" above).

## Buttons at the top at a glance

| Button at the top | What it does |
| --- | --- |
| **+ Hand over a goal** | Opens or closes the hand-over form |
| **Run a tick now** | Makes the dispatcher pick up and run one ready job of this brain straight away. It works even in Off or Observe mode. If no job is ready, nothing happens |
| **↻** | Reloads the board now, without waiting for the 3-second refresh |
| **Pause AI** | Sets the mode to **Off** and cancels every worker running for this brain |

## What background workers are and are not able to do

A worker is a **headless** AI session: no screen, no asking you questions while it runs, no signed-in browser, no hands of yours to click a button. It only gets the tools that match the capability chosen in the specification step:

| Capability | Can use | Cannot use |
| --- | --- | --- |
| `files` | Reading, writing and arranging files in the brain | Bash, web search |
| `research` | The file tools plus reading web pages and web search | Bash |
| `mcp-read` | The file tools, plus reading real data through MCP connections | Bash, web search |
| `code` | The file tools plus Bash (changing and testing code) | Reading web pages, web search |
| `external-write` | The file tools plus MCP, but see the rule just below | Bash, web search |

The most important rule: an `external-write` job (sending a message, publishing, creating an order, booking a calendar slot, changing anything outside) **only runs when the execution_mode is `full`**. Without that level, the job is blocked at once with the reason that the task needs an outside action and only a mode=full worker may carry it out. The level is set when the work is handed over. A job **made on this page** is `auto`. A job **handed over in chat** is `full`, unless you ask for something lighter ("only write a draft", "only read and suggest").

For a job that is not `full`, the specification step does not give out that level easily: it only keeps `full` when your own words in the goal clearly give permission to act (phrases like "full power", "send it yourself", "publish it yourself", "no need to ask"). Without such permission it lowers it to `auto`, and the core then blocks it.

In other words: a job made on this page does **not** spend money, send messages or publish anything by default; Naota stops and asks you. A job you hand over in chat **really does it**, just as when you ask Naota in the chat itself. If you do not want that yet, say so when you hand it over.

A worker also cannot see source code folders outside the brain, and cannot do anything that needs the owner to sign in (cookies, OTP, scanning a QR code, changing a password).

## Getting the result: back to where you handed the job over

Every job that ends as completed, waiting for approval, or blocked **sends a short message by itself** to the channel it came from:

- `✅ The job '<title>' completed.`, followed by the first few lines of the result.
- `✅ Job '<title>' is done and its result awaits your review.` when you asked to review it.
- `⚠ The job '<title>' is blocked and needs your attention.`, followed by a `Reason: ...` line.

Every message ends by pointing you to the Work board, because the full details are there rather than squeezed into a message.

Who gets it, and where:

- **Handed over in the dashboard chat** → the result appears as a message from Naota **in that same conversation**. The server writes it into the conversation history before sending it, so if you close the tab or reload and come back, it is still there. If you are looking at another conversation, the message waits in the original one, and that conversation moves up in the **History** list.
- **Handed over in a Telegram chat** → it goes to the person who wrote (the job carries their chat id).
- **No clear owner** (created by hand outside chat) → it goes to the **Naota Core** chat of that brain, to the bell, and to your Telegram when it is connected. See [The Telegram channel](11-telegram.md).

> There used to be only the Telegram route. Anyone who handed over work on the web without Telegram set up heard nothing afterwards: no status, no reply. Now web chat is a real reporting channel and Telegram is no longer needed.

### Which jobs ring the bell

The **Alerts** bell in the top bar only shows a red dot (and only sends a push notification outside the browser) for work that **needs you to do something**:

| How the job ends | Result in the chat box | In the inbox | Red dot + push |
|---|---|---|---|
| Blocked | shown | shown | **yes** |
| Result waiting for review | shown | shown | **yes** |
| Finished without problems | shown | shown | no |

A job that finished without problems still appears in the bell's list for you to look at; it just does not alert you, because the result has already arrived in the chat box where you handed it over. This keeps the bell from ringing all the time in the middle of a conversation.

The catch: while you are away, nothing reminds you about a finished job. To see it, open the bell, or open the conversation where you handed the work over.

## Seeing background work in the chat box

Just above the chat input there is a **background work strip**. It only appears when something is really happening, and it tells you one thing: is anything running for you right now.

| Colour | What it means |
|---|---|
| **Green** | Something is **really running**. The dot blinks. |
| **Yellow** | Work was **handed over but is not running**, because the dispatcher mode is not **AI runs itself**. The strip says where to switch it on. |
| **Grey** | Nothing is running; only loops or reminders are waiting for their time. |

The strip covers all three sources: Kanban work, [loops and reminders](08-recurring-jobs.md). Work handed over from the conversation you have open is outlined separately with its own count ("2 jobs running in the background · 1 from this conversation"), because "the machine is busy" and "my job is running" are not the same thing. Click **Work page** at the right to open the full board.

The strip checks with the server every few seconds, and at once whenever a chat turn ends or a background job reports back. When there is no work at all, it hides completely instead of taking space from the chat box.

> Why it exists: before this version the chat box said nothing at all about background work, so "Naota is running my job" and "Naota forgot" looked exactly the same. To find out, you had to think of opening this page yourself, and nobody had a reason to.

## Naota corrects itself after an empty promise

At the end of every chat turn, the server also checks whether the answer promised to report back ("I will tell you as soon as I have results", "I will let you know when it is done", "give me a moment") and compares that with the background work that really exists. If there is a promise but nothing is running, Naota adds a line under the answer saying plainly that no report will come by itself and what you need to do next.

This is not censorship: it does not block or change the answer, it only adds the truth underneath. A turn ends the moment Naota stops speaking, and nothing wakes it up later to finish, so a promise with no background work behind it is a promise that will never be kept.

## Handing over work in chat

You do not have to open this page. If you say it clearly in chat, something like "background job: review every Wiki note from this month then list the ones missing links", Naota creates a job in the queue and attaches who is speaking, so the result comes back to the right place.

Naota is taught to use the smallest tool that does the job, so it only creates a job when the work is **one-off and needs to run in the background or be reviewed**. A question it can answer now, it just answers; work that repeats on a cycle or happens at a set time goes to [Recurring jobs and reminders](08-recurring-jobs.md).

Remember that a job created in chat still goes into the queue of the brain you are chatting with, and still needs the **AI runs itself** mode to run by itself. If the board is **Off**, the job just waits until you switch it on or click **Run a tick now**.

Naota **tells you this when you hand it over**: if the board is **Off** or on **Observe**, it says the job is queued but not running, and how to switch it on. Before, it always ended with "the job runs in the background, the result will come back on its own" whatever the mode, a false promise that Naota itself could not know was false. The background work strip in the chat box also turns yellow in exactly this case.

This works on **every brain** through the `naota_task` tool. Before, only Claude Code and ChatGPT/Codex could hand over work from chat, because the only way was an HTTP call through a machine command that only those two engines could run. The API engines (OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama) accepted the request, then did nothing and reported no error. If you ever had "I asked for a job and the board stayed empty", this bug was the likely cause.

Two things to know about this tool:

- **Work handed over in chat is `full` by default.** The full level lets a job really act outside (creating orders, spending money, running ads, sending messages), and that cannot be undone. For something lighter, say so when you hand it over: "only write a draft" is `auto`, "only read and suggest" is `suggest`.
- **It does not move cards between columns or approve work waiting for approval.** Those need you to see the board, so they stay on this page. You can ask in chat to cancel a job ("cancel the report job"): Naota cancels it exactly like the Cancel task button here, a running job stops at once, and the reason you give is written in the job's log.

## Work suggested by the Memory page

The **Memory** page has a switch called **Task board** that lets the learning engine suggest background jobs from conversations. That switch is **off by default** in the current version. When a real board was checked, most of the jobs the machine had made up were things a headless worker cannot do (needing cookies, needing to send something outside, only waiting for someone else's approval, touching a repo outside the brain). Now work is only created when you ask for it directly.

If you switch it back on, these safeguards still apply:

- At most 3 jobs per learning pass, and only suggestions with enough confidence.
- Suggestions that contain a secret or a prompt-injection sentence are blocked outright.
- An "impossible job" check filters out work that needs a sign-in, OTP or QR code, work that sends or publishes outside, work that only waits for someone else's reply, and work that touches source code outside the brain. The reason for refusing is written in the learning log.
- Work created by Self-learning goes through the specification step exactly like work you hand over, and is **not** forced to wait for approval: only missing information, missing permission or your own approval tick brings you in.

More in [Self-learning](22-self-learning.md).

## Where the board's data is kept

- **The main store**: the `kanban.sqlite3` file in Naota's state folder (the `NAOTA_STATE_DIR` variable, which defaults to the `server/` folder). It holds the job stages, the runs and the event log. It is outside the brain on purpose, so git sync never overwrites running work.
- **The record of outside actions**: `once_ledger.sqlite3` next to `kanban.sqlite3`, noting which actions of which job are done. Finished entries older than 30 days are removed.
- **A copy you can read**: `Naota/kanban.json` in the brain, written again every time the board changes. It is there as a backup and so older versions of Naota can read it; changing it by hand does nothing to the real queue.
- An old board from earlier versions of Naota is brought in exactly once, and work stuck "running" under the old process goes back to the queue.
- Work completed or cancelled more than **3 days** ago is archived automatically, so the board does not get crowded.

## Limits in numbers

| Setting | Value |
| --- | --- |
| Workers running at the same time | 2 (change it with the `NAOTA_KANBAN_MAX_WORKERS` environment variable, between 1 and 8, counted across all brains) |
| How often the dispatcher checks | Every 5 seconds, and straight away when new work arrives |
| Job lease / heartbeat | 90 seconds / 20 seconds |
| Time limit for the specification step | 3 minutes |
| Time limit for one worker run | None. Set one with the environment variable `NAOTA_BG_MAX_WALL_S` (seconds) |
| Most retries | 3 |
| How much of the result is kept | 20,000 characters |
| How often the screen refreshes | 3 seconds |

## Using the API without the page

The web page does not show everything the server can do. These endpoints are real and can be used for automation or for clearing a board in bulk (all parameters are form-encoded, with `brain=<brain name>`):

| Endpoint | Purpose |
| --- | --- |
| `GET /kanban` | All the board's data |
| `GET /kanban/health` | The mode, how the dispatcher is doing, and counts per state |
| `GET /kanban/task/show?id=...` | A single job together with its runs and event log |
| `POST /kanban/task` | Creates a job. Besides the form fields it accepts `chat_id`, `capability`, `execution_mode`, `deps` (a list of ids separated by commas) and `idempotency_key` |
| `POST /kanban/run` | Runs exactly one job, by id |
| `POST /kanban/task/move` | Puts a job into a different state |
| `POST /kanban/task/answer` | Answers a job that stopped to ask: `id` and `answer`. The job goes back to the queue and continues with the answer |
| `POST /kanban/purge` | Deletes finished work for good. By default it only touches archived and cancelled work; add `include_done=1` to include completed work |
| `POST /kanban/clear` | Empties the board except for running work. Cannot be undone |

The last two cleanup endpoints have no button in the interface, on purpose: they really delete.

## Useful habits

- Write goals as "what the result is", not "think about". The more the **Context and desired output** box says about the file it should go into, the length and where the data comes from, the closer the completion conditions will be, and the less the worker wanders off.
- Tick **Check the result once it's done** for important work. It costs you one more click, but you are sure to read the result before it counts as done.
- To try one job now without switching on automatic running, leave the mode on **Observe**, hand over the job, then click **Run a tick now**.
- For work that needs real data (revenue, calendar, ads), name the source in the goal, for example "take it from the POS". The specification step then picks `mcp-read`, and only then does the worker get the connections. See [Connections and business data](09-connections-and-business-data.md).
- When the board is full of old test jobs, do not delete cards one by one. Use **Remove from board** for the few whose history matters and let the rest archive themselves after 3 days.
- Read the **lifecycle log** in the details drawer before deciding "the AI got it wrong". The answer is very often there: the job was taken back because its lease ran out, or it was lowered because it belonged to the outside-action group.

## When something goes wrong

**The top line reads "Dispatcher running", yet nothing moves.**
These are two different things. That line only says the dispatching process is alive; whether work gets picked up depends on this brain's **Dispatcher mode**. Set it to **AI runs itself**.

**"Run a tick now" has no effect.**
No job is ready: the queue is empty, work is waiting for other jobs, or 2 workers are already running. Look at the **Waiting** and **Workers running** figures to see which.

**A job stays at "AI is specifying" for ever.**
The specification step needs a run of the background model. If the background engine is not ready or has no quota left, the job goes back to the queue and tries again. Check the [Models and engines](10-models-and-engines.md) page and the [Usage](23-usage-and-cost.md) page. When the background model cannot be reached, Naota still has a fallback that guesses the capability from keywords, so the queue does not stop completely.

**A job is blocked because the task needs an outside action and only a mode=full worker may carry it out.**
This is a safeguard, not a bug. Your job is in the group that sends messages, publishes, creates orders or changes something outside. If you really want it done automatically, hand the job over again and say in the goal that you allow it to act; if not, let Naota write a draft and press send yourself.

**A job is blocked and the reason begins "The worker needs more information".**
The worker found a decision missing where guessing could do harm. Just answer the question on the card (or in chat) and the job continues with your answer.

**You cannot press "Remove from board" or "↻ Retry".**
A running job cannot change state. Click **Stop task** first, wait for the card to leave the **Active** panel, then try again.

**A job finished, but no report showed up anywhere.**
Work handed over in web chat needs the chat's session id for the result to come back to that box. Naota adds it when you hand work over in chat; work created by hand on this page, or with a curl command, has no session id, so its result goes to the brain's Naota Core chat and to the bell. If Telegram stays quiet: the bot is off, or there is no chat id on the allowed list. See [The Telegram channel](11-telegram.md).

**Naota promised "I will wait for the jobs to finish then summarise" and never did.**
That is an empty promise and is not allowed: Naota's turn ends the moment it stops speaking, and nothing wakes it up later to summarise. Background work only sends its **raw** result back to the chat box. If you want a summary, hand over one more job just for summarising (with `deps` pointing at the earlier jobs), or write again once the results are in.

**Yesterday the board had work, today it is empty.**
Three possibilities, most likely first: you are in **another brain** (switch at the top of the dashboard), the work finished more than 3 days ago and was archived, or someone used a cleanup endpoint.

**Background work uses up your whole quota.**
Every job is a real AI session. Lower the number of workers with `NAOTA_KANBAN_MAX_WORKERS=1`, or set the mode to **Off** when you do not need it. Watch the use on the [Usage stats](23-usage-and-cost.md) page, which shows "Naota running by itself" separately from "You typing".

## See also

- [Recurring jobs and reminders](08-recurring-jobs.md) - loops on a cycle and reminders at a set time.
- [Self-learning](22-self-learning.md) - the learning engine and the switch for suggesting work.
- [Agents and Workflows](07-agents-and-workflows.md) - the workflows used in the Route box.
- [Models and engines](10-models-and-engines.md) - choosing the engine the workers run on.
- [The Telegram channel](11-telegram.md) - one of the places work reports are sent.
- [Connections and business data](09-connections-and-business-data.md) - connecting the real data that `mcp-read` work reads.
- [Usage: tokens and cost](23-usage-and-cost.md) - how much background work uses.
- [Tasks and Dataview in notes](19-tasks-and-dataview.md) - tick boxes in markdown files, which are something else entirely.
- [.env configuration](16-env-configuration.md) - `NAOTA_STATE_DIR`, `NAOTA_KANBAN_MAX_WORKERS`.
