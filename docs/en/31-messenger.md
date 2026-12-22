# 31 - Messenger (Facebook Page)

*[Tiếng Việt](../31-messenger.md) · **English***

A dedicated bot can reply to the inbox of a Facebook Page, the same way bots reply on Zalo or Telegram. It uses the same Agent, the same brain and the same active hours. Every chat appears in the inbox, and a person can take over whenever needed.

| | Messenger |
|---|---|
| Who opens the connection | Meta, by calling a webhook on Naota, so **an HTTPS domain is required** |
| Group chats | Not supported, only one-to-one chats with the Page |
| Files | Pictures and documents in and out |
| Voice notes | Turned into text, provided one ear is available: a ChatGPT plan, a Groq/OpenAI/Gemini key or the offline ear |
| Replies | Possible only within 24 hours of the customer's latest message |
| Formatting | Plain text. Messenger cannot display Markdown, so Naota removes the symbols |
| Comments on the Page | Supported: each top-level comment becomes its own conversation in the inbox |

## Fastest route: the Log in with Facebook button

You do not need Graph API Explorer, and you do not copy a Page ID or a token. Doing this for the first time and want each click on Meta's site spelled out? Read [Messenger step by step](31-messenger-step-by-step.md).

1. On [developers.facebook.com/apps](https://developers.facebook.com/apps), make an app with the Messenger use case and add four permissions: `pages_read_engagement`, `pages_read_user_content`, `pages_manage_engagement`, `pages_manage_posts`. This is a one-time step.
2. Open Naota on its HTTPS domain, go to **Connections**, find the **Facebook Messenger** card and press **Link a Page**. The form shows two addresses, each with a **Copy it** button:
   - **Return URL**: goes into **Valid OAuth Redirect URIs** in the app's **Facebook Login** settings. If the app has no Facebook Login product yet, add it first.
   - **Link to the privacy page**: a page that Naota serves itself. Put it in **App settings, Basic**, both as the Privacy Policy URL and as User data deletion.
3. Paste the **App ID** and **App secret**, choose how comments should be handled, and press **Sign in with Facebook**. Facebook opens in a new tab: sign in, tick your Pages and accept the permissions.
4. On the Naota tab your Pages are now listed. Tick the ones to connect and press **Link the Pages you ticked**. Naota obtains a Page token that does not expire, registers the webhook, subscribes each Page to the app, and shows a checklist for each Page.
5. Go to **Chatbots**, **Bot list**, tick the new channel on a bot and turn that bot on. Naota does not accept any messages until a bot is on.
6. Put the app in **Live** mode (section 4), then test with a Facebook account that has no role in the app.

## Posting on the Page

The connection on the Facebook Messenger card also lets Naota publish on the Page: text, photos, albums and video, plus editing and deleting posts. Say "post this to the Page" to publish at once, or "post something every day at 8am" to schedule it. This needs `pages_manage_posts`. Sign in with Facebook asks for it, but the app has to include that permission first (see the [step-by-step guide](31-messenger-step-by-step.md)). A Page connected before 1.1.0 needs one more round of Sign in with Facebook. The checklist row **Can post to the Page** tells you whether the permission is present. The store no longer offers the Facebook Pages card; machines that already installed it can keep using it.

## Reading post insights (optional)

To let Naota read reach, saves and clicks for posts and for the Page, tick **Read post insights (reach, saves)** on the form before pressing Sign in with Facebook. That asks for the `read_insights` permission. The Meta app must include that permission beforehand. If it does not, Facebook answers `Invalid Scopes: read_insights` and rejects the entire login, which is why the box starts unticked.

How to add it: on developers.facebook.com open your app, go to **Use cases**, choose **Manage everything on your Page**, press **Customize**, find `read_insights` and press **Add**. Then tick the box and log in with Facebook.

For a Page that is already connected, press **Renew token**, tick the box and log in again. The checklist row **Reads post insights** shows whether the Page token has the permission.

## Comments on the Page

They are shown the way Pancake shows them: **each top-level comment on a post is a separate conversation** in the inbox, and the replies under it are part of that conversation. The conversation title quotes the beginning of the post. Whatever you write in the inbox appears **publicly, right below that top-level comment** on Facebook. You can attach a picture but no other kind of file, since a comment accepts pictures only.

Each Page uses one of three modes, chosen on the connect form or in the list of connected Pages:

- **Send to the inbox for you to answer** (the default): comments arrive in the inbox and the bot leaves them alone. You can still ask the bot to draft a reply, as in any conversation.
- **The bot answers in public**: the bot answers like it would a message, but it is told everyone can read the reply. It keeps answers short, never shares anything private, and invites the person to message the Page when that makes sense.
- **Off, comments are skipped**: comments are not picked up.

Comments need two extra permissions, `pages_read_user_content` and `pages_manage_engagement`, and Sign in with Facebook requests both. The checklist row **Receives Page comments** turns yellow when a permission is missing or when the Page is not sending comments to Naota yet. Sign in with Facebook again and press **Repair**. Messenger messages keep working even without the comment permissions.

## Pasting a token instead

The token is where people usually trip: a user token pasted where a Page token should go (error 100, error 210), a short-lived token that dies within the hour, or a webhook saved without the `messages` field so the bot never hears anything. This card takes care of those steps.

1. On Meta, make an app with the Messenger use case and connect the Page (steps 1.1 to 1.3 below; you do not need to press Generate yet).
2. Open [Graph API Explorer](https://developers.facebook.com/tools/explorer), select the right app, add `pages_show_list`, `pages_messaging`, `pages_manage_metadata`, `pages_read_engagement`, press **Generate Access Token** and tick the right Page. Copy the `EAA...` string.
3. Open Naota on its HTTPS domain, go to **Connections**, the **Facebook Messenger** card, press **Link a Page** and then **Skip login, paste a token**. Fill in the App ID, App secret, Page ID number and the access token, and press **Connect and test it**.
4. Naota turns that into a Page token that does not expire, registers the app webhook with `messages`, `messaging_postbacks` and `message_echoes` (the last one lets the bot see files your staff send from the Page inbox), subscribes the Page to the app, saves the channel, and shows a checklist with a fix next to every red row.
5. Go to **Chatbots**, **Bot list** and make a bot for the new channel (section 3).

Every brain sees every connected Page on this card. Each connected Page has **Test**, **Auto fix** (registers the webhook and re-subscribes the Page) and **Renew token** buttons. When a bot goes quiet, any brain can call the `messenger_check` and `messenger_repair` tools. Business verification and App Review for `pages_messaging` (section 4) still have to be done on Meta's site. To make Naota message a customer from chat, the brain looks up the chat with `inbox_find` and sends with `inbox_reply`, through that chat's own Page or Instagram account. `inbox_reply` can also send pictures and files that are already in the brain ("send Lan the price list in attachments"). Messenger only accepts a message within 24 hours of the customer's last one.

The manual steps that follow still work.

## 1. Make a Meta app (one time)

1. Go to [developers.facebook.com/apps](https://developers.facebook.com/apps) and press **Create app**. Choose the use case for messaging customers on Messenger and link it to your Business portfolio.
2. In the app, open **Messenger → Messenger API settings**.
3. Under **Generate access tokens**, press **Connect** (or **Add Page**), choose your Page, then press **Generate** to get the **Page access token**. Copy it.
4. Open **App settings → Basic** and press **Show** beside **App secret**. Copy it.
5. Find the **Page ID**. It is shown beside the Page name in step 3, or on the Page itself under About → Page transparency.

## 2. Add the Messenger account to Naota

> If you connected the Page on the Facebook Messenger card of the Connections page, **skip this section**. The Page is already in the channel list, so go on to section 3. That card also shows the webhook address and verify token in case you need to paste them yourself.

1. Open Naota **on its HTTPS domain** (not localhost and not an IP address). Go to the **Chatbots** page, the **Bot list** tab, press **Add another channel** and choose **Messenger**.
2. The form shows a **Webhook link** and a **Verify token**. In the Meta app, under Messenger's **Configure webhooks**, paste them as the Callback URL and the Verify token and press **Verify and save**. Tick the **messages**, **messaging_postbacks** and **message_echoes** fields.
3. Back in Naota, paste three values into the token field with spaces between them: `Page ID`, `Page access token`, `App secret`. Press **Test it** (Naota asks Meta for the Page's name), then **Save**.

## 3. Give it a bot

- **Use the bot you already have on Zalo:** open it on the Chatbots page, press **Change**, tick the new Messenger account and **Save**. The bot then answers on both Zalo and Messenger with the same Agent and active hours.
- **Or make a new bot** just for Messenger.

Turn the bot on. Naota subscribes the Page to the app's webhook on its own, with no extra step from you, and any problem is written out on the bot card. If the token is not allowed to subscribe, the bot keeps running and the card reminds you to subscribe the Page by hand once: in the Meta app, Messenger, Webhooks, **Add Subscriptions** for the Page.

## 4. Test it, then open it to everyone

- As long as the app is in development mode, **only people who have a role in the app** (admin, developer, tester) get answers. Test with your own Facebook account by sending the Page a message.
- To answer **everyone**, put the app in **Live** mode. Meta wants a privacy policy link; use the **Link to the privacy page** shown on Naota's connect form.
- According to Meta's documentation, an app that only messages **your own Page** does not need App Review. Even so, some people find the bot blocked when answering strangers after going Live, so test with **a Facebook account that has no role in the app**. If Meta still blocks it, apply for **App Review** of **pages_messaging** (business verification is usually part of it). A template is in the [step-by-step guide, 5.3](31-messenger-step-by-step.md).
- **How to tell the app is missing Advanced Access:** the inbox shows only "Staff" messages (the Page's automatic replies and greetings, and replies typed by staff), customer names appear as long numbers, and messages from people with a role in the app or the Page still come through. In that state, Meta **does not pass ordinary customers' messages to Naota at all**, even when the app is Live (this has been reported). Nothing on Naota's side can fix it: request **Advanced Access** for `pages_messaging`.

## Common errors

| What Naota says | What it means | What to do |
|---|---|---|
| more than 24 hours since this person last wrote | The customer's last message is over a day old | Wait until they write again, or answer from Meta Business Suite |
| the app may not message people outside it yet (200) | The app is still in development mode, or Meta requires App Review | Put the app in Live mode (section 4). If it keeps happening, apply for review of pages_messaging |
| Facebook reports a blocked URL when signing in | The Redirect address has not been added to the app | Copy the Redirect address from the form into Valid OAuth Redirect URIs under Facebook Login |
| the app may not reply to comments yet | pages_manage_engagement is missing | Sign in with Facebook again and accept all permissions |
| the Page access token expired or is wrong (190) | The token was short-lived or has been revoked | Generate a new one (step 1.3) and paste it into the channel account again |
| Naota could not subscribe the Page to the webhook | The token lacks pages_manage_metadata | If you subscribed the Page by hand the bot still works. Otherwise press Add Subscriptions for the Page under Messenger, Webhooks, or generate the token again while signed in as a Page admin |
| The App secret does not belong to the app this Page access token was made in | The App secret was taken from a different app | Copy the App secret again from App settings, Basic of the app that issued the token. With the wrong secret Naota cannot trust the signature on Meta's messages, so it rejects the secret when you save |
| Meta cannot verify the webhook | The Callback URL is not HTTPS, or the token is wrong | Open Naota on its HTTPS domain and copy the address from the form once more |
