# 29 - Slack and WhatsApp

*[Tiếng Việt](../29-slack-whatsapp.md) · **English***

You can hook Slack and WhatsApp up to Naota in two ways. These are the same two ways that Telegram and Zalo work.

- **You talk to Naota.** The chat app becomes a remote control. You reach your own brain, its tools and its background work. Set this up on the **My channels** page.
- **A bot talks to other people.** A separate agent answers your customers or your team. Every chat lands in one shared inbox. A person can step in at any moment. Set this up on the **Chatbots** page.

The two apps side by side:

| | Slack | WhatsApp |
|---|---|---|
| How it connects | Naota calls Slack (Socket Mode). **You do not need a domain.** | Meta calls Naota on a webhook. **You need a domain with HTTPS.** |
| Groups | Yes, in channels. Mention the bot and it answers in the thread. | No. One-to-one chats only. |
| Pictures and files | Both ways | Both ways |
| Voice messages | Turned into text if Naota has an "ear": a ChatGPT plan, a Groq, OpenAI or Gemini key, or the offline ear | Same as Slack |
| Writing first | Any time | Only within 24 hours of the person's last message |

---

## Slack

### Step 1. Create the Slack app

You do this once. It takes about 3 minutes.

1. Open [api.slack.com/apps](https://api.slack.com/apps). Click **Create New App**, then **From an app manifest**, then pick your workspace.
2. In the manifest box, switch to the **JSON** tab. Paste the text below and click **Create**.

```json
{
  "display_information": { "name": "Naota" },
  "features": {
    "bot_user": { "display_name": "Naota", "always_online": true },
    "app_home": {
      "messages_tab_enabled": true,
      "messages_tab_read_only_enabled": false
    }
  },
  "oauth_config": {
    "scopes": {
      "bot": [
        "app_mentions:read", "chat:write", "users:read",
        "im:history", "im:read", "im:write",
        "mpim:history", "mpim:read",
        "channels:history", "channels:read",
        "groups:history", "groups:read",
        "files:read", "files:write"
      ]
    }
  },
  "settings": {
    "socket_mode_enabled": true,
    "token_rotation_enabled": false,
    "org_deploy_enabled": false,
    "event_subscriptions": {
      "bot_events": [
        "app_mention", "message.im", "message.mpim",
        "message.channels", "message.groups",
        "member_joined_channel", "channel_left", "group_left"
      ]
    }
  }
}
```

**Did you make your app from an older version of this page?** It still works. The new manifest adds three things: channel names in the inbox, a note when the bot joins or leaves a channel, and group DMs. To get them, open **App Manifest** in your app's settings. Replace the old text with the manifest above and save. Then click **Install App → Reinstall to Workspace**. Your tokens stay the same.

3. Go to **Basic Information → App-Level Tokens → Generate Token and Scopes**. Add the scope `connections:write` and generate the token. Copy it. It starts with `xapp-`.
4. Go to **Install App → Install to Workspace**. Copy the **Bot User OAuth Token**. It starts with `xoxb-`.

### Step 2a. Slack as your remote control

1. Open the **My channels** page and pick the **Slack** tab. Paste the bot token and the app token. Click **Save and switch on**.
2. In Slack, find your app under **Apps** and send it any message. Your name now shows on the Naota card with a 4-digit code. Check that the code is the same, then click **Allow**.
3. The list of allowed people starts empty on purpose. Nobody can reach your brain until you let them in.
4. From now on, message the bot directly. Or invite it to a channel with `/invite @Naota` and write `@Naota` there. It answers in the thread.

Slack keeps `/` for its own commands. So in Slack, Naota's commands start with `!` instead, for example `!stop` and `!new`.

### Step 2b. Slack as a customer bot

1. Create a **second** Slack app: repeat Step 1 with a different name. This keeps customers far away from your remote control.
2. Open the **Chatbots** page and go to the **Your channels** tab. Click **Link another channel** and choose **Slack**.
3. Paste both tokens in the token box, on one line, **with one space between them**: `xoxb-... xapp-...`. Click **Test it**, then **Save**.
4. Now make the bot itself and tick this Slack channel under **Which channels the bot answers on**.

---

## WhatsApp

Naota only uses Meta's official **WhatsApp Business Cloud API**. It never logs in to a personal WhatsApp account. That breaks WhatsApp's rules, and the number can be banned fast.

### Before you start

- Naota must be online at **an HTTPS address with a domain name**. A VPS with its own domain works (see [DEPLOY.en.md](../../DEPLOY.en.md)). Meta does not accept `http://` or a bare IP address.
- If Naota has no login password, it only answers on domains it trusts. That is your own domain ([15 - Branding and domains](15-branding-and-domains.md)) or a domain listed in `NAOTA_ALLOWED_HOSTS`. Other domains get an error 403, and Meta sees that error.
- Meta may charge for some conversations. Check Meta's pricing page for today's prices.

### Step 1. Create the Meta app

You do this once.

1. On [developers.facebook.com](https://developers.facebook.com), go to **My Apps → Create App**. Choose the **Business** type. Add the **WhatsApp** product.
2. Open **WhatsApp → API Setup** and note the **Phone number ID**. This is an ID number, not the phone number. Meta's free test number can only message 5 numbers that you confirm on that same page. For real customers, add a real number.
3. Make a token that never expires. In Business Settings, open **Users → System users**. Add a system user and give it full control of your app. Click **Generate token** and tick `whatsapp_business_messaging` and `whatsapp_business_management`. Do not use the token on the API Setup page: it dies after 24 hours.
4. Open **App settings → Basic**, show the **App secret** and copy it. Naota uses it to check that each webhook call really comes from Meta.

### Step 2a. WhatsApp as your remote control

1. Open the **My channels** page and pick the **WhatsApp** tab. Fill in the Phone number ID, the Access token and the App secret. Click **Save and switch on**.
2. The card now shows a **Callback URL** and a **Verify token**. In Meta, open **WhatsApp → Configuration → Webhook → Edit**. Paste both, click **Verify and save**, then subscribe to the **messages** field.
3. Send a message from your own WhatsApp to the business number. You show up on the card with a code. Click **Allow**.

### Step 2b. WhatsApp as a customer bot

1. Use a different number. Each number serves one bot.
2. Open the **Chatbots** page and go to the **Your channels** tab. Click **Link another channel** and choose **WhatsApp**.
3. Paste the three values on one line, **with spaces between them**: `<phone number id> <access token> <app secret>`. Click **Test it**, then **Save**.
4. For the webhook, use the same Callback URL and Verify token as on the My channels page. One address serves every number. Naota sees which number got the message and hands it to the right bot.

### The 24-hour rule

WhatsApp lets a business write freely for **24 hours** after the person's last message. After that, only templates that Meta approved beforehand get through. In practice:

- A reply to a message that just came in always goes out.
- Background results (a loop, a Kanban task, a reminder) can arrive after the 24 hours are up. Then WhatsApp will not take them. Nothing is lost: every result also goes to the dashboard inbox, under the bell. Send the bot any message to open the window again.

---

## When something goes wrong

| What you see | Cause and fix |
|---|---|
| Slack card says `invalid_auth` | The bot token is wrong or was cancelled. Reinstall the app and copy the new `xoxb-` token. |
| Slack card rejects the app token | The `xapp-` token is missing `connections:write`, or Socket Mode is off. |
| The bot says nothing in a Slack channel | Invite it with `/invite @Naota`, then mention it. |
| Meta cannot verify the callback | The address is not HTTPS, the domain is not trusted, or the verify token has a typo. |
| WhatsApp messages never arrive | The **messages** field is not subscribed, or the Phone number ID is for a different number. |
| WhatsApp error 190 | The access token ran out. Use a System User token, not the 24-hour one. |
| WhatsApp error 131047 | The 24-hour window is closed. See the rule above. |
