# Tasks and Dataview inside notes

*[Tiếng Việt](../19-task-va-dataview.md) · **English***

Notes in a Naota brain behave much like notes in Obsidian. A `- [ ]` checkbox in a note **can be clicked and saves itself**, and a ` ```dataview ` block **really runs** in the dashboard, showing lists of tasks, lists of notes and summary tables drawn from the whole brain. The ideas come from two popular Obsidian plugins, **Tasks** and **Dataview**. Naota has its own compact version of both, so you do not need Obsidian or any plugin.

## 1. Checkboxes you can click

### The idea

In a markdown file, a task is written with the usual syntax:

```markdown
- [ ] Send the invoice to the supplier
- [x] Confirm the Friday delivery
```

These boxes used to be decoration only. To tick one you had to switch to Source mode and change `[ ]` to `[x]` by hand. Now a click is all it takes: the tick shows, the text gets a line through it, and **the file is saved on the spot**. No 💾 Save button is needed.

### Where ticking works

- **The Files page** (the **Brain** group of the left rail): open an `.md` file and stay in **Edit** mode, which is the rendered view and the default. A click on a box ticks it and saves.
- **The file editor you open from chat** (by clicking a file link in one of Naota's answers): same behaviour, ticking saves.
- **Inside a chat message**: boxes are shown but cannot be clicked. Chat text does not belong to any file, so there is nowhere to save the change.
- **In the results of a dataview block**: boxes can be clicked, and the change is written straight into the file the task comes from (see part 2).

### Fast task typing with the suggestion menu (a lighter take on Obsidian)

In a note's **Edit** mode, Naota offers suggestions similar to the Obsidian Tasks plugin, trimmed so they do not get in the way:

1. At the start of a line, type `- [ ]` and **press space**. The line turns into a real task with a box. Inside a bullet list, `[ ]` followed by space is enough.
2. With the cursor **at the end of a task line**, press space to open a menu of 6 items: 📅 due date, ⏳ scheduled date, 🛫 start date, and the 3 priority levels ⏫🔼🔽.
3. Pick a date item and a second menu appears: **Today / Tomorrow / This weekend / Next week / Pick a date…** (the last opens a calendar). Naota then writes something like `📅 2026-07-28` into the line, in the exact obsidian-tasks format, so every query block can read it.

Move through the menu with the up and down arrows and Enter, or use the mouse. Esc closes it. If you just keep typing, the menu goes away by itself and never blocks your writing.

### Date and priority markers (the Tasks plugin way)

Naota reads the same emoji markers as the obsidian-tasks plugin, placed inside the task text:

| Marker | Stands for | Example |
|---|---|---|
| 📅 | Due date | `- [ ] Send the monthly report 📅 2026-09-05` |
| ⏳ | Scheduled date | `- [ ] Write the newsletter ⏳ 2026-09-02` |
| 🛫 | Start date | `- [ ] Year-end sale 🛫 2026-11-20` |
| ✅ | Date it was finished | written for you when you tick the box |
| 🔺 ⏫ 🔼 🔽 ⏬ | Priority, from highest to lowest | `- [ ] Answer the refund request ⏫` |

Two things happen on their own, just as in the Tasks plugin:

- When you tick a task that **has a date marker** (📅/⏳/🛫/🔁), `✅ 2026-07-28` (the current date) is added to it. Unticking takes the ✅ date away again.
- When you tick a plain checklist line with no markers, only `[ ]` changes to `[x]`. **Nothing else** is added to your text.

A task whose 📅 date has passed gets a red badge in dataview results, so it stands out.

## 2. The dataview block: asking your notes questions like a database

### The idea

Put a code block with the language `dataview` into any note:

````markdown
```dataview
TASK FROM "05 - Work" WHERE !completed
```
````

Open that note in Naota (or let Naota put such a block into a chat answer) and you no longer see code. The block **runs a real query** over every `.md` note of the selected brain and shows the answer: here, every unfinished task in the `05 - Work` folder, grouped by file, each with a box you can tick.

There are three kinds of query:

- `TASK` - shows `- [ ]` / `- [x]` task lines, grouped by file, with working boxes.
- `LIST` - shows notes, one link per line. Clicking a link opens the note.
- `TABLE` - shows a table with one row per note. The columns come from frontmatter or from file details.

### Clauses you can use

They follow the usual Dataview order: the query kind on the first line, then, if you need them, `FROM`, `WHERE`, `SORT` and `LIMIT`.

**FROM picks where to look:**

````markdown
```dataview
TASK FROM "02 - Weekly Log"
```
````

- `"folder"` - only notes inside that folder, its subfolders included.
- `#tag` - only notes that carry the tag, in frontmatter or written as `#tag` in the text.
- You can combine them: `FROM "05 - Work" OR #project`, `FROM "notes" AND -#archive` (a `-` or `!` in front means "leave out").
- Without `FROM`, the whole brain is searched.

**WHERE keeps only what matches:**

````markdown
```dataview
TASK WHERE !completed AND due <= date(tomorrow)
```
````

- For `TASK` these fields exist: `completed` (ticked or not), `text` (what the task says), `due`, `scheduled`, `start`, `done` (dates such as `2026-08-01`), `priority` (0 is highest, 3 is normal, 5 is lowest), `tags`, `file.name`, `file.folder`.
- For `LIST` and `TABLE`, use the names of the note's frontmatter fields as they are (`status`, `type`...), plus `tags`, `file.name`, `file.folder`, `file.mtime`.
- Comparisons: `=`, `!=`, `>`, `<`, `>=`, `<=`. Dates compare correctly because they all use the `YYYY-MM-DD` form.
- Date helpers: `date(today)`, `date(tomorrow)`, `date(yesterday)`, `date("2026-12-31")`.
- `contains(text, "customer")` checks whether a piece of text contains another; `contains(tags, "#sales")` checks whether a list contains an item.
- Mix `AND`, `OR`, `!` and brackets `( )` as you like.

**SORT and LIMIT put the results in order:**

````markdown
```dataview
TASK WHERE !completed SORT priority ASC LIMIT 5
```
````

- `SORT field ASC` sorts upwards (the default); `DESC` sorts downwards.
- `LIMIT n` shows no more than n results.

**Choosing columns in a TABLE:**

````markdown
```dataview
TABLE type AS "Type", file.mtime AS "Edited"
FROM #client
SORT file.name ASC
```
````

- Separate columns with commas, and add `AS "Column name"` for a friendlier heading.
- The first column is always a link to the file. To remove it, write `TABLE WITHOUT ID ...`.

### Ticking tasks inside the results

`TASK` results have boxes just like the note itself. When you tick one, Naota writes the change directly into the **file the task line lives in**, even if you are looking at a different summary note. There is a safety check: if that file was edited a moment ago and the line has moved, Naota finds the right line again by its text. If it cannot be certain, it shows "The file changed" and **does not write anything by guesswork**. Reload the page and tick again.

### Ready-made examples

Tasks that are overdue, most urgent first:

````markdown
```dataview
TASK FROM "05 - Work" WHERE !completed AND due < date(today) SORT due ASC
```
````

Projects that are not closed and not archived, nearest deadline first:

````markdown
```dataview
TABLE status AS "Stage", owner AS "Owner"
FROM "03 - Projects" AND -#archive
WHERE status != "closed"
SORT deadline ASC
```
````

Every note that mentions one customer:

````markdown
```dataview
LIST WHERE contains(file.name, "Anh Minh") OR contains(tags, "#anh-minh")
```
````

Open tasks from the daily journal, earliest due date first, 15 at most:

````markdown
```dataview
TASK FROM "01 - Daily Log" WHERE !completed SORT due ASC LIMIT 15
```
````

### The ```tasks block, in the Tasks plugin's own language

If you already know the obsidian-tasks syntax, you can keep using it. Naota also understands the ` ```tasks ` block:

````markdown
```tasks
not done
due before tomorrow
priority is above medium
sort by priority
limit 15
```
````

Each line is one condition, and all lines must hold at once, the same as in the original plugin. These lines are understood:

- `done`, or its opposite `not done`
- `due|scheduled|starts|done|created before|after|on <today|tomorrow|yesterday|YYYY-MM-DD>` (also `due today`; `happens` is treated as roughly `due`)
- `has due date` / `no due date`, and the same for scheduled, start, done and created
- `description includes <text>`, and the negative form `description does not include <text>`
- `path includes <text>`, and the negative form `path does not include <text>`
- `tag includes #x`, and the negative form `tags do not include #x`
- Priority checks: `priority is [above|below] high|medium|low|none|highest|lowest`
- Ordering and capping: `sort by due|priority|description|path|... [reverse]`, `limit N` / `limit to N tasks`
- `group by ...`, `hide ...`, `show ...`, `short mode`, `explain` are skipped without a word, since they do not change which tasks appear

If a line is not supported (`filter by function`, for example), the block shows a warning naming that line and still runs all the others.

### The "+ Task" button for adding tasks on purpose

Every block that lists tasks (` ```tasks ` or `TASK`) has a **+ Task** button in its top right corner. Click it, type the task, pick a due date if you want one, then press Enter or click Add. The task goes into the file **`Task Inbox.md`** in the brain's dashboard folder, with `📅 due` when you chose a date, and all blocks on the page refresh straight away. Think of Task Inbox as a drop box: jot tasks there quickly, then move them into the right Daily or Weekly note later.

The file **only comes into being the first time you add a task**. If you never press "+ Task", it never exists, so no empty file clutters the Dashboard folder.

Naota **looks for** the dashboard folder instead of relying on one fixed name. Any top-level folder of the brain whose name is `dashboard` (in any letter case, and with a number prefix allowed, such as `00 - Dashboard`, `01 - dashboard`, `02_Dashboard`) gets the new tasks. Only if no such folder exists does Naota make one called `00 - Dashboard`.

### The Dashboard page every brain starts with

The dashboard folder belongs to the standard layout of a brain. A new brain gets `00 - Dashboard` already made, with a starter file `Dashboard.md` that holds task blocks for overdue, today, upcoming and undated tasks. An older brain without it shows a create button in the vault-structure banner. Starter files are only written when missing, so your own edits are never overwritten.

`Task Inbox.md` is **not** one of the starter files. It only shows up the first time you press "+ Task". If an older brain already has that file and you have no use for it, delete it; Naota will not bring it back.

### What is not covered

This is a "lite" version that only covers the parts people use most. Still missing:

- `dataviewjs` (blocks that run JavaScript). The block shows a clear notice instead of staying blank.
- `FLATTEN`, free-form `GROUP BY` (TASK already groups by file), and the `dur(...)` function for adding or subtracting time spans.
- A `[[link]]` used as the source in `FROM`.

When the syntax is not supported, the block shows an error with your query exactly as written so you can correct it. It never breaks the page.

### Speed and limits

Dataview is designed to stay quick on a big vault and saves work in several ways:

- **Prepared at start-up:** right after the server boots, it builds the index of every brain in the background, so the first time you open the dashboard you do not wait for the whole vault to be read.

- **A server cache that only redoes what changed:** the note index lives in RAM. Each request re-reads and re-parses only the files whose modification time or size changed, and reuses everything else. On a vault with thousands of notes, the first request after a server start is a bit slow; after that a request takes a few tens of milliseconds.
- **ETag / 304:** when no note has changed, the server sends back an empty reply rather than the whole index, and the browser keeps using its copy.
- **FROM keeps the search small:** a query with `FROM "folder"` only looks inside that branch, not the whole brain. So **name a specific folder in FROM** whenever you can. If you only care about your journals, `FROM "01 - Daily Log" OR "02 - Weekly Log" OR "03 - Monthly Log" OR "04 - Future Log"` is far quicker than searching the vault. A `FROM` that uses only a `#tag` still has to look through the whole brain, since tags can be anywhere.

Remaining limits:

- At most **20,000 notes** per brain are indexed. `.md` files larger than 1MB and hidden folders (`.git`, `.obsidian`, `.trash`...) are skipped.
- The browser holds on to results for about **15 seconds** before asking the server again. If you just changed a note and a block still shows the old answer, wait a few seconds and reopen the note that contains the block. Ticking a task updates at once, with no waiting.
- Tasks that sit **inside a code block** in some other note are never picked up by mistake (sample code with `- [ ]` in it, for example).

## When things go wrong

- **Clicking a box does nothing**: make sure you are in **Edit** mode (the rendered view), not **Source**. In chat, boxes are display-only on purpose. If it still does not work, the server is probably an older build; update it and hard-reload the page (Ctrl+Shift+R).
- **A dataview block is stuck on "Running query…"**: the server lacks the `/files/mdindex` API, which means an old build. Update Naota and restart the server.
- **No results, though the tasks are definitely there**: look at the `FROM`. A folder name must match exactly, accents and number prefix included (for example `"05 - Việc"`, not `"Việc"`), and a tag needs its `#`.
- **It says "The file changed, reload then tick again"**: someone (you or Naota) edited the file somewhere else just now. Reload the page so the block runs on the fresh data, then tick again.

Related pages: [File manager](05-file-manager.md) (opening and editing notes), [Second Brain: memory, Wiki, INGEST](13-second-brain.md) (how a brain is organised), [Troubleshooting and FAQ](17-troubleshooting.md).
