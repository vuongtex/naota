# Tasks and Dataview inside notes

*[Tiếng Việt](../19-task-va-dataview.md) · **English***

Your notes in Naota can hold two useful things:

- **To-do boxes.** A line that starts with `- [ ]` is a task. Click the box to tick it. Naota saves the file for you.
- **Live lists.** A ` ```dataview ` block is a small question about your notes. Naota answers it on the spot. For example: "show every task that is not done yet".

If you know Obsidian, these come from its **Tasks** and **Dataview** plugins. Naota has its own small version of both. You do not need Obsidian or any plugin.

## 1. To-do boxes

### How to write a task

Use normal markdown:

```markdown
- [ ] Send the invoice to the supplier
- [x] Confirm the Friday delivery
```

`[ ]` is an empty box. `[x]` is a ticked box.

### Click to tick

Click a box. Three things happen:

- the tick appears;
- the text gets a line through it;
- **the file is saved right away.** You do not have to press a Save button.

### Where you can tick

| Place | Can you tick? |
|---|---|
| **Documents** page (in the **Your brain** group of the left rail), with the note open in **Edit** view | Yes, and it saves |
| A file you open from chat, by clicking a file link in an answer | Yes, and it saves |
| The results of a dataview block (part 2) | Yes. The change goes into the file the task comes from. |
| A chat message | No. You can see the boxes, but chat text is not a file, so there is nothing to save. |

In the **Raw text** view you see the raw text. There you change `[ ]` to `[x]` by hand.

### Quick typing with the pop-up menu

In **Edit** view, Naota helps you type tasks:

1. At the start of a line, type `- [ ]` and press space. The line becomes a real task. In a bullet list, `[ ]` and a space is enough.
2. Put the cursor at the end of a task line and press space. A menu with 6 choices opens:
   - 📅 due date, ⏳ scheduled date, 🛫 start date;
   - three priority levels: ⏫ 🔼 🔽.
3. Pick a date choice. A second menu opens: **Today**, **Tomorrow's date**, **Saturday (weekend)**, **Monday (next week)** or **Choose a day…** (this one opens a calendar).
4. Naota writes the date into the line, for example `📅 2026-07-28`.

Use the up and down arrows and Enter, or the mouse. Esc closes the menu. If you just keep typing, the menu goes away on its own.

### Dates and priority

Naota reads small emoji signs inside the task text. They are the same signs the Obsidian Tasks plugin uses.

| Sign | Meaning | Example |
|---|---|---|
| 📅 | Due date | `- [ ] Send the monthly report 📅 2026-09-05` |
| ⏳ | Scheduled date | `- [ ] Write the newsletter ⏳ 2026-09-02` |
| 🛫 | Start date | `- [ ] Year-end sale 🛫 2026-11-20` |
| ✅ | Done date | Naota adds it when you tick |
| 🔺 ⏫ 🔼 🔽 ⏬ | Priority, highest first | `- [ ] Answer the refund request ⏫` |

What happens when you tick:

- **The task has a date sign** (📅, ⏳, 🛫 or 🔁): Naota adds today's done date, like `✅ 2026-07-28`. If you untick, the ✅ date goes away.
- **The task has no sign**: only `[ ]` turns into `[x]`. Naota adds nothing else.

In the results of a dataview block, a task whose 📅 date has passed gets a red badge.

## 2. Dataview blocks: ask your notes a question

### How a block looks

Put a code block of type `dataview` anywhere in a note:

````markdown
```dataview
TASK FROM "05 - Work" WHERE !completed
```
````

Open the note in Naota and the code is gone. In its place you see the answer. This one lists every unfinished task in the `05 - Work` folder, grouped by file. You can tick them right there.

Naota can also put a block like this into a chat answer.

From here on, the examples show only the text that goes **inside** the block.

### Three kinds of question

| First word | What you get |
|---|---|
| `TASK` | Task lines (`- [ ]` and `- [x]`), grouped by file, with boxes you can click |
| `LIST` | A list of notes, one link per line. Click a link to open the note. |
| `TABLE` | A table, one row per note. Columns come from the note's frontmatter or file details. |

After the first word you can add, in this order: `FROM`, `WHERE`, `SORT`, `LIMIT`. All of them are optional.

### FROM: where to look

```text
TASK FROM "02 - Weekly Log"
```

- `"folder"` looks in that folder and its subfolders.
- `#tag` looks at notes with that tag (in the frontmatter or as `#tag` in the text).
- Mix them: `FROM "05 - Work" OR #project`. Put `-` or `!` in front to leave something out: `FROM "notes" AND -#archive`.
- No `FROM` means the whole brain.

### WHERE: keep only what matches

```text
TASK WHERE !completed AND due <= date(tomorrow)
```

Fields you can use with `TASK`:

- `completed`: ticked or not;
- `text`: the words of the task;
- `due`, `scheduled`, `start`, `done`: dates like `2026-08-01`;
- `priority`: 0 is the highest, 3 is normal, 5 is the lowest;
- `tags`, `file.name`, `file.folder`.

With `LIST` and `TABLE`, use the frontmatter field names of your notes as they are (`status`, `type` and so on). You also get `tags`, `file.name`, `file.folder` and `file.mtime`.

Ways to compare and combine:

- `=`, `!=`, `>`, `<`, `>=`, `<=`. Dates compare correctly because they are all written `YYYY-MM-DD`.
- Dates: `date(today)`, `date(tomorrow)`, `date(yesterday)`, `date("2026-12-31")`.
- `contains(text, "customer")` is true when the text holds that word. `contains(tags, "#sales")` is true when the tag list holds that tag.
- `AND`, `OR`, `!` and brackets `( )`.

### SORT and LIMIT: order and count

```text
TASK WHERE !completed SORT priority ASC LIMIT 5
```

- `SORT field ASC` goes from small to big. This is the default. `DESC` goes from big to small.
- `LIMIT n` shows at most n results.

### TABLE columns

```text
TABLE type AS "Type", file.mtime AS "Edited"
FROM #client
SORT file.name ASC
```

- Put commas between columns. `AS "Name"` gives a column a nicer title.
- The first column is always a link to the note. Write `TABLE WITHOUT ID ...` if you do not want it.

### Ticking inside the results

The boxes in `TASK` results work like the ones in a note. When you tick, Naota writes into **the file that holds the task**, even if you are looking at another note.

Naota is careful here. Maybe that file changed a moment ago and the line moved. Then Naota finds the line again by its words. If it is not sure, it shows "The file has changed - reload, then tick it again" and **writes nothing**. Reload the page and tick again.

### Examples you can copy

Late tasks, the oldest due date first:

```text
TASK FROM "05 - Work" WHERE !completed AND due < date(today) SORT due ASC
```

Open projects (not closed, not archived), nearest deadline first:

```text
TABLE status AS "Stage", owner AS "Owner"
FROM "03 - Projects" AND -#archive
WHERE status != "closed"
SORT deadline ASC
```

Every note about one customer:

```text
LIST WHERE contains(file.name, "Anh Minh") OR contains(tags, "#anh-minh")
```

Open tasks from the daily log, earliest due date first, 15 at most:

```text
TASK FROM "01 - Daily Log" WHERE !completed SORT due ASC LIMIT 15
```

### Tasks blocks: the Obsidian Tasks way of asking

Already know how the Obsidian Tasks plugin asks questions? Use a ` ```tasks ` block instead:

````markdown
```tasks
not done
due before tomorrow
priority is above medium
sort by priority
limit 15
```
````

One condition per line. A task must pass every line to show up. Naota understands these lines:

- `done` and `not done`;
- `due`, `scheduled`, `starts`, `done` or `created`, then `before`, `after` or `on`, then `today`, `tomorrow`, `yesterday` or a date `YYYY-MM-DD`. `due today` works too. `happens` is read as roughly `due`.
- `has due date` and `no due date`. The same works for scheduled, start, done and created.
- `description includes <text>` and `description does not include <text>`;
- `path includes <text>` and `path does not include <text>`;
- `tag includes #x` and `tags do not include #x`;
- `priority is high`, `priority is above medium`, `priority is below low` and so on. Levels: highest, high, medium, low, lowest, none.
- `sort by due` (or priority, description, path and others), with `reverse` at the end to flip it;
- `limit N` or `limit to N tasks`.

`group by`, `hide`, `show`, `short mode` and `explain` are quietly ignored. They do not change which tasks show up.

A line Naota does not know (like `filter by function`) gets a warning that names the line. The other lines still run.

### The "+ Task" button

Every block that lists tasks (` ```tasks ` or `TASK`) has a **+ Task** button in its top right corner.

1. Click **+ Task**.
2. Type the task. Pick a due date if you want one.
3. Press Enter or click **Add**.

The task goes into the file **`Task Inbox.md`** in the brain's dashboard folder. If you picked a date, it gets `📅` and the date. Every block on the page updates at once.

Think of Task Inbox as a tray. Drop tasks there fast. Later, move them to the right daily or weekly note.

Good to know:

- `Task Inbox.md` is only made **the first time you click "+ Task"**. If you never click it, the file never exists.
- Naota **looks for** the dashboard folder. Any top-level folder named `dashboard` works, in any upper or lower case, with or without a number in front: `00 - Dashboard`, `01 - dashboard`, `02_Dashboard`. If there is none, Naota makes `00 - Dashboard`.

### The Dashboard note in a new brain

Every new brain comes with a `00 - Dashboard` folder. Inside is a starter note, `Dashboard.md`. It has task blocks for four groups: late, today, coming up, and no date.

An older brain without this folder shows a create button in the vault-structure banner. Naota only writes starter files that are missing. It never writes over your changes.

`Task Inbox.md` is **not** a starter file. If an older brain has one and you do not need it, delete it. Naota will not make it again unless you click "+ Task".

### What does not work yet

This is a light version. It covers the parts people use most. These are missing:

- `dataviewjs` blocks (blocks with JavaScript code). You see a clear note instead of a blank space.
- `FLATTEN`, free `GROUP BY` (TASK already groups by file) and `dur(...)` for adding or taking away time.
- A `[[link]]` as the place to look in `FROM`.

If your question uses something unsupported, the block shows an error together with your question as you wrote it. You can fix it and try again. The page never breaks.

### Speed

Naota keeps dataview fast, even with many notes:

- **It gets ready early.** When the server starts, it reads every brain in the background. The first time you open a dashboard, you do not wait.
- **It only re-reads what changed.** The list of notes stays in memory. On each request, Naota reads again only the files whose time or size changed. With thousands of notes, the first request after a restart is a bit slow. After that, a request takes a few hundredths of a second.
- **It sends nothing when nothing changed.** The server answers "no change" (ETag and 304), and the browser keeps its copy.
- **FROM makes it faster.** `FROM "folder"` looks only in that folder. So **name a folder** when you can. For your logs, `FROM "01 - Daily Log" OR "02 - Weekly Log" OR "03 - Monthly Log" OR "04 - Future Log"` is much quicker than the whole brain. A `FROM` with only a `#tag` still looks everywhere, because a tag can be in any note.

Limits:

- Up to **20,000 notes** per brain. Files bigger than 1 MB are skipped. So are hidden folders such as `.git`, `.obsidian` and `.trash`.
- The browser keeps an answer for about **15 seconds**. Just changed a note and the block still shows old results? Wait a few seconds and open the note again. Ticking a box shows up at once.
- A task line inside a code block in another note (sample code with `- [ ]` in it) is never counted.

## Fixing problems

- **Clicking a box does nothing.** Check that the note is in **Edit** view, not **Raw text**. In chat, boxes cannot be clicked on purpose. Still stuck? Your server may be old. Update Naota, then reload the page with Ctrl+Shift+R.
- **A block says "Fetching the data…" forever.** The server is too old and lacks `/files/mdindex`. Update Naota and restart the server.
- **No results, but the tasks are there.** Check `FROM`. A folder name must match exactly, with accents and the number in front (`"05 - Việc"`, not `"Việc"`). A tag needs its `#`.
- **"The file has changed - reload, then tick it again".** You or Naota just edited that file somewhere else. Reload the page, then tick again.

More to read: [File manager](05-file-manager.md) (open and edit notes), [Second Brain: memory, Wiki, INGEST](13-second-brain.md) (how a brain is laid out), [Troubleshooting and FAQ](17-troubleshooting.md).
