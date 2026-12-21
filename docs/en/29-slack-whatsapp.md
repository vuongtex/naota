# 29 - Slack and WhatsApp

*[Tiếng Việt](../29-slack-whatsapp.md) · **English***

Slack and WhatsApp plug into Naota the same two ways Telegram and Zalo do:

- **As a control channel.** You talk to Naota itself, with your brain, your tools and your background work behind it. This is set up on the **Admin channels** page.
- **As a customer bot.** A dedicated agent talks to your customers or your team. Every chat shows up in the shared inbox, and a person can take over at any time. This is set up on the **Chatbot** page.

How the two compare:

| | Slack | WhatsApp |
|---|---|---|
| Who opens the connection | Naota, through Socket Mode, so **no domain is required** | Meta, which calls a webhook on Naota, so **an HTTPS domain is required** |
| Group chats | Channels: Naota replies in the thread when someone mentions it | Not supported, one-to-one chats only |
| Files | Pictures and documents in and out | Pictures and documents in and out |
| Voice notes | Turned into text, provided one ear is available: a ChatGPT plan, a Groq/OpenAI/Gemini key or the offline ear | Turned into text, same condition |
| Starting a conversation | Allowed at any time | Only within 24 hours after the person last wrote |

---

## Slack

### Step 1. Make a Slack app (one time, roughly 3 minutes)

1. Go to [api.slack.com/apps](https://api.slack.com/apps). Press **Create New App**, pick **From an app manifest** and select your workspace.
2. Paste the manifest below (it is YAML) and press **Create**:

```yaml
display_information:
  name: Naota
features:
  bot_user:
    display_name: Naota
    always_online: true
  app_home:
    messages_tab_enabled: true
    messages_tab_read_only_enabled: false
oauth_config:
  scopes:
    bot:
      - app_mentions:read
      - chat:write
      - im:history
      - im:read
      - im:write
      - channels:history
      - channels:read
      - groups:history
      - groups:read
      - mpim:history
      - mpim:read
      - files:read
      - files:write
      - users:read
settings:
  event_subscriptions:
    bot_events:
      - app_mention
      - message.im
      - message.channels
      - message.groups
      - message.mpim
      - member_joined_channel
      - channel_left
      - group_left
  socket_mode_enabled: true
  org_deploy_enabled: false
  token_rotation_enabled: false
```

**Your app was built from an earlier copy of this page?** Nothing breaks. If you also want channel names in the inbox, notices when people join or leave, and group DMs, open **App Manifest** in the app settings, paste the manifest above over the old one and save. Then go to **Install App → Reinstall to Workspace**. Your tokens do not change.

3. Under **Basic Information → App-Level Tokens → Generate Token and Scopes**, add the `connections:write` scope and generate. Copy the token, which begins with `xapp-`.
4. Under **Install App → Install to Workspace**, install it and copy the **Bot User OAuth Token**, which begins with `xoxb-`.

### Step 2a. Use it as your control channel

1. On the **Admin channels** page, open the **Slack** tab. Paste the bot token and the app token, then press **Save and turn on**.
2. In Slack, find the app under **Apps** and send it anything. A request shows up on the Naota card with a 4-digit code. Make sure the code matches and press **Allow**. Nobody is on the list at the start, by design: no one gets to your brain until you let them in.
3. After that, either message the bot directly, or invite it to a channel (`/invite @Naota`) and mention `@Naota` there. It answers inside the thread.

Slack reserves `/` for its own commands, so Naota's bot commands begin with `!` there: `!stop`, `!new`.

### Step 2b. Use it as a customer bot

1. Make a **second** Slack app (do step 1 again under another name). That way a customer can never land in your control channel.
2. On the **Chatbot** page, go to **Accounts** and add an account with channel **Slack**. Paste both tokens on one line **with a space between them**: `xoxb-... xapp-...`.
3. Still on that page, create the bot and link it to the account.

---

## WhatsApp

Naota reaches WhatsApp only through Meta's official **WhatsApp Business Cloud API**. It will never sign in to a personal WhatsApp account: that goes against WhatsApp's terms and is a quick way to get a number banned.

### What you need first

- Naota has to be reachable at **an HTTPS address on a domain**, for example a VPS with its own domain (see [DEPLOY.en.md](../../DEPLOY.en.md)). Meta rejects `http://` addresses and bare IP addresses.
- If Naota has no login password, it only accepts domains it knows: your custom domain ([15 - Branding and domains](15-branding-and-domains.md)) or one listed in `NAOTA_ALLOWED_HOSTS`. Any other domain gets a 403 back, and Meta sees that.
- Meta can bill for some conversations. Look at their pricing page for the current rates.

### Step 1. Make a Meta app (one time)

1. On [developers.facebook.com](https://developers.facebook.com), go to **My Apps → Create App**, choose the **Business** type and add the **WhatsApp** product.
2. Under **WhatsApp → API Setup**, write down the **Phone number ID**. It is an ID, not the phone number itself. Meta's free test number can only send to 5 numbers that you verify on that page; for real use, add a real number.
3. Get an access token that does not expire. In Business Settings, open **Users → System users**, add a system user, give it your app with full control, then press **Generate token** with the `whatsapp_business_messaging` and `whatsapp_business_management` permissions. The token shown on the API Setup page only lasts 24 hours, so do not use that one.
4. Under **App settings → Basic**, reveal the **App secret** and copy it. Naota uses it to prove that each webhook call truly comes from Meta.

### Step 2a. Use it as your control channel

1. On the **Admin channels** page, open the **WhatsApp** tab. Enter the Phone number ID, the Access token and the App secret, then press **Save and turn on**.
2. The card now shows a **Callback URL** and a **Verify token**. In Meta, open **WhatsApp → Configuration → Webhook → Edit**, paste both values, press **Verify and save**, and subscribe to the **messages** field.
3. From your own WhatsApp, send a message to the business number. Your request appears on the card with a code. Press **Allow**.

### Step 2b. Use it as a customer bot

1. Pick a different number. One number serves one bot.
2. On the **Chatbot** page, go to **Accounts** and add an account with channel **WhatsApp**. Paste the three values on one line **with spaces between them**: `<phone number id> <access token> <app secret>`.
3. For the webhook, reuse the Callback URL and Verify token from the Admin channels page. A single URL handles every number; Naota looks at which number a message was sent to and passes it to the right bot.

### The 24-hour rule

On WhatsApp a business may only send free-form messages for **24 hours** after the person's latest message. Past that point, only templates approved in advance are delivered. What that means for you:

- Replies to incoming messages always go through.
- A background result (a loop, a Kanban task, a reminder) that finishes more than 24 hours after your last message cannot be sent on WhatsApp. You still get it: every result is also placed in the dashboard inbox, under the bell. To open the window again, send the bot any message.

---

## Fixing common problems

| What you see | Why, and what to do |
|---|---|
| Slack card: `invalid_auth` | The bot token is wrong or was revoked. Reinstall the app and copy the fresh `xoxb-` token. |
| Slack card: app token refused | The `xapp-` token lacks `connections:write`, or Socket Mode is switched off. |
| Slack: the bot stays silent in a channel | Invite it with `/invite @Naota`, then mention it. |
| WhatsApp: Meta cannot verify the callback | The address is not HTTPS, the domain is not allowed, or the verify token has a typo. |
| WhatsApp: messages never show up | The **messages** field is not subscribed, or the Phone number ID belongs to some other number. |
| WhatsApp error 190 | The access token has expired. Use a System User token instead of the 24-hour one. |
| WhatsApp error 131047 | The 24-hour window has closed; see the rule above. |
