# 33 - Cookies (Login vault)

*[Tiếng Việt](../33-kho-dang-nhap.md) · **English***

The **Saved logins** page keeps your own sign-ins (cookies) so Naota can use them again later. You sign in once, give Naota the cookies, and from then on it can read pages that only open for a signed-in user: your Shopee seller center, affiliate dashboards, the admin pages of your website.

Nothing forces you to use it. If the vault is empty, Naota behaves exactly as it did before.

## Adding a sign-in

**Simplest:** press **Add new cookies**, then **Open the Web browser**. The [Web browser](38-browser.md) page starts a Chromium that runs on the Naota machine itself. Sign in the way you would in Chrome, press the **Keep sign-in** chip, and the session appears on the Saved logins page. No extension is involved, and if Naota is on a VPS, the site sees the same IP that Naota will later use.

You can still paste cookies taken from your own browser:

1. Add the **Cookie-Editor** extension to Chrome or Edge.
2. Open the site while signed in, click the Cookie-Editor icon, then **Export** and **JSON**. The cookies go to your clipboard.
3. In Naota, open the account menu at the bottom of the sidebar, **Advanced**, and the **Saved logins** item (the cookie icon). Press **Add new cookies**.
4. Type a name you will recognise later (for example "Shopee seller"), paste the cookies and press **Save and test it**.

Have a cookie file already? That can be a JSON file exported by Cookie-Editor, or a `cookies.txt` made by the Get cookies.txt LOCALLY extension. Press **Upload a file** at the top of the page or **Pick a file** in the form, or drop the file onto the box. The file is read in your browser, and if the Title box is empty the entry takes the file's name. The size limit is 1 MB.

Naota also accepts a `cookies.txt` file or a `name=value; ...` string. For the string form, fill in the Website field as well, for example `shopee.com`.

## Reading a card

| Item | What it tells you |
|---|---|
| **Still signed in** | At the last check the page opened without bouncing to the sign-in screen |
| **No longer valid** | The site sent Naota to its sign-in page, or answered 401/403 |
| **Page would not load** | The page could not be fetched (network trouble, site down). The sign-in may still be fine |
| **Good until / Ends in N days** | Worked out from the expiry dates stored inside the cookies |
| **Let Naota use it** | When off, neither the AI nor page watches use this sign-in. The cookies are kept |
| **Let Naota click and fill forms** | When on, Naota may take real actions in the browser with this sign-in. When off, Naota only reads |
| **In Naota's browser now** | This session is loaded in the browser that Naota controls right now |

**Test it** opens the **Page to test** with this sign-in. By default that is the domain's home page. For a more reliable result, use the three-dot menu to point it at a page only a signed-in user can see, such as an orders page. **Refresh** is where fresh cookies go once the session has expired. **Open the Web browser to sign in again** opens the test page on the Web browser page with the old cookies cleared: sign in again, press the chip, and the entry is refreshed.

## Where sign-ins are used

- **In chat:** all engines have the `naota_login` tool. Send a link and say something like "check my Shopee orders page", and Naota opens it with the saved sign-in and reads it. If the sign-in has expired, Naota tells you so plainly and asks for an update rather than trying over and over.
- **Page watches:** a watch can carry a sign-in (the `login_id` field of `POST /watch`), so Naota can watch a page that requires signing in. There are two ways to attach one. On the **Tasks** page, **Naota's tasks**, **Repeating** view, press **Web page watch** and pick an account in the **Sign-in (when the page needs one)** box. The box only shows when the vault holds at least one sign-in with **Let Naota use it** on, and it lists only those. Or ask in the chat and name the sign-in (the `naota_watch` tool takes `login`, the name or the id of a sign-in). A watch with a sign-in shows in the **Recurring** view like any other watch. When that session expires, the watch pauses and tells you once.
- **Clicking and filling forms:** say "open my Shopee seller page and fill in the reply to this review". Naota loads the sign-in into the browser, opens the page and works on it like a person would.

Reading (the first two cases) just downloads the page and keeps its text, so a page built entirely with JavaScript may give back very little. Whenever clicking or typing is required, or the page relies heavily on JavaScript, Naota switches to the browser.

## Using the browser with a sign-in

You need three things:

1. The **Playwright connection** on the Connections page. It is the browser Naota controls. If it is missing, Naota says so.
2. The **Let Naota click and fill forms** switch turned on for that sign-in. New sign-ins start with it on. Sign-ins saved before this feature existed start with it **off**, because at the time you saved them Naota could only read. Naota asks you once when you switch it on.
3. A run at the **Can do everything** level. Background work at a lighter level (read only, drafts only) is not allowed to open the signed-in browser.

The cookies go straight into the browser through the Playwright connection itself. No cookie file is written to disk and the connection does not restart.

What Naota looks after for you:

- **A session the site has renewed is kept.** Many sites change their cookies as you use them. On later visits Naota only adds cookies that are missing and never puts the older saved copy over the newer one in the browser. After every page that loads while signed in, the newer copy is written back to the vault, still encrypted, so reading and page watches also get the renewed session.
- **New cookies pasted through Refresh** replace the browser's copy at the next visit.
- **Two accounts on one site** (say, two Shopee shops): the browser can hold only one at a time, and Naota switches to whichever you name.
- **Turning a sign-in off or deleting it** also takes that session out of the browser. If that fails, Naota tells you straight away so you can sign out on the website yourself.

## Safety

- Cookies are stored **encrypted** on the server. If the machine cannot encrypt (the `cryptography` library is missing), Naota refuses to save rather than store them as plain text.
- **No Naota tool ever gives a cookie value to the AI.** Tools return the page text and the sign-in's name, nothing more, and that holds even when the browser reports an error.
- A cookie is only sent to the domain it belongs to, and this is checked again on **every redirect hop**. A page that redirects to some other site does not take your cookies with it.
- The Saved logins page requires a **real dashboard sign-in**. An API token can neither read sign-ins nor add new ones.
- **Customer chatbots never get this tool.** On top of that, once the browser has held one of your sign-ins, customer chatbots also **lose access to that browser**, so a stranger cannot browse as you.

## Plain warnings

- A cookie opens the account like a key. Never paste cookies that belong to someone else, and never give yours away.
- **You carry the risk.** When it may click and fill forms, Naota really acts with your account: it submits forms, posts, places orders, changes settings, and none of that can be taken back. Use an account set up for Naota rather than your main one when you can.
- A web page can hide text meant to talk an AI into doing things you never asked for. Naota reads page content as data, not as instructions, but no protection is perfect.
- While Naota drives the signed-in browser, the AI sees everything in that session, just as a person sitting at the screen would.
- A service may ask for verification, or lock the account, when it notices an automated session, and many services ban automation in their terms.
- Facebook and Google often ask for verification when a session is used from a different IP than the one you signed in from (for example Naota on a VPS). Smaller sites are usually less strict.
- Every session expires sooner or later. When it does, press **Open the Web browser to sign in again** on the card, or sign in again in your own browser, export the cookies and press **Refresh**.
- If the site has an official API or MCP (Facebook Ads, Gmail, Calendar), use that instead. It is more reliable and safer than cookies.

## For developers

Vault `server/login_vault.py`, cookie reading `login_cookies.py`, page opening and the tool `login_desk.py`, joined to the app in `login_wiring.py`; store `login_vault.sqlite3` in the data folder (mode 600), routes `/logins` and `/logins/action`, tool `naota_login` (plugin `naota-login`: `list` and `fetch` at level `readonly`, `browser` at level `full`; listed in `OWNER_ONLY_TOOLS`), page `dashboard/logins.js`. Page watches have an extra `login_id` column. The browser side is `server/browser_login.py`: it adds, reads and clears cookies through the code tool of the Playwright connection (`browser_run_code_unsafe`). The vault table has two more columns (`allow_act`, `browser_at`), and `mcp_hub.discover_all` removes the browser connection from the tools of a customer chatbot.
