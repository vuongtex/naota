# 38 - Browser

*[Tiếng Việt](../38-trinh-duyet.md) · **English***

The **Web browser** page, in the Your team group of the sidebar, runs a real Chromium on the machine where Naota is installed and shows it inside the dashboard. You can enter addresses, click, type and keep several tabs open, just like a normal browser, from a computer or from a phone.

What the page is really for is **signing in to an account and keeping that session for Naota**. If Naota lives on a VPS, you sign in from the VPS itself. The site therefore sees the same IP that Naota will use afterwards and asks for verification less often. You do not need the Cookie-Editor extension or any manual cookie export.

## You are watching a stream, not a tab on your device

The browser runs on the Naota machine. Your dashboard only receives a steady stream of screenshots (a page that is not changing sends almost nothing) and sends back what you do: clicks, scrolling, key presses. That means:

- The picture is slightly less sharp than the real page, and small text may look fuzzy. Use the page for signing in and simple tasks, not for video or long reading.
- Pages are loaded from the IP of the Naota machine, not from yours.
- Passwords you type travel over your dashboard connection to that machine. When Naota runs on a VPS, open the dashboard over HTTPS.

## The toolbar

- **Go back, Go forward, Refresh** behave as they do in Chrome.
- **Address bar:** a site name (`shopee.vn`) opens that site; anything else becomes a Google search. Only `http` and `https` addresses are allowed. `file://`, `javascript:` and `chrome://` are refused.
- **Keep sign-in chip:** saves the session of the current page to the Saved logins page. If the vault already holds a sign-in for that site, the chip shows its name.
- **Download button:** opens the Downloaded files panel.
- **Three dots:** switch the page layout between Desktop and Mobile, copy selected text, go to the Saved logins page, see how much RAM is used, and Switch the browser off.
- **Tab row** under the toolbar, 6 tabs at most. When a page opens a new window (a `target=_blank` link, a "Sign in with Google" button), it gets a tab of its own.

Unlike other pages, this one has no page header. The rail already says Web browser, so that space is given to the web page.

**Start page.** An empty tab (just after the browser starts, or after Add tab) shows a big address box in the middle. Type, then press the arrow, or Open on a phone keyboard. On a computer the box is ready for typing straight away. On a phone the keyboard appears when you tap the box, or right after Add tab. If an address is refused, the start page comes back with your text still in it. Every tab remembers its own text, so a new tab always begins with an empty box. When a web page opens a blank window by itself (a receipt, a print preview), no start page is laid over it, since the page may have put content there.

Dialogs from a page (alerts, confirmations, text prompts, "leave this page?") appear as a Naota popup with the same wording and buttons.

## Signing in and saving to Cookies

1. On the Web browser page, type the site's address and sign in as you would in Chrome, including OTP codes and captchas.
2. Press the **Keep sign-in** chip. The popup shows the site name. If the vault already has a sign-in for this site, choose **Save over** that one or **Keep as a new sign-in**. Save over replaces only the cookies of the sites you picked; the sign-in keeps its other sites.
3. When signing in involves more than one domain (you sign in at `accounts.abc.com` and end up on `abc.vn`), open **Save these other sites too** and add the second domain.
4. Press **Save**. The sign-in is stored on the Saved logins page, encrypted like all the others. From now on Naota can read pages with it (tool `naota_login`) and watch pages that require it.

New sign-ins start with **Let Naota use it** and **Let Naota click and fill forms** both on, the same as the Add new cookies form. The risk is written just above the Save button, with more behind the (i).

## When a session expires

Each card on the Saved logins page has an **Open the Web browser to sign in again** button. It brings you to the Web browser page, clears that site's old cookies from the browser, and opens the sign-in's test page (or its first domain if no test page is set). Sign in, press the chip, and the popup has **Save over** already chosen for that sign-in.

The **Add new cookies** form also offers **Log in through the Web browser** as its first option. Pasting cookies from Cookie-Editor still works the old way.

## Where the session is kept

- Every time the browser starts, it uses a private profile, like an incognito window. **Cookies stay in RAM** and are never written to disk. Some sites keep the session in the page's own storage (localStorage) instead: that stays in RAM too, and is saved together with the cookies when you press **Keep sign-in**.
- At start-up, Naota loads every sign-in from the Saved logins page, one per site. That includes sign-ins with Let Naota use it turned off, because that switch only concerns the AI. Typing an address takes you directly to the signed-in page.
- When the browser is turned off, any session you **did not save** is gone. A session tied to a vault sign-in is written back to the vault before the browser stops, but only if the last page loaded for that site was still signed in.

## It switches itself off when unused

If nobody looks at the Web browser page, or the dashboard tab stays hidden, for more than **10 minutes**, Naota shuts the browser down to free the RAM. Opening the page brings it back in about a second, with your old tabs "asleep" until you click them. Only one device can watch at a time. Opening the page on a second device shows a **Use here** button on the first one, so you can take it back.

An idle browser takes about 150 MB of RAM. Real sites such as Shopee or Facebook are much heavier, an estimated 100 to 250 MB per tab, which is why the default cap is 6 tabs. The three-dots menu shows the current RAM use. If less than 300 MB of RAM is free, Naota will not start the browser and tells you why.

## On a phone

- Pages open in the **Mobile** layout, so the site thinks it is on a phone and fits the screen. If the mobile site is missing a feature, pick **Desktop** in the three-dots menu; the full desktop page is then shrunk to fit.
- Tap to click, swipe to scroll, and pinch with two fingers to zoom the picture. Tap the % label to return to 100%.
- The keyboard does not pop up by itself as in a native app. Tap a field on the page and the **Show keyboard** button in the toolbar lights up; press it to type. Vietnamese input (Telex, VNI, phone keyboards) comes out correctly.
- The tab list and the menu slide up from the bottom of the screen.

## Downloads

Files you download from a page are stored in the brain under `attachments/browser/<date>/`. You can open them at once in Naota's file viewer and attach them to notes. Each file may be up to 200 MB.

The **Downloaded files** panel (the download button on the toolbar) groups files by day and marks a file **Being used** while a note, a project or a chat still points at it. From the panel you can:

- **Open** or **Delete** a file. If the file is in use, Naota asks a second time before deleting.
- Press **Tidy up** to delete files older than 7, 30 or 90 days, or everything. Naota first counts the files and the space that will be freed, then asks you to confirm. Files in use are always kept, even with All; remove those one at a time. The real clean-up only deletes the files that were in the preview, so anything downloaded in the meantime stays.
- Turn on **Clear out files after 30 days** if you want Naota to clean up every day. It starts off.

Naota's automatic media sweeper never goes into this folder. Downloads disappear only when you delete them or switch on auto delete.

## Safety

- Like the Saved logins and Command line pages, the Web browser page needs a **real dashboard sign-in**. An API token, even one with full scope, cannot open it, see the picture, or save a sign-in from it.
- **The AI does not control this browser.** It belongs to you. The AI has its own Playwright browser (Connections page) and receives sign-ins only through the Saved logins page.
- Pages inside it cannot reach Naota itself (Naota's port on that machine) or the cloud metadata service (`169.254.169.254` and similar). Other ports on your local network can still be reached.
- There are no saved passwords and no Google account sync.

## Chrome extensions

1. Press the three-dot button and choose **Chrome extensions**. The first time, press **Download Chromium** and wait a few minutes.
2. Paste the extension's Chrome Web Store address, or pick a `.crx` or `.zip` file. Press **See what it can do**.
3. Read what the extension may do before you press **Install**, then press **Reopen the browser**.

**Install only extensions you trust.** An extension can read the page you have open, signed-in pages included, and can press things for you.

While an extension is on:

- This browser opens only pages on the Internet, not pages on this machine or your local network (`localhost`, `192.168.x.x`).
- A saved sign-in is loaded only when you type that site's address yourself or reload the page. If a link takes you to a site and you look signed out, reload it.
- Cookies are kept on the disk of the machine that runs Naota for the time being, and are deleted when the browser is turned off.

Turn every extension off and reopen the browser, and everything is as before. The browser the AI uses never has extensions.

## Which browser it uses

Naota looks, in this order, for: the path in `NAOTA_BROWSER_PATH`, the Chromium downloaded from the Tools page (preferring the lighter headless shell), and finally a Chrome or Edge already on the machine. If none is found, the page shows a button that takes you to the Tools page to download Chromium.

## Settings

| Variable | Effect | Default |
|---|---|---|
| `NAOTA_BROWSER` | `0` disables the Web browser page on this machine | On |
| `NAOTA_BROWSER_PATH` | Path of the Chromium, Chrome or Edge to run | Found automatically |
| `NAOTA_BROWSER_IDLE_MIN` | Minutes with no viewer before it stops | `10` |
| `NAOTA_BROWSER_MAX_TABS` | Highest number of tabs | `6` |
| `NAOTA_BROWSER_MAX_DOWNLOAD_MB` | Size cap for one download | `200` |
| `NAOTA_BROWSER_SEARCH` | Search address, with `%s` where the words go | Google |

## For developers

Chromium runs without a window and is controlled through the Chrome DevTools Protocol over a pipe (`--remote-debugging-pipe`), so on Linux and macOS no network port is opened at all. On Windows a port on `127.0.0.1` is used instead, which pages in the browser cannot reach, and the browser is placed in a Windows Job object: whatever way Naota ends, even a crash or Task Manager, the browser ends too. The picture comes from `Page.startScreencast` (JPEG, with quality dropped automatically on a slow link). Only one frame is in flight to the dashboard at a time, and the latest frame waits for its turn. Typing goes through a hidden text box. On every change the dashboard works out how many characters to delete and what to insert, so Vietnamese input methods and phone keyboards that rewrite a word halfway still produce the right text.

Code: `server/browser_panel.py` (browser lifecycle, tabs, picture, input, loading and saving sign-ins), `server/cdp_client.py` (DevTools connection), `server/browser_downloads.py` (downloads and clean-up), `server/routes/browser.py` (WebSocket `/ws/browser` and the `/browser/...` routes), page `dashboard/browser-panel.js` and `dashboard/browser-panel.css`. Spec: `docs/dev/2026-12-trinh-duyet-tren-naota-spec.txt`.
