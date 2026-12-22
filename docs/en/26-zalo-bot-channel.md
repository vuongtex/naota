# The Zalo Bot channel

*[Tiếng Việt](../26-kenh-zalo-bot.md) · **English***

Talk to Naota from inside Zalo, without opening the dashboard or installing Telegram. You write to a dedicated Zalo bot as if it were a person, and Naota replies using the same brain and memory that run on your computer or VPS.

The channel goes through Zalo's **official API**, so your account is not at risk of being locked.

## Three Zalo features, three different jobs

Naota uses Zalo in three places. One look at this table saves a lot of guessing later.

| | Page | Who talks | What for |
|---|---|---|---|
| **The Zalo Bot channel** (this page) | My channels | A dedicated bot | **You** talking to Naota |
| [Chatbot](25-chatbots.md) | Chatbots | A dedicated bot carrying an Agent's name | **Customers** talking to Naota |
| [Zalo Agent MCP](12-zalo-agent-mcp.md) | Connections | Your own Zalo account | Naota **acting for you** |

The first two use the official API and are safe, but they only see what people send straight to the bot. The third signs in to your real account, so it can read your conversations and write to anyone, and the price is that the account may be limited or locked.

You can run all three together. They do not get in each other's way.

## Getting a bot token

1. In the Zalo app, look up the Official Account named **Zalo Bot Manager**.
2. In that chat, pick **Create bot**.
3. Give the bot a name. It **has to begin with the word "Bot"**, for example "Bot Naota Của Tôi".
4. Zalo sends the token as a message. It looks like `123456789:abc-xyz`.

The token **never expires** unless you reset it in Zalo Bot Manager. Keep it secret: anyone holding it controls the bot.

## Switching the channel on

1. In the dashboard, open the **Connections** group and then **My channels**.
2. Scroll down to the **Zalo** card.
3. Tick **Enable the Zalo bot** and paste the token into the Bot token field.
4. **Do not fill in "IDs with access".** Press **Save and switch on**.
5. On your phone, open Zalo, find the bot you made and send it anything.
6. The bot answers with a 4-digit **pairing code**.
7. Go back to the Zalo card. A **People waiting for your OK** block shows your Zalo name with the same code. Press **Approve**.
8. Write to the bot once more. Now Naota really answers.

### Why it works this way round

Zalo has no way for you to look up your own Zalo id, and the id is something like `0123456789abcdef0123`, not a number you could read off anywhere. So Naota does it the other way: anyone who writes to the bot shows up on the dashboard with their **real Zalo name**, and one click lets them in.

The pairing code is there for when two people have the same name. Ask the person to read you the code from the bot's reply and compare it with the one on the dashboard.

### An empty Chat ID field lets NOBODY in

Here Naota **behaves differently from Telegram on purpose**, so do not let it catch you off guard.

On [Telegram](11-telegram.md), an empty Chat ID field means anyone who finds the bot can use it, which is why that guide warns you not to leave it empty. On Zalo, an empty field means **nobody is allowed yet**, and everyone who writes is put in a waiting queue.

If it were otherwise, the setup steps above would leave your brain open to anyone during the gap between turning the bot on and pressing Allow.

## What works over Zalo

Nearly everything that works on Telegram: asking for figures from MCP, reading and writing brain files, using skills, queueing background work, setting reminders. Every engine can do this, because the tools go through the MCP Hub instead of belonging to one brain.

The short commands (`/status`, `/reset`, `/stop`, `/model`, `/brain`, `/notes`...) work as well. Unlike Telegram, **Zalo has no command menu**, so you type them out.

Results of background work and reminders that you set up from Zalo **come back to the same Zalo chat**. They never wander off to Telegram.

### Giving orders by voice

Hold the microphone button in Zalo, talk, let go. Naota turns your words into text and acts as if you had typed them.

**You need one ear**, meaning something that turns speech into text: a ChatGPT plan connected on the **Models** page, a Groq API key ([console.groq.com](https://console.groq.com), has a free tier), an OpenAI or Gemini key pasted on the **Models** page, or the **Offline ear** installed from the **Tools** page. With none of these, a voice message gets a clear reply saying an ear is needed, never silence. As soon as one is in place it starts working, without restarting the bot.

These are **the very same ears the Telegram channel uses**. Set one up once and both channels can hear.

Good to know:

- **Anything that affects the outside world waits for your OK.** Sending a message, publishing, booking a calendar slot, spending money, changing a file: Naota first writes "I heard: ..." and waits for you to confirm. Asking for figures, looking things up and summarising happen at once.
- **The recording is not kept in the brain.** Once it has been heard and turned into text, it is gone.
- If the audio cannot be turned into text, is too big, or every ear fails, the bot tells you why. It never just goes quiet.
- **A risk that only Zalo has:** Zalo has not published how voice messages are structured, so Naota might not find the link to the audio file in what Zalo sends. If that happens, the bot says clearly that it could not download the file, and the server log gets a line `[zalo voice] could not find the voice file path in the payload` with a sample of the data. Pass that line to the developer and it can be fixed quickly. Telegram does not have this problem, because its format is fully documented.

### Sending a file to the bot (PDF, Word, Excel, video)

Photos, stickers and voice messages reach a bot normally. **Documents and videos do not have their own message type for bots yet.** Zalo sends an event called `message.unsupported.received` instead, and Zalo's documentation says that event has no content.

Naota copes with both outcomes:

- **Zalo includes a link to the file:** Naota saves the file in the brain's inbox (20MB at most) and reads PDF, Word (.docx), Excel (.xlsx) and plain-text files (.txt, .csv, .md...). Send a file with a question and the answer comes from that file. A photo sent as a file is handled like a photo.
- **Zalo includes nothing:** the bot tells you the content did not come through and asks you to paste the text or send a screenshot. In the past the bot simply stayed silent here.

To find out what Zalo actually sends your bot, send it a file and look at the server log. A line `[zalo file] no file link in the payload of ...` means there was no link, and the line shows a sample of what Zalo sent. If that sample does contain a link that Naota missed, send it to the developer.

If documents need to go back and forth a lot, two routes are more dependable for now: [Telegram](11-telegram.md), or [personal Zalo](12-zalo-agent-mcp.md), which reads the PDF, Word and Excel files that customers send.

On the owner's bot, nothing is downloaded for people who are **not allowed yet**. Photos, voice messages and files are fetched only for chats on the allow-list.

## Four ways Zalo does less than Telegram

Listed here up front so you do not take them for bugs.

**No live status message.** Zalo cannot edit or delete a message once it is sent, so Naota cannot post a "calling a tool..." line and keep updating it as it does on Telegram. While you wait you only see the "typing" dots. To make up for it, the answer ends with a trace line such as `⚙ pos_statistics · Read · 8s`, naming the tools used in that turn.

**No documents going out.** The Zalo Bot API has no way to send a document, so PDFs, spreadsheets and .docx files cannot be delivered on this channel. Naota tells you it could not send the file and gives you its path in the brain, instead of dropping it silently. Sending images is experimental.

**At most 2000 characters per message** (Telegram allows 4096). Longer answers are split into several messages in a row automatically.

**No buttons.** When Naota needs to ask you to choose something, it writes a question with a numbered list, and you reply with the number.

## The Send test button

**Send test** sends a test message to every allowed ID. It shows that the token and the Chat IDs are correct. It does **not** show that the bot is receiving messages. For that, look at the status line, which has to read **Getting messages**.

## Problems and fixes

**After pasting the token you see "Invalid token (Zalo refused it)".** Make sure it is not the Telegram token by mistake. The two channels use entirely different tokens.

**You write to the bot and nothing happens.** Look at the status line below the Zalo card. If it says the bot is receiving messages and still nothing comes back, look at the **People waiting for your OK** block. Most likely you have not pressed Approve for yourself yet.

**The bot keeps asking you to pair.** That is exactly how "not allowed yet" looks. Press Approve on the dashboard and write again.

**The bot mentions a rate limit.** Zalo has not published its limits. When it gets a 429, Naota waits a minute, tries again, and shows the error on the status line.

**The bot shows green but nobody gets an answer.** Search the server log for `[zalo getUpdates] unfamiliar response shape`. Zalo has not documented what `getUpdates` returns, so Naota accepts several formats and reports any it does not recognise. Send that line to the developer and it can be fixed fast.

## See also

- [The Telegram channel](11-telegram.md) - the other owner channel, richer in features but less common in Vietnam.
- [Chatbot](25-chatbots.md) - the bot that CUSTOMERS write to, which can also run on Zalo.
- [Zalo Agent MCP](12-zalo-agent-mcp.md) - Naota signed in to a personal Zalo account so it can act for you.
- [Recurring jobs and reminders](08-recurring-jobs.md) - where the background reports sent to this channel come from.
