# Linking a Facebook Page to Naota, one click at a time (messages, comments, posts)

*[Tiếng Việt](../31-messenger-tung-buoc.md) · **English***

Every click is written out here for someone doing this for the first time. Plan on about 20 minutes for the first Page; most of that time is spent preparing the app on Meta's site. Every Page after that takes only a few clicks.

> **One connection, three uses:** the bot answers messages, the bot replies to comments, and Naota publishes on the Page, either when you ask or on a schedule. On the Naota side there is a single place for all of it: the **Facebook Messenger** card on the **Connections** page. After you connect, the Page is already listed as a channel on the Chatbots page, so you do not add it anywhere else.

What you need before starting:

- Naota reachable at an **HTTPS domain** (Preferences, Use from anywhere). Meta will not deliver messages to localhost or to an IP address.
- A Facebook account with **admin** rights on the Page.
- Your own Meta app. If you do not have one, follow Part 0. If you do (for example the app you made for the Facebook Pages card in the store), use it again and skip Part 0. A single app can serve all your Pages.

> **Security:** whoever has the App secret or a token can control the Page. Never give them to anyone, and do not take screenshots while they are on screen.

---

## The plan

**On Meta's site (one time):**

0. Make a Meta app (only if you have none)
1. Turn on Messenger and grant its permissions
2. Configure Facebook Login and Naota's two addresses

**In Naota:**

3. Press Log in with Facebook and choose your Pages
4. Give the new channel a bot

**Opening up to real customers:**

5. Put the app in Live mode and test

If the Sign in with Facebook button does not work for you, the [token path](#if-log-in-with-facebook-does-not-work-paste-a-token) near the end is the fallback.

---

## Part 0. Make a Meta app (only if you have none)

The Meta app is the permission slip that lets Naota speak to Facebook for you. It costs nothing and you make it only once.

1. Go to [developers.facebook.com](https://developers.facebook.com) and sign in with the Facebook account that administers the Page.
2. On your first visit, Meta wants you to register as a developer. Press **Get started**, confirm a phone number or email, and choose any role (say "Business owner").
3. Open **My Apps** and press **Create app**.
4. Choose any **name** for the app (your shop's name plus "Bot", for example), enter a contact email and press **Next**.
5. When asked for a use case, choose **Engage with customers on Messenger from Meta** (it is under Business messaging). If it is not in the list, choose **Other** and then the **Business** type.
6. When asked for a Business portfolio, choose the portfolio that manages the Page. If you have none, choose "I don't want to connect a business portfolio yet". Press **Create app**, and enter your Facebook password again if Meta asks.

The app exists now but has no powers yet. Part 1 gives it its permissions.

**Where to find the Page ID:** on the Page, open **About, Page transparency**. The **Page ID** line holds a number. You only need it for the token path; with Sign in with Facebook, Naota lists your Pages for you.

---

## Part 1. Turn on Messenger and grant its permissions

Open **developers.facebook.com, My Apps, your app, Use cases**.

**1.1. Turn on Messenger**

- Press **Add use case** and filter by "Business messaging".
- Tick **Engage with customers on Messenger from Meta** and press **Save**. This use case comes with messaging (`pages_messaging`), the list of your Pages (`pages_show_list`) and subscribing a Page to the app (`pages_manage_metadata`).

**1.2. Add the permissions for comments and posts**

- On the **Manage everything on your Page** row, press **Customize**.
- Press **Add** next to these 4 permissions:
  - `pages_read_engagement`: reading posts and comments
  - `pages_read_user_content`: reading what people write on the Page
  - `pages_manage_engagement`: replying to comments
  - `pages_manage_posts`: publishing posts, photos and videos, and editing or deleting posts
- If a box warns about "affecting other use cases", press **Add**.

You did it right when every permission says **Ready for testing**. Any permission you missed will show up later, at login, as an "Invalid Scopes" error that names it.

---

## Part 2. Configure Facebook Login and Naota's two addresses

**2.1. Copy the two addresses from Naota**

- Open Naota on its HTTPS domain, go to **Connections**, find the **Facebook Messenger** card and press **Link a Page**.
- The form has two rows, each with a **Copy it** button:
  - **Return URL**, which looks like `https://<your-naota-domain>/messenger/oauth/callback`
  - **Link to the privacy page**, which looks like `https://<your-naota-domain>/messenger/privacy`
- Keep this form open. You will return to it in Part 3.

**2.2. Add the redirect address to Facebook Login**

- In the Meta app, look for **Facebook Login** in the left menu. It may be named **Facebook Login for Business**. If you cannot find it, press **Add product** (or **Add use case**) and choose it.
- Go into its **Settings**.
- Make sure **Client OAuth login** and **Web OAuth login** are **On**. They normally are.
- Paste the **Return URL** into **Valid OAuth Redirect URIs**, exactly as it is.
- Press **Save changes**.

Skip this and Sign in with Facebook will stop with "URL blocked".

**2.3. The app's basic details**

Open **App settings, Basic**:

- Paste Naota's **Link to the privacy page** into both **Privacy Policy URL** and **User data deletion**. Naota hosts that page on your own domain.
- For **Category** and **App icon**, choose whatever suits your shop.
- Press **Save changes**.
- Copy two values from this page for Part 3: the **App ID** and the **App secret** (press **Show**; it is 32 characters long).

---

## Part 3. Press Log in with Facebook and choose your Pages

Go back to the Facebook Messenger form in Naota that you opened in Part 2.1:

1. Enter the **App ID** and **App secret**.
2. Under **Comments on the Page**, choose one option:
   - **Send to the inbox for you to answer** (the default): every top-level comment becomes a conversation in the inbox. You reply yourself or ask the bot for a draft.
   - **The bot answers in public**: the bot answers directly under the comment.
   - **Off, comments are skipped**: comments are not picked up.
3. Press **Sign in with Facebook**. Facebook opens in a new tab:
   - Sign in with the account that administers the Page.
   - Press **Edit settings** (or **Choose Pages**) and tick the Pages you want to connect.
   - Accept **all** the permissions Facebook asks for. Do not turn any off.
   - The tab then says "Signed in with Facebook" and closes by itself.
4. On the Naota tab you now see your Pages, all ticked. Untick any you do not want and press **Link the Pages you ticked**.

For every Page, Naota then handles the rest: a Page token that does not expire, the webhook in the Meta app, the subscriptions for messages and comments, and finally a checklist. Green means finished. Yellow is only a reminder and the bot works anyway. Red comes with its fix written underneath, or you can press **Auto fix** in the list of Pages.

> If your browser blocks the new tab, a link called **Go to the Facebook sign-in page** appears under the button. Click it.

---

## Part 4. Give the new channel a bot

Without a bot that is switched on, Naota does not accept messages and the inbox stays empty.

- Open **Chatbots, Bot list**. Make a new bot, or press **Change** on one you already have (such as the bot running on Zalo).
- Tick the Messenger channel you just connected. It is already in the list, so there is no need for **Add another channel**.
- Press **Save** and turn the bot on.

A single bot can work on several channels at once (several Pages, Zalo as well), with one Agent and one set of active hours. One bot can serve up to **100 Pages**; an Instagram account rides along with its Page and counts together with it. Other channels allow 20 accounts per bot.

**Posting:** there is nothing extra to install. Ask Naota "post this to the Page with these 3 photos" or "every day at 8am post a product introduction", and it uses this same connection. Publishing and editing posts are real public actions, so Naota only does them at Full access. To change how comments are handled later on, go to **Connections**, the Facebook Messenger card, **View details**, and use the Page comments box of each Page.

---

## Part 5. Put the app in Live mode and test

While the app is in development mode, the bot only answers people who have a role in the app (admin, developer, tester). To reach real customers:

**5.1. Switch to Live**

In the Meta app, switch **App mode** from Development to **Live**. Meta needs the details you entered in Part 2.3 and tells you which field is still empty.

**5.2. Test as a stranger**

Get someone to help, or use a Facebook account with **no role in the app**. Send the Page a message and leave a comment on a post. Both must appear in the Naota **inbox**, and the bot must answer if it is switched on.

**5.3. If Meta still blocks it: request Advanced Access**

Meta's documentation says that an app working only with your own Pages does not need a review. If outsiders still get no answer from the bot in the 5.2 test, these permissions need **App Review**:

- messaging: `pages_messaging`;
- comments: `pages_read_engagement`, `pages_read_user_content` and `pages_manage_engagement`;
- subscribing the Page: `pages_manage_metadata`.

Open "App Review", press **Request permissions**, explain how you use them and record the demo video Meta asks for. Until then, the bot may **receive no messages from ordinary customers at all**. Meta only forwards messages from people with a role in the app or the Page, plus what the Page itself sends. Customers can still write to the Page; answer them in Meta Business Suite. If the Page writes to 3 or more people within 24 hours and not one of their messages arrives, Naota puts a warning on the bot card of the Chatbots page. The warning disappears once a message from an ordinary customer comes in.

**Sample answer for `pages_messaging`** (put in your Page name):

> *How will this app use pages_messaging?* This permission is used only on our own Facebook Page, "<Page name>". A customer writes to the Page, and our self-hosted assistant (Naota) receives that message through the Messenger webhook and places it in our team inbox. A reply is sent inside the 24-hour standard messaging window, either automatically, answering questions about our products, prices and opening hours, or by a staff member after reading the conversation. We only write to people who messaged the Page first, and we send no promotional messages outside the 24-hour window.

Demo video (1 to 2 minutes, a screen recording, no voice needed):

1. Using an account with **no role** in the app, open the Page in Messenger and send a question.
2. Switch to Naota and open the **Inbox**. The customer's message is there.
3. The bot answers, or a staff member replies from the Inbox.
4. Go back to the customer's Messenger. The answer has arrived.

Add **Business Verification** if Meta requests it. After approval the permission shows "Advanced Access", and messages from every customer reach Naota without reconnecting anything.

---

## Connecting one more Page

Press **Link another Page** on the Facebook Messenger card again, enter the App ID and App secret, press **Sign in with Facebook** and tick the new Page. Parts 0 to 2 do not have to be repeated. Then tick the new channel on the bot, as in Part 4.

---

## If Log in with Facebook does not work: paste a token

Use this when Part 3 fails and you cannot sort it out. You still need Parts 0, 1 and 2.3. Part 2.2 (Facebook Login) is not needed.

**A. Get a token from Graph API Explorer**

> Do not use the **Generate** button in section 2 of Messenger API settings. The token it gives can send messages but cannot reply to comments.

- Go to [Graph API Explorer](https://developers.facebook.com/tools/explorer).
- Under **Meta App**, choose your app. Under **User or Page**, choose **User Token**.
- Under **Permissions**, add all 7: `pages_show_list`, `pages_messaging`, `pages_manage_metadata`, `pages_read_engagement`, `pages_read_user_content`, `pages_manage_engagement`, `pages_manage_posts`.
- Press **Generate Access Token**, then **Edit settings**, choose **opt in to all current and future Pages**, leave every switch **On**, and press **Save**.
- Copy the `EAA...` text from the **Access Token** box. It is only good for about an hour, but Naota exchanges it for a Page token that does not expire, so you do not have to extend it.

**B. Paste it into Naota**

- On the Facebook Messenger form, enter the **App ID** and **App secret**.
- Press **Skip login, paste a token**, enter the **Page ID number** (Part 0 explains where it is) and paste the **Access token**.
- Press **Connect and test it**. Naota takes care of the rest, just as in Part 3.

Then carry on with Parts 4 and 5.

---

## When the checklist shows the webhook in red: set it up by hand

Normally Naota registers the webhook itself. Only do this if the **App webhook** row or the **Page is subscribed to the app** row is still red after pressing **Auto fix**.

In the Meta app, go to **Use cases, Messenger from Meta, Customize, Messenger API settings**.

- **Configure webhooks (section 1):** paste the **Webhook link** into **Callback URL** and the **Verify token** into **Verify token**. Both are on the Facebook Messenger form with a Copy button each. Press **Verify and save**.
- **Subscribe the Page (section 2):** on the Page's row press **Add subscriptions**, tick exactly these 4 fields: `messages`, `messaging_postbacks`, `message_echoes`, `feed`, and press **Confirm**. `message_echoes` is what lets the bot see what staff send to customers from the Page inbox. Do not tick everything: the extra fields produce events Naota does not use.

Then return to the Messenger card and press **Test** on that Page.

---

## Errors you may run into

| What you see | Why it happens | What to do |
|---|---|---|
| Facebook shows "URL blocked" during login | The redirect address is not in Facebook Login | Do Part 2.2, copying the address exactly |
| Facebook shows "Invalid Scopes" with a permission name | That permission was never added to the app | Do Part 1, add every permission, and log in again |
| Naota says "The App ID or App secret is wrong" | A typo, or a secret from a different app | Copy both again from App settings, Basic |
| Naota says the account manages no Page | No Page was ticked during login | Sign in with Facebook again, press Edit settings and tick the right Pages |
| Connected, yet the bot ignores customers | There is no bot on the channel, or the app is still in development mode | Do Parts 4 and 5 |
| Naota says it is not allowed to post yet | The Page was connected before 1.1.0, or `pages_manage_posts` was never added | Add it in Part 1.2, then press Sign in with Facebook again on the Messenger card |
| Messages work, comments never arrive | The comment permissions are missing, or Page comments is set to Off | Add the permissions in Part 1.2 and log in again, then change Page comments |
| Comments show up in the inbox but the bot does not answer them | Comments on the Page is set to "Send to the inbox for you to answer" | Choose "The bot answers in public" if you want the bot to answer |
| The checklist shows the webhook in red | Naota could not register the webhook | Press Repair. If it stays red, set it up by hand as described in the section above |
