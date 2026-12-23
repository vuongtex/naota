# Zalo Agent MCP

*[Tiếng Việt](../12-zalo.md) · **English***

> **Zalo shows up in THREE parts of Naota. Keep them apart.** This page is about the first one:
> signing in with **your personal Zalo account** so Naota can do things for you. The other two
> go through the official API. They are safe, but they only see messages sent straight to the bot.
>
> | | Zalo Agent MCP (this page) | [Zalo Bot channel](26-zalo-bot-channel.md) | [Chatbot](25-chatbots.md) |
> |---|---|---|---|
> | Who is talking | You | A separate bot | A separate bot carrying an Agent's name |
> | API | Unofficial (zca-js) | Official | Official |
> | Account might get locked | Yes | No | No |
> | Reads older conversations | Yes; groups only from the moment Zalo is connected here | Only what was sent to the bot | Only what was sent to the bot |
> | Writes to people who never contacted the bot | Yes | No | No |
> | Purpose | Naota working for you | **You** talking to Naota | **Customers** talking to Naota |
>
> All three can run together without getting in each other's way.

A personal Zalo account is linked through the MCP of
[`naota-zalo`](https://github.com/vuongtex/naota-zalo), the Zalo CLI that Naota maintains itself. It
runs as one MCP process: you sign in with a QR code, then its tools read and search conversations
and send messages.

> `naota-zalo` talks to Zalo through `zca-js`, an unofficial API. Zalo does not support this
> kind of connection, and the account can be limited or locked. Use a spare account, do not send
> automated messages in bulk, and accept that the risk is yours.

## Before you start

- Node.js 20 or later on the machine or VPS that runs Naota, with access to GitHub for the first download.
- A phone that is already signed in to the Zalo account you want to link.
- Naota running, and you able to sign in to its dashboard.

Naota locks `naota-zalo` to one release tag (at the moment `v1.13.2`) and installs it straight from
that tag's tarball on GitHub, so no npm account or Git is needed. Only the `zca-js` library inside
follows its regular npm releases. Naota uses this build in place of the third-party
`zalo-agent-cli` 1.6.2; connections that were signed in before move over without scanning a new QR code.

## Linking with a QR code

1. Go to **Connections**, find **Zalo Agent MCP** and press **Link up**.
2. Read the warning about the risk, enter a name you will recognise if you like, and press **I know the risk, show me the QR code**.
3. On your phone, open the QR scanner in the Zalo app and scan the code shown on the dashboard.
4. Once the account card appears under **Linked**, the link is working.
5. For another account, press **＋ Add an account**. Every account has a session folder of its own,
   so accounts never overwrite each other.

The **Guide on GitHub** button on the Zalo card always opens this page:

<https://github.com/vuongtex/naota/blob/main/docs/en/12-zalo-agent-mcp.md>

## Bringing older messages into Conversations

Straight after you link Zalo, the Conversations tab only contains messages from the moment **Save chats** was turned on. To fetch earlier ones, go to the Chatbot page, Channels tab, choose the Zalo account, press **Info** and then **Import old messages**. If the Zalo account already has a bot, you can also press the Zalo chip on that bot's card in the Bots tab.

- Naota uses the messages naota-zalo receives every time it connects. That is roughly the last **2 weeks**, because Zalo does not go back further. Up to 5,000 messages are taken per run.
- **Groups only have messages from the moment Zalo is connected here.** Zalo does not hand out older group messages.
- A chat **with no messages yet** gets everything that can be fetched. A chat that **already has messages** only gets the ones **older than its first stored message**, slotted in above it in time order. (Earlier releases skipped such chats.)
- The bot **does not reply** to imported messages, they **do not count as unread**, and groups still keep only their newest 1,000 messages as before.
- After scanning the QR code, give Zalo a few minutes to finish sending old messages before you press the button. Pressing it again never creates duplicates.

## Tools in the MCP

| Tool | Purpose | Action level |
|---|---|---|
| `zalo_get_messages` | Reads new messages waiting in the buffer, with cursor support | Read |
| `zalo_get_history` | Reads the earlier messages of one chat, page by page, with `replyTo` and `mentions`. Group messages can be read from the moment Zalo is connected here | Read |
| `zalo_search_history` | Searches the stored messages of all chats by sender or by date range | Read |
| `zalo_get_group_joins` | Shows who joined a group and when, filtered by group, person or dates | Read |
| `zalo_list_join_requests` | Shows who is waiting to be let into a group that needs approval | Read |
| `zalo_review_join_requests` | Accepts or turns down people waiting to join | Dangerous |
| `zalo_list_threads` | Lists the chats now in the buffer | Read |
| `zalo_search_threads` | Finds a group or a person by name | Read |
| `zalo_get_labels` | Returns the labels the owner put on chats in the Zalo app, for one chat or all of them (naota-zalo 1.6.0 or later) | Read |
| `zalo_view_media` | Downloads or opens a picture, sound or video on the server. The brain does not get to see it; see `zalo_read_images` below | Read |
| `zalo_mark_read` | Marks messages as dealt with up to a cursor | Write |
| `zalo_send_message` | Sends a message to a person or a group | Dangerous |
| `zalo_send_file` | Sends files (Excel, PDF, Word...) with a message, only from the session outbox (see "Sending images and files") | Dangerous |

This list matches the `naota-zalo` 1.5.0 source code. History only goes back to when the MCP
connected, plus what Zalo sends again on each connect (about the last two weeks). Nothing older
can be reached through any API.

### When a message might be missing (naota-zalo 1.5.0)

The three reading tools only see what naota-zalo recorded itself: messages that came in while it
was connected, and Zalo's replay at each connect. Zalo cannot be asked for a private chat's history
afterwards. So a message that arrives during a gap (Naota restarting or updating, the network
dropping, another Zalo Web session taking the connection) is only seen if the replay brings it back.

- History is now **saved to disk** for 30 days, in the account's session folder, so a restart no
  longer erases it.
- Every reading result includes `sync`. `sync.complete: false` means the connection was down for
  part of the period and the replay did not fill it (`sync.gaps` gives the times). A message could
  be missing, which is **not** the same as the person not answering. In that case Naota holds back
  the step that was waiting (an approval, a publication) and lets the owner know.
- Messages from a gap that the replay recovers are added to the live feed with
  `recovered: true`, so they appear in the Conversations tab as well.

## Letting people into a group

From naota-zalo 1.2.0, for groups where joining needs approval:

- **Naota tells you when someone asks to join**, through the inbox bell and your Telegram, with one
  message per group listing the names of the people asking and the group name.
- **You choose, Naota carries it out.** Ask "who is waiting to join Zoom | NAOTA?" and Naota lists
  them. Say "approve everyone" or "approve Lan, reject Minh", and Naota does it and tells you how it
  went for each person.
- **A dedicated bot never approves anyone by itself.** Join requests are not passed to bots.
- The Zalo account you scanned has to be the group's **owner or a deputy**, otherwise Zalo says no.
  Approving changes who belongs to the group, so it is a dangerous action and the Zalo connection
  must be at Full access.

## When someone new joins a group

With naota-zalo 1.1.0 or later, Naota knows who has just joined a group and **at what time**,
people added by your own account included:

- **You can ask about it.** For "who joined Zoom | NAOTA this week?", the brain calls
  `zalo_get_group_joins` and replies with names and times. The record is kept in
  `~/.zalo-agent-cli/group-joins.jsonl` inside the connection's session folder. It holds the latest
  5000 joins and survives restarts.
- **A dedicated bot gets an event.** In a group where the bot is allowed, each new member is sent to
  the bot's Agent as an event, regardless of the "In groups, the bot talks when" setting. The Agent follows its own
  instructions (a welcome and a question, for example), and whatever it sends tags the new member.
  Naota itself **has no built-in greeting**: if the Agent's instructions do not mention new members,
  the bot says nothing. When many people join at once and the bot reaches its rate limit, it also
  says nothing rather than complaining "you are typing too fast".
- **Limits.** Zalo only sends these events while connected, and the member list has no join date.
  Anyone who joined before this feature existed, or while the Naota machine was off, is not in the
  record.

## The Zalo extras pack (Naota Store)

Three groups of tools described below (reading images, sending images and files, and tagging
people along with notes, reminders and polls) cover exactly what the standard MCP is missing. They
are not built into the app. They come in the **`naota.zalo`** pack from Naota Store, so people who
never use Zalo do not have to carry them:

- **As soon as you scan the Zalo QR code, Naota offers the pack** through the store's normal consent
  screen. The screen lists every code file, and the "Turn on after installing" switch is already on because you have
  just linked Zalo yourself. Press Install and all the tools are ready.
- **On a machine where Zalo was linked earlier**, the Connections page shows a reminder with an
  **Install companion pack** button. Naota never installs a code pack without asking you.
- The Zalo connection, the Conversations tab and the Zalo chatbot are part of the app and work without the pack.
  Without it you only lack the extra tools.

## Reading images posted in a group

The Zalo MCP gives back just a **link** to each image and keeps messages for 2 hours.
`zalo_view_media` opens the image in the server's own viewer and does not pass it to the brain.
That is why the `naota.zalo` pack includes `zalo_read_images`:

| Tool | Purpose | Action level |
|---|---|---|
| `zalo_read_images` | Pulls the images posted in a group into the brain and tells the brain what they show | Write (stores images in the brain) |

Just ask in the chat, for example "look at the receipt Lan just posted in the Sales group".

- **Images are fetched from Zalo directly**, not from the MCP's 2-hour buffer. Naota asks Zalo for the
  group's recent messages (30 unless told otherwise, 100 at most) and takes the newest images, up
  to 8. For a private chat, only images still in the MCP buffer can be fetched.
- **Images are stored in `attachments/zalo/<group id>/`** inside the brain, so they appear right in
  the chat.
- **Any brain can "see" them.** Claude Code and Codex open the image files on their own. The API
  engines (OpenRouter, Gemini...) cannot look at images, so ChatGPT, on the plan you are signed in
  with, looks at them and describes them, copying any words and numbers exactly. If ChatGPT is not
  signed in on the Models page, the images are still fetched but come without a description.

The part where ChatGPT looks at images belongs to the app itself (the bundled `image-chatgpt`
plugin, tool `naota_describe_image`). It can therefore look at any image in the brain, whether or
not the Zalo pack is installed.

## Sending images and files

The `zalo_send_message` tool above **sends text only**. To send a picture (for example one Naota
has just made) or a file (a PDF report, a spreadsheet), use `zalo_send_image` from the `naota.zalo`
pack. It sends from the same Zalo account you scanned the QR code with.

| Tool | Purpose | Action level |
|---|---|---|
| `zalo_send_image` | Sends a picture or a file together with a message | Dangerous (Full access level) |

Say it in the chat, for example "send this image to the Sales group" or "send the July report to
Nam over Zalo".

Three things to keep in mind:

- **Only files from the brain in use can be sent.** This limit is on purpose. Without it, one
  sneaky message in a chat could get Naota to send any file on the server to the outside, and a
  Zalo message cannot be taken back.
- **Each send carries one kind only**: all pictures or all files, at most 10. Mixing them makes Zalo
  show the wrong type, so Naota reports the problem instead of guessing.
- **When more than one Zalo account is linked, Naota asks** which one to send from. Sending from the
  wrong account means speaking as someone else, so this is no place for guessing.

Like the Zalo connection itself, this needs Node.js 20+ on the machine that runs Naota.

### Why files travel differently from images

An image uploaded to Zalo has a link straight away. A file (Excel, PDF, Word, zip, video, even a
`.bmp` image) does not: Zalo announces "uploaded" only over the account's **live connection**.
Naota used to send files with a one-off command that never opened that connection, so the command
sat waiting until it was killed at 120 seconds, and the file never arrived. A second connection is
no solution either: Zalo allows one Web connection per account and would push out the one serving
the inbox.

So files are sent with the `zalo_send_file` tool of the MCP process that holds the connection:

- Naota copies the file into the Zalo session outbox (`.zalo-agent-cli/outbox/` in the session
  folder), calls the tool, and removes the copy afterwards. The tool only accepts files from that
  outbox, so a model calling it directly cannot send any other file from the server.
- **If Zalo has not confirmed within 60 seconds, you get a clear error and NOTHING is sent**, even if
  the confirmation turns up later. It is safe to try again. If the live connection drops, you are
  told immediately, with no waiting.
- Images (jpg, png, webp, gif) still go the old way.
- If the Zalo connection runs an older `naota-zalo` that lacks this tool, Naota tells you to update
  Naota and turn the Zalo connection off and on again (no new QR scan).

From the command line, `naota-zalo msg send-file` fails straight away when no live connection is
open. `--listen` makes it open one just for that send, but use it only on a machine that is NOT
running the Zalo MCP, because the new connection pushes the MCP's connection out.

## Tagging people, and notes, reminders and polls

Since `zalo_send_message` sends only text, it cannot tag anybody, and the Zalo MCP has no notes, reminders or polls. The `naota.zalo` pack fills those gaps with five tools that every brain can use:

| Tool | Purpose | Action level |
|---|---|---|
| `zalo_group_members` | Lists the members of a group (id and name), or finds one person by name | Read |
| `zalo_send_mention` | Sends a message to a group and tags the right people | Dangerous (Full access level) |
| `zalo_create_note` | Creates a note in the group, optionally pinned | Dangerous (Full access level) |
| `zalo_create_reminder` | Creates a reminder that appears inside Zalo, with a time and a repeat (daily, weekly, monthly) | Dangerous (Full access level) |
| `zalo_create_poll` | Creates a poll for the group: several answers allowed, anonymous, with a closing time | Dangerous (Full access level) |

Ask in the chat, for example "message the Sales group and tag @vuong: meeting at 9am" or "create a poll in the Naota class group: what for lunch".

Four things to keep in mind:

- **Saying a name is enough to tag someone.** "@vuong" and "Hoàng Ngọc Vương" both work; upper and lower case and accents do not matter. Naota first looks for the real Zalo id among people who have already spoken in the group, then in Zalo's member list. **If a name matches several people or nobody, Naota asks you with the candidates** instead of guessing, because a wrong tag cannot be undone. `@All` is used only when you clearly ask for it.
- **This is not Naota's own reminder** (`naota_schedule`). It appears inside Zalo, so the whole group sees it. Times follow Naota's timezone.
- **If the group stops members from creating notes or polls**, Zalo refuses and Naota passes on the reason as it is. If a command times out, Naota says it **cannot tell whether the item was created** and asks you to look in the group before trying again, so you do not end up with two polls.
- **When more than one Zalo account is linked, Naota asks** which one to use, just as when sending images.

## Bold and coloured text, and "typing..."

A bot replying from a personal Zalo account now writes more like a real person:

- **Bold, italic, strikethrough and coloured text.** When the bot writes `**85.000đ**`, the customer sees bold text instead of stars. Colours look like `{red:50% off}`, using `red`, `orange`, `yellow` or `green`, and size uses `{big:...}` and `{small:...}`. A line starting with `- ` turns into `•`, and a heading turns into a bold line. The bot is told to highlight only one or two things, the way a person texting would.
- **"Typing...".** In private chats, the customer sees the typing indicator while the bot works on its answer. This needs naota-zalo 1.9.0 or later. With an older version the bot replies normally, just without the indicator. Groups never show it, because the bot deliberately stays quiet on many group messages.

Formatted messages are sent with `naota-zalo msg send --style`. If that command fails, the message is still delivered as plain text with the symbols stripped.

## Talking to it in chat

Use everyday language:

- "Is there a Sales group on Zalo? Find it for me."
- "Show me the last 20 messages in the Sales group."
- "Has anyone written to me on Zalo?"
- "Tell the Sales group: we meet at 9am tomorrow."

When you want something sent, give the name or `threadId` clearly, the content, and whether it is
a person or a group. If the search finds several chats with the same name, Naota has to ask you
instead of guessing. If exactly one chat matches, Naota sends at once with `zalo_send_message`. No
listener needs to be switched on, the other person does not have to write first, and no watch list
is involved.

## Permission levels

A new connection starts at **Full access**, so that `zalo_send_message` is usable.

- **View only**: just the five reading tools.
- **Drafts only**: adds `zalo_mark_read`, but sending stays blocked.
- **Full access**: sending is allowed (`zalo_send_message`, `zalo_send_image`), and so are the tools for tagging people and creating notes, reminders and polls.

Change the level from the menu of the account chip on the **Connections** page. Background work
that runs at a lower level is still kept from sending by the MCP Hub, even if the account itself is
at Full access.

## What changed compared with the old Zalo integration

The current setup no longer has the `listen --webhook` sidecar, the `/hook/zalo` endpoint, the
"Listen continuously" panel, the per-chat rules file, or the two plugins `naota_zalo_rule` and
`naota_zalo_send`. There is also no listener process that switches the MCP connector off and on.

As a result, Naota does not pass Zalo messages on to Telegram in the background. To check your
messages, ask Naota. Through MCP it can use `zalo_get_messages` for buffered messages or
`zalo_get_history` for history.

## Problems and fixes

- **No QR code shows up**: make sure `node --version` reports 20 or higher and that the machine can
  reach npm and GitHub (`codeload.github.com`).
- **The QR code has expired**: close the connection window and press **Link up** to get a new code.
- **A chat cannot be found**: try `zalo_search_threads`. For older messages use `zalo_get_history`
  instead of relying on `zalo_get_messages` alone.
- **Sending is blocked**: open the account chip menu and raise the level to **Full
  access**.
- **It says the session is being used elsewhere**: close Zalo Web or any other `naota-zalo`
  (or old `zalo-agent-cli`) process using the same account, then try again.
- **You want a completely fresh sign-in**: remove the connection on the dashboard, then connect and
  scan the QR code again. The session folders of other connections are not affected.

## Links

- [The `naota-zalo` repository](https://github.com/vuongtex/naota-zalo)
- [zca-js](https://github.com/RFS-ADRENO/zca-js), the library underneath that talks to Zalo
- [Connections and MCP permissions in Naota](09-connections-and-business-data.md)
