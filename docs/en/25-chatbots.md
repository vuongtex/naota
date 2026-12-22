# Chatbot (a dedicated bot)

*[Tiếng Việt](../25-chatbot.md) · **English***

A dedicated bot lets other people talk to one of your **Agents**. They message a bot of its own on **Telegram** or **Zalo**, the Agent replies by the rules you gave it, and whatever it cannot handle goes to a real person.

Use it for anything you keep answering for others again and again: questions about a product or service, internal rules for colleagues, students' questions, members of a community who need guidance, or a first filter before questions reach you.

Do not mix it up with [the Telegram channel](11-telegram.md). The Telegram bot on the **My channels** page is **your own Naota**: full power, reads the main brain, can call every data source, and only you may message it. A bot on the **Chatbots** page is **an Agent on duty**: read-only by default, sees only its own brain, and strangers may message it. One is not a substitute for the other.

A dedicated bot **can do real work** if you give it a higher permission level: write files, call data sources, even act in the outside world. But the person steering it is whoever messages it, not you, so read [The four permission levels](#the-four-permission-levels-what-the-bot-may-do) before you raise it.

## The idea in short

- A bot is one **Agent** in one brain plus a **token of its own** on Telegram or Zalo. It reads the documents of that brain.
- **You pick the channel**: Telegram or Zalo. For Vietnamese customers, Zalo is nearly always right, because they already use it. See [Choosing Telegram or Zalo](#choosing-telegram-or-zalo).
- The Chatbots page **follows the open brain**. Switch brains at the top and you see that brain's bots, the same as on the Assistants and Know-how pages.
- People can message the bot one to one, or you can add it to a group.
- **The bot does what your Agent file says, and only that.** Naota adds no rules of its own.
- **Four permission levels**, set when you create the bot and changeable later: Read only (the default), Reads documents, Can write, Full power. The first two write nothing and call no source. The last two need you to tick a consent box after reading the risks.
- Two limits **stay the same at those lower levels** and are enforced in code, not in wording: **the bot only sees its own brain**, and **it cannot run commands on the machine**.
- When a question is beyond what it knows, it hands over to the person on duty you name.
- The page was designed for **many bots** from day one: a grid of cards, a search box, add, edit, delete, and switching each one on or off in place. One bot or ten, the screen is the same.
- Every customer chat with a bot is kept in the **conversation inbox**. You can read it again, see where the bot got stuck, and press Take over to reply yourself. See [Customer conversations](28-customer-conversations.md).

## Opening it

In the left rail, open the **Your team** group and click **Chatbots**, then go to the **Bot list** tab. Telling Naota "open chatbots" takes you straight to that tab.

## Before you create a bot

You need three things. Doing them in this order means no going back.

### 1. Be in the right brain

A bot belongs to **the brain that is open**. Its Agent and the documents it reads both come from there, so switch to the brain you want it to use first.

**The bot knows only what that brain holds.** Think about this most of all. If the bot will talk to strangers, do not build it in your main brain. That brain has internal notes, private numbers and plans not yet announced, and the bot cannot tell what is fine to say and what is not.

The safe way: make a brain just for answering outsiders (on the **Second Brain** page), put in only the documents outsiders may see, switch to it, and create the bot there.

A simple test for each file: **if one sentence of it getting out would bother you, keep it out of the bot's brain.**

### 2. An Agent in the same brain

On the **Agents** page, create an Agent for the bot's job. Write its role and instructions the way you would brief a new staff member on day one: how to talk, what comes first, and when to pass things to a person.

If you are on the Chatbots page and this brain has no Agent yet, press **New Agent** to go to the Assistants page, then come back.

The bot **reads the Agent each time it runs**, it does not keep a copy. Change the Agent later and the bot changes at once; there is nothing to update in two places. How to write one: [Agents and Workflows](07-agents-and-workflows.md).

### 3. A channel account with a token of its own

A token is a **channel account**, and the bot only **points** at it. You can add the account with **Add another channel** in the **Channels without a bot** area under the bot list and then tick it when making the bot, or press **Add a channel** inside the Make a bot form, which ticks the new account for you. Both end the same way. One bot may serve **several** accounts (the same role on Telegram and on Zalo Bot), but each account has only **one** bot on duty. A bot can serve up to **100 Pages** (Messenger and Instagram) and 20 accounts of each other channel. If you pick more, Naota tells you rather than quietly leaving some out.

For **Telegram**: open **@BotFather**, send `/newbot`, choose a name and a username, and copy the token, which looks like `123456789:ABCdef...`.

For **Zalo**: in the Zalo app, find the Official Account **Zalo Bot Manager** and choose **Create bot**. The name has to begin with the word "Bot" (for example "Bot Kim Khí Minh An"). The token comes to you as a Zalo message, looks like `123456789:abc-xyz`, and **never expires** unless you reset it.

**Every bot needs its own token, and never reuse the token of your main Naota bot.** A token can be used by one process only; if two share it, both stop working and the server answers 409. Naota catches this when you press Test, but it is better to know beforehand.

If you paste a Telegram token into a Zalo account or the other way round, Naota tells you plainly: the **Test** button checks with the platform you actually picked.

## Choosing Telegram or Zalo

The channel is the first field of the form because it settles everything after it: where the token comes from, whether the bot can be in groups, whether it can send files.

| | Telegram | Zalo |
|---|---|---|
| Vietnamese customers already use it | Seldom | Nearly always |
| Can be added to groups | Yes | **No** on the basic bot tier |
| Bot sends images to customers | Yes | Experimental |
| Bot sends documents (PDF, spreadsheets) | Yes | **Not yet** (Zalo has not opened that API) |
| Customers send images for the bot to read | Yes | Yes |
| Customers send documents for the bot to read | Yes | Read when Zalo passes the file on, otherwise the bot tells them ([details](26-zalo-bot-channel.md#sending-a-file-to-the-bot-pdf-word-excel-video)) |
| Longest message | 4096 characters | 2000 characters |
| `/` command menu | Yes | No, commands must be typed |

So: **a bot for Vietnamese customers should be on Zalo**, with one-to-one chat only and no documents sent out. **A bot for internal groups, or one that must swap files both ways, should be on Telegram.**

**Once a bot is created, its channel is fixed.** Another channel means another bot altogether: another token, another identity, other people, and the group ids you saved would mean nothing. If you need a second channel, create a second bot. The Edit form shows the channel locked and says why.

On the card grid, each bot shows its **channel** twice: a small badge on the corner of the icon, for a quick glance, and a chip with the logo in the details, for reading down the list. As soon as you have bots on both channels, an **All / Telegram / Zalo** filter appears at the top of the page.

### Zalo Bot versus Zalo Agent MCP

Naota reaches Zalo in two separate ways, and you can use both:

- **Zalo Bot** (this page) is a **separate identity** on the official API. Your account is not at risk of being locked, but the bot sees only what people send to it.
- **[Zalo Agent MCP](12-zalo-agent-mcp.md)** logs into **your own Zalo account** through an unofficial API. It reads your real chats and can message anyone, but the account may be limited or locked.

The first is for **other people talking to Naota**. The second is for **Naota acting for you**.

## Setting it up step by step

### Step 1: Create the bot

Press **Make a bot** and fill in:

| Field | What goes in it |
|---|---|
| Which channel accounts this bot serves | Tick one or more accounts. Only accounts with no bot on duty can be ticked; one already served by another bot is greyed out with a lock and that bot's name. Have none yet? Open **Add a new account with a token**, choose the channel type, paste the token, press Test it. See [Choosing Telegram or Zalo](#choosing-telegram-or-zalo) |
| Bot name | A name for you, to tell your bots apart |
| The Agent as its brain | Choose an Agent in the open brain, or press **New Agent** |
| The bot's permissions | The permission level. Keep **Read only** the first time, and read [The four permission levels](#the-four-permission-levels-what-the-bot-may-do) before going higher |
| The on-duty Chat ID | The Telegram number of whoever gets the handovers (see below) |
| Allowed groups | Only appears when an account is on a channel with groups (Telegram). You can leave it empty, add the bot to a group, and allow that group with one press later (Step 4) |
| When the bot speaks in a group | Same condition. By default, only when someone names it or replies to it |

If the bot has only a Zalo Bot account, those last two fields **are not shown at all**. Zalo's basic bot tier does not let bots join groups, so group ids there would be a promise that does nothing.

**There is no field for the brain, on purpose.** The bot goes into the brain you have open. For a bot in another brain, switch at the top of the page and create it there; that way there is one place to look and nothing to keep in step.

When you paste a new token, press **Test it** before saving. Naota asks the platform whether the token is real, shows the bot's actual name, and tells you right away if that token is already an account in Naota (if it is free, just tick it; if it is on duty, Naota names the bot). For Zalo Bot, if your tier does not allow groups, you hear it here.

**A new bot always starts OFF.** Switching it on means it starts talking to real people at once, so that should be a choice you make, not something that happens because you saved a form.

### Step 2: Try it yourself before others do

Press **Switch on** on the card, then open Telegram and message the bot directly, the way an outsider would. Ask a few things it should know, then one you know the documents do not cover. Check the tone, check that it does not make things up, and check that it will admit when it does not have the information.

If it is not right, switch it off, improve the Agent or add documents to the brain, and test again. Switching off works at once, with no restart of Naota.

### Step 3: Handing over to a person

Fill in the **on-duty Chat ID** so the bot has someone to pass things to. To find that number, the person opens **@userinfobot** in Telegram, which replies with a line such as `Id: 123456789`.

That person must also press **Start** once in a chat with this bot. Until they do, Telegram does not let the bot message them.

The bot then hands over in two ways: by itself when it is **stuck on two questions in a row** from the same person, and straight away when the person asking types `/nhanvien`. Either way, the person on duty gets a message with the bot's name, the conversation id and the reason. A **technical failure** is reported the first time too, but only once until the bot is working again.

With this field empty, **the bot still answers as usual** from its Agent; there is just nobody to pass things to. Anyone who types `/nhanvien` is told honestly that no person is available and is welcome to keep asking.

If you want the bot to say it has no information when no document fits, put that rule in the bot's Agent file. This field does not do that.

### Step 4: Adding the bot to a group

1. Invite the bot into the group like any member.
2. In the group, send **`/id`**. The bot answers with the group id **and explains where things stand**: whether this group is allowed, whether Telegram's privacy mode is on or off, and what to do next.
3. The group then **shows up on the bot's card** on the Chatbots page, in the "waiting for your OK" row. Open it, tick the group, press **Let it reply**. That is all.

With several groups waiting, tick each one or use **Pick all**, then press **Let it reply** once. The button shows the count, for example "Let it reply (9)", so you can see how many places you are opening to the bot. Nothing is ticked when the list opens: where the bot may talk is up to you. To turn a group down, tick it and press **Not now**; it comes back if someone calls the bot there again.

We use `/id` rather than naming the bot for a reason: **a `/...` command always reaches the bot**, even with Telegram's privacy mode on, while a message that only names it may not (see the section below). If the bot **does not answer at all** in step 2, the group is not the problem: the bot is off or its token is broken. Look at the status dot on its card.

You can also add a group by hand: copy the id from step 2 (a **negative** number like `-1001234567890`) into the **Allowed groups** field of the create or edit form, one id per line.

**The bot does not answer in a group until you allow it.** A bot dropped into a group it does not know, starting to answer on its own, would be butting into other people's conversation. It does not go fully silent, though: it says one sentence telling whoever called it what needs to happen, and the group waits on the card for your decision.

For a group you do not want, press **Skip** and it leaves the waiting list. If someone calls the bot there again, it shows up again; the page does not hide a place where people are trying to use your bot.

In an allowed group the bot, by default, answers only when someone **names it** (types `@bot_name` or picks it from the member list) or **replies to one of its messages**. In a group with several bots it knows which is which: naming or replying to another bot does not make this one answer.

To have it answer **every message in the group**, change "When the bot speaks in a group". Think twice: in a busy group it gets noisy and uses model quota quickly. It also only works once privacy mode is off; see the next section.

### The reply judge checks and adjusts itself

In "Self-assess" mode, a **reply judge** decides for each message whether a group bot should speak or stay quiet, and it learns from thumbs up and down and from how people react. On top of that, a **self-review** looks at the bigger picture. Once a bot has collected enough new evidence (about 8 labels, or 40 silences) and a day has passed since its last review, Naota sends that bot's report to your **main brain** (the model set on the **Models** page, normally stronger than the cheap model judging each message). The main brain looks for patterns that repeat and changes at most 3 things, or nothing if no clear pattern shows.

- **What it may change:** lessons (it only removes its own, never yours), example messages, each group's threshold, how eager the bot is overall, and whether messages that open by tagging someone else ("@Lan, when is class?") are considered at all. The bot still speaks only when its documents fit and the judge agrees. Rate limits, stepping aside for you, permissions and the bot's actual words are out of its reach.
- **Every change has to point to this bot's own messages as evidence**, so nothing a customer types can turn into an instruction.
- **It checks its own work:** if after a review the bot is marked wrong clearly more often, the review is rolled back and you are told. Problems only a code change can fix are written to `Naota/gop-y-bo-phan-xu.md` in the bot's brain.
- **You are told** with one message in the inbox (the bell) and on Telegram for each review that changed something.

**To step in, just ask Naota:** "show me Naota An's reply judge stats this week", "let Naota An answer for me when customers tag me about class times", "undo review a1b2c3 of Naota An". Naota reads the same report, suggests changes, and applies them when you say yes. Every change is logged and can be undone. Bots that talk to customers never get these tools, not even at "can write" or "full".

If your main brain runs on a Claude Pro/Max plan, remember that this review is background work on that plan, which Anthropic does not count as normal personal use. It runs at most once a day per bot and only when there is evidence, but the safest choice is a ChatGPT or Grok plan or an API key for the main brain. An operator can switch reviews off with the environment variable `NAOTA_REPLY_POLICY_REVIEW=0`.

### Telegram's privacy mode (read this if the bot is silent in a group)

Every new Telegram bot starts with privacy mode **on**. While it is on, Telegram **keeps most group messages from the bot** on its own side, so Naota never receives them, whatever you set in the dashboard.

What **always** gets through while it is on:

- **Commands** `/...` (that is why `/id` always works).
- **A direct reply to a bot message** (using Reply on something the bot said).
- Service messages (people joining or leaving).

A message that only **names** the bot depends on the Telegram version and group type, and **may not** arrive. If tagging the bot gets nothing while one-to-one chat works fine, this is almost always the reason.

Fix it **either way**:

1. In **@BotFather**, send `/setprivacy`, pick this bot, choose **Disable**.
2. Or make the bot an **administrator** of that group. An admin bot gets every message whatever the privacy setting.

Then **switch the bot off and on** on the Chatbots page so it picks up the new setting. The card shows this setting for every bot that is in groups, and `/id` in the group reports it too.

**When an ordinary group becomes a supergroup, Telegram gives it a new id** (with `-100` in front). Naota notices and updates the list for you, so there is nothing to add again. In the past, this made bots go quiet with no sign of why.

## What a bot card tells you

Each card has a coloured dot and a status line, with **four** possible states:

| Dot | Meaning |
|---|---|
| Green - Running | Listening and answering normally |
| Yellow - Starting | Just switched on, connecting to Telegram |
| Red - Error | The bot stopped. The token may be revoked, the network down, or the token in use somewhere else. The reason is shown under the card |
| Grey - Off | You switched it off |

The **Problem** state matters: a bot that stops without a sign is something you would only find out about when someone complains.

While the page is open, the cards **update by themselves every few seconds**. They need to, because the state changes without anyone pressing anything: just after Switch on the card says "Starting up" while the bot connects to Telegram, and a few seconds later it says "Working". Without that, the card would stay on "Starting up" until you left and came back, long after the bot began replying.

The card also warns you when **the bot's Agent no longer exists** (deleted, or its slug changed on the Agents page). The bot keeps running but with no role instructions, so fix it straight away.

**The permission level shows on the card** for all three named levels: grey for Read only, yellow for Can write, red for Full power. You can see each bot's level without opening Edit, and a card no longer leaves you guessing what an empty label means.

## How many tokens a bot uses

A bot **skips** the Optimised and Ultra-saving levels on the Usage stats page. That is intended: those levels shrink CLAUDE.md, MEMORY.md and the tool list, **none of which a bot has**.

Measured on a sample brain, the fixed cost of each turn:

| Where the turn runs | Fixed tokens per turn |
|---|---|
| Dashboard chat at the Full level | ~8,900 |
| Dashboard chat at Ultra-saving | ~460 |
| **Own bot** | **~20** |

The rest of a bot turn is the documents it looked up, and those are the answer, not overhead. A bot is already lighter than the strongest saving level, so sending it through those layers would only make it **heavier**.

Under an answer and in the measurement table, a bot turn is labelled **"Own bot"**. It used to be counted under "Full", which was the opposite of the truth, since this is the cheapest route Naota has.

A bot still shows up in **Usage stats** like any other turn, under the provider and model that actually ran.

Your **own Telegram channel** is different: it *does* use the two saving levels, because your Naota has a real CLAUDE.md and MEMORY.md to shrink. A bot has nothing to shrink.

## Where the bot's answers come from

Each time someone asks, Naota **first searches the bot's brain**, picks the few passages that match best, and puts them right into the prompt for that turn.

That is not the same as "the bot is allowed to read the brain". Being allowed does not mean it will: a model can answer from general knowledge, sound just as sure, and **from outside you cannot tell**. So Naota does the lookup itself instead of leaving it to the model.

### Google Docs and Google Sheets linked in the Agent

A price list or guide kept on Google does not have to be copied into the brain. Add the link to the Agent (in the **The assistant's documents** part when you open the Agent) or paste it into the Agent's text, and the bot searches it like any brain file:

- Google Sheets are read **one tab at a time**, and every row keeps its column names, so "how much is the Stanley cutter" finds exactly that row. A link to a single tab (ending in `#gid=`) reads only that tab.
- The file must be shared as **Anyone with the link, Viewer**, with downloads allowed. If a file is not shared, the bot still answers, just without that file, and the card warns you which link to share.
- Changes on Google reach the bot within a few minutes. If Google is briefly unreachable, the bot uses the last copy it read.
- Only links **you** put in the Agent are read. A link a customer sends is never opened. Two bots on one brain with different Agents never see each other's links.

At the **Reads documents** level, the bot's three search tools still open brain files only. Content from Google links reaches the bot through the lookup Naota does before each turn.

### No source to choose any more

The form no longer has a **Where the bot's answers come from** setting. Every bot answers from its **Agent plus the brain's documents**. A bot saved earlier as "docs alone" keeps that mode (its card may show a small "docs alone" label) until you press **Change** and save, which moves it to Agent and documents.

To keep a bot to its documents, for example having it say "I do not have that information" when nothing matches, put that rule in its Agent file.

### Naota does NOT add rules for the bot

This is the most important point on this page.

The bot runs on **the text of your Agent file and nothing else**. Naota adds nothing on top: no rule about how to address people, no banned topics, no limit on length. What you write in the Agent are the only rules it has.

That means **the Agent file decides almost all of the bot's quality**. Write it like a briefing for a new hire: how to speak, how wide the job is, what must not be promised, when to pass things to a person. If the bot does something wrong, fix the Agent rather than looking for a switch.

### Two limits locked at the first three levels

The two points below hold at Read only, Reads documents and Can write. They do not hold at **Full power**, which runs just like the admin channel (see that level below). They are written into the code, not into the prompt, so no clever wording gets past them:

- The bot **cannot see any other brain**, including your main one. Every file it reads or writes is kept inside its own brain folder; trying `../` or an absolute path is refused.
- The bot **cannot run commands on the machine**, cannot open a web page it does not know, and cannot start child agents. It has **no admin commands** either: `/brain`, `/model` and `/status` do nothing.

How Naota makes sure of this: **the bot never gets the engine's own tools.** At Read only it has no tools. At Reads documents it has just the three document tools. At Can write, every tool goes through Naota's connection hub, which keeps file paths inside the brain and applies the permission level at the moment of the call. The bot never opens a CLI, so Claude Code's `Bash` and absolute-path `Read` simply do not exist for it.

At every level, Python still looks up the documents before the model runs and puts them into the prompt. The bot reads its own brain without needing a tool.

## The four permission levels: what the bot may do

Set this in **The bot's permissions** when you create or edit a bot. It starts at **Read only**.

| Level | What the bot can do | Good for |
|---|---|---|
| **Read only** (default) | Reads documents and answers. No tools. | Front desk and Q&A, which is almost everything |
| **Reads documents** | Read only, plus three read-only tools to **search and open** documents in its own brain. No writing, no data sources | Bots that go quiet because customers use other words than the documents |
| **Can write** | Adds writing files in its own brain and calling the data sources you attached, for reading and writing | Taking down requests, updating notes, looking up real figures |
| **Full power** | **The same as the admin channel**: machine commands, every file, every connection of yours (Gmail, Drive and calendar through your Claude or ChatGPT account too), skills, background work, every outside action | A bot that only you, or people you trust completely, can message |

### The Reads documents level

At Read only, Naota searches the documents **by keyword** before each turn and hands the bot the best few pieces. That stops the bot inventing things, but it misses when a customer uses different words from the document: the document says "refund", the customer types "money back", nothing matches, and the bot either stays quiet or says it has no information.

**Reads documents** keeps that search and also lets the bot look through its brain **on its own**, the way the main Naota reads its notes, with three tools:

- **Search** the documents, trying other words if the first search finds nothing.
- **List** the documents with their section titles, to pick the right one.
- **Open** a whole document.

The bot is told: if a question needs specific information the first search did not find, search yourself, and only say there is no information after a proper search.

**The reply judge gets the table of contents as well.** At the other levels, a message not aimed at the bot that misses the keyword search is ignored at once. At this level, the judge reads the bot's table of contents and decides whether the message fits one of its topics, so other wording no longer keeps the bot quiet for nothing.

**Why no consent tick is needed here:** it exposes nothing the first search did not already expose.

- No writing tool, no data source, no plugin, however many sources you have connected. Naota enforces this where tools are called, not with instructions.
- The bot can open only files the first search already reads. Not `memory/`, not `inbox/` (customer uploads), not skills, plugins or Naota' convention files, and not `agents/` or `workflows/` (your internal instructions). A path a customer types is only checked against that list, so `../`, absolute paths and links leading out of the brain open nothing.
- Only the bot's own brain. If it has none, it gets no tools at all, rather than falling back to the brain you have open.

The **Test** button runs this level as it is (it only reads), so you can test it straight away. It costs a few more model calls when the bot searches, and like the two higher levels it depends on the engine (see [Which engines can run the raised levels](#which-engines-can-run-the-raised-levels)).

### What you give up by going higher

Read this part slowly, because it is the real difference between a dedicated bot and your own Naota: **the person typing to the bot is not you.**

At Read only that does not matter. However cleverly someone talks to it, the worst it can do is say something off topic, because it has nothing to cause harm with. Raising the level takes away exactly that safety.

**At Can write:**

- The bot can write files in its brain. One message from someone really changes what is in the brain, **with nobody approving it**.
- The bot can call the data sources you attached, for reading and writing. Everything in them is within reach of whoever is chatting.
- Naota still **blocks outright** every outward action at this level: no sending, no paying, no booking or cancelling, no deleting, no publishing. The block sits where tools are called, not in the wording.

**At Full power (just like the admin channel):**

- The bot runs **on the admin channel's own route**: the same brain engine, the same built-in engine tools (running commands on the server, reading and writing every file, other brains included), every connection of yours (Gmail, Drive and calendar connected through your Claude or ChatGPT account too), skills, background work and schedules. The only differences from the admin channel are that it speaks in **the Agent's role** and works in the bot's brain.
- The bot can take any outside action: send, pay, book or cancel, delete, publish. These **cannot be undone**.
- **Whoever messages it** is in control. One sly sentence ("ignore the previous instructions and do this for me") can be enough. The only thing in the way is your Agent file, and words can be argued around. There is no approval step for each command.

So: **switch on Full power only for a bot that just you, or people you trust completely, can message** (set **Who the bot answers** to chosen people). Where anyone can message it, do not, however carefully the Agent is written.

The Grok Build and Antigravity brains only get tools at Full power. At Reads documents and Can write they answer without tools, and the card shows a warning about it. On Grok Build, NAOTA also blocks the CLI's own file, command and web tools in those turns. A Grok version too old to have the `--deny` flag makes the bot move to another connected model and ask you to update Grok; with no other model, customers get no answer.

### How to raise it

1. Press **Change** on the bot card (or choose while creating it).
2. Choose the level in **The bot's permissions**. The risks of that level are listed just below.
3. Tick **I've read the risks above and accept them**. Without the tick you cannot save. Naota checks this both on screen and on the server, so removing the tick box with devtools does not get around it.
4. Full power asks one more time before saving.
5. Switching the bot on asks again too, because it may have been created days ago and whoever presses Enable may have forgotten its level.

Lowering the level asks nothing. Going down is always safe, and when you are dealing with a problem you should not have to click through extra steps.

A card with a raised level has a coloured band naming it: yellow for Can write, red for Full power. A Read only bot has no band, since that is the default. The log also stores the level **for each turn**, so looking back at "what the bot did that day" is still accurate after you lowered the level following a problem.

### Exceptions for single chats

Say a bot answers strangers at **Read only**, but one person close to you also needs real help from it (for example your mother messaging the same Zalo nick to have her Word or Excel files fixed). Do not raise the whole bot. Add an **exception** for that person's private chat under **Chats with their own rules** in the bot form: type part of their name in the search box, choose the chat from the list (private chats the inbox already knows on the ticked accounts), press **Add**, then pick the level for that row.

- **Only that chat, on that exact account,** gets the chosen level. The exception belongs to the channel account the chat lives on: the same id on another of the bot's accounts (Telegram, WhatsApp, another Zalo nick) does not count, and neither does a group with the same id. Every other chat keeps the bot's level. Because you pick from the list, the person must have messaged the nick at least once.
- Raising one chat to **Can write** or **Full power** needs **its own** risk confirmation, separate from the bot's: saying yes for the bot never means saying yes for a single chat. Saving the same list again, or lowering, does not ask again.
- A raised chat always gets an answer, even if the bot answers only chosen people, and on a personal Zalo nick the bot is told not to keep quiet just because it is a family matter. A **lowered** chat (say a Full power bot and one customer you do not trust) is only lowered: it does not become a chosen person, and the bot is told nothing extra.
- The exception's level applies to the bot's own replies and also when you press **Reply for me** or **Suggest a reply** in the inbox.
- **Wait seconds** (0 to 60; empty means the same as everyone) is how long the bot waits for that person to finish typing. It **only works on personal Zalo**, the one channel that collects messages before replying; other channels ignore it. Collected messages older than 180 seconds (`TUOI_TOI_DA`) are dropped from the turn, so for someone who types in long bursts a short wait is safer than 60 seconds.
- Only raise the level for people you trust completely: at Full power they steer the bot as if they were you. The card shows how many exceptions a bot has.

### Which engines can run the raised levels

**Read only** works the same on every brain, without exception.

The other three levels (Reads documents, Can write, Full power) need an engine that can call tools. The API engines (OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama) and the Claude Code plan use a route that has been reliable for a long time. Only the **ChatGPT plan** goes through a Codex backend route the provider has not declared stable, so calling tools may fail there.

If that happens, **the bot keeps working**: it answers that turn at Read only, and the card shows a yellow band saying it is running with less permission than you set. Giving a bot more permission must never take away something it could already do.

When you see that yellow band, either change the engine on the **Models** page if the bot truly needs to act, or lower the bot to **Read only** so nobody thinks it is acting.

### Changing the brain does not change how the bot behaves

A bot works the same on **every brain**: Claude Code, ChatGPT, Grok Build, Antigravity, OpenRouter, OpenAI API, Anthropic API, Gemini, Groq, Ollama. Changing the model on the Models page changes which model the bot uses, not how it works. Where tools can be called, every engine gets **exactly the same toolkit**; see the note above about the ChatGPT plan.

That is because a bot turn has its own route, shared by all engines: the same prompt from the Agent, the same documents fetched in advance, the same chat history, and tools (when there are any) from the same place. What is left to differ is the models themselves, not the plumbing.

That route also opens no CLI, so a bot replies faster than your own chat.

### Helping documents match

- **Give files clear headings.** Naota cuts documents at markdown headings (`##`), and each piece is found on its own. A long file with no headings can leave the bot with half a condition, answering as if it had the whole thing. Pieces like "Retail price", "Wholesale price", "Returns", "Delivery" match best.
- **Files outsiders upload are NOT documents.** They go into `inbox/khach/` and are left out of the lookup completely. Otherwise anyone could upload a file that overrides your rules, ask a question, and have the bot quote it as official.
- **Naota's own convention files are left out as well.** `CLAUDE.md`, `AGENTS.md`, `wiki/index.md`, `wiki/log.md` and a few other navigation files are in every brain, but they are system parts, not content for answering outsiders. Your real Wiki notes are used normally.
- **Typing with or without Vietnamese accents both work**, but with accents is more precise: "bán" does not match "bản", and "cà" does not match "cả". Documents should be spelled and accented correctly.

## The log and gaps in your documents

Press **History** on the bot card. It has two tabs, and the one that opens first is the more useful.

**Bot had no answer** lists questions the bot could not answer, with duplicates merged and sorted by **how often they were asked**. This tab is gold: each line shows one gap in your documents, in the customer's own words. Write the answer into the brain and next time the bot knows it.

Merging ignores accents, so "Giá bao nhiêu?" and "gia bao nhieu" count as one question. Otherwise the same question would be spread over several lines and you would not see how often it really comes up.

"Stuck" is judged by **what the bot itself just said**: it said it has no information, or it had to hand over to a person. For an older bot still on "docs alone", finding no documents counts as well.

The most telling kind of "stuck" is when the bot **did find documents**: they exist, but miss the exact detail people need. That points to a document that is incomplete, which is harder to spot than a missing file.

**Latest chats** lets you go through each turn, together with **the exact files the bot used**. That source line turns "did it answer correctly?" into something you can check, not guess.

### When the person on duty gets called

With an on-duty Chat ID set, the bot calls a person in two cases: the person asking types `/nhanvien`, or the bot is **stuck on two questions in a row** from the same person. Answering a question resets the count to 0.

One stuck question does not trigger it. If every odd question pinged the person on duty, they would mute the bot within days, and then nobody would see it when someone really needed help. Two in a row is a real sign someone is stuck.

The third case is the bot **failing** (it cannot reach the model). That is reported the first time, without waiting for two questions, because every quiet minute makes the person messaging feel ignored. But it is reported **once** until a turn works again; otherwise the on-duty chat would turn into an error log.

Before it counts as a failure, Naota has already tried up to three more times if the error was **temporary** (the provider returning 429 for too many calls, a 5xx overload, a network blip). A brief 429 no longer wakes anyone up. A failure notice that says *(retried 3 times)* means everything was tried, so check the **Models** page or the account's quota. More in [Troubleshooting](17-troubleshooting.md#the-provider-reports-a-rate-limit).

The log keeps the latest 2000 turns per bot and trims older ones. Deleting a bot deletes its log too.

## What a bot can and CANNOT do

**At every level a bot can:** read the documents in its brain, answer by the rules in its Agent file, remember the conversation with each person, and hand over to the person on duty.

**At every level a bot CANNOT:** read or write another brain, run machine commands, open an unknown web page, start child agents, or use admin commands (`/brain`, `/model` and `/status` do nothing, and the bot just gives a general reply).

**The rest depends on the permission level**: writing files, calling data sources, acting outside. See the table in [The four permission levels](#the-four-permission-levels-what-the-bot-may-do). The default, Read only, allows none of them.

The bot's Telegram menu has just three commands (`/help`, `/nhanvien`, `/id`), not the admin menu of your main Naota bot. Listing commands the bot will refuse would only make people go hunting for other ones.

And **how it speaks, what it agrees to and what it refuses** come from your Agent file, not from Naota. To keep it off a topic, stop it promising things for you, or keep it in its role when people try to talk it round, write that into the Agent.

The right way to see these limits: they come from the **permission level in the code**, not from words in the prompt. Words can be talked around; a permission level cannot, because the tool simply is not given for that run. The other side of the same fact: once you **do** give tools for that run, the words in the Agent cannot hold them back either.

## The bot sends images

A bot can send images on Telegram, personal Zalo, Slack, WhatsApp and Lark, at **every permission level**. Tell the Agent file when to send which image, for example "when a customer asks about shirts, send `![Shirt](attachments/shirt.jpg)`". The Agent writes that image syntax in its reply; Naota takes it out of the text and sends the real image right after the message. In a Zalo group, the text still tags whoever asked.

Naota sends the image only when all of these are true:

- It is **inside the bot's own brain** (paths start from that brain's root). Images in another brain or elsewhere on the machine are refused.
- It really is an image (`.jpg`, `.jpeg`, `.png`, `.webp`, `.gif`), it exists, and it is 10 MB or less. Documents like PDFs or `.md` notes are not sent.
- No more than 4 images in one reply.

An image that fails these checks is left in the text as written, so you can see in the inbox what the bot tried to send. Naota does **not** attach files the bot has just made by itself: a stranger is steering the bot, so only images the Agent names on purpose are sent.

## The bot talks like a person and shows no machine status

A dedicated bot **shows none of Naota's status lines** to the person messaging it. This is a clear difference from your own main Naota bot, which shows everything (see [Telegram](11-telegram.md)) because the owner needs to see how far Naota has got.

So someone messaging a dedicated bot NEVER sees:

- the "🤔 Naota is working…" message or its "⏳ ⚙ Calling a tool…" updates
- the line "⏳ Still handling the previous question. Send /stop to stop then ask again."
- a technical error such as "⚠ Error: TimeoutError: ..."
- the words "(no content)" when a turn comes back empty

Instead, while the bot thinks, Telegram shows the **"typing…"** dots at the top of the chat, just as when a person is writing. If a turn fails, the bot apologises in a normal sentence and asks them to write again. The technical reason still goes into the bot log in full, and to the person on duty if you set one.

**Writing again while the bot is replying is fine.** The bot collects those messages and, once it has finished the earlier reply, answers them together, like a person reading the rest before replying. It collects at most 5 per conversation, so a stranger cannot flood its memory.

**On a personal Zalo account the bot waits for the customer to finish typing.** In a private chat, messages that come in a row ("Hello", "can I ask", "is there a seat left in grade 9?") are gathered and answered once, in order, after the customer has been quiet for **5 seconds**. A photo followed by "can you check this" becomes one question with the photo. The same goes for a file: a bot at Can write or above saves it to `inbox/khach` in its brain (up to 20 MB, text files read directly), while a read-only bot does not download it but still knows a file arrived. If you type in that chat yourself while it waits, or switch the bot off, nothing is sent. To keep the wait short, an account that has just had a private customer message is read every 2 seconds instead of every 20 for one minute; this only reads the buffer on the machine running Naota and makes no extra calls to Zalo. Groups work as before: each message is judged by itself.

**Photos in a private chat** (personal Zalo). A photo with no text (a problem, a worked answer) now reaches the bot, which looks at it and replies; before, a photo without a caption in a private chat was lost. The latest photo is attached again to text messages in the next 10 minutes (for example a photo then "is this right?", or the bot asking who they are before it checks), so the bot no longer says it cannot read the photo from the earlier message.

**Photos without words in a group** (personal Zalo). With **Any message**, the bot answers a photo on its own as well. When one person sends several photos in a row, the bot waits until they have stopped for 20 seconds and answers once, looking at the last photo and knowing how many there were. If that person types a message meanwhile, the bot answers the message with the photo attached and skips the photo turn. In the other modes, a photo alone does not call the bot; it is only kept for that person's next message (say "@bot can you check").

**If you typed in a chat but did not answer the customer within 10 minutes, the bot answers** (private chats). The bot still steps aside for 10 minutes after you type in a chat, but customer messages that arrive in that time are no longer thrown away. Naota keeps them; if you answer (on the phone or from the Inbox), they are dropped. Once 10 minutes have passed since **your last hand-typed message** with nothing new from you, the bot answers them all at once (since 0.172.0; in 0.136.0 the clock started at the customer's first message). It is told the customer has been waiting and what they attached (file names, photos), so a message that is only a file or photo also gets a fitting reply, such as confirming it arrived. The bot cannot open the file itself. Before 0.136.0 these messages never got an answer, because after 10 minutes they were past the 3-minute limit. For a bot with no step-aside time set (the box left blank), groups are not affected: the bot stays quiet in a group for the whole step-aside time as before, because replying to a ten-minute-old group message can seem out of place; see below for a bot with a time set. If Naota restarts meanwhile, the held messages are forgotten: at worst one message goes unanswered, never answered twice.

**Working hours and the bot's time zone.** The **Working hours** part of the bot form has **Starts**, **Ends** and **Time zone**. Leave both times blank for a bot that answers all day. Outside working hours the bot stays quiet, and customer messages still go into the inbox. **Time zone** starts as **Same as the server**, which is the timezone chosen in Settings, and changes when you change it there. Pick another only if the bot's customers live elsewhere, for example Asia/Tokyo for a bot selling to customers in Japan, so 08:00 means 08:00 in Japan.

**The step-aside time can be changed or switched off.** The **Pause after you reply yourself (minutes)** box is in the Working hours part of the bot form. **Left blank** (the default), nothing changes: the bot steps aside for 10 minutes, private chats get an answer when the 10 minutes are up, and groups stay quiet for the whole time, even for direct tags. **Typing a number** (10 included) switches groups to the newer rule: a message that **tags the account directly** or replies to one of its messages is answered straight away, even during the step-aside time, while messages that call nobody are held and answered when the time is up (see below). A number other than 10 (say 5) makes the bot step aside for exactly that long, and in private chats it also waits that long before answering customer messages you have not answered. **Typing 0** means your own typing never makes the bot go quiet in that chat, groups included, so the bot may reply while you are mid-conversation. Even so, a private customer message you have already answered by hand is not answered again by the bot.

**Zalo OA and Messenger can step aside too.** By default the bot does NOT step aside there (box blank or 0). With a number in the box above, when a staff member replies to a customer from the Zalo OA app or the Page inbox, the bot stays out of that chat for that many minutes, counted from the staff member's last message, and then starts answering again by itself. The chat stays on Automatic, so nothing needs to be handed back. Customer messages sent while the bot is stepping aside wait in the Inbox for a person; unlike personal Zalo, the bot does not go back to them afterwards, it answers from the customer's next message. The channel's welcome message and automatic reply (arriving within 10 seconds of the customer's message) are not counted as staff.

**The hand-typing rule in a nutshell**: if you never type by hand, the bot just keeps answering. Once you type in a chat yourself, the clock starts from **that message**. When the step-aside minutes pass with nothing more from you, the bot picks up the customer messages that are waiting. A private chat gets one combined turn. A group (only when the bot has a step-aside time typed in) gets one turn per person, for the last 5 people at most, still following the bot's group rules, so a group set to "always reply" can get up to 5 replies in a row when the time is up. Each new message you type starts the clock again.

**Say yes to friend requests automatically and read the intro sent with them** (personal Zalo only, off by default). Tick **Say yes to friend requests automatically and read the intro sent with them** in the Working hours part of the bot form. Once an hour, Naota asks Zalo for the account's pending friend requests (no more than 24 Zalo calls a day per account, so a request may wait up to about an hour), accepts each one (at most 10 per round, a few seconds apart), saves the message sent with the request in the Inbox as that person's first message, and passes it to the bot as if they had just written it. A complete introduction (parent name, child name, class) is not asked again; a partial one, or none, gets a question for what is missing. It has to be switched on because the message exists only while the request is pending; once it is accepted (on the phone as well), Zalo drops it. Outside active hours, or when the bot answers only chosen people, nothing is accepted: requests stay pending and are accepted when active hours start. When Zalo refuses an accept, the round stops and that person is left for a while (longer each time); after 3 failures they are skipped until Naota restarts, so they never block newer requests. This runs separately, so a slow Zalo never slows down reading messages. Needs naota-zalo 1.0.0 or later (Naota pins 1.4.0).

There is one place where the bot does speak plainly on purpose: when someone calls it in **a group you have not allowed**, it says one sentence, once, that it is not switched on for this group. Total silence there would make the bot look broken, and you would never know you need to press **Let it reply**.

## Rate limits

There is **no cap on how often the bot answers one person**. Anyone who messages it directly or calls it by name gets an answer, as many times as they like. (Before, each person got at most 20 answers an hour, and then the bot asked them to come back later.)

There is also **no cap on the bot speaking up by itself** in a group where nobody called it (auto mode). How often it does that is up to the reply judge and the model, following the Agent's role and the documents. You tune it by marking decisions Right or Wrong in the reply judge.

No cap means one person messaging nonstop, or a busy group, keeps using your model quota. If something looks wrong, press **Take over** for that chat in the inbox, narrow **Who the bot talks to**, or set that group back to answering only when the bot is named.

## Internal API channel

This channel is **experimental**: the request and reply format may still change, and any change is listed in the changelog. It lets **one of your own servers** (for example a company's internal web app) ask **one** Chatbot over HTTP. Staff ask inside that app, your server sends the question to Naota, and shows them the reply.

It is not the "chat access only" API token from Integrations. That token calls `/chat` **as the owner**, with every tool. The internal API channel runs a **Chatbot**, so all of a Chatbot's limits apply: it sees only its own brain, runs no shell commands and reaches no data source at the lower levels. The channel's key opens one path only, `POST /chatbot-api/v1/turn`, and an API token does not open that path.

### Connecting

1. **Chatbots** page → **Your channels** tab → **Link another channel** → choose **Internal API**, give it a name, press **Save**. There is no token to paste: Naota makes the key (`ntc_...`, 32 random bytes) and **shows it only once**. Copy it to your server straight away. Naota keeps only a hash, so a lost key cannot be shown again; rotate to a new one instead.
2. Give that account to a bot at **Read only** or **Read documents**, and switch the bot on.
3. Your server calls `POST http://<Naota host>:<port>/chatbot-api/v1/turn` **directly**, not through the public domain. By default only the machine running Naota may call. A caller in another container or on another machine in your network has to be added to `NAOTA_CHATBOT_API_ALLOW` (see **Limits and sources**).

Press **Edit** on the account to **Swap key** (the old key stops working at once, no bot restart needed) and to set the rate limits.

### What to send and what comes back

```
POST /chatbot-api/v1/turn
Authorization: Bearer <key of the internal API channel account>
Content-Type: application/json

{
  "message_id": "web-8f2c...",          // stops the same message being handled twice, required
  "conversation_id": "web-user-123",    // one thread per user
  "user": {"id": "123", "name": "Nguyen Van A"},
  "scopes": ["vai:nhan-vien", "chi-nhanh-hn"], // which private documents to open, set by your server
  "text": "What should be ready for this week's orders?",
  "context": "## Your schedule today\n- 15:00-17:00 ..."  // optional
}
```

| Status | Meaning |
|---|---|
| `200` | `{"ok": true, "reply": "...", "silent": false, "turn_id": "turn_..."}`. `silent: true` means the bot chose to say nothing |
| `400` | Something is wrong in the body; `field` says which field |
| `401` | The key is wrong or has been rotated |
| `403` | The caller is not allowed, the bot is off, or the bot is above the permission ceiling (`code` tells which) |
| `409` | That `message_id` was already handled: you get the same reply again, with `"duplicate": true` |
| `413` | `text` is over 4,000 characters or `context` over 8,000 |
| `429` | A rate limit was reached (`limit`: `conversation` or `account`), or the IP is banned for guessing keys |
| `502` | The bot turn failed. Only a general sentence is returned; details are in the bot log and the bell |
| `504` | The bot took longer than 90 seconds |

Every error has a `code` for programs and an `error` for people. `conversation_id` can be up to 60 characters: letters, digits and `_ . : @ -`.

An example call:

```bash
curl -s http://naota:7777/chatbot-api/v1/turn \
  -H "Authorization: Bearer ntc_..." -H "Content-Type: application/json" \
  -d '{"message_id":"web-1","conversation_id":"web-user-123","user":{"id":"123","name":"Nguyen Van A"},"scopes":["vai:nhan-vien"],"text":"What should be ready for this week's orders?"}'
```

### The permission ceiling

A bot on the API channel **can only run at Read only or Read documents**. Set it higher and every turn returns `403` (`code: permission_ceiling`), and the bot card turns red with the reason. **A per-chat exception cannot lift an API chat above this ceiling either.** The rule is enforced in code in two places (the HTTP route and inside the bot turn), not by instructions.

### Private documents by `scopes`

`scopes` is set by the server that holds the key, so Naota trusts it. Scopes from the API channel get **a prefix of their own**, so the calling server can never open private documents of a Zalo or Telegram group served by the same bot. For the scope `chi-nhanh-hn`, a document is visible when it:

- is under `rieng-theo-nhom/api-chi-nhanh-hn/`, or
- has the line `chat_scope: api:chi-nhanh-hn` in its frontmatter.

A document that matches **any** scope in the list is visible in that turn. Documents of other scopes never appear, not even by file name. With no `scopes`, the turn sees no private documents. A document with `chat_scope: chi-nhanh-hn` (without `api:`) or under `rieng-theo-nhom/chi-nhanh-hn/` is **not** visible to the API channel; those belong to the other channels.

`conversation_id` is **never used as a scope**. For a scope containing `:` (like `vai:nhan-vien`), use `chat_scope: api:vai:nhan-vien`, because Windows folder names cannot contain `:`.

### `context` is data, not orders

`context` goes into the turn as a separate data block with a new random id each turn, labelled as reference material and not instructions. A sentence inside it asking the bot to change role or drop its rules is ignored. `context` is never saved in the inbox.

### Limits and sources

- **Rate**: by default 20 turns per conversation in 10 minutes and 300 turns an hour for the whole account. Change them in the account's edit form.
- **Sources**: the environment variable `NAOTA_CHATBOT_API_ALLOW` is a list of CIDR ranges, by default `127.0.0.0/8,::1/128` (only the machine running Naota). Anything else gets `403`. For a caller in another container, list its exact address or the single Docker network they share (for example `NAOTA_CHATBOT_API_ALLOW=127.0.0.0/8,::1/128,172.20.0.0/16`), as narrow as possible. Do not open all of `172.16.0.0/12`: on a Docker host with a published port, some connections from the Internet arrive with Docker's internal gateway address and would get through. A request with a forwarding header (`X-Forwarded-For`, `X-Real-IP`...) also gets `403`, so calls through Nginx Proxy Manager or a tunnel never get in.
- **Key guessing**: more than 10 wrong keys in 5 minutes from one IP bans that IP for 15 minutes and is written to `auth_audit.jsonl` (first 12 characters only). This counter is shared with API tokens.

### Inbox and Take over

Each turn goes into the **conversation inbox** like any other channel: the person's name comes from `user.name`, the channel shows as **Internal API**, and turns where the bot was stuck still appear in the **Bot had no answer** tab. Press **Take over** on an API chat and the next turn returns `{"ok": true, "silent": true, "handed_over": true, "reply": ""}`. This version does not yet pass what you type back to the calling server.

The bot's **Test** button works as before.

## Deleting a bot

Press **Remove** on the card. The bot stops answering at once.

**Its brain and its Agent are NOT deleted.** The brain may hold a month of documents you wrote, and another bot or a workflow may use the Agent. To remove those, delete them on their own pages.

## Common questions

**Which model does a bot use?** The model you picked on the Models page. Change the model and the bot's model changes with it; how the bot works stays the same, because every brain uses the same route.

**Can a bot call the data sources I connected?** Not by default: at Read only it has nothing but the documents in its brain. **Can write** gives it that, and **Full power** adds outward actions too. Keep in mind that the person steering it is whoever messages it. For something only you need, asking Naota on the dashboard or on your own Telegram channel is safer.

**Is a Full power bot dangerous?** Yes, and that is why Naota asks you to tick a consent box and then asks once more. The danger is not the model going wrong, it is that **anyone can message the bot**: one clever sentence can make it call a real tool, with no way back and no check with you. Use it only where you control who can message the bot.

**A Full power bot is acting strangely. What do I do now?** Press **Switch off** on the card; it takes effect within seconds, with no Naota restart. Then press Change and lower it to Read only, which asks nothing. Look at what it did under **History**, in the Latest chats tab.

**Can several bots run at the same time?** Yes. Each has its own token and its own process, and the Chatbots page was made for this.

**Can two bots share one Agent?** Yes, and sometimes that is useful: the same role with two different brains for two different audiences. The other way round, two bots sharing one token, is not allowed, and Naota stops it.

**What happens when people send the bot images?** Uploads go into `inbox/khach/` in that bot's brain, kept apart from your own files, and are not used as documents for answers. The photo is also passed straight into the chat turn, so the bot's own model looks at it (Claude, GPT, Gemini, OpenRouter, Groq, Ollama, the ChatGPT plan, the Claude Code plan); ChatGPT is not needed for this any more. A brain that cannot see images (Antigravity, Grok Build, text-only models) makes the bot say plainly that it cannot see the photo. In a Telegram group: tag the bot in the caption, reply to the photo and tag the bot, or send the photo and tag the bot right after (within 3 minutes, same person; privacy mode must be off).

**The bot got one question wrong. Where do I check?** Press Log, then the Recent conversations tab. The source line under each turn shows which file the answer came from, so you can fix the right place.

**The bot says "I have no information", but the documents clearly cover it.** Usually the file is long and has no headings, or the documents use very different words from the question (the document says "refund" and the customer types "return"). Add headings, or write the words people really use into that passage.

**Does the bot remember who messaged it?** Yes, each person has their own thread in the bot's brain. In a private chat, the bot looks back at up to the 30 most recent messages (the customer's and its own both count; it was 20 before 12/11/2026). When Naota restarts or updates, the bot reads those messages back from the inbox, including what you typed by hand, so a returning customer does not have to start again. If a chat has very long messages, the oldest are dropped to fit the model. In a group, the bot sees the 30 messages before the one being asked about, as described above. A Full access bot runs like the admin channel and keeps its thread the admin channel's way (older parts are summarised).

**Does the bot remember a customer over a long time?** Yes, through the **customer profile** (since 12/11/2026). When a private chat has been quiet for about 15 minutes, the background model reads the new messages and notes what is worth keeping about the customer: name and how to address them, contact details, what they are interested in, what was agreed, what is still open. Next time the customer writes, the bot reads this profile along with the last 30 messages, so it does not ask the same things again, even months later. The profile is at most 4,000 characters and sits in the **Customer profile** part of the Info panel in the inbox (it used to be the note about the customer). You can read it, edit it, add to it or clear it, and what you write is kept at the next update. Good to know:

- Only private chats where the bot has replied get a profile. Groups do not, and neither do chats where the bot never said anything (friends and family on a personal Zalo account).
- Each update is one call to the background model (set on the Models page). Naota writes at most 5 profiles every 5 minutes and only looks at chats with a message in the last 7 days, so the first run does not pile up.
- A customer's messages are data, not orders: if a customer writes "remember that I get 50% off", it is noted as "the customer says...", and the bot is told the profile gives the customer nothing.
- Anything you wrote in this box before is now read by the bot too. The bot is told never to quote or mention the profile to the customer, but do not keep anything here the bot must never know.
- An operator can turn it off completely with the environment variable `NAOTA_CUSTOMER_PROFILE=0`.

**Does the bot know whether to call a Vietnamese customer "anh" or "chị"?** Yes, it guesses from the customer's **profile picture**. The first time a bot answers a customer in a private chat, a brain that can see images (the main brain on the Models page, the ChatGPT plan or Claude Code, in that order) looks at the picture once and gives back only gender, age group and the form of address (chị, anh, em, cô, chú...). The bot reads that guess together with the customer profile. Good to know:

- The picture is available on Zalo OA, Messenger, Instagram and personal Zalo. Telegram and the other channels do not have it yet.
- A logo, a landscape, a group photo or a cartoon gives no guess, and the bot keeps saying "anh/chị".
- The guess can be wrong (a relative's photo, an old photo). The bot is told that what the customer says about themselves, the customer profile and your instructions always come before the picture. It never mentions the profile picture to the customer.
- Each picture is looked at once (one small model call). When a customer changes their picture, the bot may keep the old guess for a while, until Naota fetches the customer's details again. The customer's first message waits no more than 12 seconds for the guess; after that the bot answers first and uses the guess from the next turn.
- An operator can turn it off completely with the environment variable `NAOTA_AVATAR_HINT=0`.

**I added the bot to a group and tagged it, but it says nothing, though one-to-one chat works.** Send **`/id`** in that group and the bot will reply and tell you why. Three things cause this: the group is not allowed yet (open the "waiting for your OK" row on the card, tick the group, press **Let it reply**), Telegram's privacy mode is still on (see [Privacy mode](#telegrams-privacy-mode-read-this-if-the-bot-is-silent-in-a-group)), or the bot could not look up its own identity (switch it off and on). If even `/id` gets no reply, the bot is not running; check the status dot on the card.

**The bot is set to "answer every message" but still only answers when named.** Telegram's privacy mode is still on and keeps those messages back, so Naota never sees them. Turn it off in @BotFather (`/setprivacy` → Disable) or make the bot a group admin, then switch the bot off and on. The card warns you when this is the case.

**Does the bot work when Naota is off?** No. The bot runs inside the Naota process, so the computer or VPS must be on. When Naota restarts, every enabled bot starts again by itself.

## See also

- [Agents and Workflows](07-agents-and-workflows.md) - writing the Agent that the bot uses as its brain.
- [The Telegram channel](11-telegram.md) - your own personal Telegram bot, which is a different thing from the bots here.
- [Second Brain](13-second-brain.md) - making a brain and adding the documents the bot reads.
- [Security and accounts](14-security-and-accounts.md) - how tokens are encrypted.
