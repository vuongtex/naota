# File manager

*[Tiếng Việt](../05-quan-ly-tep-tin.md) · **English***

The "Documents" page is a file manager inside the Naota dashboard. From it you can search for files, move through folders, open text files (.md, .txt...) and edit and save them in the browser, upload files, download files of any type, download a whole folder as a .zip, make folders, rename and delete. It always starts from the "brain" you have selected, so you need neither File Explorer nor a shell.

## What you can do here

Every Naota brain is, underneath, a folder on your computer or VPS that holds all its knowledge: source notes, the Wiki, memory, agents, workflows and more. The "Documents" page lets you see and change those files on screen:

- Search the whole brain by **name** or by **content**.
- Move through the folder tree (click a folder to open it, use the breadcrumb to go back).
- Open a file to read it. The editor opens **inside the page**, in place of the file list, not in a popup. It is the same editor you get from the chat, so `.md` files get visual editing, a formatting bar and Back/Forward between notes; pictures and PDFs are shown right there.
- Edit text files (.md, .txt, .json...) and press save.
- Upload files from your computer into the brain, or download files from it (any type, not only .md).
- Download a whole folder: Naota zips it first and then sends it.
- Make folders and files, rename and delete.

## How far up you can go

You always start at the root of the selected brain. How far **"↑ Up one level"** can take you, though, depends on how Naota is running:

| How Naota runs | Highest folder you can reach | What that means |
|---|---|---|
| On your own computer, without a login gate (localhost) | **The disk the brain is on** | You can look at and edit files outside the brain, because it is your machine |
| Listening in public / login required (Docker, VPS) | The brain folder | Kept inside the brain, so the disk is never exposed to the web |
| `NAOTA_FILES_ROOT=brain` (or `vault`) | The brain folder | Kept inside the brain even on your own computer |
| `NAOTA_FILES_ROOT=drive` (or `root`) | The disk the brain is on | Forces the wider range |
| `NAOTA_FILES_ROOT=<path>` | That exact folder | A limit you choose; it has to contain the brain |

So on your own computer, pressing **↑ Up one level** again and again can take you out of the brain up to the root of the disk. **⌂ Brain** brings you straight home. When you reach the top limit, **↑ Up one level** disappears. Naota always blocks paths that try to get past the limit (like `../../`), and the brain is always inside it.

Setting environment variables is explained in [.env configuration](16-env-configuration.md).

## How to get there

1. Open the Naota dashboard (port 7777 by default).
2. In the left rail, open the **Knowledge** group and click **Documents**.
3. You see a search box at the top, a toolbar below it, and then the list of files and folders. The first time, Naota shows the root of the selected brain.

If the list says something like "The Naota server lacks the Documents page", restart the server (run `stop-naota.bat`, then `start-naota.vbs`) and reload the page. See [Troubleshooting & FAQ](17-troubleshooting.md).

## Choosing which brain you work in

The file manager always works on the selected brain. You change brains with the picker on the left of the dashboard's top bar:

1. Find the brain picker in the top bar (it starts on "Brain Default").
2. Click it and choose a brain. Each one is shown as "🧠 brain name" (with a note count when there is one).
3. The Documents page **reloads by itself** for the new brain as soon as you switch, with no ↻ or F5 needed. The vault tree in the left column refreshes as well.

Beside the brain picker are three small buttons:

| Button | What it does |
|---|---|
| ➕ | Makes a new brain in the brains folder |
| 🗑 | Deletes the selected brain (you have to type its exact name to confirm) |
| 📁 | Uses a folder anywhere else as a brain |

Three things to know about 🗑:

- For a real brain (🧠), it deletes the **whole** brain, not a single file. The confirmation explains that the brain goes into the **RECYCLE BIN (kept 30 days, then permanently deleted)** and that the deletion **SYNCS to every other machine**. You have to type the brain's name exactly.
- For an external folder (📁), it only **takes it off the picker** and leaves the data on disk alone. The confirmation says this plainly.
- The brain that is the default cannot be deleted. To delete it, make another brain the default first.

Do not mix this button up with the "Remove" button on each row inside the Documents page. More about brains and memory in [Second Brain: memory, Wiki, INGEST](13-second-brain.md).

## How the page is laid out

**The top row is for searching:**

- A search box with a 🔍 icon that says **Look for files in the whole brain...**. Once you type, a **✕** button appears (tooltip: "Clear what you typed").
- Two scope chips: **By name** (tooltip: "Find by file name") and **By text inside** (tooltip: "Find words inside text files"). **By name** is chosen at first.
- A status line on the right. When idle it says "Looking in the whole brain" (or "Looking through the words in text files" with the By text inside chip); with results it says something like "12 found · in file names".

**The second row is the toolbar:**

- A **breadcrumb** on the left, starting with "🏠 root folder name" followed by each folder you went into. Click any part to jump straight back to it.
- **↑ Up one level**: one level up. It disappears when you reach the top limit.
- **⌂ Brain** (tooltip: "Go back to the brain folder"): back to the brain's root from anywhere.
- **+ New folder**: make a folder.
- **+ File**: make a new, empty file.
- **⤒ Add files**: choose files from your computer (several at a time).
- **⤓ Get the whole folder**: zip the current folder and download it.
- **↻**: load the current list again.

Then comes the list. Each row has an icon for the file type, the name, the size (for files) and a set of action buttons. The buttons are always there, a little faded, and become fully visible when you point at the row. On phones and tablets they are fully visible from the start, since a touch screen cannot hover.

## Step by step

### Searching the whole brain

1. Click the **Look for files in the whole brain...** box at the top.
2. Choose where to look: the **By name** chip matches file names, the **By text inside** chip looks at the text inside files.
3. Type a word. Naota searches a moment after you stop typing; press **Enter** to search at once.
4. The list becomes search results. Each row shows the file name, its path, a piece of text (for content searches) and what matched: **Name match** or **Found inside · at line 42**.
5. Press **Open it** (or click the file name) to open the file.
6. Press **⤓ Download it** to download that file directly, without going to its folder.
7. Press **Where** to go to the folder it is in; Naota scrolls to the row and highlights it.
8. Empty the search box (or press **✕**, or **Esc**) to go back to the folder list.

Good to know about search:

- It always searches from the **brain's root**, even when you are allowed to browse the whole disk. Naota does not scan the entire disk on purpose, because that would be very slow.
- **By name** search ignores Vietnamese accents: typing `bao cao` still finds `báo-cáo.md`. This works for every file type.
- **By text inside** search only looks inside text files (.md, .txt, .json, .yaml, .csv, .py, .js...), skips files over 1MB, and skips the technical folders `.git`, `node_modules`, `__pycache__`, `.obsidian`, `.trash`, `.venv` and every hidden folder.
- **By text inside** search needs at least 2 characters. With one character, Naota tells you it needs at least 2.
- When nothing matches, it says `No file matches "<keyword>".`
- The **Find note...** box in the left VAULT column now uses this same search. It used to walk the whole vault from the browser, asking the server once for every folder, which made it much slower than this page's box over a network connection to a VPS. Now both are equally quick.

### Moving through folders

1. Click a **folder name** (a row with the 📁 icon) to go into it.
2. Use the breadcrumb, **↑ Up one level** or **⌂ Brain** to come back out.
3. Clicking a **file name** (or its icon) opens the file too: text files, pictures and PDFs open in the editor on the page, and anything else opens in a new tab.
4. An empty folder shows "Nothing in this folder yet."

### Opening and editing text files

1. Point at the file's row and press **Change** (or just click the file name).
2. The editor opens **inside the page**, in place of the file list, not as a popup over the screen. It is exactly the editor you get when opening a file from the chat, so everything works the same. Text files (.md, .txt, .json, .yaml, .yml, .csv, .js, .ts, .py, .html, .css, .toml, .ini, .log, .sh, .bat, .xml, .svg, .env) get an editing area. `.md` files also get two modes, **Change** (visual, like a word processor) and **Raw text** (raw markdown), plus a formatting bar. An `.html` file opens in **Live view**: the page runs as a browser would show it (pictures, CSS and JS next to the file, linked by relative path, all load), and **Raw code** shows the code for reading and editing. After a change, switch back to Live view to see it straight away, without saving. The page runs in a separate frame and cannot read Naota's data; a page that loads a data file while it runs (such as `fetch("./data.json")`) needs the **↗** new-tab button or a share link.
3. When you are done, press **💾 Save** (or `Ctrl` + `S`). If it works, the button shows **✓ Saved** for a moment and then goes back to normal.
4. Press **✕** (or `Esc`) to close it and go back to the list. The list reloads itself, so a file you renamed or deleted from inside the editor shows its new state.
5. The editor bar also has rename, delete, **↗** open in a new tab, **⤓ Download** and a full-screen button.

**The "Properties" block at the top of a `.md` note.** If a file begins with a `---` block (frontmatter: `type`, `status`, `created`...), Naota shows it as a separate block and **does not let you edit it** in Change mode. It is metadata, not text, and locking it is exactly what keeps it unchanged, byte for byte, every time you save. To change the metadata, switch to **Raw text** mode.

### Back and Forward between notes

Reading a wiki often means following one link after another: click a `[[wikilink]]` and you are in a different note. The two arrows **‹ ›** at the **top left**, just before the file name, take you back and forth along that path, like a browser's Back and Forward.

- **Click the left arrow** to go back to the note you just read, and the **right arrow** to go forward again.
- **Point at an arrow to see where it goes.** Its tooltip names the file, for example "Back to: Product Offer.md". Four or five links in, it is hard to remember where you started, so the button tells you.
- **When there is nowhere to go, the arrow fades instead of vanishing.** Buttons that come and go make the title bar jump about, and you would never learn they are there.
- **Shortcuts: `Alt` + `←` and `Alt` + `→`.** A mouse's side buttons work too.
- The path **is kept when you close the editor** and open it again (closing it to chat about the same note is common), and **is cleared when you switch brains**, since every step on it belongs to the old brain.
- Opening a new note from the middle of the path drops whatever was ahead, just like a browser.

**Leaving a file with unsaved changes makes Naota save it first.** Whether you click an arrow, a wikilink or another file in the tree, if you changed something and did not press Save, Naota saves before moving on. If saving fails (no network, file locked), **Naota stays where it is** and the Save button shows the error, so what you just wrote is never quietly lost. A file you only opened to read is never written back.

**The file you have open is the file Naota works on.** When you open a text file for editing, Naota **pins** it to the chat: an orange chip appears above the input with the file's name and "open, click to keep editing". From then on, everything you ask already includes that file, so you never paste a path or describe it again. Saying "clean up the overdue section" or "add a conclusion" without naming a file makes Naota write straight into the open one.

The pin chip is different from an attachment chip in three ways:
- **There is only ever one.** Opening another file replaces it instead of adding a second.
- **It stays after you send.** Attachments disappear once sent; the pin stays for the whole conversation because it is the file you are working on. Closing the editor does not unpin it either, since closing it to chat about the same file is normal.
- **Clicking the chip takes you back to editing.** After closing the editor and chatting for a while, click the chip (or reach it with Tab and press Enter) and the file opens again in the editor, with the vault tree on the left opened at the branch that holds it, so you do not have to search again. If the file is already open, Naota just takes you back to it without reloading, so unsaved text is safe. On a phone, the chip opens the file in an editor sheet in the middle of the screen. Pressing **✕** on the chip still unpins it instead of opening it.

Unpin with **✕** on the chip. The pin is also removed when you switch brains or delete the pinned file, and it survives F5, so reloading the page does not interrupt you.

Notes:
- The **Change** button only shows for the text file types listed above.
- Files over 2MB are not opened for viewing in the browser; Naota suggests downloading them.
- If a file is binary rather than text, the editor offers **⤓ Download** instead of an editing area.

### Fixing `.md` files damaged by older versions

An older Naota had a hidden bug. Opening a `.md` note in the visual editor and pressing Save changed the `---` block at the top of the note (frontmatter: `type`, `status`, `created`...) into `* * *`, and every later edit added more backslashes to the text (`1.` → `1\.` → `1\\.`). The file still opened, but its metadata was as good as lost, and from then on Naota, dataview and Obsidian all read it wrongly.

That cause has been removed in this version. For files already damaged:

1. Open the **Documents** page. Naota checks the whole brain once when you arrive. **If nothing is damaged, you see nothing**: no message is good news.
2. If something is, a yellow panel appears at the top listing the files and what is wrong with each.
3. Press **Fix all N files**. Naota rebuilds the properties block, removes the extra backslashes, and tells you how many files it fixed.

A brain that comes out **clean** is remembered and **not checked again** on later visits. The check reads every `.md` file in the brain, so on a brain with a few thousand notes it made the Documents page noticeably slow to open, and the search box slow with it. The damage came from a version that no longer exists, so once clean means clean for good. A brain that still has damaged files is checked on every visit until you press repair. If you copy in an old vault from another computer and want it checked again, open `/files/md-hong?force=1`.

Naota only repairs what **could only have come from that bug**: a `* * *` block at the very top of a file wrapped around lines that look like metadata, and runs of two or more backslashes. A dividing line in the middle of an article, a file with intact frontmatter, or a single backslash you typed on purpose are all left as they are.

### When a link points nowhere: Naota looks for the file

A path in the chat sometimes differs from the file's name on disk. The usual case is the chat writing accents ("Kế hoạch...") while the file was saved without them ("Ke Hoach..."). Clicking such a link used to land on an empty page saying "Not a folder". Now:

- If the path leads to **a file** (even if it looks like a folder name), Naota opens that file for editing.
- If **nothing is there**, Naota opens the closest folder that does exist, says exactly what it was looking for, then **searches the brain by name** (ignoring Vietnamese accents) and lists files with similar names, each one click from opening.
- Opening a file straight into the editor works the same way: if the file is missing, the editor suggests similar names instead of just showing an error.

### Looking at pictures and PDFs in the dashboard

1. Point at a picture row (.png, .jpg, .jpeg, .gif, .webp, .bmp, .ico) or a .pdf and press **View it** (tooltip: "See how it looks"). Clicking the file name does exactly the same.
2. Pictures are shown in the editor; PDFs open in a built-in reader.
3. The bar also has **↗** to open the file in its own tab and **⤓ Download**. Press **✕** (or `Esc`) to go back to the list.

Other file types (video, archives, data files...) have neither Change nor View it; they have an **Open it** button instead (tooltip: "Open it in a fresh tab"). So every file row always has exactly one button to look at or open the file; only its name changes with the type.

### Making a file

1. Press **+ File** in the toolbar.
2. Type the file name with its extension, for example `notes.md`.
3. Naota makes an empty file in the current folder. Press **Change** to write in it.

### Making a folder

1. Press **+ New folder**.
2. Type the folder's name.
3. The new folder appears in the current folder.

### Uploading files

1. Press **⤒ Add files**.
2. Choose one or more files on your computer.
3. Naota uploads them into the current folder one after another, then refreshes the list.

If a file with the same name is already in the folder, Naota adds a number to the new one (for example `report_1.pdf`) instead of overwriting.

### Downloading a file

1. Press **⤓ Download it** on the file's row.
2. The browser downloads it with its original name, Vietnamese accents included.

This button is there for **every file type**, not only .md: pictures, PDFs, video, archives, spreadsheets and data files can all be downloaded. Search results have a **⤓ Download** button next to Open, so finding a file is enough to download it, without going to its folder.

The viewing and editing window also always has a **⤓ Download** button at the top, even for a file open for editing (before, an editable file only had Save).

### Downloading a whole folder (as .zip)

There are two ways, and they give the same result:

- Press **⤓ Zip** on the folder's row in the list.
- Go into the folder and press **⤓ Get the whole folder** in the toolbar.

Naota first measures the folder, then zips everything in it (keeping the subfolders) into a .zip named after the folder, for example `attachments.zip`. Things to know:

- While it zips, a line at the bottom of the screen says "Zipping..." with the number of files and the size, and under it a progress bar shows how much is done. Naota counts that percentage as it goes; it is not a guess. A big folder can take tens of seconds or a few minutes, and the browser shows no download until the .zip is ready. The line disappears when the download begins; tap it to hide it sooner.
- For folders over 200MB, Naota asks first and shows the number of files and the estimated size, so you do not wait for nothing.
- The safety limit is 20,000 files or 2GB. Past that, Naota says so plainly and suggests downloading the subfolders one by one. The limit is there so a single wrong click at the root of the disk does not try to pack the whole disk into an archive.
- For an empty folder, Naota tells you there is nothing to download instead of giving you an empty .zip.
- Empty subfolders are still kept inside the .zip.

The file tree on the notes page has the same **⤓** button: on a file it downloads the file, on a folder it downloads the folder as a .zip.

### Renaming

1. Point at the file or folder row and press **Rename it**.
2. Type the new name and confirm. An empty name, or the same name, changes nothing.

For safety, unusual characters in a name are turned into underscores, so the final name may be a little different from what you typed. Vietnamese accents, dots, hyphens, underscores, spaces and brackets are kept.

### Deleting

1. Point at the row and press **Remove** (the button in the warning colour).
2. Naota asks you to confirm: `Delete "<name>"? Once deleted it cannot come back.` It only deletes after you agree.
3. Deleting a folder removes every file inside it.

Be careful: there is no recycle bin here and deleting cannot be undone. Make sure before you confirm. Naota refuses to delete the brain's root or the top-limit folder, and tells you so.

## Two folders are a cache: do not keep anything precious there

Naota treats each brain's `attachments/` and `inbox/` as a **cache**, not as storage:

- Files in these two folders older than **30 days** are cleaned up automatically, and if their total size goes over **300MB**, Naota removes the oldest first until it is back under.
- `.md` notes that happen to be there are left alone and never cleaned up.
- To stop the clean-up completely, set `enabled: false` under the `media` key in `settings.json`. The age and size limits are set there too.
- A picture that has expired, when it comes up again in a conversation, shows as a grey dashed box saying **"Image expired"** instead of a broken picture.

In short: put anything you want to keep into the brain's sources or Wiki folders, not into `attachments/` or `inbox/`.

## Buttons and states at a glance

| You want to | Press | Notes |
|---|---|---|
| Find a file by name | Search box + `By name` chip | Ignores Vietnamese accents |
| Find text inside files | Search box + `By text inside` chip | Text files only, skips >1MB, needs ≥2 characters |
| Open a search result | `Open it` | Or click the name |
| Go to the folder a result is in | `Where` | Scrolls to the row and highlights it |
| Leave the search | `✕` or `Esc` | Back to the folder list |
| Go into a folder | The folder's name (📁) | The breadcrumb takes you back |
| Go up one level | ↑ Up one level | Disappears at the top limit |
| Go back to the brain's root | ⌂ Brain | Useful when you have wandered outside the brain |
| Refresh the list | ↻ | Switching brains refreshes it by itself |
| Read or edit a text file | Change → 💾 Save | Text files under 2MB only |
| Look at a picture or PDF | View it | With ↗ New tab and ⤓ Download |
| Open other file types | Open it | Opens in a new tab |
| Make an empty file | + File | Include the extension, e.g. `.md` |
| Make a folder | + New folder | |
| Bring files in from your computer | ⤒ Add files | Several files at once is fine |
| Take a file to your computer | ⤓ Download it | On EVERY file type, search results included |
| Take a whole folder | ⤓ Zip (folder row) or ⤓ Get the whole folder (toolbar) | Zipped; limit 20,000 files / 2GB |
| Rename | Rename it | Unusual characters become `_` |
| Delete | Remove | Asks first, cannot be undone |

## Tips

- When you cannot remember where a file is, do not click around: the search box is quickest. If you only half remember what is in it, use the **By text inside** chip, which searches inside files.
- Wiki files and vault notes are all .md, so you can fix them quickly here without another app. For changes to knowledge, though, letting Naota do it through chat is usually easier. See [Chat & voice](02-chat-and-voice.md) and [Second Brain: memory, Wiki, INGEST](13-second-brain.md).
- Name files after what they are about rather than with general names. It helps both you and Naota find them later.
- To give Naota an article, a screenshot or a document to learn from, upload it into the brain's sources folder and then ask Naota in the chat to process it.
- On your own computer you can browse the whole disk, so look at the breadcrumb before deleting anything. If "🏠" is not your brain's name, you are outside the brain.
- Before doing many changes at once, check in the top-bar picker that you are in the right brain. Editing the wrong brain is the most common mistake.

## When something goes wrong

**The list says "The Naota server lacks the Documents page".** The server is running an older version without it. Restart it (`stop-naota.bat`, then `start-naota.vbs`) and reload the page.

**"Session expired", or a 401 error.** Reload the page and sign in again. See [Security & accounts](14-security-and-accounts.md).

**There is no ↑ Up one level button anywhere.** You are already at the top limit, so it hid itself. Press **⌂ Brain** to go back to the brain's root.

**You browsed outside the brain and cannot find your way back.** Press **⌂ Brain**. This is how it is meant to work on your own computer: the limit is the disk, not the brain folder. To keep it inside the brain, set `NAOTA_FILES_ROOT=brain` and restart the server.

**Search does not find a file you know is there.** There are three usual reasons: the file is outside the brain's root (search only covers the brain); it is in a skipped folder such as `.git`, `node_modules`, `.trash`; or you are using the **By text inside** chip and the file is not text or is over 1MB. Try the **Name** chip.

**Search says "Type 2 or more characters".** **By text inside** search needs a word of at least 2 characters. Type one more, or switch to the **By name** chip.

**Opening a file says it is too large to view (>2MB).** It is over the limit for viewing in the browser. Press **Download it** and open it in a suitable program.

**Opening a file says it is binary and cannot be shown as text.** The file is not text (an archive or a data file, for example). It cannot be edited in the browser, only downloaded.

**Downloading a folder says it is too large to zip.** The folder is over the safety limit of 20,000 files / 2GB. Go into it and download the subfolders one at a time. This happens most when you are at the root of the disk rather than inside the brain; check the breadcrumb.

**Downloading a folder says there is nothing to download.** The folder is empty. Naota does not make empty .zip files.

**You pressed Download but no file arrived.** Look in the browser's Downloads folder and check whether the browser blocks automatic downloads. Big folders also need a few seconds to be zipped before the browser starts receiving.

**The Save button shows "⚠ Error".** Saving failed. Try again; if it keeps failing, check that the brain folder can be written to and that the disk is fine, or see [Troubleshooting & FAQ](17-troubleshooting.md).

**A file you just uploaded or made does not show.** Press **↻** to refresh the list. If it is still missing, check that you are in the right folder and the right brain.

**Pictures in attachments have disappeared.** Most likely they were older than 30 days, or the folder went over 300MB and was cleaned up automatically. See "Two folders are a cache" above.

**You deleted a file by mistake.** This file manager has no recycle bin, and deleting cannot be undone. If your brain is in a folder backed up with git, you can get it back from there; otherwise it is gone. See [Backing the brain up to GitHub](18-github-backup.md).

**You deleted a whole brain by mistake.** That you can get back: a deleted brain goes into the recycle bin and stays there for 30 days before it is removed for good.

## See also

- [Second Brain: memory, Wiki, INGEST](13-second-brain.md) - what is inside a brain.
- [Backing the brain up to GitHub](18-github-backup.md) - keeping a history of changes and getting deleted files back.
- [Tasks & Dataview in notes](19-tasks-and-dataview.md) - writing tasks and query tables in .md files.
- [.env configuration](16-env-configuration.md) - the `NAOTA_FILES_ROOT` variable and others.
- [Troubleshooting & FAQ](17-troubleshooting.md)
