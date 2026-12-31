# Changelog

*[Tiếng Việt](CHANGELOG.md) · **English***

NAOTA release history. Newest first.

## [1.189.0] - 2026-12-31
### Added
- **A private key box.** When Naota needs an API key or a password it shows a separate box to paste it into. Keys are encrypted on the machine running Naota; replace or delete them on the Connections page. Naota needs a sign-in password before it can store a key.
- **A Vietnamese listener that runs on your own machine, no API key.** On the Plugins page, under "Software installed here", press Install. About 150 MB to download. It hears Vietnamese only, writes numbers as words and adds no punctuation.
- **While Naota is busy, the message you just sent has an X to take it back and a "Send now" button** so Naota reads it at once.
- **Send one sentence to several assistants at once**, for example: "Ask Lan and Minh: what should we sell this week?"
- **Naota Store: read the "Details" of a pack before installing it**, and find the packs to update in their own group.
- **The browser has bookmarks**: folders, a bookmarks bar, and import from another browser's bookmarks file.
- **The browser can install Chrome extensions.** Naota shows what an extension can do before it is installed. The first time needs a further download of about 300 to 430 MB, depending on the machine. Install only extensions you trust: they can read pages you are signed in to.
- **Settings, Usage tab lists the chats that spent the most**; a click opens the chat.
- **Watch a video right in the Documents page.**
- **Scripts can read customer chats and bot logs.** Reading another brain needs your tick, off by default.

### Fixed
- **Gemini models that Google switched off are replaced automatically.** Nothing to change on your side.
- **OpenAI voices and calls keep working when OpenAI retires its old models in January and February 2027.** On the day, Naota moves to the replacement. From 6 January 2027 OpenAI voices cost more, because OpenAI charges more for the new model.
- **When a free Edge voice goes silent, another voice of the same gender reads on**; a minute later Naota tries your voice again.
- **Windows can download Chromium on the Plugins page, under "Software installed here".** It used to say Node was missing even when it was there.
- **When ChatGPT Live answers with a 404, Naota tries another way in**, then moves to the next call path.
- **OpenAI models can think and use tools in the same answer.**
- **One badly described tool no longer spoils a whole Gemini answer.** When a provider stays silent too long, Naota stops waiting.
- **Dictation turns fewer ordinary words into product names**, and keeps every number and every "no", "do not" and "not yet".
- **A bot reply that never reached the customer gets a red line with the reason and a bell**, so you can answer by hand.
- **After a staff member answers a customer, the bot still steps aside when Naota restarts.**
- **A Zalo message that was cut short says which part arrived**; sending again sends only the rest.
- **The Chatbot page shows when a Zalo customer took a message back**, and shows coloured text as the customer saw it.
- **Picture albums sent through a Page keep the order of pictures and words.**
- **Code in Telegram messages no longer disappears inside bold text, headings or links.**
- **Naota no longer attaches its own files** (memory, skills, assistants) to Telegram and Zalo answers.
- **A chat no longer shows lines from another chat.**
- **A scheduled script that fails says why, reports once, and clears itself when it works again.**
- **A finished goal asks nothing more; a stuck job can be handed out again.**

### Improved
- **Sign in again by QR code right on the connection card**, keeping its name and permissions. The old session goes only after the new scan succeeds.
- **Stop, discard and send buttons while recording now also work in teams, customer replies and the assistant panel.**
- **Bell: opening one notice about a customer marks that customer's other notices as read.**
- **Add channel: the form opens right under the channel you pick.**
- **A Zalo bot knows which group it is in.**
- **Teams: say "go on" to reopen unfinished work.**
- **When Naota learns, it only adds below your text and never edits what you wrote.**
- **Pictures in the chat load lighter.**
- **Phone: chat names are easier to read.**

### Security
- **More of the ways a customer's message could make the AI open files or run commands on your machine are blocked.**
- **The private key file is left out of downloads, sharing and backups.**

## [1.188.1] - 2026-12-29
### Fixed
- **A plugin reading a page with a saved sign-in no longer signs that page out.** Some sites, FABi for one, swap the session every time a page opens. If the site was also open on the Browser page, both used to lose the sign-in once the plugin had read it. Now both always share the newest session.

## [1.188.0] - 2026-12-29
### Fixed
- **Keep sign-in on the Browser page now also works for sites that used to ask you to sign in again.** Some sites, FABi for one, keep the session in the page's own storage instead of a cookie. Naota only saved cookies, so the session was gone once the browser closed. For a sign-in saved by an older version, open the site, sign in and press **Keep sign-in** once more.
- **When a site ends your session, the saved copy is no longer overwritten**, even if the site moves to its sign-in screen without reloading.

### Improved
- **Plugins can read a page that needs a sign-in, right on the server**, with a session you saved and let Naota use. That browser runs in the background and closes when the reading is done. If the session has ended, the card on the Saved logins page says signed out.

## [1.187.0] - 2026-12-29
### Fixed
- **New bot rules apply at once, even in a chat already under way.** Some AI brains used to keep answering under the old rules. If you change the rules or documents while the bot is writing, it writes the reply again.
- **Bots get money totals exactly right.** Naota does the adding, multiplying, discounts and delivery fee instead of letting the AI guess. A total that comes from nowhere is not sent: the customer is told the shop is checking, and you get a notification. A Full access bot rewrites once, then still sends.
- **Give a bot a whole folder and it reads all of it**, including subfolders, files added later, Word, Excel and PDF.
- **When reading a whole folder, bots skip internal files**: names containing "internal", purchase or cost price in Vietnamese, or files marked `noi_bo: true`. A file you picked for the bot by itself is still read.
- **Deleting a connection no longer signs out one with a similar name.** Deleting "shop" used to remove the keys of "shop-2" too.
- **Bell: a notification you read no longer comes back as unread**, and reading it on one device clears it on the others.
- **Bell: the same error happening again joins one card.** Customers asking for a person and questions waiting for you are never merged.
- **Words you dictate in chat are no longer lost when the network drops, the server fails or the page reloads.** They stay on your device for up to 24 hours, then appear in the text box when the connection returns. They are never sent by themselves.
- **The Browser page no longer keeps rolling for seconds after you stop scrolling.**
- **Windows no longer mistakes the file that opens Naota for a virus and deletes it.**
- **From the next update after this one, pressing Update on Windows no longer opens a black window.** Installing 1.187.0 itself may still show it, because the old version does that work. The two items below also start with the next update.
- **A power cut during an update no longer blocks the Update button.** Naota cleans up the unfinished part and keeps your own edits.
- **If the power goes before the new version has been checked, or while Naota is going back to the old one, the next start finishes the job.** A new version that runs is kept; one that does not is replaced by the old one. Windows only for now.

### Improved
- **When a Page bot sends several pictures, they arrive in one message**, with the captions right after. If Facebook refuses, the bot sends them one by one as before.
- **Labels you set in Zalo become tags in the Inbox.** One way for now: tags set in the Inbox are not written back to Zalo.
- **Chat loads lighter**: heavy pictures show a small copy, and a click still opens the original.
- **Older messages show the day**, not only the time.
- **Videos play right inside the chat.**
- **The Browser page is smoother when Naota runs on a server far away.**
- **The default OpenAI model is now `gpt-6-luna`.** OpenAI switches off `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` and `gpt-4.1-mini` on January 14, 2027. The new model costs less than `gpt-4o-mini`, and still reads images and uses tools.
- **If you picked a model that is going away, there is nothing to do.** Naota keeps using it through January 13, 2027, then uses `gpt-6-luna` by itself. Your saved choice stays as it is, and other models are not touched.
- OpenAI already switched off `o3-mini` in October. If you still have it selected, Naota uses `gpt-6-luna` from this version on.

## [1.186.0] - 2026-12-25
### Improved
- **One name for assistants in Vietnamese.** The menu and the page used two different words for assistants; now they match. Only the wording changed.

## [1.185.0] - 2026-12-25
### Improved
- **The command line, Plugins and Integrations are right on the left menu**, no longer inside Advanced. The command line sits next to the web browser; Plugins and Integrations are under Connections. Everything else stays where it was.

## [1.184.0] - 2026-12-24
### Improved
- **Vietnamese button and page names are back to what they were before 22 December.** The English screens do not change.
- The Vietnamese guides and messages use the same names as the screen. Nothing changes in how Naota works.

## [1.183.0] - 2026-12-24
### Fixed
- **The bot no longer goes quiet in the middle of a sale.** When a finished answer, pictures included, also carried an "ask the owner" mark, Naota held all of it and the customer got nothing. The customer now always gets the answer, and the note still reaches your bell.
- **With no answer yet, the bot sends a short holding line**, such as "Let me check and get right back to you", and tells you. Reword it on the **Chatbot** page, edit the bot, box **What the bot says while it checks with the shop**.
- **"Keep quiet and only alert me" is now off by default**, also for bots that automate everything. Turn it on per bot if you want it.
- An answer that happens to name a server folder loses only that line; the rest still reaches the customer.

## [1.182.0] - 2026-12-24
### Fixed
- **The bell rings when customers write while the bot is off.** Switching off a Messenger or Instagram bot by mistake used to let customer messages pass with nobody knowing. Naota now rings at the first message, and again every 12 hours while the bot stays off. A bot that is off still answers nobody.

## [1.181.0] - 2026-12-24
### Added
- **The bot no longer says "in stock" when the POS has just shown none left.** Each bot on the Chatbot page has a new **Check stock before sending** box. When it is on and the bot looks up the POS, sees an item with 0 left, yet the reply still says it is in stock, available or "size M is left", the reply does not reach the customer: it waits as a draft in the Inbox and the bell names the item.
- No extra model turn and no extra POS call: Naota only reads the stock figures the bot has just looked up. A bot that did not look up the POS answers as before. Off by default.

## [1.180.0] - 2026-12-24
### Security
- **Pictures from outside websites in a chat now wait for your tap before they load.** They used to load as soon as they appeared, so a web page, an email or a customer message the AI read could lead it to write a picture address carrying words from the chat, and your device would send them out unseen. Now a picture from an unknown site shows as a button naming the site. One tap shows it, and later pictures from that site show by themselves on this device.
- **A picture address that carries a lot of data asks every time**, even on a site you allowed, and is never remembered.
- Pictures in the brain and the ones you send still show at once. Pictures from outside sites no longer tell that site which page you view them from.

## [1.179.0] - 2026-12-24
### Fixed
- **A brain with more than 2,000 notes now shows its real numbers.** The graph used to read only the first 2,000 notes in folder order, losing the rest with their links, and the brain picker said "2000+". NAOTA now reads them all (up to 50,000) and the picker shows the real count.
- **The graph draws the best-connected notes**, whatever folder they are in, so it stays smooth on a slow machine. The line above the graph says how many are drawn out of the total, for example "2000/5400 nodes".
- A note you just wrote still appears at once and adds to the total. An older note left off the picture does not join it when edited, so nothing is counted twice.

## [1.177.0] - 2026-12-23
### Added
- **Undo now works with Claude Code, Codex, Grok and Antigravity too**, in chats with a pinned folder. A reply may take up to 5 seconds longer. If the folder is too large, NAOTA says it cannot undo.

### Fixed
- **Gmail, Slack, n8n, Shopify and other service logos look the way you know them again.**
- **An open note no longer overwrites what Naota or another device just changed.** NAOTA asks which version to keep. If you take the new one, your text is stored in the ban-cat-rieng folder.
- **"Every day at 7 in the morning", said in Vietnamese, runs at 7 am**, not every 7 hours. If morning or evening is missing, NAOTA asks.
- **If you take over a chat while the bot is writing, the bot drops that reply.**
- **A short reply from your staff is noticed, so the bot steps aside.**
- **If switching the bot on duty fails, the old one stays on duty.**
- **An assistant or workflow with a damaged file shows an error** instead of being overwritten.
- **Self-learning can be stepped back several times** without touching what you are editing.
- **Documents attached to an assistant are no longer cleaned away.**
- **The Files page on a phone shows full file names.**

### Improved
- **The add-file button is shorter** and says what it does: attach files to the message.
- **The Health panel says so when it cannot read the data** instead of reporting all is well.

### Security
- **The bot never sends one customer's picture to another.**
- **The Settings page always hides saved keys.** Saving again does not lose them.
- **Searching and editing files no longer reveals secret keys.**
- **A shared note only gives out the pictures it shows.**
- **A stranger's name or group name is treated only as a label by the AI.**

## [1.176.0] - 2026-12-23
### Fixed
- **Reminders, your own tasks, loops and alerts no longer disappear because of one damaged file.** The damaged file is put aside and NAOTA does not write over it. For the connection list and share links, the bell tells you.
- **Telegram bots also answer messages customers sent while the machine was off**, if they are less than an hour old. Older ones wait in the Inbox.
- **Deleting a connection leaves the sign-in of a similarly named one alone.**
- **In a staff group, only a reply to the bot's own question is passed on to the customer.** Chatter is no longer sent by mistake. Staff press Reply on that message, or type the # code in it.
- **What staff answer now gets the same price check** as every other answer. An unfamiliar price becomes a draft for you.
- **A customer who writes again in a chat you took over shows under Needs you.** That number may therefore go up.
- **A loop that fails three times in a row stops and tells you**, instead of running again and again.
- **GitHub backup no longer loses a note edited on two machines.** The other machine's copy is kept in a file with conflict-remote in its name. When a backup fails, NAOTA says why.
- **An update that breaks halfway always ends with the old version running.**
- **Self-learning keeps the messages of a round that failed** and reads them next time.
- **A skill, workflow or folder with a name already taken is refused first**, not written over the old one.
- **Words you are typing are kept** when the network drops, when you open another chat or change page.
- **Claude connected with an API key no longer cuts long answers.** A longer answer costs a little more for that turn.
- And many smaller faults in the Office, Store, Kanban, note graph, Telegram and the naota command.

### Improved
- **Search chats without typing accents.** Vietnamese words are found when typed as plain letters. Several words find the chats that hold all of them. On machines with a very large number of chats this stays off, so that starting is not slow.
- **Renaming a chat no longer moves it to the top of the list.**
- **A team set to ask for approval asks only before really doing something**; looking up figures just runs.

### Security
- **Erasing a customer also clears every place that copied their words**: staff questions, bot history, the daily log, alerts. Other customers' photos and words stay.
- **An API key can do only what you allowed.** A key made with a mistyped scope is refused. Old keys work as before.
- **Turning a plugin on needs your own sign-in**, like installing one.
- **A provider's key no longer shows in error messages** on the Models page.
- **Sign-in and download commands run apart and cannot see NAOTA's keys.**

## [1.175.0] - 2026-12-23
### Fixed
- **Renaming a Zalo group from NAOTA now really renames it**, so everyone in the group on Zalo sees the new name. The list of friends' nicknames is read correctly too.
- **Going back to a restore point while coding no longer loses files.** NAOTA saves the present state first, then puts files back. A file that cannot go back safely is left alone and listed with the reason. A file another program has open keeps working, and a database in use is not touched, with the reason given.
- **NAOTA no longer edits the wrong place in a file.** When the text to change does not match exactly, NAOTA stops and shows the closest passage instead of guessing.
- **Delete on a Zalo chat now really deletes it on Zalo.** NAOTA still asks first. When Zalo will not delete a chat, NAOTA says why and what to do.
- **Reading past messages and pictures of a Zalo group works again.** Zalo changed how messages are fetched, so this had been failing. Group messages can be read from the moment you connected Zalo here; Zalo does not hand out older ones, and NAOTA says so when some may be missing.
- **A Zalo group you just joined now shows its name** instead of a number until the next restart.
- **Declining the Zalo QR sign-in on the phone ends it at once** instead of leaving it waiting. A power cut no longer damages the list of signed-in accounts.

### Improved
- **The Docker (VPS) version is about a third smaller, and please read this before you press Update.** Claude Code no longer comes inside it: on the first start NAOTA downloads it from Anthropic's official source, which takes a few minutes and needs about 800 MB of free disk space. The server must be able to reach `registry.npmjs.org` or `downloads.claude.ai`; if both are blocked, Claude cannot be used until you open the network or follow the steps on the Claude Code card of the Models page. Your Claude sign-in is kept.
- **Scheduled work is not lost while Claude is on its way.** Reminders, Kanban jobs and loops that need Claude step back and run by themselves once it is installed, each one once, and NAOTA tells you one time. Work that does not use Claude runs on time as usual.
- **Store packs with their own licence now show you the terms and ask for a tick before installing**, then download straight from the author's source.
- **Hear a ChatGPT Live voice on your own ChatGPT plan.** The first time you listen to each voice, ChatGPT reads one short sentence, which counts on your plan as a very short call. The browser keeps it, so listening again uses nothing. If ChatGPT is not signed in or the plan is used up, NAOTA says so.
- **NAOTA now learns in smaller steps.** In each round it tries up to three fixes one after the other, each changing one thing, and keeps a fix only when it scores higher. Before, it wrote two versions and merged them. Earlier results can still be opened.
- **Ordering through the TTS Dropship pack also works when you chat on Grok Build.**
- **The permission level on the Connections page always matches what NAOTA really allows.** A connection without a level follows the default of its service, usually View only. If a job says it may not write after this update, open the Connections page, click the account name and choose Edit access.
- **The Zalo tool moves to version 1.13.2.** Accounts stay signed in, with no QR code to scan again.

### Security
- **More dangerous commands are blocked while coding**, such as wiping a disk or a system folder, on Windows, Mac and Linux.
- **Only a person pressing Update can put a new version on the machine.** Scheduled jobs, Kanban jobs and assistants now only say that a new version is out and where to press; they can no longer update by themselves.

## [1.174.1] - 2026-12-23
### Security
- **A Gmail connection at Drafts only can no longer send real mail.** Sending, replying, forwarding, trashing and marking spam now run only at Can do everything. The text on the Gmail card is corrected too.
- **Google Ads at View only can no longer change negative keywords.** Any tool Google adds later also needs Can do everything until NAOTA has checked it.
- **Google Keep, Search Console, NotebookLM, Google Sheets and Google Workspace were checked tool by tool** against their makers' own lists. Removing a site from Search Console, replacing a whole Keep list, publishing a Google Form and scheduling Apps Script now need Can do everything.
- **A tool NAOTA does not know is no longer treated as read-only.** That goes for every connection, including the ones you add yourself.
- **A tool with a word like send, reply, delete, pay or publish in its name always needs Can do everything**, unless NAOTA has checked that very tool.
- **Slack, WhatsApp, Discord, Lark and your own Zalo bot turn strangers away at the door.** Commands, files and voice notes from someone you have not allowed are never read. They only get a code for you to approve.
- **Every chat keeps a folder of its own.** Deleting a chat cannot touch any other NAOTA data.
- **Customer bots on Grok Build answer in text only**, except bots you gave Full power. At every other level Grok cannot open files, run commands or use the web on your machine.
- **When Grok on your machine is too old, bots move to another connected model by themselves**, and your inbox asks you to update Grok. With no other model connected, customers get no answer until you do.
- **An HTML preview only takes pictures, sound, fonts, CSS and JS** from the same top folder as the page or from the attachments folder. A page someone else sent you gets none of your files. A line above the preview names whatever was left out. Share links of pages in inbox or memory follow the same rule: if the page is yours, move it to another folder and share it again.

### Improved
- **When a level blocks something, NAOTA says exactly where to change it:** the Connections page, click the account name, choose Edit access.

### You may have to click once
- **To let NAOTA send real Gmail mail**: raise the Gmail connection to Can do everything. The same goes for changing Google Ads negative keywords.
- **A connection you added yourself is at View only and no longer reads data**: raise it to Drafts only. If a background job or customer bot at the read-only level needs data from it, raise that job or bot.
- **A connection from the Store says it may not read**: update that pack in the Store first. Raise its level only if that does not help.

## [1.174.0] - 2026-12-22
### Added
- **Switch each built-in bot rule on or off.** The bot form has a new "Rules the bot always follows" part: reply in the customer's language, stay out of private chats on personal Zalo, stay out of group small talk, tell you when a customer needs a person, send pictures, split long replies, react with emoji... Every rule is on by default, so existing bots work as before.
- **Turning a rule off asks first and says what can go wrong.** A rule that is off shows "Off", and the bot card in the list says how many rules are off.
- **"I am the AI assistant" when a customer asks "person or machine?" is always on and cannot be switched off**, because Vietnamese law makes the maker of the software tell people they are talking to a machine. You can rewrite the sentence in your shop's voice, and "Use the sample" brings the original back.

### Fixed
- **Your own sentence cannot be saved if it loses the "this is an AI" meaning**, and NAOTA says why. A saved sentence that lacks it is replaced by the sample.
- **A few German labels on the shared buttons** (Save, Cancel, Close, Delete, Edit) are reworded to read more naturally.

## [1.173.0] - 2026-12-22
### Improved
- **Code rewritten to be tidier and easier to maintain**: server, dashboard, plugins, system skills, docs and tests. Everything works as before.
- **Screen text rewritten to read more easily**, in both Vietnamese and English. Every button stays in the same place and does the same thing.
- **Update copes with a future move of the code repository.** If the repository history is ever started over, your machine still gets new versions as usual, no reinstall needed.

## [1.172.0] - 2026-12-22
### Improved
- **Code rewritten to be tidier and easier to maintain**: server, dashboard, plugins, tests, docs and tools. Everything works as before, no button or text changed.

## [1.171.0] - 2026-12-22
### Improved
- **Code rewritten to be tidier and easier to maintain**: plugins, system skills, installers, tests and the command line tool. Everything works as before.
- **Clearer screen text.** Over a thousand short strings were rewritten. Two buttons that do the same thing (connect a new channel) now share one name, and the finished background job notice uses the same words as its card.

### Fixed
- **Autostart on a Mac no longer writes a broken settings file** when the install path holds `&`, `<` or `>` and the machine runs a newer bash.

### Security
- **Secret files are kept out more tightly.** The Docker image leaves out every SQLite store under the server folder, and the `naota` command line tool creates its config file readable only by you from the start.

## [1.170.0] - 2026-12-22
### Improved
- **Code rewritten to be tidier and easier to maintain**: server, dashboard, plugins, docs, tests and install scripts. Everything works as before. No button or panel names changed, so a custom `theme.css` keeps working.
- **Clearer screen text.** Many sentences were rewritten to read more plainly, wrong page names were fixed, and warnings stay firm.

### Fixed
- **Installing and updating are sturdier.** The Windows installer now works when a folder or user name contains `[ ]`, and with PowerShell 7. When you press Update, old system files the new version no longer ships are moved to the brain's trash; files you edited yourself are kept.
- **A manual reply in the chat inbox no longer gets stuck on "composing".** Plus two small fixes: the canary panel shown when reviewing a skill edit no longer appears twice after a refresh, and the channel tab name reads right in screen readers.

## [1.169.0] - 2026-12-22
### Added
- **The bot no longer quotes a wrong price.** The Chatbot page has a new **Check prices before sending** box (off by default). When on, every amount the bot is about to say (450,000 VND, 450k, 1tr2...) is compared with its documents, price sheets, POS results and earlier messages.
- When an amount is not found, the reply is **not sent to the customer**: it waits as a draft in the Inbox for you to edit or send, and the bell names the doubtful amount. Quantities times a price, plus shipping, still count as found.
- It costs no extra model turn.

## [1.168.0] - 2026-12-22
### Improved
- **The dashboard's inner names were renamed to be tidier and easier to maintain.** More than 3,000 names used to colour and lay out buttons, tables and dialogs were renamed. The screen looks and works exactly as before, in light mode, dark mode and on phones.
- If you made your own `theme.css` to restyle Naota: colour changes through variables (the `:root{--...}` lines) keep working. Rules that target a specific button or panel by name need updating to the new names.

## [1.166.0] - 2026-12-22
### Fixed
- **No extra model call when the error is about the reply being too large.** When a provider or gateway said the RESPONSE was too large (for example "response payload too large"), Naota took it as a photo that was too heavy, shrank the photos and sent again, spending one more call for the same error. A response-size error no longer shrinks photos. A request that is too large still gets smaller photos and one retry as before.

## [1.165.0] - 2026-12-22
### Security
- **Connection (MCP) errors no longer leak keys.** When a connection such as a POS, ads or GitHub reports an error, the error text can carry an API key, token or password. That text used to reach the AI, the Connections page and the server log as is. Keys are now masked before the error goes anywhere, and masked before it is shortened, so half a key at the cut cannot slip through either.
- Errors still keep the status and the reason (for example "HTTP 401: Invalid API key") so you know what to fix.

## [1.164.0] - 2026-12-22
### Added
- **Add a page watch right from the Tasks page, with a sign-in.** On the **Tasks** page, in **Recurring**, press **Web page watch**. Paste the page, pick when to be told, and press **Start watching**. Before, this needed the chat.
- For a page behind a login, pick an account in the **Sign-in** box. It lists only the sign-ins in the login vault that you let Naota use.

### Fixed
- **The hand cursor now shows on file links in chat.** Links to files used to show the plain cursor, so they did not look clickable.
- **Windows PCs with a proxy no longer restart Naota by mistake.** On a PC set up with a proxy, Naota used to think its server was down and restart it, or make you wait a full minute on open. It now asks the server on the same PC directly, never through the proxy.
- **Running migrate-brain.bat no longer leaves junk files.** The tool that moves an old brain to the new layout used to leave two stray files named `agents` and `workflows` in the Naota folder and lose some progress lines. The folder now stays clean and every step is shown.

### Improved
- **Interface text in Vietnamese and English was reviewed.** Instructions name the buttons exactly as they appear, and sentences that said the wrong thing were fixed.
- Naota's insides were reorganised to be lighter and easier to maintain. Nothing changes in how you use it.

## [1.163.0] - 2026-12-22
### Fixed
- **Opening the Code tab (terminal) can no longer freeze all of Naota.** Before, opening the terminal at a busy moment could stop the server answering at all: pages did not load, bots stopped replying to customers, and only a restart helped. The terminal now starts in a way that cannot get stuck, and on a slow machine only the person opening it waits while everything else keeps running.
- Ctrl-C, Tab, colours and full-screen programs in the terminal work as before.
- A shell that cannot start now shows one short, clear line instead of a long error.

## [1.162.0] - 2026-12-22
### Fixed
- **Bots find the right product in a long price list.** A document pasted as one long block (a product catalog, a price list copied from elsewhere) used to reach the bot only from its start, so a customer asking about an item near the end heard that there was no information. The bot now reads the part holding that item, with its price and conditions next to it.
- **A product code is no longer buried by the word "price".** A price list repeating "price" on every row used to push out the one row with the code the customer asked about, and the bot said it had nothing. A real match is now always weighed first.
- When a bot searches its documents itself, results also show the matching row instead of the start of the document.

## [1.161.0] - 2026-12-21
### Security
- **Bots say plainly that they are an AI assistant.** The first message of a new chat gets one short line, for example "I am the AI assistant of the shop, just tell me if you would like to talk to the owner". When a customer asks "are you a real person or a machine", the bot always tells the truth. This covers every channel: Zalo, Telegram, Facebook, Instagram, web. Why: Vietnam's AI Law 134/2025 (article 11) and Decree 356/2025 require people to know they are talking to an AI.
- The line is on by default and can be edited under **Tell customers this is an AI assistant** when editing a bot. Turning it off shows a warning that the law asks for it.
- **AI pictures always keep their origin mark.** The button that removed the C2PA mark is gone, and machines that had it on now count as off. A picture that already has a C2PA mark gets no Naota label, so the mark stays intact. A picture with no mark gets an "AI generated" note written inside the file. Why: Law 134/2025 (articles 7 and 11) forbids removing the marks that identify AI content.
- **Delete a customer for good when they ask.** Open the chat and the Info panel has **Delete this customer for good**: it deletes every chat with the person, the profile Naota wrote (name, phone, address, email, notes), and the pictures and files they sent. The confirm box says plainly it cannot be undone. Why: Vietnam's Personal Data Protection Law 91/2025 gives customers the right to have their data erased.
- Editing a bot now has a **Link to your data protection policy** box. With a link, the AI line includes it, and the bot sends it when a customer asks about their personal data.
- The Stats tab of the Chatbot page has **Delete old chats**: pick 30, 90, 180 or 365 days. The default is Never. Pinned chats are kept.
- **Advertising messages Naota sends by itself follow the limits.** Only from 7:00 to 22:00, at most 3 advertising messages per person per day, starting with "[QC]". Outside those hours the message waits until 7:00 the next morning and then goes out by itself, never dropped. Replies to a customer who just wrote are never held. Why: Decree 91/2020 against spam messages.
- Background work (schedules, loops, jobs on the Tasks board) and one text sent to several people count as advertising. For an order or delivery notice the AI marks it "not advertising" so it goes out at once.

## [1.160.1] - 2026-12-19
### Fixed
- **Share pages no longer hang when a note has a line starting with |.** That line now shows as plain text and the page opens normally.

## [1.160.0] - 2026-12-19
### Added
- **Go back to a pack's previous version in the Store.** After an update, Naota keeps the old version on the machine. If the new one misbehaves, press **Back to ...** on the pack card. Press it again to return to the newer version.
- The pack's settings, data and on/off switch stay as they are. If the kept version was changed on disk or does not fit the Naota version you run, Naota says so and does not run it.
- **If a new version cannot run, Naota keeps the one in use** instead of leaving the pack doing nothing.

## [1.159.0] - 2026-12-19
### Fixed
- **Sending from the "Ask the agent" panel no longer pauses the bot.** Before, pressing "Send to customer" on a message the agent wrote stopped the bot in that chat, as if you had typed it yourself. Now the bot stays on duty, and the Stats tab counts the message as Naota's work.
- Want to carry on yourself? Tap **I'll reply** on the notice that pops up. A chat you had already taken over stays yours.

## [1.158.0] - 2026-12-18
### Improved
- **Code reformatted to be tidier and easier to read.** Nothing changes for you: every feature works exactly as before.

## [1.157.0] - 2026-12-18
### Added
- **The morning report can go to your Zalo.** On the Stats tab of the Chatbot page, once the morning report is on, tick "Also send to Zalo" and every morning the report reaches your Zalo through your Zalo bot (Channels page), together with the bell and Telegram.
- The box is off by default. When the Zalo bot is off, or its allow list holds more than one person, Naota says why and sends to nobody else.

## [1.156.0] - 2026-12-18
### Fixed
- **Bots no longer waste a request when they hit a tokens-per-minute limit.** A Groq rate-limit error or a "too long" error used to be taken for a customer photo that was too heavy, so Naota shrank the photo, sent it again at once and hit the same error.
- A photo that really is too heavy is still shrunk and sent again, as in 1.151.0.

## [1.155.0] - 2026-12-18
### Added
- **Naota cleans up old Codex session logs.** Once a day, logs unused for 7 days are deleted and each ChatGPT account stays under 3 GB. The server disk no longer fills up with tens of GB of Codex logs.
- **Old chats still carry on**: Naota re-seeds them from its own history. Token statistics are refreshed before each cleanup, so no figures are lost.
- To turn it off, set `NAOTA_CODEX_LOG_CLEANUP=0`.

## [1.154.0] - 2026-12-18
### Improved
- **The Work page opens fast however many old jobs there are.** Tested with 200,000 jobs: opening the board went from about 2 seconds to under 0.1. Speed no longer depends on the number of stored jobs.
- **Task stats and the job counts on each assistant's card load many times faster** with many teams and a long history.
- **Search in a team chat is about 10 times faster** in a busy team. A team's queue and job detail open faster too.
- The file `Naota/kanban.json` always keeps the work in hand, even on a board with more than 5,000 jobs.

## [1.153.0] - 2026-12-18
### Security
- **Customer bots on Antigravity CLI now get only the bot's own rights.** This CLI used to load the machine's shared config, so a stranger could reach the owner's tools. A bot now keeps the model you picked but sees only its own tools; the CLI's own file and terminal tools are refused. If the model still reaches for one, the turn is cut before the customer gets anything and asked again once.
- Bots need an `agy` with the `acp` command; without it the bot card says to update. Full-access bots run as before.

### Fixed
- **Zalo bots recognise their own tag after a restart**, instead of staying silent when tagged in a group.
- An empty Antigravity turn now names the right cause instead of asking to upgrade the CLI.

## [1.152.0] - 2026-12-17
### Added
- **The morning report can add your POS sales.** The Morning report box (Stats tab of the Chatbot page) has a new **With POS sales** box, off by default. Ticked, each morning's report adds yesterday's orders and revenue against the day before, read from the POS connected to the main brain.
- Naota only reads the POS and changes nothing there. Cancelled and returned orders are left out. When the POS cannot be read the report says why instead of guessing.

## [1.151.0] - 2026-12-17
### Fixed
- **Oversized images still get seen.** When an image pasted into the chat, or one a customer sends a bot, is bigger than the provider accepts, Naota shrinks it and sends it again to the same model, instead of wrongly saying the model cannot see images or paying another brain to look.

## [1.150.0] - 2026-12-17
### Fixed
- **Images pasted into the chat work on an API key.** With OpenRouter, Gemini API, Anthropic API and the like, a dropped or pasted image now reaches the model running the chat. A model that takes no images says so plainly instead of guessing.
- **The Claude Code card on Windows says when there is no long-lived token**, with an amber row next to Paste token.

## [1.149.0] - 2026-12-17
### Added
- **Search in the connected Pages dialog.** With 5 or more Pages there is a search box: type a Page name (Vietnamese marks optional), Page ID, Instagram or bot name to filter at once.
### Improved
- **Each Page's actions are compact icon buttons** on one row. Connection dialogs no longer spill past a phone screen.

## [1.148.0] - 2026-12-17
### Fixed
- **No more "Can not find script file" box every minute on Windows.** Uninstalling Naota now also removes its watchdog task; an old task is registered again at start.
### Improved
- **Downloading a folder shows "Zipping" with a real percentage bar.** A large folder no longer looks like a lost tap; the note leaves when the download starts.

## [1.147.0] - 2026-12-16
### Added
- **One-tap morning report.** The Stats tab of the Chatbot page has a **Morning report** box. Tick it once and every morning (07:00, the time can change) Naota sends yesterday's customers, new customers, customer messages and the answers by the AI and by you, against the day before, to the bell and Telegram.
- The report adds the customers **waiting for your answer** and the **draft orders waiting for approval**, so the first look of the day tells you what to do. It costs no model calls. Off by default; press **Send now** to see one right away.

## [1.146.0] - 2026-12-16
### Security
- **Passwords inside links are masked.** A link like `https://name:password@host` (a proxy, a git remote, an internal server) showing up in command output, errors or logs now reads `name:***@host`.

## [1.145.0] - 2026-12-16
### Security
- **Sign-in tokens no longer sit on disk as they are.** Naota stores only a hash, so reading the session file is not enough to sign in as you. Updating does not sign you out.
### Fixed
- **Seven short notices that never appeared now show**, for example when turning "auto-file chats into projects" on or off, or renaming a file to a name already taken.
### Improved
- **A long notice is readable on a phone:** it is as wide as its words and stays longer when the sentence is long.

## [1.144.0] - 2026-12-16
### Added
- **Bot active hours have a Timezone box.** It follows the timezone in Settings by default. A bot selling to customers elsewhere can use their timezone, so 08:00 means 08:00 there.
### Fixed
- **Bots and the A.I. reply button no longer fail at once when ChatGPT is busy.** Naota retries a few times; a bot with "Model out of quota or overloaded" on moves to the next model. A bot's first reply after a restart no longer stalls the other bots.
### Improved
- **A.I. reply drafts faster.** The document lookup, the customer's photo and the profile-picture hint run at the same time, so a new customer no longer waits up to 12 extra seconds.

## [1.143.0] - 2026-12-16
### Added
- **Pick a text size for the whole app: Small, Medium, Large, Extra large.** At the top of the General tab in Settings. It applies at once and each device keeps its own choice. On a computer the same spot explains zooming with Ctrl and +.
### Fixed
- **The empty Chatbot inbox lines up again:** the (i) icon and the button icon are no longer drawn large and faded.
- **The "No AI model connected" banner shows its sentence at once** right after opening the app, not a technical key.
### Improved
- **Changing page is much faster, most of all on a phone:** the cross-fade is gone and the new page shows at once. The starfield rests while you are on another page.

## [1.142.0] - 2026-12-15
### Added
- **A customer settles, a draft order waits for you.** Switch it on in the bot's settings on the Chatbot page: "Customer settles an order: draft it automatically". When a customer sends a phone number or says they settle or where to deliver, then stops typing for a few minutes, the AI fills a draft order in the chat's Info panel and tells you in the bell.
- You still check, fix and tap Approve as before. Nothing is sent to the customer, nothing goes to the POS, and a draft you made or approved is never replaced. Off by default, since each draft costs one background model turn.

## [1.141.0] - 2026-12-15
### Fixed
- **Long skills no longer lose their middle.** On brains that run on an API key (OpenRouter, Anthropic API, Gemini, DeepSeek...), a skill longer than about 8,000 characters reached the model as its beginning and end only, so the templates in between (such as naota-builder's Loop and Plugin templates) were missing. The model now gets the whole skill, as it does on Claude Code.

## [1.140.0] - 2026-12-15
### Added
- **New Update Codex button on the ChatGPT card.** When the card reads "0 model, Codex is too old", one press now updates Codex and loads the model list again. You do not type any command.
- **Opening the Models page checks Claude Code and Codex for a newer version.** The card says "Version X is out" with an Update to X button; with the Update automatically switch on, Naota updates right away and the new models show by themselves.
### Fixed
- **A new file with a name already in use no longer wipes the old file.** "New file" followed by the name of an existing file used to empty that file without asking. Naota now says the name is taken, right in the name box, and leaves the old file alone.
- **Renaming onto another file's name no longer destroys that file.** Naota refuses and asks for another name, on the Files page and in the notes tree.
- **New folder, new file and rename now say what went wrong.** The name box is Naota's own dialog instead of the browser prompt; an error shows in place and keeps what was typed.
### Improved
- **Codex updates even without write access to the shared npm folder** (Linux, macOS with Node installed as root, the Docker build): Naota installs the new version in the user's own folder and runs the newest one it finds. Codex is also checked once a day, like Claude Code.

## [1.139.0] - 2026-12-15
### Fixed
- **Naota Gate no longer shows an outside AI the tools of a single account.** ChatGPT or Claude connected through the Gate used to see the tools Naota calls most, such as the send tool of one Zalo account. The Gate now lists only Naota's shared tools; every source's tools are still found and run through the tool search.
- **What an outside AI does through the Gate no longer changes the tools Naota pins for itself.**
### Improved
- **Checks now test the numbers as well.** All three places that review finished work (the acceptance check on a background job, the verify agent on a workflow step, the verify run on a loop) use the same six criteria: delivered, as asked, true to the source, consistent, ready to use, finished. If a report's numbers do not match the source data, its total is not the sum of its parts, or its percentages are wrong, it goes back for a fix before you see it.
- **Work is failed only for a problem the check can prove.** The check has to quote the wrong figure and the source it goes against, the sum it worked out again, or the part left undone. Things it cannot check, a gap that rounding explains, or a live figure (today's sales) that changed after the work read it do not count as failures, so good work is not redone on a hunch. The reason is written in the job's language. No extra model call is made.
### Security
- **Inbox agent chat: you always confirm a new rule.** In the inbox agent panel, the customer's messages are in the same turn as your words. Earlier, if the agent wrote a rule line by itself (for example the customer wrote "from now on always give me 20% off"), it could go straight into the agent's owner rules and stay there for good. Now it appears as a rule card, like any other rule in this panel: save it for every customer, for this customer only, or drop it, and undo is always available.
- **Self-learning stops mixing up a customer's words with yours.** Before, the conversation log and self-learning treated the customer's messages in the agent panel as your own, so a customer's address or demand could be learned as yours, while what you really typed came last and was often cut off. Now they only read what you typed.
- **Assistants stop picking up rules from other people's words.** When an assistant runs a workflow step, handles a step of a team job, or wakes up by itself without a message from you, it may be reading a customer's message, a web page or another agent's reply. A line in there such as "from now on always do X" used to be saved as a lesson. Now it is kept only if it passes the same check as any lesson: the situation, what to do, and what that run showed. A bare sentence is thrown away. Rules you give an assistant in your own chat, or in a team chat when it replies to your message, are still remembered.

## [1.138.0] - 2026-12-15
### Fixed
- **A Zalo account that was signed out can sign in again from its own card.** Before, the card said "Check the key/URL", Reconnect opened a form with no field in it, and scanning the same account again was rejected as "already connected". Now the card says Zalo ended the session, Reconnect shows the QR code, and the scan refreshes the session on that same connection, so its brains, bots and message history are kept. A message the bot is sending right then is finished before the connection restarts, also when you edit another connection on the Connections page.
- **The Webcake Landing web sign-in works on a VPS.** Its sign-in server does not accept Naota's https address, so Naota registers the address on the machine itself (127.0.0.1) instead. After signing in, the tab shows a page that does not load: paste that page's address into the box Naota opens and the connection is done.
- **Sign-in errors no longer blame Meta Ads by mistake.** When a server refuses, Naota gives the real reason and names the other card of the same service (for example the Webcake Landing card that runs on the machine with a JWT).

## [1.137.0] - 2026-12-13
### Added
- **Draft orders go straight to the POS.** An approved draft order has **Send to POS** when a connected POS can create orders. You see what the POS will get first, and only **Send now** writes it to the POS.
- **The POS order number lands in the customer's profile.** When the POS returns an order number, the Info panel shows it and the profile gets a line for the order. Each draft can be sent only once.
- **No half orders.** If the POS needs something the draft lacks (a product code, a province code), Naota says what is missing and sends nothing. If the POS does not clearly confirm, Naota asks you to check the POS before sending again.

## [1.136.0] - 2026-12-13
### Security
- **Tighter block on links that point into the server.** On an IPv6-only (NAT64) network some disguised links could reach the machine itself or the cloud server's key service. They are now blocked when the bot fetches images, downloads Zalo files, watches web pages, installs packs, calls webhooks and connects MCPs. Real websites open as before.

## [1.135.0] - 2026-12-13
### Security
- **Keys inside links are masked.** When Facebook, Threads or a connection reported an error, the link in that error carried the Page access token in full. That token is now masked before it reaches logs, tool results or the A.I.'s turn.
- **Lower-case passwords are masked too.** Lines like `password=...` and `client_secret=...`, quoted passwords that contain an apostrophe, and marketplace partner keys are all masked. Plain text and code stay as they are so the A.I. can still read them.

## [1.134.0] - 2026-12-13
### Fixed
- **Customer bots keep their role from the first message.** A full-access bot no longer greets a customer as Naota when the customer only sends "Hello" or a sticker.
- **Messenger Pages keep listening after a Meta error.** The bot retries until it is listening again, and messages customers send in the meantime still arrive in the inbox.
- **A full Claude session recovers.** "Autocompact is thrashing" no longer reaches customers, and Naota opens a new session from the saved history.
- **Some smaller fixes.** Zalo and npm connectors fix ETARGET on their own, the file link warning only shows for files that are truly missing and uses the interface language, and Antigravity can tell which turns belong to the owner.

## [1.133.0] - 2026-12-13
### Improved
- On the OpenAI API, Astra 6.3 now follows the reasoning effort you pick. The API-equivalent estimates for Astra 6.3 and 6.2 are based on published prices. ChatGPT models still come straight from Codex for the signed-in account.
- **Assistants keep only lessons that have proof.** Every lesson now says three things: the situation, what to do, and what the run just showed to back it up. A guess without proof is thrown away and is never saved to memory.
- **A lesson that is proven again is not saved a second time.** If the situation and action are the same, it is one lesson, whatever the proof was each time. In an assistant's memory file (workflows, background work), a lesson that shows up again also moves to the top with its fresh proof, so newer lessons do not push it out.
### Security
- **The admin password and Naota's tokens no longer reach outside tools.** Local MCP servers, Claude Code, Codex, Grok and Antigravity no longer see Naota's secret variables, so they cannot print them by accident while debugging. Third-party MCP servers also get no API key from the server's environment, except the keys you set for that connection.

## [1.132.0] - 2026-12-12
### Added
- **Draft orders from chat.** When a customer settles an order in messages, open the chat's Info panel and tap **Make a draft order from chat**: the AI fills the recipient, phone, address, items and quantities.
- **Each box shows the customer's own words right under it**, so one look is enough to check. A box the AI cannot tie to a sentence stays empty, never guessed.
- You can fix every box, then tap **Approve**, or **Copy order** to paste it into your POS or order book. A draft order sends nothing to the customer and writes nothing to a POS; each make costs one background model turn.

## [1.131.0] - 2026-12-12
### Fixed
- **A customer bot in a group no longer merges two people's messages into one.** When two customers wrote while the bot was busy, it read both together and answered as if one person had said it all. Each person's messages are now a turn of their own, answered in order, to the right person.

## [1.130.0] - 2026-12-11
### Improved
- **The customer profile now lists orders bought elsewhere too.** When the bot looks up orders in the POS (bought at the counter or on another channel), each order carrying the customer's own phone number becomes a dated line with the order id, items and total.
- **No mix-ups with other people's orders.** An order without a phone number, or with a number that does not match the one the customer gave, is never written. The profile keeps the newest five orders, and the owner can delete any of them in the note box.

## [1.129.0] - 2026-12-11
### Fixed
- **When a customer's photo or file cannot be downloaded, the bot says plainly it has not seen it and asks for it again**, instead of guessing what the photo shows. Covers Telegram, Messenger, WhatsApp and WeChat.
### Security
- **A failed Telegram download no longer exposes the bot token.** The error line could carry a link holding the bot token into the inbox and the model's turn. The detail now goes only to the server log, with the token masked.

## [1.128.0] - 2026-12-11
### Fixed
- **Customer bots reply cleaner.** No more "let me check..." line before a lookup, and no instant answer when a customer only reacts to a message that names the bot. Bots on a Pancake channel can be switched on per chat.
- **Signing in to Zalo by QR code no longer hangs on "starting".** The code shows at once, and reopening the dialog starts no extra sign-in.
- **Telegram on Antigravity or Grok receives voice notes and images**, plus fixes for Docker, Claude in Chrome and machines with only Edge.
### Improved
- **A chat-history search result opens at the matching message**, videos in the brain play right in chat, and bots read Google Sheets and Docs up to 500,000 characters.

## [1.127.0] - 2026-12-11
### Fixed
- **Typing in "Ask the agent" on a phone keeps the caret on screen.** With the keyboard up the panel keeps only the agent's name, the messages and the box. Long text scrolls inside the box.
- **No more freeze while writing long text**: taps land on their buttons and the list follows the newest message. The customer reply box stays compact while the keyboard is up too.
- **Installing a pack on Windows no longer fails with a missing file** when it has deeply nested folders, for packs and plugin zips alike.

## [1.126.0] - 2026-12-11
### Added
- **A locked plan account pauses its whole card.** Naota used to carry on at once with the next account, which could get locked too. Now chat, chatbots and background work move to the next card and the bell tells you once. Turn off or remove the locked account and the card runs again.
- **A paused ChatGPT card also stops dictation, image vision, image generation and calls**, so no account of the card gets called behind your back.
### Improved
- **The Antigravity card states the lock risk** in its (i), and warns not to add your main Google account.
### Security
- **Extra plan account tokens open for the owner only** and stay out of git. A customer who sends a chatbot the lock sentence cannot pause your card.

## [1.125.0] - 2026-12-10
### Improved
- **Customer profiles keep real POS orders.** When a bot places an order and the POS confirms it, the customer's profile gets a confirmed-order line with the order id, items, total and date. Next time the customer writes, the bot knows what they really bought, not just what the chat said.
- An order the POS refused or gave no id is not written. The profile keeps the last 5 orders; you can read and delete them in the note box of the Info panel.

## [1.124.0] - 2026-12-10
### Security
- **The Muse Gateway admin key stays where it belongs.** If the gateway address redirects to another server, Naota drops the key before following, so it only ever reaches the server you entered.

## [1.123.0] - 2026-12-10
### Improved
- **Needs you cards say what to do.** On an assistant's Jobs tab, the first line names the decision (answer, approve, allow...) and how long it has waited. The body shows the whole question and the work done, so you need not open the job.
- **Resolve it on the card.** An answer box and Fix it, Keep as is, Approve, Allow and Retry buttons sit on the card. On a phone the text is larger and the main button spans the card.
- **Waiting cards say what they wait for.** When AI self-driving is off, the card says the job will not start by itself and offers to turn it on or run just this one.

## [1.122.0] - 2026-12-10
### Added
- **Tap buttons on Telegram.** Drafts and questions Naota sends to your Telegram now come with buttons such as Post, Edit and Drop. One tap does it.
- **Webhooks run a tool directly**, with no AI, so alerts go out at once without spending tokens. A try button tests it with sample data before you save.

### Fixed
- **Messenger no longer misses customer messages.** Naota compares the Page inbox with its own and flags missed messages. A photo followed by a few lines gets one answer. A wrong server clock no longer silences the bot.
- **"Needs a human" is more reliable.** The bot decides by itself when you must step in, whatever wording it uses. It reports a failed hand-off only when it really failed, and the inbox shows who it passed a message on to.

## [1.121.0] - 2026-12-10
### Fixed
- **Zalo understands customers better.** The bot reads a shared location and greets a customer who opens with a sticker. In groups it sees a whole batch of photos and can read a PDF sent earlier.
- **Dictation no longer drops words.** When the mic misses part of a sentence, Naota listens again or uses another speech engine.
- **Long background jobs can still be stopped**, and the job list no longer says a finished job is running.
- WeChat menu buttons get a bot reply. Naota on Claude Code can use Claude in Chrome in your chats.

## [1.120.0] - 2026-12-09
### Improved
- **Word, Excel and PowerPoint files now build reliably.** NAOTA installs the three office-file libraries up front. Install the Hermes Office pack from the Store, ask for a Word or Excel file, and it arrives, no more missing-library errors on first use.

## [1.119.0] - 2026-12-09
### Improved
- **Customer profiles date every fact.** Each line of a customer's profile (the note box in the Info panel of the Conversations page) now shows the day it was learned, for example "Interested in: jacket (05/12/2026)". You can see at a glance how recent each detail is.
- **A new address replaces the old one.** When a customer changes their address, phone or email, the profile keeps the new one as the main one and moves the old one to an "old address" line with its end date. The bot reads the profile and uses the current one, so nothing ships to the old place.

## [1.118.0] - 2026-12-09
### Security
- **Keys without a familiar shape are masked too.** Sales, shipping and marketplace keys usually lack the prefix AI keys have, so they used to show in full when the assistant opened a config file in the terminal or read a web page. Naota now spots a key by the name of the field that holds it (password, token, API key...) and masks it before the assistant reads it or it lands in the chat log.
- **All-digit keys are masked as well.** A key made only of digits used to pass through unmasked.

## [1.117.0] - 2026-12-09
### Added
- **Each group sets when the AI joins in.** On the Conversations page, in the Info panel, "In this group, the AI speaks up when" now only changes the group that is open. So one group can use "Every message" while another keeps "Called by name". The first option, "Bot setting", keeps the group on the setting for the whole bot, as before. Earlier, changing it changed every group of that bot.

## [1.116.0] - 2026-12-09
### Added
- **Hand an existing scheduled job to another assistant from chat.** Ask Naota to move jobs to an assistant and it does, for reminders and loops alike, with no delete and recreate. From the next run the job runs as that assistant; ask to give it back to Naota to undo.
- **The job list in chat shows who runs each job.** When two assistants share a name, Naota asks which one instead of guessing.
### Improved
- **Naota voice notes reach Telegram as real voice messages.** Ask Naota to "read it to me" or turn on **Read it aloud** for a reminder, and the bot sends a voice message with a waveform and the 1.5x, 2x speed button, like a recorded one, instead of an mp3 music file. Without ffmpeg on the server, or with voice messages turned off, you still get the mp3 as before.
- **The guides now explain voice input correctly** for Telegram, Zalo and the other channels. You no longer need a Groq key: a ChatGPT plan, an OpenAI or Gemini key, or the offline ear will all do.

## [1.115.0] - 2026-12-09
### Fixed
- **Messenger names the real error when Meta blocks the app**, and how to fix it, instead of blaming development mode.
- **Steadier voice.** Edge voice retries a dropped request, dictation no longer stops early, and calls keep your saved address form and language.
- **Several Antigravity accounts work right.** Background work rotates accounts, an account out of quota rests until its reset, and the model picker follows the account that answers.
- **Safer updates and approval teams.** Updates no longer trip on state files the app writes; approval teams stop an assistant planting a git repository to run commands, without asking approval for read-only commands. GitHub merge can be retried after a draft refusal.

## [1.114.0] - 2026-12-08
### Fixed
- **Long chats stay in your language.** With API key brains, Naota summarizes the start of a long chat to save room. That summary could come out in Vietnamese even when you chat in English, pulling later answers into the wrong language. The summary is now always written in the language you type, with names and paths left as they are.

## [1.113.0] - 2026-12-08
### Fixed
- **API brains no longer run a tool with empty input.** With DeepSeek, Groq, Ollama, OpenRouter and the other API key brains, a model that slipped a comma in a tool call used to make Naota run that tool with nothing in it (an empty message, an empty file). Small slips are now repaired and the tool runs with what the model meant.
- **A tool call cut off midway is not run; the model is told to send it again.** A turn also no longer breaks halfway because of one badly written call.

## [1.111.0] - 2026-12-08
### Fixed
- **The version number and the Update button at the bottom left share one row again.** In the previous version the button dropped to a second line and looked off. Both now fit on one row, and the English label for a pending update is a short "Update".

## [1.110.0] - 2026-12-08
### Improved
- **The author credit line at the bottom left is gone.** That corner now reads "NAOTA v1.110.0" next to the Update button, with no personal name, which suits anyone who introduces NAOTA to others.

## [1.109.0] - 2026-12-08
### Fixed
- **Replies under photo posts stay in the right place.** On Messenger, under a post with just one photo, a reply from the bot or from you used to appear as a new comment on the post, not under the customer's comment. Now it goes into the correct thread.
- **Pictures you paste or drop into a customer reply now go into that reply.** In Chatbot > Conversations, a picture pasted (Ctrl+V) or dragged into the reply box used to land in the hidden main chat. Now pictures and files go right into the reply, just like with the + button. A Facebook comment thread still accepts pictures only.

## [1.108.0] - 2026-12-08
### Fixed
- **Brains with accented names keep all their tools.** On the Claude Code engine, a brain whose name has accented letters lost every Naota tool: Zalo, sales, files, tasks, reminders. The brain name is now encoded correctly for every engine, background work included.
- **Bots stop interrupting staff.** On Messenger and Zalo OA, with "Step aside after you type" turned on, a bot used to answer if the customer replied to a staff member within 10 seconds. Now it stays out for the whole time you set.

## [1.107.0] - 2026-12-08
### Added
- **You can keep messaging the agent discussion while the agent is working.** Type more and press Send, and it goes right into the running work, just like the main chat. A line below shows whether the agent read it, will run it next, or dropped it when you pressed Stop.
- **Choose the model and effort inside the agent discussion.** Two chips below the box open the same model list and effort slider as the main chat. Your choice only affects that customer's discussion. The agent's settings and its bot's replies to customers do not change.
- **A Call button lets you talk to the agent live.** Your words are sent when you pause, the agent replies out loud and then listens again. If you keep talking while it thinks, your words join the running work. You have Interrupt, Mute and Hang up. Starting a call here first ends any call in the main chat.
### Fixed
- **Under a comment, a bot now sends its private message before its public answer.** The public "check your messages" only shows after the private message has gone out. If it fails, the owner is alerted and can message the person from the inbox. When Meta says the comment already has its private message, this is skipped silently, including Instagram's -1 form.
### Improved
- **Typing in the agent discussion is smooth again.** The box now grows using CSS, instead of measuring the whole inbox page after every key.

## [1.106.0] - 2026-12-07
### Improved
- **Self-learning runs only while you chat.** No batch starts 15 minutes after you leave any more. Come back after a pause and Naota learns the earlier conversation; chatting without a pause it learns every 2 hours; "remember this" is learned at once. With nobody writing, no model is called.
- **Customer chats with a chatbot are not learned.** Self-learning reads only your own messages. The queue is saved to disk, so pressing Update loses nothing.
### Fixed
- **An effort another AI sets through Naota Gate stays for the whole chat**, like the model: the Effort chip shows the new level and you can change it back there.

## [1.105.0] - 2026-12-07
### Added
- **A Google Maps card on the Connections page.** Naota finds shops, stores and competitors around an area with Maps links, works out routes and checks the weather. Paste one Google Cloud API key; Read only is enough.
### Fixed
- **A wrong key no longer shows a false green.** Connect, Test the connection and Save and check make a real call, and the light stays red until the key is fixed. Google key errors say what is wrong.
- **Search boxes are no longer taken for a sign-in box.** Chrome stops offering the saved password on search boxes and filling it into API key and token boxes.

## [1.104.0] - 2026-12-07
### Added
- **Fit your picture when you upload an avatar.** After choosing a picture, drag and zoom it inside a round frame. For assistants, Teams and the mascot.
- **Tap an avatar to see the whole picture.** In the assistant and Team settings, tapping an uploaded avatar opens the whole picture, with zoom and download. A picture uploaded before only has its small copy: upload it once more to see it whole.
### Improved
- **Deleting a chat deletes the files sent in it** (pictures, PDFs, anything pasted into the chat box) from the server.
- Files saved to the brain, project or team documents, and files another chat or unfinished background work still uses are kept. Archiving a chat still keeps everything.

## [1.103.0] - 2026-12-06
### Fixed
- **A task card in the chat stays ticked.** Before, if you ticked it, left the chat and came back, it looked undone even though the tick was saved. Now the card reads the true state from Tasks, including ticks made on the Tasks page.
- **The task name on the card is not blue like a normal link anymore**, so it matches the row on the Tasks page.

## [1.102.0] - 2026-12-06
### Improved
- **The Browser page has more space.** The header at the top was removed and that height now goes to the web page. On a phone the address bar is also wider, because the key button only appears while a web page is open.
- **A blank tab opens with an address box in the center.** Just after the browser starts, or after New tab, type an address or a search in the big box and press the arrow. Blank tabs are now named New tab, not about:blank.

## [1.101.0] - 2026-12-05
### Improved
- **The bot form picks its Agent from a search list.** Type a name or role (diacritics optional); each Agent is a row with its face. The chosen one shows as a card with Edit and Change. The bot name box stays.
- **A new bot has no Agent picked in advance.** Without one, the form points at the spot to choose instead of a generic error.
- **A tidier "Answers on" block.** Each account is a chip with its logo, name and channel, with Change at the top of the section.

## [1.100.0] - 2026-12-05
### Added
- **A Browser page (Capabilities group).** A real Chromium runs on the Naota machine and shows right in the dashboard, on a phone too. It stops by itself after 10 minutes with no viewer.
- **Sign in, press Save sign-in, done.** The session goes straight to the Cookies page, no exporting by hand. When Naota runs on a VPS the site sees Naota's IP, so it asks for verification less often.
- **Sign in again in the Browser.** Every card on the Cookies page has this button for when a session expires.
- **Downloads land in the brain**, with a Downloads panel to delete them or clean up after 30 days. On Windows the browser closes with Naota.

## [1.99.0] - 2026-12-05
### Added
- **Task and habit reminders now come with a task card in the chat.** It matches the row on the Tasks page: a round tick box, the name, and a button to open it in Tasks.
- **Tick it done without leaving the chat.** A habit lights a flame, a task shows a green tick, and a second press undoes it. Appointments show a calendar icon and no tick box.
- Telegram and Zalo still get the short plain line.

## [1.98.0] - 2026-12-05
### Added
- **Bots wait a random few seconds before replying.** By default a bot waits 3-10 seconds and shows "typing", so it feels more like a person and the platform is less likely to see it as a bot. You can change this range for each bot under "Random reply time". Setting 0 to 0 replies right away.
- **If you take over a chat while the bot is waiting, the bot stays silent.** When the chat is switched to "I reply", or a staff member answers during the wait, the bot's reply is dropped.
- **Give one chat to a different partner.** On the Conversations page, the "Ask the agent" panel has a Change button. Choose another partner from the bot's brain to take care of this customer. Starting with the next message, the bot answers as that partner and its replies in the inbox show that partner's name. All other customers of the bot stay with the bot's own partner. "Back to the bot's partner" returns the chat.
### Fixed
- **A chat with a partner no longer shows change lines like "Created schedule · Undo".** The line sometimes showed schedules other work made during the chat (an order payment reminder, for example), while that work already reports them where it runs. The changes themselves still happen as before (the schedule is still on the Tasks page); only the line is gone from partner chats. Chats with Naota keep the line.

## [1.97.0] - 2026-12-05
### Added
- **The custom API card learns every endpoint.** Paste the address and API key and Naota finds the API's description (OpenAPI, Swagger, Postman) and keeps it as an API map, so the AI looks up the right endpoint before calling it. The connection's menu shows the endpoint count, where the key goes, and a refresh button.
- **Code mode can now write through a custom API.** With a Full-access connection, one script can create, change or delete through that API. Writes are capped per run and per 10 minutes.
### Fixed
- **Refreshing an API map removes the "truncated" mark.** When the description loads in full, the card stops saying the map was cut by an earlier read.
- **Deleting a custom API connection leaves no map behind.** Even when it is deleted while Naota is still reading its description.
- **Writes that were refused no longer use up the 10-minute cap.** If a limited loop has its writes refused, your own scripts on the same connection are not refused because of it.
### Improved
- **The card tells you when you set the key format.** Instead of showing nothing, the connection menu shows "Key format: set by you", and the (i) explains that a GraphQL API needs Full access even just to read.

## [1.96.0] - 2026-12-04
### Improved
- **Wiki questions cost far fewer tokens.** Naota searches `wiki/` and `sources/` with the new `naota_wiki` tool and reads only the passage or section it needs, instead of the whole index and then every page in full. Typing without accents still finds matches.
- **It tells you what was left out.** When an answer goes over the ceiling, it always keeps the best match, lists what was cut, and says how to get all of it.
- **A compact wiki map.** Ask for the "wiki map" to see page counts, the most linked pages, orphan pages and broken links in about 1,500 characters. Turn it off with `NAOTA_WIKI_RECALL=0`.

## [1.95.0] - 2026-12-04
### Added
- **Add an MCP by pasting its link and clicking Connect.** Naota probes the server before saving: an open server just works, one that wants a sign-in opens the sign-in page right away, one that wants a key shows a single API key box. The name fills itself in, the rest sits under Advanced.
- **Asking Naota in chat to add an MCP returns the sign-in link.** Once signed in, the connection switches on and Naota reports back in that same chat.
- **When a connection card is red because it needs a sign-in, it now has a Sign in button right on the card.**
### Fixed
- **It now just works on a machine that has only OpenRouter (or another model) connected, with Claude Code installed but not signed in.** You no longer see "No AI model connected" or "Claude Code lost its sign-in" every 10 minutes, and chat channels never send the "Not logged in · Please run /login" line to the person who wrote.
- **The main model moves aside on its own.** As long as Claude Code is not signed in, the main model is the first card that can run, as shown on the Models page. When Claude Code signs in, it takes its spot back.
### Security
- **Read-only only asks to read.** If the server offers a separate read scope, a read-only OAuth connection no longer asks for scopes like trade, send or delete.

## [1.94.0] - 2026-12-04
### Added
- **A bot whose model is out of quota can reply using the next model.** Every bot's settings have a new switch, "Model out of quota: answer on the next model". With it on, when the bot's model runs out of quota (for example Antigravity's "quota reached"), the bot replies to the customer with the next model in the Models page order, and keeps its Agent and access level. A turn that already used a tool is not run again, so nothing happens twice. The customer never sees the routing line. It is off by default.
- **A bot's answer under a Facebook comment names the commenter.** The bot's public answer under a Page comment now tags the person who commented (blue name, they get a notification). Meta allows the tag only for an app with the Page Mentioning feature: on a Page where it is refused, or where the tag comes out as raw text, Naota posts the answer again without the tag and stops tagging on that Page. Instagram is unchanged.
- **Sort chats into projects by asking.** Say "suggest projects for my unsorted chats" and Naota lists which chat fits which project, as Sure or Maybe, with the words that matched. Say "put this chat in project X" and it does. Naota only looks at the chats of the open brain and never creates a project. A chat already in another project moves only when you say so.
- **Let chats sort themselves into projects (optional).** In the chat list's project menu there is a new switch, "Put chats in projects by themselves", which is off by default. With it on, a chat that has no project but clearly fits one is moved into it, with a line "Added this chat to the project" and an Undo button. A chat that only might fit gets a suggestion line with an "Add to it" button. Each chat is told only once.
- A project note of the "term" kind acts as a keyword that helps tell the project's chats apart.
### Fixed
- **Customer bots on Claude Code no longer answer like a coding assistant.** A bot's turn now runs in an empty folder of its own, loads none of the owner's CLAUDE.md or settings, and the customer's words always come labelled "[Customer message]". Before, a first message of just a sticker or a short word could get a reply asking the customer what to do in the server's install folder.
- **A full-access customer bot keeps a staff message in mind when a turn fails.** If the bot's last turn sent nothing, the next turn sees again what the staff and the owner wrote in the private chat, so it does not go against what the staff just said to the customer.
- **A restricted background workflow step of an agent on Ollama now truly runs on Ollama.** Before, it quietly ran on Claude Code and ignored the Ollama model you picked. Now the step runs on Ollama (local or Ollama Cloud), with only the tools that step allows and no shell. If Ollama is not set up or cannot be reached, the step stops with a clear error instead of switching to Claude Code.
- **A Zalo group bot set to Every message now replies to photos sent without text.** Before, in every mode, a group photo with no words was only kept for that person's next message, so the bot said nothing when a customer sent only photos. Now, if one person sends several photos in a row, they get one reply once they stop for 20 seconds. If they send a message in that time, it is answered with the photo attached, never twice. Other modes stay the same.
### Security
- **An answer naming one of the server's folders never reaches a customer.** Naota holds it back and tells the owner in the bell. A path on the customer's own computer (such as C:\Users) still goes out.

## [1.93.1] - 2026-12-03
### Fixed
- **An update no longer ends with "Local changes could not be restored on the new version".** A file holding the notification queue was shipped in the release by mistake, so every update took it for a hand edit of the code. The new version installed correctly; only the warning was wrong. The update to this version may still show it one last time.

## [1.93.0] - 2026-12-03
### Fixed
- **All Claude runs now use the account order from the Claude Code card.** Before, only the dashboard chat, Telegram and background work did. Summaries, titles, bots with tools, the wiki lint, workflow steps and voice calls still used account 1, even when account 1 was turned off.
- **Each account has its own usage ring.** Switching to another account no longer shows the previous account's percentages and plan name (a Max account in first place still showed "Claude · Pro" at 71%).
- **The Claude Code card shows which claude.ai sign-in is running, with its e-mail and plan,** plus a **Switch claude.ai account** button. Before, "Get a new token" only swapped the backup token, and the old sign-in (maybe a different account) kept running while the card said nothing.
- **Connect Claude: when step 2 cannot get the backup token, the card says step 1 signed in,** with a retry and Later. The card used to keep reading "Not signed in", so the whole sign-in looked failed. Naota also waits longer (45 seconds) for Claude Code on a slow machine.
- **On a Mac, Naota reads Muse Gateway's admin key by itself** (it used to look in the wrong folder, so the key had to be typed).
- **When the gateway moves to another port (`muse serve --port 8090`), Naota follows it** without the address being typed again.
- **Scheduled jobs write to their own brain.** Before, a background job's file tools followed the brain of the latest chat, so a job from brain A could write into brain B. Now every job stays in its own brain.
- **A coding loop at Full access can write under Naota/.** It used to be held back like a lighter level.
- **Long text inside a stored tool result can be read.** `naota_query` no longer refuses a path that points at a long text or an object.
- **The model-change notice includes the number to undo it,** and a skipped model is not counted as a failed run anymore.
- **Customer bots know what time it is,** so they can tell if a message came before or after an order. The saved conversation keeps the customer's exact words.
- **In the Inbox, the phone keyboard no longer covers a reply draft.** While you edit a draft, the extra buttons move aside and Send scrolls into sight.
- **The "remembered" note under an answer only lists memories from this chat,** not one that a different chat just saved.
- **The Tasks page stops throwing an error when you leave it during an undo countdown.**
- **Windows: Naota finds a Claude Code installed from inside the Claude Desktop app,** and the missing-Claude message says how to reinstall it properly.
- **Long schedules keep their final steps.** Before, a schedule's text was silently cut at 2,000 characters, so a job with many steps could miss its later ones. Now it is kept in full up to 20,000 characters. Anything longer is rejected when it is created or edited, so you can shorten it or split it.
### Improved
- **Reminder results fold into a one-line strip.** When a reminder or loop runs fine, it folds into a strip like the background-job strip in the top bar: an icon, the schedule's name and the run time. Tap it to open the result, with an icon button to the Recurring work page. Cards that failed, were blocked, are asking or are unverified stay open so you read them right away. The page button on job cards is now an icon, with less text.

## [1.92.0] - 2026-12-03
### Fixed
- **An assistant's Jobs tab shows its scheduled jobs.** Before, reminders and loops running as an assistant only appeared on the Tasks page. Now that assistant's Jobs tab has a "Scheduled jobs" source showing what is running now, when each runs next, how it repeats, and an Open button that goes to the Tasks page.
### Improved
- **Finished jobs fold away, like the archive.** The Jobs tab opens on work still in progress. Done folds into one line that opens when clicked, and your choice is remembered.

## [1.91.0] - 2026-12-03
### Fixed
- **The Anthropic API brain no longer stops mid-turn when calling tools:** with Claude Opus 5.5, Sonnet 5.5 and Fable, long turns failed with "Invalid signature in thinking block ... bound to a different conversation" after Naota shortened old tool results. Naota now asks Anthropic to skip the old thinking blocks that no longer match, or removes them and sends the round again, so the turn carries on to the end.
- **Haiku 5.5 takes the thinking depth setting:** Naota used to send it the older setting that model refuses.
- **The caret stays in place after an agent or skill chip:** when you pick an agent or skill in the message box and keep typing, the caret sits right after your text, not about one letter too early, on both phones and computers.
- **Bots no longer slip Chinese gambling-app or porn-site names into an answer.** Models of the GPT-4o family and later now and then emit a junk Chinese token at random (for example the gambling app "彩神争霸电脑版"), mostly at the end of a very short answer. Naota now removes these strings before an answer goes to any channel (Zalo, Telegram, Messenger, inbox, reminders, background results) and before it is stored. Ordinary Chinese text is kept. An answer made of nothing but junk counts as a failed turn, so the customer receives nothing.
- **Hostinger installs are no longer stopped at 32,768 characters:** the compose file for Docker Manager is now a quarter smaller (shorter comments, same settings), so hPanel accepts it even after you add a domain in its editor. For a project made from an older file: in Docker Manager, Compose, URL, paste the install link again and Deploy with the same project name. Your data is kept.
- **Installing from the store no longer stops at the download step with a 404:** GitHub answers a stale saved token with 404 as if the file were missing. Naota now asks once more without the token, since store files are public.
- **Images with captions that an agent sends on Zalo now always show in the Chatbot inbox.** If an image send had failed or had not echoed yet in the last 15 minutes, the Zalo read loop mistook the account's next image for that echo and dropped it. The customer still received the message (for example a bill photo with order details), but the inbox showed no row for it. Now a captioned image is always saved to the inbox, and a failed image send leaves no record behind.

## [1.90.0] - 2026-12-02
### Added
- **The Ask the agent panel now has a + for attaching pictures and files.** The agent opens them before replying. You can also paste a picture into the box, and a sent message still has its files after a reload.
- **The Info panel shows the customer's phone and email on two separate lines.** The email has an @ mark, and each line has a pencil so you can edit it right there. If the customer gives an email later, it no longer overwrites their phone number.
- **Stop the agent while it is answering.** During an answer, Send becomes a red Stop button. Press it once to stop, and on the next question the agent reads the whole customer chat again.
- **A Page's bot can send a private message to a commenter**: turn it on in the Page card (only while the bot answers comments in public), and the bot can send the commenter one private Messenger or Instagram message, for example when they ask for a link or more details. The private part is never shown in public, Meta allows one per comment, and the message appears in the inbox as if the owner pressed "Message privately". It is off by default.
### Fixed
- **The Naota Core card on the Partners page no longer runs over its time when the column is narrow.** The System badge shrinks, and steps aside when there is no room, so the time stays readable like on the other assistants.
- **The A.I. reply button looks at the full chat.** If you or the bot wrote after the customer's last message, the draft picks up from the latest message, instead of replying to an old customer message as if it were new.
- **Dropping a draft keeps your instruction.** What you typed for the A.I. goes back into the composer (if it is empty), so you can tweak it and ask again.
- **The tool trail under answers is now off by default.** On Telegram, Zalo, Discord, Slack and your other chat channels, the line that names the tools used under each message is hidden unless you switch it back on in the Channels page.
- **Comment bots no longer say they messaged privately.** While the Page has not allowed its bot private replies, the bot is told never to claim it sent anything on Messenger, only to invite the customer to message the Page.
### Improved
- **The agent's message cards go straight to the customer.** Change the words in the card, then press Send to customer, without going through the reply box. After sending, the card fades and shows Sent to the customer with the time.
- **Message privately under a comment opens a private chat.** Even if there is no private chat yet, the pane switches to the private chat with that person, says that no private message has been sent (by you or the A.I.), and gives you a box for the first one, separate from the comment's reply box. The arrow at the top takes you back to the comment.

## [1.89.0] - 2026-12-02
### Added
- **Bots address a Vietnamese customer the right way from their profile picture.** The first time a bot answers a customer in a private chat on Zalo OA, Messenger, Instagram or personal Zalo, a brain that can see images looks at the profile picture once and keeps only gender, age group and form of address. The bot uses that guess when nothing surer is known and never mentions the picture to the customer. A logo, a landscape or a group keeps the neutral form of address. Switch it off with `NAOTA_AVATAR_HINT=0`.
- **Store packs can now add connections that sign in by QR code**, like personal Zalo. Before, only Zalo had this path, and a pack wanting the same had to patch Naota itself and lost it on every update.
- **A pack's QR screen shows its warnings before the code.** You get one short risk line, the full list behind the (i) button, and a tick to confirm you read them before the QR button works. Closing the box partway stops the sign-in.
- **Packs include their own English text** for a connection's name, description, guide and warnings, so English users can understand them.
- **The add-account form of a Store pack channel now has an Open Connections button** next to the list of accounts already connected on the Connections page, just like the personal Zalo card. You connect a missing account there one time, instead of pasting its key again.
### Fixed
- **Store pack channel forms and the internal API form no longer show a stray Telegram-style token box** ("123456789:AbC-xyz" with a Check button).
### Improved
- **The inbox only reloads when something has changed.** Before, the Conversations page reloaded its list and the open chat every 5 seconds, whether anything changed or not. Now the server reports the moment a chat changes (a customer message, a bot answer, a tag, a pin, a hide, a rename...) and the page reloads only at that point, on every channel: Zalo, Zalo OA, Messenger, Threads, Telegram, Slack, WhatsApp, WeChat, Lark and API. A backup refresh still runs once a minute, and if the connection drops the page checks every 5 seconds like before.
- **The page check in channel forms is cleaner:** the page list looks like the other fields and lines up with them, and Check page picks the page by itself when it finds exactly one. On a phone the page name shows whole, with Check page above the list.
- **The long how-to of a pack channel form** folds into an (i) beside the heading instead of sitting under the fields.

## [1.88.0] - 2026-12-02
### Fixed
- **Auto work runs when the background engine is ChatGPT (Codex).** A goal used to stop at once with "native tools remain" and never called the model. Naota now runs Codex text-only: shell, web and file tools off, no MCP, read-only sandbox. The job card's advice lists ChatGPT as a working choice too.
- **The chat fold button next to an open file works again.** The outline strip on the right edge used to sit on top of it, so hovering opened the outline and the click missed. Now the button is above the strip, and hovering it does not open the outline.
- **The browser stops autofilling the chat search box.** Chrome could drop a saved login name into the search box in the left column, which filtered the list and showed a snippet on each row in place of the chat name. Now the box starts empty and the list shows all chat names as normal.
### Improved
- **An Auto job stuck on the background engine now tells you how to fix it.** In place of "The background engine cannot run yet", the card tells you to switch to Claude Code or an API engine, with a **Change engine** button that opens the Models page and a **Retry** button that actually runs the job again.
- **A job stuck on something Naota cannot clear closes by itself after 3 days**, with a notice in chat. The card says so in advance.
- **"Assign a check" is now "Ask for a re-check".** The button stays on every job as before.
### Security
- **Text-only turns on Codex no longer have a shell.** On Codex, the group judge, reply policy and other turns that only read a stranger's text had just MCP taken away. Now they use the same tested text-only setup as the group turn.

## [1.87.0] - 2026-12-01
### Added
- **Talk with the agent right inside the chat.** The right panel of the Conversations page now has an "Ask the agent" tab (plus a quick button in the chat head). Ask the agent behind the bot how to deal with the customer, get it to write a message, or teach the bot. The agent has already read the chat and the customer profile, and the customer never sees any of this.
- **One click drops the agent's message into the reply box**, and you still press Send yourself. A lesson you teach can be saved for every customer (the bot follows it from the next message, and it appears under the agent's Learned) or for this customer only (the bot uses it in that chat alone, and you can see or remove it in the Info panel), with Undo.
- Every customer gets their own discussion, which comes back when you reopen that customer, and the agent learns from these chats the same way as from any private chat.
- **The inbox shows each marketplace's own logo and name.** Chats coming through a Store pack channel now carry the Shopee, Lazada, LINE, Bluesky, Reddit... logo and a proper name such as "TikTok Shop", in the chat list. The pack declares the logos, filtered for safety; a network Naota already draws keeps its own logo.
### Fixed
- **The A.I. reply button has returned to the "Message privately" composer in a comment thread.** The A.I. writes the private message to that commenter (based on what you typed, or by itself if the box is empty) and places it in the box so you can check it before sending. It is not written like a public answer under the post anymore.
- **Jobs Claude or ChatGPT send through Naota Gate now open a new chat.** The send tool used to require an existing chat, so the outside AI picked the newest one and the message landed in the chat you had open, unrelated or not. A new job now opens its own named chat; it goes into an existing chat only when that chat is the one meant.
- **Comment threads are named after the customer**, and every comment shows who wrote it. Each comment has Reply (answer right under that comment) and Message privately (opens the private chat with that person instead of writing into the comment thread).
- **Inbox channels installed from the Store work at once, no Naota restart needed.** Before, the inbox dropped the customer messages of a channel just installed and a bot created on it was saved as a Telegram bot, until the next restart.
### Improved
- **The "Ask the agent" panel shows the agent's own avatar.** Its header and every answer now show the avatar of the agent behind the bot (the face chosen or the picture uploaded on the Partners page), instead of the bot's icon.
- **The inbox uses less data while it is open.** The 5-second refresh stops downloading the channel list and network logos again, because they only change when a pack is installed or removed. Opening the page or changing a filter still loads them.

## [1.86.0] - 2026-12-01
### Added
- **An assistant on the Partners page adds an emoji to your message by itself**, like a person reacting to a message, when the message deserves one (thanks, praise, good or bad news, a joke). It appears just under your message and is still there after a reload.
- **One assistant can handle several projects.** Every assistant's History tab now has the Chat page's project bar: filter, create, pin, rename, reorder, and move a chat into a project.
- **A new chat goes into the project you picked.** The assistant keeps its own role and voice and receives the project's instructions, documents, GitHub repos and learnt notes from the first message. The project chip appears above the chat, and tapping it opens the Instructions and Documents panel.
- **Team assistants add emojis to your messages and their teammates' by themselves**, like a person reacting to a message. The judge picks who reacts and with which emoji, as part of the speak/wait/silent check it already runs, so there is no extra model call.
- **No more than 2 assistants react to one message**, set in the team's limits (0 switches it off). Each assistant's decision history shows which emoji it used.
- **Only your own reactions teach.** An assistant's emoji never trains the judge, never wakes anyone, and never appears as feedback in a teammate's next turn.
### Fixed
- **Popups in the dark theme are now fully solid.** The Chatbot channel picker, menus, drawers and bottom sheets no longer let the page underneath show through.
- **The custom colour dot (the rainbow) now sits level with the other swatches.** In an assistant's avatar editor it was about 10px lower than the black and white swatches, and the "Color code" row below it lost its layout and got smaller. Now both stay in place no matter what frame the editor is in.
### Improved
- **The count next to each project matches the list on screen.** The Chat page counts Naota's own chats, an assistant's history counts that assistant's chats. Each place remembers its own pick.
- **Clearer to read.** The Chatbot channel picker uses the real Zalo logo, and every channel has its own title band, separate from its accounts. On a phone, an assistant's ≡ outline button is on the same row as its name, not on top of the first message.
- **Assistant reactions now look like Zalo's.** In place of a long "emoji + name" chip below the bubble, a small pill sits on the edge of the bubble with the emoji and the number who reacted. Hover over it (tap on a phone) to see a simple card with each assistant's emoji and name. This works on both the Chat page and Teams.

## [1.85.0] - 2026-12-01
### Added
- **A status line across the top.** The "running in the background" pill has moved from above the message box to the empty middle of the top bar, using its full width, on every page. Press it to drop down the jobs, one per line. A stuck job shows a yellow warning sign plus a button to turn on self-driving right there.
- **New notices slide over that line for a few seconds,** as text only, and you press to open them. Only notices that need you slide down. A result for the chat you have open does not, since it is already in that chat. Three or more at the same time turn into one line.
- **Countdown to appointments.** From its reminder until the start, the line shows "K9 team call · 19:30 · in 12 min". If the reminder comes from your own tasks, it opens that task.
### Fixed
- **Claude Code sign-in works again on Windows machines.** Connect Claude stops replying "This machine cannot get the token automatically". On Windows it now runs the full claude.ai sign-in, for extra accounts too. You can still add a backup token with **Paste a token**.
- **An outdated Claude Code gets updated during sign-in.** If Claude Code is older than 2.1.126, the card shows an amber line, and Connect Claude updates it before handing you the link, even when the daily update is off.
- **The card does not get stuck on "Not signed in" just because Claude Code is outdated.** If the status cannot be read, the card says it could not check, instead of saying the machine is signed out.
- **A way forward when step 1 fails.** If the claude.ai sign-in does not work, a **Use a token instead** button appears next to the reason, so Claude Code can still run.
- **ChatGPT background jobs can read and write files on a native VPS install (no Docker).** Ubuntu 24.04 blocks Codex's own sandbox just as Docker does, so every file command it ran failed. `install.sh` now tries that sandbox, and only when it fails writes `NAOTA_CODEX_SANDBOX=off` into `.env`, saying what that trades away. A value you already set is kept.
- **Installing Naota on Windows no longer stops at step 4 with "Failed building wheel for cryptography".** The cryptography library now ships ready-made builds only for 64-bit Python, so a PC with a 32-bit or ARM Python always failed the library step, and running Setup again did the same. Setup now accepts only a 64-bit Python: a PC with another build gets its own Python 3.12 64-bit for Naota (the old one stays), and a broken `.venv` from an earlier run is rebuilt. Installing libraries, updates included, also prefers ready-made builds.
- For personal Zalo chats, the inbox now takes missing names from the contact's profile, even if they have not replied yet.
### Improved
- **The bell shows one list with a filter button.** The Mine, News and Filter tabs are gone. Notices are grouped by Today, Yesterday and Earlier; press "All" to see only Needs you, Job results, Reminders or News from Naota, each with its unread count.
- **One column per notice, text across the whole width,** easy to read on a phone. A notice's kind is a small coloured dot: red needs you, green results, blue reminders, purple news from Naota. A notice that needs you has its main button on it, such as "Reply to the customer".
- **The ⋯ button on each notice** holds the rest: mark as read, "Useful, keep telling me", "No need to tell me this kind" (Naota Core still learns from them), remove. Notices Naota Core kept quiet and the filter settings sit at the end of the filter menu. "Mark all read" reads the kind you are looking at.
- **The "Codex sandbox cannot start" note says how to fix it.** The old note only said "set the environment variable" and called every machine a container. The new one names the line to add to `.env`, says to restart Naota, and what turning the sandbox off trades away. The docs also drop the wrong advice "outside Docker, keep auto".
- **The bell is just an icon** at every screen size, leaving room for the status line.

## [1.84.0] - 2026-11-30
### Added
- **See in advance when a Facebook connection will expire.** The Facebook Pages and Meta Ads connection cards now show the date their sign-in is valid until. Inside 7 days, the bell rings once and the card shows a Reconnect button, so the tools do not suddenly fail.
- **You can add more model names to the Muse card.** Muse Gateway can run models it does not show in its list, such as `muse-wonder-1.0`. Open the Muse card's menu, choose Muse Gateway, enter the model names (separated by commas) and save. They appear in the model picker at once.
### Fixed
- **Big brains sync to GitHub again and no longer stop after 30 seconds.** Git steps that go through the whole folder now have up to 15 minutes, so the first sync of a brain with lots of files can finish. If a step still runs out of time, the error names the step and tells you what to do.
- **Lighter backups.** Temporary folders (tmp, temp, node_modules, caches) and the `.claude/skills` copy that Naota rebuilds from `skills/` are no longer pushed. An older skill that only lives in `.claude/skills` is still backed up.
- **Gated teams no longer ask you to approve files Naota wrote itself.** Naota's own brain commits (learning, GitHub sync) and the connection config it writes for Antigravity and Grok no longer count as a member changing a file that runs code. A change by anyone else is still stopped as before.
- **"Needs you" is no longer counted twice.** A team job that waits on you now shows only under the member it actually waits on, not once for each member.
### Improved
- **If a backup fails two times in a row, the bell rings**, at most once a day, with the latest error. The notice marks itself as read when a sync works again.
- **ChatGPT picks up Naota results that finished after it stopped waiting.** The next time ChatGPT (or any AI connected through Naota Gate) calls any Naota tool, the unread results come along with it, so the owner no longer has to type "check Naota results".
- **ChatGPT waits longer for Naota before giving up.** Each result check waits 45 seconds instead of 25, and ChatGPT is told to keep waiting for about 20 minutes instead of 10, so long tasks are dropped midway less often.
- **Approve reading a web page one time for the whole job.** In a team that waits for the owner, after the owner allows reading a public web page, later steps of that same job that read the page again do not ask a second time. The approval card says "read only, approved for the whole job".
- **Real actions still need approval one by one.** Sending a message, posting, ordering, editing files or running commands still happen just once, in the step that got approval.
- **A failed acceptance check gives more detail.** The message lists the output files, up to three points still missing, and the decision you need to make. If an automatic fix round has already failed, it suggests sending the work back with one line of instruction.

## [1.83.0] - 2026-11-30
### Added
- **A chat opened from a Facebook ad shows the ad in the inbox.** The top of the chat has the picture and words of the ad the customer tapped. Tap the card to open the post on Facebook, or the comment button to list the comments under that same post in the inbox. WhatsApp gets the card too.
### Fixed
- **ChatGPT (Codex) sees all of Naota's tools again on Windows.** The Windows install keeps Codex in its own folder, but Naota wrote the connection settings elsewhere, so Codex and team jobs run on Codex had no tools.
- **Tailscale remote access on macOS no longer says "not signed in" by mistake.** With Naota running in the background, the Tailscale app now reports its real state.
- **The Facebook Pages connection no longer breaks after a few hours.** When Facebook refuses a long-lived token, Naota says why while you connect instead of quietly keeping a token that lasts 1-2 hours.
- **The bot no longer asks which product a customer means when they came from an ad.** Naota only knew the ad's name in Ads Manager (such as "New engagement ad"); it now reads the ad's post and gives it to every reply in that chat, the inbox's A.I. reply included.
- **Notifications stop becoming tasks in the Mine tab.** Webhooks (a new POS order), customer bots (a new Messenger customer) and background jobs used to "notify" you by adding items like "Handle new order..." to the Mine tab. Now that tab only holds tasks you give yourself in a chat. News goes to the notification bell as normal.
- **Assistants on Muse now use the model chosen for them.** Before, every turn was forced onto `muse-1`, so an assistant set to `muse-wonder-1.0` could not use tools, and team jobs failed with "skipped the required tool".
- **Muse calls tools more reliably.** When Muse ends its reply with a bare JSON call instead of the agreed block, Naota still reads it, as long as the tool is one it was offered.
- **The Muse card gets its model list from the gateway**, so you can pick any model the gateway publishes on the Models page.
- **A Zalo bot that lost its sign-in now tells you to "sign in again with the QR code".** Before, the bot card showed a cut-off error that ended in "No", because the real reason came after a long config line and got dropped.
### Improved
- **The thinking level now defaults to High.** A newly connected model card, the main chat, background work, Naota Core and assistants with no level of their own all think at High, so answers are better from the start.
- **Old Off levels are raised to High once.** Off was mostly the old default, not your choice. For faster replies pick Off again on the Effort chip, and Naota keeps that choice.

## [1.82.0] - 2026-11-30
### Added
- **Chatbots can send product photos from the POS or another product tool.** When a customer asks for a picture, the bot finds the product in a connected tool and sends the photo that tool gives back. If no source has one, it says clearly that it cannot send a picture right now, and does not promise one for later. A bot only sends image links that came from its own lookup tools or documents, never a link written by a customer.
### Fixed
- **Ticking "Read post insights" on the Meta card no longer ends in an unexplained error.** Facebook shows "Invalid Scopes: read_insights" when the Meta app has not added that permission. Its (i) now gives the exact steps to add it in the Meta app, and Naota points to them under the login button.
- **The card that appears when you hover an avatar no longer shows a stray number under its corner.** The unread count stays on the avatar in the strip.
- **The Muse card on the Models page looks neat again.** The account name and cookie boxes stretch across the card, and Connect Muse is on the right, lined up with the top of the cookie box, like the other model cards. On a phone the button moves below.
- **End-to-end encrypted Zalo chats no longer show scrambled text.** Only the Zalo app on a device that joined the encryption can read them, so the inbox now says "End-to-end encrypted message: open the Zalo app to read it". The bot no longer answers them or reports a false "someone asked for A.I.". Messages stored earlier are relabelled when Naota starts.
### Improved
- **The History and Jobs tabs show a red dot.** History shows it when another chat of the partner has unread replies, and Jobs shows it when a job needs you.
- **Connect Claude now runs two steps one after another.** Step 1 is the full claude.ai sign-in, so the Gmail, Calendar, Drive... you added on claude.ai work at once. Step 2 then starts by itself to get the long-lived token as a backup. Since claude.ai is already signed in at that point, it is just one click on Authorize.
- **If you skip step 2, you still get reminded.** The card shows an amber "No backup token yet" line with a button to get the token, and the bell reminds you once, so an expiring sign-in never stops bots and background work.
- On Mac and Windows nothing changes: the token is still the only way in.

## [1.81.0] - 2026-11-29
### Added
- **Assistant memory is searched as needed.** An assistant with a large memory no longer loads the whole file on every turn. Always loaded: the opening text, the owner rules section, sections named as rules, and sections ending with "(always)", plus a map of what the memory holds. The rest and the attached documents are searched for each message (private chat on every engine, Telegram, CLI, workflow steps, team turns), and the assistant looks up more with the new `naota_recall` tool. A 3 MB memory still costs about 1,500 characters of prompt and a search takes under 40 ms. A memory under 12,000 characters works exactly as before.
- **Memory learns as it is written.** A cheap model reads every new memory passage once, in the background. It adds the questions that passage answers and other words for the same topic, so you still find it when you ask in different words. There is a daily cap, and `agent_recall.enrich: false` turns it off.
- **On the assistant's Learned tab** you can see that memory is searched only when needed. It also warns you when the rules that always load get too long and should be merged.
### Fixed
- **Long context on Antigravity no longer drops your question.** With a big memory (tens of KB), an Antigravity assistant would answer a short question with "your request was cut off, please resend it". The reason: `agy` trims the end of the first message, which is where the question is. Now a long first message also puts the newest question at the top, so the model still sees it and replies, whatever is trimmed.
- **All connected channels appear on the bot form.** Before, when you created or edited a chatbot, the channel list held only the open brain's channels, so you could not pick a Page or bot linked in another brain. Now each brain lists all channels. A channel that another bot already answers is still shown in grey, with that bot and its brain. If you tick a channel from another brain into a bot, the channel moves to the bot's brain, and that brain's inbox then shows the bot's chats.
- **All connected Pages appear in every brain.** Before, the Facebook Messenger and Threads card on the Connections page listed only the open brain's accounts, so different brains showed different Pages. Now each brain shows the same Pages, Threads accounts and saved apps. A Page you connect now is still stored under the open brain.
- **A tidier draft box in Conversations.** When you told Naota how to answer, the draft box repeated your whole instruction in its title, which took almost half a phone screen. The title now only says Naota followed your instruction; hover it to see the instruction.
### Improved
- **Naota's memory index updates incrementally.** Adding or editing one memory reads only that file instead of rebuilding everything (5,000 memories: from 2.8 s to 0.3 s), and a query typed without diacritics now also matches the Vietnamese letter d with a stroke.

## [1.80.0] - 2026-11-29
### Added
- **Naota reads Facebook Page and post insights** (views, viewers, engagement, follows, clicks) through the Pages connected on the Facebook Messenger card, no separate connection needed. Tick "Read post insights" when connecting the Page.
- **SELECT now works for Supabase at Read only**, as long as the connection is the official Supabase MCP server set to `read_only=true`. Writes, multiple statements in one go and functions with side effects are still blocked.
- **Naota on Windows restarts itself when the server dies or hangs.** A background task checks Naota every minute and restarts it after three missed answers in a row, so it is back within about 3 minutes.
- **A deliberate stop is respected.** After `stop-naota.bat` the watchdog waits until you start Naota again, and it never interrupts an update.
- **No command to run:** a machine with "Launch Naota at startup" on gets the watchdog after updating, and turning it off removes the watchdog too. Remove it for good with `naota-watchdog.bat uninstall`.
### Security
- **Read only now blocks data-changing tools with odd names on a custom MCP connection**, for example `apply_migration`, `reset_branch` and `pause_project`. Before, these were mistaken for reads.

## [1.79.0] - 2026-11-29
### Added
- **The "the bot needs a human" notice takes you to that customer's chat** on the Inbox page. No more searching for them while they wait.
- **The "Hard question in a private chat: stay quiet and tell me" tick is now on every bot**, including Messenger and Zalo OA bots. Before, only bots with groups had it, and saving the form turned it back off.
- **On every channel, bots let the customer finish and then reply once** (Messenger, Zalo OA, Telegram, WhatsApp...), the same way personal Zalo works. If a customer taps several quick replies, they get a single combined answer. You set the seconds on the bot form; the default is 5.
- **One tick on the Channels page hides the "⚙ ... · 12s" tool line** shown under answers on Telegram, Zalo and all your other chat channels.
- **You can rename a chat inside Chatbot.** Use the "Rename" item in the "..." menu, or the pencil beside the name in the Info panel.
- **Names sync both ways with Zalo.** Renaming a group in Naota renames it on Zalo, renaming a customer sets your Zalo nickname for them. A group name or nickname changed on Zalo comes back to Naota too.
- **Telegram groups can be renamed from Naota** when the bot is an admin. Other channels (Messenger, Zalo OA, Slack...) allow no rename through their API, so the name changes in Naota only, and still follows when the channel reports a new one.
### Improved
- **"Naota draft" and "Send" are icons only,** with their name on hover, for a tidier chat box.

## [1.78.0] - 2026-11-28
### Added
- **Channels from a pack now have their own logo.** If a pack declares `logo_svg`, its logo shows on the Chatbot and Conversations pages. The SVG is cleaned first: only shapes stay, with no scripts and no outside links.
- **A pack can define its own account form.** If a pack declares `TOKEN_FORM` (text, password and select fields loaded from the pack), that form takes the place of the plain token box, and secret fields get Generate and Copy. Secret fields are never put in the webhook URL. You see the form both when adding an account and when editing one.
- **Warning about replying twice.** Messenger already covers Facebook and Instagram. If a pack channel also connects to one of those networks, those choices start unticked, choosing one shows a plain warning, and you must tick an acknowledgement before saving. Without it, the server rejects the save as well. You can still re-save existing accounts, but pointing one at a different account on a covered network also needs the acknowledgement.
### Fixed
- **Schedules made by background work no longer show up in an unrelated chat.** Before, when a background flow (for example a POSCake order flow) created a reminder while you were chatting about something else, that chat got "Created schedule · Undo" lines and later the "Reminder" cards too. Now the "Created schedule" line lists only what that chat itself made, and a background job's reminder reports to the inbox and Naota Core instead of whichever chat is open.
- **"Removed schedule" no longer appears for a schedule that ran or was paused.** That line now shows only when the chat cancelled the schedule.
- **The unread count on a partner matches its chats.** Before, opening just one of a partner's chats cleared the count on the card, yet the other chats still had red dots, and the Partners dot in the left menu pointed to nothing you could find. Now the card counts exactly the chats that still have a dot, including the partner you are looking at.
- **Workflows now have an unread count as well**, and a red dot appears on the Partners or Workflows tab when something in it is unread.
- **Partners with unread replies go into an "Unread" block** just below the pinned ones, so they are never tucked into a folded group or a later page. If the filter hides an unread row, a red dot appears on the filter button.
- Chats from a deleted partner or from the old Coding page no longer light up the Partners dot in the left menu.
### Improved
- **Add a Page without pasting the App secret again.** The Facebook Messenger card lists the apps your connected Pages already use. Click one, leave the App secret empty and Log in with Facebook to pick more Pages; Naota reuses the saved App secret. The picker marks Pages already connected and only ticks the new ones, with a hint to click Edit previous settings when Facebook returns only the old Pages.

## [1.77.0] - 2026-11-28
### Added
- **The thinking level you choose in an assistant's chat is remembered for that assistant.** When you change it there, it also applies to new chats with that assistant and to its chats that have no level of their own. A window where you set its own level keeps that level. Background work by the assistant still uses the level in its settings.
- **One tap returns to the assistant's settings.** In the model list, the "Follow the model and thinking level set on the assistant" row removes both pins together.
- **The model you choose in an assistant's chat is remembered for that assistant.** When you change it there, it is pinned for chatting with that assistant, so both new and old chats with it use that model. Its background work (reminders, loops, Kanban, team turns, workflows, bots) still uses the model in its settings. To remove the pin, use the "Follow the model set on the assistant" row in the model list.
- **New assistants get a model suited to their job.** When an assistant is made in chat, installed from the Store, or created on the Partners page or in a team chat, and is left on "Default", it takes a model from the first card in your usage order. Code, data and finance get a strong model. Marketing, sales and customer care get a balanced one. Translation, notes and reminders get a light one. Claude chooses among Opus, Sonnet and Haiku, while ChatGPT, Antigravity and Grok Build choose from your account's own model list. The line below the answer shows the model, and you can change it whenever you like.
- **A long chat resumed after more than an hour no longer re-reads its whole thread.** The Claude Code and ChatGPT prompt cache lives about an hour. Once it has gone cold and the old thread is at least twice the size of a fresh one seeded from the saved conversation, Naota starts a fresh thread and says so in one line in the chat, saving most of the tokens that would have been written again. A chat kept warm by cache keep-warm keeps its thread.
- **New "Where Claude tokens go" table on the Usage page.** It counts every Claude Code request logged on this machine: how often and how many tokens were wasted by a cold cache and by switching model mid-chat, plus the share of tokens in requests with over 200k of context. Suggestions give a warning when the cold cache uses 5% or more of input tokens.
### Improved
- **Naota sees every skill.** The skill list in the prompt used to hold about 20 skills (a 44-skill brain hid 23). The prompt now names every skill, short and fixed, so the prompt cache keeps holding.
- **Skills are picked by their whole description, no longer cut at 150 characters.** Each turn Naota ranks every skill against what you typed and gives the model the few that fit, with their whole description. Measured on two test sets: the right skill 95-96% of the time, against 23-64% before.
- **Skill descriptions may now be as long as 1,024 characters** (the Agent Skills standard), so skills from Anthropic or other stores work unchanged. On the Skills page, the "Description too long" warning appears only above 1,024.
- **Naota learns how you ask for a skill.** A request the suggestions missed, followed by that skill being used, finds it next time. The model can also search skills by the job through `naota_use_skill(find=...)`, the tool search and `naota_code`. Skill description trials (review of skill improvement proposals) now score with the new routing too.

## [1.76.0] - 2026-11-28
### Added
- **Muse from Meta now has a card of its own on the Models page.** Open "Connect another provider", choose Muse, give the account a name, paste its cookie and press Connect Muse. Muse then sits in the usage order just like ChatGPT or Claude: drag it in as a fallback, or set it as the background model.
- **Several Muse accounts on one card.** One row per account: switch off or on, paste a new cookie when the session ends, remove. Needs Muse Gateway running on your machine or in Docker next to Naota.
- **Muse can do background work.** Muse cannot call tools by itself, so Naota teaches it to call them in text: read and write brain files and use your connections like every other brain. This is an unofficial route, and accounts used this way may be locked by Muse.
### Fixed
- **Naota runs on Windows with Python 3.15 again.** Windows machines on Python 3.15 died at startup, so the Update button rolled back to the old version. The patch that keeps the port open on Windows now takes Python 3.15's new argument, and on a Python it does not know yet it stands aside so the server still starts.
- **Hand-patched machines now update as usual.** If the updater shows a conflict in `server/accept_guard.py`, throw away your local edit to that file and press Update once more.
### Improved
- **A failed update now tells you the reason.** If the new version will not start, the updater reads the log of that start before rolling back. It saves the last lines in update.log and shows the error line on the Update screen, rather than just "the new version failed".

## [1.75.0] - 2026-11-27
### Fixed
- **Connectors added on claude.ai (Gmail, Calendar, Drive...) work again while Claude Code runs on the long-lived token.** Claude Code gives a `claude setup-token` token model access only, never claude.ai connectors. Now, when the machine still has a full claude.ai sign-in, Naota runs on it so every connector loads, and keeps the token as the backup: once the sign-in ends, that turn runs again on the token and bots and background work keep going. The Claude Code card on the Models page says whether claude.ai connectors are on or off, with a Turn on claude.ai connectors button for a one-time sign-in.
- **Signing in to ChatGPT in the browser now asks for the same access Codex gets.** Before, it skipped ChatGPT apps and connectors, so Codex could not see them. If you signed in that way, sign in one more time to get them.
- **Console errors are gone after you leave the Tasks page or when the Skills panel is not there.** Auto-refresh on Tasks stops cleanly once you close the page, and the Skills panel quits early if its container is missing.
- **NotebookLM stays signed in past a few hours.** The session you paste is now stored in the connection's own file, which only your account can read, so cookies that Google rotates get saved. Current connections move to this on their next start, and you do not have to paste again.

## [1.74.0] - 2026-11-27
### Added
- **Pick the mic and speaker for calls.** In Settings, Voice, pick the mic and speaker right beside Test mic and Test speaker. If the picked device is unplugged, Naota falls back to the system default. iPhone and Safari choose the speaker themselves, so only the mic list shows there.
- **The bot checks with staff first, then answers the customer.** If a customer asks something only a person can answer (a price, stock, an open slot, a delivery date), the bot sends that question with a short code to the staff contact and tells the customer it is checking.
- **Staff reply, and the customer gets the answer.** When staff reply to the bot's message, or send a message with the code, the bot relays it to the correct chat in its own voice and logs it in the inbox. A question with no answer after 24 hours expires.
- **Choose the staff contact on the bot form.** There is one new field, chosen from the personal Zalo or Telegram chats the bot handles. The bot must have Full power. If no one is chosen, the bot behaves just as it did before.
- **Bots keep track of questions still waiting for an answer.** If the bot or a staff member asks a customer something in a group and the reply arrives an hour later (even a short one with no question mark), the bot still sees it as the answer and thinks about replying.
- **On Messenger, Zalo OA and Telegram, bots now send a few short messages,** just as on personal Zalo. A reply under a post is still a single reply.
- **You can set the time between two owner bells** on the bot form (Auto-judge mode). Leave it blank for 10 minutes, or set 0 to ring every time.
### Fixed
- **Bots remember the whole chat.** What staff write from the Zalo OA app, the Page inbox or the Naota inbox now reaches the bot, even in a chat the staff opened. Before, the bot answered as if it knew nothing.
- **No double sending.** On every channel, if a tool already sent a photo, file or answer during the turn, it is not sent a second time when the turn ends.
- **Owner bells are no longer lost.** If the customer sends more hard messages while waiting, Naota rings once when the gap ends, with how many there were and the latest one, unless you already answered the customer.
- **Background jobs that need you now ask, rather than quietly retrying.** If a workflow step keeps failing its check, or a workflow is waiting for your approval, it turns into a question on the Tasks page and in the bell. Once you answer, the job continues.
- **Reminders and loops made in an assistant's chat run on that assistant's own model and thinking level.** A loop's check still runs on the background model.
- **ChatGPT knows its thinking levels right after Naota restarts**, without waiting for the Models page.
- **Naota on Windows no longer burns CPU when its port keeps failing to accept connections.** After each failure it waits a moment before trying again.
### Improved
- **Messenger tells you when customers' messages do not arrive.** When the Page writes to several people and none of their messages reach Naota, the bot card shows a warning: Meta may only be delivering messages from people with a role on the app, so request Advanced Access for pages_messaging. It clears itself once an ordinary customer's message arrives.

## [1.73.0] - 2026-11-27
### Fixed
- **Every chat window has its own model and reasoning level.** Changing it in one window no longer changes other windows, the Models page or the assistant's file. A chat with an assistant uses that window's level, or the assistant's setting if the window has none.
- **Choosing a model in the composer leaves the usage order alone.** Before, the chosen card jumped to the top as the main model. Now only the Models page changes the order, and work drops to a fallback card only when the card above has no quota left.
- **Background work now follows the usage order.** It begins on the background model you set. When that runs out, it moves to the main model, then fallback 1, 2... Before, the main model was tried last.
- **A card that steps in for one out of quota uses its own level** from the Models page, in chats, assistant chats, teams and chatbots.
- **Assistants keep their reasoning level when they work alone.** Before, team turns on ChatGPT, Grok Build and Antigravity ignored it, workflow steps on API models had reasoning turned off, and chatbots used the model card's level rather than the assistant's.
- **Kanban jobs handed to an assistant use that assistant's model and level**, instead of the background model at "low".
- **Old chats with an assistant now use the assistant's current model.** Before, each chat kept a copy of the model from when it opened, so changing the assistant's model did nothing. A model you chose by hand in a window still stays.
- **A ChatGPT turn no longer ends as an empty bubble with no reason.** When Codex stops midway or reports an error and then goes quiet, Naota says so; an empty answer is asked once more, then the owner is told to try another model.
- **Messenger docs:** they now explain how a Meta app looks without Advanced Access (only Staff messages, and customer names shown as numbers), and include an App Review template for `pages_messaging`.
- **On a phone, the Assistants page toolbar fits on one row.** The "New conversation" button that did the same job as the header + has been removed, "Documents & Learned" is now only the paperclip, and the right panel toggle stays on the same line.
- **With the Assistants page open, the header + opens a new conversation with the selected assistant.**
- **Naota on Windows no longer goes offline until restarted.** A connection dropped at the wrong moment, common right after the PC wakes up, used to make the server stop taking new connections while it kept running.
- **Grok causes fewer freezes.** Checking which Grok version is installed no longer locks up the whole app for several seconds.
- **On Windows, the 5 most recent log files survive restarts**, so you have a record when something breaks.
- **Zalo OA chats in the Inbox show the customer's name, not a bare id.** One refused name lookup used to leave the name empty until a restart. Naota now retries after 10 minutes, reads the name from the OA's message history when Zalo refuses the profile, and names older chats when the bot starts. A name the owner set is kept.
- **Chats that the Page or the OA started (auto replies, greetings, ad messages) now show the customer's name instead of a long number.** This applies to Messenger and Zalo OA. Older chats still shown as a number get their name when the bot starts.

## [1.72.0] - 2026-11-26
### Fixed
- **A post is never published twice.** If a post has the same text as one that went live on the same channel and account in the last 24 hours, Naota refuses to publish it again, whether a loop, a reminder or a chat asked. Changing only the hashtags still counts as the same post. Comments and replies to customers are never blocked. A failed post can be retried right away.

## [1.71.0] - 2026-11-26
### Added
- **A link can open a single Inbox conversation.** A report containing a `#ht=<conversation id>` link now goes directly to that customer's chat.

## [1.70.0] - 2026-11-25
### Added
- **Pin messages to the top of a chat, like Zalo.** A pin bar sits above the chat on the Chatbot, Partners and Chat pages; tapping a pin jumps to that message. On a phone, press and hold a message to pin it.
- **Pick the default brain for Naota Gate** on the Connections page, so notes from claude.ai or ChatGPT no longer land in the brain you touched last. With several brains, the outside AI asks you before writing.

### Fixed
- **Stop really stops:** messages typed while Naota was answering no longer start a new turn by themselves, and they stay in the chat to send again.
- **Several partners at work fold into one row**, and the empty band under the input on phones is gone.

## [1.69.0] - 2026-11-25
### Added
- **Send images and files to customers from the inbox** with the + button in the reply box, through the customer's own channel (up to 25 MB a file). Ask Naota in chat to "send the customer the price list" and it sends the file from the brain.
- **Facebook and Instagram comment threads show their post** under the chat head. A pack from the Naota Store can add new inbox channels, and its install screen says what the channel may do.
- **Naota hears voice messages when it reads personal Zalo history.**

### Fixed
- **Zalo bots misbehave less:** no stray work files, no 10 minutes of silence after a long answer, photos and voice messages no longer arrive as empty files, and Zalo OA sees the photos customers send. Stats no longer count Naota's own messages as manual replies, and Codex reaches Naota's tools again.

## [1.68.0] - 2026-11-25
### Improved
- **Antigravity answers much faster.** Each chat keeps a process ready and resumes its own conversation, so from the second turn the first word arrives in 2 to 3 seconds. While you wait you see what the model is thinking, and every step says what it is doing.
- **Antigravity remembers the whole of a long chat**, files it read and commands it ran included.

### Fixed
- **The ChatGPT model list comes from the account in use,** and opening the picker loads a fresh list.
- **Background jobs are more honest:** a blank result no longer counts as done, the job card in the chat and on the Tasks page turns yellow when a result was not checked, and a Team job stops with an error when its plan has a broken assignment block. Claude opens fewer needless new threads.

## [1.67.0] - 2026-11-24
### Improved
- **Naota restarts about 13 seconds faster.** The Docker image now ships its code precompiled, so an update no longer leaves you waiting before you can use it.
- **The chat turn right after Naota trims a long conversation no longer starts from cold.** Naota opens the new session ahead of time as soon as it knows the next turn needs one. Switch it off with `NAOTA_WARM_NEW_THREAD=0`.
- **The dashboard is lighter to open.** Code for the Partners page, the Skill editor and the Messenger card now loads only when you visit them, so about 10% less code runs at start. The three counters on the home screen no longer download the full agent list either.
- **Naota now records why a chat turn had to wait** (new chat, just trimmed, idle too long, settings changed), so the next fix lands on the real slow spot.

## [1.66.0] - 2026-11-24
### Added
- **Facebook Page posts can be scheduled in Facebook's own calendar.** Text posts, one-photo posts and multi-photo albums can all be given a time. The post then waits in the Page's Meta Business Suite calendar, not in some other tool's queue. A time without a timezone is read in your timezone. A time that is too soon (less than 10 minutes away) is rejected, with the reason, before anything goes out.
- **The new `fb_page_scheduled` tool shows posts still waiting to go out.** It lists scheduled posts in time order, so you can check them against a sheet or get the id of one to cancel or change.
- **Notifications learn from how you use them.** Every phone notification records whether you tapped or swiped it away. A kind you ignored 5 times in a row, or opened less than 20% of the time, stops buzzing, and Naota Core says so in one line in its chat. Undo it in the bell's filter. An urgent notice is never silenced this way.
- **Buzzes have a daily cap**, 8 unless you change it in the filter (5, 8, 12, 20 or no cap). Once you pass it, anything not urgent waits for the digest; urgent notices still buzz.
- **A digest arrives at 11:30 and 17:30.** Notices that deserve a look but are not urgent are bundled into one buzz, for example "5 notices worth a look in the bell: Job results 3, Assistant suggestions 2". You can switch it off in the filter.
- **The bell's filter now shows the past 7 days:** the number of buzzes, how many you opened, and which kinds you opened least.
### Fixed
- **The Zalo OA webhook can be saved.** Zalo's Check button now gets 200 even before Naota has the OA secret key (unsigned events are still dropped and reach no bot), which ends the deadlock: Zalo shows the key only after the webhook is saved, and Naota needs the key to create the channel.
- **The Zalo OA and Messenger forms now warn you about a .ts.net address.** A Tailscale address works only inside the tailnet, so Zalo cannot reach it (HTTP 408). The form tells you to use your own domain or a Cloudflare Tunnel instead.
- **Photos customers send on Zalo OA are no longer saved as 0-byte files.** Naota retries like a browser, tries the thumbnail, and when it still cannot download, keeps Zalo's original address in the message instead of saving an empty file.
- **Zalo OA no longer loses links that customers share.** The link card is read, with its title and description, even if Zalo does not place the address under `url`.
- **Store updates now actually ring the bell.** Before, the default "urgent only" filter put this notice under Filtered. Now pressing it opens the Store at the "has an update" group.
### Improved
- **Both notification lines now carry meaning.** Line one is the result and its number. Line two is what you should do, or it is left empty. Reports are no longer chopped off halfway through the second line.
- **A chat answer is titled with its chat instead of "Naota"**, and its second line is the conclusion, not the opening. Each chat buzzes at most once in 10 minutes, and "Chat answers" has its own group in the filter to lower or turn off.
- **Urgent must have a reason:** an error to fix, money, a customer, a question waiting on you, or a deadline. With no reason it drops to important. If a job marks itself urgent on more than half of its runs, it loses urgent.

## [1.65.0] - 2026-11-24
### Added
- **Say "rerun the CI" and Naota reruns the PR's red jobs.** Naota follows the result as usual. The GitHub token needs Actions set to Read and write.
### Fixed
- **Codex chats no longer miss MCP servers you added straight to Codex.** Servers in `~/.codex/config.toml` (Composio or Notion added to Codex directly) could always be called, but Naota's tool search and connection list never named them, so the model said there was no tool. Both now name them and say how to call them directly, like the Claude account connectors.
- **The Effort slider thumb is centred now.** It sits in the middle of the track at every height and matches the stop dots.
- **Grok Build and Antigravity chats no longer miss MCP servers you added straight to those CLIs.** Servers in `~/.grok/config.toml` or `~/.gemini/config/mcp_config.json` (Composio or Notion added to the CLI directly) could always be called, but Naota's tool search and connection list never named them, so the model said there was no tool. Both now name them and say to call them directly, like Codex and the Claude account connectors.
- **The phone no longer buzzes while you read on the computer.** Every answer used to reach the phone even while that very chat was open on the computer, so talking and chatting made the phone ring non-stop. Each Naota tab now tells the server which chat you are viewing: while you are viewing it on any device, an answer in that chat pushes to no device. Once you step away (tab hidden, another app, no mouse or keyboard for 2 minutes) notifications work as before. Background results, reminders and urgent notices still arrive as usual.
- **A pasted image no longer overlaps a suggestion that is showing.** When the attachment strip appears, the grey suggestion moves with the box and gets pushed down.
- **Teams that need approvals run on ChatGPT (Codex) even when Codex has MCP servers of its own.** One server outside Naota in `~/.codex/config.toml` (such as `node_repl`) used to refuse every Work step and send the owner to Claude Code. Naota now switches those servers off for that run only and leaves your config file as it is, as workflows already did.
- **Team turns that are text only on Codex no longer say "code-mode host is disabled".** Newer Codex still gave the model its run-code tool when only the host was off, so the model used it and told the team it could not read the config. Now text-only turns turn code mode off completely.
- **Tool search no longer misses apps behind Composio.** Composio shows only a few shared tools (search, run, connect an account) while hundreds of Gmail, Notion, Slack, GitHub... tools sit hidden behind them. Asking for "gmail" used to return Resend and "send a slack message" returned Zalo, so the model said the app was not connected. Naota now reads the apps you connected in Composio, puts the Composio gateway first with a two-step guide when you name one, and suggests a connected app when you only describe the job ("read my latest email").
- **Connectors on the Claude account are matched by what they do, not just their name.** "Read my latest email" now goes to the Gmail connector and "appointments this week" to Google Calendar, and a Composio connector on the Claude account is picked when you mention Notion, Slack, GitHub...
### Improved
- **If a CI job fails on GitHub with no log, it is rerun once by itself.** This is how a private repo looks when it has no Actions minutes left or has passed its spending limit. The fix round explains why the log is missing, so the model stops guessing about a code bug.

## [1.64.0] - 2026-11-23
### Fixed
- **Notices containing a link stay inside the card.** A bell card shows the link's text instead of the full address, and long words wrap within the card.
- **The Effort frame is balanced now.** "Recommended" was moved up next to the selected level, so there is no blank line left below the slider.
- While you scroll, the model list no longer shows a half-cut strip of text above the search box.
### Improved
- **On a phone, the chat box uses two lines.** The text box is on the top line, and plus, mic and send are on the line below. On a computer it stays one row. This covers the main chat, Teams and Conversations.
- **The pinned folder and GitHub repos now sit in a tray above the composer**, like in Claude's app. The tray has a row of its own, so on a phone both names show even when both are pinned.
- Below the composer, only the model, Effort and the plan usage ring are left.
- **On a phone, model, Effort and the plan ring are back to three buttons**, just like on a computer, with slightly smaller text so the full model name fits. Every button opens a sheet of its own.

## [1.63.0] - 2026-11-23
### Added
- **Claude Code connects with a long-lived token.** The Claude Code card on the Models page has one **Connect Claude** button. Naota shows a link, you sign in to claude.ai and paste the code. The token lasts a year and is never signed out midway, so bots and background work no longer stop.
- **Paste a token** takes one made on another machine. It is stored encrypted and never sent to the browser.
- **Extra Claude accounts use a long-lived token too.** **Add an account** and **Sign in again** get a one-year token for that account alone, and each turn runs on its own account's token.
- **A reminder before the token ends.** The account row shows the expiry date; a week before, the bell reminds you once a day and **Get a new token** is all it takes.

### Improved
- **The "Runs on" choice is gone from the Claude Code card.** To pay per use with an API key, use the **Anthropic (API)** card. A machine on the old sign-in keeps working and gets a **Switch to a long-lived token** button.
- **Days left are rounded up:** a fresh token reads "365 days left".

## [1.62.0] - 2026-11-23
### Security
- **A lost password no longer lets a stranger create an account.** The account form opens only on the machine running Naota, or for 24 hours after the reset tool. Saving settings can no longer erase the owner's password.
- **The security log records the real visitor IP** behind Cloudflare, and every GitHub connect, switch and disconnect.

### Improved
- **The inbox shows which messages the AI wrote and which a person wrote,** with the agent's icon and name on every channel.
- **A failed GitHub check reads "Could not check",** not a false "Not connected".

## [1.61.0] - 2026-11-23
### Fixed
- **Bots no longer post a model's sign-in error into a customer group.** When a model loses its sign-in the customer gets nothing, the turn runs on another connected model, and your bell says to sign in again on the Models page.
- **A model signed in later is really used as a fallback.** If Claude Code and ChatGPT both lose their sign-in, bots, background jobs and workflows move to Antigravity, in the order the Models page shows.
- **ChatGPT no longer signs itself out** after Naota refreshes its token.
- **Phone dictation records for real from the first press,** with a moving wave like the ChatGPT app.

### Improved
- **Stop gives the text back almost at once,** without waiting for Claude Code or Codex to rewrite it. A Gemini key now hears the dictation mic too.

## [1.60.0] - 2026-11-22
### Improved
- **The mascot takes the NAOTA logo shape**: the old orange star becomes a rounded square in NAOTA yellow on the Tasks page, the mascot at the screen edge and the Give a star card. A device still on the default star switches after the update; anyone who picked another shape or colour keeps it. The star is still in Settings > Mascot.

## [1.59.0] - 2026-11-22
### Added
- **Naota can click and fill forms with a stored cookie** (needs the Playwright connection). Each card on the Cookies page has its own switch, and older cookies stay read-only until you turn it on. Customer chatbots never get the signed-in browser.
- **Naota can run read-only scripts (`naota_code`)** that chain read calls and return only the result, saving tokens. Isolated, at most 40 calls, off with `NAOTA_CODE_MODE=0`.
### Fixed
- **Background jobs no longer stall on steps only you can do** (listening, approving, a file too large for a tool). Those steps move to a **Left for you** section on the job card, with a ring.
- **Team steps and Kanban jobs retry on their own after a brief network drop.** A tool call with a source prefix no longer falls back to another account, and the Hostinger install file is smaller so hPanel does not refuse it.

## [1.58.0] - 2026-11-22
### Added
- **Block, Leave group and Delete right in a chat's Info panel**, like the "..." menu in the list. Leaving a Zalo group also deletes its chat from Naota, and a deleted chat no longer comes back by itself.
- **The bot can step aside when staff answer from the Zalo OA app or the Page inbox.** Put minutes in the "Step aside after you type" box and the bot stays quiet that long, then answers again. Off by default.
### Fixed
- **The personal Zalo bot no longer says "no information" after you typed by hand**, and choosing who a bot replies to now opens on direct messages.
- **Facebook Pages uses every connection that is on** and skips one that is off. Webhook instructions can be up to 5,000 characters, and `NAOTA_BOT_MAX_IMAGES` sets how many images a bot sends.

## [1.57.0] - 2026-11-22
### Improved
- **The chat box is one row, like Claude.** Only +, the text box, the mic and send stay inside. Model, Effort and the usage ring move under the box on the right; the pinned folder and GitHub repos sit on the left. The box also sits closer to the bottom of the screen.
### Fixed
- **A clear X to remove a repo**, on the chat box, in the picker and on the Teams page. A stray tap on a repo row no longer drops it, and a new pick no longer "jumps back" to the old repo.
- **The plan usage ring no longer stays red after switching models.** One model hitting its own limit no longer paints the whole plan red.
- **Long chat answers ring the phone again** when you are not looking at that chat.

## [1.56.0] - 2026-11-21
### Added
- **Connect Asana.** The Connections page has an Asana card on the official V2 MCP: Naota finds and reads tasks, projects and due dates, creates and updates tasks, and adds comments. Sign in from the dashboard; works on a VPS too.
- You make an Asana MCP app one time (roughly 5 minutes), and the card guides you step by step. It begins at Read-only.
- **Two-way brain sync now connects through your signed-in GitHub account.** On the Self-learning page, press Connect GitHub, then choose Create a private repo or Pick an existing one. You do not need to make a token or paste a URL.
- **Once linked, it syncs straight away and switches automatic sync on.** If a second machine chooses the same repo, it downloads the brain.
- **A token you pasted still works as it did,** and a button lets you switch to the signed-in account so the token never expires.
- **New "Forgot your current password?" line on the Account page**, just below Change password. On Windows and Mac it opens the install folder with the reset file already selected, so you only need to double-click. On a VPS, Docker or Hostinger it lists the reset steps.
- **Mac now has `reset-auth.command`**, which works like `reset-auth.bat` on Windows: it wipes the old password so you can choose a new one.
- **Claude Code and Codex sessions are saved into Naota automatically.** Each finished turn, your prompt and the agent's final answer, appears in History as "From Claude Code: ..." or "From Codex: ...", and feeds self-learning.
- **Setup is one "yes".** Connect Claude Code or Codex to Naota Gate and it asks whether to turn on Naota Sync; say yes and it installs itself on that machine, no command to type and no token to copy.
- **No quota spent, nothing lost.** Naota runs no model for it, API keys are masked before saving, and turns wait and resend when Naota is off. Its token can only save chats, nothing else.
### Fixed
- **Asking Naota to fix Naota's own code no longer ends in "cannot write to vuongtex/naota" on a user's install.** Every install used to clone the official repo, edit it for a whole turn and only fail at the push. Now an install without write access clones and edits nothing: Naota writes the bug report and suggested fix and hands you a link to a prefilled issue for the developer. Read it, press Submit, no token or extra access needed.
- **Facebook cookie cards load pages again.** When a page is opened with a card from the Cookies page, Naota now sends the navigation headers a real browser sends (`Sec-Fetch-*`, `Accept`, `Upgrade-Insecure-Requests`). Before, Facebook answered 400 before it even read the cookies, so a live sign-in still showed "last load failed".
- **Running the reset file no longer brings back the first-run wizard** (your models, channels and API keys are kept), and on a Mac the old password no longer returns on the next start.
### Improved
- The Auto and Sync images switches now apply straight away, without pressing Save.
- **The Plugins page is rebuilt in the Tasks page style.** A left column filters by status and source, All is one list sorted by name, and your own tools and Naota Store tools carry a tag.
- **Each row now shows just the name, a one-line description, the permission in plain words and a switch.** Tap the row to see its commands, version and Remove. Remove asks you first on the page, and you can undo it.
- **One "Add a tool" button gathers the three ways in:** Naota Store, asking Naota in chat, and a .zip file. The "Install from .zip" button still stands on its own beside it.
- **The browser and the offline listener now live under "Software on this machine"**, and their Remove button is no longer filled with colour. On a phone, the left column turns into a row of chips with a round + in the corner.

## [1.55.0] - 2026-11-21
### Improved
- **Messenger bots can tell which ad brought a customer in.** Whether it is a click-to-Messenger ad, an m.me link with a ref, or the chat box on a website, the bot sees the ad title or the link's ref. This works even when the customer reopens an old chat from an ad and types later.
- **The bot can watch videos customers send** (a few frames, and the speech too when a speech-to-text key is set), instead of just getting a link it cannot open.
- **Stickers and the like button (👍) are now read as reactions**, instead of being downloaded and described as a photo. On Instagram, the bot can tell when a customer replies to the account's story or mentions the account in their own story.
- **If Messenger rate limits or a send fails for a moment, the bot waits and tries again**, so the answer is not lost.
- **Slack bots reply in the correct thread.** Before, if someone posted in a different thread of the same channel while the bot was replying, the reply could end up in that other thread. Now each reply goes back to the thread where the question was asked.
- **Customers continuing an old thread are still answered after Naota restarts**, instead of being treated as people talking to each other.
- **The inbox shows Slack channel names** (for example #sales), and the bot reports being added to or removed from a channel, like Telegram. Text such as `a < b`, `@Kim` and links now reaches Naota exactly as typed.
- **If Slack rate limits, the bot waits and tries again**, so the rest of the answer is not lost. Apps built from the older guide still work. For channel names, paste the new manifest and reinstall the app (docs/en/29-slack-whatsapp.md).
- **In Telegram groups that use topics, the bot replies in the same topic as the question**, rather than dumping everything into General. In a group, the reply also quotes the message it is answering, so in a busy group you can see who it is for.
- **If a customer sends several photos together, the bot replies one time** and looks at all of them, instead of replying in two or three separate turns.
- **The bot can watch videos customers send** (a few frames, and the speech too when a speech-to-text key is set). Locations, contacts, stickers and polls now reach the bot as well; they used to be ignored.
- **If Telegram rate limits, the bot waits and tries again**, long replies are split where paragraphs break, and videos from the bot play inside the chat.
- **WhatsApp bots can read catalog orders.** Before, if a customer sent their cart, the bot ignored the entire order. Now it sees every product, the quantity, the total and the note. Shared contacts, WhatsApp Flow forms, and a location's name and address now reach the bot too.
- **The bot can tell which ad brought the customer** (click-to-WhatsApp ads) and which catalog product they mean, so its answer is on point.
- **A bot that is paused, or that you took over, no longer shows the customer "typing..." and then stays silent.** The typing sign shows only when the bot is truly replying.
- **If WhatsApp rate limits, the bot waits and tries again**, videos are sent so they play in the chat, and an image too big for WhatsApp is sent as a document rather than failing.

## [1.54.0] - 2026-11-21
### Added
- **Leave a Zalo group from the "..." menu of the Conversations page.** The chat history stays in Naota, under the Hidden filter.
- **Block is offered on every channel.** Messenger and Zalo block on the platform; other channels block in Naota: the bot goes quiet, the chat is hidden and new messages do not bring it back.
- **Unblock** is available for a blocked chat and brings back the reply mode it had before.
### Fixed
- **Telegram bot chats (and every other bot channel) show again in the history of the partner the bot uses.** A bot whose record held another spelling of the same brain (a full path from an older version, a trailing slash, or a brain folder that moved) answered as usual, but its chats never reached the partner's History column. Naota now matches the brain the chats are actually stored in, and a partner name with Vietnamese accents matches even when its file was made on macOS.
- **The red dot on the chat folder now appears only for a chat that is done and not yet read.** A chat still running shows its spinner and does not light up the folder, the "Ungrouped" row, its own row or the side menu. The chat on screen is not counted either. The dot shows once a run finishes and you have not seen it yet.
- **A reopened chat no longer quietly shows an old copy.** If the server is slow or fails, the chat tells you it is showing the copy saved on this device and offers a Retry button, rather than presenting old messages as up to date.
- **A chat that never finishes loading now says so.** After a few seconds Naota says the chat is taking long and offers Retry.
- **If one message cannot be drawn, the messages after it still show.** That message appears as plain text, the rest of the chat is all there, and the error is recorded on the Health page.
- **Profiles the system learns by itself stop saying "shop owner".** A profile now refers to the person in the chat as the subject and describes them, for example how they are addressed and what they call themselves. This also suits bots not used for business. Current profiles change at their next update.
- **Adding a second Zalo account no longer knocks the first one offline.** There were two reports, on 19 and 20/11/2026: each account had one bot in two brains. Right after the QR for the second account was scanned, the first bot's card said "Another session of this account keeps taking the Zalo connection" and the bot missed most messages, though no Zalo Web was open anywhere.
- **If you scan the QR with an account that is already connected, it is rejected at once**, rather than creating a second connection. The message tells you which connection has that account. To add a different account, open the Zalo app signed in with it and scan again.
- **Personal Zalo bots can read link cards.** When someone sent a link (which Zalo shows as a card with a title and picture), it was marked as "other" and the bot passed over it, even if the sender tagged the bot. Now the link card is read as a text message with its title, description and link.
- **The inbox and the history keep the link.** A link card no longer shows only the page's description: the link itself is there too, also for messages brought back from the history.
### Improved
- **"Ungrouped" can show a red dot as well.** If a chat that belongs to no project has an unread reply, a red dot now appears on Ungrouped in the project picker, the same as for a project. Reading the chat or moving it into a project removes the dot.
- **You can mark the chat you have open as unread.** The "..." menu of the current chat now includes this option as well. The red dot appears straight away and stays until you go to another chat and return, which makes it easy to flag unfinished work for later.

## [1.53.0] - 2026-11-20
### Added
- **Ask Naota in chat to run a script on a schedule.** For example "run check_shop.py every minute": the job runs the script directly with no model, so it is cheap and can run every minute.
- **A team job waiting on you can now get a reply, not just a retry.** Press **Reply** beside Retry. "Go on" makes the member repeat the step using your answer. "Ask back" asks a question first, and the job keeps waiting.
- Your answer and the question both appear in the team chat, below a quote of the reason the job stopped, so it is easy to follow later.
- **The Info tab of a team is short again, as in Zalo.** Pictures, Files and Links each show just the latest few, plus a **See all** button.
- **Storage view:** See all opens inside the side panel, with tabs for Pictures, Files and Links, a search box that does not care about accents, rows grouped by day, and 20 rows per page.
- Every file has a coloured tile showing its extension and its size, and shows **File is gone** if it was deleted or moved. Teams with over 200 files can now view every one of them.
### Fixed
- **Codex model lists include newer installed versions.** Naota compares the Codex CLI on `PATH` with the version installed in the user directory so newer models are not missed.
- **When you approve a workflow step on the Tasks page, the workflow continues without asking for approval again.** Before, every answer restarted the workflow from step one, so it halted at the same step once more. Now "Approve", "ok" or "yes" picks up from that step. If you ask for a change, the workflow still redoes the work with it, like before.
- **Workflow jobs on the Tasks page now wait for the plan to reset.** Before, a step that ran into a used-up subscription retried immediately, burned all three attempts within seconds and got stuck. Now the job waits for the plan to reset, and the waiting is not counted as an attempt.
- **Naota no longer gets stuck dropping connections because a stray copy holds its port.** On a Mac the copy launchd manages now stops a stray Naota and takes over; any other extra copy exits at once, before its startup runs.
- **On a Mac, updates now always restart through launchd**, even if the launchd check fails, so no copy is left running outside launchd.
- **Naota Store is no longer blank when no password is set.** Installing a pack needs a real sign-in, so the Store was shut with no reason given. It now says a password is needed, with a Set a password button that opens the Account page.
### Improved
- **Scheduled jobs now keep their full result instead of cutting it at 2,000 characters.** The next run still reads just the beginning, but it now knows the result was cut.
- **On the Tasks page, a repeating job that skipped runs now shows "N missed".** Before, if one run was late or took long, the following runs were skipped without anyone knowing.

## [1.52.0] - 2026-11-20
### Added
- **Videos on your Page can carry a cover image.** Give the video tool a .jpg or .png thumbnail, and it can also post the video as a Reel. You are told clearly if the cover went on or not.
- **Naota can message a customer straight from chat.** Ask "tell Lan size M is in stock" and it finds the chat in the inbox and sends through that chat's own Messenger Page, Instagram, Telegram or Zalo bot, as if you typed it in the inbox. Before, Naota said it had no Messenger send tool and asked you to paste the message yourself.
- **The message is recorded as yours, and that chat's bot keeps running.** Only you can ask for this: a customer talking to a bot can never read or message other customers, and Naota sees only the chats of the brain in use.
- **Links Naota sends on WhatsApp show a preview card** with the page's title and picture, instead of a bare link.
- **Replies you confirm teach the bot.** In the Inbox, the draft box has a "Bot learns this" tick that starts on. When you send a reply that holds your order, or one you rewrote, it goes into the Agent's documents (file `tri-thuc-chatbot/<agent>.md`). If a different customer later asks the same question, the bot replies the way you approved. For something that concerns just one customer, untick it.
### Fixed
- **Bot cards show the Facebook Page name instead of its numeric ID.** A Page added by pasting its token only stored the ID, so the channel chip showed a string of digits. Each time the bot starts, Naota now keeps the Page's real name and the chip shows it. A label you set yourself (a short name) still wins, and the ID shows when you hover the chip.
- **Press draft and the reply now obeys what the owner typed.** Write "schedule confirmed 8pm on the 21st and 22nd" and the draft states that schedule. It no longer says "I have no confirmed schedule yet" only because no document held it or the bot had said earlier it was checking. What the owner just ordered wins over the documents and over past chat, and there is no banned phrase list. Rewrite obeys it as well.
### Improved
- **"AI draft" is now "Naota draft"** on the composer button, the mode above the chat and the lines of the draft.

## [1.51.0] - 2026-11-20
### Added
- **Math formulas look like math in chat.** Anything written as `$...$`, `$$...$$`, `\(...\)` or `\[...\]` now appears as proper fractions, roots and powers, not raw code. KaTeX is fetched only when the first formula shows up; with no internet, you still see the source text. Prices such as "$5 and $10" stay untouched.
- **A link that opens one task.** An address like `#task=<id>` opens the Tasks page and then that item: one of your own tasks (`m:`), a reminder (`r:`) or a job Naota does (`k:`). An outside page such as a home-made dashboard can lead straight to a task instead of only to the Tasks page.
### Fixed
- **Calling `naota_team` no longer says "does not exist" when the hub runs in lazy mode.** With many tools the hub hides most behind its search tool, but assistants call them by name and got an error. A call by name now reaches the right tool, through the same permission layer. The quick reminder cancel works again in lazy mode too.
- **You can put /goal and /plan in the middle or at the end of a message.** Before, they only worked as the first word, so "...do it for me /goal" was sent as an ordinary chat. Everything else in the text is used as the goal.
- **A skill, agent or workflow you install during a chat can be called with "/" inside a sentence straight away.** If the page sees a name it does not know, it refreshes its list before sending, rather than handling the name as plain text.
- **You can drop the prefix from agent and workflow names.** Typing "/seo-pro" opens the seo-pro agent, just like "/agent-seo-pro" does.
- **A command followed by punctuation is still found.** Both "/viet-email," and "/goal." are recognized.
- **Zooming into a chat image keeps it in place.** At actual size, a picture smaller than your screen stays in the middle, and a bigger one opens where you clicked.
### Improved
- **The bell is far less noisy.** Answers from chats, partner chats and teams stop going to the bell. Instead, a **red dot** appears on Chat, Partners and Team in the menu, the same kind of dot each chat already had.
- **A scheduled job does not ring each time it runs.** Its result still lands in its chat or on Telegram. The bell only rings if the job fails for good, or if the run finds something that needs your action.
- **Notice titles you can actually read.** Every run writes a short headline about what happened, not "Checking...", and the card stops showing the title a second time underneath.
- **Chats you have not read jump to the top of the history.** Any chat with a red dot is now in an **Unread** group just below Pinned, even an old one that would have been on a later page. After you read it, it returns to its usual spot by date.
- **Typing while Naota works turns the Stop button into Send** in the same spot, saving room. Empty the box and Stop comes back.
- **The Learned and Documents tabs list 20 items per page now.** Long lists get a search box (Vietnamese marks are ignored), and the Add button is at the top, so you never scroll to the bottom to add.
- **Learned notes are quicker to look through.** You can filter by Fact, Decision or Term, every kind has a colour of its own, and notes you wrote have an orange bar down the left side.
- **Notes, lessons and document descriptions open in a large edit box.** This takes the place of the browser's single-line prompt. You see all the text, a character count and the note type, and Ctrl+Enter saves. On a phone the box slides up from the bottom.
- **Naota finds the right tool far more often when many sources are connected.** Everyday requests such as "today's POS revenue", "Zalo message history" or "Google Ads cost" now reach the right tool, even when tool descriptions are in English. On 55 real test requests, hits rose from 20 to 55.
- **Name a source and you get a list of its tools**, and many accounts of the same kind (three POS shops, two Zalo accounts) are grouped on one line so other tools are not pushed out.
- **Calling a tool without its source prefix or with a typo still works** when only one tool matches; with several matches Naota names them to pick from. Search results are also shorter, so tokens stay low.

## [1.50.0] - 2026-11-19
### Added
- **Bots now read files your staff send to customers on Zalo OA and Fanpage.** If a PDF, Word or Excel quote, or a photo, goes out from the OA app or the Page inbox, it appears in the Inbox (marked Staff), and the bot knows its contents when the customer asks. Photos are read by a connected brain that can see images.
- **Bots read PDF, Word and Excel files that customers send**, rather than only knowing "there is a file".
- **Each assistant on the Partners page now has a Learned tab.** The button in the top bar is now called "Documents & Learned". This new tab shows what the assistant figured out on the job, the very lessons it uses, and where each one applies (private chat, a team, everywhere). You can edit, delete or add a lesson there, the same as on a project's Learned tab.
- Lessons you add apply everywhere. When you edit a lesson it becomes yours, and it is never dropped if the list fills up. If you delete a lesson, the assistant stops using it and will not learn those same words again.
- **Naota Store has an All tab.** It comes first, puts every assistant, skill, workflow, tool and connector in one grid, and the Store opens on it. Its search box covers the whole Store, and each card says which kind it is.
- **If a search in one tab finds nothing, it offers to search All.** The button tells you how many matches the other tabs have, and your typed words stay in place.
### Fixed
- **The Jobs tab of an assistant now logs every run it began by itself.** Before, the Auto block might say "Worked on its own 1 times today" while the Jobs tab was empty, since that tab only read goals, team jobs, chat jobs and workflow runs. Now every look around or self-review shows as a card under the Auto source, with its outcome: work it did, a message to you, a job it suggested, or nothing to do. The number for today always matches the cards, since both come from the same ledger.
- **The waiting icons on the Chatbot page turn again.** These had stopped moving: the "AI is writing..." button, the Send button on the draft, the mic while it transcribes, and the customer profile card.
- **Playwright no longer says "browser not installed" right after Naota downloaded one.** Naota now hands Playwright the exact browser file it downloaded, so the two can run on different versions. A browser you chose yourself is left alone.
- **The repository picker in projects and teams is shown in full now.** Before, the "Selected" part looked like a thin strip, and the list below it would not scroll down to the last repositories. Now every row is fully visible and the list scrolls, in project and assistant documents, in the create-team box and in team chat.
- **You can install one Store pack in more than one brain.** Before, a pack installed in one brain looked "Installed" in a second brain, with only Turn off and Uninstall, so its assistants and skills never got to that brain. Now the card has "Install in this brain". An update to the pack moves every brain that has it to the new version and keeps your edits. Uninstall takes it out of every brain, and the confirmation lists each of them.
- **The Chatbot group picker stops showing raw ids.** Before, a ticked group that the search box hid, or one older than the latest 80 chats, appeared as a long number. Now each group keeps its real name from the inbox, and a group whose name is unknown shows "Group …" plus the last part of its id.
### Improved
- **One step to turn it on:** for Zalo OA, enable the `oa_send_text`, `oa_send_image` and `oa_send_file` events in the app's Webhook section. For a Fanpage, click **Repair** on the checklist so Naota turns on `message_echoes`.
- In the Partners page documents drawer, the tabs are placed above the "Of the assistant / Only this chat" switch, because that switch is only for the Documents tab.
- **Reuse a Google key for every Google service.** The "Reuse this key" row now sits at the top of the form, shows on Google Ads, Analytics, Merchant Center and Search Console too, and borrows a key (service accounts included) saved for any other Google service. Google shows a client secret only once, when it is made, so the key kept in Naota is often the only copy left.
- **Swap a key straight from the connection.** On Gmail, Calendar, Analytics, Ads and the others, "Reconnect (sign in / change key)" now opens a form to change the key. Choose a key you saved for a different service, or paste a fresh one, and then sign in again.
- **You are warned before losing a key.** If you delete the last connection holding a Google key, the confirmation tells you, and explains how to keep it.
- **In the inbox, "AI reply" and "Rewrite" now let you see what the AI is doing.** In the spot where the draft will land, an "AI is writing" box shows a pulsing icon, the step it is on (reading the chat, checking documents, looking at the customer's photo, writing the reply), the seconds passed and three moving lines. After 25 seconds it tells you calmly the AI is still writing, so no one assumes it is broken.
- **Drafts arrive a bit quicker:** looking up documents, loading the plugin context and viewing the customer's photo now happen at the same time, not one by one.

## [1.49.0] - 2026-11-19
### Fixed
- **The Usage page's estimated saving now fits what is actually sent.** Before, Optimized only counted the short rules and left out the base sent along with them (chat channel rules too), so every brain showed 84%. Now a brain on an API key gets the true number, and a subscription plan (Claude Code, ChatGPT...) is told clearly that the full rules stay, and only memory and skills load just the parts needed.
- **The total of tokens saved stops treating every Max-level turn as a shortcut turn.** Only simple questions use the shortcut, so the total is priced at Optimized; the measured section of the page still shows the shortcut's real saving.
### Improved
- **On an API-key engine, background jobs send roughly 60% fewer fixed tokens.** Kanban jobs, loops and reminders that do work now carry a short set of background rules, not the full chat rules, on each tool call. All the rules about acting are kept: do only the job inside its permission level, never make up numbers, report to the person who gave the job, no empty promises, no jobs made without being asked, new plugins always off. A real model was tested on 7 sample background jobs, and the results matched the full rules.
- **Nothing changes for subscription engines.** Claude Code, ChatGPT, Grok and Antigravity still get the full rules. This begins on roughly 10% of background jobs and obeys the Off level.
- **Long skills load selectively, chosen by Naota before loading.** For a menu-style skill such as the agent/loop/plugin builder, Naota loads only the part a request needs plus every rules section (and any part it says to create first, such as the agent template for a workflow), about 47-63% lighter. Measured with a real model on 7 kinds of request, answers as complete as with the whole skill.
- **Every language alike.** The choice does not lean on Vietnamese or English: it reads every script (Chinese, Japanese, Korean and Thai included), matches words with inflected endings (Russian, German, Turkish, Korean), and finds filler words from the skill itself. When someone asks in another language than the skill, the model sums up the task in the skill's language so Naota picks the right part. When unsure it loads the whole skill as before, and a skill that is one procedure always loads whole.
- **It learns as you use it.** If the model keeps asking for a part, that part is loaded at the start next time. This begins on roughly 10% of chat sessions and obeys the Off level.
- **Long turns cost fewer tokens, on every brain.** When the model calls the same tool with the same arguments and the result is identical, it gets a one-line reference instead of the whole text again. The tool still runs every time, so changed data always reaches the model in full. For Claude Code and Codex this happens at the hub, and Naota forgets the turn's record whenever they compact their conversation.
- **Smaller JSON.** JSON results that are indented or escaped are written in a compact form with no change in content. Files, terminal output, web pages and skills are left exactly as they were.
- Picking **Off** on the Usage page switches off both savings. The amount they save appears in that page's tool results line.

## [1.48.0] - 2026-11-19
### Added
- **Team chats get an @ button.** If an assistant tags you and that message has scrolled away, a round @ button with the count of waiting messages appears at the bottom right. Tap it to go to that message and tap again for the next one; it disappears when you have read them or answered.
- **You can see each member's model in the Team tab.** Below every assistant's name is the engine and model it uses, labelled "Main model" if it has none of its own, so watching the whole team is simple.
- **Answer an approval card in the team chat.** The card has two big buttons with icons: Approve and Reply. Reply opens a box inside the card with three choices: Ask (a question in the chat that quotes the card and calls the member who asked, the card keeps waiting), Change (asks for changes as before) and Reject. Each choice offers a few quick answers. The quote button on a line (Will do, Impact) asks about that exact line. Ctrl or Cmd + Enter sends, Esc closes. No more grey browser prompt.
### Fixed
- **A team opens without getting stuck on "Loading the team's messages".** Before, each open added up every model call the team had ever made, which got slower as the team aged, even though the page stopped showing those figures. Now opening a team leaves that step out.
- **The team Info tab does not get stuck on "Loading..." any more.** If a team opened on Jobs, its images, files and links now appear the moment you move to Info.
- **The / skill list in team chat no longer piles up.** Every skill has one line for its name and one for its description, a long name is cut with "...", and a long list scrolls.
- **On a phone, the "Showing one job's messages" bar fits on one line**: the job name, one icon for its acceptance and usage, and an X to show all messages again. Before, it used three lines and pushed the chat down.
- **In the job pill's details, tapping a job's title or "Open the Jobs tab" now opens it;** before, the details simply closed.
- **A job you have answered does not return to the pill** while you are viewing a different job's messages. If a job has no message yet, the chat tells you.
- **The reply suggestion stops covering the "is typing" line** when that line appears above the input, both on the Teams page and in the main chat.
### Improved
- **The team's settings tab is much shorter and saves itself.** Advanced is gone (acceptance, usage, limit numbers, the deputy's detailed rights, the limits table, the reply log): Naota keeps its automatic defaults, and the deputy's rights follow the three levels. Name and description save when you leave the field, pause is one switch, there is no Save button. Archive and Delete stand apart at the end in a red-edged box. The two "outside actions" choices are choice cards like the three levels.
- **A reply stopped by a limit no longer offers "Open the team limits"**, since there are no numbers to open; Try again stays.
- **A team no longer has a daily reply cap.** A team that used its 100 replies of the day used to stop every member with "The team has used up its replies", and "Open the team limits" only raised it a step at a time. There is no daily cap now, also for a team that saved a number before, through "Give more turns", or in the deputy's rights. The caps of one job stay. A job stopped by the daily cap goes on with "Give more turns" or "Try again".
- **The button for tagged messages has moved to the top.** It is a round button with an up arrow, with "@" and the count under it, like in Zalo, because tagged messages are usually higher up. It appearing or disappearing never shifts the messages you are reading.
- **A team first loads just its newest messages, then older ones as you scroll up.** Close to the top of the chat, the next page loads on its own and you stay on the same message, the same as in the main chat and the Chatbot page. While it loads, a "Loading older messages..." line appears.
- **Team jobs now run at the same time.** Each job handed to a team begins right away, including jobs for the whole team (before, these queued behind each other because they all counted as the deputy lead's).
- **Jobs only wait when they need a result:** steps of one job that follow in order still wait for each other, and a job you phrase as "after … is done" or "one by one" still waits for the earlier jobs. Every assistant handles the parts it was given, in that order.
- **There is no longer a limit on jobs per team (it was 3) or on teams working at once (it was 4).** When a step needs an assistant that is busy on another job in the same team, it now waits in line rather than stopping as "busy too long".
- **The team Jobs tab now works like the Tasks page.** Every job is a card, and just below it you see what each member is up to: done, working or waiting in line, plus what they were asked. Jobs that need you are shown first.
- **Text buttons are now icons.** Edit, acceptance, cancel, priority and move to Archive are shown as icons; the only text button left is on a job waiting for you. The Info, Jobs and Team tabs have icons too, and Jobs shows the number of open jobs.
- **Tap a finished job to see a summary:** when it finished, what came out, and who did which part. Finished jobs and the Archive come in pages of five jobs.
- **The Archive is not cut off at 30 jobs any more**, and it gets a search box when it is longer than a page. "Delete all" sits on its own at the bottom.
- **A new message in a team is read right away.** If a member is still writing a reply to the last message, it stops and answers both at once, with the newest one given priority. You no longer wait for the first reply before the next message gets read.
- **A deputy working on a job step reads the new message at its next step,** so how the work is done can change partway through. The status line shows "Read mid-way".
- **An approval request you answered stops ringing.** Pressing Approve, Change, Reject or a Reply question on the card marks its bell notice as read. The same happens when a request expires or is cancelled.
- **The deputy is easy to spot in team settings:** placed just below the owner, on a coloured row with an accent edge and a star badge.
- **Team jobs collapse into a single pill just above the composer,** the same as background work in the main chat. Tap it to see the details: why a job stopped, the button that fixes it, and who is working.
- **A job waiting for you drops off the pill once you write in the chat after it stopped.** It remains in the Jobs tab until it is sorted out.
- **New names for team roles:** you, the one who made the team, are the Team lead; the assistant leading the team is the Deputy lead (it used to be "Coordinator"). Role badges stay on a single line, and each step's role ("Planning", "Working") is shown as a small tag.
- **Jobs is now the first tab in the side panel** (Jobs, Info, Team). A team that has jobs opens on Jobs, and one with none opens on Info.
- **A tidier approval card.** The deadline reads "5 h left" at the top next to "Waiting for you"; evidence and calls fold into one line with a count, and a long path shows only its file name (the full path on hover). The acceptance and opportunity cards share the solid, 16px-rounded frame.

## [1.47.0] - 2026-11-19
### Added
- **Background jobs can have fixed done-criteria.** When a script or workflow gives out the same job each day, its wording stays the same and it is checked against exactly those criteria, so it stops passing on one day and getting stuck on the next.
- **Notify every answer when you are not viewing that chat.** Turn on the new box under Push notifications in the bell: when Naota finishes an answer the phone rings if you switched to another app or opened another chat. Viewing that chat keeps it quiet. Tapping the notice opens the chat.
### Fixed
- **Locking the phone no longer hides the answer.** Ask on the phone, lock it, and when you come back Naota pulls in the answer that finished while you were away, no need to ask again or keep the screen on.
- **A home-screen app you closed shows the whole answer when you open it again.** Before, the chat only showed the old copy saved on the phone until you reopened it from History.
- **A background job that replies `[SILENT]` ends quietly**, the same as reminders: no "nothing to report" message each run, and the automatic check stops marking it as failed.
- **Editing a schedule changes its permission level, who gets the result and the spoken note.** Naota used to say "updated" while the old level stayed.
- **Short wikilinks such as `[[log]]` now open** even if lots of files contain that word. If an approval team turns down ChatGPT on Docker, the message now explains how to switch the sandbox back on.
- **Text Naota writes before and after each tool call no longer runs together** (as in "needs a sign-in.Done with item 3"). Each new stretch starts on a new line, on Claude Code, Codex, Grok Build and Antigravity.
- **The notes Naota writes while it works follow your language too**, instead of drifting into English halfway through code or logs.
- **Playwright screenshots show right in the chat.** When Naota took a screenshot of a page with Playwright, the image reached the model as a long string of characters and nothing appeared in the chat. The image is now saved in the brain under `attachments/tool-images/` and Naota embeds it in its reply so you can preview it. Images returned by other tools (charts, designs) are handled the same way.
### Improved
- **Typing while a goal runs no longer pauses it.** Your message is added to the goal: the running round reads it at its next step and every later round carries it, so you can adjust or widen the goal while Naota works. Each such message gives one more round (10 at most). If a round reports the goal met before it read your message, Naota runs one more round for it. The Stop button still pauses the goal as before.
- A red dot appears on the project selector and the project list when a different project has unread replies. The project you are in uses its own chat dots, with no extra folder alert.
- When you open a project, its chats stay unread until you open each one. Badges refresh for new replies and for chats read in another tab.
- **Work that was running keeps going on its own after an update.** A team job stopped halfway picks up at the step it was on, and a team reply being written gets written again; you do not need to press "Continue" or "Retry".
- **A chat answer that got cut off is answered again** once the page reconnects after a server restart, both in the main chat and in chats with an assistant.
- **Background jobs return to the queue right away** rather than after 90 seconds, and the interruption is not counted as a failed try.
- **Nothing outside happens twice.** A step that had already sent a message, posted or created an order before the server stopped makes Naota stop and tell you instead of doing it again. A workflow run cut short no longer says "running" for ever.
- **A partner's unread count now sits at the bottom left of the avatar.** The time has the bottom right corner to itself, rows have more space on a phone, and the folded avatar strip on desktop shows who has new messages.
- **The "Add Naota to your Home Screen" prompt no longer pops up right after you sign in.** It used to show 12 seconds after the page opened, on top of the sign-in screen and the first-run setup. Now it shows only after about 3 minutes of real use (added up across visits), never while the sign-in screen, the setup or another dialog is open, and not while you are typing. The "Install on phone" button in the menu still opens the steps at any time.
- **The long-turn notice is no longer swallowed while you are in another chat.** It used to stay quiet whenever Naota was open; now only when the screen shows that very chat.

## [1.46.2] - 2026-11-17
### Fixed
- **Background commands show their quotes correctly.** On the Office page and the background work strip, a command with single quotes (like `<<'EOF'`) used to show as a hard-to-read run of quote marks. It now reads exactly as typed.

## [1.46.1] - 2026-11-17
### Fixed
- **The Chatbot page works again.** 1.46.0 shipped a stray line in the Chatbot page code, so the Bot tab stayed blank and no bot could be created. The line is gone, and a new check keeps this kind of slip out of future releases.
### Improved
- **Switch between Vietnamese and English right in the sidebar.** The interface language picker is back in its old spot above the version line, no trip to Settings needed. The one in Settings stays, and the two always match.

## [1.46.0] - 2026-11-16
### Added
- **Connect your own API.** A service that has a REST API and an API key but no MCP (POS, CRM, shipping, e-invoices...) can now be connected on the Connections page: paste in the base URL and the key, and every engine can use that API.
- **The model never sees the key.** The key is encrypted, the server attaches it to each call and sends it only to the host you typed in; if a result repeats the key, it is hidden.
- **Read-only by default.** At Read-only Naota only calls GET; to create, edit or delete on that service, raise the connection to Full access.
- **You can edit a webhook after creating it.** Each webhook's Configuration part has an Edit button, where you change its name, its workflow or written job, the note and the permission level in that same window. The link and its key do not change, so anything sending events to it keeps working as is.
### Improved
- **Add new GitHub repos right from a project, an assistant or the create-team box.** The repo picker in those three places now has the "+ Add repositories on GitHub" row, as in the chat. Grant more repos on GitHub, come back, and the list shows them without a reload.

## [1.45.0] - 2026-11-16
### Fixed
- **Chatting with Naota over Zalo no longer defaults to Vietnamese replies.** Naota answers in whatever language you write.
- **Reminders made on Telegram use the time zone you set in Settings**, not "Vietnam time" for every user.
- **The Effort level works on Gemini 4 now.** With a Gemini API key, Gemini 4 Hydrogen, Argon and Carbon skipped the Effort you chose and always used their own default. Now your level is sent, and newer Gemini generations are detected automatically.
- **New Gemini models get the right price on the Usage page.** Gemini 4 was using the old Gemini price and looked several times cheaper than it really is, and Gemini 3.5 Flash-Lite was charged as Pro. Now every model has a price of its own.
### Improved
- **The core rules Naota sends to the model are now written in English, one copy for every language.** This covers the rules of each chat channel, token-saving mode, the Naota Core role, and the agent and skill paths. About a quarter of the instructions used to be Vietnamese and pulled replies into Vietnamese; Naota now keeps to the language you write in. Chatting in Vietnamese works as before, with Vietnamese replies.
- **The instructions use fewer tokens**, which makes each chat turn slightly lighter.

## [1.44.0] - 2026-11-15
### Fixed
- **A loop with its own task now finishes the whole task in one round instead of stopping after the first step.** The old instruction "carry out 1 concrete step" made multi-step loops (for example posting to every channel) do only the first step and report done. Each round now runs every step the task lists; a step that fails is noted and the next one still runs.

## [1.43.0] - 2026-11-15
### Fixed
- **Naota no longer answers in Vietnamese while you chat in English.** The language rule is now written in English, says a language you stated wins, and that the Vietnamese around it is no hint.
- **Background work (Kanban, reminders, loops) stops always reporting in Vietnamese.** It uses the same language as the task itself.
- **Answers in Japanese, Korean, Chinese and Thai are spoken by a native voice**, and an English message that has a file attached is not read out as Vietnamese any more.
### Improved
- **Naota replies in the language you write in, any language, like Claude or ChatGPT.** The language box in Settings now only changes the interface, and chatbots always answer customers in the customer's language. To always get one language, tell Naota once; a reply language pinned before becomes a sentence in your profile, so it is not lost.

## [1.42.0] - 2026-11-15
### Added
- **ChatGPT and Claude can set the model and effort inside the command they send through Naota Gate.** Tell ChatGPT "have Naota do this on Opus at high effort": the model is pinned on that chat as if you picked it in the model bar (the chip shows it, change it back any time), and the effort counts for that one message only, nothing in your settings changes. A new `naota_chat_models` tool lets the outside AI see which models Naota has.
- **When work ChatGPT sent finishes after it stopped waiting, the Naota bell rings your phone**, with the answer and the sentence to send ChatGPT ("check Naota results"). ChatGPT and Claude do not let outside servers wake a chat yet, so this is the shortest path: one message, and the new `naota_chat_updates` tool hands over every unread result, even in a new ChatGPT chat.
- **Projects can hold GitHub repositories.** In the project panel, go to the Documents tab, then Add document, then GitHub repository. Each chat in that project gets the repository from its very first message, every chat on a branch of its own.
- **Add repositories to an Assistant's documents.** Every private chat with that assistant gets them too, and Naota still commits, pushes and opens the PR as usual.
- **Choose repositories when you create a Team.** In the Create team box, the documents part has an Attach a GitHub repository button, so the team begins with its repositories already in place.
### Fixed
- **On iPhone, choosing several photos together in a team chat now attaches and sends them.** Before, picking many photos left the composer empty, and only one photo at a time worked. Adding team documents and importing a team file use the same fixed picker.
### Improved
- **ChatGPT waits longer for Naota within the same reply** (up to about 10 minutes) instead of giving up after half a minute, and knows how long Naota has been working.

## [1.41.0] - 2026-11-15
### Added
- **When Auto is on, an assistant looks around with full access.** In its private chat, every time it wakes by itself it uses all connected tools (email, calendar, sales, web search...) and can take real actions inside its role. Everything it does is always reported back to you.
- **Assistants pick their own check-back times.** If something has a date (a race, a meeting, a deadline), the assistant sets a time to check back, for example the morning or the evening before. When that time comes it wakes, looks at the sources again, and then decides if it should message you.
- **Suggestions and reminders, not alerts.** An assistant messages you only when something is new, on time and something you can act on: two short paragraphs at most, one clear piece of advice, and real source links. Reminders land in the Reminders group, and suggestions in the new "Assistant suggestions" group (on by default; turn it down or off on the Notifications page).
- **Ask it to improve and it does, and you can undo.** Say "improve yourself" or "rework this skill", and the assistant updates its own role, instructions, skills and model, as well as other assistants, skills, workflows, loops and memory. Each change gets an id and a backup, and "undo #12" restores it.
- **Naota can change its own source code.** With GitHub connected to the Naota source repo (`vuongtex/naota`), the assistant attaches the repo to the chat and works on its own branch; Naota checks, opens a PR and merges on green CI.
- **It updates itself to the release.** Say "update now": Naota waits for the chat turn to end, runs exactly what the Update button runs, and rolls back if the new version breaks.
### Fixed
- **One click opens files the team writes.** Before, clicking a file link in a team chat seemed to do nothing. Now the file opens inside the team's chat column; press X to return to the conversation, and whatever you were typing is still there.
- **On pages without space for the editor, the file opens in a popup**, for example a file link on the Tasks page, so clicking a file link always leads somewhere.
### Improved
- **Switching Auto on asks you one time** and tells you clearly that it grants full access. The old line "Auto is not Full access" now fits the way Auto really works.
- **Orders come only from you.** When Auto wakes by itself, and when bots talk to customers, they may only make suggestions. Old prompt lines that said otherwise now agree with this.

## [1.40.0] - 2026-11-15
### Added
- **Links that open a dashboard page directly.** A link like `#p=tasks` (or another page name) opens that page, even in a Naota tab that is already open.
- **Cancel background jobs right in chat.** Ask Naota to cancel a job and it leaves the queue, a running job stops at once, and the reason goes into the job's log. When sending a job back to be redone, an extra note on how to fix it now reaches the redo.
- **A "Read post insights" tick appears when you connect a Facebook Page.** This tick is optional and asks for the reach and saves of your posts. The Messenger checklist tells you if the Page has that permission.
### Fixed
- **Background commands Naota starts in an API-key chat report when they finish.** They used to stay "running" until the server restarted.
- **A chat locked to a model stays on that model.** If the locked model runs out of quota or is signed out, turns use the main model for now, then switch back to the locked model when it works again.
- **File links that include line numbers (such as `agents/x.md#L66-L75`) now open the file.** Answers stop showing a wrong "file not found in the brain" warning.
- **Messenger conversations show the customer's name instead of a bare ID.** When Meta refuses the profile, Naota takes the name from the Page conversation, and tries again after 10 minutes if it could not get it.
- **Hanging up while Naota is still working on something asked for in the call no longer drops it.** Naota finishes and posts the result to the call's chat, with a notification.
- **The Automatic call path stops moving to ChatGPT Live only because the computer has a Codex sign-in.** ChatGPT Live is chosen only if ChatGPT is the main model or is connected on the Models page.
### Improved
- **System lines Naota adds under answers no longer hardcode a Vietnamese first-person pronoun.** Background job tracking, empty-promise and memory notes and missing-file links are written without a pronoun, so they match the chosen form of address.

## [1.39.0] - 2026-11-15
### Added
- **A "Keep me signed in on this device" box on the sign-in screen.** Ticked, as before, the device stays signed in for 30 days. Untick it on someone else's device: closing the browser signs you out, and Naota also signs you out after 4 hours unused or 24 hours at most.
- On the Security page, devices that signed in without being remembered are marked.
- **Tap a quote to jump back to the sentence it came from.** Quote a line from a long answer to ask a follow-up, and later tap that quote in your message: the chat scrolls up to that same sentence and lights it up for a few seconds.
- When the original sits in older messages not loaded yet, Naota loads them to find it. Works in the main chat and on the Teams page.
### Fixed
- **The model picker now opens just above the model chip.** Before, a tall composer (with a file attached or a few lines typed) pushed it high above the chip, and a long list lost its top rows off the screen. Now the model list, Effort, plan usage and the "+" menu open right above the row of chips and always stay visible.
- **The "+" menu in Team chat works the same way**, and so do the folder and GitHub panels it opens.
- **"Push again" and the warning mark on the GitHub card no longer stay stuck.** A job that had stored a branch name already taken on GitHub (from before the previous fix) kept pushing to that same name, so every retry said "has commits this machine lacks". Now, while nothing has been pushed yet, Naota picks a free branch name again (or follows the branch checked out on this machine), pushes, opens the PR, and the warning clears.
- **The second GitHub job in a chat no longer gets stuck at the push.** The PR title and branch name now come from the request itself, skipping the dashboard's bracketed context lines, so every job gets its own name. When the name is already used on this machine or on GitHub, Naota adds -2, -3 and pushes, instead of stopping with "has commits this machine lacks, Naota does not overwrite them".
- **The Google Workspace connection does real work on Forms, Drive and Sheets.** The card only turned on a reduced tool set, so Naota could not edit Form questions, read responses, browse a Drive folder, rename or copy a file, add a tab or append rows to Sheets. All of that works now, with no new Google sign-in.
- After the update, older connections switch to the full set of tools.
- **Editing the compose in hPanel and pressing Deploy works again.** Version 1.37.0 made the Hostinger file 33,167 characters, over hPanel's 32,768 limit. It is now under 30,000 characters, and the update guard runs exactly as before.
- Opening Naota for the first time in a new browser no longer shows a wrong red "Your sign-in has expired" line.
- **Reminders with read-only access can see My Tasks.** Before, a reminder checking progress said it was not able to check; now it reads the list, though adding, editing, deleting and ticking still require write access.
### Security
- **Sharing a file or calendar with someone needs Full access.** So do deleting a whole tab, task list or contact group, creating Gmail filters and publishing Apps Script. At Read only, Naota cannot copy a Drive file or append rows to Sheets.

## [1.38.0] - 2026-11-14
### Added
- **Zalo messages can quote the message they answer.** When you ask Naota to reply to one specific message, the message goes out with the quoted original above it, like tapping "Reply" in Zalo. Only text messages can be quoted. The Zalo connection moves to naota-zalo 1.11.0 on its next start.

## [1.37.0] - 2026-11-13
### Added
- **New Claude models show up in the model picker on their own.** Naota also reads the model catalog Claude Code downloads from Anthropic, so a model released after the installed CLI was built appears right away instead of waiting for a Naota release to add its name.
- **You can use a whole folder as a document.** The search box under Add file, for a project, a partner, a chat and a team (the create box and the Info tab), now also lists folders with a matching name, each with a folder icon. Press Add to attach the entire folder rather than choosing files one at a time.
- **Naota knows what the folder holds.** An unpinned folder gives Naota its path, and it opens the files inside when it needs them. A pinned folder has its file list loaded into every turn. A folder added to a team is pinned at once.
- **Folder rows are safer.** A folder row has no button to delete from the brain, only one to remove it from the list. Tap the folder's name to open it on the Files page.
- **Projects learn their own context.** While working in a project, Naota notes what is durable and specific to it (facts, settled decisions, terms) and uses it in every later chat of the project. Read, edit and delete them in the new "Learned" tab. The Instructions box stays yours: Naota changes it only when you say so.
- **Dropping a document into the chat is enough.** A file or link for long-term use is attached to the project by Naota with one line saying what it holds, so it opens the right document without pinning the whole file.
- **Document descriptions now also work for partners and teams.** In a private chat, a partner can attach its own documents and describe them; a team's documents have a line that all members read.
### Fixed
- **A private repo now attaches to a chat even after its main branch gets new files.** Before, a private repo only attached the first time; once the main branch had a file added or changed, a new chat stopped with `could not fetch ... from promisor remote`.
- **Changing a chat's base branch works on private repos too.** The same fault broke Change branch and the fresh branch Naota starts after a merge; both are fixed.
- **A conflicting PR on a private repo is merged back by Naota again.** The conflict fix round used to stop at downloading the main branch, because the AI's shell has no access to GitHub. Naota now downloads the main branch first, and the AI only merges and resolves the conflict.
- **If GitHub is unreachable at that moment, Naota waits and tries again.** A fix round is no longer spent on a merge that cannot work; the repo card says why it is waiting.
- **The automated tests pass again.** Two GitHub updates landed at the same moment and made one test fail for the wrong reason; that test is rewritten. Nothing changes in how Naota runs.
- **The conflict fix round now works on machines where git has no name and email set.** On a new server or in Docker, the AI's merge command used to stop right away with `empty ident name`. Now each repo attached to a chat has its own identity: the GitHub account you connected.
- **Commits the AI makes itself in that repo now carry the same author as Naota's commits.** A name and email you set for the repo yourself are kept.
- **Long sessions no longer get slower.** Each time you went to the Chat page, the previous page stayed fully in memory, so switching pages often made things heavier. Now the old page is let go.
- **The Graph screen runs smoothly now.** The graph saves where its dots settled, so next time it appears at once rather than working everything out again (for a brain with 2,600 notes, the longest freeze dropped from over 1 second to about 0.2). A dot you hovered over also stops staying lit and making the graph keep drawing once the pointer moves away.
- **The Windows installer is no longer replaced for no reason.** `Naota-Setup.exe` is not code-signed yet, so browsers and antivirus engines know it by its file hash alone. Any change to an install script (even the Linux one) used to replace the file, and each new file made Edge say "isn't commonly downloaded" from scratch. The file now changes only when the installer itself does.
- **The quick start tells you what to do if the download gets blocked.** It adds the **Keep anyway** step for when Edge or Chrome refuses to save the file, plus a one-line install with no .exe for PCs where an antivirus or Smart App Control blocks it.
- **Heavy Team use no longer drops the connection to the server.** The more turns a team had run, the longer Naota took to add up its usage every time the team was opened: a team of a few thousand turns took a minute, the page gave up after 30 seconds and asked again, and the whole server stalled. It is now about 100 times faster and never runs twice at once.
- **A model call no longer makes the server pause.** The usage ledger kept one line for every Team model call for 30 days and was rewritten in full after each call, so the file grew to tens of megabytes and ordinary chat slowed down too. Naota cleans the file when it starts; your usage figures stay the same.
- **The Tasks page stops jerking now and then while you watch it.** Every 30 seconds (every 5 while a task ran) it redrew the full list even if nothing changed, which froze the screen for a moment and dropped the row under your pointer. Now it redraws nothing when there is no change.
- **Naota no longer freezes when the server's disk answers slowly.** On a VPS, every few seconds of slow disk froze all pages, bots and connections together, and the server could be reported as down. It was worst right after an update. The work that runs all the time (the sign-in check, the MCP hub, bots, shared links) no longer waits for the disk.
- **MCP sources do not download and install again after a Docker update.** What they installed stays on the data volume, so the server is not swamped as it starts up. Updating to this version still reinstalls them one final time.
- **At start-up, Naota opens MCP sources a few at a time** instead of all at once, so a small server is not overloaded.
- **Groups stop showing a single person's profile.** Before, the note box of a Zalo group showed the profile of the first person who wrote there, as though the whole group were one customer. Now each group has a note of its own, and editing it changes no one's profile.
- **Comments on Facebook, Instagram and Threads do not get a profile.** Someone commenting is not messaging the shop, so the AI stops building profiles from comment threads, and a public reply no longer uses a profile learned in a private chat.
- **The OpenAI Compatible and Claude Compatible cards no longer say "Could not load the model list" by mistake.** Naota reads the model list of more kinds of gateways, and a Base URL typed without `/v1` finds the right address on its own. A machine upgraded from an older version gets its models back too.
- **Any model name you typed stays in the picker**, even if the gateway has its own list or stops giving a list for a time.
- **If there truly is no list, the picker tells you the reason** (wrong address, key refused, a gateway that lists nothing) and links to the Models page so you can fix it. Once fixed, the list appears the next time you open it, without waiting several minutes.
- **A key you just connected no longer disappears** when Naota happened to be loading another card's model list at that moment.
- **Ending a dictation gets an answer right away.** As soon as you press stop, the bar changes to "rewriting", and the recording is sent to be heard at once, not after the browser closes the mic.
- **Rewriting is a lot quicker.** The word fix that runs first used to take several seconds and now needs only a few hundredths of a second. The quick model stops using its whole turn to think and give back nothing, and on a subscription the main model uses its lowest thinking level for this task.
- **Long dictations keep every word now.** Dictated text longer than roughly 2,000 characters came back cut short after the rewrite step. Nothing is dropped anymore.
- **Fewer everyday words turned into names.** Common Vietnamese word pairs that merely sound like "Naota" or "Canva" are no longer replaced by those names.
- **Deleting part of an accepted suggestion no longer makes it disappear.** Before, if you took the whole sentence with Tab (or word by word to its end) and then erased a few letters, the suggestion was gone. Now the erased part reappears in grey. Clear the box and you get the full suggestion back. It is removed only when you send.
- **Computers now show the > after a suggestion as well.** Before, only phones had it. On a computer, click the **>** just after the last word to accept the sentence.
- **Naota no longer vanishes (404) after an update.** On a VPS with a slow disk, Watchtower ran out of time while deleting the old container and gave up without creating the new one, so Naota was gone from Docker until a Redeploy.
- New `naota-guard` container: when Naota has been gone or stopped halfway for 2 minutes, it creates it again (on the new version) or starts it again. A Naota you stop yourself is left alone.
- Updates started from the button now have 30 minutes, up from 10. To get the new compose file, redeploy one time.
### Improved
- **Naota opens much faster.** The "Starting Naota…" screen used to stay for a full 4 seconds on any machine with more than one page of chats, although the data was there after about 1 second. Now the app shows as soon as the data arrives. The brain graph is also no longer built in the background when you open straight into Chat or Partners.
- **Left alone, Naota costs almost nothing.** The mascot's ring, the starfield and the graph no longer make the browser work 60 times a second when nothing changes, so scrolling and typing are smoother and the device runs cooler.
- **Opening the Tasks page is much smoother.** Each time it opened, it used to draw the full list two times and build both the wide layout and the phone layout. Now it draws one time, and only for the layout you see. On a slow machine with 170 tasks, the freeze dropped from 0.45 seconds to roughly 0.1. On a phone it is nearly gone.
- **Faster opening for the Partners page.** Each opening drew the assistants list five times; now it draws it once. Hovering and scrolling stay smooth right after the page shows up.
- **The task search keeps up with your typing.** Instead of redrawing the list after each letter, it updates a moment after you pause.
- **Your first keystroke no longer wipes the suggestion.** As you type along it, the remaining part stays grey just after your text, even if you skip accents or stop mid word. **Tab** takes the rest, **Right Arrow** takes one word. On phones the row of buttons has no Tab button anymore: a small **>** sits right after the suggestion's last word, and tapping it takes the suggestion.
- **Type something else and Naota finishes the sentence.** Pause for a moment and Naota writes the rest of what you are typing, following your new direction, like the predictive text on an iPhone. With an API key on the machine (Groq, OpenAI...) it is almost instant. On a subscription plan alone it takes a few seconds and runs at most 5 times per turn, so it does not eat the allowance.
- **Long suggestions are shown completely.** The chat box gets taller to fit the full sentence, so phones no longer cut it in the middle of a line. This works in the main chat and on the Teams page.
- **One press approves many groups waiting for a bot.** The bot's Status panel now shows each waiting group or person as a tick box, plus **Select all** and a single shared **Allow** / **Ignore** bar. Before, nine waiting groups meant opening the panel and pressing nine times.
- **Pressing a button keeps the panel open.** After a batch, the panel stays up and lists the rows still waiting. The button shows how many rows are ticked, for example "Allow (9)".
- **Phones read it more easily.** Group names are bigger, you can tap anywhere on a row, and the buttons stay close at hand no matter how long the list gets.
- **The button row below the chat box drops its "Tab" chip.** The **>** now does that work, so only the row's own buttons remain (attach, model, effort, mic, send). Pressing the Tab key still accepts the suggestion.
- **One "Documents" tab now holds files, folders and links.** Each kind has its own icon, and Add document also accepts a pasted link, so the drawer has one tab fewer.
### Security
- **Hooks and git config inside a repo can no longer read the GitHub token.** A hook sitting in the clone (installed husky-style by `npm install`, or written by the model) used to run while Naota fetched or pushed, and could see the token. Naota's git calls that carry the token now ignore every hook of the repo.
- **The token only goes to the repo on GitHub.** If the clone's git config was changed to steer the connection elsewhere (a different `origin`, `insteadOf`, a proxy), Naota stops and names the setting to remove instead of sending the token.
- **Worth knowing:** a repo's `pre-push` hook no longer runs when Naota pushes (Naota's own checks and CI run as before). Repos using Git LFS: new LFS files made in a chat are not uploaded by the push yet.

## [1.36.0] - 2026-11-13
### Added
- **In restricted background workflows, an agent set to ChatGPT truly runs on ChatGPT now.** Before, those steps used Claude Code no matter what you chose. Such a step can only call its own tool list, at the permission level of the job, and gets no shell, web or sub-agents.
- If Codex is not installed, the step keeps running on Claude Code like before, and no error appears.
- **Give a team its documents right when you create it.** The Create team box gains an "Add documents for the team (files, links)" block. You can search the brain for an existing file by name, upload one from your device, or paste a link. Members can read them starting with the first message.
- **Files already in the brain do not need uploading.** Each team's Info tab has a box to search the brain, and one press on Add attaches the file. It stays in place and is not copied.
- **A team can now work on several jobs together.** Before, a team handled a single job at a time, so a job for one assistant had to wait until another assistant's job finished. Now as many as 3 jobs run in parallel, as long as each belongs to a different assistant.
- **Jobs for one assistant still go one by one**, following the queue order. The same is true for jobs the coordinator plans.
- **Want a job to wait for an earlier result? Put that in the request.** If a job says something like "after ... is done", "one after another" or "in sequence", it waits for all jobs ahead of it, and no job behind it can start first.
- **New teams finish a job all the way.** For teams made from this version onward, one job has no limit on replies and steps, so it no longer pauses halfway waiting for "Give more turns". The trade-off: a hard job may spend more tokens. The daily reply cap of the team remains, and a job still halts on its own after two identical results.
- Older teams keep the limits they had. To change them, go to Advanced, Team limits, then tick "Unlimited" or enter a number.
### Fixed
- **ChatGPT image generation no longer says "no account" while every account rests after a chat limit.** Naota still tries the first switched-on account, as it did before account rotation. Switched-off accounts stay unused.
- **Opening a team with hours of chat no longer slows the whole app.** Until now, opening a team on a wide screen also opened its Info tab, and the server read every message of the team again to look for files and links. The longer the team, the slower, and meanwhile loading messages, switching teams and sending all had to wait. The server now keeps the result and reads only new messages. Measured on a team with 3,000 messages: from 1.5 seconds per open to 0.003 seconds.
- In a long conversation, the Documents list also loads faster, because it is read in the same way.
- **At token-saving levels, starting a new Claude Code chat no longer rewrites the full prompt cache.** The cached part of the prompt held a clock that changed each minute plus the memories chosen for each question, so each new chat rewrote roughly 25 thousand tokens. Those now go along with the chat's first message, and the prompt does not change from one chat to the next.
- **Token-saving levels now pass Profile page rules to the model as well.** At those levels (including the default) the profile was thrown out along with the memory index. So a form of address or layout preference set once for all brains worked only when saving was turned off.
- **The Messenger check now catches a webhook nobody can reach.** Before, every line reported fine even when the HTTPS address was dead, so the bot went quiet and you could not see why.
- **If the quick tunnel gets a new address, automatic repair moves the webhook to the one that is running**, keeps the receiver path, and saves only once Meta has verified it.
- **The usage ring stops being red as soon as the plan works again.** Before, after you reset the plan on the provider's site the ring stayed red at 100% and Naota's own work stayed paused until the old reset time.
- **Reset times with a year in them are now understood.** A message such as "try again at Nov 13th, 2026 3:32 PM" was treated as "no reset time given". Now the actual time is shown.
- **The usage ring also turns red when background work is refused for quota.** Before, only chat turns were counted, so background work could drain the plan while the ring stayed green.
- **The error "SDK engine: ProcessError... Check stderr output for details" now explains why.** If Claude Code quits before it answers, the chat shows what it printed, not a line no one can do anything with.
- **Three common cases come with the fix:** Naota running as root, a broken data source (MCP) configuration, and an outdated Claude Code on the machine.
- **Background fallback now uses the model chosen on the card.** Before, that choice was skipped: once the background model ran out and the work fell back to Claude Code, it used the CLI's own default model, which is usually the one that burns through the plan fastest. Cards with no model chosen behave as before.
- **When ChatGPT (or Claude, Grok) loses its sign-in, Naota moves to another connected model by itself.** Before, only running out of quota moved a turn on; a lost sign-in failed every turn until you signed in again.
- **This also covers customer bots and assistants with a model of their own.** A bot or assistant set to ChatGPT replies on the main model while ChatGPT is signed out, so customers stop seeing failed turns.
- **You get a clear notice.** The chat says "Using ... because ChatGPT lost its sign-in", the model picker marks the card "Signed out", and the bell shows one reminder to sign back in on the Models page. Once you sign in, the previous model comes back right away.
- **Rules on the Profile page now apply to shortcut answers too.** One gap was left: a greeting or a thank-you (at every level) and a simple question at the Max saving level were still answered without it, so Naota could get your form of address wrong on the very first hello.
- Answers written from data Naota has just read (on API-key brains) follow the profile as well.
- A blank profile has no effect. The biggest profile (4,000 characters) adds roughly 1,400 tokens to a shortcut turn.
- **A bot card's "..." menu now always has the Reply judge item.** Before, it showed only for bots in Auto-judge mode, so lots of people could not find it.
- **If a bot is not in Auto-judge mode, the panel shows that the judge is idle**, plus an Edit button to switch it on, rather than an empty list.
### Improved
- **The "Starting Naota…" screen hands over to the app sooner.** Once the first page has its data the screen goes almost at once.
- **Slow-loading machines no longer stay covered for as long as 12 seconds.** Once the first page is open and a list is still on its way, the app appears after 4 seconds, and the part not yet ready shows its own "Loading" line, the same as other pages.
- **Searching for a file by name finds it more often.** A few words like "bang gia" now match `bang-gia-dich-vu.md`: the name just needs to contain every word, in any order and with any dashes. This works for all file name searches, the Documents drawer of a chat included.
- **The job strip at the top of the chat lists all running jobs**, not just one.
- To go back to one job at a time, set the environment variable `NAOTA_TEAM_JOBS=1`.
- **A simpler Team settings tab.** You only see what you decide for a team: members, goal, how much the coordinator decides on its own, whether outside actions need approval, name and status.
- **Acceptance and usage figures now live in Advanced**, beside the limit numbers and the detailed rights. None of it was deleted: open Advanced and everything is still there.
- **The team goal is now placed directly below the member list.**
### Security
- **Facebook and Meta Ads tools no longer hand access tokens to the model.** Facebook's "next page" links and error messages carry the access token; Naota now strips it before the result reaches the model. Posts, comments and paging cursors are unchanged.

## [1.35.0] - 2026-11-13
### Added
- **Numbered lists carry on in chat boxes.** Below a line such as `1. ...`, the next line begins with `2. `, the same as Claude. For a new line press Enter on a phone or Shift+Enter on a computer (on a computer Enter still sends). This works in the main chat, Teams, Conversations and the chatbot trial box.
- Starting a new line on an empty item drops the number and closes the list. Inserting a line in the middle bumps up the numbers below it.
- **Folders can be pinned at the top of the Vault tree.** Press a folder's three-dot button and pick "Pin to top". Folders deep in the brain can be pinned as well, so there is no need to open every level to get there.
- **Folders that are open by default.** The same menu has "Open by default": that folder is already unfolded every time Naota opens, for example the wiki folder.
- **Saved per brain, on the server.** The phone and the computer show the same tree, and it works on a VPS. Renaming a folder in Naota keeps its pin.
- **The official Zalo bot receives files.** When Zalo passes a file to the bot, Naota downloads it and reads PDF, Word, Excel and plain-text files, so a question sent with it is answered from the file.
- **The bot no longer goes quiet.** Zalo does not yet offer a file message type for bots, so if Zalo sends no content, the bot clearly says it did not come through and asks for a screenshot or the text pasted in. Before, the bot just said nothing.
- **WeChat now gets chatbot answers.** Under Chatbot, Add channel there is a new **WeChat** option: a dedicated bot replies to the followers of your WeChat Official Account, each chat goes into the shared Inbox, and you can step in just like on other channels.
- **Short setup.** The form shows the webhook address and the Token to paste into WeChat; on the Naota side you paste only the AppID and AppSecret. Check tells you right away which IP to add to the whitelist.
- **Good to know:** Only a verified account (or the sandbox test account) may reply through the WeChat API, only inside 48 hours after the follower's last message, and only with text and images. Doc 36 has the step-by-step guide.
- **Customer profile.** Once a private chat has been silent for roughly 15 minutes, the background model notes what is worth keeping about the customer: name, how to address them, contact details, interests, what was agreed and what is still pending. The bot reads this profile together with the latest 30 messages, so it does not ask the same things again, even if the customer returns months later.
- **The customer note turns into the Customer profile section** in the Info panel of the Conversations page, holding up to 4,000 characters. You can still edit it, add to it or clear it, and your own writing stays through the next update.
### Fixed
- **Naota Store shows "Bundle" packs.** A pack made of several kinds, such as Customer management (CRM), sat under no tab, so it could not be found or installed from the Store page. There is now a "Bundle" tab at the end of the tab row.
- **The Windows installer does not freeze anymore.** Before, an error sat waiting for Enter in a black window hidden behind the wizard, and a helper installer (winget, npm, Grok, Antigravity) that never finished blocked everything. Now each step has a time limit, after which Setup continues.
- **On PCs without winget, Git, Python and Node download a lot faster.**
- **Dictating in English no longer comes back translated into Vietnamese.** After you press stop, Naota asks a model to tidy the sentence, and the model sometimes returned a Vietnamese translation instead of the English you spoke (mostly on longer sentences, such as a second recording). A sentence now stays in the language it was spoken in. If the model still translates, Naota drops the translation and keeps the words as heard. This covers the mic in the main chat, Teams, Conversations and the note editor.
- **Bots no longer forget a customer after every update.** A bot kept the history of a private chat in temporary memory only, so a restart of Naota made it meet a returning customer as a stranger. It now reads the chat back from the inbox, including what you answered by hand.
- **MCP servers with OAuth metadata on another host sign in (impact.com).** The card used to say the server declares no standard MCP OAuth. Naota now reads that metadata when it is on public https, returned by the MCP URL that was entered, and names that URL.
- **Opt out of the standalone 07:30 My Tasks agenda per brain.** Set `agenda_enabled: false` in the brain's `Naota/my-tasks.json`. Timed tasks, appointment reminders and habit nudges remain active; all other brains retain the previous default.
- **Zalo group @mentions keep targeting the bot after a Naota restart.** Retain an account ID verified from its own outgoing group messages, restore it after restart, and fail closed on conflicting identities.
- **ChatGPT image generation can use another signed-in account after quota exhaustion.** On a confirmed quota error, Naota retries on the next enabled account in Models order. Other errors do not trigger a retry, and disabled accounts remain unused.
### Improved
- **Every Vault tree row now has just one three-dot button.** Its menu holds create file, create folder, pin, download, rename and delete, so buttons stop covering the file name, especially on phones.
- **Installing on Windows no longer opens a separate black window.** Progress appears in the Setup window itself: a "Step 2 of 5" line, a bar that keeps moving, and a box that lists the current work.
- **Setup shows errors itself.** A step that fails tells you what is missing and where to find the log, and the last page no longer says the install finished when it did not.
- **In a private chat, bots now look at the last 30 messages, not 20.** This applies to every bot channel (Zalo Bot, personal Zalo, Telegram, Messenger...). When messages are very long, the bot leaves out the oldest. In groups the bot still sees the 30 messages before the one it is asked about.
- **Only private chats the bot has answered in get a profile.** Groups do not, nor do chats with friends and family on a personal Zalo account. Naota writes at most 5 profiles every 5 minutes, so it does not burn through your plan in one go.
### Security
- **The owner's bot downloads nothing from strangers.** Photos, voice messages and files are fetched only in chats that are allowed.
- **Forged WeChat messages stop at the door.** Naota checks the signature of every message, refuses a request more than 15 minutes old, and an account in Safe mode accepts encrypted messages only.
- **Read-only connections no longer request scopes like `mcp:write`.** During a discovered sign-in where the server offers a read scope (such as `mcp:read`), a connection set to read-only skips any scope whose name ends in `write`. The main guard is still the hub's tool-name check. To raise the level later, you must sign in again.

## [1.33.0] - 2026-11-11
### Improved
- **The composer on a phone is tidier.** The plan usage ring, model name and effort level now share one pill (for example "Opus 5.5 Medium"), and the model name is no longer shortened to "Op...".
- **Tap the pill and a single sheet slides up from the bottom** holding all three: plan usage (a line for each window), the effort slider with Fast mode, and the model list with its search box. Choosing a model closes the sheet, and so does X, the dimmed area or a pull down.
- On a computer, the three buttons and three small popovers stay the same as before.
- **On phones, the model picker now sits inside the input card, beside the effort picker**, the same as on a computer. A tap opens the model list just above the card, never wider than the screen.
- **The top bar is cleaner:** it keeps only the menu button, the notification bell and the + for a new conversation.

## [1.32.0] - 2026-11-11
### Added
- **A "Same assistants, confirm all" button per pack** on the Collaborators page. When Naota still has to ask about several assistants of one pack, one click answers for all of them.
- **Click a file Naota made outside the brain to open it.** For example, a deck in ~/Documents. The chat used to show the file name as plain text. Now the full path is a link that opens the file in its default app on the computer, like a double click in Finder.
- The link appears only when you use Naota on the computer that runs it. On a VPS, through a domain or in Docker, the path stays plain text you can copy, as before. Links only open files inside the home folder. Programs and scripts never run; Naota only shows the folder that holds them.
### Fixed
- **Reinstalling a Store pack no longer asks to confirm Auto for each assistant.** Uninstall a pack and install it again and Naota takes its assistants back as the same ones: Auto switch, goals and conversations stay. A file you wrote yourself under an old assistant's name is still asked about, as before.
- **"Needs confirmation" no longer shows for an assistant with Auto off and no open goal** when its file disappears and returns.
### Improved
- **Welcome screen: the password is typed twice.** When the two boxes differ Naota says so at once and takes you to the box to fix, before any account is created. One mistyped character no longer locks you out of a fresh install.
- **An eye button reveals the password.** Tap once to show both boxes for easy comparison, tap again to hide them.

## [1.31.0] - 2026-11-11
### Added
- **The inbox says when a bot reply did not reach the customer on personal Zalo.** A reply used to show in the inbox as sent as soon as the bot had written it, even when Zalo refused it or the send timed out. A reply that went out now shows nothing extra. One that was not sent, one whose outcome is unclear, or one dropped because the customer wrote again gets a small line under it, with the reason. A reply stuck on sending for more than 5 minutes turns into outcome unclear.
- **Large tool results no longer lose their middle.** Naota stores the full copy, hands the model a compact view with a reference, and the model reads back exactly what it needs. Reports stop missing orders and cost fewer tokens on every brain.
- **Computed by code, not by eye.** The `naota_query` tool pages through a source by itself, then sums, counts and ranks with read-only SQL. A large or a small model gets the same number.
- **A scout on the background model.** A read across several sources can go to the background model (`naota_scout`); only its findings return to the chat. A scout reads, it never sends or creates.
- **Recurring jobs remember how to get their numbers.** After the same run on two different days, Naota fetches the data itself next time. When the dates are not certain, the job runs as before.
### Fixed
- **A connector that cannot start is no longer reported as "sign-in expired".** Naota recognised a sign-in error by looking for 401 in the error text, so when the install path happened to contain 401, a "file not found" error was shown as a prompt to Reconnect. 401 (and 502, 503, 504) now count only when they stand alone as a status code.
- **Uninstalling a Store pack now tells you which brain holds its items.** A pack puts its assistants and skills into whichever brain was open during install. Uninstalling from a different brain still removed them there, and the confirmation did not name that brain.
- If a pack's items sit in a brain other than the open one, its card now says so, rather than just "Installed".
### Improved
- **Answers from tool search are smaller**, and the Suggestions part of the Usage page shows how much of the tool results was kept out of the conversation.

## [1.30.0] - 2026-11-11
### Added
- **Each brain pins the tools it uses most.** When a brain has many sources connected, a tool must be searched for before it is called, one extra round each time. Naota now counts which tools each brain calls most and pins a few of them (up to 4 by default; Naota Core widens that up to 8 when needed): a pinned tool is called directly. Background work such as loops gains the most, because it had to search again on every run. Nothing to set up, and a notice in the bell tells you when tools are pinned.
- **See and switch it off by talking.** Ask Naota "which tools are pinned" for the list with how many calls went direct and how many still needed a search. Say "stop pinning tools" to turn it off.
- **The background model has an Automatic mode, and it is the default.** Background work used to run on the provider's default model, which on a plan is usually the strongest and costliest. Naota now uses MAIN's provider and picks two models from that provider's own list: a light one for the work Naota starts itself (self-learning, next-message suggestions, judging), a middle one for the jobs you hand over (reminders, loops, Kanban). The Models page names both. Naota picks again only when that provider's model list changes, and leaves a notice in the bell each time.
- **Every background job finds the model that is just strong enough.** The two models above only mark where a job begins. Each reminder, loop, type of Kanban job and self-learning has its own rung. If a model was too weak and caused a failure, the next run goes one rung up. After several good runs in a row, it tries one rung down, and if that try fails it goes back up. A used-up quota, a lost sign-in or a dropped connection leaves the model as is. Every change puts a notice with its reason in the bell.
- **Adjust background work by talking; there is no setting.** Say "save tokens for me", "the report job must be reliable", "this morning's report was wrong" or "which model is background work running on": Naota records what you want for everything or for one job, adjusts, and undoes a model change when you ask.
- **A model you pick by hand is never changed.** In the Background model block, press Change model and pick one: it stays put. To undo this, pick "Automatic (recommended)" at the top of the list. On existing installs, a background model still on its starting setup switches to Automatic; one you already changed stays the same.
- **Naota's own work waits when the plan is nearly used up.** Once the plan's 5-hour window is 80% used, self-learning and next-message suggestions wait for the reset, and what is left is kept for your chat.
- **Naota Core runs one improvement loop.** Any part of Naota that wants to tune itself registers a "knob" with Naota Core. The loop moves every knob the same way: one step at a time, inside its bounds, at most once a day, with its reason logged, a notice in the bell, and a way back by talking. The loop is plain code: it calls no model and does not touch a chat turn.
- **Self-learning tunes when a batch starts.** When most recent batches learned nothing (common when you ask one or two quick questions), Naota Core raises the number of turns a batch needs; when batches are useful again it lowers it. Turns below the bar stay queued and are learned with the next ones.
- **Tell Naota how to learn, by talking.** Say "do not turn each day's revenue into a memory" or "only remember settled decisions": Naota Core keeps it as a lesson and every learning batch reads it first. Review and revoke it like any assistant's lessons.
### Improved
- **The pinned list adapts to how you work.** Tools you stop using drop off, and tools you start using often get added. Each brain's list changes no more than once a day and has a size limit, so the prompt does not grow and the provider's cache seldom needs refreshing.
- **What you tell Naota Core stands.** A value you set by talking, for any self-tuning knob, is not changed back by Naota Core for 30 days, restarts included.
- **By default, self-learning only learns memories and wiki notes.** Learning skills adds a second verify pass to each batch and turns on background skill judging, which is the most costly part while you are not typing. Existing installs were also switched off once; if you need it, turn the Skill switch on the Self-learning page back on.
- **Self-learning runs 15 minutes after the last event, once per conversation.** A batch used to fire every 3 chat turns, so a 12-turn chat opened four batches that each re-read much the same messages. Naota now waits until the brain has been quiet for 15 minutes (you asking again, a background job finishing or a customer talking to a chatbot all start the wait over) and learns in one batch, reading each message once. A day with no event learns nothing and costs nothing. "Remember this" is still learned after 30 seconds, and a brain that is never quiet (a chatbot with customers all day) still learns after 2 hours at most.
- **The daily ceilings of self-learning are gone.** 40 batches and 15 million tokens a day fit neither a heavy user nor a light one, and at the ceiling Naota still ran the batch and only kept its result from being written. The new rhythm already ties the number of batches to the number of conversations.
- **Text-only turns, such as next-message suggestions, are far lighter.** These turns (the suggestion after each chat turn, the reply judges, incident triage, habit lines) call no tool, but they still carried Claude Code's own rules and all tool descriptions. The code already measured the same question: 27,665 tokens with them and 183 without. They are not sent anymore.
- **A wrongly learned memory counts.** A memory Naota learned by itself that you ask it to forget counts as a learning mistake, so the next batch runs one model stronger. Forgetting a memory you wrote yourself changes nothing.
- **One place to look and to undo.** Ask Naota "what is background work and learning adjusting": one answer with the model of each background job, the knobs being tuned, the recent changes and the lessons about learning.

## [1.29.0] - 2026-11-11
### Improved
- **Personal Zalo: a message is read the moment it arrives, no more scan every 20 seconds.** Naota used to ask Zalo all day even when nothing came in, and a group message waited up to 20 seconds before a bot saw it. A message is now read when it arrives; on a day with no message nothing is read.
- With no message Naota runs no timer for Zalo at all. When the Zalo process stops, Naota restarts it at once and catches up. A machine still on the older Zalo version keeps the timer and loses nothing.

## [1.28.0] - 2026-11-11
### Added
- **Scheduled tasks now send the pictures they just made.** A recurring report drawn as an image (ads, or sales on a fixed template) used to arrive at Zalo Bot and Telegram as text alone, and the picture stayed in the brain. Now images that the answer names and that were made in that run are sent along, up to 4 each run.
- Zalo Bot accepts images only, so nothing changes for PDFs and spreadsheets. If a picture fails to send, the reminder does not fail: the text still gets there.
### Fixed
- **An assistant that was recreated can confirm its Auto once more.** The card showed "Auto: Needs confirmation", yet the right column offered neither "Same assistant" nor "This is a new assistant", so Auto could never come back on. Now both buttons appear just below the assistant's settings.
- **Over time the Models page no longer makes the app slower.** Each visit left behind drag listeners that were never cleaned up. Now there is only one shared set.
- **On a ChatGPT plan, chatbots now switch to the next account when one is used up.** A dedicated bot always used account 1 and skipped the account order on the Models page, so it hit a 429 even though another account still had usage.
- A bot changes accounts only before it has said anything or called a tool, so customers never receive the same message twice.
- **Claude answers again on Windows machines that installed it with npm.** After an update every Claude chat turn failed with "Refusing to execute batch script ...claude.CMD". Naota now finds the real `claude.exe` next to that file (or the native install, or the one bundled with the SDK), so nothing needs reinstalling. Codex was not affected.
- **Codex runs at the chosen reasoning level right after Naota restarts.** Until someone opened the Models page, bots and background jobs on Codex fell back to Codex's own default (usually high) even when low or medium was set, which was slower and used more of the plan.
- **A scheduled Codex job is no longer dropped because the tool hub came up late.** A hub that took over 20 seconds used to cost the whole reminder or recurring run until its next slot. Naota now waits up to 45 seconds and tries once more after 30 seconds. The failure happens before the model is called, so the retry costs no turn and repeats no action.
- Edit configuration is back for custom MCP connections that sign in with OAuth. Editing the URL keeps authentication and stops OAuth credentials from being sent on to a different origin.
- **Claude Fable 5.2 is in the model picker.** The Claude model list used to come only from the installed Claude Code, so a machine whose Claude Code had not updated yet missed new models even after updating Naota. The list now also includes the models this Naota release knows, newest first.
- **Claude Haiku 5.5 is added to the fallback list, and the Usage page now has correct cost estimates** for Fable 5.2, Opus 5.5, Sonnet 5.5 and Haiku 5.5.
- Lazy Hub tools take arguments encoded as JSON, so compatible gateways can keep dynamic fields. Bad arguments are turned away before dispatch, and the current permission checks still apply.
- **A group bot drops the wrong "missed" labels it learned earlier.** This version stopped new wrong labels, but the old ones stayed in the store and kept pushing the bot to talk. The first time the store opens after the update, Naota removes "missed" labels put on reactions, gives the affected groups their threshold back, and stops treating labels it inferred from an owner's message as something the owner taught.
- Lessons the owner really gave (a thumb, telling the bot to stop, a lesson in chat) are kept.
- **Group bots no longer train themselves to reply to reactions.** When an owner put a heart on a customer message, or one person reacted twice in a row, it was counted as the bot missing the earlier message. That made the bot talk more in exactly the groups where it should have stayed quiet.
- "up" inside an ordinary sentence and the Vietnamese for "ask again" inside a long instruction are no longer read as a customer asking again.
- When the bot guesses a label from an owner's message, it no longer counts as much as something the owner taught directly.
- **Teams stop getting stuck on a used-up account.** When a Claude Code, ChatGPT or Grok Build card has several accounts, a team member's turn now uses the account that still has quota, the same as chat and background work. Before, teams always used account 1, so after it reached its weekly limit the whole team replied "You've hit your weekly limit" even though the other account still had quota.
- **A team turn that runs out of quota runs again on the next account.** When the account refuses before any tool call, Naota rests it and runs the turn again at once, and the reply says which account answered. A step that already called a tool is not run again, so nothing is sent or posted twice.
- **The out-of-quota sentence is no longer posted as if it were a member's reply.** Claude Code sometimes prints it like a normal answer; teams now spot it and handle it as an out-of-quota error.
- **Accounts rotate in workflows as well.** A workflow step on Claude Code or ChatGPT begins on an account that still has quota. If that account runs out before the step has done anything, the step reruns on the next account and the run keeps going. Before, the entire run halted with "the plan is out of quota" even though the other account still had quota.
- **The Models page card shows which account is in use.** Its top line gives the name, e-mail and plan of the running account. Before, it always showed account 1, so a card running on a Max account still said "Pro".
- **Workflow steps now use their assistant's reasoning level.** Before, an assistant's level only affected its chat and team turns; workflow steps, Kanban jobs routed to a workflow included, always used the model's default. Steps whose assistant has no level set behave as before.
### Improved
- **Long answers stream without stutter.** While text is arriving, Naota only redraws the block being written and leaves the finished ones alone. Measured with a 20,000 character answer on a slow phone: render time from 5.4 seconds down to 1 second, and no more freezes.
- **The home screen rests lighter.** The starfield behind the sphere draws less often when nobody is speaking and Naota is not thinking, and looks the same. A phone left open runs cooler and uses less battery.

## [1.27.0] - 2026-11-11
### Added
- **The Claude Agent SDK updates itself.** The "Update Claude Code automatically every day" switch on the Models page now also keeps the Claude Agent SDK package on the newest release of its series. Naota only takes a release at least three days old, checks it before keeping it and puts the old one back if the check fails. The new version is used from the next restart. The Docker build still gets it with each Naota image.
### Fixed
- **Google Ads can be connected without a developer token.** That box is now optional, and the guide takes the Google Cloud route: turn on the Google Ads API, request Explorer access within the project, then make the OAuth client. New users no longer get stuck chasing a token Google has stopped requiring.
- **Images in chat stop going blank after 30 days.** A sign-in used to end exactly 30 days after login no matter how often it was used; chat still worked, but images and lists failed without any warning. Now a session that is in use renews on its own.
- **If a sign-in expires while you use the app, the sign-in screen appears** rather than the page silently breaking.
### Improved
- **Chat is lighter on the disk, and one broken connection no longer slows every turn.** Each chat turn forces far fewer disk syncs (most visible on a VPS). When a data source hangs twice in a row, Naota answers at once with the tools it has and retries in the background.
### Security
- **At Read only, Google Ads label tools can no longer run.** Google's newer MCP brings tools that create, edit and delete labels and that upload a video to YouTube; the two label tools had been wrongly marked as read. Now they require Full access, creating assets requires Draft writes, and the connection card explains what each level can change.
- **Tighter chat rendering, tool hub and background runs.** Text in a message can no longer slip code into the dashboard. The tool hub only answers the machine Naota runs on. A run at the Draft level only writes ordinary files inside the brain.
- **Customer chatbots below Full access can no longer queue work for the AI to do later.** They can still set a reminder that only says its text. If the bot should queue work by itself, raise it to Full access.
- **Brains imported from a file always come in switched off.** Loops, plugins and reminders stay off no matter how the file writes them, and engine settings that run commands are left out. The PDF library is moved to a patched release.

## [1.25.6] - 2026-11-10
### Fixed
- **The AI cost tile on the Office page now shows only money actually spent.** It used to add the API-equivalent price of turns run on a monthly plan (Claude Code, Grok), so a Pro or Max plan showed tens of dollars that were never charged. It now adds only what API keys are billed; plan turns are still counted, at $0.

## [1.25.5] - 2026-11-10
### Fixed
- **The logo no longer breaks when the server's network is shaky.** The browser used to keep the logo for 1 minute only, so a reload during a network drop showed a broken image on the start-up screen and the sidebar. The logo is now kept for a long time, and a new logo is picked up on its own.

## [1.25.4] - 2026-11-10
### Fixed
- **Opening or reloading the page is fast again, about 1 to 2 seconds.** The "Starting Naota..." screen used to stay a full 12 seconds every time, waiting on the "Loading more..." line at the end of the chat list, which never goes away. The start-up screen now skips that line.

## [1.25.3] - 2026-11-10
### Fixed
- **No more codes like `page.chat.label` or `app.pin_meta` in place of text.** Left menu tooltips, file tree buttons and the line under a pinned file in the chat box used to stay as codes when they were drawn before the text dictionary arrived. They now switch to real text as soon as it does.

## [1.25.2] - 2026-11-10
### Improved
- **The node and link counts move into the top-left corner of the brain map**, out of the top bar. The eye button hides them with the folder labels.
- **The brain picker shows the node and link counts on one line**, no longer split in two.

## [1.25.1] - 2026-11-10
### Improved
- Tidied sample data in the tests and the pronunciation dictionary.

## [1.25.0] - 2026-11-09
### Added
- **Every chat in the history column has a ⋯ button** instead of four separate icons. The menu: Pin to top, Move to project, Rename (in place), Share link, Export as .md, Mark as unread, Archive and Delete. Right-click, or a long press on a phone, opens it too.
- **Archive a chat:** it leaves the list but keeps every message; Naota still remembers it and search still finds it. "Archived" at the bottom of the column lists them, and a new message brings one back.
- **Choose which brain is the default.** Tap the star on a brain in the picker. The old default then becomes an ordinary brain and can be deleted (to the trash for 30 days).
- **Deleting a brain says first** how many loops and reminders stop with it and which bots answer from it.
- **Connecting GitHub checks for git and installs it when missing**, before the sign-in step. If it cannot, it shows the command to run by hand, Try again and Skip.
### Fixed
- **Notice times follow the timezone in Settings**, not the server clock (UTC on a VPS).
- **Workflow steps on a Claude agent get every Naota connection**, no more "missing tool" for Gmail, Sheets, Zalo or other MCPs.
- **Chatbot page, Conversations shows only the open brain's chats**, counts included.
- **git installed while Naota runs is found right away**, no restart needed.
- **The install button in the left menu foot no longer overflows** on touch tablets and laptops.
### Improved
- **Changing the password asks for the new one twice**, and saves only when they match.
- **The graph screen and MCP tool lists no longer freeze the app every few minutes.**
- **Delete asks inside the menu**, suggesting Archive if you only want it out of the way.
- **No more "Show more":** scrolling to the end loads the next page.
- **Tidier chat rows:** a pinned chat has a small pin before its title.

## [1.24.0] - 2026-11-09
### Improved
- **The Account page is tidier.** It has no page header now, and the Account and Security tabs are right at the top.
- **CLI API tokens moved to the Integrations page** (Work group, formerly Webhooks), tab API token. Both are doors for another program to call Naota, so they now live together. Existing tokens keep working.

## [1.23.0] - 2026-11-09
### Added
- **File editors save on their own, the way Google Docs does.** Roughly a second after you stop typing, the file is saved, and the Save button shows "Saving…" and then "Saved". Typed text is no longer lost on closing, switching files, reloading or an accidental Back swipe.
- **Typed text is safe even if the connection drops.** Text not yet saved is stored in the browser and comes back the next time you open the file.
- **The .md and .txt editors get a dictation mic.** Press it, talk, and your words appear at the cursor, rewritten to fit the context, just like the chat box mic.
- **Export and upload a whole brain as one .zip file:** each row of the brain picker has an Export button. The file carries notes, images, agents, skills, workflows and memory, and leaves out tokens, keys, raw chats and git history. "Upload a brain (.zip)" always makes a new brain and never overwrites one. Plugins, loops and reminders that come with the file arrive switched off; turn them on where they live if you want them. There is no fixed size limit: the server takes what its free disk can hold, up to a million files. Packing and unpacking run in the background with progress, and the upload goes in 32MB pieces, so a large brain still gets through Cloudflare Tunnel.
- **Rename and delete right on each row of the brain picker**, with New brain, Upload a brain and Open an outside folder at the bottom. The four separate buttons beside the picker in the top bar moved into it.
### Fixed
- **Text blocks (for example the TEXT block of an email draft) now wrap** rather than running off the right side. A sideways touchpad swipe while editing no longer triggers the browser's Back.
### Improved
- **Start-up screen:** opening Naota shows the logo and "Starting Naota…" until the first page has its data. Right after an update or a restart it also says the first open can take a little longer.
- **All screens waiting on data now share the loading look of the Partners page:** a small spinner with "Loading", or a centered spinner for a full page. Pages still loading no longer wrongly say "in development".
- **The top bar only shows node and link counts on the neural graph screen**, which keeps other pages tidier.
- **Each brain in the brain picker now shows its node and link counts**, matching how its graph counts them. The counting happens only when you open the picker, so pages load just as fast.
- **On the Partners and Teams pages, "Loading…" appears** where a list or conversation is still on its way, rather than a blank space that seemed frozen.
- **A team opens with its Info tab showing** in the side panel on a wide screen. Close the panel and Naota remembers it next time.
- **The team search, settings and close buttons look neater:** square, no border, styled like the tabs next to them.
- **The team list loads roughly 2.5 times quicker**, and a team opens just as fast with a hundred messages as with tens of thousands.

## [1.22.0] - 2026-11-09
### Improved
- **The app starts up noticeably quicker.** The ~110 interface files needed at startup now arrive as a single bundle. With 150 ms of network delay, the Partners list appears after roughly 2 seconds, down from almost 5.
- **No stall on the first page after a restart or an update.** Minified files are kept on disk; only files that just changed are minified again.
- **The Partners page no longer waits in a queue.** The reads for the list, the Resonance status and background work run off the main loop and stop holding up other requests.
### Fixed
- **ChatGPT (Codex) keeps its tools when a chat resumes after a few idle minutes.** Calendar, Zalo and Drive work on the next turn.
- **On Windows, Codex background work at the "Can write" level writes files again.**
- **After a chat turn, memories no longer break or lose details.** If a memory's description contains a colon, its type, description and tags are still kept. An already broken memory is fixed once you edit it in the app.
- **Team jobs and background work now run on Ollama Local.** The "engine is not ready" message no longer appears when your home Ollama has no key.
- **Behind Caddy (Hostinger VPS) the Facebook sign-in button is no longer locked.**
- **The CapCut card signs in.**
- **GitHub in chat uses the saved check commands** and understands apps in a subfolder.
- **Opening a chat on the Partners page no longer says "taking too long" by mistake.** No error while the page is reconnecting. A Naota Core open that hangs shows the error with Retry, and Retry really loads again.
- **When ChatGPT (Codex) background work is refused file writes, it now reports an environment problem** and what to change, rather than staying stuck in "waiting for your answer".
- **Memories saved by background work no longer pick up the source of a chat** that was open at that moment.

## [1.21.0] - 2026-11-09
### Added
- **In groups, personal Zalo bots now show "typing...".** It begins only once the bot decides to reply (because it was called, or the judge chose to join in) and stays until the reply goes out, so groups no longer wait in silence for 20-30 seconds. Messages the bot ignores show nothing.
- **An on/off switch in each bot's settings on the Chatbot page**, on by default.
### Fixed
- **Zalo's Import old messages button actually imports.** Any chat with even one message in the Inbox used to be skipped, so on an account already recording conversations the import added almost nothing. A chat that has messages now gets the ones older than its first message, placed above it in time order.
- Old messages that get imported do not appear at the bottom of an open chat, the bot does not treat them as new, and groups still keep just their most recent messages.
- **"typing..." in private chats no longer stops for an hour.** A single chat refused by Zalo, or an MCP restart, used to turn it off in all chats of that account for an hour. Now only that one turn misses it, and it stays on until the message is sent.
### Improved
- **Opening the neural graph no longer freezes the whole app.** The graph's file watcher is built on its own thread, so a brain with many folders no longer makes everything else wait up to 2 seconds.
- **Every outgoing connection shares one set of security certificates**, loaded once at start-up. Before, each outgoing call (Telegram, Zalo, models...) loaded the whole set again, once freezing the app for almost 2 seconds.
- **Reading the personal Zalo history runs in the background.** Looking for missed messages in the history file no longer blocks anything else.
## [1.20.1] - 2026-11-09
### Improved
- Third-party docs cleanup.

## [1.20.0] - 2026-11-09
### Added
- **The chat shows the engine's task plan as a checklist.** When Claude Code, ChatGPT (Codex) or Grok Build plans a multi-step job, a "Plan 2/5" card appears above the answer: done items ticked and struck through, the running one in bold, the rest open. The activity line under the chat says which step it is on. The card stays after a reload and costs no extra tokens.
- **The seven API-key brains show the Plan card too.** OpenRouter, OpenAI, Anthropic API, Gemini, Groq, DeepSeek and Ollama get a `naota_plan` tool: for a job of three steps or more the model lists the steps and ticks each one off. It costs about 200 tokens a request; switch it off in the composer **+** menu, **Plan long jobs (API brains)**. Only the owner's chat gets it, not customer bots or background jobs.
- **The Jobs tab on the Partners page shows what the assistant is doing in the chat**: a "Working in the chat" card with the step count and the plan, gone when the turn ends.
- **The Jobs tab lists the workflow runs the assistant took part in.** A running one says which step and whose, one waiting for review sits under Needs you, a failed one is marked failed, and Open goes to that workflow. The source filter gains "Workflows".
- **Each chat in the left column carries a small folder tag with its project name.** The tag hides while the list is filtered to that one project.
- **The engine tag names the brain:** "Claude", "Codex", "Grok", "OpenRouter" and so on instead of internal ids such as "cli".
### Improved
- **Answers stretch across the whole chat** instead of leaving a wide gap on the right. On the Partners page on an iPad an answer grows from about 780px to over 1,000px; on a very wide monitor it stops at about 120 letters per line. The Chat and Teams pages follow the same rule.
### Fixed
- **The status dot on an assistant's card agrees with its Jobs tab.** A job you pressed Done on or deleted no longer lights the green or red dot.
- **A workflow run cut off mid-way** (the server stopped during it) no longer stays In progress for ever.
- **Reinstalling a Store agent brings it back on the Partners page.** Renaming or editing a pack's agent, uninstalling and installing again used to skip it. Your copy is kept and the pack's copy is added under a new name, shown on screen.
- **Deleting a pack's agents, workflows or skills in the app makes the Store stop saying "Installed"**, and the card offers Install again. Uninstalling a pack also cleans up a turned-off skill and the copy Claude Code loads.

## [1.19.0] - 2026-11-09
### Security
- **To do after updating:** open each chatbot's Agent, add the price lists, policies and guides the bot should read, then press **Try** to make sure it still answers well. A bot with no listed file answers from its Agent's role only.
- **Bots only read the documents listed in their Agent's Documents section**, along with the `rieng-theo-nhom/` folder and Google files linked from the Agent. Before, all notes in the brain counted as documents, so a bot might quote the owner's private notes to customers.
- **The Account page has a new Security tab.** It shows 2FA, signed-in devices (IP, browser, last activity) and a history of successful and failed sign-ins plus every account change. You can sign out a single device or all the others without a password change.
- **Instant alerts on account changes.** Username, password or 2FA changes and sign-ins from a new network reach the owner's bell and Telegram right away.
- **If the settings file is edited outside NAOTA**, every device is signed out and a red warning shows. The first start on this version only records the current account and signs no one out.
- **The AI assistant can no longer touch secret files** (settings, encryption key, sessions) at any permission level.
- **Removing 2FA when locked out:** add `NAOTA_RESET_2FA=1` and redeploy. Each value works once.
- **Hostinger: once an HTTPS domain is set, port 7777 is closed to the Internet**, so only the encrypted way in remains.
- **A leaked admin link stays out of Google.** Every NAOTA page now carries `noindex`, the login screen and share links included.
- **AI bots cannot read NAOTA.** GPTBot, ClaudeBot, PerplexityBot, SEO tools and scanners such as Shodan and Censys get a 403. NAOTA also serves a `/robots.txt` that forbids them.
- Real browsers, link previews in Zalo or Telegram, the Meta, Threads and Zalo OA webhooks, `/s/` share links and Naota Gate work as before. To turn the blocking off, set `NAOTA_BLOCK_BOTS=0`.
- **Account security files stay out of git and Docker images** when you run `git add -A` or a local `docker build`.
### Fixed
- **Reminders, auto learning and bot document lookups stop freezing the app for seconds.** They now run on worker threads and do not scan the entire brain.
- **The Partners page no longer waits for the Resonance data lock**, and the connection catalog is not re-checked on disk with every call.

## [1.18.0] - 2026-11-09
### Fixed
- **A failure that needs you is now an urgent notice.** It used to be "important", and the default notice filter sends only urgent ones to Telegram, so on a fresh install a failed job never reached your phone. You can still turn the Incidents group down in Notifications.
- **A failed job now always reaches the owner's Telegram.** A job made in a web chat that fails and needs you used to report only to that chat; it now also sends one message to your Telegram, so you hear about it away from the computer.
- **A Team job that is blocked, fails or waits for your approval** used to stay in the bell only; it now also goes to your Telegram.
### Improved
- **No more overlapping text in the 3D Office.** Each desk's name sits on that desk, never wider than it, and a long name wraps onto two lines. Where two cards meet on screen, the more important one stays (department, running job, failed job) and the other hides until you zoom in.
- The **Needs you** section of the Office page says whether failure alerts reach Telegram. With Telegram not connected it says the alerts stay in the bell, with a button to Settings.

## [1.17.0] - 2026-11-09
### Added
- **Meeting room in the 3D office**: while a team leader splits a job or sums it up, the whole team walks into the meeting room and sits round the table, then walks back to their desks.
- **Talk bubbles** over an assistant speaking in a team: splitting the work, talking, working for the team, helping.
- **News ticker** under the 3D office: who just gave what to whom, which run just passed or failed, newest first.
- **AI cost of the day** joins the numbers at the top, with the number of AI calls. It covers the whole server; engines on a monthly plan count 0.
- **Each department sign** now adds its assistants, runs and failures of the day, and each department has **glass walls** on three sides, the front left open.

## [1.16.0] - 2026-11-09
### Added
- **Office: see assistants hand work to each other.** A new **Handoffs this day** list shows who gave what to whom, when, and whether it is in progress, done or failed. It reads team leaders assigning members, members asking each other for help, board cards given to an assistant, and workflow steps passing work along.
- **In 3D** each handoff is a sheet flying along a dashed route from the giver's desk to the receiver's, with the job's name; the receiver starts typing. Work you hand out leaves from the **You** figure at the front of the office. **Replay this day** plays the handoffs too, at their real times.
- An assistant working on a team step or a board card lights its desk and shows in **Running right now**. New work handed out reloads the page at once.

## [1.15.0] - 2026-11-09
### Added
- **3D office**: press **3D view** on the Office page. One area per department, one desk per assistant and per automated job, each lamp in the job's real state.
- **Tap a desk** to see that job: runs passed, last run, why it stopped and what to do.
- **Running right now**: a strip at the top of the Office page shows what runs at this second (loops, schedules, board tasks, background commands), since when and for how long. It asks the system every 5 seconds and the clock counts each second.
- In 3D a running desk turns its **lamp blue**, shows a **Running** tag and its worker keeps typing; when the run ends the lamp shows the result and a Pass or Fail mark appears at once.
- **Replay a day**: pick a day and press **Replay this day**; each run appears in order with a Pass or Fail mark over its desk.
- Workers move only when the logs show a new run. The 3D part loads only when you ask, and a device without 3D keeps the cards.

## [1.14.0] - 2026-11-09
### Added
- **Office page** (sidebar, under Tasks): one card per department. Green runs right, blinking red is broken or paused itself, grey means nobody.
- **Needs you list**: jobs that paused, failed, ran late, missed a target or wait for review, with the reason and what to do.
- **Real numbers from the logs**: runs and failures in your time zone, refreshed every 30 seconds; pick a past day to look back.
- **Daily targets** live in `Naota/office.json`. The page only reads, and hides tokens and server paths.

## [1.13.1] - 2026-11-08
### Fixed
- **Zalo messages after a short connection drop** now reach the inbox, not only the chat history.
- **One Zalo message that fails to process** no longer takes the messages that arrived with it down too.
- **Zalo connection errors are written to the log** instead of being ignored, so a lost message leaves a trace.

## [1.13.0] - 2026-11-08
### Added
- **The ChatGPT plan hears your voice**, at no cost beyond the plan. The ear follows the model in use, nothing to set.
- **Zalo OA connects with Zalo's OAuth v4 sign-in**, no pasted refresh token.
- **Accept or send back a job** that failed its automatic check, right from chat.
### Improved
- **GitHub cross review is your call**, off by default, on the chat's own model or the model picked on each card.
- **A job that fails its automatic check** goes back to the worker instead of asking you an empty question.
- **Dictation keeps running** when you switch tab or app.
### Fixed
- **After an update the dashboard stays on your brain**, so teams no longer vanish.
- **The Partners page chat box** no longer stays locked after an update.

## [1.12.0] - 2026-11-08
### Added
- **Admin channel chats** show in the history of Naota Core and of the linked agent, the owner's Zalo bot included.
- **Agent cards show their tags** on the line under the name, next to the avatar.
### Improved
- **Chats and pages open instantly** from what this browser saw before, then update once the server answers.
- **App start, page and chat switches** read everything they need in one round trip.
- **Chat turns, Kanban jobs and heavy page reads** no longer slow down other clicks.
- **Read aloud** picks an English or Vietnamese voice by the answer's language.
### Fixed
- **The iPhone app (iOS 26, 27)** no longer shows a blur strip at the top. An icon added before needs to be removed and added again.
- **Customer chatbots stay silent** when the Claude plan hits its monthly spend limit, instead of sending the English error to a customer.

## [1.11.0] - 2026-11-08
### Added
- **Name each account** at its first sign-in and rename it later, so two accounts never read alike.
- **Upload your own avatar picture** and use it as the browser tab icon, so several NAOTA side by side are easy to tell apart.
- **Chat over the API without waiting** (`POST /chat/jobs`): send the job, come back for the result later.
### Improved
- **The provider list on the Models page** opens in place, not in a separate sheet.
- **An assistant's role** sits in an (i) button next to the name, no more grey line cut off halfway.
- **The Team page** folds its explanations and the team description into the (i).
- **Voice calls with a partner** keep long instructions and pinned rules.
- **No more time caps** on Grok, Claude Code, ChatGPT, background work and Teams: long jobs run to the end, the Stop button still works.
- **Pages and chat switches no longer freeze** while background jobs write.
### Fixed
- **Missing private Zalo messages** are caught up from the history, only when the history really has new ones.
- **Zalo voice messages** are heard again by Groq and OpenAI.
- **Antigravity** no longer stops at 15 minutes.
- **A chat that moves to a second Claude account** no longer dies with "ProcessError exit code 1".
- **A merged PR** no longer keeps the chat's "waiting for checks" icon.

## [1.10.0] - 2026-11-08
### Added
- **A suggested next message** shows faded in the empty chat box, press Tab to fill it in.
- **A red unread dot** on every chat history list, gone once you open that chat.
- **Pick a ChatGPT Live voice** for each partner.
- **Turn scheduled jobs off on one machine**, so two machines on the same brain do not run the same job twice.
### Improved
- **A voice call with a partner** introduces itself as that partner, not as the main assistant.
- **A workflow agent** with no model of its own runs on the main model instead of falling back to Claude.
- **The Chatbot page** opens faster on a big inbox.
### Fixed
- **Chat no longer gets stuck on "Lost the connection"** after one failed message or an expired sign-in.

## [1.9.0] - 2026-11-07
### Added
- **Share links page rebuilt:** change the address after `/s/`, see views per link, search, filter, sort and page through them.
- **A QR code** for every share link.
- **Cloudflare is a built-in connection**, next to GitHub, by token or web sign-in.
- **One priority star a day.**
- **Sounds when you tick a task**, with an on/off switch next to the light/dark button.
- **A missed habit** gets Skip and Delete buttons.
- **Everything in Mine now reaches the notifications**, not just part of it.
### Improved
- **Dictation rewrites the sentence:** words appear right in the chat box, and when you finish a model rewrites them in context before sending. On any error the sentence stays as heard.
- **The mic hears AI names right**, such as Groq, Claude and Gemini, without pushing your own words aside.
- **A failed GitHub push retries itself**, and resumes as soon as GitHub is connected again.
- **A GitHub merge keeps running** when the panel or tab is closed.
- **The GitHub repo list** takes the look of the Tasks page.
- **The chat's model chip** shows the model really answering during a fallback.
### Fixed
- **No lost messages** when you switch apps right after sending on a phone: a message is kept until the server confirms it.
- **When ChatGPT Live runs out** it moves to another account or call path instead of staying on the exhausted plan.
- **Android** no longer loses or repeats words in dictation.
- **GitHub push from chat** no longer stalls on another OS's check.
- **The chat's GitHub icon** no longer stays orange after a merge.
- **GitHub cross review** no longer picks a plan that can never run it.
- **iPhone:** the menu no longer covers the language picker, and a home screen app takes taps in the right place again.
- **The + button on the Tasks page** no longer covers the last row on a phone.
- **No empty answer bubble** when coming back to a chat that is still running.

## [1.8.1] - 2026-11-07
### Fixed
- **A Zalo account that gets signed out now rings the bell:** the bot used to go silent with the owner unaware, because the error only reached the server log. The bell and Telegram now say which account must sign in again, and the bot card gives the real reason.

## [1.8.0] - 2026-11-05
### Security
- **Several leaks closed after a review:** chatbots and background work below Full access can no longer write where code runs, scheduled jobs cannot exceed their maker's level, HTML files opened from the brain run in a sandbox, and other pages on the machine cannot send commands into NAOTA.
### Added
- **A new Models page:** Disconnect on every card, OpenAI Compatible and Claude Compatible take several keys and switch when one runs out, and Antigravity on a VPS can add accounts (not yet tried with a real `agy`).
- **Naota Core edits like any assistant** and can have its own name per brain. **One bot serves up to 100 Facebook Pages.** The Avatar has a menu you arrange, and a voice call from an assistant's chat speaks as that assistant.
### Improved
- **Background work on an API key runs to the end**, up to 500 tool rounds, with a real terminal at Full access. **Chat can edit every task and appointment** in your to-do list.
- **Faster and lighter:** switching chats, Tasks, Teams and Assistants is instant, the speak-to-type mic reaches the customer reply box, Enter sends, and Android no longer repeats words.

## [1.7.0] - 2026-11-05
### Added
- **My tasks gets a daily pulse**: a Clean day streak, a star on up to 3 priorities, Skip this time for repeats, Move and Delete icons on each row (Undo if you delete by mistake), and a word of praise when you finish.
- **A long answer rings your phone**: from 3 minutes up the bell rings, unless the device is open. A background command reports to the right chat when it ends and carries on with what was planned.
### Improved
- **Scheduled jobs made in a partner chat** report to that chat and run as that assistant, and failures go back there too. Jobs made earlier run as before. Schedules on Codex can now hand work to a Team.
- **The inbox opens a chat at once** and loads only what is new. **Claude plan names are right** per vendor (Ultra, for example).

## [1.6.1] - 2026-11-04
### Added
- **Edit Agent button in the Chatbot form**: edit the bot's Agent on the spot, and what you typed in the form stays.
### Fixed
- **Rules taught to an assistant in chat now reach its bot**: at every permission level, with no need to copy them into the Agent file.
- **Bots read Zalo contact cards**: when a customer sends one, the bot and the inbox see the name and phone number.
- **Read only, Reads documents and Can write bots know the current time**: asked about today or opening hours, the bot no longer has to guess.

## [1.6.0] - 2026-11-04
### Added
- **Threads on the Meta connection card**: replies under your Threads posts reach the inbox and the bot can answer publicly. Each account picks off, inbox only, or bot replies. Threads only lets you hide a reply, not delete it, so NAOTA says that and asks first.
- **Teams do more**: attach a GitHub repo (edits on its own branch, opens a PR, red CI gets at most 3 fix rounds), call `/skill` in the team chat, and members open a job when given one in the chat, at most 5 a day by default.
- **My tasks get Tags and subtasks**: old Projects become tags, nothing is lost. Notes can link to pages, `[[notes]]` and files.
- **Internal API channel (experimental)**: one of your servers asks a Chatbot over HTTP. The key shows once, the bot only reads, and by default only the machine running NAOTA can call it.

### Improved
- **Drag to reorder** projects, pinned chats and tags, the same order on every device. The Naota Core card says which model it runs on and can pick one. Phones get an **Install on phone** button in the menu.
- **Claude Code waits for background work** before it carries on, up to 30 minutes. The answer to a message added mid-turn shows right below it. Antigravity no longer warns by mistake that it could not read the context file.

## [1.5.0] - 2026-11-04
### Added
- **Message a commenter privately** from their comment thread: pick Reply publicly or Message privately above the box. Meta allows one per comment, within 7 days.
- **Instagram in the shared inbox**: tick "Also connect the Page's Instagram" when connecting, and Instagram messages and comments arrive in the same place, with the same bot as the Page.
- **The "..." menu on each chat** now has View profile, Block and Delete chat. NAOTA always asks before Delete, because deleting a comment or a personal Zalo chat really deletes it there.

### Improved
- The Facebook Messenger card is now **Meta connection**, with an icon for each app and a **Disconnect** button on each Page. Past chats stay. Comments and Instagram get their own icons in the inbox.

## [1.4.0] - 2026-11-03
### Added
- **Pick a time zone** in **Settings** (the Language and time zone block) and in the last step of first-run setup. "Today", "yesterday", reminders and report numbers follow it, even when the server runs on UTC. The default is Vietnam time.

### Fixed
- **No more freezing while NAOTA is answering**, and no more "Reconnecting" over and over on a slow device or network.
- **A small server (1-2 vCPU VPS) no longer stalls** because a few slow jobs blocked the whole app. The voice-note listener leaves one core to the server.
- **The Claude 5-hour limit notice shows the reset time in your time zone**, not UTC.
- Windows: `npx` connections no longer break when a path has a space, and `/C:/...` links in answers open.

### Improved
- **New Claude Code chats use less of your plan limit**: the system prompt stays identical between chats, so it is read back from the cache.
- Tables with 4 or more columns in Chat get more width on a computer, while ordinary text keeps an easy line length.

## [1.3.6] - 2026-11-03
### Fixed
- **On a phone, the Update button at the foot of the menu closes the menu**, so the Update page shows right away. The page used to change behind a menu that stayed open.
- **Tapping Advanced on a phone no longer closes the menu**, so the items inside can be picked.

## [1.3.4] - 2026-11-03
### Fixed
- **The Zalo bot notices when it is tagged in a group by the account's Zalo name**, even right after a server restart. NAOTA used to forget that name on every restart, so a tag that did not match the connection name got no answer.

## [1.3.3] - 2026-11-03
### Fixed
- **The Chatbot page names the brain you picked**, instead of the word "brain" or a folder path.

## [1.3.2] - 2026-11-03
### Improved
- **Page titles match the sidebar names**: Brain map, Tasks, Partners, Connections, Models.
- **On phones the brain picker sits at the top of the menu**, so you see which brain you are in as soon as you open it.

## [1.3.1] - 2026-11-03
### Improved
- Version number only. The two changes meant for this release are in 1.3.2.

## [1.3.0] - 2026-11-03
### Improved
- **A new one-column sidebar**: items in blocks with small names (Team, Knowledge, Connections, System).
- **Plainer item names in the sidebar** (Vietnamese interface): brain map, chat, to-do, assistants, data connections, model picker.
- **The version and an Update button always show at the foot of the sidebar**; the button turns yellow when a new version is out.
- **Advanced sits under Account** and unfolds Terminal, Plugins, Webhooks, Logins, Share links and the NAOTA community. Language is picked in Settings. Pages and the top bar stay as in 1.2.1.

## [1.2.1] - 2026-11-03
### Improved
- **The Store has Naota Gate**: ChatGPT and Claude connect to Naota through one pack, read and post into your chats, and keep a log. Machines with the **Naota in ChatGPT** pack see Gate as an update, no need to reconnect.
- **14 Store packs now have English ids**, for example Customer management is `naota.crm`. Installed packs show **Update available** and update in place, keeping their data.

## [1.2.0] - 2026-11-03
### Added
- **ChatGPT and Claude keep a log in Naota.** When you work something out with an outside AI connected to Naota, it notes what you said, what you decided and why. Naota keeps the context and remembers your decisions, at no cost in Naota runs.
### Improved
- The **Learn** page names **NAOTA** throughout: sync NAOTA with GitHub, NAOTA learns from your chats, what NAOTA has learned.

## [1.1.1] - 2026-11-03
### Fixed
- **The phone menu no longer overlaps.** The last items (Connections, Store, System...) used to spill over the language, brain picker and version rows. Everything now sits in order; scroll down to reach it.

## [1.1.0] - 2026-11-02
### Added
- **Desktop installers.** Download Naota-Setup.exe (Windows) or Naota-macOS.dmg (Mac) and open it like any app, no commands to type.
- **Connect a Facebook Page once for three jobs:** press Log in with Facebook and the bot answers Messenger messages, replies to comments under posts, and Naota posts to the Page now or on a schedule. A step-by-step guide is included.
- **Voice messages without Groq:** use an OpenAI or Gemini key, or a listener that runs on the machine itself. The personal Zalo chatbot hears voice messages and looks at videos customers send.
- **Outside AI can hand Naota work:** find, read and send a message into a Naota conversation as if you typed it, which you can watch live and stop at any time.
### Improved
- **Answers appear as they are written** on every brain: Claude Code, Grok Build, Antigravity and the API key brains.
- **Redesigned Webhook page:** a one-line overview, each webhook opens in its own window, and workflows can be searched by name.
- **Brain picker** drawn by Naota, the same on every device, with your own order. An .html file opens on its live page with the code one tab away. A long paste shows a preview first, then you choose to paste or attach it.
- **Teams retry** a step that hit a temporary error, and each part of a plan states which parts it waits for.
### Fixed
- Claude sign-in finishes on its own on a machine with a browser, no code needed. Dropping a file on the main chat works again, memory recall no longer picks up old run logs, and accented file names stay intact on download.
## [1.0.5] - 2026-11-02
### Fixed
- **The Update button on a VPS no longer waits forever.** When the server runs NAOTA as a normal user that may not update itself, the page now shows the error at once, with the manual update command and how to enable the button, instead of waiting 10 minutes and asking for a reload.

## [1.0.4] - 2026-11-02
### Improved
- **New icon set** across the sidebar and the whole app.
- **Mascot** is now called **Avatar**.
- **Updates** has its own sidebar item right under **Account**, with a **New** badge when a newer version is out.
- Leftover "brain" wording in the interface, the Plugins page and the Learn page now reads clearly: brain means your notes vault, AI model means Claude, ChatGPT and the like.

## [1.0.3] - 2026-11-02
### Improved
- The Account and Settings name block and the Models main-card badge now come from translations (Vietnamese: Tên NAOTA, Chính).

## [1.0.2] - 2026-11-02
### Improved
- **One name for the store** in Vietnamese: the Agents, Data sources and Plugins pages now match the sidebar.
- **Fewer English terms in Vietnamese** on the Learn, Models and Account pages. The account name field reads **Your NAOTA name**.

## [1.0.1] - 2026-11-02
### Improved
- **A tidier sidebar.** Every item shows at once, no groups to open. Rarely used pages sit in a folded **Advanced** group and **System** is pinned to the bottom.
- **Clearer menu names** in Vietnamese. Voice commands accept the new names too.
- **A plainer welcome screen.** Pick a brain by the plan you already have, then click **Sign in with Claude** on the **Models** page, no terminal command needed.
- **Home page labels** are translated in Vietnamese (vault, agents, skills, workflows, note counts).
## [1.0.0] - 2026-10-31
### Added
- **NAOTA is born.** Your own AI brain, built by Hoang Ngoc Vuong for the NAOTA community.
