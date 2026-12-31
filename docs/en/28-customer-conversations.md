# Customer conversations: the Inbox

*[Tiếng Việt](../28-hoi-thoai-khach.md) · **English***

Everything customers write to a **dedicated bot** (Telegram or Zalo Bot) and to a linked **personal Zalo account** ends up in one inbox inside Naota. There you can read what the customer and the bot said to each other, see which chats the bot cannot handle, and **take over** a chat when a person is needed.

The same page also manages the Chatbots. It is **one entry in the rail with three tabs** (Inbox, Channels, Chatbots), and you **answer customers straight from the Inbox**.

## Where to find it

In the left rail, open the **Your team** group and click **Chatbots**. Inside are three tabs:

- **Chats**: all customer messages, who is looking after which chat, replying, and AI drafts.
- **Your channels**: every account customers write to (Telegram bots, Zalo bots, personal Zalo...), adding accounts, switching recording on.
- **Bot list**: the AI staff working on those accounts. See [Chatbots](25-chatbots.md).

You can also use your voice: "open the customer inbox" or "show customer messages", and "open chatbots" goes to the Bot list tab. Saying just "conversation" still opens the Chat page, as it always did.

## Four ideas behind the page

Learn these four once and the rest makes sense:

| | Meaning |
|---|---|
| **Chatbot** | An AI staff member: an Agent with its own brain, a permission level, and the channel accounts it looks after (one bot can look after several). |
| **Channel** | A place where customers write. Each channel has **accounts**: a Telegram bot token, a Zalo Bot token, a personal Zalo account you scanned a QR code for. Zalo OA, Facebook and Web Chat come later. |
| **Conversation** | One exchange with one customer, or one group, on one channel. |
| **Inbox** | Where the AI and people handle conversations together: reading, taking over, handing back. |

Behind the scenes, every channel turns its messages into **one shared event format** and writes them into one store: channel account, customer, conversation, message. The inbox never has to care whether a message came from Telegram or from Zalo.

## Inside the Chats tab

On a computer you get **three columns**: customers on the left, the chat in the middle and the **Details** panel on the right. Details **starts closed** to leave the chat more room. The ⓘ button on the right of the chat header opens it, and Naota remembers your choice in that browser. Below 1200px wide, the panel slides over the chat instead. Text on a computer is set a little smaller: 14px in lists, 15px in messages, with messages in a centred column.

**On a phone**, there is no "Chatbots" title at the top, and the four tabs show only their icons (a long press, or a screen reader, still gives the name). An open chat **takes the whole screen**. Its single header row has the back button, the customer's name, the channel and a violet **mode button** (for example "AI answers ▾"). That button opens a sheet from the bottom with the three modes, one line explaining each, and **Customer info and AI settings**. The writing area is a single row with two round buttons: ✨ for an AI draft and the arrow to send.

**Who is looking after this chat.** The server works out one state for each chat, and every part of the page uses it:

| Colour | Name | When it applies |
|---|---|---|
| yellow | **Waiting on you** | A customer is waiting and nobody is on it, someone called the AI in a group you have not allowed yet, or the AI wrote a draft for you to approve |
| violet | **The AI has it** | The AI is allowed to answer here and the bot is running |
| blue | **You're handling it** | You picked I answer and the customer is not waiting |
| grey | **Saved only** | The AI does not answer here (not allowed, no bot, or bot off) and nobody is waiting |

Each row has a **coloured left edge** in that colour, an avatar with the **channel's logo** in its corner, the name, the time, and the latest message with "AI:" or "You:" in front. Then come the **number of messages in the chat** (grey, for example "11 msgs") and the unread count (red). A third line appears only when the chat has tags: up to two of them plus "+n". Point at a row to see the nick or Page name (when several are shown) and one sentence about what is happening.

Above the list, in the left column:

- **Search** by name, phone number or text. The **Filter** button sits as an icon inside the search box and opens a two-level menu: Time (when the latest message came: today, the last 7, 30 or 90 days, last month, this week or month so far, or days chosen on a calendar), Has tag, Without tag, Chat type, Answering bot, Status (unread, waiting longest, hidden), Last message by (customer, AI, you) and Customer info (left a phone or email, pinned chats only). Each active filter shows below as a chip you can close with x.
- Underneath, **two dropdowns** (replacing four quick filters that used to spill onto two lines):
  - On the left, **who is handling it**. The button always names the current view with its count, for example "Waiting on you 4". It offers four choices, each with a line of explanation: **Waiting on you** (customers waiting for your answer or OK), **AI on it** (the AI is talking to the customer), **You're on it** (you took over and the AI keeps quiet), **Everything** (every chat, including ones only recorded). The page first opens on **Needs you**; if nothing needs you, it says so and offers **Show all**.
  - On the right, the **channel picker**. It lists nicks and Pages with tick boxes, grouped by channel under their real logos. Ticking a channel ticks everything in it, and each entry shows how many chats are **Waiting on you**. Ticking nothing means everything. It also has a search box, **Clear all**, **All set** and **Set up channels**. Point at the button to see which places are picked.

All these choices are remembered in the browser. The number on the **Chats** tab is the **Waiting on you** count.

**"A customer is waiting"** (one reason for Waiting on you) means: the customer wrote last, nobody has answered, **you have not opened the chat since** (opening it takes it off Waiting on you until the customer writes again), and the message is more than a friend-request notice ("accepted your friend request").

**Groups keep only their newest 1,000 messages.** The inbox keeps every message of private chats with customers, but each **group** holds only its 1,000 most recent; older ones are removed as new ones come in. This stops the store from growing for ever and means Naota does not keep strangers' words longer than it has to (a personal Zalo account in many groups records even groups where the bot may not reply). When groups already in the store are trimmed to the limit, Naota **first backs up the whole store file once** (a `customer_conversations.sqlite3.bak-truoc-cat-nhom-...` file next to the store) and **deletes that backup after 14 days**. To get the trimmed messages back, copy the backup over the store file within those 14 days. A conversation's counter of "messages ever received" never goes down.

**It loads a bit at a time, so nothing stalls.** The list loads 40 rows first; scrolling near the bottom (or pressing **Show more**) adds 40 more. Messages work the same way: opening a conversation loads only the **newest** 40, and scrolling near the top (or pressing **Show older messages**) loads 40 older ones while keeping your place. Every 5 seconds Naota asks only for messages **newer than the last one shown** and adds them at the end. If you are reading older messages when something new arrives, the view does not jump.

Click a conversation to open its history in the middle. Customer messages are on the left (white); AI replies (light violet) and your replies (blue) are on the right. Who wrote each bubble and when appear just below it, and customers are named only in groups. The chat header shows the customer's name with the chat's tags and a **+ Tag** button (which opens Info with the tag picker). The line underneath gives the channel, the nick and the **message count**. If a bot turn failed, it shows there too with its technical reason, so you can tell "the bot gave a wrong answer" apart from "the bot is broken". The page refreshes itself every few seconds.

## Who answers: the chat header and the coloured bar

**When the AI is allowed to answer here**, the three modes **AI answers**, **AI drafts** and **I answer** sit in the chat header to the right of the customer's name (on a phone, behind the mode button that opens a sheet). Point at them for one sentence about what is going on.

Below the name runs a **thin bar** in the colour of the chat's state with **a single sentence**, for example "The AI wrote a reply and waits for you to approve it". It **appears only when the chat needs you**, or when something can be switched on. While the AI is quietly handling things, the bar stays hidden to give the chat more space. Depending on the case, it offers:

- I answer is on and a customer is waiting: **Give it back to the AI**.
- **Not allowed yet**: **Allow the AI to reply here**. The bot keeps its other settings about whom it answers.
- **The AI was called in a group that is not allowed yet**: **Grant** or **Skip**.
- **The channel has no bot**: **Set up an AI for this channel**, which opens the bot form with that account already ticked.

Each change can be taken back with **Revert**, in a line that appears at the bottom of the screen.

**AI drafts, I approve**: the bot's turn runs as usual, but its reply is **not sent**. It waits **inside the writing area**, above where you type, on a light violet background, and the chat moves to Waiting on you. Change it if you like, then press **Send** (the inbox records it as the AI's words), **Redo** or **Throw away**. If the customer writes again first, the unapproved draft is replaced. Changing the mode keeps a waiting draft; replying by hand throws it away.

**To silence the AI in one chat only**, choose "Keep the AI out of here" in the Details panel. Every other chat carries on as before.

## Writing replies, and the "AI draft" button

The writing area has two buttons:

- **Send** sends your text exactly as written. On a computer, **Enter** sends and Shift+Enter starts a new line. On a phone, **Enter starts a new line**, as in the main chat, and you press the send button to send.
- **AI draft** treats what you typed as **an instruction to the AI**, for example "quote 20 cases wholesale, delivery Thursday". The AI writes a polite reply in the writing area, showing your instruction, with Throw away / Redo / Send. If the box is empty, the AI reads the chat and writes something by itself. **It never sends on its own.** Only the AI reads your instruction; it is never stored in the inbox.

Below the latest customer message, a **"Bot silent: reason"** line appears when the reply policy recorded one (for example "Score below threshold (0.52 / 0.60)"). **Reason** opens that bot's reply policy panel. **Have the AI answer this one** makes the AI answer that message now and send it, and the chat stays in AI answers. If the policy had decided to stay silent on that message, the bot also **learns from one more example**. If the AI wrote the reply but sending failed, the text is put in the writing area for you to send yourself.

Your message goes out through the chat's own channel. A Telegram or Zalo bot sends with that account's token. Personal Zalo sends through the exact account you scanned, **under your own name** (the box's placeholder reminds you, for example "Send as Naota An..."). If a channel cannot send from Naota yet, a line says so in place of the writing area.

Sending a message by hand in a chat set to **AI answers** **takes that chat over**: the AI keeps quiet with this customer until you choose AI answers again. Otherwise the customer would hear two voices at once. Choosing **I answer** does the same without sending anything, and from then on you can also answer in the channel's own app.

Two points to keep in mind:

- If the bot is still writing when you take over, it drops that reply, so the customer does not get two answers. A message already on its way still arrives.
- Taking over applies to **one chat**, not to the whole bot. Every other customer still gets the bot's replies.

## What the Info panel holds

- **Customer**: the name, nick or Page, any phone number or email they left, **tags** (add, remove, or create new ones on the spot) and, in a private chat, the **About this customer** section (since 12/11/2026; before that it was a note box). After each chat the AI writes down what is worth remembering about the customer, and the bot reads it when answering. You can still edit or add to it; it saves when you click outside the box. It belongs to the customer, so their other chats show it too. More in [Chatbots](25-chatbots.md), "Does the bot remember a customer over the long run?". A group has a simple **note** that only you can see.
- **The AI for this chat**: who answers (off in this chat, or one of the three modes); for groups, **the AI replies when** (called by name, when it sees a need, on every message); and **You type, the AI steps back** for how long. The last two are settings of the whole bot, and the panel tells you so. A link takes you to the bot's settings.
- **Came from**: the logo, the channel, and the nick or Page.
- **Block, Exit group, Delete chat**: the same three actions as in the "..." menu of the list, at the bottom of this panel, with the same wording and the same small line saying whether the action also happens on Zalo or on the Page. **Exit group** (for a Zalo group) leaves the group on Zalo and then deletes the chat from Naota as well. A deleted chat does not come back because of its old messages; only a message sent AFTER the deletion opens it again.

## Inside the Your channels tab

Every nick and Page is listed on the **Your channels** tab. On the left you see **Link another channel**, the **See every brain** switch, and then each channel with its real logo and its nicks or Pages. Every row says which AI is on duty (or "No AI set", "AI not used") and how many chats need you. A channel with two or more places offers **Give several Pages an AI at once**: tick them, choose a bot, Save.

Choose a nick or Page, and the right side shows:

- **AI watching this Page**: one dropdown for the bot. **Cancel** and **Save** only appear once you change something, and nothing happens until you press Save. **AI not used** means the place is just logged and no longer counts as a to-do on the tab. Changing the bot moves the place's existing chats to the new bot. A bot left with nothing to look after is switched off, and Naota tells you.
- **Details**: a button beside the bot dropdown. It opens the account card in a popup with the state, the recording switch, history import, edit and delete (described below), plus **Set up bot** when a bot is on duty. A red dot on the button means the account has an error. The card is no longer placed above the chat list.
- **Groups and contacts**: an **AI replies here** switch for each chat, a sentence about who is handling it, **Grant** when someone called the AI in a group not yet allowed, and **Go to chat**. Every change can be undone. While no AI is on duty, the switch is greyed out and, if pressed, tells you to choose one in the box above.

The number on the Your channels tab counts places that need you: an account with an error, or one without a bot that you have not marked "AI not used".

## Inside the Stats tab

Press the period button to open the date picker. Choose a quick range (today, yesterday, the last 7, 30 or 90 days, last month, this week or month so far) or a start and end day on the calendar, and press **Use**. Naota remembers the last period you looked at.

The page starts with a **benefit band**: how many messages the AI answered for you (compared with the previous period), its share of all answers, **the time it saved you** (estimated at 1 minute per AI answer) and **how many answers it sent while you were resting** (9 pm to 7 am in the brain's time zone). Four tiles follow: Customers looked after (with the new ones, meaning private chats whose first message falls in the period), First answer came after (AI against your own replies, the typical value), You answered, and Needs your reply (which opens the Waiting on you list). A **Busiest hours for customer messages** chart has 24 columns, with your resting hours in a stronger colour and the busiest hour named. At the end come **Per account: AI replies and your own replies** (one two-colour bar per account showing that account's own AI share) and AI answers for each bot.

Next to the period button is an **account picker**. Choose one account and the whole page counts only that account, so an account where a person does the typing does not drag down the share of one that only the AI answers. "You answered" counts messages a person typed, whether in Naota or on that account's own phone. All numbers come from the Naota inbox.

## How an account card looks

Every account customers write to appears as **the same kind of card**, whatever the channel: the channel's logo and name, the account name, its state (running, off, or error with the reason), the bot on duty, the counts of conversations and unread messages, and what the channel can do (groups, files, replying from Naota). No channel has a section of its own, Zalo included. A channel added in future simply appears as another card.

There are two kinds of account. They differ in how you get them, not in how they look:

**Bot accounts** (Telegram, Zalo Bot) are just a token. Press **Add account**, choose the channel type, paste the token and press **Test it**, so Naota asks the platform which bot it is. Give it a display name and Save. A bot account records into the inbox while the bot serving it is switched on. With no bot on duty, the card says so and offers **Create a bot**, which opens the form on the Bot tab with that account ticked. You can delete the account once no bot uses it; conversations already recorded are kept.

**Your own accounts** (personal Zalo) come from the **Connections** page (the QR scan in Zalo Agent MCP) and appear here with a **Save chats** switch. Switch it on and Naota reads new messages through the MCP every 20 seconds and writes them into the inbox. Three plain facts about this channel:

- **It starts off.** Switching it on keeps your Zalo session open all the time through an unofficial API, so the account stays signed in 24/7 on the machine running Naota. That is your decision, not Naota's. Use a spare account.
- **Only messages from the moment you switch it on are stored.** No older history is fetched. Messages you send from your phone appear as "You".
- **No bot is on duty.** Replying from the Inbox sends under your own name. Letting a bot answer through this channel deserves a separate, deliberate decision.

## Where the data is and what is kept

The store is in the Naota state folder (`customer_conversations.sqlite3`), apart from the chat session store. **Text** is kept for the long term. For pictures, files and voice, only the message type and a description are kept; the original files follow Naota's usual clean-up. Reading the same message twice (after a restart, for example) never creates a second row.

Deleting a bot does **not** delete its conversations or the channel accounts it served. Customer history belongs to you, and a token can be used again. Older bots that kept their token inside the bot move to the account model automatically when you update; the token, the conversations and the allowed groups are all kept.

### Scripts that read customer chats

When a recurring job runs a file from `Naota/scripts`, that file can read the customer chats and bot logs of its own brain. To let it read other brains, tick **Scripts in this brain may read the customer chats of other brains (read only)** in the **Channels** tab. The box is off by default. Unticking it shuts access at once, even while a script is running.

The script sends a `GET` to the address in `NAOTA_INBOX_URL`, with the header `Authorization: Bearer` followed by the value of `NAOTA_INBOX_KEY`. The key works only on the machine running Naota and expires when the script ends.

- `op=chats`: the list of chats (`q`, `status`, `limit`, `offset`).
- `op=messages&id=...`: the messages of one chat.
- `op=bots`: the bots. `op=bot_log&bot=...`: the answers one bot logged.
- Add `brain=Brain folder name` for another brain, or `brain=*` for all of them.

## For developers adding a channel

Everything the core knows about a channel is in the **channel registry** (`server/channels/`, one file per channel). A channel file declares its id, name, logo key and kind (`bot` uses a token, `account` uses a session that is already signed in, `webhook` is for platforms that call back), its capabilities (groups, text, files) and how to get a token. It also provides functions: checking the token and the long-poll transport (for the bot kind), listing accounts and switching recording (for the account kind), and `gui` to reply from Naota. Incoming messages are turned into the shared event (`channel`, `account_id`, `external_chat_id`, `sender_type`, `text`, `external_message_id`, `created_at`) and written to the store.

A new channel means one file in the registry, one line to register it and one logo in `icons.js`. The bot store, the supervisor, the API and all three tabs pick it up, and nothing else needs changing. The API:

- `GET /channels` lists channel types and their capabilities; `GET /channels/accounts` lists every account in one shape.
- Managing accounts: `POST /channels/verify-token`, `POST /channels/accounts`, `POST /channels/accounts/{id}/update`, `.../watch` (account kind), `.../delete`.
- `GET /conversations` returns the list with stats, filtered by `channel`, `bot_id`, `account_id`, `q`.
- `GET /conversations/{id}/messages` returns the message history; `POST /conversations/{id}/reply` replies through the channel.
- Marking read and switching mode: `POST /conversations/{id}/read`, `POST /conversations/{id}/mode` (`ai` or `human`).
- `GET /conversations/channels` and `POST /conversations/zalo/{conn_id}/watch` are older names that still work.

## Problems and fixes

- **The bot is on but there are no conversations**: the store only records from the moment the channel was connected. Send the bot a test message. If it stays empty, look at the bot's Log tab on the Chatbots tab.
- **The bot card says "no channel account yet"**: the bot has no token to work with. Press Edit and tick an existing account or paste a new token.
- **Sending from the Inbox fails**: the error text comes straight from the platform (token revoked, the customer blocked the bot, the Zalo session expired). A message that was not sent is not stored.
- **Personal Zalo shows a red error on the Your channels tab**: usually the QR session has expired, or the machine lacks Node.js 20. Check the Zalo connection on the Connections page and scan the QR code again if needed. The reader tries again after 90 seconds.
- **You pressed Take over but the bot still answered once**: that turn had already started before you clicked. From the next message on, the bot keeps quiet.

## Need more: the Customer management (CRM) pack

The Store offers a **Customer management (CRM)** pack (`naota.crm`) built on this inbox. After installing it, ask Naota things like "who has waited over 2 hours without a reply", "what did Lan ask", "tag Lan as VIP", "how many new customers this week", "export customers who asked for a price to Excel". It includes a customer-care agent and a daily review workflow. The pack only reads the inbox and writes tags and notes on customers; it never sends anyone a message.

## Related pages

- [Chatbot (a dedicated bot)](25-chatbots.md) - making a bot and putting it on duty.
- [The Zalo Bot channel](26-zalo-bot-channel.md) - your own Zalo bot for talking to Naota.
- [Zalo Agent MCP](12-zalo-agent-mcp.md) - linking a personal Zalo account.
