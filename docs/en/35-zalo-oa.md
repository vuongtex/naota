# 35 - Zalo OA (Official Account)

*[Tiếng Việt](../35-zalo-oa.md) · **English***

A dedicated bot can reply to the inbox of your **Zalo Official Account**, the business page that customers follow. It behaves like a bot on Zalo Bot, Messenger or Telegram: the same Agent, the same brain, the same working hours, every chat listed in the Inbox, and a person can step in whenever needed.

Naota now has three Zalo channels, and they are not the same thing:

- **Zalo Bot** (guide 26): a bot created in "Zalo Bot Manager". Its name has to begin with Bot. It needs no domain.
- **Personal Zalo** (guide 12): your own Zalo account, signed in by scanning a QR code.
- **Zalo OA** (this guide): your business Official Account, reached through Zalo's official OA Open API v3.

| | Zalo OA |
|---|---|
| Who opens the connection | Zalo, by calling a webhook on Naota, so **an HTTPS domain is required** |
| Group chats | Not supported, only one-to-one chats with the OA |
| Files | Takes in pictures, files and voice. Sends JPG/PNG/GIF pictures up to 1MB and PDF, DOC, DOCX up to 5MB |
| Voice notes | Turned into text, provided one ear is available: a ChatGPT plan, a Groq/OpenAI/Gemini key or the offline ear |
| Replies | Sent as "consultation messages", and only inside the time Zalo allows after the customer last wrote |
| Formatting | Plain text. Zalo cannot display Markdown, so Naota removes the symbols |

## Step 1. Create an app on Zalo for Developers (one time)

1. Go to [developers.zalo.me](https://developers.zalo.me), sign in with the account that administers the OA, and choose **Create app**.
2. Inside the app, under **Official Account**, connect your OA to it.
3. On the app information page, copy the **App ID** and the **App secret key**.

## Step 2. Verify the domain and set up the webhook

Zalo only sends events to an HTTPS address on a verified domain, and its servers have to reach that address over the Internet. In Tailscale mode, Naota's `.ts.net` address is open only to devices in your tailnet, so Zalo can never call it (the Naota form warns you about that). Use a domain of your own (Settings, Domain) or a Cloudflare Tunnel.

1. Open Naota **at its HTTPS domain**. Go to **Chatbots**, then **Bot list**, press **Add another channel** and pick **Zalo OA**. The form shows **The address for the webhook (Callback URL)** and a box called **Code from Zalo to verify your domain**.
2. On Zalo, under **Domain verification**, type Naota's domain and choose the **HTML file** method. Zalo gives you a file name such as `zalo_verifier<code>.html`.
3. Paste that file name (or the meta tag Zalo displays) into the box in Naota and press **Save this code**. Naota starts serving exactly that file. Return to Zalo and press **Verify**.
4. Open the **Webhook** section of the app. Paste **The address for the webhook (Callback URL)** from Naota (it looks like `https://<domain>/zalo-oa/webhook`) and switch on the events **user_send_text**, **user_send_image**, **user_send_file**, **user_send_audio**, **user_send_sticker** and **user_send_location**. Also switch on **oa_send_text**, **oa_send_image** and **oa_send_file**, so the bot can see what your staff send to customers from the OA app (explained further down).
5. Press **Check** (Kiểm tra) and then **Update**. At this point Naota does not have the OA secret key and cannot check signatures. It still answers Zalo's test call with 200, while throwing away any unsigned event so no bot ever receives it. That is enough for Zalo to save the webhook.
6. After saving, the Webhook section reveals the **OA secret key**. Copy it; you need it in step 4. Naota checks every event's signature with this key and throws away anything that was not signed with it.

## Step 3. Register the Callback URL for OAuth v4 (one time)

Zalo now authorises OAs with **OAuth v4**, an authorization code flow with PKCE. Naota carries out that flow itself, so copying a refresh token by hand is no longer needed.

1. In **Add another channel**, **Zalo OA**, Naota displays a **Callback URL** such as `https://<domain>/zalo-oa/oauth/callback`.
2. On developers.zalo.me, in your app, under **Official Account**, paste that address into **Callback URL** and save. It must use the same domain you verified in step 2.

## Step 4. Add the Zalo OA account to Naota

### Quickest: Grant access with Zalo (OAuth v4)

1. In the Token field of **Add another channel**, **Zalo OA**, paste three values with spaces between them:

   ```
   <App ID> <App secret key> <OA secret key>
   ```

   If you are unsure which short key is which, label them: `app_secret=...` and `oa_secret=...`.
2. Press **Allow access through Zalo**. A Zalo tab opens. Choose the right OA and press **Allow**; the tab then closes on its own.
3. Naota trades the grant code for an access token and a refresh token, reads the OA's name and saves the channel by itself. You do not have to press Check or Save.
4. Go to **Chatbots**, **Bot list** and either create a bot or assign an existing one to this channel. As soon as the bot is on, it replies to customers who write to the OA.

An access token lasts about 25 hours and a refresh token about 3 months, and each can be used **only once**. Naota renews them by itself and writes every new pair at once into the encrypted account store. A bot that keeps running therefore never needs to be granted again.

**Granting again:** if the refresh token has died (Naota was off for more than 3 months, or you revoked the app), open **Edit** on the Zalo OA channel and press **Allow access through Zalo again**. Naota reuses the keys it already has, so you can leave the Token field empty. A bot on duty restarts with the new pair.

### Older way: a refresh token from API Explorer

This still works if you have not registered the Callback URL.

1. On developers.zalo.me open **API Explorer** (under Tools). Choose **OA Access Token**, pick your app and OA, request the token, let the app access the OA, and copy the **Refresh token**.
2. In the Token field, paste four values: `<App ID> <App secret key> <OA secret key> <Refresh token>`.
3. Press **Test it** and then **Save** straight after. The check already used up the refresh token you pasted. The new pair is held in Naota for about 30 minutes and written to the account when you save.

## Step 5. If the bot does not answer

- **The bot says the OA secret key is missing:** Naota refuses to start the bot without it, since every event would silently fail the signature check. Edit the channel and paste the keys again.
- **Zalo's page complains about a wrong redirect_uri / callback:** the Callback URL set in the Zalo app must be identical to the one on Naota's form (step 3), and you must have opened Naota on that same domain.
- **"Zalo could not refresh the token":** the refresh token is wrong, was already used, or is more than 3 months old. Open Edit on the channel and press **Allow access through Zalo again**.
- **Error -230, or "the customer has not written for too long":** the OA may only reply for a limited time after the customer's last message. The window opens again when the customer writes.
- **Error -224:** your OA's service package does not allow this action through the API. Look at the package on [oa.zalo.me](https://oa.zalo.me).
- **The bot does not know about a quote a staff member just sent:** turn on the oa_send_text, oa_send_image and oa_send_file events in the app's Webhook section. What staff send from the OA app then shows in the Inbox with the label Staff, and the bot reads the files. PDF, Word and Excel are read directly; photos are read by a connected brain that can see (your main model, the ChatGPT plan or Claude Code). The bot only takes note of these messages and never replies to staff.
- **Zalo shows HTTP 408 while checking the webhook:** Zalo could not reach Naota in time. Usually the address is a `.ts.net` one, which Tailscale opens only inside the tailnet. A test run from the server itself will pass, because the server is inside the tailnet, so that test proves nothing. Instead, use a phone with Wi-Fi and Tailscale switched off and open `https://<address>/zalo-oa/webhook`. If the phone cannot open it, Zalo cannot either.
- **Not a single message comes in:** make sure the webhook points at Naota's HTTPS address and the user_send_* events are on. After several failures in a row Zalo disables a webhook; switch it back on in the app page.

Messages the OA received before you connected it cannot be read. The Inbox begins with the first event delivered through the webhook.
