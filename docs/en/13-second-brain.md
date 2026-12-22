# Second Brain: memory, Wiki, INGEST

*[Tiếng Việt](../13-second-brain-bo-nho-wiki.md) · **English***

The Second Brain is Naota's "brain outside the head": a folder of Markdown notes that Naota reads, builds up and keeps for the long term. Thanks to it, Naota does more than answer while you chat. It remembers you, remembers your business, and gets to know you better as time goes on.

On this page: what a Second Brain holds, how to make and switch between several "brains", how to get Naota to remember things (long-term memory), and how to "digest" documents (INGEST) so raw files turn into knowledge you can use again.

## What a brain is made of

A Second Brain (a "brain" or "vault" for short) is a folder on your computer or VPS, split into these parts:

| Layer | Folder | What it does |
|---|---|---|
| Sources | `sources/` | Raw notes: articles, screenshots, files you drop in. These are the "originals". |
| Wiki | `wiki/` | Knowledge that has been boiled down: concepts, frameworks, procedures, linked to each other with `[[...]]`. |
| Memory | `memory/` | Living memory: what Naota knows about you and the business. |
| Agents / Workflows | `agents/`, `workflows/` | The layer that runs work (see [Agents and Workflows](07-agents-and-workflows.md)). |
| Skills | `skills/` | The master copy of each skill, one folder per skill at `skills/<slug>/SKILL.md`. Naota mirrors them into `.claude/skills` so Claude Code can load them natively (see [Skills](06-skills.md)). |
| Operating layer | `Naota/` | What chat creates: loops at `Naota/loops/<slug>.md`, Zalo rules per chat at `Naota/zalo/<slug>.md`, reminders at `Naota/reminders.json`, and the capability index `Naota/index.md` (built automatically from the files; do not edit it by hand). |
| Bullet journal | `00 - Dashboard/`, `01 - Daily Log/`, `02 - Weekly Log/`... | Where daily notes and tasks go; Dataview blocks read from here (see [Tasks and Dataview in notes](19-tasks-and-dataview.md)). |
| Cache area | `attachments/`, `inbox/` | Pictures and attachments; files sent over Telegram arrive in `inbox/telegram/`. **Both folders are caches and empty themselves over time**, so read the section about them below before leaving anything important there. |

The three layers that make a real "second brain" are **Sources + Wiki + Memory**:

- **Sources** keeps raw material that has not been worked on yet.
- **Wiki** is polished knowledge tied together in a network, which is exactly what Naota draws in the [Knowledge graph](03-knowledge-graph.md).
- **Memory** is the long-term memory that lets Naota "remember you".

The idea in one line: **Sources -> (INGEST) -> Wiki**. Knowledge builds up bit by bit and the brain grows thicker, instead of everything being worked out again for each question.

## Where brains are kept on disk

All brains sit inside one parent folder called `brains/`, with one subfolder per brain. On a local install that is `brains/` inside the Naota folder; on Docker/VPS it is `/brains` by default (mounted on its own so it can be backed up). You can move it with the `BRAINS_DIR` environment variable; see [.env configuration](16-env-configuration.md).

The first brain is called **Brain Default** and lives at `brains/Brain Default`.

`BRAIN_PATH` is a leftover from the days when Naota had only one brain, kept so old data can be moved into the new layout. Do not use it to choose the brain you work in.

## Where you meet it in Naota

The Second Brain has no single page of its own. It shows up in several places in the dashboard (default port `7777`). The left rail sorts pages into groups, and you open a group to see what is in it:

1. **The top bar, left corner**: the brain picker and 3 small buttons ➕ 🗑 📁. Here you make, choose and delete brains.
2. **The chat box** (the **Naota** screen, or the **Chat** page in the **Your brain** group): where you drop files to INGEST and say "remember this".
3. **The Memory page** (**Your brain** group): how many memories have been learned, the learn-now button, the Curator clean-up, and the block that syncs the brain to GitHub. See [Self-learning](22-self-learning.md).
4. **The Documents page** (**Your brain** group): look through, edit, upload and download every file in the brain. See [File manager](05-file-manager.md).
5. **The Repeating view** (**Jobs** group → **Tasks**, **Naota's tasks** tab, **Repeating**): where your loops are listed, for example one that has Naota digest sources on a schedule. See [Recurring jobs and reminders](08-recurring-jobs.md).
6. **The Preferences page** (**Setup** group): the **Look & brain** group, entry **Tidy up the brain**, for tidying the folders.

## Several brains in one Naota

You can keep separate brains, for example one for the business and one for your own learning. Each one is a complete second brain of its own: its own sources, wiki, memory, skills and agents.

The brain picker is in the left corner of the top bar, with 3 buttons next to it:

| Button | Label (point at it to see) | What it does |
|---|---|---|
| ➕ | Create a new brain in the brains folder | Makes a new second brain |
| 🗑 | Delete the selected brain (confirm by typing the exact name) | Moves the selected brain to the trash (kept 30 days) |
| 📁 | Pick a brain from any external folder | Uses a folder of `.md` notes that already exists on the machine |

The first brain is called **Brain Default**. It cannot be deleted while it is the default brain.

### Choosing the brain to work in

1. Click the brain picker in the left corner of the top bar.
2. Choose the brain you want. Each row shows the brain's name with its number of notes below (the `.md` notes Naota counted). When the count reaches the counting limit (5000), a `+` is added, meaning "at least this many" rather than the exact total. On a computer the list drops down under the button; on a phone it slides up from the bottom. A long list gets a search box.
3. The whole of Naota (chat, graph, memory, agents) moves to that brain straight away, without reloading the page.

### Putting your brains in order

1. Open the brain picker and press **Change order**.
2. Drag a row by its handle (the two-way arrow at its start), or press the up / down arrow at its end.
3. Press **Done**. The order is saved on the Naota server, so your phone and your computer show the same list.

Until you set an order, brains are sorted by their shown name, with numbers compared by value: "2-..." comes before "10-...". A brain made after you set an order goes to the bottom of the list.

### Making a new brain

1. Click the ➕ button beside the brain picker.
2. Type a name when asked ("Name for the new brain") and confirm.
3. Naota makes a new subfolder in `brains/` with the standard layout already in place (sources, agents, workflows, memory, skills, wiki, attachments and the bullet journal folders) and switches to it at once.

For safety, special characters are taken out of the name (`: * ? " < > |`), dots at the start and end are removed, and it is cut to no more than 60 characters.

### Using a note folder you already have (external folder)

If you already keep `.md` notes somewhere on the computer (an Obsidian vault, for example):

1. Click the 📁 button.
2. Choose the folder that contains the `.md` files.
3. Naota uses that folder as a brain. An external folder is only "pointed at": the 🗑 button will not delete it from disk, it only takes it off the list.

Naota keeps the list of external folders tidy itself. An entry whose path overlaps a real brain, or that points at a folder that no longer exists on disk, drops out of the menu by itself. When Naota cannot check (because the server had a hiccup), it keeps the entry, so nothing is removed by mistake.

### Deleting a brain (into the trash, kept 30 days)

Deleting a brain does **not lose it for good**. Naota moves the whole folder into a local trash and only clears it after 30 days. Naota also writes a "tombstone" so the deletion reaches every machine that syncs with this one, and if GitHub backup is on, the deletion is pushed to the remote straight away rather than at the next round.

1. Select the brain you want to delete in the brain picker.
2. Click the 🗑 button.
3. The box that opens says clearly that the brain will go to the TRASH (kept 30 days, then deleted for good) and that the deletion will SYNC to every other machine. You must **type the brain's name EXACTLY** to confirm.
4. Type it right, and the brain goes to the trash, Naota switches back to Brain Default, and a message says the brain was deleted (moved to the 30-day trash, deletion synced to other machines). Type it wrong, and you get "the name does not match, deletion cancelled".

The trash is the `brain-trash` folder in Naota's state folder (`NAOTA_STATE_DIR`; a local install uses the `server/` folder, Docker uses the state volume). Each deletion makes a subfolder named like `Brain name__20260729-153012`. Trash older than 30 days is cleared each time the brain syncs with GitHub.

The brain that is the **default** (Brain Default on a fresh install) cannot be deleted. To delete it, make another brain the default first, then delete it like any other.

For an external folder (📁), 🗑 works quite differently. It asks whether to take the external folder off the list, explaining that it only removes it from the brain menu and does NOT delete anything on disk, then removes just that entry. The data on disk stays as it is.

### Tidying a brain's folder layout

If a brain still has the old layout (notes in `Naota/agents`, `Memory` with a capital letter, skills in `.claude/skills`), you can turn it into the standard flat layout:

1. Go to **Preferences** (**Setup** group in the rail).
2. Open the **Look & brain** group and scroll to **Tidy up the brain**.
3. Click **Bring the selected brain up to standard** and confirm. The box explains that it moves `Naota/agents`→`agents`, `Naota/workflows`→`workflows`, `Memory`→`memory`, with a git backup.

It is safe: it only moves a folder when the destination does not exist yet, and it never overwrites. It folds `Naota/agents` into `agents/`, `Naota/workflows` into `workflows/`, `Memory` into `memory/`, and moves old skills from `.claude/skills` into `skills/` (switched-off skills included, so skills you turned off stay off).

## `attachments/` and `inbox/` are a cache, not storage

If you do not know this rule in advance, it is the one most likely to cost you data. Naota treats these two folders as a **cache**: things passing through, not knowledge.

- Files in these two folders older than **30 days** are cleared automatically. If their total size goes over the **300MB** limit, Naota clears the oldest first until it is back under.
- `.md` notes that happen to be in these folders are left alone and never cleared.
- Naota checks every 6 hours. The temporary staging folder (where a file you just pasted into the chat box arrives) has its own, shorter limit: **3 days**.
- Both folders are **outside the brain's git**, so they are not part of the GitHub backup and do not swell the repo's history.
- An image that has expired, when it comes up again in a conversation, shows as a grey dashed box saying **"Image expired"** instead of a broken picture.
- To stop the automatic clearing altogether, set `enabled: false` under the `media` key in `settings.json`. The day and size limits are set there too.

What this means in practice: put documents you want to keep into `sources/` or `wiki/`, and do not leave them in `attachments/` or `inbox/`. More in [File manager](05-file-manager.md).

## Long-term memory: how Naota "remembers you"

The living memory is in `memory/` inside the selected brain, and has:

- `memory/MEMORY.md`: the index, one line per memory. This file is loaded before every question, so Naota always starts with a basic memory of you.
- `memory/facts/*.md`: the details of each memory, one file per fact.
- `memory/conversations/YYYY-MM-DD.md`: raw conversation logs, the material Naota learns from.

Naota puts memories into 4 kinds: about you (`user`), how you like to work (`preference`), facts about the business (`business`), and decisions already made (`decision`).

### The MEMORY.md index has a size limit

Because `MEMORY.md` is loaded into **every** chat turn, it is limited to about **20,000 characters** (change this with the `NAOTA_MEMORY_INDEX_MAX` environment variable). When a growing brain goes past the limit, Naota shrinks it step by step, trying hard to keep every memory listed:

1. Cut each line's description to 100 characters, then to 60.
2. Keep only the title and the file path, without the description.
3. Only as the last step, leave lines out; when it does, Naota says how many memories are not listed and where to read the rest in `memory/facts/`.

So no memory is lost; the index just shows them more briefly. The full details stay in `memory/facts/`, and Naota can read them whenever it needs.

### Secrets are hidden before conversation logs are written

Before writing to `memory/conversations/`, Naota hides anything that looks like a secret you may have pasted into the chat: API keys (`sk-`, `xai-`, `gsk_`, `hf_`, `tvly-`), GitHub tokens (`ghp_`, `gho_`, `github_pat_`), Google keys (`AIza`), JWTs, Telegram bot tokens, the `Authorization` header, and passwords inside database connection strings. They are replaced with a shortened form like `sk-abc...wxyz` or `***`.

Also, a message longer than 4,000 characters has its middle removed (the first 2,800 and the last 1,000 characters are kept), with a line saying how much was taken out, so the log does not grow huge.

Two more things to know:

- Chats over **Telegram** are written to `memory/conversations/` too, the same as web chats, and also feed self-learning. See [The Telegram channel](11-telegram.md).
- The `memory/conversations/` folder is in the brain's `.gitignore`, so raw logs do **not** go into the GitHub backup. Git only keeps the boiled-down knowledge: `facts/`, `wiki/`, `skills/`, `MEMORY.md`.

### Seeing how many memories there are

The number of memories is on the **Numbers** line of the **Memory** page (**Your brain** group), looking like `Numbers · Remembered: 87 · Wiki: 42 · MEMORY.md: 18363B ...`. "Remembered" is exactly the number of files in `memory/facts/` of the selected brain; switch brains and the number changes with it.

The old "LONG-TERM MEMORY" widget in the chat column has been removed. Everything about learning and memory is now on the Memory page.

### Telling Naota to remember something

In the chat, just say it:

- "remember this"
- "make a note that ..."

When you use those words, Naota must create a new memory at once: it writes a file in `memory/facts/` and adds a line to `MEMORY.md`. For example, "Remember this: my shop is closed on Sundays" is saved as a `business` fact.

Naota only keeps things that last and are worth remembering. It skips passing details and does not make a second copy of something it already knows (a repeat updates the existing file).

### Learning from conversations (the consolidation loop)

This loop is what makes Naota smarter over time. It reads recent conversations again, pulls out new facts, merges repeats, drops memories that are no longer true, and **boils reusable ideas down into the Wiki**.

The loop now runs by itself at the server level after each chat turn (after a short delay), through a separate learning process that can only read; what gets written is decided by trusted code, not by the AI. It is on by default.

The important part: Naota keeps two things apart. Facts about you and the business go into `memory/facts/`. Reusable ideas, frameworks and procedures are turned into Wiki pages (with `[[wikilink]]`). Each has its own place, which is how the knowledge graph grows instead of getting mixed up with personal notes.

Switching it on and off, choosing how it writes, choosing what to learn, learning right now, seeing "what Naota taught itself", and undoing one learning run all happen on the **Memory** page. See [Self-learning](22-self-learning.md).

## INGEST: turning documents into knowledge

INGEST turns a raw file (an article, a screenshot, a note) into a source in `sources/`, and from there boils it down into the Wiki. Naota summarises it, picks out the insights, writes the Wiki, and may suggest tasks.

### Step by step

1. Open the chat box (the **Naota** screen or the **Chat** page).
2. Drop a file into the chat input (drag and drop; the drop zone says "📎 Drop files here → they go into Sources"), or click the paperclip button next to the input (tooltip "Add a picture, some text or a document → Naota keeps it in Sources"). Pictures and text files both work. The file uploads and waits in the staging area.
3. By default Naota **just reads the file and answers**, without saving it anywhere. If a quick summary is all you want, ask your question as usual.
4. To have Naota save and digest it, put one of these phrases in your message: **"save to source"**, **"ingest"**, or **"write to the second brain"**.
5. Naota then:
   - For a text file: reads all of it and makes a clean `.md` file in `sources/` with source frontmatter.
   - For a picture: reads it and describes what is in it, makes the `.md` in `sources/`, moves the original picture into `attachments/` and embeds it back in the note.
6. From that source, Naota pulls out insights and updates the Wiki, and may suggest tasks if the document points to work that needs doing.

Keep the cache rule in mind: the original picture in `attachments/` expires after 30 days, but the `.md` in `sources/` stays for good. That is exactly why you should ingest rather than just drop a file and leave it.

### Having Naota work through a pile of sources on a schedule

If unprocessed sources have piled up, you can give Naota a **loop** that runs in the background. Loops are made by asking in the chat:

1. Tell Naota what to do and how often, for example: "Every 60 minutes read 1 unprocessed source in sources and propose the Wiki page to create". The shortest cycle is 5 minutes.
2. Naota writes the loop file itself. A new loop starts switched off, at the default level **Can do everything**. For a lighter one, add "drafts only" (**Drafts only**) or "suggest only" (**Suggest only**).
3. Open the **Jobs** group → **Tasks**, the **Repeating** view on **Naota's tasks**. Click the job's name, read it once, then turn its switch **On**.

What each permission level does, switching loops on and off, reading the log and safety tips: [Recurring jobs and reminders](08-recurring-jobs.md).

## Asking the Wiki: find first, then read

When you ask about something already in the brain ("what does the wiki say about pricing", "compare these two frameworks"), Naota no longer reads all of `wiki/index.md` and then every page in full. It uses the `naota_wiki` tool to fetch only the passages it needs, so each question costs far fewer tokens once the Wiki is large.

Nothing needs switching on. On the first question, Naota indexes every note in `wiki/` and `sources/`; after that it only reads files that changed.

The tool does three things:

- **Search** (`op=search`): gives the best matching passages, with Wiki pages ahead of sources, plus the pages connected to them by `[[link]]`. Typing without Vietnamese accents still finds words that have them.
- **Read** (`op=read`): one passage with the text around it, or just one section of a page (as in `[[Page#Section]]`). For a long page where no section is named, Naota gets its outline to choose from instead of the whole page.
- **Map** (`op=map`): an overview of about 1,500 characters with page counts, the most linked pages, folders, orphan pages and broken links.

Every answer from the tool has a size limit (6,000 characters by default for search, 8,000 for read). When the limit is reached, the best match is always kept, and whatever was cut is named with how many characters it would take to get all of it, so Naota knows what it is missing.

The index is kept in Naota's state folder (the file `wiki_recall.db`), not in the brain. If you delete that file, Naota builds it again on the next question. To turn the tool off completely, set `NAOTA_WIKI_RECALL=0` in `.env` and restart; Naota then goes back to reading `wiki/index.md` as before. Bots that talk to customers do not see this tool.

## Checking the Wiki (LINT)

Once the Wiki has grown, check it every so often. LINT only **reads and lists problems**; it never changes anything, so it is very safe.

The old separate "LINT Wiki" button is gone. LINT now runs as part of the **Regular tidy-up** on the **Memory** page (**Your brain** group), which the screen describes as: clean the index, LINT the Wiki (suggestions only), compact MEMORY.md. Nothing is deleted.

1. Open **Memory** in the **Your brain** group of the rail.
2. Click **🧹 Tidy up now** to run it once right away. The button changes to "Tidying up...".
3. Or click the status button under **Regular tidy-up** to switch it from "○ Off" to "● On", then click **💾 Save these settings** so Naota runs it regularly (the Curator is off by default and, when on, runs every 24 hours).

The result changes nothing. It is written into the **What it learned** block as "Wiki LINT (suggestions, nothing changed)". It looks for pages that repeat each other, pages nothing links to (orphans), broken `[[...]]` links, contradictions not yet resolved, and thin areas of knowledge (gaps). Read the list and decide yourself what to fix; do not let Naota fix it all in one go. For a quick look at orphan pages and broken links without a full run, ask Naota for the "wiki map" (the `naota_wiki` tool, op=map).

## Where to do what

| You want to | Go to | Click |
|---|---|---|
| Change the brain you work in | Top bar, left corner | The brain picker (`🧠 Brain name · note count`) |
| Make a new brain | Top bar, left corner | ➕ |
| Delete a brain (30-day trash) | Top bar, left corner | 🗑, then type the brain's exact name |
| Use an Obsidian vault you already have | Top bar, left corner | 📁 |
| Take an external folder off the menu | Select the external folder, then click | 🗑 (the disk is not touched) |
| See how many memories and Wiki pages there are | Your brain group → Memory | Read the **Numbers** line |
| Run one learning pass now | Your brain group → Memory | **▶ Learn right now** |
| Check the Wiki | Your brain group → Memory | **🧹 Tidy up now** |
| Undo the last learning run | Your brain group → Memory | **↶ Undo the latest learning pass** |
| Back the brain up to GitHub | Your brain group → Memory | The **⇅ Sync NAOTA with GitHub (two-way)** block |
| Look through or edit the brain's files | Your brain group → Documents | The folder tree on the left |
| Give Naota a loop that digests sources | Ask in the chat, then Jobs group → Tasks, **Repeating** | Its switch, to turn it on |
| Tidy the brain's folders | Setup group → Preferences | **Bring the selected brain up to standard** |

## Tips

- **Keep separate brains for separate purposes.** One brain for the business and one for personal use keeps the knowledge graph and the memory clean and less noisy.
- **Say "remember this" for things that last.** Your product niche, your main sales channel, pricing decisions. Leave out passing things (a busy day, a message just sent); Naota skips those anyway.
- **Digesting a document needs you to ask.** Dropping a file in does not save it; add "save to source" or "ingest". With an ordinary question, Naota reads it and moves on.
- **Memory goes wherever the folder goes.** When you change computers or move to a VPS, point Naota at the right brain folder and every memory and Wiki page is still there.
- **Do not set up git yourself to sync.** Naota already has the **⇅ Sync NAOTA with GitHub (two-way)** block on the Memory page: it pushes the whole brains folder to a private repo and pulls changes made on another machine. Step by step in [Backing the brain up to GitHub](18-github-backup.md).
- **See your knowledge as a picture** in the [Knowledge graph](03-knowledge-graph.md): each source and Wiki page is a dot, and `[[...]]` links are the lines between them.

## When something seems wrong

- **The "LONG-TERM MEMORY" section or the "Learn from conversation now" button is gone from the chat column.** That widget was removed. Everything about learning and memory is now on the **Memory** page (**Your brain** group): the memory count on the **Numbers** line, and learning on demand with **▶ Learn right now**.
- **The memory count is still 0 after lots of chatting.** A memory is only written when something lasting and worth remembering comes up, when you say "remember this", or after a learning pass. Small talk makes no memories. On the Memory page, also check that self-learning is on and that the write mode is **Write directly**.
- **A file you dropped never shows up in Sources.** That is intended: just reading is the default. Include "save to source" or "ingest" in your message for Naota to make the `.md` in `sources/`.
- **Old pictures in a conversation have become a grey "Image expired" box.** That is intended: `attachments/` is a cache and pictures older than 30 days are cleared. Whatever was put into an `.md` in `sources/` when you ingested it is still there.
- **You deleted the wrong brain.** It is not gone yet: the folder is in `brain-trash` in Naota's state folder, named like `Brain name__20260729-153012`, and kept for 30 days. The safe way back: click ➕ and make the brain again with **exactly the same name as before** (this removes the tombstone, so syncing does not delete it again), then copy what is in the trash into that folder.
- **A brain says its layout is not standard.** Go to Preferences, the Look & brain group, the Tidy up the brain entry, and click **Bring the selected brain up to standard** so Naota tidies the folders.
- **Memories did not come with you to a new computer.** Check that you pointed at the right brain folder, the one that contains `memory/`. Memory lives in the folder, not in your account. To keep two machines matched automatically, switch on GitHub sync; see [Backing the brain up to GitHub](18-github-backup.md).
- **After a GitHub backup, conversation logs and pictures are missing.** That is intended: `memory/conversations/`, `attachments/` and `inbox/` are all outside the brain's git. The backup only keeps boiled-down knowledge.

## See also

- [Self-learning](22-self-learning.md) - switching self-learning on and off, write modes, the Curator, undoing a learning run.
- [File manager](05-file-manager.md) - looking through and editing brain files directly, and more on the cache.
- [Backing the brain up to GitHub](18-github-backup.md) - two-way sync of every brain between machines.
- [Knowledge graph](03-knowledge-graph.md) - seeing Sources and Wiki as a network.
- [Skills](06-skills.md) - skills kept in the brain's `skills/`.
- [Agents and Workflows](07-agents-and-workflows.md) - the layer in `agents/` and `workflows/` that runs work.
- [Recurring jobs and reminders](08-recurring-jobs.md) - giving Naota a loop that digests sources on a schedule.
- [Tasks and Dataview in notes](19-tasks-and-dataview.md) - the bullet journal folders inside the brain.
- [.env configuration](16-env-configuration.md) - the `BRAINS_DIR`, `NAOTA_STATE_DIR` and `NAOTA_MEMORY_INDEX_MAX` variables.
