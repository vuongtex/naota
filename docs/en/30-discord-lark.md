# 30 - Discord and Lark/Feishu

*[Tiếng Việt](../30-discord-lark.md) · **English***

Naota can chat with you inside Discord and inside Lark (Feishu is the edition of Lark sold in mainland China). Both are **admin channels**. Whoever writes there is treated as you, with everything the dashboard can reach: your brain, your tools, your background work. Each one has its own tab on the **My channels** page.

Bots that serve **customers** live elsewhere, on the **Chatbots** page. Lark can be used there (see [Customer bot on Lark](#customer-bot-on-lark)); Discord cannot yet.

| | Discord | Lark / Feishu |
|---|---|---|
| Who opens the connection | Naota, through the Gateway, so **no domain is required** | Naota, through a persistent connection, so **no domain is required** |
| What you hand Naota | One bot token | The App ID and App Secret of a custom app |
| Group behaviour | Replies when someone @mentions the bot or replies to it | Replies when someone @mentions the bot |
| Files | Pictures and documents in and out (10 MB cap on what Naota sends) | Pictures and documents in and out |
| Voice notes | Turned into text, provided one ear is available: a ChatGPT plan, a Groq/OpenAI/Gemini key or the offline ear | Turned into text, same condition |
| Bot commands | `!stop`, `!new`... (Discord keeps `/` for itself) | Either `/stop` or `!stop` |

Both channels start **closed**. Nobody can use them until you say so. When someone new writes to the bot, they receive a 4-digit pairing code and appear on that channel's tab. Press **Allow** and they are in. You never have to look up user IDs yourself.

---

## Setting up Discord

### Step 1. Make the bot (one time, roughly 3 minutes)

1. Go to [discord.com/developers/applications](https://discord.com/developers/applications), press **New Application** and give it a name such as "Naota".
2. In **Bot**, press **Reset Token** and copy the token. Discord shows it a single time; if you lose it, reset it again.
3. In **OAuth2** → **URL Generator**, tick the **bot** scope, then the permissions **View Channels**, **Send Messages**, **Read Message History** and **Attach Files**. Open the link it builds and invite the bot to your server.

You do not have to switch on **Message Content Intent** or any other privileged intent. Naota only reads direct messages sent to the bot and messages that @mention it, and Discord gives the full text of both without any intent.

### Step 2. Link it to Naota

1. On the **My channels** page, open the **Discord** tab, paste the token into **Bot token** and press **Save and switch on**.
2. The status beside the channel name changes to **Live**.
3. Send the bot one direct message on Discord. You need to be in at least one server with it. The bot answers with a pairing code, and your name shows up on the Discord tab with the same code. Press **Allow**.
4. Press **Try sending** to check that messages from Naota reach you as well.

In a server channel, write `@Naota your question`. The answer arrives just below, as a reply to you. Talk between people that does not @mention the bot is not read.

### When Discord misbehaves

- **"Discord rejected the bot token"**: the token is wrong, or you pressed Reset Token after copying it. Reset once more, paste the new token and save.
- **"The bot asks for an intent that is not enabled"**: the current version never needs one. Seeing this means an old build is running.
- **The test cannot open a DM**: the person you allowed must be in a server with the bot and must accept direct messages from members of that server.
- **No answer in a channel**: the bot is missing **View Channels** or **Send Messages** in that channel. Look at the bot role's permissions in the channel settings.

---

## Setting up Lark or Feishu

Lark (open.larksuite.com) and Feishu (open.feishu.cn) are two separate platforms. An app created on one does not exist on the other. Companies outside mainland China nearly always use **Lark**, which is why the **Lark edition** field starts on Lark.

### Step 1. Make the app (one time, roughly 5 minutes)

1. Open the developer console: [open.larksuite.com/app](https://open.larksuite.com/app) for Lark or [open.feishu.cn/app](https://open.feishu.cn/app) for Feishu. Press **Create Custom App** and name it.
2. Under **Add features**, add **Bot**.
3. Under **Permissions & Scopes**, grant the rights to read direct messages sent to the bot, read group messages that @mention the bot, send messages as the bot, and read files attached to messages. Searching for `im:message` and `im:resource` finds them.
4. Under **Credentials & Basic Info**, copy the **App ID** (it looks like `cli_...`) and the **App Secret**.

### Step 2. Link it to Naota, then switch on events

Do these in order. The Lark console only lets you save the "persistent connection" option while a connection is actually open, so Naota has to be running first.

1. On the **My channels** page, open the **Lark** tab. Pick the **Lark edition** (Lark or Feishu), paste the **App ID** and **App Secret**, and press **Save and switch on**. The status changes to **Live**.
2. Back in the console, under **Events & Callbacks**, select **Receive events through persistent connection** and save. Then press **Add Events** and add **Message received** (`im.message.receive_v1`).
3. Under **Version Management & Release**, create a version and publish it. If your company has a Lark admin, they must approve it.
4. In Lark, search for the bot by name and send it one direct message. It answers with a pairing code, and you appear on the Lark tab with that code. Press **Allow**.

To use it in a group, add the bot to the group and write `@Naota your question`. The answer comes right under your message. Lark shows no typing indicator for bots, so Naota adds an "on it" reaction to your question while it works.

### Customer bot on Lark

A bot made on the **Chatbots** page can talk to customers on Lark or Feishu. Every chat appears in the shared **Chats** tab, and a person can take over whenever needed.

1. Give the customer bot an app **of its own** (do step 1 again under a new name). Do not share the admin channel's app: Lark hands out messages at random among all connections of the same app, and Naota will refuse that setup anyway.
2. Besides the step 1 permissions, think about two more. Reading **all group messages** (not only @mentions) lets the bot follow a group by itself. Reading **user info** (contact) and **chat info** (`im:chat`) lets the Inbox show real customer and group names instead of `ou_...` ids. The bot runs fine without them; you just see ids.
3. On the **Chatbots** page, go to **Your channels** and add an account with channel **Lark**. Paste the **App ID** and **App Secret** with a space between: `cli_... SECRET`. Naota works out whether the app belongs to Lark or Feishu. To fix the choice yourself, put the word `feishu` (or `lark`) at the end.
4. On the same page, create the bot, link the account and switch the bot on. Then finish step 2 above in the console: persistent connection, the `im.message.receive_v1` event, and a published version.

### When Lark misbehaves

- **"Lark refused the App ID / App Secret"**: a character got lost while copying, or the platform is wrong (a Lark app with Lark edition set to Feishu, or the reverse).
- **Live, yet nobody gets an answer**: the `im.message.receive_v1` event was not added, persistent connection was not selected, or permissions changed without a new release. Each change of permissions needs a fresh published version.
- **"Lark refused the connection ... too many connections"**: some other Naota is already connected with this app. Give each Naota its own app.
- **The test fails with "this user cannot see the bot"**: the app is not made available to that person. Widen the user scope when you publish.
