# Connections and business data

*[Tiếng Việt](../09-mcp-va-so-lieu.md) · **English***

The **Connections** page is where you hook Naota up to the tools you already work with: Pancake POS, Zalo, Webcake Landing, Botcake, Meta/Google/TikTok ads, calendars, CRMs and others. After that, Naota reads REAL figures from them and, when you allow it, takes real actions in them. This page explains how to connect a service from the Store, add several accounts, set permissions, read the call log, and read the figures.

> **Most services come from the Naota Store, not with the app itself.**
>
> The app itself now only includes **Composio**, the **Google set** (Calendar, Gmail, Drive/Docs, Sheets, Tasks, Keep,
> Ads, Search Console, Maps, NotebookLM), **Zalo**, **Botcake**, **Substack**, and the **Your own connection (advanced)** card.
>
> All the other services on this page (Pancake POS, Shopify, Meta Ads, Facebook Pages, TikTok
> Ads, Slack, Lark, n8n, Hostinger, Webcake...) work in just the same way, with ONE extra step at the start: open the
> **Naota Store** tab on the Connections page, find the service and press **Install now**. It then shows up under
> **Ready-made connections**, and everything below applies word for word.
>
> The upside is that an update to a service reaches you through the store, without waiting for a new Naota release. If you
> had already connected an account, the Connections page offers a button to reinstall that exact service, and once it is installed
> the old connection carries on with its old sign-in.

## How connections work

Behind the scenes, each connection is an MCP (Model Context Protocol) link between Naota and an outside service, but you do not need to know that. What version 0.9 changed:

- **A connection store inside the app**: choose a service, paste an API key (or scan a QR code for Zalo) and that is it. Naota checks the key and names the account by itself (for example, it takes the shop name straight from Pancake POS). No more typing URLs or headers.
- **One service, several accounts**: 3 Pancake shops are 3 accounts in one Pancake POS card. 2 Zalo numbers are 2 Zalo accounts running side by side. Each account is switched on, given permissions and made default on its own.
- **Shared by every brain**: Claude Code, ChatGPT (Codex), OpenRouter, OpenAI API, Anthropic API and Google Gemini (API) all use this same Connections store through Naota's hub, so you connect once and can change model whenever you like. Gemini has one mismatch: in practice it already calls tools through the hub, but the Connections page still shows a yellow warning that the main model is Google Gemini (API) and does not support tool calling, because that list in the interface has not been updated. You can use it normally.
- **Permissions that are enforced**: each account has a permission level. Naota really BLOCKS actions beyond that level (it does not just ask the model nicely), for example creating an order while the account is on View only.

## Where to find it

1. Open the dashboard (port `7777` unless you changed it).
2. In the left sidebar, open the **Connections** group and click **Connections** (the plug icon, with the subtitle "Where data and tools come from").
3. The page has 3 parts:
   - **◆ Linked** - the accounts you have connected, plus an "Stick to connections set up in Naota (skip what this computer had before)" box.
   - **◆ Ready-made connections** - services on this machine that are ready for an account, with a "Look for an app…" box and filter buttons: **All**, App store, Sales, Messaging, Marketing, Office, Ads, Social, Creative. The six Google services are folded into ONE **Google** card that says "6 apps"; press **Choose an app** on it to see the list.
   - **◆ Sources Claude Code and Codex already link to** - a FOLDED block at the bottom of the page, with the subtitle "view only, click to open". These are sources already signed in through your Claude account (synced from claude.ai) and in the Codex CLI. The list only loads when you open it, and it takes a moment because Naota checks each one. You can only look at it here.

## Step by step

### 1. Connecting Pancake POS (paste an API key)

1. In the **Connection market**, find the **Pancake POS** card and press **Link up**.
2. Follow the box: in Pancake POS go to Shop configuration > Apps & API > create an API key, then paste it.
3. Press **Link up**. Naota checks the key: if it is good you see "✓ Now linked: <shop name>" and the account appears under Linked. A wrong key shows the error straight away.
4. More than one shop? Press **+ Link another account** on the Pancake POS card and paste the next shop's key. Each shop gets its own chip.

Pancake POS starts on **View only**: Naota can see revenue, orders and customers, but cannot create orders or touch money. To let Naota act, see Permissions below.

### 1b. Connecting TTS Dropship (a token copied from the browser)

The dropship.thitruongsi.com marketplace **does not hand out API keys**, so this card signs in with the token from your own browser session. First install **TTS Dropship** from the Naota Store tab, then:

1. Open [dropship.thitruongsi.com](https://dropship.thitruongsi.com) and sign in as usual.
2. Press **F12** (Mac: Cmd + Option + I) > the **Application** tab (Chrome/Edge) or **Storage** (Firefox) > **Local Storage** > the row for the TTS site.
3. Copy the full value of the **@publicToken** key (a very long string that starts with `eyJ`) into the first box. Copy **@refreshToken** into the second.
4. Press **Link up**, then ask Naota to "check the TTS connection" so it runs `tts_health_check`.

Three things to know before you start:

- **The token lasts about 3 days, and Naota renews it by itself** when you filled in the second box (the refresh token), the same way the marketplace's own website does. Without it you copy the token again every 3 days. If the token breaks or you signed out of the marketplace, Naota tells you clearly to paste it again instead of quietly giving wrong figures. Leave the third box, "Token refresh URL", empty: Naota already knows that address.
- **The marketplace does not let you change an order after it is created.** So the order, cancel and rating tools all need **confirming twice**: the first call only shows a preview (customer, items, price, shipping, expected profit), and Naota only places the real order after you confirm. This step is built into the code, not just a reminder.
- **There is no tool for withdrawing money.** The pack can read the table of withdrawal fees and nothing else; to withdraw, use the wallet on the marketplace's own website.

It starts on **View only**: finding products, reading orders, tracking deliveries, checking money coming in. To let Naota place orders for you, raise the account chip to **Can do everything** and read the risk warning that appears.

### 2. Connecting Zalo (scan a QR code)

The machine running Naota needs Node.js 20+ (download it from nodejs.org and install it once).

1. In the store, press **Link up** on the **Zalo Agent MCP** card.
2. Read the risk warning: this is NOT an official tool, and the Zalo account may be limited or locked, so a spare account is a good idea. Press "I know the risk, show me the QR code".
3. On your phone, open Zalo > the QR icon in the top corner > scan the code on the Naota screen.
4. After scanning, the account appears. Add another Zalo number with **+ Link another account**; the accounts run separately and do not get in each other's way.

Zalo starts on Can do everything so that the send-message tool works. You can lower it to Drafts only or
View only on the account chip. The current setup uses the eleven `naota-zalo` tools directly,
with no separate listener, webhook or forwarding to Telegram. See
[the Zalo Agent MCP guide](12-zalo-agent-mcp.md).

### 3b. Connecting Slack / Systeme.io

- **Slack** (Slack's own MCP, signed in from the dashboard): Slack requires the MCP to go through an app of your own, so there are a few one-time steps. Go to api.slack.com/apps and create an app in your workspace; under "OAuth & Permissions", add the Redirect URL `http://localhost:7777/connect/oauth/callback` (on a VPS, add your domain's address as well) and add the "User Token Scopes" (search, channels, users, chat:write, canvases...); then copy the Client ID and Secret into the connection box. If your workspace needs apps to be approved, an admin has to approve it. It starts on View only; sending messages needs Can do everything.
- **Systeme.io** (its own MCP, just paste a key): go to systeme.io > Profile settings > "MCP & API keys" > create an MCP key (90 days at most) and paste it. Naota can manage contacts, tags, newsletters and funnels. It starts on View only.
- **Lark** (its own MCP, runs on your machine, needs Node.js 18+): messages, documents, Base tables, wiki and contacts in Lark. Create a Lark app at open.larksuite.com/app, grant the scopes (im, docx, bitable, contact...), and paste the App ID and App Secret. Naota can only do what those scopes allow. It starts on View only; sending messages and sharing files need Can do everything.

### 3c. Connecting Shopify (looking up a store)

Every Shopify store has a public MCP that follows the UCP standard, which makes this the simplest connection in the store: **no API key, no app to install, and the shop does not have to be yours**.

1. In the **store**, find the **Shopify** card and press **Link up**.
2. Paste the store's address (its own domain or a `...myshopify.com` address both work). It does not matter if you leave out `https://`, add a slash at the end, or paste a whole product link; Naota cuts it down to the right domain.
3. The **UCP agent profile** box is already filled in; leave it alone and press Link up.

Naota can look up products, prices and stock, and fill a cart for you to check out. It starts on **View only** (look-ups only); to let Naota fill a real cart, raise it to **Drafts only**.

Two things to know:

- A cart is **not an order** and costs nothing. Shopify gives back a link that a real person clicks to pay; Naota does not claim to be able to pay, so it cannot pay by itself.
- This is the store's **public side**, not its admin: it cannot show the shop's revenue, orders or customers.

About the UCP agent profile box: Shopify wants each call to include a link to a statement of "what this agent can do", which the store downloads and accepts. Naota adds it to every call and you do nothing. Only change that box if you want to use a statement of your own.

### 3. Connecting Webcake Landing / Botcake

- **Webcake Landing**: get a JWT at webcake.io > Settings > Access tokens > Create API keys, and paste it. Naota can then design and change landing pages from what you say or type. Needs Node.js 18+.
- **Botcake**: in Botcake, go to Configuration > Integrations > Public API > Create API Key; paste the Page ID and the key. Naota can read customers, tags and flows, and (on Can do everything) send flows to customers.

### 4. Connecting the Google set (Sheets, Search Console, Maps, Calendar, Gmail, Workspace, Tasks, Keep)

Except for Search Console and Google Maps (which each have a card), the Google services share one **Google** card in the store (it says "6 apps"). Press **Choose an app** to open the list and choose. After you have made an OAuth client for one service, the others only need **Use this key again**, with no second visit to Google Cloud.

- **Google Sheets**: sends revenue, stock and money-owed reports into spreadsheets. Create a service account in Google Cloud (the connection box explains how), share a Drive folder with the service account's email, and paste the JSON key and the folder ID. There is nothing else to sign in to.
- **Google Search Console**: your website's SEO data (which words people search, how many clicks). Also a service account JSON, with that email added as a user in Search Console.
- **Google Maps** (its own card; Google's official MCP called Maps Grounding Lite, which runs remotely and so also works on a VPS): find shops, stores and competitors in an area with Maps links, work out routes and travel times, check the weather and air quality. It needs ONE API key and no sign-in page: in Google Cloud, choose a project **with billing switched on**, turn on **Maps Grounding Lite API**, create an API key under Credentials (preferably limited to that API), paste it and press Connect. On Connect, **Try the link**, or **Save and test it** after changing the key, Naota looks up one real address, so a wrong key or a missing API shows red at once, and the light stays red until the key is fixed. All its tools only read, so the default **View only** is enough. Google counts usage and charges per project, and still calls the service Experimental, so tool names may change.
- **Google Calendar** and **Gmail** (2 separate connections, Google's own MCPs, running remotely so they also work on a VPS): Calendar reads your schedule, finds free times, and creates, changes and deletes events and reminders; Gmail reads and searches mail, writes DRAFTS and adds labels. The safety point: at View only and Drafts only Naota cannot send any mail, it stops at a draft for you to send. Raise the connection to Can do everything if Naota should send for real. You create an OAuth client once (console.cloud.google.com > Credentials > an OAuth client ID of type "Web application", add the redirect URI exactly as the connection box shows, and add your own email under Test users). Paste the Client ID and Secret, press Connect, and the browser opens so you can sign in to Google. Use the SAME OAuth client for Calendar and Gmail (just turn on the matching API). Both start on View only; raise them to Drafts only to create events and write drafts, and to Can do everything to delete events. **You have to list all the scopes** on the Data Access page of the Google Auth Platform: Google's MCP server does not accept the broad `calendar` scope on its own, and looking up free/busy times needs `calendar.events.freebusy` in particular. Without it, sign-in still goes green but every availability check reports a missing scope, and deleting and reinstalling does not help (the connection box lists the whole set for you to paste).
- **Google Workspace** (Gmail + Calendar + Drive + Docs + Sheets in one connection, running on your machine): create an OAuth client in Google Cloud once (about 10 minutes, explained step by step in the connection box), of type "Desktop app", so unlike the two cards above you do NOT enter a redirect URI. **It only works on a machine with a screen**: the first time Naota uses a tool, the browser on the machine running Naota opens for you to approve, so on a VPS use the Calendar and Gmail connections above instead. Turn on the API for each service you want to use (Gmail, Calendar, Drive and Docs are the four basics; add Sheets, Slides, Forms, People, Tasks if you need them); if you forget one, that group of tools fails while the rest still works. Fill in the Google email box too, because if it is empty the server asks which account on every tool call. It starts on Drafts only: Naota writes mail drafts, creates events and creates documents but does NOT send mail or delete anything; Can do everything needs you to accept the risk. Pick this one if you want Drive/Docs/Sheets together; if you only need Calendar and Gmail, the two separate connections above are lighter (fewer tools, remote, fine on a VPS).
- **Google Tasks** (to-do lists, running on your machine through `uvx`): see lists, add tasks, set due dates and tick them off. It only asks for the Tasks scope and cannot read Gmail or Drive. It shares the OAuth client with Google Workspace; just turn on the Google Tasks API for the project and create a "Desktop app" client. It starts on **Drafts only**, where Naota can already create, change, finish and delete single tasks; Can do everything adds creating, renaming and DELETING whole lists (deleting a list loses every task in it, with no undo). It runs on the same server as Google Workspace, so it also **only works on a machine with a screen**: the first tool call opens the browser on the Naota machine for approval.
- **Google Workspace and Google Tasks with Naota in Docker on a computer** (Docker Desktop on Windows/macOS): after you press Allow, Google sends the browser back to `localhost:8000` on your computer, so the container has to publish port 8000. Do this once in the Naota folder: download `docker-compose.google.yml`, then run `docker compose -f docker-compose.yml -f docker-compose.google.yml up -d`. The port is only open to that computer, not the network. Naota handles the inside of the container. The first Connect shows this reminder; if you have already done it, press Connect again.
- **Google Keep** (notes, running on your machine through `uvx`): search notes, make notes and to-do lists, add labels, pin and archive. **Read this before connecting**: Keep has no official API, so this connection has to use a **master token with FULL access to your Google account** (Gmail, Drive, Photos), not a limited OAuth token like Gmail or Calendar. Naota only touches notes, but if that token leaked it would open the whole account. To connect: turn on 2-step verification, create a 16-character App Password, and paste your email and that password; Naota swaps it for a token and does NOT keep the App Password. If you leave `unsafe_mode` empty, Naota can only change notes it made itself; typing `true` lets it change every note, including ones you wrote by hand. It starts on **View only**.

- **Google NotebookLM** (running on your machine through `uvx`): list notebooks, read the sources in them, ask questions inside a notebook, add sources, save notes, and make summaries or audio in Studio. **Read this before connecting**: NotebookLM has no official API, so this connection borrows your **browser session cookie**, which is as good as being signed in to your Google account, not a limited OAuth token like Gmail or Calendar. To connect: on a **personal computer with a browser** (it cannot be done on a VPS) run `uvx --from "notebooklm-py[browser]" notebooklm login`, sign in to Google and open NotebookLM once; then open the `~/.notebooklm/profiles/default/storage_state.json` file it creates, copy everything in it and paste it into the box in the connection window. When the session runs out, run that command again and paste the new text. It starts on **View only**: Drafts only allows asking questions and making summaries (which uses NotebookLM quota), and Can do everything allows deleting notebooks and sharing them outside. The library underneath (`notebooklm-py`) is not official, so a change on Google's side could break this connection at any time.

Tip: if you only need Gmail/Calendar/Drive and you use the Claude Code engine, it is quicker to press Connect inside the Claude app itself (claude.ai > Settings > Connectors); Naota then sees them in the folded **◆ Sources Claude Code and Codex already link to** block at the bottom of the page.

The same goes for the ChatGPT (Codex) engine: MCPs you added directly in the Codex CLI (`codex mcp add <name> --url https://...` for an HTTP server, or `codex mcp add <name> -- <command>` for a stdio server) are loaded by the ChatGPT engine when it runs and show up in that same folded block (the Codex list comes under the Claude Code list). For an OAuth server, run `codex mcp login <name>` once in the terminal. OAuth servers added through Naota's "Your own connection (advanced)" form are added to both CLIs (Claude Code and Codex), so changing engine does not lose any tools.

### 5. Connecting ads (Meta Ads, Google Ads, TikTok Ads)

All 3 start on **View only**, so Naota reads reports and looks at cost and results but cannot change campaigns.

- **Meta Ads (Facebook & Instagram)**: Naota calls Meta's Marketing API directly through a Meta app that YOU create. It only READS data and spends nothing. How to make the app is explained below. (The store no longer lists Meta's own MCP card: it is a limited beta that does not accept connections people set up themselves. Machines that already installed it keep using it.)
- **Google Ads**: Google's own MCP, read-only (GAQL queries: campaigns, cost, conversions, keywords). It is the most technical setup in the store and needs four things: a developer token (from the Google Ads API Center of your MCC manager account; Explorer level is enough for reading), a Google Cloud project with the Google Ads API turned on, an OAuth client ID of type **"Web application"**, and in that client the redirect URI `http://localhost:7777/connect/oauth/callback` (on a VPS also add `https://<your-domain>/connect/oauth/callback`). Fill it in and press the sign-in button, and the browser opens for you to allow access: **Naota builds the credentials file itself, with NO Google Cloud CLI and no commands to type**. If you have already run `gcloud` yourself, you can paste the contents of `application_default_credentials.json` into the last box to save time. If you run ads through an agency or MCC, add the manager account ID too. If you see "this app is not verified", press Advanced > Continue, because the app is your own.
- **TikTok Ads**: TikTok has not released its own MCP yet (it was only announced at TikTok World in May 2026), so Naota uses a community server built on the official Marketing API, read-only (accounts, campaigns, reports). Create a Marketing API app at business-api.tiktok.com and paste the App ID, Secret and Access Token. It will be replaced with TikTok's own version once there is one.

Google Ads and TikTok Ads run on your machine through the `uv` tool, which the Naota machine needs once: `winget install astral-sh.uv` (Windows) or see docs.astral.sh/uv. **Google Ads also needs Git** on the Naota machine, because `uvx` fetches the server straight from GitHub. Without Git, the connection fails at once even with `uv` installed.

#### Connecting Meta Ads through the Graph API (your own Facebook App), once, about 10 minutes

This is the do-it-yourself route that works today and does not depend on Meta's MCP beta. You make your own Facebook App and Naota uses it to read your ad account data. Since the app is yours and stays in development mode, you can give yourself read permissions WITHOUT Meta's App Review.

**First, see which version of the screens you have.** Meta is changing its app management pages, so two people can open it at the same moment and see different menus. Look at the **left column** of the app:

- If you see **"Products"**, you have the **OLD** screens.
- If you see **"Use cases"** and NO "Products", you have the **NEW** screens.

The two are the same except for where Facebook Login is (step 2). If you cannot find "Products" or "Facebook Login for Business", you almost certainly have the new screens; it is not a permissions problem or an unverified Business Manager.

1. Go to [developers.facebook.com/apps](https://developers.facebook.com/apps) > **Create App**. Choose the **Business** type (or "Other") and give it any name (for example "Naota reads ads").
2. Open the **Facebook Login** section; where it is depends on the screens you have:
   - **OLD**: **Products > Add product** > add **Facebook Login** (the NORMAL one, NOT "for Business"), then press **Settings**.
   - **NEW**: left column **Use cases** > open **"Authenticate and request data from users with Facebook Login"** > **Customise** > **Settings**. That use case is normally already there when the app is created, so there is nothing to add.
3. The **Valid OAuth Redirect URIs** box works **differently depending on where Naota is installed**:
   - **On your own computer** (a `localhost` address): **skip this box; there is nothing to fill in.** While the app is in Development mode, Meta **allows** redirects to localhost **automatically**, so the box refuses localhost on purpose. Meta says so right there: in development mode, http://localhost redirects are automatically allowed and do not need to be added. Not being able to fill it in is **right**, not a mistake, so carry on. Just make sure you open Naota at **localhost**, not 127.0.0.1.
   - **On a VPS or your own domain**: **this is required**. Paste your exact https address and Save, for example `https://naota.yourdomain.com/connect/oauth/callback`. Away from localhost, Meta does not allow it automatically and insists on **https**; if you skip it, sign-in fails.
   - **Do not type it yourself**: the Naota connection box has an address field with a **Copy** button that produces the EXACT address for your machine's domain; press Copy and paste it as it is. Facebook compares it **character by character** (a `/` at the end included), and a single wrong character gives **"URL blocked"**.
   - **Also for a VPS or your own domain**: go to **App settings > Basic**, type the bare domain in **App Domains**, for example `naota.yourdomain.com` (NO `https://`, NO `/`), then scroll to the bottom and press **Save changes**. The Naota connection box has a Copy button for this domain too. Without it, Facebook says **"Cannot load URL: the domain of this URL is not included in the app's domains"**.
   - Do not go into "App settings > Advanced"; that is something else.
4. Keep the app in **Development** mode (the switch at the top stays on "In development"). Make sure you are an **Admin** of the app and of the ad account you want to read; that is what lets `ads_read` be granted without App Review.
5. **Skip "Business verification" and "App review"**, even though the app's "To do" panel suggests them. They only matter when your app serves OTHER businesses and their data; for your own account you need neither, and doing them only adds days of waiting.
6. Go to **App settings > Basic** and copy the **App ID** and **App Secret**.
7. Back in Naota, on the **Connections** page > the **Meta Ads (Facebook & Instagram)** card > paste the App ID and App Secret > **Link up**. The browser opens Facebook for you to approve; then come back to Naota and refresh.

Once it is connected, just ask Naota: "how much did my Facebook ad account spend this week, and how did it perform?". Naota has reading tools for the list of ad accounts, results (spend, impressions, clicks, CTR, CPC, reach, conversions) over a period, and the list of campaigns. It ONLY READS: Naota does not create or change campaigns and does not spend your money.

When it expires: Facebook tokens last about 60 days and Naota renews them while they are being used. If it is left unused long enough to expire, just press Link up again and sign in to Facebook once more.

### 5b. Connecting Facebook Pages and Facebook Monitoring

Both are in the **Social** group of the store and do very different jobs:

- **Facebook Pages (posts, comments)**: manages YOUR OWN Pages when you ask. **The store no longer lists this card**: connecting the Page on the Facebook Messenger card on the Connections page covers messages, comments and posting ([31 - Messenger](31-messenger.md)). Machines that already installed it keep using it, and the rest of this entry is for them. View only shows the list of Pages, posts and comments; Can do everything posts text, photos, albums of several photos and video, edits posts already published, and replies to and deletes comments. The setup is the same as for Meta Ads (Graph API) above and **uses the same Facebook App**, with Page permissions added. When Facebook asks for permissions, remember to TICK the Pages. It starts on **View only**; a deleted post cannot be brought back (Pages have no recycle bin), so only raise it to Can do everything when you really want Naota to publish.
- **Facebook Monitoring (Apify)**: watches other people's **public** Pages and Groups to spot posts that are spreading fast, returning share, reaction and comment counts so you can pick out the popular ones. The key point: it collects data through the Apify service and does NOT use your own Facebook account, so there is no risk of being locked out and it runs fine on a VPS all day and night. To connect: sign up at apify.com, go to Console > Settings > API & Integrations, copy the "Personal API token" and paste it. You pay per collection, roughly 2.6 USD per 1000 posts. This connection only **reads** and has no way to write. Private groups are not supported yet (they would need a cookie).

### 5c. The other connections in the store

- **Composio** (App store group): one connection opens many apps (Gmail, Notion, Sheets, GitHub, Linear, Slack...). In Composio, go to **For You → Connect my agent**, copy the `ck_*` consumer key for an MCP client and enter it in Naota. Naota uses `https://connect.composio.dev/mcp` with the `x-consumer-api-key` header; a Platform Project key (`ak_*`) or a Platform MCP server is for a different setup. Connect apps under **For You → Connect Apps**. If the consumer key changes, use **Link again** on Naota's Composio card to update it, then **Test**; reconnecting only Calendar does not update the key Naota has saved. **About permissions**: every action of every app goes through ONE shared Composio tool, so Naota checks each action inside it by its Composio name (LIST, GET, FETCH, SEARCH... count as reading). View only (the default) can read data from the apps you connected and list the connected accounts; anything that is not clearly a read is blocked. To let Naota change, send or delete, raise it to **Can do everything**, and from then on Naota can take ANY action in the apps you connected.
- **Higgsfield** (Creative group): makes and edits images and video with AI: create images, create video, upscale, outpaint, remove backgrounds, cut out the subject. Signing in takes one tap, with no app to create and no key to paste: press **Link up**, sign in to your Higgsfield account and approve. Every image or video made or edited **uses prepaid credits** in your Higgsfield account. It starts on Drafts only (making things works, deleting and paying are blocked); to let Naota only look through the history and save credits, lower it to View only.
- **X (Twitter)** (Social group): search and read posts, see public profiles and figures through X's own MCP. Go to developer.x.com > Developer Portal > Projects & Apps > the "Keys and tokens" tab > generate a **Bearer Token** and paste it. It is an App-only token, so it **only reads** and cannot post.
- **Substack** (Marketing group): write and publish posts and newsletters just by asking. Naota calls the Substack API directly from its own Python code, so you do NOT need to install Node. It needs three things: your Substack address, a session token (the `substack.sid` cookie from DevTools) and your User ID; the **Instructions** button in the connection box opens a page with a helper for getting the User ID and address quickly. It starts on **Drafts only**: it only creates drafts, publishes nothing and emails nobody. To let Naota publish for REAL you have to raise it to Can do everything; even then, it publishes to the web only unless you clearly say "email the subscribers", and only then does Naota switch on emailing. An email that has been sent cannot be called back. The session token has full access to the account, so keep it as safe as a password.

### 6. Managing one account (a chip)

Click an account chip under Linked to open its menu:

- **Try the link**: makes a test call and says how many tools are available.
- **Make it the default**: when you have several accounts of one service, Naota uses the default one when you do not name a shop.
- **Rename it** / **Put on pause** / **Remove the link**.
- **Edit access**: see Permissions.
- **Block certain tools**: for advanced users, type the name of a tool that must never be used.
- **See tool call history**: see what Naota called, when, and what was blocked.

### 7. The 3 permission levels (important)

Each account has a permission level, and Naota blocks FIRMLY at the moment of the call:

- **View only**: only looks at data. Creating orders, changing data and sending messages are all blocked. The safest level, and where POS accounts start.
- **Drafts only**: can write and change ordinary data (notes, products...), but money, orders and messages are still BLOCKED.
- **Can do everything**: REAL actions: creating orders, sending messages, publishing pages. To switch it on you must tick "I know there is risk here and I answer for it myself"; Zalo has its own extra warning on top.

Better than the old version: Naota understands Pancake's "2 in 1" tools, where the same order tool is allowed for `list orders` but blocked for `create order` when the permission is too low.

Background loops are limited further by their own mode: a `suggest` loop only reads, and an `auto` loop never touches money, orders or messages, whatever the account's permission says.

### 8. Adding a service that is not in the store (advanced)

Is the service not in the store? Press the **Your own connection (advanced)** card for the technical form from the old version (URL or command + headers or env, with HTTP, SSE and stdio). For services that use standard MCP OAuth, Naota opens the sign-in page itself and keeps the token, and this works on a VPS too.

### 9. Removing a service from the store to keep it tidy

The store has 29 services and most people use only a few. Move the mouse over a store card and an **×** appears at the top right: pressing it takes that service out of the store, out of every brain's tool list, and out of what each chat turn is given.

Three things to know first:

- **Removing is not deleting.** The service's files stay in the install; Naota simply remembers that you removed it. That is why updating Naota does **not** bring it back, while putting it back takes one click.
- **Put it back in the "Taken out" area**, below the store and folded unless you open it. Every removed service is a row with a **Install again** button.
- **Your connections are NOT deleted.** If you have accounts on that service, Naota asks before removing it. After removal those connections **stop working** (Naota no longer calls them) but they stay under Linked, and a reminder strip appears at the top of the page. Reinstalling the service brings them back with nothing to set up again.

### 10. "Stick to connections set up in Naota" (strict) mode

Tick this box under Linked if you want Naota to use ONLY the connections listed here and ignore MCPs installed in Claude Code on the machine. This gives you tighter control and avoids calling your Claude account's tools by accident. Note: it applies to the Claude Code engine (the Claude CLI's strict flag); Codex keeps its own list of MCPs, managed by the codex command, so to make the ChatGPT engine drop one of its own servers, remove it with `codex mcp remove <name>`.

## Reading the figures

Nothing has changed here: ask in chat ("how much did we sell today, compared with yesterday?"). Naota calls the right source and answers with the figures, a comparison with the previous period, the reason and a recommendation, and puts 3 to 6 figures into the metrics panel in the left column of the Naota screen. Periods that are over are saved in the brain's `05 - Data Cache/`. If you have several shops, say which one; if you do not, Naota uses the default account.

## Useful habits

- Name accounts after the shop so it is easy to refer to them in chat ("Kim Khi shop" rather than "shop 2").
- Keep POS on View only if you only want reports; then Naota can never create an order by mistake.
- The first message after a restart can be slow for connections that run on your machine (Zalo, Webcake), because the tool has to start up; after that it is quick, because Naota keeps the connection open.
- When you think Naota "did something strange", the tool call log is the first place to look.

## When something goes wrong

- **Facebook says "URL blocked" while signing in**: the redirect URI in the Facebook app does not match. Open the Naota connection box, press **Copy it** next to the redirect address and paste it AS IT IS into "Valid OAuth Redirect URIs" (Facebook Login > Settings), then Save. Do not type it; Facebook compares character by character.
- **Facebook says "Cannot load URL: the domain of this URL is not included in the app's domains"**: App Domains is empty. Go to App settings > Basic > "App Domains", paste the bare domain (no https, no slash) using the Copy button in the connection box, and press "Save changes" at the bottom.
- **A pasted key is reported as wrong or lacking permission**: create the API key again in the service and paste it again. For Pancake, check that the key belongs to the right shop.
- **Zalo says it needs Node.js 20+**: install Node.js from nodejs.org and try again.
- **Google Ads or TikTok Ads will not connect**: check that the machine has `uv` (`winget install astral-sh.uv`). **Google Ads also needs Git**, because `uvx` fetches the server from GitHub; `uv` alone is not enough without Git. The first connection downloads packages, so it can be slow; press Test again after a minute or two.
- **The old Meta Ads card (Meta's own MCP, installed earlier) says self-serve / DCR connection is not allowed**: that is true and not a fault on your machine. Meta's hosted MCP is in beta and only accepts a few apps approved in advance. Remove that card and use **Meta Ads (Facebook & Instagram)** above.
- **Meta Ads (Graph API) says Facebook refused / redirect_uri**: check according to where Naota is installed. On **your own computer**: (1) the app is in Development mode, which is what makes localhost acceptable, and leaving Development breaks it at once; (2) Naota is opened at `localhost`, not 127.0.0.1; (3) the App ID and App Secret were pasted correctly. On a **VPS or domain**: check that Valid OAuth Redirect URIs contains your exact **https** address, matching character by character, including the `/connect/oauth/callback` path.
- **You cannot type localhost into "Valid OAuth Redirect URIs"**: that is right and not a fault. In Development mode Meta allows localhost by itself and blocks typing it, with a note next to the box. Skip it and carry on; only VPS or domain installs need to fill it in.
- **A box says "Invalid Scopes: pages_show_list, pages_read_engagement, ..." (or ads_read, business_management)**: **press OK and carry on.** Only the person who made the app sees this warning, and it **does not stop the sign-in**; the message itself says "This message is only shown to developers". While the app is in Development mode and you are its Admin, Facebook still grants the permissions, so in most cases the connection works straight away. To check quickly: after connecting, ask Naota to "list my Pages"; if you see all of them, everything is fine.

  **Only if** the connection finishes and Naota sees no Pages (or no ad accounts) do you need to add permissions. In the **new screens**, permissions are tied to use cases: an app created with the "Authenticate and request data from users" use case only has `email` and `public_profile`. To add more:
  - **Page permissions**: **Add use case** > choose **"Manage everything on your Page"** > **Customise** > the **Permissions** tab > press Add for `pages_read_engagement`, `pages_manage_posts`, `pages_manage_engagement`. `pages_show_list` and `business_management` usually come with that use case already.
  - **Ads permissions**: **Add use case** > choose the use case for ads (Marketing API) > **Customise** > the **Permissions** tab > add `ads_read` and `business_management`.
  - **Old screens**: go to **Products > Add product** and add **Marketing API** (for ads) or normal **Facebook Login** (for Pages); in Development mode you can give these to yourself without App Review.
  When you have added them, go back to Naota and press Connect again.
- **You want Naota to manage ONE MORE Page**: press **Link again** on the Facebook Pages card. Facebook shows the **"Choose what you allow"** screen again: tick the new Page and **leave the old ones ticked** (unticking a Page takes away Naota's access to it), then press Continue. You do not need to delete the account and start again. If Facebook jumps straight past with "Continue as <your name>" without letting you choose, make sure Naota is up to date; older versions did not send the setting that makes Facebook ask again, so the Page choice was skipped.
- **Meta Ads (Graph API) says no ad accounts were found**: the token does not have `ads_read`, or the Facebook account you signed in with is not an admin of any ad account; check your role in Business Manager or Ads Manager.
- **The app has no "Products" item, or no "Facebook Login for Business"**: you have Meta's **NEW** screens, where the Products menu became **Use cases**. Go to the left column **Use cases > Customise > Settings** to find the redirect URI box. This is NOT because of an unverified Business Manager or missing permissions; see step 2 of the guide above.
- **You cannot find "Facebook Login for Business" even in the right place**: the "for Business" version only appears for apps created as the **Business** type, and an app's type cannot be changed. But Naota uses **normal Facebook Login**, so you do not need the business version.
- **The QR code has expired**: press retry to get a new one (Zalo QR codes last about 3 minutes).
- **A tool was blocked with a note about a limited permission level**: that is intended. Raise the account's permission in the chip menu if you really want Naota to do that.
- **A source that keeps dropping out, like "the first order goes through, the second loses the connection"** (often seen with Pancake POS): this is fixed. Each source has one session, and every chat turn asks that session again for its list of tools. That request waited behind the order being placed, and after 20 seconds the old version **killed the whole session**, taking the half-made order with it; then the source disappeared from the toolbox and Naota said no POS was connected. Now a source that is in the middle of a tool call is left alone, and the previous tool list is kept. The Connections page has also stopped marking a busy source as broken.
- **After updating from an older version**: old MCP servers are moved into accounts on the Connections page automatically (the original is backed up as `mcp_servers.v1.bak.json`), so there is nothing to set up again.
- **You want the old way back** (one entry per server, no hub): set `"mcp": {"hub": false}` in `server/settings.json` and restart.

## See also

- [Models and engines](10-models-and-engines.md) - which brain can use what, and where to change the model.
- [Zalo Agent MCP](12-zalo-agent-mcp.md) - signing in with a QR code, the eleven tools and permissions.
- [Chat and voice](02-chat-and-voice.md) - asking for figures in words.
- [Usage: tokens and cost](23-usage-and-cost.md) - how much tool calling is costing.
