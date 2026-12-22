# 36 - WeChat (Official Account)

*[Tiếng Việt](../36-wechat.md) · **English***

A dedicated bot can reply to people who message your **WeChat Official Account**, the business account that followers subscribe to. It works like a bot on Zalo OA, Messenger or Telegram: the same Agent, the same brain, the same duty hours, every chat in the Inbox, and you can take over whenever a person is needed.

## Why the Official Account, out of all the ways into WeChat

| Way in | Who can message the bot | Requirements | In Naota |
|---|---|---|---|
| **Official Account** (this guide) | Any WeChat user who follows the account | A verified account and a public domain | Yes, as the **WeChat** channel |
| **WeChat ClawBot** (Tencent's iLink Bot API, 2026) | Only the person who scanned the QR code | A personal WeChat | Not yet. It is built as a personal assistant, not a channel for customers |
| **WeCom customer service** | WeChat users who open the company's link | A verified WeCom company | Not yet |
| A personal account driven by unofficial tools | Anyone | Software that gets around the protocol | No. It breaks WeChat's terms and gets accounts banned |

A chatbot exists so that CUSTOMERS can write to it, and only the Official Account allows that. Naota talks to WeChat's official API (`api.weixin.qq.com`).

| | WeChat Official Account |
|---|---|
| Who opens the connection | WeChat, by calling a webhook on Naota, so **a public address is required** on port 443 (https) or 80 |
| Group chats | Not supported, only one-to-one chats with the account |
| Files | Takes in text, pictures, voice, locations and links. Sends text and JPG/PNG/GIF pictures up to 10MB. Documents cannot be sent |
| Voice notes | Turned into text, by WeChat's own recognition when it is there, otherwise by a Groq key from the Models page |
| Replies | Sent as "customer service messages", and only within 48 hours of the follower's last message |
| Formatting | Plain text, at most 2048 bytes per message. Naota removes Markdown and splits long answers |
| Customer names | WeChat no longer lets an account read them, so each customer appears as an OpenID |

## Step 1. What you need

- **A verified Official Account.** Only verified accounts may send customer service messages through the API. A company outside China can register a Service Account and pay the yearly verification fee. On an unverified personal account the bot gets messages but cannot reply (error 48001).
- **To test before paying:** the free **sandbox test account** at [mp.weixin.qq.com/debug/cgi-bin/sandbox?t=sandbox/login](https://mp.weixin.qq.com/debug/cgi-bin/sandbox?t=sandbox/login). Scan it with WeChat and you get an AppID, an AppSecret and all API permissions straight away, for up to 100 followers.
- **Naota reachable over the Internet** on a domain (see [guide 15](15-branding-and-domains.md)), running on a machine whose **outgoing IP never changes**. WeChat only gives access tokens to IPs on the account's whitelist.

## Step 2. Take the address and the Token from Naota

1. Open Naota **on its domain**. Go to **Chatbots**, open the **Bot list** tab, press **Add another channel** and select **WeChat**.
2. The form shows two lines. One is **The address for the webhook (Callback URL)** (for example `https://<domain>/wechat/webhook`). The other is the **Verification code (Verify token)**, which goes into WeChat's **Token** field. Naota creates this token once per machine and uses it to check the signature of every message.

## Step 3. Set up WeChat

On [mp.weixin.qq.com](https://mp.weixin.qq.com), open **Settings and Development**, then **Basic Configuration** (设置与开发, 基本配置). If it is not there, WeChat may have moved it to its developer site; the fields keep the same names.

1. Copy the **AppID**. Create the **AppSecret** and copy it too; WeChat shows it one time only.
2. Under **IP whitelist** (IP白名单), add the outgoing IP of the machine that runs Naota. If you do not know it, carry on: when you press Test it later, Naota tells you exactly which IP to add.
3. Under **Server Configuration** (服务器配置), press edit and fill in:
   - **URL**: the webhook address from Naota.
   - **Token**: the Verify token from Naota.
   - **EncodingAESKey**: press the button to generate a random one, then copy it.
   - **Message encryption**: pick **Safe mode** (安全模式).
4. Press **Submit**. WeChat calls Naota immediately and reports success if the Token matches. Then press **Enable** (启用).

The sandbox test account has no EncodingAESKey field. Fill in only the URL and the Token; it then works in Plaintext mode.

## Step 4. Add the WeChat account to Naota

1. In the Token field of **Add another channel**, **WeChat**, paste the values below with spaces between them. Order does not matter, because Naota recognises each one by its shape:

   ```
   <AppID> <AppSecret> <EncodingAESKey>
   ```

   In Plaintext mode, leave the EncodingAESKey out.
2. Press **Test it**. Naota requests one access token. If that works, the AppID and AppSecret are right and the IP is on the whitelist.
3. Press **Save**. Then go to **Chatbots**, **Bot list** to create a bot or attach an existing bot to this channel. When the bot is on, it starts replying.

## Step 5. Why Safe mode matters

In Plaintext mode, WeChat's signature covers the Token, a timestamp and a random number, but **not the message**. Anyone who captures one valid call address could put a fake message on it. Safe mode encrypts the message with AES and signs the encrypted text, which makes forging impossible.

Naota adds two rules of its own. A request with a timestamp older than 15 minutes is rejected. An account that has been given an EncodingAESKey **accepts only encrypted messages** from then on.

**More than one account in Plaintext mode:** an unencrypted message identifies the account only by its Original ID (`gh_...`), so Naota cannot tell which account it belongs to. Put the Original ID at the end of each account's credentials (`<AppID> <AppSecret> gh_...`), or switch to Safe mode. With a single account you do not need either.

## Step 6. WeChat limits to keep in mind

- **Five seconds:** WeChat expects an answer within 5 seconds, and an Agent turn normally takes longer. Naota therefore confirms receipt at once and sends the real answer afterwards through the customer service message API. To the follower it looks like a normal reply.
- **48 hours:** once 48 hours have gone by since the follower's last message, nothing more can be sent. The window opens again when they write.
- **Only so many replies per incoming message.** Naota fits each answer into as few messages as it can, but a very long answer split into many pieces can still reach the limit.
- **Menu buttons:** when someone taps a custom-menu button of the "click" type, the bot receives it like a typed message containing the button's key, for example `[The user tapped the WeChat menu button: NY_PRICE]`. Give keys names the bot can understand, or explain in the bot's instructions what each key stands for. Other events (a new follower, a menu button that opens a link, a QR scan) do not start a turn. A customer service message cannot contain a location pin, so an "address" button is answered with text and a map link.

## Step 7. If the bot does not answer

- **Error 40164, IP not on the whitelist:** the error message names the IP. Add it to the IP whitelist from step 3. If the machine's IP changes you will have to add it again, so prefer a VPS with a fixed IP.
- **Error 48001, API not authorised:** the account is not verified. Get it verified, or test with the sandbox account.
- **Error 40125 or 40001:** the AppSecret is wrong or has been reset. Edit the channel and paste the new AppSecret.
- **Error 45015:** the follower has been silent for more than 48 hours.
- **Error 45047:** you have used every reply WeChat allows after the follower's message. Wait until they write again.
- **WeChat reports "Token verification failed" when you press Submit:** the URL has to be exactly the address Naota shows, the Token exactly the Verify token, and Naota must be reachable from the Internet.
- **The bot card says "WeChat is sending unencrypted messages":** you gave Naota an EncodingAESKey, but WeChat is still in Plaintext mode. Move WeChat to Safe mode, or delete the EncodingAESKey in Naota.
- **Followers see "this account's service is unavailable":** Naota did not reply to WeChat in time. Make sure the Naota server is up and the domain still points at it.
