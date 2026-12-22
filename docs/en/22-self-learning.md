# Self-learning: Naota getting smarter over time

*[Tiếng Việt](../22-tu-hoc.md) · **English***

Every conversation with Naota contains things worth keeping that would otherwise slip away: a fact about your work, an idea that was just explained, a procedure that was just carried out. The **Memory** page switches on the loop that picks those up and writes them into the brain, so Naota does not have to ask you again next time.

On this page: switching self-learning on, deciding how bold it may be, what it learns and what it refuses, and how to undo it when it learns something wrong.

## How it works

After a few chat turns, Naota starts a **separate learning process** that reads the recent conversation again and pulls out knowledge. That process is tightly locked down:

- **It can only read.** It may use `Read`, `Glob`, `Grep`, `LS` and nothing else. The `Bash`, `WebFetch`, `WebSearch` and `Task` tools are blocked completely.
- **It is isolated, with no MCP.** It runs with an empty MCP configuration file in strict mode, so it cannot reach the POS, ads, Zalo or any data source you connected. If the empty MCP file cannot be made, Naota does not run it at all, rather than running it for a moment with the machine's MCPs.
- **It is kept inside the brain**, with a limit of 240 seconds per learning pass.
- **It does NOT write files.** All it gives back is a JSON block describing "what should be learned". The writing is done by Naota's own Python code. That way the model can never overwrite `MEMORY.md` by accident, write outside the brain, or delete your notes.

Before anything is written, the code runs two more checks: a **scan for secret keys** (API keys, Telegram tokens, JWTs, database connection strings, lines labelled "password") and a **scan for prompt injection**, such as "ignore all previous instructions". Anything caught is blocked, not written, and the reason goes into the log. It works the other way too: commands in the conversation handed to the learning process are made harmless, so a message sent in by a customer cannot steer the learning loop.

Last, Naota only allows writing into the brain's `memory/`, `Memory/`, `Wiki/`, `skills/`, `.claude/skills/`, `agents/`, `workflows/` and `Naota/` folders. Any path outside that list is put back immediately.

## How to get there

In the left rail, open the **Your brain** group and click **Memory** (the 🧠 icon). The page title is **Memory**, with the subtitle "Teach Memory, the Wiki and Skills new things (safe, can be undone)".

The page works on the **selected brain**. Switch brains at the top of the screen and come back, and all the figures, commits and logs follow the new brain.

## Step by step

### Step 1: switch self-learning on

In the **Allow self-learning** box, click the status button. It switches between two labels:

| Button label | What it means |
| --- | --- |
| `● Turned on` | Naota learns after every few chat turns |
| `○ Turned off` | Nothing is learned, however much you chat |

The first time you switch it on, the button shows "Setting up git..." for a moment: Naota turns the brain folder into a local git repository. This happens only once and **sends nothing over the network**. With git, every learning pass is a commit, so you can look at it and undo it with one button.

Then the note under the button changes to say what happened, for example "The brain was git-inited → auto-write is safe and undoable." If the machine has no git, the line starts with "⚠ git failed (git missing?)". It also says "auto will drop to dry-run", but that wording is out of date: in the current version self-learning **still writes files as usual without git**; it only loses one-click undo and the backup option. See "If the machine has no git" below.

Click the button again to switch it off. Switching off is saved at once, without Save these settings.

### Step 2: choose the write mode

The **How it writes** box has three buttons. Click one to pick it, and the text below changes.

| Button | What the screen says | What it really does |
| --- | --- | --- |
| **Test run** | "Logs its learning plan; files stay EXACTLY as is. Lowest risk." | Still analyses and writes to the What it learned log, but makes no file in the brain |
| **Propose** | "Close to Test run, but writing waits on your review." | The same as Test run as far as files go: it lists what it meant to learn and writes nothing |
| **Write directly** | "Saves into Memory notes and Knowledge docs at once; past states are kept so it can be reversed." | The only mode that really writes files. With git, it adds a commit |

**A new install starts on Write directly.** If you would like to watch for a few days before Naota touches the brain, switch to Test run and read the What it learned log for a while.

### Step 3: choose what it learns

The **Learn about** box has six switches. A filled dot `●` means on, an empty dot `○` means off. Click to change.

| Switch | Starts as | What it learns |
| --- | --- | --- |
| **Memory notes** | On | Lasting facts about you and your business, written as files in `memory/facts/` with a line added to `MEMORY.md` |
| **Knowledge docs** | On | Reusable ideas, frameworks and procedures, written as notes in the brain's Wiki folder |
| **Know-how (Skills)** | **Off** | Step-by-step procedures Naota just carried out and thinks can be repeated, written as `skills/<slug>/SKILL.md`. An existing skill that just showed a flaw is **edited where it is**, not copied. Off by default since 11/2026: learning skills adds a second checking pass to every batch and turns on background skill judging, the most expensive part for a plan; existing installs were switched off once as well, so switch it back on here if you need it |
| **Assistants (Agents)** | **Off** | Specialist roles you asked for again and again in conversation, written as `agents/<slug>.md`. An existing role that needs improving is **edited where it is**, not copied |
| **Processes (Workflows)** | **Off** | Chains of 2 or more steps across roles that you have repeated, written as `workflows/<slug>.md` switched off, so you check them before switching them on. An existing chain with a missing step, an extra step or the wrong order is **edited where it is** |
| **Task board** | **Off** | Suggestions for background work, put on the board on the **Tasks** page |

The hint under the buttons says: "Task board lets a learning pass end by proposing a background job on the Tasks page. The job is only created for real when Write directly is picked, and it always waits for your approval."

About the **Task board** switch: it starts off, and Naota **switched it off once on purpose** on machines where it had been on. The reason is very practical. Looking at a real work board showed that almost everything on it had been invented by the machine, and most of it was beyond what a background worker can do (it needed a sign-in, needed to send something outside, waited for someone else's approval, or touched source code outside the brain). Since then, work is only created when you **ask for it directly** in chat. The switch is still here for anyone who wants it.

#### How Naota changes existing roles and chains

When a conversation shows that an **existing** agent or workflow gets something wrong, is missing a step, has an extra step or uses the wrong role, Naota edits that file directly instead of making an almost identical copy next to it. This overwriting has four safeguards, all enforced by code rather than just asked for in words:

1. **The file must already exist.** An instruction to edit a file that cannot be found is skipped, never quietly turned into a new file.
2. **There has to be a reason**, taken from the conversation itself. No reason, no edit, and the reason shows in the What it learned log for you to read.
3. **What is yours stays as it is:** the display name you gave, whether it is on or off, the model you chose for the agent, and any unfamiliar lines you added yourself in the frontmatter. Editing a chain never switches it on or off by itself.
4. **You can lock any file.** Adding `learn_lock: true` to its frontmatter forbids self-learning from ever touching that file.

With each edit, Naota adds a dated line with the reason to a `## History (self-learned)` section at the end of the file, keeping the 10 most recent lines. Whatever you wrote yourself outside that section is never touched. And because every learning batch is still a git commit, a wrong edit is undone with **Undo the latest learning pass**.

**A good order to switch things on:** start with Memories only. Let it run for a few days, then open `MEMORY.md` and see whether Naota remembered correctly. When that looks fine, add Wiki knowledge. Only when you are comfortable, add Skills, because a wrong skill affects how Naota handles things later. The Roles (Agent) and Step chains (Workflow) switches also start off because they create things that show up directly in Studio. Only switch them on if you want Naota to build roles and chains from work you ask for repeatedly. Like skills, they go through an independent second check before being written (stricter for an edit: is the reason really based on the conversation, and does the new version keep what was already right), and a workflow is always created switched off. Leave the Work switch till last, and only if you really want Naota to create background work by itself.

### Step 4: switch on the Curator for regular upkeep

The **Regular tidy-up** box has a `● On` / `○ Off` button, **off at first**. What it does is explained in the "Curator" section below.

### Step 5: save the settings

Click **💾 Save these settings**. The button says "Saving..." and then "✓ Saved" for about a second and a half before going back to normal.

The write mode, the switches and the Curator **only take effect after you click Save**. The self-learning on/off button is the only one saved the moment you click it.

### Step 6: try one pass with Learn right now

Click **▶ Learn right now**. Naota saves the current settings and runs one learning pass on the selected brain. The button says "Self-learning..." for about 2.5 seconds, then the blocks below reload.

Remember that **Learn right now follows the write mode too**. In Test run, clicking Learn right now makes no files, only log entries.

If no chat turn is waiting, Naota learns from that brain's most recent conversation. A conversation that is too short is skipped quietly, without a log entry, so if nothing new shows in the What it learned log, that brain probably has nothing long enough to learn from.

## When Naota learns by itself

You do not have to click anything. After each chat turn, Naota sorts it and puts it in a queue for that brain:

- A turn that is very short, or only a greeting, "ok" or "thanks", is dropped at once and does not count.
- Only **your own messages** are learned from. A customer's chat with a chatbot is never queued: the chatbot's customer profiles take care of customers.
- A finished background job is queued too, but it does not start a batch on its own; it is learned with the next one.
- Saying "remember", "keep this in mind" or "save this" marks the turn as **urgent**.

Naota **only learns while you are chatting**; since 12/2026 no timer starts a batch. When you write again after a break of 15 minutes or more, Naota learns the conversation before it, **once for the whole conversation**, just as you come back. If you chat without breaks, it learns every 2 hours. An **urgent** turn (you said "remember this") is learned in that same turn. If you send nothing, Naota learns nothing and calls no model, even if it runs all night on a VPS. The last turns of a session wait until you next write. This works the same with every model: Claude Code, ChatGPT, Grok Build, Antigravity, or a model with an API key.

A turn Naota starts itself (the follow-up after background work, a retry when the plan resets) is learned with the conversation but does not start a batch. A batch that could not run because another one was running starts as soon as that one ends. After Stop, or after a batch that failed, nothing restarts by itself; what is left waits for your next message. The queue is saved to disk, so pressing Update or restarting does not lose anything that was waiting.

**Naota adjusts when a batch starts.** When most recent batches learned nothing (common when you only ask one or two quick questions), Naota Core raises the number of turns needed for a batch, up to 4; when batches become useful again, it lowers it. Turns below the bar stay in the queue and are learned with the next ones. Each change leaves a note in the bell explaining why.

**Tell Naota how you want it to learn.** Say it in chat, for example "do not turn each day's revenue into a memory" or "only remember decisions that are settled". Naota Core keeps it as a lesson, and every learning batch reads it before deciding what to write. Ask Naota for "Naota Core's lessons" to look at them or take them back. If you ask Naota to forget a memory it learned by itself, that counts as a learning mistake, and the next batch uses one stronger model.

Each batch reads exactly **the turns since the last batch** of each conversation, oldest first, so every message is read once, however long the chat went on. One batch holds about 48,000 characters; what does not fit goes back into the queue and is learned by the next batch straight after, never thrown away. **▶ Learn right now** reads the last 12 messages of the most recent session, as before.

### Naota learns from its own work as well

The queue does not only listen to chat. Every **background job on the Tasks page** that comes to an end joins the same queue, with its title, purpose and result:

- A **blocked** job goes into the priority group and is learned from after about 3 quiet minutes, because the reason it got stuck usually shows what the system is missing (an MCP never connected, a missing permission, a step in the wrong order).
- A job that finished normally waits like an ordinary chat turn and is learned in the same batch.
- At most **5 jobs** go into one batch, each adding 1,200 characters of its result, so a busy day of background work does not overload the batch.
- A job that the **learning loop itself** suggested is never fed back into that same loop, which stops it from feeding on itself.

A background job's result is written by a background agent, so it is treated as untrusted content: it goes through the same prompt-injection cleaning as a source you paste into chat.

Only one batch runs at a time. Self-learning, the Curator and the other writing processes share a lock on the brain so they never get in each other's way.

## The checks before writing (why Naota learns less than you expect)

This part confuses people most: the log says "learned" but the file never shows up. The reason is that each kind of knowledge has its own check.

**Memories (facts):**
- Confidence must be 2 or more to be written.
- **It only adds, never overwrites.** If the memory file already exists it is skipped, unless the new information is marked as replacing the old. Then the old file gets a `superseded_by` field and a history line, and is still not deleted.
- After writing, Naota adds a line to `MEMORY.md` pointing to the new memory file.

**Wiki knowledge:**
- How well it is explained and structured must score 2 or more.
- Anything **Naota said itself without a source** may **not** go into the Wiki. It goes into `_open-questions.md` for you to check. This keeps Naota from filling its own memory with its own words.
- An idea that repeats an existing note makes no new note, only a suggested addition.
- If it contradicts an old note, **nothing is overwritten**: a `## Contradiction` section with the new view is added to the old note, and a question is opened for checking.
- After writing, Naota adds a line to `index.md` (under "## Self-learned") and a line to the Wiki's `log.md`.

**Skills:**
- Before writing, Naota runs **a separate second check** that assumes the suggested skills are wrong or unnecessary, and keeps only what passes.
- A `description` longer than **150 characters** is blocked (the router cuts at exactly that point, so the rest would be lost quietly), and starting with filler such as "Activates when..." is blocked too.
- It **never overwrites an existing skill**, and **never brings back a skill you switched off**.

**Task board, if you switch it on:**
- At most 3 jobs per batch, with confidence 2 or more.
- A check blocks outright any work a background worker surely cannot do: anything that needs a sign-in, cookies, OTP, QR codes, password changes or 2FA; work that sends or publishes outside (Zalo, Telegram, email, a Page, comments); work that only waits for someone else's approval; and work that touches source code outside the brain. The reason for refusing is written into the log.

Everything blocked shows in the What it learned log under **Blocked**, with a clear reason. Reading that part tells you straight away why a file never appeared.

## Limits that keep quota use down

Self-learning runs on the **background work model**, not the main model. You pick that model on the **Models** page (in the **Setup** group), where the "◆ Behind-the-scenes model" block says it serves "repeating jobs · task board · reminders · learning on its own". Pick a cheap model there and self-learning is cheap.

Naota sets **no daily limit** (since 11/2026): some people use a lot, some a little, and no single number suits both. What keeps self-learning cheap is the rhythm described above (one batch per conversation, when you write again after a break) and these two:

| Limit | Value | What it does |
| --- | --- | --- |
| Shortest gap between two batches | 90 seconds | A batch that comes sooner writes no files |
| The plan is almost used up | 80% of the 5-hour window used | Automatic batches wait for the reset; what is left is kept for your chat |

When an automatic batch has to wait for the plan, one line with the reason goes into the log, and the chat turns stay queued. "Batches today" and "tokens today" are still counted (tokens are what the engine reports as really used, cache reads included), but only for you to read.

**▶ Learn right now** runs straight away. It does not wait for your next message and is not held back by the plan allowance, because you chose to run it. With nothing queued, it learns from your newest conversation, never from a customer's chat with a chatbot.


## Curator: regular upkeep that deletes nothing

The **Regular tidy-up** button switches on a tidy-up that runs every **24 hours**. The screen describes it as: "Puts the index in order, scans the Wiki for mistakes (just pointing them out) and slims down MEMORY.md. It deletes nothing at all."

It does four things:

1. **Rebuilds the memory index.** It looks through `memory/facts/` and adds a line to `MEMORY.md` for every memory file that has none. This catches the case where you made a memory file by hand and forgot the index.
2. **Takes out index lines that are no longer useful.** There are two kinds, both based on clear evidence, not on guessing: a memory **replaced** by a newer one (you changed the information and Naota marked the old file), and a line pointing to a file you **deleted by hand**. Because `MEMORY.md` is loaded into every chat turn, out-of-date information left there is something Naota reads every single time.

   **The memory file itself is never deleted**; it only leaves the index. It stays in `memory/facts/`, can still be read, the newer memory still links to it, and git can still undo the change.

   Naota does **not** remove things just because they are old. Something like "the owner makes traditional fish sauce" is still true ten years later; not used is not the same as wrong.
3. **Warns when the index gets too big.** `MEMORY.md` is loaded into **every chat turn**, so the longer it is, the more every question costs. Over about **150 lines**, the Curator logs "⚠ over the index ceiling (~150 lines), consider compacting." It **does not shrink it by itself**; merging is your decision.
4. **Checks the Wiki's health (LINT).** It finds notes that repeat each other, orphan notes nothing links to, broken wikilinks, contradictions not yet resolved, and gaps. The result is only a **list of suggestions** written into the log under "Wiki LINT (suggestions, nothing changed)". The Curator never fixes anything and never deletes a note.

The "🩺 LINT Wiki" button that used to be on the dashboard is gone. LINT now runs as part of the Curator.

The Curator saves effort in these ways:

- **If the Wiki has not changed, it skips the round** and calls no model.
- **If something changed, it only looks at the changed notes**, not everything. The exception is a deletion or rename, which forces a full check because those two break wikilinks even in pages that did not change.
- **Every 30 days it does one full check** to catch problems across pages that build up slowly.
- **A brain that has been quiet for more than 14 days is skipped.** Self-learning's list of brains only ever grows, so without this the Curator would run every 24 hours even on brains you stopped using long ago.

To run a round now, click **🧹 Tidy up now**. The button says "Tidying up..." and the page reloads by itself afterwards.

## Buttons and states at a glance

| Button / line | Where | What happens |
| --- | --- | --- |
| `● Turned on` / `○ Turned off` | The Allow self-learning box | The first On sets up git in the brain, then saves at once. Off also saves at once |
| `Test run` / `Propose` / `Write directly` | The How it writes box | Picks the write level. Only Write directly makes files |
| `● Memories (Memory)` … `○ Work (Kanban)` | The What to learn box | The six switches for the kinds of knowledge learned |
| `● On` / `○ Off` | The Regular tidy-up box | Switches on the 24-hour upkeep round |
| **💾 Save these settings** | The row of buttons | Saves the mode, the switches and the Curator. Shows "Saving..." then "✓ Saved" |
| **▶ Learn right now** | The row of buttons | Saves the settings, then runs one learning batch on the selected brain |
| **🧹 Tidy up now** | The row of buttons | Runs one upkeep round straight away |
| **■ Stop now** | The row of buttons | Cancels the learning batch and Curator round that are running |
| **↶ Undo the latest learning pass** | The row of buttons (orange text) | Asks you to confirm undoing (git revert) the latest learning run, then git-reverts the last learning commit |

## The "Numbers" line

Just below the buttons is one line summing up the brain's state, like this:

`Metrics · Memories: 87 · Wiki: 174 · MEMORY.md: 18363B · Forks today: 3 · Estimated tokens: 41200 · Learning commits: 26`

What each part means:

| Field | What it shows |
| --- | --- |
| **Remembered** | How many files are in `memory/facts/` |
| **Wiki** | How many notes are in the Wiki folder (not counting `index`, `log` and files starting with an underscore) |
| **MEMORY.md** | The size of the memory index in bytes. This is loaded into every chat turn, so smaller is cheaper |
| **Learning runs today** | Learning batches that wrote something today (just for reading; there is no limit) |
| **Tokens (rough)** | Tokens self-learning used today, as the engine reports them (just for reading; there is no limit) |
| **Times saved** | Learning commits found in the brain's git history (looking at no more than the 50 most recent commits) |

## The "What NAOTA has learned (latest commits)" block

This block lists up to 12 of the brain's most recent learning commits. Each line has the commit title, the short hash, the time, and up to 6 of the files that changed.

A learning batch's title looks like `learn: +2 fact +1 wiki +0 skill (2026-07-29)`, and an upkeep round's like `curator: reindex memory (2026-07-29)`. Only those two beginnings count as a "learning commit", so the first commit Naota makes when it sets up the repository never shows here and is never touched by the Undo button.

When there is nothing yet, the block says "Nothing learned has been committed yet." If the brain is not a git repository, an orange line says so and tells you to switch Self-learning on to set up git (only then can commits be looked at and undone).

**Undoing:** click **↶ Undo the latest learning pass**, confirm, and Naota runs `git revert` on the last learning commit. If it works, a box says "Rolled back:" with the commit title. Three common reasons it fails:

- "The brain is not a git repo"
- "There is no learning commit to undo"
- "Learning files have uncommitted edits, please handle them first: ..." (you are in the middle of editing a file that is part of that commit. Save or undo your edits and try again. A changed file that has nothing to do with it does **not** block the undo)

One reassuring point: git here only follows **boiled-down knowledge** (memories, Wiki, skills, `MEMORY.md`). Raw logs, the learning log, loop logs, conversation logs, and the `attachments/` and `inbox/` folders are all outside it, so undoing is always clean and never touches personal files.

## The "What it learned" block

The last block on the page shows up to 10 of the most recent entries, taken from the three newest log files in the brain's `Naota/learn-log/` (one `YYYY-MM-DD.md` file per day).

Each entry has a time, a kind (`learn` or `curator`), why it ran (`auto` when it started by itself, `manual` when you clicked), its state (`auto-write`, or `dry-run` with the reason it was lowered), then what was learned as `fact=[...] wiki=[...] skill=[...]`, and the commit hash if there is one. The body is a summary of the batch in Vietnamese, along with a **Blocked** part listing each item a check stopped and why.

When there is nothing yet, the block says "The learning log is empty."

The log is an ordinary markdown file. Open it on the **Documents** page (**Your brain** group) to read all of it instead of only the last 10 entries.

## Syncing the brain with GitHub

Halfway down the page is another block, **⇅ Sync NAOTA with GitHub (two-way)**. It is here because it also uses git, but it is a different feature: it pushes the whole `brains` folder to a private repo and pulls from another machine. The full guide (making the repo, making the token, dealing with `.conflict-*` files) is in [Backing the brain up to GitHub](18-github-backup.md).

## If the machine has no git

Self-learning **still runs and still writes files** as usual. The How it writes box adds a line: "ℹ This computer is missing `git`: With no git, learning STILL runs fine. What you miss: a quick undo plus a GitHub copy. Install git for both."

Without git you lose:

- The **↶ Undo the latest learning pass** button, which cannot work.
- The "What NAOTA has learned" block, which stays empty, so you cannot see which files each learning run changed.
- Syncing the brain to GitHub.

Every other safeguard stays: the learning process still only reads, still scans for secret keys and planted instructions, memories are still only added, and it still cannot write outside the allowed folders.

After installing git, switch self-learning off and on again once so Naota sets up git in the brain.

## Tips

- **To be sure Naota remembers something, say "remember ..." plainly in chat.** A sentence with "remember", "keep this in mind" or "save this" is marked urgent and learned in that same turn, instead of waiting for you to come back after a break.
- **Check what Naota learned by reading `MEMORY.md` itself.** Open the **Documents** page and go to `memory/MEMORY.md`. Each line is one memory. Fix or delete a wrong line right there, which is quicker than undoing a whole commit.
- **Keep `MEMORY.md` short.** It is loaded into every chat turn. When it goes past about 150 lines, it is time to merge small memories into bigger ones.
- **For good Wiki knowledge, name your source.** What Naota only guessed does not go into the Wiki. It is only written when you state it yourself or name a source.
- **Use Test run for a few days before Write directly** if your brain already has lots of notes you wrote and you want to be sure Naota does not upset your naming.
- **Use a cheap background work model** on the **Models** page if self-learning uses too much quota. Self-learning does not need the strongest model.

## When something seems wrong

**Self-learning is on, you chatted all afternoon, and nothing was learned.**
Check these in order: is the write mode **Write directly** (Test run and Propose make no files); did the chat turns have real "content" (greetings, "ok" and "thanks" are dropped); have you written again after a break (Naota only learns while you chat); and is the plan close to its 5-hour limit (automatic batches then wait for the reset). The Learning log always has the exact answer.

**The log says it learned, but no new file appeared.**
Read the **Blocked** part of that log entry. Usual reasons: the memory repeated an existing file so nothing was overwritten, the Wiki note was refused because Naota said it without a source, the idea repeated an existing note, or the skill's name clashed or its `description` was over 150 characters.

**Clicking Learn right now changes nothing.**
If a learning batch or Curator round is already running, a new pass is refused. Wait for it to finish (240 seconds at most) and click again, or click **■ Stop now** first.

**Undo says "Learning files have uncommitted edits".**
You are in the middle of editing a file that is part of that learning commit. Save or undo your edits first, then click again. Naota refuses on purpose to undo on top of your own changes.

**Naota learned into the wrong brain.**
This page works on the brain selected at the top of the screen. Switch to the right brain, then click Save these settings and Learn right now again. The automatic learning loop always learns into the brain the conversation belongs to, whatever brain you have open on this page.

**The Curator is on but never seems to run.**
It runs once every 24 hours and skips brains that have been quiet for more than 14 days. Also, if no Wiki note changed, it skips the round to save cost, and the log gives the reason as "no Wiki note changed". To see it work now, click **🧹 Tidy up now**.

**You worry that self-learning will damage notes you wrote.**
The learning process cannot write. The writing code does not overwrite an existing memory file, Wiki note or skill, deletes nothing, only edits an existing agent or workflow when there is a clear reason and you have not locked the file, and may only touch the `memory/`, `Wiki/`, `skills/`, `agents/`, `workflows/` and `Naota/` folders. Any path outside those is put back at once.

## See also

- [Second Brain: memory and Wiki](13-second-brain.md) - how `memory/facts/`, `MEMORY.md` and the Wiki folder that self-learning writes into are laid out
- [Skills](06-skills.md) - a skill Naota learned sits in the same list as one you wrote, and is switched on and off the same way
- [Work (Kanban)](21-kanban-work.md) - where work suggested by the "Task board" switch ends up
- [Backing the brain up to GitHub](18-github-backup.md) - the sync block is on this very page
- [Models and engines](10-models-and-engines.md) - choosing the background work model for self-learning
- [File manager](05-file-manager.md) - opening `MEMORY.md`, Wiki notes and learning log files to read or edit yourself
- [Troubleshooting and FAQ](17-troubleshooting.md)
