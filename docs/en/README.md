# 📚 NAOTA guides

*[Tiếng Việt](../README.md) · **English***

One page per feature. Every page stands on its own and says where the feature lives, which buttons to press and what to expect.

> New here? Install first with [Installation in the README](../../README.en.md#-installation), then continue with [01 - Getting started and first setup](01-getting-started.md).

The left rail of the dashboard keeps the four most used pages at the top (Brain map, Chat, Tasks, Office), followed by **5 groups**: Capabilities, Knowledge, Connections, System and Advanced. The list below is arranged along roughly the same lines.

## Contents

### First steps
- [01 - Getting started and first setup](01-getting-started.md) - make the admin account, sign the brain in, pick an engine and a model, tour the Settings page.

### Daily use (top of the rail and the Knowledge group)
- [02 - Chat and voice](02-chat-and-voice.md) - typing and talking hands-free, slash commands, answer buttons, attaching files, making images.
- [03 - Knowledge graph](03-knowledge-graph.md) - wikilinks, colours per category, the timelapse, the graph toggles.
- [04 - Sessions](04-sessions.md) - keep, reopen, rename and delete conversations, search inside them, shrink a long one.
- [05 - File manager](05-file-manager.md) - walk through the brain, find a file by name or by what it says, edit .md/.txt in place, upload and download.

### Terminal (Advanced group)
- [27 - Terminal](27-code-terminal.md) - a real shell on the Naota machine, right inside the dashboard, no SSH needed.

### More abilities (Capabilities group)
- [06 - Skills](06-skills.md) - sort, search, switch on and off, add, edit, delete, import and export skills.
- [07 - Agents and Workflows](07-agents-and-workflows.md) - specialist helpers, and chains of steps that run on their own.
- [20 - Plugins](20-plugins.md) - one Python folder adds a native tool or hook that every engine can use.
- [25 - Chatbot (a dedicated bot)](25-chatbots.md) - an Agent serving customers through its own Telegram or Zalo bot, with a separate brain and a hand-off to a person.
- [28 - Customer conversations (Inbox)](28-customer-conversations.md) - all customer chats with your bots and your personal Zalo in one list, and a takeover button when a person must step in.
- [29 - Slack and WhatsApp](29-slack-whatsapp.md) - talk to Naota and run customer bots on Slack (no domain required) and on WhatsApp (the official Meta API).
- [30 - Discord and Lark/Feishu](30-discord-lark.md) - talk to Naota from Discord and Lark/Feishu, set up on the My channels page, no domain required.
- [31 - Messenger](31-messenger.md) - a customer bot for the inbox of your Facebook Page (official Meta API, HTTPS domain required).
- [36 - WeChat](36-wechat.md) - a customer bot for the followers of your WeChat Official Account (official API, needs a domain and a verified account).
  - [Messenger step by step](31-messenger-step-by-step.md) - each click on the Meta site, written for a first setup.
- [32 - Web page watch](32-page-watch.md) - check a page on a timer for a price, a phrase or any change, with no token cost.
- [33 - Saved logins (cookies)](33-login-vault.md) - store your own sign-ins (cookies) so Naota can open and watch pages that need them.
- [38 - Browser](38-browser.md) - a real Chromium on the Naota machine, shown in the dashboard; sign in, save the session to Saved logins, and downloads go into the brain.

### Work in the background (Tasks and Memory pages)
- [08 - Recurring jobs and reminders](08-recurring-jobs.md) - background loops, plus reminders at a set time or on a cron schedule.
- [21 - Work (Kanban)](21-kanban-work.md) - describe a goal in plain words; the AI writes the task out and runs it in the background.
- [22 - Self-learning](22-self-learning.md) - after each conversation Naota pulls out memories and drafts Wiki pages and skills, and every change can be undone.

### Connections and channels (Connections group)
- [09 - Connections and business data](09-connections-and-business-data.md) - the store of outside services with several accounts each, their permissions, and reports built on real numbers.
- [11 - The Telegram channel](11-telegram.md) - ask Naota from your phone, send files and get files back.
- [26 - The Zalo Bot channel](26-zalo-bot-channel.md) - ask Naota on Zalo through the official API, paired in one click.
- [12 - Zalo Agent MCP](12-zalo-agent-mcp.md) - sign in with a QR code, read and search old messages, send messages through the standard MCP.
- [24 - The Naota CLI (terminal)](24-cli.md) - run `naota "..."` in a terminal, make API tokens, use it inside scripts.

### Brain and data
- [13 - Second Brain: memory, Wiki, INGEST](13-second-brain.md) - several brains, a memory that keeps growing, turning sources into knowledge.
- [34 - GitHub inside chat](34-github-in-chat.md) - link repos to a conversation; Naota checks them, pushes, opens a PR, follows CI, repairs a red run and merges once it is green.
- [35 - Zalo OA](35-zalo-oa.md) - a customer bot for the inbox of your Zalo Official Account (official OA API v3, HTTPS domain required).
- [18 - Backing the brain up to GitHub](18-github-backup.md) - sync both ways with a private repo, and get everything back after losing a computer or a VPS.
- [19 - Tasks and Dataview in notes](19-tasks-and-dataview.md) - checkboxes that save themselves the Obsidian way, and ```dataview blocks that actually run.

### Accounts, look and settings (System group)
- [10 - Models and engines](10-models-and-engines.md) - move the brain between Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Gemini, Anthropic, Groq and Ollama and keep every ability; thinking levels; the model for background work.
- [14 - Security and accounts](14-security-and-accounts.md) - required sign-in, passwords, limits on repeated attempts, encrypted secret keys.
- [15 - Branding and custom domains](15-branding-and-domains.md) - your own logo and avatar, pointing a domain at Naota, turning on HTTPS.
- [16 - .env configuration](16-env-configuration.md) - every environment variable, explained.
- [23 - Usage: tokens and cost](23-usage-and-cost.md) - input and output tokens counted per day, per provider and per source.

### Fixing problems
- [17 - Troubleshooting and FAQ](17-troubleshooting.md) - the usual errors and what to do about each.

---

## English pages at the top of the repository

- [README.md](../../README.md) - what Naota is, and how to install it.
- [QUICKSTART.en.md](../../QUICKSTART.en.md) - your first 10 minutes.
- [DEPLOY.en.md](../../DEPLOY.en.md) - putting Naota on a server or a VPS.
- [CONTRIBUTING.md](../../CONTRIBUTING.md) - how to help with the project.

Button names, menu paths and screenshots follow the interface language chosen on the Settings page. Read the English pages with the English interface and the words will match.

## Translating into another language

The docs are the sixth and final step when a new language is added, and that order is on purpose. Naota already replies, routes and formats properly in the new language well before anyone translates these pages.

---

> House style for these pages: practical and short. The em dash (U+2014) is never used; write a plain hyphen "-" instead. Rules for AI agents working on the system are in [CLAUDE.md](../../CLAUDE.md).
