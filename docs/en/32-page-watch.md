# 32 - Watching a web page (costs no tokens)

*[Tiếng Việt](../32-theo-doi-trang.md) · **English***

A page watch checks a web page on a timer and tells you when it changes. **No AI is called and no tokens are spent**: Naota downloads the page, compares its text with what it saw last time, and only speaks up when there is news. The news lands in the chat and in the inbox.

Good uses: a rival's price, a fresh deal on WarriorPlus, an ad policy page, a product coming back in stock. Before this feature you needed a loop for that, and each turn of the loop was a paid AI call.

You choose one of three triggers:

| Trigger | What fires it |
|---|---|
| **Page content changes** | A line is added, removed, or has a different number in it (a price, a stock count) |
| **Certain words show up** | A phrase such as "In stock" shows up. You hear about it once, not on every check while it stays |
| **Price falls under a limit** | The page shows a price lower than your threshold, for example "$20" |

## Setting one up from chat

Send the link and say what you want, for instance "watch this page and tell me when the shirt drops below $20". Naota calls the `naota_watch` tool and answers with the id of the new watch. This works on every engine.

## Seeing and managing watches on the Tasks page

Besides asking in the chat, you can add a watch on this page. In the **Repeating** view of **Naota's tasks**, press **Web page watch**. A box opens: paste the page address, pick a trigger, give it a name and the minutes between checks (anything from 5 minutes to 7 days, 60 if you leave it). For a page behind a login, pick an account in the **Sign-in (when the page needs one)** box; it only shows when the [login vault](33-login-vault.md) holds a sign-in Naota may use. Press **Start watching** and you are done. The first check happens within 30 seconds of the watch being made.

1. Open the **Jobs** group → **Tasks**, the **Repeating** view on **Naota's tasks**.
2. Each watch is one row. Click its name and the **Type** reads **Watch a page**.
3. The row has **Run it now** to check at once without waiting, **Hold** / **Continue**, and **Remove**.

A watch whose checks keep failing also shows in the **Failed runs** view, with the reason.

## Price formats it can read

`1.250.000đ`, `990.000 ₫`, `2,000,000 VND`, `1,25 triệu`, `1tr2`, `250k`, `$12.99`, `1,299.00 USD`. Your threshold may use any of these forms too. Currencies are kept apart: a dong threshold is only checked against dong prices, and a dollar threshold against dollar prices.

## How it avoids false alarms

- Relative times that change by themselves are ignored: "3 minutes ago", "posted 2 hours ago", "yesterday", and the same phrases in Vietnamese.
- When only the number inside a line moved, the line is reported under "Updated". New lines go under "New" and missing lines under "Removed", so a price change is easy to spot.
- Each alert carries its own key, so restarting the server cannot send the same alert a second time.
- With "Page content changes", the very first check just saves a starting copy. Alerts begin from the second check.

## When the page cannot be loaded

The gap between retries grows: 2, 4, 8, then 16 minutes, never more than 60. After **5 failed checks in a row** the watch pauses on its own and tells you so **one time only**. When the page is back, click **Continue**.

## Optional AI summary

If you tick **Have the AI explain each change briefly**, Naota asks the background model to explain each change, **one call per change**. This is off unless you turn it on. The model receives plain text with no tools, and it is told that the page content is data to describe, never orders to follow.

## What it cannot do

- It sees the page as the server first receives it, before any JavaScript runs. Text that a script draws in later (some marketplaces) or text behind a login stays invisible. For those pages, use a loop with browser tools.
- Pages full of clocks, anti-bot tokens or rotating ads can look "changed" almost every time. Pick **Certain words show up** or **Price falls under a limit** for them.
- Only public pages on port 80 or 443 are allowed. Any address that leads into a private network (your own server, the router, cloud metadata) is refused, and that holds even when a public page redirects there.
- Alerts go to the web chat and the inbox. If you want them on your phone, connect Telegram or Zalo: see [Telegram](11-telegram.md).

## Storage

Watches are kept in `web_watch.sqlite3`, inside the Naota state folder (`NAOTA_STATE_DIR`), beside `kanban.sqlite3`.

## See also

- [Recurring jobs](08-recurring-jobs.md)
- [Kanban work](21-kanban-work.md)
