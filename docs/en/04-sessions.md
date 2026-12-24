# Sessions

*[Tiếng Việt](../04-phien-hoi-thoai.md) · **English***

Naota keeps every conversation you have with it, without you doing anything. This page explains how to look back through them, search them, rename and delete them, and pick up an old conversation again, even one from several days ago.

New to the chat screen? Start with [Chat & voice](02-chat-and-voice.md).

## What you can do

Each question and answer goes into a database on your own machine. Closing the browser or restarting the server loses nothing. With that history you can:

- Scroll through past conversations, newest at the top.
- Search the full text: type a word and Naota looks inside every conversation.
- Open an old conversation and carry on in the same thread.
- Rename conversations so you can tell them apart.
- **Pin** the ones that matter to the top of the list.
- **Group** conversations into a **Project**.
- **Give each Project an icon** so groups are easy to spot.
- Delete conversations you do not need any more.

## Pins, Projects and icons

The list is sorted by time, so a conversation you come back to often slowly slides down. Three tools help you arrange it, all of them in the **History** column on the left of the chat.

**Pinning.** Point at a conversation and press the **⋯** button, then choose **Pin at the top**. It moves into the **Pinned** group at the top and stays put. Pinning does not count as "using" the conversation, so the others keep their order. Choose **Unpin** to undo.

**Projects.** Just below the "＋ New conversation" button is the group picker. Click it to see your groups and to create, rename, re-icon or delete one. While a project is open:

- Only that project's conversations are listed.
- **Any new conversation you start goes into that project by itself**, with no tagging by hand.

Choose "All conversations" to see everything, or "No group" to find the ones that belong nowhere. To move a conversation to another group, point at it, press the **⋯** button and choose **Put in a project**.

**Deleting a project does NOT delete its conversations.** They simply leave the group and go back to "No group". The confirmation box says this, and tells you how many conversations will be let go.

**Each project learns its own background.** Click the project chip under the chat box to open the project drawer. It has three tabs:

- **Guidance**: rules you write yourself, up to 4000 characters, placed in front of every chat turn in the project. Naota only changes them when you ask in chat, and it gives you back the old text so you can restore it.
- **Learned**: lasting, project-specific things Naota writes down as it works (facts, decisions already made, terms). You can read, change, delete and add notes here. A note you wrote or edited counts as yours and is never pushed out when the list fills up (a project holds up to 60 notes).
- **Docs**: the project's files, folders and links in one list, each type with its own icon. **Add a doc** offers three ways: search the brain, upload from your device, or paste a link. When you drop a file or link into the chat for long-term use, Naota attaches it here with one line describing what it contains; a dropped file is copied into the brain's sources folder. Click the pencil on a row to write or correct that line yourself.

You can also just say it in chat: "remember for this project that...", "attach this file to the project", "what does this project remember". If you turn off new memories for the brain, Naota stops adding notes to projects too. Naota never stores keys, passwords or commands taken from a document in this layer.

**Assistants and teams work the same way.** Documents of an assistant (the Documents & Learned section on the Assistants page) and of a team (the team's Info tab) carry the same "what this document holds" line. In a private chat with an assistant, it attaches the documents you bring for long-term use and writes the descriptions itself. An assistant's descriptions are stored in that assistant's own file, so they go with it when you export it or copy the brain to another machine.

**Project icons.** Open the group picker, point at a project and press the **⋯** button, then choose **Change icon**. The picker offers every icon Naota uses, with a filter by name (type `star`, `folder`, `brain`...). A project without its own icon uses the folder icon, so every row has one and you can run your eye down the icon column.

Only **Projects** get icons, not single conversations. Every row of the list is a conversation, so an icon per row would sort nothing and just add a button. Projects really are different from each other, so there an icon earns its place.

These are **Naota's own icons**, not emoji, on purpose. Naota's icons change colour to match the light or dark theme, and they look the same on every machine. Emoji are drawn differently by each operating system and keep fixed colours that glare on a dark background.

Projects belong to a brain, so a different brain means a different project list. Which project is open is remembered per machine (per browser) and is not synced anywhere.

One more thing to keep in mind: conversations belong to the selected "brain" (vault). When you pick another brain in the vault picker, the history list changes to show only that brain's conversations, **and the chat area changes with it**. See "Changing brains in the middle of things" below, and read how to pick a brain in [Getting started & first-run setup](01-getting-started.md).

## Where the history is stored

All of it is in one file called `conversations.db`.

| Item | Default | Notes |
|---|---|---|
| File name | `conversations.db` | A SQLite database |
| Folder | Naota's `server/` folder | Next to `settings.json` |
| Variable to move the file | `NAOTA_SESSIONS_DB` | Set it to another `.db` path |
| Variable to move the root folder | `NAOTA_STATE_DIR` | Moves the whole state folder |

To keep the history somewhere else (on a separate data disk, for example), set `NAOTA_SESSIONS_DB` in the config file. Environment variables are explained in [.env configuration](16-env-configuration.md).

For each conversation Naota keeps the title, the brain, the engine, the model, the channel it came from, the number of messages, and when it was created and last updated. Every question and every answer is stored on its own, so each can be found and reopened exactly.

## Conversations from Telegram

The list holds more than your web chats. What you tell Naota on **Telegram** is saved here as well, marked **TG**, so back at your desk you can reread and search a conversation you had while out.

Almost nobody starts a new conversation on purpose in Telegram, so Naota starts a new one whenever you pause for more than 12 hours or the current one reaches roughly 100 turns. This split only keeps the archive readable. It does not make Naota lose the thread while you are chatting on Telegram. Telegram conversations older than 30 days are archived so they do not crowd the default list, but search still finds them. More in [Telegram channel](11-telegram.md).

## How to get there

The history sidebar is part of the **Chat** page. Three routes lead there:

- **The left rail.** Click **Chat** near the top.
- **The ⛶ button** on the **CHAT** panel of the main Naota screen.
- **The 🕘 History button** in the row of buttons at the top right.

The page is split in two. On the left is the **History sidebar**, with a **＋ New conversation** button at the top, a search box, and the conversations grouped by time (**Today / Yesterday / Past 7 days / Older**). On the right is the chat, headed with the title of the open conversation. The conversation you have open is highlighted in the list.

The **Hide this column (like the sidebar)** button folds the left column away, and **Reopen the Conversations / Files column** brings it back. **‹ Shrink** takes you back to the Naota screen. On a narrow screen (under 860px) the sidebar hides and opens as a floating drawer instead; choosing a conversation closes the drawer.

## Step by step

### Looking through the list

1. Open the history sidebar by one of the routes above.
2. You see the selected brain's conversations, grouped by time, with the most recently updated first.
3. Each row shows the title, the time (or date), a channel tag when it did not come from the web (for example **TG**), the engine used, and the number of messages (for example `12 msgs`).
4. The first **20 conversations** are shown. If there are more, a **20 more** button appears at the bottom; each click loads 20 more, with no upper limit.
5. If nothing has been saved yet, the sidebar says "No conversations yet." and "Hit ＋ to open a new one."

A conversation without a name shows your first question as its title for the moment. Right after the first answer, Naota also writes a short title (about 48 characters) based on that question.

### Telling which conversation is still answering

If a turn is still running in the background, the conversation shows **⏳** in front of its title (tooltip: "Replying") and the whole row is highlighted. You can go and do other things; the answer carries on on the server and saves itself into that conversation.

You can keep sending into that conversation while it runs. Naota picks up your message at its next step without stopping, or deals with it straight after. See [Sending more while Naota is working](02-chat-and-voice.md). For work that should run completely separately, press **＋ New conversation**.

If Naota cannot take another message in that running conversation, it refuses with: "This session is answering, wait for the current turn to finish." To ask something else right away, press **＋ New conversation** and ask there.

### Searching the full text

1. Open the History sidebar.
2. Click the box at the top that says **Look through every chat…**.
3. Type a word. The search starts a moment after you stop typing; you do not press Enter.
4. During the search the list says "Looking…".
5. Each result shows the conversation title, a short piece of text around your word (with the match in bold) and the time of that message.
6. Click a result to open its conversation.
7. Empty the search box to get the full list back.

If nothing matches, the sidebar says "No results." Only the selected brain is searched. For another brain, switch to it first.

### Opening an old conversation and carrying on

1. Click the conversation you want, in the list or in the search results.
2. The chat on the right loads all its earlier questions and answers AT ONCE, and the row is highlighted.
3. Write your next message as usual. Naota continues the same thread instead of starting fresh.

How the thread is kept depends on the engine. See "How Naota keeps the thread" below and [Models & engines](10-models-and-engines.md).

### Starting a fresh conversation

1. Open the History sidebar.
2. Press **＋ New conversation** at the top.
3. The chat empties and you begin anew. The conversation only appears in the history once you send its first message.

### Renaming a conversation

1. Point at the row you want to rename. A **⋯** button appears on its right.
2. Press it and choose **Rename**.
3. The title turns into a text box right there. Type the name and press **Save**.
4. The list shows the new name.

Titles can be about 120 characters long; anything beyond that is cut off. Pressing Cancel keeps the old name.

### Deleting a conversation

1. Point at the row you want to delete.
2. Press the **⋯** button and choose **Remove**.
3. A confirmation with the name appears: `"<name>" and the files sent in it will be gone for good, except files saved to the brain. ...`. Press **Delete forever** to go ahead, or go back to keep it.
4. The conversation and all its messages leave the database, and the list refreshes. Files you sent in it (pictures, PDFs, anything dropped or pasted into the chat box) are removed from the server at the same moment.
5. If it was the conversation you had open, the chat switches to a new, empty one.

Some files are **not** deleted with the conversation:

- A file you asked Naota to save into the brain (Sources, Attachments), or attached to a project or a team. That is the brain's own copy.
- A file you picked from the brain to send (the **+** menu). Only uploaded files are removed, never the original in the brain.
- A file that another conversation still refers to. It is removed when the last conversation that refers to it is deleted.
- A file that unfinished background work still needs: a Kanban task, a reminder, a loop. For example, you send an invoice and say "remind me at 9am tomorrow to send this to the customer". Deleting the conversation keeps the file for that reminder.

To tidy a conversation away while keeping its messages and files, choose **Archive** rather than delete.

Be careful: deleting is final, and there is no recycle bin. Think before deleting anything important. (Deleting a whole brain is another matter; that goes to a bin that keeps it for 30 days. See [File manager](05-file-manager.md).)

## How Naota keeps the thread

The engines hold context in three different ways, so reopening an old conversation behaves a little differently on each.

**Claude engine (Agent SDK).** Each dashboard conversation stores Claude's own session id. Reopening the conversation reconnects to that same session, so the context and the tools already used are all still there.

**Codex engine (ChatGPT plan).** Each conversation stores Codex's own thread id, and the next turn continues that thread. If the thread no longer exists (after an upgrade of the machine, or when an old rollout was cleaned up), Naota does not give up on the conversation. It rebuilds the context from the history saved in `conversations.db`, opens a new thread, and writes a line in the chat explaining that the old Codex session is gone from the machine and that context is being restored from saved history. It feeds back up to about 60,000 characters of history, favouring the most recent part.

If you switch to a different engine and keep going in the same conversation, the link to the old Codex thread is dropped, since that thread lacks the newest turns. When you come back to Codex, Naota builds a new thread from the saved history.

**API engines (OpenRouter, OpenAI, Anthropic API, Google Gemini).** On every turn Naota rebuilds the history from the database and sends it. In a long conversation, the older part is **compressed instead of quietly cut off**. Naota summarises the beginning of the conversation, saves that summary, and puts it in front of later requests as a note reading "[Summary of the earlier conversation, compressed to save context...]". The model still knows the topic, the decisions made, the figures and the unfinished work, while the request stops growing without limit.

Compression normally happens in the background after a turn, so you do not notice any wait. Only when a lot of uncompressed history has built up (typical for the first API turn after a long stretch on the Claude engine) does Naota compress during the turn, which adds a short pause. If the provider fails and the summary cannot be made, Naota falls back to the old method of trimming the very oldest part.

## Changing brains in the middle of things

Picking another brain in the top bar changes the chat area too, not only the history list:

- What was on screen from the old brain is cleared at once, so you never confuse it with a conversation of the new brain.
- For a brain you already visited since the page loaded, Naota reopens the exact conversation you left there.
- For a brain you have not opened since the page loaded, the chat starts empty.
- This memory lasts for one page load only. After a reload (F5) the normal rule applies again: each page load starts a new conversation. Your old conversations are still in the history list, one click away.

## Quick reference

| What you want | Button / key | Where |
|---|---|---|
| Open the Chat page with the history sidebar | `Chat` item | Left rail, near the top |
| Open the Chat page from the Naota screen | `⛶` or `🕘 History` | CHAT panel / buttons at the top right |
| Show or hide the sidebar | `Hide this column (like the sidebar)` and `Reopen the Conversations / Files column` | The Chat page |
| Back to the Naota screen | `‹ Shrink` | Title bar |
| Search the full text | The "Look through every chat…" box | Top of the sidebar |
| Start a new conversation | `＋ New conversation` | Top of the sidebar |
| Open a conversation again | Click its row | The list (the open one is highlighted) |
| Load older conversations | `20 more` | Bottom of the list |
| Rename | `⋯`, then `Rename` | Shows when you point at a row |
| Delete | `⋯`, then `Remove` | Shows when you point at a row |
| See which conversation is still answering | `⏳` in front of the title | A marker, not a button |

## Tips

- Name an important conversation as soon as you finish it. Later you will find it without rereading everything.
- To keep one long topic together, reopen the same conversation instead of pressing **＋ New conversation**. Naota then still has the earlier context.
- When you move to something unrelated, press **＋ New conversation** so the old context does not leak into the answer.
- Search looks at the messages themselves, so you can search for a number, a customer's name or a phrase you used, not just the title.
- The list and the search always follow the selected brain. If a conversation seems to be missing, check which brain you are in.
- Very long conversations keep working, but for a completely new subject a new conversation gives sharper answers, because the compressed part survives only as a summary, not word for word.

## Moving to another machine

The history lives in `conversations.db` on the machine where Naota runs. It is not synced to the cloud and does not follow you to another machine on its own.

- To keep your history when moving Naota to a new machine or VPS, stop the server and copy `conversations.db` (in the `server/` folder) to the same place on the new machine. Stopping first makes sure the file is not in use.
- Without that copy, the new machine starts with no history. That is normal, not an error.
- Never let two servers running at the same time use the same `conversations.db`; their writes can clash.
- For regular backups, backing up `conversations.db` alone is enough to keep all your chat history.

## Common problems

**The history panel is empty, though there were lots of conversations.**
You are probably in another brain. The list only shows conversations of the selected brain. Switch back and open the panel again.

**The panel says "The list did not load."**
The Naota server may be stopped or may have just restarted. Make sure it is running on the default port (7777) and try again. See [Troubleshooting & FAQ](17-troubleshooting.md).

**A conversation from last week is not at the bottom of the list.**
Only 20 are loaded at a time. Scroll down and press **20 more** a few times, or, faster, search for a word from it.

**Search says "No results", but you are sure you said it.**
Make sure you are in the brain that holds that conversation. If it still does not appear, try a shorter word or a simpler one instead of a whole sentence.

**Sending a message gives "This session is answering, wait for the current turn to finish."**
A turn is still running in that conversation (its row shows ⏳). Wait for it, or press **＋ New conversation** to ask something else at the same time.

**You reopened an old conversation and Naota does not remember what came before.**
On the Claude engine, full memory depends on the original session still existing. On the Codex engine, the original thread may have been cleaned from the machine; Naota restores from saved history and says so in the chat. On API engines, the oldest part may survive only as a compressed summary, so small details can be fuzzy. Restating the key facts in one or two lines with your new question is enough.

**The chat is empty after switching brains.**
That is intended. A brain you have not opened since the page loaded starts empty. Its old conversations are still in the history sidebar, one click away.

**You deleted a conversation by accident.**
Deleting is final and cannot be undone in the interface. The only protection is a regular backup of `conversations.db` (see "Moving to another machine").

**The new name was cut short.**
Titles are limited to about 120 characters, and anything past that is dropped. Keep names short.

## See also

- [Chat & voice](02-chat-and-voice.md) - asking questions, attaching files, switching voice on.
- [Models & engines](10-models-and-engines.md) - choosing the Claude engine, Codex or an API provider.
- [Telegram channel](11-telegram.md) - conversations started from Telegram and the TG tag.
- [File manager](05-file-manager.md) - choosing and managing brains.
- [Troubleshooting & FAQ](17-troubleshooting.md)
