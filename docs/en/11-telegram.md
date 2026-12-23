# Telegram channel

*[Tiếng Việt](../11-telegram.md) · **English***

Switch on the Telegram bot and you can ask Naota things from your phone without opening the dashboard. You write to the bot as you would to a person, and Naota answers with the same brain and memory that run on your computer or VPS.

## What you get

- You make your own Telegram bot (it is free), paste its token into Naota, and allow only your own account to use it.
- Once it is on, every normal message you send the bot gets an answer from Naota. The bot shows Telegram's "typing" sign and also sends a status message whose text changes as the work goes on.
- Short commands (starting with `/`) let you check the status, change the model, stop an answer that is running, start a new conversation and save notes into the brain.
- Over Telegram Naota keeps all its MCP connections and skills: asking for sales figures or ads data, reading and writing vault files all work. This is true for EVERY engine (Claude Code, ChatGPT/Codex, OpenRouter, Claude API, OpenAI API), because Naota's tools go through the MCP Hub instead of belonging to a single engine.
- Files travel both ways: you send pictures and documents for Naota to read, and files Naota makes during a turn are sent back to you.
- **Speaking instead of typing**: hold the microphone, say a sentence, and Naota writes it down and acts as if you had typed it. This needs one "ear": a connected ChatGPT plan, an API key (Groq, OpenAI, Gemini), or the offline ear.
- **Voice messages from Naota**: ask Naota to "read it to me", or switch on **Say it out loud** for a reminder, and the bot sends a voice message just like a recorded one.
- Answers run in the background, so while one is running you can still send `/stop` to cut it off.

Engines and models are covered in [Models & engines](10-models-and-engines.md); MCP tools in [Connections & business data](09-connections-and-business-data.md).

## Where to set it up

1. Open the Naota dashboard (`http://localhost:7777` by default).
2. In the left rail, open the **Connections** group and click **My channels**.
3. There you find the **Telegram** card, with a switch for the bot, the Bot token, the allowed Chat IDs, and 2 buttons: **Save and turn on** (**Save** once the channel is on) / **Try sending**.

## Before you start: a Bot token and a Chat ID

You need both of these. Get them in the Telegram app (on your phone or computer).

### Getting the Bot token (from BotFather)

1. In Telegram, look for **@BotFather** (it has a blue tick) and open the chat.
2. Type `/newbot` and answer the questions: a display name for the bot, then a username that ends in `bot` (for example `my_naota_bot`).
3. BotFather gives you a token like `123456789:ABCdef...`. That is the **Bot token**. Keep it secret: whoever has it controls the bot.

### Getting your Chat ID (and other people's)

A Chat ID identifies one Telegram account. Naota uses it as a guest list: only IDs on the list can talk to the bot.

1. In Telegram, look for **@userinfobot**, open the chat and press Start.
2. It answers with `Id: 123456789`. That number is your **Chat ID**.
3. Write it down for the next step.

To let others (a partner, staff...) use the same bot, each of them does those 2 steps to get their own Chat ID. Each person must also open your bot and press **Start** once, because Telegram only lets a bot write to people who have started it.

## Step by step

### Step 1: set up the bot and switch it on

1. On the dashboard, open **My channels** (in the **Connections** group) and choose the **Telegram** tab.
2. In **1. Link the bot**, paste the token into **Bot token**. (When a token is already saved, "✓ saved" appears next to the label; leave the box empty to keep it.)
3. In **2. Who may use it**, paste the Chat ID into **Allowed chat IDs**. For several people, separate the IDs with commas, for example `123456789, 987654321`.
4. Press **Save and turn on** at the bottom of the tab.

Naota saves the settings and starts the bot straight away (there is no separate restart button). The label beside the channel name says "Booting", then "Live" a few seconds later. To pause the bot later, flip the **switch** at the top of the tab. It works at once, without Save, and the token is kept.

### Step 2: make sure the bot is listening

The coloured label beside the channel name, and the box just below it, show the bot's real state (the dot on each tab means the same, so you can check all six channels at a glance):

| Status line | What it means |
|---|---|
| 🟢 Getting messages | All is well; write to the bot and Naota answers. The line also shows how many chat IDs are allowed, or warns that "ANYONE can message it (no ID limit yet)" |
| ⚪ Not set up | There is no token yet. Do step 1, then press Save and turn on |
| ⚪ Off | A token is saved but the switch is off. Flip the switch to start it |
| ⏳ Starting the bot | The bot was just switched on; wait a few seconds |
| 🔴 409 | The same token is being used somewhere else, or a webhook is still set. See "When something goes wrong" below |
| ⚠ Bot error | Some other error, explained on the line |
| ⚪ The bot is off | The bot has stopped (and was not switched on again) |

Keep this in mind: a test that works does NOT mean the bot is listening. The test only shows the token and Chat ID are right. The bot is listening only when the status line says 🟢 **Getting messages**.

### Step 3: send a test message (if you like)

1. Press **Try sending**.
2. If the token and Chat ID are right, Naota sends your Telegram chat the message "✅ Naota Telegram connected. Send any question." The status line says "✅ Test message sent." (with several IDs, "✅ Test sent to 2/3 IDs." along with the error for the ID that failed).
3. If the token and Chat ID have not been saved yet, the test button says what is missing. Press Save and turn on first, then test again.

### Step 4: ask Naota through Telegram

1. Open the chat with your bot in Telegram.
2. Ask anything as you would in a normal chat, for example "What tasks do I have today?" or "Summarise my vault for me".
3. The bot shows "typing" and a temporary status message, then sends the answer. Long answers come in several messages.
4. If you ask something else while it is still answering, the bot replies "⏳ Still handling the previous question. Send /stop to cancel and ask again." Each person gets 1 turn at a time.

## The status message updates itself and stays as a record

As soon as your question arrives, the bot sends a real message: **🤔 Naota is working…**. That message is NOT sent again and again; it is **edited where it is** as the work moves on, always starting with ⏳:

| What you see | What Naota is doing |
|---|---|
| 🤔 Naota is working… | The question has just arrived and the turn is starting |
| ⏳ ⚙ Calling: `<tool name>` | The Claude engine is using a tool (Read, Write, an MCP tool...) |
| ⏳ ⚙ Calling tool: `<tool name>` | An API engine (OpenRouter, OpenAI API, Claude API) is using a tool through the MCP Hub |
| ⏳ ✓ Results in, analysing… | The tool sent back data and the engine is reading it |
| ⏳ ✍ Writing the answer… | The answer is being written |

Good to know:

- The status message changes at most **once every 2.5 seconds**, so do not expect it to flicker. This keeps Telegram from slowing the bot down for sending too much.
- It is **sent silently, so your phone does not buzz**. It is only there to look at while you wait. A whole turn makes exactly one notification: when the real answer arrives, and that notification shows the answer itself.
- When the turn is finished, the bot **does not delete the status message any more**. Its last edit turns it into a neat record line, and the answer arrives as a new message below. It used to be deleted, which made many people think the bot had broken.
- The record line shows which tools the turn used and how long it took, for example `⚙ pos_statistics · Read · 8s`. A turn that needed no tools shows `✓ Answered directly · 3s`. This is how you can tell a figure really taken from the POS from a plain answer, and it stays in the chat for later.
- If you type `/stop` while it runs, the status message becomes **⏹ Stopped.** and no answer follows for that turn.
- The "⚙ Calling..." line is your proof that Naota is really using MCPs (POS, ads, calendar, files...) instead of making something up.
- These status messages only appear on **your own Naota bot**. A [dedicated chatbot](25-chatbots.md) that talks to customers hides all of this and only shows "typing…", so it feels like a person.

## Sending files to the bot, and getting files from it

The bot handles files in both directions. When you are out, it is the quickest way to get a photo or a document into the brain.

### You send a picture or file to the bot

1. Send the picture or document straight into the chat, with a caption if you want to say what to do with it.
2. The gateway downloads it into `inbox/telegram/` **of the brain chosen for your Telegram session** (changed with `/brain`) and adds that path to the message for the engine to read.
3. Naota reads the file where it is and answers as usual. Files with the same name are not overwritten: Naota adds `_1`, `_2`.

Limits to remember:

- **Downloads stop at 20MB** (a limit of Telegram's bot API, not of Naota). For bigger files the bot says it could not download it and suggests another way to send it.
- **Voice messages ARE understood**; see the next section.
- **Naota cannot watch videos or video notes.** The bot politely asks you to type, send a voice message, or send it again as a document.
- A caption can be a command too. A photo of an invoice with the caption `/notes steel tube invoice today` runs the `/notes` command on that very photo, instead of treating everything as plain text.
- `inbox/` is a **cache**, not a place to keep knowledge: files older than **30 days**, or anything past **300MB** in total, are cleaned up automatically. To keep something for good, ask Naota to turn it into a `.md` note or move it to another folder in the brain. See [File manager](05-file-manager.md).

### Speaking to the bot (voice messages)

Hold the microphone button in Telegram, speak, and let go. Naota writes down what you said and acts exactly as if you had typed it. That is ideal while driving or with your hands full.

**You need one ear** (the part that turns speech into text). Any one of these will do:

- A **ChatGPT plan** connected on the **Models** page: signing in is enough, no key needed.
- An **API key** from Groq (from [console.groq.com](https://console.groq.com), which has a free tier), OpenAI or Google Gemini, pasted on the **Models** page.
- The **offline ear**: install it on the **Plugins** page, under **Software installed here**, to turn speech into text on the machine itself, with no key.

Without any of them, a voice message makes Naota reply that it needs an ear and explain how to get one, rather than saying nothing. As soon as one is there, the next voice message is understood, with **no bot restart**.

Things to know:

- **With several ears, Naota tries them one after another.** The ear of your main brain's provider goes first; if it is out of quota or fails, the next one takes over. Keys are shared with chat, and you do not have to change your main model.
- **Naota understands Vietnamese** (the language hint given to Whisper stops short sentences being taken for another language and translated).
- **Actions that affect the outside world are confirmed first.** For sending messages, publishing, booking, spending money or editing files, Naota starts with a line "I heard: ..." and waits for you to confirm. Machines can mishear, and those actions cannot be undone. Asking for figures, looking things up and summaries happen straight away, without confirmation.
- **Recordings are not kept in the brain.** Naota writes down the words and keeps no `.ogg` file in `inbox/`.
- A voice message with the caption `/notes` still runs that command, using what you said as the content.
- If nothing could be understood (silence, too much noise) or every ear fails, the bot says why and asks you to type. It never just stays quiet.

The Zalo channel understands voice messages too, using the **same ears**: set one up once and both channels work. See [Zalo Bot channel](26-zalo-bot-channel.md).

### Naota sends you voice messages

Ask Naota to "read it to me" or "send a voice note", or tick **Say it out loud** when you make a reminder (you can also say it in chat: "wake me at 7am and read it aloud"). The bot sends the answer as text plus a **voice message** exactly like a recorded one: a sound wave, the 1.5x or 2x speed button, and "Voice message" in the phone's notification.

- A voice message holds up to 1000 characters, read in the voice chosen under **Settings → Voice**.
- The Naota server needs ffmpeg. The Docker image and the Linux and macOS installers already include it; the Windows install does not, so add ffmpeg there. Without ffmpeg, or if you turned voice messages off in Telegram's privacy settings, the bot sends an mp3 file instead.
- Telegram does not play a voice message by itself when it arrives, and Telegram bots cannot make calls (a Telegram limit). To be woken by a real ringing sound, use the phone's alarm, or **Phone me when it is due** while a Naota page is open.

### The bot sends files back to you

Files Naota makes during a turn are **attached right after the answer**, without you asking. Three kinds count:

- Files Naota wrote with the Write tool during that turn.
- Files whose full path appears in the final answer.
- Pictures and files from the vault embedded as relative markdown, for example `![](attachments/photo.png)`, which is exactly how a newly made picture comes back.

Limits and behaviour:

- At most **10 files per turn**, each under **50MB** (Telegram's limit for documents).
- Only files **made or changed during that turn** are sent. Naming an old file does not make the bot send it again, which avoids spam.
- Pictures (`.jpg .jpeg .png .webp .gif`) under **10MB** are sent as photos (you can preview them in the chat); everything else goes as a document. A picture Telegram refuses is sent as a document instead.
- When a picture was sent separately, its `![...](...)` markdown line is taken out of the answer, so you do not see a stray bit of text next to the actual photo.
- If sending fails, the bot says so clearly: "⚠ Could not send file `<name>`: `<reason>`".
- The text comes first and the files after, so it reads naturally.

## When Naota asks back with a numbered list

On the dashboard, when Naota must ask about something important (which period, which shop...), it shows buttons. Telegram is plain text with no such buttons, so Naota turns the choices into **a question and a numbered list** (up to 4 choices):

```
Revenue for which period?
1. This week
2. This month
3. This month against last month
```

Answer with just the number, for example `2`, or write what you want in words. Naota reads the number in light of the question it just asked, so you need no special format.

## Short commands in Telegram

Type `/` in the chat (or press the bot's Menu button) to see the list of commands:

| Command | What it does |
|---|---|
| `/help` | Shows the guide and the command list |
| `/status` | Shows the provider, model and brain in use, and whether the bot is busy answering |
| `/skills` | Lists the skills in the vault (type `/skill-name` to use one) |
| `/notes` | Saves the message (with pictures) into the brain's Sources. Type `/notes <content>`, or send a picture with the caption `/notes ...` |
| `/agents` | Lists agents and says whether one is running |
| `/workflows` | Lists workflows |
| `/model` | Shows or changes the model. `/model` on its own opens a picker with buttons; or type a name (for example `/model sonnet`) |
| `/brain` | Shows or changes the brain (vault) for YOUR session only. `/brain` on its own opens a picker with buttons; or type a name (for example `/brain Kim Khi`). After switching, the conversation starts over so the new brain's memory is loaded; other people and the dashboard are not affected. Files you upload go into the chosen brain's inbox |
| `/retry` | Sends your last question again |
| `/usage` | Tokens and cost Naota has measured today and in total, plus the OpenRouter balance when a key is set |
| `/tasks` | Background tasks that are running, waiting for review, blocked or queued in the brain chosen for this session. Warns you when "Auto-run" is off |
| `/memory` | The long-term memory index of the brain chosen for this session |
| `/plan <task>` | One read-only turn that suggests a plan and does nothing outside. On Telegram this is an instruction to the model, without the hub-level lock the web version has |
| `/stop` | Stops the running answer at once |
| `/reset` | Starts a new conversation (forgetting the earlier context) |
| `/cli` | Switches to the Claude engine (Claude Code) |
| `/or` | Switches to the OpenRouter engine (chat + multi-model MCP) |

`/notes` has no special handling inside the bot: it goes the normal skill way, so it also needs an engine other than OpenRouter (see below). The skill itself is described in [Skills](06-skills.md).

More about `/model`:

- The `/model` picker: first choose a CONNECTED provider (the one in use has a ✓ and a count of its models), then a grid of models in 2 columns, 8 per page, with ◀ ▶ to turn pages. The models come STRAIGHT from the provider (OpenRouter shows all several hundred, Antigravity shows exactly the Antigravity IDE lineup), not from a fixed list.
- You can also type a name: a name with a `/` (for example `openai/gpt-4o`) is an OpenRouter model; `gpt-...` or `...-codex` is a ChatGPT model (which needs OAuth); anything else (`opus`, `sonnet`, `fable`) is a Claude model.
- The picker shows **all 10 providers**, like the Models page on the dashboard, **Antigravity CLI** included. It used to be a hand-written list of 5 rows, so newer providers could not be chosen from a phone. Providers with no models listed (usually: the CLI is installed but not signed in) are hidden to keep things tidy, except the one in use.
- With `/model <model name>`, Naota looks the name up in the real lists of your connected providers and switches to the right one. If the name exists at several providers and none of them is in use, it asks instead of guessing, because a wrong guess quietly changes which account pays (a subscription versus per-call API billing).
- **Changing the model in Telegram fixes it for THAT chat only.** It no longer changes the main model on the web, and other Telegram chats keep following the main model. A chat without a fixed model follows every model change you make on the web. `/model theo` removes the fixed model, `/model ghim` fixes the model the chat is using now; `/status` says whether the chat has a fixed model or follows the main one.

## MCP and skills in Telegram

- **Every engine can use Naota's MCP through Telegram**, because tools go through the MCP Hub instead of belonging to one engine. The bot's own `/help` says so: ChatGPT/Codex and OpenRouter can both use Naota's MCP. You see it happen when the status message shows "⚙ Calling tool: ...".
- Use a skill with `/skill-name`. One case is blocked here: on the OpenRouter engine, typing `/skill-name` makes the bot say "⚠ Skills need the Claude CLI engine. Send /cli to switch, then /skill-name again."
- Changing engine from Telegram: `/cli` goes back to Claude (the bot answers "✅ Provider: Anthropic (Claude Code), full MCP, POS/Ads/vault questions work."), `/or` moves to OpenRouter (the bot answers "✅ Provider: OpenRouter (`<model>`), chat + multi-model MCP."). This changes it for the whole Naota system (the dashboard and the bot share one model setting).
- `/or` needs an OpenRouter key set on the [Models & engines](10-models-and-engines.md) page; without one the bot says "⚠ No OpenRouter key, set it in Models on the dashboard first."

## Keeping the bot to yourself

- The **Allowed chat IDs** box is the guest list. Only Telegram accounts whose ID is on it can talk to the bot. Anyone else gets: "You are not allowed to use this Naota bot."
- If you leave the Chat ID box empty, anybody who finds the bot can use it. Do not leave it empty: the bot can reach your vault and your figures. Always put in at least 1 Chat ID.
- To share one bot with more people, add their Chat IDs separated by commas and press **Save**. **Try sending** writes to ALL the IDs and tells you which failed (usually someone who has not pressed Start).
- Each person gets **their own conversation thread**: the context of each Chat ID is kept apart, and two people can write at the same time without waiting for each other. `/reset` and `/stop` only affect the sender's own session. Still, everyone shares **one vault and the same permissions** (anyone can read and change your data, figures and brain), so only add IDs you trust. To keep data completely separate too, run a separate Naota and bot for each person.

## Who gets the background notifications

When several people share a bot, you need to know whose phone each notification goes to. Not everything goes to everyone.

| Kind of notification | Who gets it |
|---|---|
| The result of each round of a loop in [Recurring jobs](08-recurring-jobs.md) | EXACTLY the person who asked for the loop, if that ID is on the guest list. A loop asked for in a web chat reports to that chat. With nobody attached, **the owner's Telegram** (see below the table) |
| A finished Kanban job, see [Work / Kanban](21-kanban-work.md) | The same: whoever asked, or the owner's Telegram if unknown |
| A reminder that is due | The chat_id that set it. A reminder without a chat_id goes to the owner's Telegram |
| A loop pausing itself | The owner's Telegram |
| The engine-down warning (the brain stopped answering) | The owner's Telegram, once per outage |
| A Zalo message that matches a rule, see [Zalo channel](12-zalo-agent-mcp.md) | The owner set in the listener settings; if none is set, the first ID |

**The owner's Telegram** is the ID in the **Your Telegram (gets the reports)** box; it must also be on the guest list. With only one ID on the list there is nothing to fill in. With several IDs and that box empty, reports attached to nobody stay on the web (the bell and the Naota Core chat).

In short: **results of work go to the person who asked for the work**, and **system warnings go to the owner**, not to everyone who shares the bot.

## Telegram chats are kept with the dashboard history

Every Telegram exchange is saved just as if you had chatted on the dashboard: in the conversation history, in the brain's memory log, and in the self-learning loop. In the 🕘 History sidebar, conversations from the bot have a **TG** label so you do not mix them up with ones you started on the web. See [Sessions](04-sessions.md).

Conversations belong to the **brain chosen for your Telegram session** (changed with `/brain`), so they only appear while the dashboard is showing that brain.

### Why Telegram chats are split into pieces

On the dashboard you press "＋ New conversation" yourself, so a conversation never grows for ever. On Telegram hardly anyone types `/reset`, so each Chat ID would otherwise be stuck in one endless conversation that is slow to open. Naota starts a **new conversation** when:

- you have not written for more than **12 hours**, or
- the current one is long enough (about **100 exchanges**), or
- you type `/reset`, change brains with `/brain`, or the server restarts.

What matters: this only affects **the archive you read back later**, and does **not change Naota's memory while you are chatting**. You keep writing as usual and Naota keeps the thread; the dashboard just shows the history in pieces that are easy to read, instead of one huge block.

Telegram pieces older than **30 days** are archived so the list does not overflow. They are archived, not deleted: search still finds them.

## Checking how the bot is doing

There are two ways:

1. On the dashboard: open **My channels** (in the **Connections** group) and read the status on the Telegram tab (explained in Step 2). This is the quickest and clearest way.
2. In Telegram: type `/status`. The bot tells you the provider, model and brain in use, your session, and whether it is busy or free.

The **System** section at the top of the **Settings** page also shows Telegram as "On" or "Off" at a glance, with a button that takes you to the **My channels** page, where the detailed settings are.

## Buttons and fields at a glance

| Button / field | Where | What it does |
|---|---|---|
| The switch at the top | Telegram tab, My channels page | Turns the bot on or off AT ONCE, without Save. The token is kept while it is off |
| Bot token | Telegram card | The token from BotFather. Once saved, leave the box empty unless you are changing it |
| Allowed chat IDs | Telegram card | The guest list. Separate several IDs with commas |
| Save and turn on / Save | Telegram card | Saves the settings and restarts the bot at once |
| Try sending | Telegram card | Sends a test message to every ID on the guest list. It does NOT prove the bot is listening |

## Tips

- After changing the token or the Chat IDs, always press **Save** again. Naota restarts the bot with the new settings, and nothing else is needed.
- Telegram splits very long answers into several messages in a row; they read normally.
- To ask about something completely new without the old context, type `/reset` first.
- If the bot goes off track or you asked the wrong thing, type `/stop` to cut it off, then `/retry` if you want the same question again.
- A photo of an invoice, a business card or a price list with the caption `/notes ...` is the quickest way to put something into the brain while you are standing in a shop.
- Before sending a picture or file, check that `/brain` points at the brain you want: the file goes into that brain's inbox, not the default one.
- Telegram cannot show markdown tables, so Naota is told to answer on this channel in short message style, using bold, italics and `code` instead of tables.
- On a VPS, protect the dashboard with a password on the [Security & accounts](14-security-and-accounts.md) page as well as setting Telegram Chat IDs.

## When something goes wrong

**The status line says 🔴 409.** The same bot token is being used somewhere else (another copy of Naota, another machine, or a leftover webhook). A token can only run in 1 place. The Naota bot removes webhooks when it starts; if 409 keeps coming back, stop the other Naota or make a new bot token with BotFather. Then press **Save** again.

**Try sending says the token or Chat ID is missing.** You have not saved both. Fill in the token and Chat ID, press **Save and turn on**, then test.

**The test works but the bot does not answer your messages.** Testing and listening are different things. Check that the status line says 🟢 **Getting messages**. If it shows ⚪ or 🔴, do what that line says (switch it on again, or fix the 409).

**Writing to the bot gives "You are not allowed to use this Naota bot."** The Chat ID in Naota is not the one of the account writing to it. Get the right Chat ID from @userinfobot, paste it into the Chat ID box and press Save.

**The "🤔 Naota is working…" message never changes.** That turn has not used a tool yet, so there is nothing to show, or the engine is waiting. When it is done it turns into a record line (`⚙ ...` or `✓ Answered directly`). If it stays on "🤔" and no answer follows, that turn failed; check the status on the **My channels** page.

**Typing `/skill-name` says the Claude CLI engine is needed.** You are on the OpenRouter engine. Type `/cli` to go back to Claude, then use the skill again.

**You sent a file and Naota says it cannot read it.** Check 2 things: whether the file is over 20MB (Telegram's bot API download limit), and whether it is a video or video note (Naota cannot watch those; send it as a document or type instead).

**A voice message says an ear is needed.** Nothing on this machine turns speech into text yet. Connect a ChatGPT plan on the **Models** page, or paste a Groq key (console.groq.com, free tier), an OpenAI key or a Gemini key, or install the **offline ear** on the **Plugins** page, under **Software installed here**. No bot restart needed.

**Naota mishears you.** Hold the phone closer, speak slowly, and avoid noise. Very short phrases (one or two words) are also easy to mishear; a whole sentence works much better. For actions that affect the outside world, Naota reads back what it heard before acting, so you have a chance to correct it.

**Naota says it made a file but you did not get it.** Only files made or changed in that same turn, under 50MB, up to 10 per turn, are attached automatically. For an older file, ask Naota to send it again by name.

**An old picture in the conversation shows a grey "Image expired" box.** The media cache (`attachments/` and `inbox/`) cleaned up files older than 30 days or past the 300MB limit. Anything already turned into `.md` notes is untouched.

**You changed the settings but the bot behaves as before.** Wait a few seconds and reload the **My channels** page so the status updates. If it still is not 🟢, see [Troubleshooting & FAQ](17-troubleshooting.md).

## Token saving works on Telegram too

The level you choose on the **Usage** tab of the Settings page (**Optimized** / **Ultra saving**) applies to the Telegram channel as well, not just to dashboard chat.

Before, both levels were only connected to the dashboard, so even with them on, every Telegram turn still sent the whole of `CLAUDE.md` + `MEMORY.md`. No error showed; the token bill just did not go down on the channel most people use most.

What the two levels do:

- **Optimized**: replaces `CLAUDE.md` + `MEMORY.md` with the memories and skills chosen for the question you just asked.
- **Ultra saving**: for questions that need no lookup (ordinary questions, short calculations), it calls the model **exactly once** with a small package and no tool list loaded.

Questions that need lookups, data sources or attached files go the full way as before; the shortcut only takes turns it is sure it can answer. If the shortcut fails (a subscription token running out, for example), it also falls back to the full way, so you still get an answer.

Schedule commands ("cancel the reminder...") are always handled by the schedule gateway; the shortcut never takes those turns.

## See also

- [Models & engines](10-models-and-engines.md) - choosing the provider and model for both the dashboard and the bot.
- [Connections & business data](09-connections-and-business-data.md) - plugging in data sources so you can ask for real figures over Telegram.
- [Recurring jobs & reminders](08-recurring-jobs.md) and [Work / Kanban](21-kanban-work.md) - where the background reports sent to the bot come from.
- [Zalo channel](12-zalo-agent-mcp.md) - the other channel, which reads Zalo messages and reports them to this same Telegram bot.
- [File manager](05-file-manager.md) - seeing where uploaded files end up in the brain.
- [.env configuration](16-env-configuration.md) - advanced settings through the environment file.
