# Chat and voice

*[Tiếng Việt](../02-tro-chuyen-va-giong-noi.md) · **English***

Chat is where you will spend most of your time with Naota. You type and Naota writes back, or you press the mic to call Naota and it talks to you. This page goes through the whole chat area: keyboard shortcuts, slash commands, the buttons under each message, choosing a voice, and asking Naota to make images.

If you have not done the first-run setup yet, read [Getting started and first-run setup](01-getting-started.md) first.

## What you can do in chat

Everything happens in one place:

- Type messages as in any chat app.
- Press the mic to call Naota and talk as on the phone; Naota sends your words by itself when you stop speaking.
- Naota answers in writing, and during a call it also speaks.
- Attach files or images to a message for Naota to read.
- Naota puts images, files, diagrams and HTML pages into its answers so you can look at them right there.
- The knowledge globe reacts to sound (it lights up while listening and while speaking).

Answers come from **the engine you chose**, not from Claude unless you chose it: Claude Code, ChatGPT (Codex), OpenRouter, OpenAI API, Anthropic API or Google Gemini API. The small badge next to the CHAT label shows the engine and model that REALLY answered that turn. Every engine can use Naota's tools and data sources through the MCP Hub, not only Claude. More in [Models and engines](10-models-and-engines.md).

While Naota is thinking, an activity chip shows at the bottom of the chat with three bouncing dots, a status line ("Naota is thinking...", "✓ Data received, analysing...", "✍ Writing the answer...") and a counter of seconds (the number only appears from the third second).

## Where to find it

There are **two** places to chat, and they share one conversation, so moving between them loses nothing.

### The main Naota screen

In the left rail, click **Brain map** at the top. It is also the screen the dashboard opens on (port 7777 unless you changed it), so it is already there when the page loads.

| Area | Where | What is in it |
|---|---|---|
| VAULT | Left column | The folder tree of the chosen brain, a **Find note...** box, two search modes **By name** / **By text inside**, and three buttons: **＋** (new file), **📁** (new folder), **⟳** (refresh the tree) |
| Knowledge graph and status | Middle | The network of notes, the status line (AT YOUR SERVICE, HEARING YOU...), and the **AGENTS** / **SKILLS** / **WORKFLOWS** counts at the bottom |
| CHAT | Right column | The chat history, the engine badge, and the **⛶** button that opens the Chat page |
| Message box | Bottom | One rounded card: attachments, the text box, then a row with **＋**, the model chip, the Effort chip, the Fast mode bolt, the pinned folder chip (if there is one), the mic and the send button (which turns into a stop button while a turn is running) |

The left column **no longer** shows a grid of business figure cards; it is the vault explorer, and clicking a note opens it for editing right there (see [File manager](05-file-manager.md)). Clicking the AGENTS / SKILLS / WORKFLOWS numbers takes you straight to the matching page in the **Your team** group.

### The Chat page

In the rail, **Chat** (near the top). This is a full-screen chat page without the globe or the vault tree:

- The left column is the **conversation history** (open, search, rename and delete old sessions).
- The top bar says **Chat with Naota**, with the engine badge on the right.
- The chat area, attachment chips, model bar and message box are **the very same** parts used on the main screen, so messages, attachments waiting to be sent and the turn in progress all stay as they were.

Use this page when you want the whole width for chatting. To see the globe and the folder tree again, go back to **Brain map**.

## Step by step

### Step 1: type a question

1. Click the box at the bottom (the one that says "Talk to Naota, type here, or drag and drop a file...").
2. Type your question.
3. Press **Enter** to send. For a new line inside the same message, press **Shift + Enter**.
4. Or press the send button (the arrow) at the right end of the box.

Naota's answer appears in the CHAT column on the right, a few characters at a time.

### Step 2: call Naota by voice with the mic button

The mic button (the large microphone to the left of the send button) **calls Naota**, like a phone call:

1. Press the mic button once. It turns red and becomes **End call**, and a **call bar** appears just above the chat: how the call is made (for example **ChatGPT Live**), what is happening (All ears, Naota is speaking, On it, Waiting), a call timer, a **Mute mic** button and an **End call** button.
2. Talk normally. Both sides appear as ordinary chat bubbles, so tables, files and task results still show in full.
3. To cut in while Naota is speaking, just talk; Naota stops reading to listen. The answer it was writing is still finished in the chat. Talking while Naota is answering does not stop it either: what you said is kept and answered as soon as the current answer is done. The call only ends when you hang up.
4. To end the call, press **End call** (on the call bar or on the mic button itself), or press **Esc**.

Naota chooses how to make the call: **ChatGPT Live** when your ChatGPT plan is connected, then Live using an API key if you have one, and otherwise the **Simple** way (the browser listens, an Edge voice speaks). If ChatGPT Live cannot start, the call moves to Basic and says so in one line. The Space bar no longer opens the mic.

The first time you use the mic, the browser asks for permission to use the microphone. Allow it. If you refuse, Naota cannot hear you and tells you the page needs microphone permission.

During a call, as soon as you start speaking, Naota **pauses** what it is saying to listen. If you really say a sentence within 2 seconds, Naota stops for good, and your next message includes the sentence it was cut off in, so it carries on from there instead of starting again. If it was just a cough or a noise, Naota goes on from where it paused. It measures loudness on the echo-cancelled mic signal (about 0.5 seconds of steady speech, clearly louder than the room), so Naota's own voice from the speaker does not interrupt it. This is always on.

Cutting in only works while the **mic is open**. With the mic off, a noise in the room will not open it again, even while Naota is speaking.

### Step 3: hear Naota answer

During a call, Naota **speaks every answer**. The graph pulses with the voice.

- Hanging up (the **End call** button, the mic button or **Esc**) makes it go quiet at once.
- When you type outside a call, Naota answers in writing only.
- There is no separate speaker button or voice switch any more: the call decides whether Naota speaks.

To change the voice, go to **Preferences → Speech**; see **Voice settings** below.

### Step 4: stop Naota in the middle of an answer

While Naota is thinking or speaking, the send button becomes a **stop button** (a square). Pressing it cancels the turn in progress and stops the voice at once, and the status goes back to READY. Typing **`/stop`** and pressing Enter does exactly the same.

**Esc hangs up; it does not stop the answer.** Esc switches off the mic and silences the voice, but the answer keeps being written and appears as text. Esc also closes any open popup. The "(Esc)" hint on the stop button is left over from an older version.

The stop button only stops **the session you are looking at**; other sessions running in the background carry on. See [Sessions](04-sessions.md).

### Sending more while Naota is working

You can keep typing and sending while Naota works, as in Claude Code or Codex. As soon as there is text in the box, the send button comes back next to the stop button (its tooltip says "Add this to the work in progress"); on a computer, Enter works too. The work in progress is **not stopped**:

- With Claude Code and the API-key brains, Naota reads the new message at its **next step** (after the tool call it is making) and acts on it. A correction is applied straight away; a new task is taken on too, alongside the first where possible, and both are answered.
- Codex (ChatGPT plan) also reads the new message during the turn, like pressing Enter in the Codex app: a message sent while Codex runs a command joins the next step, and one sent while Codex is writing its final answer makes it do one more round in the same turn to deal with it. To go back to the old way (the message waits for the next turn), set the environment variable `NAOTA_CODEX_STEER=0` and restart Naota.
- With Grok Build and Antigravity CLI (which run in one go and take nothing in on the way), or when Naota is already writing its final answer, your message **runs as the next turn** as soon as the current work is done. Nothing is lost.

A small line under your message says where it stands: "Naota will read this at its next step", "Naota has read this", "Naota gets to this as soon as the current job is done" or "Naota is working on this now". You can send several in a row; Naota reads them in order. To drop the current work completely, press stop as before.

The same goes for Telegram, Discord, Slack, Lark, Messenger and Zalo. In the past, the bot answered "Still on the previous message, send /stop" and threw your message away. Now it answers with one short line, "↪ Got it, Naota reads this at the next step of the current work" or "📥 Got it, Naota handles this right after the current answer", and then works in the two ways above. /stop ends the current work and drops whatever was waiting. Bots that talk to customers (human mode) keep the old way: no reply line, and follow-up messages are joined into the next turn.

## Slash "/" commands in the chat box

Typing **`/`** opens a command menu just above the box. It works **at the start of the box and in the middle of a sentence**.

Three session commands come first:

| Command | Name in the menu | What it does |
|---|---|---|
| `/new` | New conversation | Starts a new conversation |
| `/reset` | Reset session | Clears the context and starts again |
| `/stop` | Stop | Stops the answer in progress |

On the web version, `/new` and `/reset` both open a new conversation.

Just below them are **twelve system commands** (see the next section), then **all the skills of the chosen brain**. Each entry takes one line: the `/command` column has the same width for every row, so names and descriptions line up, and the groups (Commands, Agents, Workflows, Skill) have small headings. While you type to filter, the headings disappear and the group name moves to the end of the row.

A command you have typed in the box (at the start of the message, or the name of a real skill in the middle of a sentence) is **highlighted in orange**, so you can see which part Naota will treat as a command. A half-typed word that matches no command is not highlighted yet.

Using the menu:

- Keep typing to shorten the list. Matches on the slug come before matches on the name.
- **Up / down arrows** to move, **Enter** or **Tab** to choose, **Esc** to close. Clicking a row works too.
- Choosing a **session command**, or a **system command that needs nothing more**, runs it at once, without Enter. `/plan` and `/goal` need more text, so choosing them only puts `/plan ` or `/goal ` in the box.
- Choosing a **skill** puts `/slug ` **exactly where the cursor is**, keeping the text on both sides; carry on typing, then press Enter to send.

When you send a skill command, Naota turns it into a prompt: "Use the skill `<slug>` for this request: ... If no skill by that name exists, just handle my request normally."

### Calling a skill in the middle of a sentence

You do not always think of the skill before you start writing. Write the request first and put `/` where it fits: *"test using a skill mid-chat `/notes`"* runs the `notes` skill with the **rest of the text** as the request. Text before and after the command is joined into the request, so *"write me `/notes` about the meeting"* becomes the request "write me about the meeting".

A few rules so that nothing is mistaken for a command:

- The `/` must be **at the start of the message or straight after a space**. That is why `https://example.com/notes` and `3/4 of a cake` are never taken as commands.
- In the middle of a sentence, the command name must be a **real skill** in the chosen brain. `/home/user/notes` or `/does-not-exist` are sent as normal text.
- With several commands in one message, the **last one** counts (your most recent intention). A command at the very start of the box always comes first.
- **The three session commands (`/new`, `/reset`, `/stop`) and the twelve system commands only work at the start of the box**, and the menu does not offer them in the middle of a sentence: half-writing a message and accidentally triggering `/reset`, losing all the context, would do more harm than good. If a skill has the same name as a system command, the command wins at the start of the box, while in the middle of a sentence the skill can still be called as before.

More about skills in [Skills](06-skills.md).

### System commands

**Naota itself** handles these; they are not borrowed from Claude Code, so they work the same with any brain (Claude Code, ChatGPT, Grok, Antigravity or an API engine). The result appears as a tinted bubble in the chat; that bubble only exists on your screen, is not sent to the model and is not saved in the conversation.

| Command | What it does |
|---|---|
| `/help` | Lists the session and system commands |
| `/status` | The engine and model used for this conversation (fixed for it, or following the main model), the brain, how many messages, the latest context size, whether it is answering, the version |
| `/model` | Opens the model picker. Type `/model model-name` to switch directly: an exact match switches at once, and several matches are listed for you to pick from instead of guessing |
| `/brain` | Lists the brains. Type `/brain name` to switch (if the name fits several brains, Naota asks you) |
| `/retry` | Sends your last message again |
| `/usage` | Tokens and cost Naota has counted today and in total, plus the OpenRouter balance when a key is set |
| `/tasks` | Background tasks that are running, waiting for review, blocked or waiting in the queue. Warns you when "Auto-run" is off (tasks then just sit and wait) |
| `/compact` | Makes a long conversation shorter right now; see below |
| `/plan the-task` | One read-only turn that suggests a plan and does nothing outside |
| `/memory` | The list of the chosen brain's long-term memories, with entries you can click |
| `/export` | Downloads this conversation as a markdown file |
| `/goal the-target` | Naota keeps working by itself until the target is reached; see below |

#### `/compact` - making a conversation shorter

The longer a conversation gets, the more each turn costs and the fuzzier it becomes. Naota already does this by itself once a conversation gets very long; `/compact` lets you do it **now**. How it works depends on the conversation's brain, and Naota always tells you what it actually did:

- **API engines** (OpenRouter, OpenAI, Claude API, Gemini, Groq): older messages are folded into a summary, and only the last two question-and-answer turns are kept as they are. From the next turn on, Naota sends the summary instead of the whole history.
- **Engines on a subscription plan** (Claude Code, ChatGPT/Codex, Grok): most of the weight is in the thread the engine keeps itself (tool results, its inner loop), not in the history Naota saves. `/compact` drops that thread; at the next turn Naota opens a new one and loads the saved history again. There is no summary step, because a subscription has no API key for a separate summary request.
- With fewer than 4 messages, or when the brain keeps no thread of its own (Antigravity rebuilds from the history every turn), Naota says plainly that there is nothing to shorten.
- It is refused while the conversation is answering, because shortening in the middle of a turn would change the history that turn is reading.

#### `/plan` - just a plan

Type `/plan tidy the warehouse at month end`: Naota reads the data it needs, then gives you a short plan (the goal, the steps, what needs your approval, the main risks) and asks if you want to go ahead. That turn is **not allowed** to write files, send messages, post, create orders, change ads, queue background tasks or set reminders. Only when you agree in your next message does Naota really do it.

How firmly this is blocked depends on the brain, to be precise: with **Claude Code, Grok and Antigravity**, the `/plan` turn runs at the `suggest` permission level, so the tool gate really does block any outside action. With **ChatGPT (Codex) and the API engines**, for now there is only the instruction in the message, not a gate for that turn.

#### `/goal` - keep going until it is done

Type `/goal every order from today is reconciled`. Naota does one round, checks against real data whether the target is now met, and if not, **starts the next round by itself** without you having to push it. Each round leaves a short note saying what is still missing.

Naota says whether it thinks the goal is met, but **code decides whether to keep going**, so a target that can never be reached does not turn into an endless loop that burns tokens. The automatic rounds stop when:

- the target is met;
- **5 rounds** have run without meeting it;
- two rounds in a row report exactly the same thing missing (no progress);
- Naota asks you a question that you need to decide;
- a round fails, or Naota does not say whether the target was met;
- you type `/goal clear` or press the bin button on the goal bar.

Unlike `/plan`, `/goal` does real work (within the permissions you gave Naota), so write a target that is concrete and can be checked.

**The goal bar.** While there is a goal, a bar sits just above the chat box in every chat view: an icon, the goal's text, a timer showing how long it has been running, then three buttons: **delete**, **pause / resume** and an **arrow** that opens the details (the whole goal, which round out of five, what is still missing). With several goals (one per conversation), a **number** at the start of the bar shows how many; press it to open the list and press a row to open that goal's conversation.

- **Typing while it runs does not stop the goal:** a message you type while the goal is running is added to it. The round in progress reads it at its next step and every later round includes it, so you can adjust or widen the goal while Naota works. Each such message gives the goal one more round (10 at most). If the round in progress reports the goal met before it read your message, Naota still runs one more round for it.
- **Pause instead of stop:** pressing the chat's Stop button only pauses the goal (the timer stops). Press resume on the bar and Naota runs the next round.
- **Going to another conversation:** the goal is not lost; it waits. It only moves forward while its conversation is open, because the browser sends the automatic rounds into the chat you are looking at. Open that conversation again and it carries on.
- **Reloading the page:** the goal stays on the bar, paused; press resume to run the next round. The limit of five rounds still applies.

#### On Telegram

Telegram already had `/status`, `/model`, `/brain`, `/retry`, `/skills`, `/agents`, `/workflows`, `/reset` and `/stop`. It now also has `/usage`, `/tasks`, `/memory` and `/plan the-task`, which work the same way with plain-text replies. On Telegram, `/plan` is only an instruction (there is no gate at the hub); `/compact`, `/goal` and `/export` only exist on the web.

## When Naota asks you a question with buttons

When Naota has to guess something and a wrong guess would cause trouble (which period, which shop, which channel), it asks you and adds a row of buttons under its answer:

- One line with the question, sometimes with a short topic label in front.
- At most **4 answer buttons**, plus a **"A different answer…"** button.
- Pressing a button sends **exactly the text on that button** as your message. "A different answer…" sends nothing; it just puts the cursor in the box so you can write.
- Labels longer than 40 characters are shortened with "…"; whatever text the button shows is exactly what is sent, never anything else.

Only the **newest** row of buttons can be pressed. Once you answer (by pressing or typing), every older row is frozen, and scrolling back to press one does nothing. Naota always writes the question in words as well, so you can type an answer without using the buttons.

## Attaching files in chat

You can add files or images to a message for Naota to read. There are three ways:

1. Press the **paperclip** button (next to the mic) and choose files. You can choose several.
2. **Drag and drop** files from your computer onto the Naota window (a box shows where to drop them).
3. **Paste** them with Ctrl + V.

Pasting has one special rule: pasting an **image** attaches it as a file as usual. Pasted **text** of up to **12,000 characters and 150 lines** goes straight into the chat box, so you can read and change it before sending. Above either limit, a **Check the pasted text** box shows all of the text (you can scroll) with three buttons: **Paste right in**, **Send as .txt file** or **Cancel**. If you attach it, Naota still reads all of it, and the screen only shows a neat chip. This works in the main chat box and the team chat box; other boxes still take plain text.

Files show up as small chips above the message box. Wait until the chip says the upload is done, then type or say your request and send as usual. Press the ✕ on a chip to take that file out of the message.

What matters about how Naota treats files:

- **By default it only reads.** Naota reads the file (looks at images and describes them) and answers, and saves it **nowhere**. The drag-and-drop label that says files are saved into Sources is old text; in fact it only reads.
- **It only saves when you clearly ask.** To have Naota keep a file in the Second Brain, say so in the message, for example "save this to sources", "ingest this" or "write this into the second brain". Only then does Naota turn the file into a note and save it in the vault's Sources folder. See [Second Brain: memory, Wiki, INGEST](13-second-brain.md) and [File manager](05-file-manager.md).

## The "open file" chip: the file you are editing joins the conversation

There is a second kind of chip besides attachments: when you open a text file in the editor (see [File manager](05-file-manager.md)), Naota pins that file to the chat as an orange chip that says "open, click to keep editing".

It is different from an attachment chip in two ways: there is only **one** pinned chip (opening another file replaces it), and it **stays after you send**, because that file is part of the whole conversation, not something sent once. That is why you can say "clean up the overdue section" or "write me a closing paragraph" without naming the file, and Naota still knows which file you mean and writes straight into it.

The pinned chip is also **a way back**: press it and the file opens again in the editor exactly where you were (if it is already open, the view just scrolls to it without reloading, so text you have not saved is kept). Press **✕** on the chip to unpin it.

## Images, files and artifacts inside answers

It works the other way too: Naota can put images and files from the brain directly into an answer.

- **Images**: Naota writes `![description](attachments/image-name.png)` and the dashboard shows the real image in the chat bubble. Click the image to open that exact file on the **Documents** page.
- **Other files** (pdf, docx, xlsx...): Naota writes a markdown link that opens the file on the Files page.
- **Paths in backticks**, such as `Naota/loops/morning-report.md`, also become links that open the file.
- **Wikilinks** `[[Note name]]` become links like on Wikipedia: click one and Naota finds that note in the vault and opens it.
- Images that **can no longer be loaded** (cleared from the cache area, deleted by hand or renamed) show as a grey box saying **"Image expired"** instead of a broken icon. The brain's `attachments/` and `inbox/` folders are cache areas: they are cleared after 30 days or when they reach the 300MB limit.

### Artifact cards

Long or visual content does not fill up the chat; it is folded into a neat **artifact card**:

| Kind | Card label | When it becomes an artifact |
|---|---|---|
| HTML page | HTML page | A ```` ```html ```` block, or content beginning with `<!doctype html>` / `<html>` |
| SVG image | SVG image | A ```` ```svg ```` block, or content beginning with `<svg` |
| Mermaid diagram | Diagram | A ```` ```mermaid ```` block |
| Long source code | Code + the language name | A code block of 24 lines or 800 characters or more |

The card also shows how many lines there are and a "click to view" hint, with an **Open ▸** button on the right. Clicking the card opens a panel on the right of the screen with:

- Two tabs, **Live view** and **Raw code** (long code only has the source tab).
- A **⧉** button to copy the source, a **⇩** button to download it as a file, and a **✕** button to close the panel.
- **Esc** closes the panel too.
- Diagrams and SVG pictures can be **zoomed and moved**: the mouse wheel or a two-finger pinch zooms, dragging with the mouse or one finger moves it, and a double tap zooms in or back to fit. The bottom corner has **-**, **+** and **Fit to view** buttons. A picture opened in the editor works the same way.

Mermaid diagrams need a drawing library loaded from the Internet; with no connection, the panel says the library could not load and shows the source instead. ```` ```dataview ```` and ```` ```tasks ```` blocks do not become artifacts; they run and show as result tables; see [Tasks and Dataview in notes](19-tasks-and-dataview.md).

## Asking Naota to make images

Naota makes images right in the chat using **the ChatGPT plan you signed in to** (OAuth), with no extra OpenAI API key. Just ask, for example "make me a photo of a fish sauce bottle on a wooden table, dark background, landscape".

Behind the scenes, Naota calls the `naota_generate_image` tool (from the bundled `image-chatgpt` plugin) with three settings:

| Setting | Values | Default |
|---|---|---|
| `prompt` | What the image should show; the clearer the better (required) | none |
| `aspect_ratio` | `square` (1024x1024), `landscape` (1536x1024), `portrait` (1024x1536) | `square` |
| `quality` | `low`, `medium`, `high` | `medium` |

Images are saved in the chosen brain's `attachments/` folder, and then Naota adds `![...](attachments/...)` to the answer so you see it right there. Because `attachments/` is a cache area that is cleared after 30 days, copy anything you want to keep into another folder in the brain.

Things to know:

- **You have to connect ChatGPT first.** Without it, the tool says plainly that ChatGPT (OAuth) is not connected and sends you to the **Models** page to sign in. See [Models and engines](10-models-and-engines.md).
- Making an image is a `safe`-level action (it writes a file and uses quota), so background work running read-only will not make images by itself.
- AI-made images always carry a mark showing where they came from (Content Credentials). The **Preferences → Look & brain → Mark pictures made by AI** card reads "Always kept" and has no button to strip the mark, because Vietnam's Law 134/2025 (articles 7 and 11) forbids removing it. See [Getting started](01-getting-started.md).
- Outside the chat you can call it directly with `POST /image/generate` and the fields `prompt`, `aspect_ratio`, `quality`, `brain`.

## Summarising YouTube videos

Paste a video link into the chat and say what you want, for example "summarise this video for me" or "does this video mention the price". Naota reads the video's **subtitles** and answers from what is actually said, with the time of each main point.

Every kind of link works: `youtube.com/watch?v=...`, `youtu.be/...`, Shorts, live links, links with a playlist or a time in them, and links in the middle of your sentence.

Behind the scenes, Naota calls the `naota_youtube_read` tool (the bundled `youtube-read` plugin). It only **reads**, so background work in read-only mode can summarise videos too, and it works on **every engine**, including the six API engines that cannot open web pages themselves.

Things to know:

- **A video without subtitles cannot be summarised.** Naota says so plainly instead of guessing from the title. Most Vietnamese and English videos have automatic subtitles, but a video posted a few minutes ago may not have them yet.
- **Private, age-restricted or region-blocked videos** cannot be read either, and Naota says which of these it ran into.
- **"YouTube suspects this server is a robot" is not a problem with your video.** The real cause is **the IP's reputation**: YouTube flags the IP ranges of hosting companies, so the same video opens fine at home but is challenged on a VPS. Naota tries eight kinds of player before falling back to yt-dlp, so most of these cases get through by themselves. If you see that message, all nine ways were refused.
  - Trying again a few minutes later usually works, because YouTube blocks in waves.
  - If it keeps happening, the server's IP is badly flagged. The sure fix is to set the environment variable `NAOTA_YOUTUBE_PROXY` to a residential proxy and restart; see [.env configuration](16-env-configuration.md). Only YouTube traffic goes through it.
- **To see exactly which way failed**, run this on the server:
  ```
  python server/youtube_read.py <video link>
  ```
  It tries each way in turn and prints a table: which worked, which failed, what reason YouTube gave, and whether yt-dlp is installed. One run tells you what is wrong without guessing.
- **Long videos are cut short.** One read takes up to about 40,000 characters of speech (enough for a 60 to 90 minute video). After that, Naota says which minute it got to; say "keep reading" and it carries on.
- **For subtitles in another language**, say so, for example "read the English track". Otherwise Naota prefers subtitles in the interface language, then English, and always prefers subtitles written by people over automatic ones, because those have punctuation and give better summaries.
- Automatic subtitles often get names and numbers wrong. For numbers that matter, open the video at the time Naota gives and check.

## The buttons under each message

Move the mouse over a message (yours or Naota's) and a small row of buttons appears under it. On a phone, **tap** the message to show it.

| Button | Tooltip | What it does |
|---|---|---|
| Time | The full date, for example "Wednesday, 29/07/2026 14:05" | Only shows the time |
| ↺ | "Rewind to here" | Only on your messages. Asks first, then **deletes this message and everything after it** and puts the question back in the box so you can change or resend it; the conversation continues from there as if the deleted turns never happened |
| ⧉ | "Copy the text" | Copies the whole message; the button shows "✓ Copied" for a moment |
| Pin | "Pin to the contents list" | Only on Naota's answers. Pins the answer into the conversation's **contents** (the row of marks on the right, or the ≡ button on a phone): it sits in its place among your questions, with a pin instead of a number, and clicking it jumps there. Press again to unpin. A pinned answer always shows its buttons, with the pin in orange |
| Speaker | "Read it out" | Only on Naota's answers. Reads that answer out loud, even outside a call. While it reads, the button becomes a square "Stop reading aloud"; press it to stop |

Good to know:

- While a turn is running, ↺ is greyed out and cannot be pressed: press Stop first, then rewind.
- Rewinding really deletes, on the server too (reloading does not bring it back), and from the brain's memory of the chat: at the next turn, Naota only knows what is above. It cannot be undone, which is why Naota asks first.
- To ask the same question again without changes: rewind, then press send.
- Messages that are only an image with no text have no ↺ button (there is no text to put back).
- Messages saved before times were recorded simply show no time, rather than a made-up time.
- **Long** messages of yours (more than 10 lines or 900 characters) are folded, with **Show more** / **Show less** buttons.
- Every code block has its own **⧉ Copy** button in the corner.
- An answer that is still being written has no pin button yet: it appears as soon as the answer is saved. Pins are kept on the server, so another device shows them too; rewinding past an answer also removes its pin.
- The small line under an answer now only shows the engine, the model and the context mode. The token count has moved out of the chat; it is on the **Usage stats** page.
- If you have scrolled up to read something again while Naota is answering, the chat does NOT jump down; a **↓ New messages** button appears at the bottom for when you are ready.

## Choosing a model, Effort and the engine badge

The row under the text box has three controls next to each other:

- **Model chip**: shows the short name of the provider and model in use. Clicking it opens a picker with a **Find model...** box and a list of providers, each opening into its models. Providers that are not set up show a 🔒 with the line "+ Add an API key on the Models page to unlock".
- **Effort chip** (how hard it thinks): separate from the model chip because you change it more often. Clicking it opens a slider with six stops, **None / Low / Moderate / Deep / Very deep / Deepest**, with "Quicker" on the left, "Sharper" on the right and "Suggested" under Moderate. Drag it or use the arrow keys, Home and End. Antigravity models that have the level in their name (e.g. `-high`) lock the slider.
- **Fast mode bolt**: press it to switch it on and the bolt shows a moving orange wave; press again to switch it off. There is no on/off label; hover to see "Fast mode" and a note on the cost for the chosen brain. Brains or models that do not support it show a greyed bolt.

  | Brain | What Fast mode does | Notes |
  |---|---|---|
  | Claude Code | Switches on Claude Code's fast mode | Opus 5.5, Opus 5, Opus 4.8 only; charged to usage credits at twice the price |
  | Anthropic API | Sends `speed: "fast"` | Opus 5.5, Opus 5, Opus 4.8 only |
  | ChatGPT (Codex) | Uses the Fast tier (`priority`) | With the bolt off, Naota forces the normal tier, even when the model or the Codex settings default to Fast |
  | OpenAI API | `service_tier: "fast"` | |
  | OpenRouter, Gemini | `service_tier: "priority"` | Gemini: Tier 2/3 accounts only |
  | Grok, Antigravity, Groq, DeepSeek, Ollama | None | Greyed bolt |

  When a provider refuses Fast mode (the account cannot use it, a limit is reached), Naota sends it again at normal speed and the turn does not fail; hover over the bolt to see why. Background runs (loops, reminders, Kanban, teams) always use normal speed.

The badge next to **CHAT** (and at the top right of the Chat page) shows the **real** engine and model of the last turn, taken from the server, not from what the model says about itself. If the badge is not what you expected, believe the badge.

On a phone, the model chip stays in the message card next to the Effort chip, as on a computer, and the picker opens just above the card.

### Pinning a working folder

**Pin a folder to work in** in the **＋** menu lets a conversation work inside a folder, for example a code project. The list shows the folders in the brain with a search box; the last row, **Pick a different folder...**, chooses a folder outside the brain.

- Once it is pinned, a 📁 chip with the folder's name appears next to the bolt. Hover to see the full path; click it to change it or **Unpin it**.
- The pin is **for one conversation**: a new conversation starts in the brain as usual. Pinning in an empty chat takes the folder into the conversation from its first message.
- CLI brains (Claude Code, ChatGPT via Codex, Grok Build, Antigravity) run commands right inside that folder. API brains read and write files through the brain's tools, so they work with folders **inside** the brain; a folder outside the brain only works with CLI brains.
- The Coding page uses the same chip instead of its own folder button. The branch, worktree, restore point and permission chips stay on the Coding page.

## How Naota lays out its answers

In the web chat, answers are written to be **read**, not listened to:

- Short paragraphs of 2 to 4 sentences with a gap after each, instead of one long block.
- Lists of 3 or more things use bullets.
- **Bold** for figures, names and conclusions, the things you look for.
- Long answers with several separate parts get a heading for each part.
- Tables when the same details are compared across several things, for example revenue for three channels week by week.

Before this, Naota was told to write flowing sentences because people often used it by **voice**. That is no longer needed: the voice **removes markdown** (headings, bold, bullets, links, code blocks) before reading aloud, so layout that looks good on screen does not trip up the voice.

Short questions still get a one-sentence answer. Layout is there to make things easier to read, not to make every answer look like a report.

Plain-text channels are stricter because they cannot show formatting: **Telegram** and **Zalo** have no markdown tables, and the **terminal** has no tables, inline images or markdown links. All three still use ordinary bullets. See [Telegram](11-telegram.md) and [CLI in the terminal](24-cli.md).

> If Naota still answers in long blocks of text: most likely the brain's long-term memory still holds an old note such as "dislikes markdown tables, prefers short spoken prose" from when you used voice, and that memory is loaded into **every** turn. Open `memory/MEMORY.md` on the **Documents** page, find the line about how to answer, and delete it together with the matching file in `memory/facts/`. See [Second Brain, memory and wiki](13-second-brain.md).

## Voice settings

Everything about the voice is in **Preferences → Speech**. The page is a single card, and every field saves itself as soon as you change it; there is no Save button.

The card has two things:

- **The "Using: ..." line**: how calls are made right now, **ChatGPT Live**, **Live (provider name)** with an API key, or **Simple**. On Simple it also says which brain gives the quick replies, for example Antigravity CLI on your Google plan.
- **Naota's voice**: the list depends on how calls are made; see below.

When Naota had to fall back to a lower way, the "Using" line says why and what to do, for example connect ChatGPT on the **Models** page, install Codex CLI, or update Codex CLI to 0.153 or later.

### Naota's voice

Which voices you can choose depends on how calls are made:

- **ChatGPT Live**: 9 voices, juniper (the default), maple, spruce, ember, vale, breeze, arbor, sol, cove. **▶ Hear it** has ChatGPT read one short sentence on your own ChatGPT plan. The first time for each voice takes a few seconds and counts as a very short call on the plan. The browser keeps the sentence, so hearing it again uses nothing. If ChatGPT is not connected, Naota tells you where to connect it.
- **Live using an API key**: that provider's voices, with no preview button.
- **Simple**: 7 free Edge voices, Emma (the default), Hoài My, Nam Minh, Ava, Andrew, Brian, William. With an OpenAI API key on the **Models** page you also get the 11 OpenAI voices (alloy, ash, ballad, coral, echo, fable, nova, onyx, sage, shimmer, verse). From 6 January 2027 OpenAI drops fable, nova and onyx; Naota reads with ballad, coral and cedar instead. At the end of the list is **Your ElevenLabs voice**. **▶ Hear it** reads a sample sentence.

Choosing a voice also chooses the provider (Edge, OpenAI or ElevenLabs). The Edge voice is also saved on the server, so a voice chosen on your laptop is used on your phone too, and for voice notes sent through Telegram and Zalo. How fast it speaks is still saved per device.

**Male or female, and which voice speaks when.** Every voice in the list says Woman or Man, grouped into Women's voices and Men's voices. The top of the card tells you in words what you will hear: "The mic calls through ChatGPT Live, voice: Juniper · Female" and "Answers are read with: Hoài My · Female".

- On **ChatGPT Live** or **Live using an API key**, the card has two separate fields: **Voice on calls** (the voice during a call) and **Voice that reads answers** (chat answers and voice notes). Changing the second does not change the call voice.
- When the two are different genders (say a male call voice and a female reading voice), a yellow warning appears with a **Use ... for calls** button that changes the call voice to the same gender in one tap.
- After saving, **Stored** shows just under the field you changed.

If a paid voice fails (quota used up, wrong key, no network), Naota tells you about the error so you can try again or choose another voice. It does not change voices by itself. If a free Edge voice goes silent, another voice of the same gender reads instead, and Naota tries your voice again after a minute.

### More options

- **Calling route**: **Let it choose (recommended)**, **ChatGPT Live**, **Live using an API key** or **Simple**. Automatic tries ChatGPT Live, then Live using an API key, then Simple. If you pick one that is not ready, Naota uses the next one and explains why on the "Using" line.
- **Fast-answer model**: **Auto pick** (the default; shows which brain is used), **Main model (same as for typing)**, or one particular brain; one that is not installed or has no key is marked "(not ready)". This box (with its **AI model** box) only appears while calls use the Basic way, including when Automatic falls back to Basic; see **The Basic way and quick replies**. On ChatGPT Live or Live using an API key, the Live model listens and answers by itself, so the box is hidden.
- **AI model**: the model of the brain in use, for example `gemini-3.8-flash-low` for Antigravity or `haiku` for Claude Code. It starts on the provider's own model. Each brain remembers its own model, so switching brains never mixes up model names. Hidden when Main brain is chosen.
- **Reading speed**: 0.85× to 1.45×, 1.10× to begin with. Only shown with the Basic way.
- **ElevenLabs API key** and **Voice ID** (from ElevenLabs → Voices): only shown when the ElevenLabs voice is chosen. Leaving the key box empty keeps the key already saved.

OpenAI voices need an OpenAI API key on the **Models** page; the voice page no longer has a box for the OpenAI key.

### ChatGPT Live: calling Naota on your ChatGPT plan

**ChatGPT Live** uses the ChatGPT plan you connected on the **Models** page, with no API key needed. Naota chooses this way by itself when the ChatGPT plan is connected and the machine has Codex CLI 0.153 or later; there is nothing to pick.

- Press the mic and start talking: Naota listens all the time, answers in under a second, and you can cut in whenever you like.
- Small talk is answered at once. Anything that needs real data or an action (revenue, calendar, email, files, opening a page) is passed to the main brain you chose (Claude or another), which works with all your MCPs and tools; Naota reads you a summary and the full result (with tables) appears as a chat bubble. The spoken summary does not show up as a second bubble.
- If you add something like "ok, tell me when it's done" while Naota is working, it does not start again. A remark with something new in it (for example "add the cancelled orders too") is dealt with right after the current task.
- Change the voice in **Naota's voice** (9 voices; see above).
- The sound goes straight from the browser to OpenAI, so it also works when Naota runs on a VPS.
- Calls count towards your ChatGPT plan's usage.
- During a call, Naota does not switch to another way (and another voice) by itself. If reconnecting fails, it tries once more; if that fails too, it shows one line and waits, and speaking again makes it try again.

### Live with an API key

Without ChatGPT Live, Naota uses **Gemini Live**, **OpenAI Realtime** or **OpenAI GPT-Live**, with the Gemini or OpenAI API key you pasted on the **Models** page. You get lively voices, natural cutting in, and a written record of both sides in the chat. When real data is needed, the model passes the work to the main brain in the background and keeps talking, then tells you the result (the Gemini 3.1 models still wait silently, because Google does not support background work yet).

### The Basic way and quick replies

The Basic way listens through the browser and speaks with the voice you chose. Ordinary spoken turns get a quick reply in 1 to 2 seconds from a voice brain (the "fast lane"). Naota uses the first voice brain it can find on a plan you are already signed in to, trying Antigravity CLI first, then ChatGPT (via Codex), then Claude Code, and Grok Build last.

If there is none, spoken turns go to the main brain. Questions that need data, files or tasks still go to the main brain, all in the same conversation. To choose yourself, change **Fast-answer model** under **More options**; a brain you chose in an older version is kept.

### The listening ear: Vietnamese mixed with English

With the Basic way, the browser only hears one language, so a sentence like "Mở dashboard Facebook ads" often comes out as "Mở double Facebook add". The **listening ear** is a model that knows several languages and listens again to the sound of what you just said before the text in the bubble is fixed. The browser's rough text still appears straight away while you speak.

- Naota always chooses the ear itself; there is nothing to set. The ear from **the same company as the main brain** comes first: with ChatGPT as the brain, your **ChatGPT plan** listens (ChatGPT connected on the **Models** page is enough, no key); with Groq it is **Groq Whisper**; with the OpenAI API it is **gpt-transcribe**.
- With the **Vietnamese ear (offline)** installed from the **Tools** page, that ear listens first, on your own machine. It knows Vietnamese only, spells numbers out and writes no punctuation. When it hears nothing, the next ear listens.
- Claude, Antigravity and Grok have no speech-to-text on their plans, so with one of them as the brain, Naota uses the best ear it has, in this order: Groq, the ChatGPT plan, then an OpenAI key. With no ear at all, it keeps the browser's text as before.
- **Agents listen with their own ear**: an agent on one company's model has its chat dictation and the voice messages to its dedicated bot heard by that company. An agent left on Default follows the main brain. The Teams page (several agents at once) and the Conversations page use the main brain's ear.
- When an ear fails (network, quota, the plan refusing), the next ear hears that sentence. Voice messages on Telegram and Zalo follow the same order.
- **Each ear's model upgrades itself**: once a day, Naota asks Groq, OpenAI and Google for their models and uses the newest speech-to-text one (full size, stable, understands Vietnamese; never a preview, a lite version or an English-only one). The ChatGPT plan chooses its model on ChatGPT's side. If a company refuses the new model, the old one hears that sentence again and the new one is set aside for a day. To keep one Groq model fixed, put its name in `voice.stt_model`.
- **Tested before switching**: when a new model appears, it and the model in use both listen to the same 13 sample sentences (Vietnamese, English, and Vietnamese with English words such as "Mở dashboard Facebook ads") read by an Edge voice, and Naota counts wrong words and how many of the English terms were heard right. The new model is only used if it is **not worse**; otherwise the old one stays and that new model is not tested again for a month. Each test uses about a minute of audio per model and only runs when a company releases a model. The result is kept in `stt_models.json` in Naota's data folder, and the server log shows a `[stt gate]` line.
- To test with your own voice: record a few sentences, put them in `stt_bench/real/` in the data folder, and list them in `stt_bench/real/refs.tsv`, one line each: `file name<TAB>exact sentence<TAB>term|term`. The next test uses them too.
- Measured on 20 commands mixing Vietnamese and English: the browser got 41% of the words wrong, the Groq ear 14%. Each sentence takes about 1 second longer.
- If the ear fails, takes more than 8 seconds, or gives back a sentence very different from the draft (Whisper sometimes makes up sentences from noise), Naota keeps the browser's text and the turn is not lost.
- The message that is sent is the ear's text when there is an ear, otherwise the browser's text at the moment you finished the sentence. Once it is sent, the AI does not rewrite the message in the history.

### What the machine decides for you

- **A long silence pauses the line, and speaking starts it again**: on a ChatGPT Live call, after 30 quiet seconds Naota pauses the connection to save plan usage, and the call bar says "Waiting; just talk and Naota will hear". Just keep talking; you do not need to say its name: Naota starts reconnecting as soon as it hears your first few words, so it usually answers about 2 seconds after you stop. A TV or someone nearby speaking clearly also starts it again. There is no "Focused conversation" switch.
- **The screen stays on during a call**: phones cut off the microphone when the screen locks, so during a call Naota keeps the screen from switching off; after you hang up it can sleep as usual. Pressing the power button still ends the call.

These fields were taken off the page because the machine decides them:

- **Read answers aloud**: removed because it did the same job as the mic. During a call Naota speaks every answer; hanging up (the **End call** button, the mic button or **Esc**) silences it. When you type outside a call, Naota answers in writing only.
- **Listening language**: follows the interface language (an English interface listens in `en-US`, otherwise `vi-VN`). Vietnamese mixed with English is handled by the listening ear.
- **Send after silence**: fixed at 1.2 seconds. A level you chose earlier on that device is still used. Naota still waits longer after "và", "nhưng", "thì" (and, but, then) or a comma, and saying "khoan" or "đợi chút" (wait, hold on) still makes it wait.
- **Interrupt Naota by voice**: always on.
- **Conversation timing (experimental)**: removed completely.
- **Listening ear**: always chosen automatically; see above.
- **Conversation mode** (Standard, Fast lane, Live): replaced by the call path. The voice brain is now **Fast-answer model** under **More options**.
- **Often-misheard words**: Naota makes the list itself from the assistant's name and the names of connected MCPs. Words you saved before are still used.

## Making the chat bigger

When you have been chatting for a while on the main screen, press the **⛶** button in the corner of the CHAT panel to go to the **Chat** page: a full-screen chat, with the **conversation history** on the left (open, search, rename and delete old sessions; see [Sessions](04-sessions.md)) and the chat in the middle on the right so it is easier to read, with a taller box for longer messages.

To go back to the main screen, press **‹ Shrink** in the Chat page's title bar.

It is still **one single conversation**: chatting on the main screen or on the Chat page is the same thread, with the same model bar and the same attachment area. The enlarge button no longer opens a separate layer on top; before, there were two almost identical chat windows that behaved differently, which was easy to confuse.

## Asking for business figures

The fixed grid of figure cards in the left column has been removed. Before, every time you opened the dashboard, Naota checked the connected sources to fill that grid, using quota for something few people looked at.

Now, when you want figures, just ask in chat ("how is revenue today", "compare with last week"). Naota calls the right connected source (POS, sales channels, ads...) and answers in words, so it only runs when you really need it. More about data sources in [Connections and business data](09-connections-and-business-data.md).

## Charts, figure tiles and buttons in an answer

When an answer is based on real figures (revenue, orders, ad spend), Naota can draw them right in the chat:

- **Charts**, bars or a line, for a trend over days or weeks (up to 24 points and 3 series).
- **Figure tiles**: a few key numbers with how they changed, in red when they went down.
- **Buttons** (up to 4) when it needs you to choose quickly, for example "Approve draft A" or "Redo it". Pressing one sends that text as if you had typed it; a button gives no permission by itself.

These cards are drawn from data inside the answer, so they appear again when you reopen the chat. Telegram, Zalo and the terminal get a text version: a chart becomes one line of numbers per label, and buttons become a numbered list you answer with a number. Text in a card that looks like an API key is hidden before drawing.

## Naota remembers earlier conversations

Start a new chat that refers to an old one ("carry on with the fish sauce landing page from last time"), and Naota searches your other chats in this brain and adds up to 3 short extracts to the question for context. Only the owner's chats are searched (the main chat, chats with assistants, Naota Core); team chats, chatbots and customer conversations are never used. The extracts are not saved in the chat history. To switch this off, set `recall.enabled` to `false` in the settings.

## Voice notes

Ask Naota to "read it to me", "send a voice note", or say you would rather listen to a report than read it, and Naota uses the `naota_voice_note` tool: a short spoken message (up to 1000 characters) is saved as an mp3 in the brain's `attachments/voice/`. The chat shows a player next to the link. Telegram gets a real **voice message**, like a recorded one: a waveform, the 1.5x or 2x speed button, and "Voice message" in the notification (if the server has no ffmpeg, it gets the mp3 file as before). Naota still writes the words underneath. The voice is a free Edge voice chosen by the language of the text.

Reminders also have a **Say it out loud (with a voice message)** box: at the set time, the reminder or report comes with a voice note. If Naota is open on a computer or phone, the voice note plays straight away like a call (press play if the browser blocks it from playing by itself).

To have Naota **call you at a set time**, tick **Ring me like a call** (or say in chat "call me at 7am and read the sales report"). At that time, an open Naota tab rings and shows an incoming-call card with **Pick up** and **Not now**. Pick up starts the voice call just like the mic button (ChatGPT Live when it is set up, otherwise the basic voice): Naota reads the reminder or report briefly, asks if you need anything else, and the call carries on as usual. If nobody answers within 45 seconds, it counts as missed and the content stays in the chat. If no Naota tab is open, nothing rings: Telegram gets the message like any other reminder. This is a call inside the Naota app, not a call to a phone number.

## Keeping the prompt cache warm (Claude Code, Pro/Max plan)

A Pro/Max plan keeps Claude Code's prompt cache for one hour. After a longer break, the next message loads the whole conversation again, which uses a lot of allowance in a long chat. On the **Usage stats** page, the budget section has a **Keep the prompt cache warm** box: when it is ticked, about 50 minutes after the last message Naota sends one tiny request (no tools, nothing written to the conversation) that keeps the cache for another hour. It only does this within 2 hours of the last message, never while the chat is answering, and stops at once when the plan reports a usage limit or the cache has already gone cold. It is still background use of the plan, so it starts switched off.

## Using it on a phone

On screens narrower than 860px, the layout changes to fit:

- The navigation folds into a drawer: tap **☰** to open it, then tap the dark background, choose an item or press Esc to close it.
- The **+** button (new conversation) moves into the header. The model chip stays in the message card next to the Effort chip, as on a computer.
- The **System** group (brain picker, light/dark switch, the SYSTEM and MCP strips) moves to the bottom of the navigation drawer.
- The message box shows a shorter hint, "Speak or type to Naota…".
- The **🕘 History** button in the header is hidden (the **Chat** page has the history built in).
- There is no speaker button anywhere: the call (the mic button) decides whether Naota speaks.
- With no mouse to hover, **tap a message** to show its buttons; tap somewhere else to hide them.
- On the **Chat** page, the **🕘** button in the title bar opens and closes the history drawer, which slides in from the left.

## What the status line in the middle means

The line under the globe tells you what Naota is doing:

| What it says | What it means |
|---|---|
| READY | Doing nothing, waiting for you |
| LISTENING | Listening to you |
| LISTENING • ALWAYS | On a call; the mic stays open |
| THINKING | The brain is working on the question |
| SPEAKING | Naota is reading the answer out loud |

## Buttons and shortcuts at a glance

Buttons around the chat:

| Button | Where | What it does |
|---|---|---|
| ＋ | Start of the button row | Opens the menu: attach a file or photo, **pin a working folder**, pick a file from the brain, commands and skills "/", **Connections** (with their health), **Assistants and workflows** |
| Mic | Next to send | Calls Naota; during a call it becomes **End call** |
| Arrow | End of the button row | Sends the message |
| Square | Instead of send while running | Stops the turn in progress and stops speaking |
| ⛶ | Corner of the CHAT panel | Makes the chat bigger |
| 🕘 History | Top right | Opens the wide chat with the conversation history |
| Engine badge | Next to CHAT | The real engine and model of the last turn |
| Model chip | Button row under the text box | Changes provider and model |
| Effort chip | Next to the model chip | Slider for how hard it thinks |
| Bolt | Next to the Effort chip | Switches Fast mode on or off |
| 📁 Folder chip | Next to the bolt, only when pinned | The folder this conversation works in. Click to change it or unpin it |

Keyboard shortcuts:

| Keys | What happens |
|---|---|
| **Enter** | Sends what you typed |
| **Shift + Enter** | New line inside a message |
| **Ctrl + V** | Pastes an image, or pastes long text as an attached .txt file |
| **Ctrl + U** | Chooses files to attach |
| **/** (start of the box) | Opens the command menu; ↑ ↓ to move, Enter or Tab to choose |
| **Esc** | Hangs up the voice call; closes the command menu; closes the artifact panel. Does **not** stop the answer |

## Useful habits

- To say several sentences without Naota sending too early, call Naota (the mic button) and keep talking; only stop completely when you are really finished.
- To read in peace: hang up and type; Naota then answers in writing only.
- Send several screenshots at once by dragging them all into the window; Naota deals with each one.
- If you usually speak English, set the interface language to English (**Preferences → Basics**): Naota listens in the interface language.
- You can paste a whole long article into the chat box: Naota turns it into an attached `.txt` file and the chat stays tidy.
- To ask a question again with a few words changed: press **↺** on the old message, change it in the box and send, instead of typing it all again.
- The **⛶** button on the CHAT panel and the **Chat** item in the rail go to the same place; use whichever is nearer.

## When something goes wrong

- **A sentence you never typed appears in the chat.** Almost certainly the mic picked up noise in the room (music, TV, someone talking), turned it into text and sent it, because Naota sends as soon as a sentence ends instead of asking first. Look at the status line: **HEARING YOU** or **ALWAYS LISTENING** means the mic is still open, so press the mic button or **Esc** to close it. Naota speaking does not open the mic again after you hang up. To get rid of that stray message, start a new conversation; Naota cannot type into your chat box, and every background result appears as a bubble on the left.
- **The browser cannot hear.** Naota says the browser does not support speech and suggests Chrome or Edge. Open the dashboard in Chrome or Edge.
- **The microphone does not work.** The browser is blocking the microphone. Open your browser's permissions for the site, allow the microphone, then reload the page.
- **You press Esc but the answer keeps coming.** That is intended: Esc hangs up, switching off the mic and the voice, while the answer is still written as text. To stop the turn for good, press the stop button (the square) on the message box or type `/stop`.
- **You cannot hear Naota.** Naota only speaks during a call, so press the mic to call. If it is still silent during a call, check the computer's volume, then press "▶ Hear it" in **Preferences → Speech** to test the voice on its own. If you use an OpenAI or ElevenLabs voice, see whether Naota reported a voice error (quota used up, wrong key, no network); Naota does not change to another voice by itself.
- **Typing "/" shows no menu.** The menu only opens when "/" is at the start of the box with no space after it. If there are still no skills in it, the chosen brain has no skills switched on.
- **Pressing one of Naota's answer buttons does nothing.** That row belongs to an older turn and froze when you sent a new message. Just type your answer instead.
- **An image in the conversation became a grey "Image expired" box.** The file was in the `attachments/` cache area and was more than 30 days old, or was cleared when the 300MB limit was reached. Ask Naota to make it again, and next time copy important images into another folder in the brain.
- **A diagram does not draw, only the code shows.** The diagram library comes from the Internet; the machine is offline or blocked. The content is still there on the source tab.
- **Asking for an image says ChatGPT is not connected.** Go to the **Models** page and sign in to ChatGPT (OAuth), no API key needed, then try again.
- **An empty answer.** If the answer area suggests trying again or changing model, the chosen model may be having problems. See [Models and engines](10-models-and-engines.md) to change model or engine.
- **A file never finishes uploading.** A big file or a slow network; the file chip gives the exact error (upload timeout, server error). Try a smaller file or check your connection.

## See also

- [Sessions](04-sessions.md) - saving, reopening, renaming and deleting old conversations.
- [Skills](06-skills.md) - writing skills and calling them with `/slug`.
- [Models and engines](10-models-and-engines.md) - the providers and how to change engine.
- [Connections and business data](09-connections-and-business-data.md) - connecting data sources to ask for real figures.
- [File manager](05-file-manager.md) - the VAULT column and the Files page.
- [Tasks and Dataview in notes](19-tasks-and-dataview.md) - `dataview` and `tasks` blocks in answers.
- [The Telegram channel](11-telegram.md) and [Zalo](12-zalo-agent-mcp.md) - chatting with Naota outside the dashboard.

Still stuck? Read [Troubleshooting and FAQ](17-troubleshooting.md).
