# How NAOTA is built

Start here if you plan to contribute, and read it before you change any code. It explains how
the parts connect in the current release (the number is in [VERSION](VERSION)). Each statement
below was checked against the code, and file paths are included so you can check them too.

Most of the code base is written in Vietnamese. Comments, docstrings and many identifiers are
Vietnamese with the diacritics removed (`bat` means start, `nhac_hen` means reminder, `viec_nen`
means background job). Have GLOSSARY at hand while you read.

## What Naota is

Naota is a personal AI assistant for "business and life" that you host yourself. It is a single
Python FastAPI server plus a dashboard written in plain JavaScript. Everything it knows is kept
as markdown files in one folder, the "Second Brain", which Obsidian can open. The model is
replaceable: the user chooses a "brain", either a subscription CLI like Claude Code or an API
provider like OpenRouter, and Naota's MCP Hub hands every brain the same set of tools. Naota
orchestrates; it does not run inference. So when an answer comes out wrong, first inspect the
prompt Naota assembled, the tools it allowed and the brain folder it used.

## Overview

```mermaid
flowchart LR
  subgraph ENTRY["Where a message comes from"]
    WEB["Browser dashboard<br/>socket at /ws"]
    OWN["Owner channels<br/>Telegram, Zalo Bot"]
    TERM["naota CLI<br/>POST /chat and /chat/stream"]
    CUST["Customer-facing bots<br/>(dedicated chatbots)"]
  end
  WEB --> SRV
  OWN --> SRV
  TERM --> SRV
  CUST --> SRV
  SRV["server/main.py<br/>(FastAPI)"] --> PR["build_system_prompt joins<br/>CLAUDE.md, MEMORY.md, skills, channel block"]
  PR --> PICK{"_chat_provider_for_session<br/>picks the engine"}
  PICK -->|"cli or oauth kind"| SUB["Plan-based CLIs<br/>Claude Agent SDK, Codex,<br/>Grok Build, Antigravity"]
  PICK -->|"api kind"| API["server/engine.py<br/>(API engines)"]
  SUB -->|"single MCP server called naota<br/>over HTTP /hub/mcp"| HUB["server/mcp_hub.py<br/>(MCP Hub)"]
  API -->|"same process, discover_all()"| HUB
  HUB --> EXT["Connected MCP servers<br/>POS, ads, calendar, Zalo..."]
  HUB --> PLG["system/plugins<br/>and user plugins"]
  HUB --> VLT["Skills and vault file tools"]
  SRV --> BR[("BRAINS_DIR<br/>brain vaults")]
  SRV --> STATE[("NAOTA_STATE_DIR<br/>runtime state")]
  JOBS["Work in the background<br/>Kanban, loops, reminders,<br/>self-learning"] --> PICK
```

### The path of a single chat turn

1. **In the browser**, the user types or talks. `dashboard/app.js` owns the WebSocket to `/ws`,
   while `dashboard/voice.js` and the `voice-*.js` files take care of speech.
2. **The `/ws` handler** is `websocket_endpoint` in `server/routes/web_chat.py`; the receive loop
   it runs is `_chat_socket` in `server/chat_socket.py` (main.py keeps the name, tests replace it).
   Each turn is a server-side job held by `chat_runtime.ChatRuntime`. The socket only subscribes
   to it, so a closed or reloaded tab does not stop the turn.
3. **The prompt** comes from `build_system_prompt()`. It joins the repo-root `CLAUDE.md` (the
   "prompt kernel"), the brain's `memory/MEMORY.md`, the project and session blocks, the skill
   index, the channel block (`channel_context.py`) and, last, a language block.
4. **Choosing the brain:** `_chat_provider_for_session()` looks at `settings.json` (`model.main`,
   or the model pinned on that session) and hands back a provider from `PROVIDER_DEFS`.
5. **Running the engine:** all engines emit one shared event stream,
   `{type: text | tool_call | tool_result | final | error}`. The contract is written at the top
   of `server/claude_sdk_engine.py`.
6. **Tool calls** pass through the MCP Hub. It combines the tools of all connections, checks
   permissions in code and keeps an audit log.
7. **The answer streams back** on the socket, and `dashboard/chat-render.js` draws the markdown.
8. **Once the turn ends**, `_persist_turn()` stores it in SQLite (`sessions.py`, searchable with
   FTS5). Later, `learn.py` may extract memories from it.

The other ways in (Telegram, the Zalo Bot channel, the CLI and dedicated chatbots) all go
through one common shell: `_tg_answer()` in `main.py` with `_tg_answer_engine()` from
`bot_tool_turns.py`, called with
`channel="telegram"`, `"zalo"`, `"cli"` and so on. Build any new channel on that shell; do not
duplicate it.

## Engines: the replaceable brain

There are 12 providers in `PROVIDER_DEFS` (`server/provider_cards.py`, imported back on `main.py`). The `kind` of a provider says what
it can do, not who sells it:

- **`cli`**: `anthropic-cli` (Claude Code), `grok-cli` and `antigravity-cli`. Code:
  `claude_sdk_engine.py` through `claude_cli.claude_engine()`, `grok_cli.py`,
  `antigravity_cli.py`. Each runs the vendor's own agent binary on the user's plan, which brings
  native MCP, a shell, web fetching and sub-agents.
- **`oauth`**: `openai-oauth` (ChatGPT through Codex). Code: `CodexCLI` in `claude_cli.py`,
  which starts `codex exec`. It can do everything `cli` can.
- **`api`**: `openrouter`, `anthropic-api`, `openai`, `gemini`, `groq`, `ollama` (Cloud),
  `ollama-local` and `openai-compat`. Code: `engine.py` (`*_chat_with_mcp`), driven by
  `main._api_stream_mcp()`. These get a tool loop over the hub and the vault file tools. The
  owner's work, background work included, may use up to `NAOTA_MAX_TOOL_ROUNDS_CODING` tool
  rounds per turn (500 by default, 2000 at most, 0 for no limit); customer bots use
  `NAOTA_MAX_TOOL_ROUNDS` (30 by default). Once results pass `NAOTA_TOOL_LOOP_BUDGET_CHARS`, the
  older ones are cut down.

Good to know:

- Naota does not read the user's Claude login token. It starts the real `claude` binary through
  the official `claude-agent-sdk` (`claude_auth.py` explains why). Codex, Grok and Antigravity
  likewise hold their own credentials.
- Gemini CLI is gone, because Google ended its personal tiers. Antigravity CLI took its place.
- Background jobs may run on another, cheaper engine: see `aux_engine.py`.
- API engines resend the whole history each turn, so `compaction.py` condenses long histories
  for them.
- `limit_reader.py` (joined to its callers by `limit_glue.py`) reads limits out of provider errors
  and tells a spent plan from an answer that quotes one; `resume_book.py` (joined to the
  chat by `resume_glue.py`) asks a question again once a subscription quota opens.

For users: [docs/en/10-models-and-engines.md](docs/en/10-models-and-engines.md).

## MCP Hub and permissions

Every tool call goes through one gateway, `server/mcp_hub.py`. A CLI engine sees it as a single
MCP server called `naota` (`POST /hub/mcp`, which answers only callers on this machine that
present `STATE_DIR/.hub_token`). An API engine calls `discover_all()` inside the process. The
rules are the same on both paths:

- **Connectors and connections are different things.** `system/mcp-catalog.json`, read by
  `mcp_catalog.py`, stores connector *templates*: the URL or command, the auth method, and which
  tools read and which write. `mcp_store.py` stores *connections*, meaning accounts the user has
  really connected, with their secrets encrypted.
- **Three permission levels, checked in code.** A connection carries a `perm` (`readonly`,
  `safe` or `full`) and a run carries a `mode` (`suggest` forces readonly, `auto` stops at safe,
  `full` follows perm). `mcp_catalog.allowed()` in the hub applies whichever is stricter, no
  matter what the prompt asks.
- **Transports.** `mcp_client.py` holds a pool of long-lived sessions over HTTP/SSE, over stdio
  (local servers like `naota-zalo`) and over "internal" Python bridges (`botcake_bridge.py`,
  `substack_mcp.py`). `oauth_mcp.py` implements MCP OAuth 2.1, so no engine ever needs a login
  in a terminal.
- **Shaping results.** Before a model reads a connection result, `result_shaping.py` picks
  its form (see the module map). `naota_query` reads the full stored copy back, or computes over it.
- **Plugins.** `plugins_host.py` loads Python plugin folders (`plugin.yaml` plus `plugin.py`)
  from these places, in this order: `system/plugins/` (bundled), installed packs,
  `STATE_DIR/plugins/` (user plugins for every brain) and `<brain>/plugins/`. A user plugin
  loads by default if its manifest is enabled, and `NAOTA_ENABLE_USER_PLUGINS=false` switches
  them all off. Naota's own tools (`naota_task`, `naota_schedule`, `naota_ui`, ...) are
  themselves bundled plugins.
- **Packs.** `packs.py` loads extension packs from `STATE_DIR/packs/`, which lets connectors and
  plugins ship between releases. Install, download, the store index, and the agents and skills
  a pack writes into a brain are handled by `pack_install.py`, `packs_fetch.py` (HTTPS only, with
  an SSRF guard), `packs_store.py` and `pack_content.py` (wired in by `pack_content_glue.py`).

## Background work

Everything here starts from FastAPI `startup` hooks in `main.py`. A scheduler loop
(`_scheduler_loop`) wakes every 30 seconds to drive loops, self-learning, reminders, budgets,
GitHub sync, the operations index and media cleanup. Kanban runs its own dispatcher.

- **Kanban tasks**: `tasks.py`, `task_store.py`. Stored in `STATE_DIR/kanban.sqlite3`, with a
  JSON snapshot in `<brain>/Naota/kanban.json`. The dispatcher claims each task atomically and
  runs it as an asyncio task.
- **Loops**: `self_improve.py`. Defined in `<brain>/Naota/loops/<slug>.md`, state kept in
  `Naota/loop-state.json`. A loop means "every X minutes, find one unit of work"; loops run one
  at a time.
- **Reminders and cron jobs**: `reminders.py`, `cron_util.py`. Stored in
  `<brain>/Naota/reminders.json`. The 5-field cron parser has no dependencies.
- **Webhooks**: `webhook_app.py` adds the addresses, `webhook_hub.py` owns the store, the vault and
  the runner. `POST /hooks/<id>` puts an event in `STATE_DIR/webhook_events.sqlite3` before it
  answers 202; `webhook_runner.py` then judges it by the owner's rules and runs the job or the
  actions. Only token hashes are kept, other secrets sit in an encrypted vault.
- **Incidents**: `incident_desk.py`, stored in `STATE_DIR/incidents.json`. A failed background
  run is sent to Naota Core, which retries it once or tells the owner what needs fixing.
- **Health scan**: `health_scan.py` and `tools/sentinel.py`, read only. Collects failures from all
  stores and groups them by cause; it also works with the server stopped.
- **Workflows**: `execute_workflow()` in `main.py`, `workflow_runtime.py`, `workflow_runs.py`.
  Defined in `<brain>/workflows/<slug>.md`, run history in SQLite. A workflow is a chain of
  agent steps with checkpoints.
- **Self-learning**: `learn.py`, `git_brain.py`, writing to `<brain>/memory/`. The learning
  fork cannot write; only trusted Python code writes, and only when the brain is a git checkout.
- **Results inbox**: `inbox.py`, `webpush.py`, stored in `STATE_DIR/inbox.json`. Every
  background result ends up here, and a browser push goes out as well.
- **Honesty guards**: `background_promise.py`, `tien_trinh_nen.py`, `luot_dang_chay.py`. They
  catch "I will report back" promises that have no job behind them, and take over background
  shell processes an engine left running.

For users: [21 - Kanban](docs/en/21-kanban-work.md),
the page on recurring work, [08 - Recurring jobs](docs/en/08-recurring-jobs.md),
and the one on learning, [22 - Self-learning](docs/en/22-self-learning.md).

## Modules in `server/`

There are roughly 160 modules. Each file opens with a docstring saying why it exists, so read
that first. Below, one line per module, grouped by topic.

**Security and the platform layer**
- `main.py`: the FastAPI app, its middleware, and the wiring that registers every route module
  in order (next section).
- `config.py`: `STATE_DIR`, reading and writing `settings.json` with secret fields encrypted,
  admin auth.
- `secrets_store.py`: Fernet encryption at rest (prefix `enc:`), with the key in
  `STATE_DIR/.secret_key`.
- `web_security.py`: protects the local API against CSRF and DNS rebinding.
- `bot_shield.py`: the outermost middleware. It adds `noindex` to every answer, serves
  `/robots.txt` and returns 403 to crawlers, AI agents and scanners that name themselves, so a
  leaked admin link is neither indexed nor read.
- `account_wiring.py`: the owner's account safety as one set of parts, built on first use:
  `login_sessions.py` (signed-in browsers), `api_keys.py` (API tokens), `two_factor.py` with the
  math in `totp.py`, and `security_log.py` (events, alerts, known networks). They share
  `client_address.py` (the real caller behind proxies), `state_files.py` (whole-file writes) and
  `account_texts.py` (every sentence); `routes/account_security.py` serves them. None imports config.
- `release_notes.py`: CHANGELOG.md of this install joined with GitHub's copy. It only reads.
- `routes/`: groups of routes moved out of `main.py` (`channels`, `coding`, `conversations`,
  `domain`, `graph`, `packs`, `tools`). Each exposes `register(app, deps)` and never imports
  `main`.
  The December 2026 split moved twelve more blocks out, each registered at the spot of its old
  block so the route order holds:
  - `model_signin`: provider sign-ins (OpenAI, Claude, Grok, Antigravity), CLI update buttons,
    extra plan accounts, MCP servers, connector catalog, hub endpoint, the first nine startup hooks.
  - `connect`, `settings_page`: `/connect/*` with OAuth and plugin pass-through; GET/POST `/settings`.
  - `backup`, `provider_models`, `memory_page`: GitHub brain backup, live model lists of the
    providers, memory/profile/`/reflect`.
  - `brains`: staging, vault layout, `/brains*`, saved interface order.
  - `studio`: Partners page, Naota Core card, an assistant's documents, `/skills*`, recall.
  - `notes_share`: note repair, file sharing (`/share/*`, `/s/{token}`), dataview tasks,
    `/workflows*`, tags, capability packs, export/import.
  - `usage`: the Usage page, budget and weekly report (wired by `usage_glue.py`).
  - `autostart`, `changelog`: start with Windows; changelog, notices, logo, avatars, pet icon.
  - `terminal_socket`, `chat_sessions`, `projects`: `/ws/terminal`, `/sessions*`, `/projects*`.
  - `runtime_page`: Muse, the Anthropic-compatible gateway, local Ollama, `/runtime/*`.
  - `owner_chat_channels`, `bot_webhooks`: owner Zalo Bot, Slack/WhatsApp control; public bot
    webhooks (WhatsApp, Messenger, Facebook login, Threads, Zalo OA, WeChat) and `/chatbots*`.
  - `compliance`: customer data rights and advertising limits (Vietnamese law).
- `workflow_runner.py`: the workflow plumbing split out of `main.py` (steps, model routing,
  checkpoints); the runners themselves stay in `main.py`, which tests patch.
- `team_api.py`: where the team side is put together, once: stores, units, the room, `/teams/*`. Around it:
  - `team_room.py` joins the chat and jobs of a team: `team_chat`, `team_replies` (who answers the owner), `team_turn`
    with `team_engine`, `team_context`, `team_prompts`, `team_directives` (one member turn), `team_jobs`, `team_job_run`,
    `team_job_control`, `team_job_views`, `team_plan`, `team_loop` (jobs, steps, the beat), `team_words` (sentences).
    Everything outside is handed in as `team_kit.Ports`; the room starts nothing on import.
  - `team_service.py`, `team_store.py`, `team_views.py`, `team_caps.py`: teams, members, limits, what the page reads.
    `acceptance_*.py`: criteria, checks, decisions, quality settings. `team_dispatch`, `team_tool`, `team_report`: jobs
    given from another chat and the `naota_team` tool. `agent_profiles.py` writes assistant files.
  - `team_runner.py`, `team_records.py`: the parts around the room: the judge, approval cards, a leader's full
    authority, reactions and remarks.
  - `team_links.py`, `team_desk_links.py`, `team_engines.py`: the ports over this server's stores, hooks and engines.
- `team_host.py`: host code split out of `main.py` (plan-account rotation for workflow steps, gated steps, agent files,
  the per-assistant judge, learned mirror, team documents). It reads `main.py` names at call time, so a test patching
  `main.<name>` still works.
  The second split (wave 2, December 2026) moved the rest of the logic out of `main.py`. Each new
  module is written fresh and registered, or handed `main.py`'s names, at the spot of its old block:
  - `app_guards`, `memory_layout`, `prompt_assembly`: CSRF and sign-in gates, the static mount,
    memory folders, `build_system_prompt()` and its blocks.
  - `routes/owner_auth`, `provider_cards`, `resonance_glue`: `/`, `/stop`, sign-in, password and
    login off; `PROVIDER_DEFS` and the Models cards; Resonance and core loop glue.
  - `chat_routing`, `engine_streams`, `write_path`, `reasoning_levels`, `routes/provider_settings`:
    choosing the engine and model of a turn, the per-engine streams, the confirmed write path,
    thinking levels, provider settings.
  - `brain_paths`, `routes/file_manager`: brain folders, export/import, Studio files, File Manager.
  - `improvement_loops`, `scheduler_glue`: self-improving loops, learn, the schedulers' glue.
  - `schedule_overview` with `schedule_overview_glue`: the Tasks page list of every brain's loops and
    reminders, the per-machine schedule switch, and the brains background sweeps visit.
  - `chat_background`, `brain_index_wiring`, `routes/media_plugins`, `routes/app_update`: background
    work of a chat, the capabilities index (`brain_index.py` writes and watches it), plugins and image generation, version and app update
    (still only on the owner's Update button).
  - `routes/voice`: TTS, STT, chat suggestions and the `/ws/voice-live` call.
  - `chat_turn`, `routes/web_chat`, `chat_socket`, `model_gates`: storing a turn, the `/ws` turn and
    its receive loop, Naota Gate.
  - `routes/home_ollama`, `telegram_core`, `bot_turn_parts`, `bot_tool_turns`, `telegram_menus`,
    `github_app`: local Ollama, the Telegram core, shared bot-turn pieces, bot turns with tools,
    Telegram menus, GitHub in chat.
  - `routes/cli_channel`, `web_chat_commands`, `routes/team_share`, `pulse_glue`, `learned_tab`,
    `improvement_wiring`, `routes/office_page`: the CLI channel, web chat slash commands, team
    sharing, the agents' pulse, the Learned tab, improvement routes, the Office page.
  Modules that need many `main.py` names (`chat_turn`, `team_host`, `telegram_menus`...) get its
  globals and look each name up when they run, so a test that patches `main.<name>` reaches them.
- Text tests that used to read `main.py` read the whole "main family" through
  `main_family_source()` (`tests/python/_paths.py`, `tests/js/_main_source.js`): `main.py` plus
  every split module in `MAIN_PARTS`. A new split adds its file there.
- `chat_sorter.py`, `chat_sorter_text.py`: which project a chat belongs to. The first files, moves
  and suggests, with the log and the "already told" book; the second only weighs words.
  `chat_sorting.py` connects the one sorter to the session store and the settings.
- `share_store.py`, `share_render.py`: public share links (`/s/<token>/`), rendered on the
  server.
- `updater.py`, `update_state.py`, `deploy_info.py`, `claude_update.py`: Naota updating itself, with
  rollback, working out how Naota was deployed, keeping the `claude` binary up to date.
- `sdk_update.py`: on the same daily tick, moves the `claude-agent-sdk` package to newer
  releases in its series (after a cool-down, checked in a fresh process, rolled back if the
  check fails).
- `secret_guard.py`, `claude_secret_hook.py`, `claude_write_scope_hook.py`: keep every engine
  away from Naota's secret files at all levels, and keep Claude Code's own Write/Edit inside the
  brain when a run has less than Full access.
- `purge.py`, `core_off.py`: remove a connection cleanly; let default capabilities be removed.
- `fastyaml.py`, `winproc.py`, `bench_hotpath.py`: the C YAML loader, Windows subprocesses
  without a console window, benchmarks for hot paths.
- `sqlite_tune.py`: the durability setting all SQLite stores share (WAL with
  `synchronous=NORMAL`).

**Engines**
- `claude_sdk_engine.py`: the single Claude engine (official Agent SDK). It also defines the
  event contract.
- `claude_cli.py`: the engine factory, `CodexCLI`, helpers for Claude auth, and the
  cancel-by-tag registry.
- `grok_cli.py`, `antigravity_cli.py`: the Grok Build and Antigravity CLI engines.
- `engine.py`: every API provider, with tools and without.
- `aux_engine.py`: the engine background work runs on.
- `claude_auth.py` together with `claude_models.py`, `claude_token_gate.py` and `codex_models.py`,
  `openai_oauth.py`, `ollama_catalog.py`, `ollama_local.py`: auth, live model lists, and
  serialising token refreshes.
- `compaction.py` together with `limit_reader.py`, `limit_glue.py`, `resume_book.py`,
  `model_limits.py` and `quota_scheduler.py`: compressing long histories, learning rate limits, a
  shared TPM ledger.
- `image_draw.py` with `chatgpt_gateway.py`, `image_reference.py`, `image_tool.py`, `png_mark.py` and
  `vault_paths.py` (wired in `image_host.py`), `anh_codex.py`: generating images on the ChatGPT plan,
  and moving Codex images into the brain. `image_vision.py` has ChatGPT look at images in the brain and describe
  them, acting as the eyes of engines that cannot see images.

**Tools and MCP**
- `mcp_hub.py` together with `mcp_client.py`, `mcp_store.py`, `mcp_catalog.py` and `catalog_i18n.py`,
  `oauth_mcp.py`, `credential_exchange.py` (wired in `connect_exchange.py`), `connect_health.py`: see
  the hub section above.
- `plugins_host.py`, `optional_tools.py`: plugins, plus optional heavy tools (such as a browser
  for UI tests).
- `botcake_tools.py` (behind `botcake_bridge.py`), `substack_mcp.py`, `youtube_read.py`,
  `zalo_cli.py`: bridges that ship with Naota.
- `run_command.py`: `naota_run_command`, a single fenced shell command for engines that have no
  shell.
- `tool_label.py`: short, human-readable names for tool calls in the progress panel.
- `result_shaping.py` with `result_reader.py` (understanding a result), `result_store.py` (the full
  copy, encrypted, kept 24 h, one brain each) and `result_stats.py` (the size log): what a MODEL
  gets of a connection result. Errors and short results stay as they are, JSON that fits loses only
  its indentation, anything larger becomes a compact form or a part with a reference. The hub
  applies it as the outermost layer of a route (`mcp_hub._shaped_call`); software reads the
  original. `tool_results.py` gives these parts the app's settings, key and catalog.
- `naota_query_tool.py`, `dataset_pages.py`, `dataset_sql.py`: the `naota_query` tool. It reads on in
  a stored result, turns the pages of a READ-ONLY connection tool into one dataset, and answers one
  SELECT over the records from an SQLite database in memory.
- `tool_result_view.py`: the older, explicit `result_view` of `naota_run_tool`.
- `scout.py`: the `naota_scout` tool, a read-only run on the background model that returns only
  what it found (`main._scout_run` runs it).
- `code_mode.py`: the `naota_code` tool. A short Python script written by the model runs in an
  isolated child process. All it can reach is `call(tool, args)` on read-only connection tools
  that were declared, through the guarded routes, and only its printed output comes back.

**Work that runs in the background**: `tasks.py`, `task_store.py`, `self_improve.py`, `reminders.py`,
plus `cron_util.py`, `inbox.py`, `webpush.py`, `background_promise.py` and `tien_trinh_nen.py`,
`luot_dang_chay.py`, `workflow_runs.py`, `workflow_chat.py` with `workflow_chat_glue.py` (the chat box
of a workflow: run the message or answer it, then report the run), `chat_runtime.py`, `job_recipes.py` (once two runs of a recurring
reminder on different days agree, it replays its own chain of reads before the model starts).

**Learning, memory and the brain**
- `learn.py`, `git_brain.py`: self-learning, and the git safety net under it.
- `sessions.py`, `session_brain.py`, `conversation_state.py`, `memory_index.py`: the history of chats
  (SQLite with FTS5), which session belongs to which brain, projections that can be rebuilt.
- `system_sync.py`: copies the system skills in `.claude/skills/` into every brain with a hash
  manifest, and never overwrites a file the user changed.
- `skill_router.py`, `skill_usage.py`, `lazy_skill_runtime.py`: finding skills (the one source
  of truth for `main.py` and the hub), usage telemetry, loading skills on demand.
- `meta_tools.py`, `brain_seed_i18n.py`: the starter files of a new brain.
- `graph_api.py` (with `note_scan.py`, `note_live.py`, `note_names.py`), `md_repair.py`, `media_gc.py`: the wikilink graph, repairing broken notes,
  and the cleanup of `attachments/` and `inbox/`.
- `agent_assets.py`, `agent_avatar.py`, `share_bundle.py`: documents and avatars per agent, and
  exporting and importing agents, skills and workflows as a zip.
- `coding_store.py`, `coding_ctx.py`, `terminal.py`: the Code group (folders tied to a session,
  context for engines that lack file tools, a real PTY terminal for the owner).
- `coding_files.py`, `coding_terminal.py`, `coding_checkpoint.py`, `run_command.py`: the coding
  toolkit API brains receive through the hub: paged reads, fuzzy edits by section, file search,
  a real bash terminal with background processes at Full access, and automatic restore points
  in a shadow git store with selective Undo. `secret_redact.py` hides secrets in logs and
  terminal output.
- `web_tools.py`: `naota_web_search` (keyless DuckDuckGo, Tavily, Brave, SearXNG, with
  failover) and `naota_web_fetch` (HTML to markdown, PDF, a paging cache, and a private-network
  guard it shares with `web_address.approve`), for API brains in the owner's chats.

**Adaptive Context Runtime** (rolled out in phases; mostly shadow or canary paths behind
settings): `context_runtime.py` (trace substrate, `runtime.db`), `adaptive_context_runtime.py`,
`capability_registry.py` plus `capability_index.py` and `capability_resolver.py`,
`capability_executor.py` plus `context_compiler.py`, `evidence_store.py` and `fast_path_runtime.py`,
`readonly_path_runtime.py` plus `readonly_orchestrator.py` and `write_path_runtime.py`,
`workflow_graph.py`, `workflow_runtime.py`, `agent_runtime.py` and `model_router.py`. The spec is
adaptive-context-runtime-spec.

**Chatbots and channels**
- `telegram_bot.py`, `zalo_bot.py`: the owner's channels on Telegram and on the official Zalo
  Bot.
- `channel_context.py`: tells the model which channel the answer is going to.
- `bot_gateway.py`: the turn queue, `/stop` and the precheck that every messaging channel
  shares.
- `channels/` (`telegram.py`, `zalo_bot.py`, `zalo_personal.py`): the channel registry, the
  only spot in the core that knows what a channel is.
- `channel_accounts.py`: channel accounts based on tokens, kept apart from bot assignments.
- `chatbot_store.py`, `chatbot_grounding.py`, `chatbot_cuoc_chat.py`, `chatbot_tu_dong.py`,
  `chatbot_reply_policy.py`, `chatbot_reply_policy_store.py`: dedicated bots that talk to
  customers. Each has its own brain, grounding and logs, plus a judge that decides in group
  chats whether to speak or stay quiet.
- `bot_turn.py`: one turn of such a bot, from the customer's message to what the customer gets,
  with `bot_prompt.py` (every word said to the AI), `bot_reply.py` and `bot_marks.py` (what the
  AI wrote), `bot_memory.py` (the inbox is the memory), `bot_money.py` (prices nobody gave).
  `bot_gate.py` and `bot_waiting.py`: who may talk to a bot, and its commands. `bot_runner.py`:
  starting, stopping, status. `bot_bells.py`, `bot_ledger.py`, `bot_staff.py`: the owner's bell,
  the turn log, staff messages. `bot_words.py`: every sentence people read.
- `bot_glue.py`: joins those parts to the stores and channels and holds main.py's callbacks.
  `chatbot_runtime.py`: pictures and voice for a turn, the judge's feed, documents, inbox
  replies, staff answers and "Try bot".
- `conversations.py`: the store of customer conversations (account, customer, conversation,
  message).
- `zalo_personal_channel.py`, `zalo_login.py`: pulling a personal Zalo account into the inbox,
  and signing in by QR.
- `lenh_he_thong.py`: the `/` slash commands that web chat and Telegram share.

**Locale and language**: `lang_registry.py` with `lang.py`, `localefmt.py` and `lexicon/`,
`brain_seed_i18n.py`, `catalog_i18n.py` (details further down).

**Voice**: `voice_brain.py` (a quick voice brain that passes heavy work to the main brain),
`call_route.py` (picks how a call is carried), `voice_live.py` (live speech providers),
`codex_realtime.py` (ChatGPT Live, carried by `codex app-server`), then `voice_ear.py` and `stt.py`
(Whisper on Groq), `speech_words.py` with `speech_sounds.py` (puts misheard
names right), `speech_rewrite.py` with `speech_checks.py` (a model tidies a finished dictation), both wired in
`speech_host.py`, `phien_am.py` (spells English words
the Vietnamese way for TTS), `voice_turn_protocol.py`, `voice_privacy.py`, and `ui_bridge.py`
with `ui_targets.py` (so a tool can drive the dashboard). Spec: voice-call-spec.

**Cost and usage**: `usage_store.py` (the door to `usage_ledger.py`) and the `usage_*` modules put together by `usage_service.py`.

## Finding your way in `server/main.py`

`main.py` is now about 5,400 lines and holds almost no logic of its own: it builds the app, adds
the middleware in order, and registers each route module at the spot its block used to sit, so the
route table and the startup order stay as they were. Section titles are one line,
`# ---- <title> ----`; search for `# ----` to hop between them. From top to bottom:

- **Imports**, grouped by topic, then the shared runtimes and `app = FastAPI(...)`.
- **Middleware** (gzip, CORS for local development, the CSRF and sign-in gates, static caching, the
  bot shield), the `/static` mount, and the prompt kernel and memory folders.
- **What the qualified trial vouches for**: the functions `improvement_trial_dashboard.py` checks are
  compiled from `main.py` itself, so they stay defined here.
- **Sign-in and account** (`routes/owner_auth.py`), **Models cards**, **Resonance glue**,
  **Settings**, **live model lists**, **Memories**, **Agent recall**, **Usage**, **Workflow runner**.
- **Self-improving loops**, **self-learning** and **the schedulers** (Kanban, reminders, the Mine
  tab, scouts, webhooks, startup hooks), including `_update_git_checkout`.
- **Changelog**, **Voice**, **chat turns** and the **`/ws` socket**, Naota Gate, terminal, chats,
  projects.
- **Muse**, **Telegram** (`_tg_answer`), **bot turns**, **Zalo Bot**, **the CLI channel**.
- **Routes added at the end of the table** with the boot and shutdown hooks, **teams**, the
  agents' pulse, improvement routes, and the `/batch` route, which ends the file.

The feature modules (`learn.py`, `tasks.py`, `reminders.py`, `self_improve.py`) and `routes/*`
each expose `register(app, deps)`. `main.py` gives them what they need in a `deps` object, so
none of them imports `main`. The order in which routes are registered matters, because
Starlette matches them in order; the whole table is locked by `tests/python/route_table.json`,
which `test_route_table.py` checks.

## Inside the dashboard (`dashboard/`)

There is no build step and no bundler. FastAPI `StaticFiles` serves plain scripts at `/static`.

- `index.html` is the shell. It loads `freshness.js` and `i18n/index.js` first, then around 60
  scripts in a set order, and Alpine.js (`vendor/alpinejs-3.14.1.min.js`) last, with `defer`.
- `app.js` is the chat "cockpit": the WebSocket, streaming, sessions side by side, attachments.
- `console.js` is the console layer wrapped around it: the navigation rail (`RAIL_ITEMS`,
  `RAIL_GROUPS`) and the page router (`renderPage()`). A new page needs one entry in
  just an entry in `RAIL_ITEMS` plus a case in `renderPage()`.
- Alpine plays a small role: a single global store, `Alpine.store("nav")`, made on
  `alpine:init` in `console.js`, tracks the current page (`go()`, `active`, `settingsTab`). The
  pages themselves render with ordinary DOM code.
- Page modules include `studio.js`, `workspace.js`, `chatbots.js`, `inbox-*.js` and `channel_*.js`
  (the customer inbox; `inbox-wiring.js` and `inbox-side-wiring.js` hand it the rest of the app),
  `settings-page.js`, `security-tab.js`, `api-keys.js`, `update-page.js` (these four share
  `page-kit.js`), `packs.js`, `coding.js`, `code-term.js`, `usage_page.js`, `sessions-ui.js`, `brains-ui.js` and
  `graph.js`. Chat helpers are named `chat-*.js`; voice lives in `voice*.js` and `call-bar.js`.
- Third-party libraries are vendored in `dashboard/vendor/` (Alpine, force-graph, Lucide icons,
  xterm). Icons are generated: put the name in `icons.manifest.json`, then run
  `python tools/gen_icons.py`.

**Cache busting.** `index.html` has hand-written `?v=N` query strings, which the server ignores.
`GET /` rewrites each `/static/....js|css?v=...` to `?v=<crc32 of that file>` (or the app
version if that fails), and a middleware marks `?v=` assets immutable for a year. That way only
files that really changed get a new URL. `freshness.js`, loaded with no `?v=`, polls
`/app-version` and warns when the browser is running old code.

## Where data lives on disk

Data sits in three separate places, and confusing them is a common mistake:

- **The code tree**: the repo itself, with `server/`, `dashboard/`, `system/`, `.claude/skills/`
  and `CLAUDE.md`. It belongs to the repo, and inside Docker the app cannot write to it.
- **`NAOTA_STATE_DIR`**: `server/` on a local install, `/data/state` in Docker. Runtime state,
  ignored by git, owned by Naota.
- **`BRAINS_DIR`**: `<repo>/brains`, or `/brains` in Docker. One folder per brain. It belongs to
  the user, who may push it to a private GitHub repo.

**What `NAOTA_STATE_DIR` holds** includes `settings.json` (secret fields kept as `enc:`),
`.secret_key`, the login sessions in `.sessions.json`, `.hub_token`, `conversations.db` (the chat
log), `kanban.sqlite3`, `customer_conversations.sqlite3` and `mcp_servers.json`,
`mcp_audit.jsonl`, `tool_results.sqlite3` (complete tool results, encrypted and short-lived),
`tool_result_sizes.jsonl` (how big results were and how much of them a model read),
`.oauth_mcp.json`, `chatbots.json`, `channel_accounts.json`, `inbox.json`, `usage*.json*`,
`runtime.db`, `plugins/`, `plugins.json`, `packs/`, `branding/` and `naota.log`. Whatever Naota
writes while running belongs here, never in the code tree.

**Inside a brain** (by default `BRAINS_DIR/Brain Default`, created by `_ensure_brain_scaffold()`
from `STANDARD_STRUCTURE`):

- `CLAUDE.md`, `AGENTS.md`: the vault schema, seeded once by `meta_tools.py`. This is NOT the
  repo's `CLAUDE.md`.
- `memory/MEMORY.md`: the memory index, loaded into every prompt. `memory/facts/` holds one file
  per memory, and `memory/conversations/` holds the raw daily chat logs that learning reads.
- `sources/`: raw notes, the source of truth (`06 - Sources` is accepted too).
- `wiki/`: distilled knowledge with `[[wikilinks]]` (`07 - Wiki` is accepted too).
- `agents/<slug>.md`: agents, in a flat folder. `Naota/agents` is only an old place still read
  as a fallback.
- `workflows/<slug>.md`: workflows, also flat.
- `skills/<slug>/SKILL.md`: skills, mirrored into `.claude/skills` for Claude Code.
- `attachments/`, `inbox/`: the media cache, cleaned by `media_gc.py`.
- `00 - Dashboard/` to `04 - Future Log/`: bullet-journal notes with dataview blocks.
- `Naota/`: the operations layer, with `README.md`, `index.md` (built automatically), `loops/`,
  `loop-state.json`, `reminders.json`, `kanban.json` and `skill-usage.json`.
- `.naota/system-manifest.json`: hashes of the system files installed by `system_sync.py`.

**The `CLAUDE.md` at the repo root** is the system prompt kernel that every engine gets, from any
vendor. `PROMPT_KERNEL_MAX_CHARS` in `main.py` caps its size, and `KERNEL_MAX_CHARS` in
`tests/python/test_prompt_budget.py` mirrors that cap, which is frozen on purpose. That is why
the developer conventions are kept in `docs/quy-uoc-dev.md` and not in `CLAUDE.md`.

## Languages and i18n

"Multilingual" covers four different things, and the code keeps each one separate:

1. **The language of the reply** is the model's choice. The prompt asks it to reply in the
   language the user just used, unless a language has been pinned. `lang.py` builds the
   `# === NGÔN NGỮ ===` block (`resolve()`, `khoi_ngon_ngu()`); its `detect()` is used only by
   safety gates and voice.
2. **Text on screen** comes in two languages, Vietnamese and English.
   - Dashboard: `dashboard/i18n/vi.json` and `en.json` share the same ASCII, hierarchical keys
     (such as `nav.group.bo_nao`). `dashboard/i18n/index.js` loads them and code calls
     `t("key")`. Lookup falls back from the chosen language to `en`, then `vi`, then the key
     itself. Each device keeps its own choice (`localStorage` key `naota.ui_lang`), which is also
     copied into the `naota_lang` cookie.
   - Server: `localefmt.chu("Vietnamese", "English")` picks the string for the device that made
     the request (a middleware puts `naota_lang` into a context variable). Outside a request it
     falls back to the machine's `ui_lang` setting.
   - Connector catalog: `system/mcp-catalog.json` is the Vietnamese source, and each
     `system/mcp-catalog.<code>.json` overlays the display text by connector id
     (`catalog_i18n.py`).
   - Starter files of a new brain: `HAT_GIONG` in `server/brain_seed_i18n.py`.
3. **Logic gates** (fast paths, detectors for "said it was done but did not do it", ...) use word
   lists per language in `server/lexicon/` (`vi.py`, `en.py`). A language with no lexicon makes
   Naota cost more but never less safe; a lexicon left half done is dangerous.
4. **Locale** (time zone, currency, number format) does not depend on the language and lives in
   `localefmt.py`. `lang_registry.py` is the one registry that knows all about a language
   (`LANGS`, `chuan_hoa()`, `chon_ban_dich()`); no other code may branch on `lang == "..."`.

**Prompts remain in Vietnamese.** Leave these untranslated: `CLAUDE.md`, the section markers in
prompts (`# === SKILL KHẢ DỤNG`, ...), tool descriptions sent to models, regexes that match user
input, logs, and anything written into a user's brain. `context_runtime` measures the markers,
and separate prompts per language would drift apart.

How to add a language: them-mot-ngon-ngu (in Vietnamese). The full design: da-ngon-ngu-spec.

## Running Naota on your machine

You need Python 3.10 or newer (CI and Docker use 3.12), Node.js for the JS tests and for stdio
MCP servers, and at least one brain: a signed-in `claude` CLI, or an API key pasted on the
Models page.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cd server
python main.py    # then open http://127.0.0.1:7777
```

Set `NAOTA_HOST` and `NAOTA_PORT` to change where it listens. `install.sh`, `setup.bat` and the
Docker files do the same job more carefully; see [QUICKSTART.en.md](QUICKSTART.en.md),
[DEPLOY.en.md](DEPLOY.en.md) and the full list of variables in
[docs/en/16-env-configuration.md](docs/en/16-env-configuration.md). Login (`_auth_guard` in
`main.py`) turns on as soon as an admin password exists. On a public bind with no password
yet, the server makes you create the account before anything else.

## Tests and CI

Run the tests with `tests/run.py`:
- `python tests/run.py`: everything (Python and JS). It finds `.venv` on its own.
- `python tests/run.py --py`: Python only.
- `python tests/run.py --js`: JS only (needs node).
- `python tests/run.py zalo -v`: only files whose name contains "zalo", printing the output of
  failures.

Points to know:
- `tests/python/test_*.py` and `tests/js/test_*.js|mjs` are **plain scripts**. Each runs its
  checks when imported and exits non-zero on a failure. Most of them call `sys.exit()` at module
  level, so never aim pytest at the whole folder. A few (the Adaptive Runtime group) are written
  for pytest and say so; CI installs pytest for those.
- `tests/python/_paths.py` adds `server/` to `sys.path`, so a test can run from any folder.
- CI lives in [.github/workflows/ci.yml](.github/workflows/ci.yml). It byte-compiles `server/`
  and `system/plugins/`, actually runs `import main` (to catch import cycles), runs every JS and
  Python test file, and builds the Docker image to report how big it is.
  [.github/workflows/docker-publish.yml](.github/workflows/docker-publish.yml) pushes the image
  to GHCR on each push to `main`.

## Rules every contributor must follow

- **Never use an em dash (U+2014) or an en dash**, anywhere: code, comments, docs, prompts.
  Text-to-speech trips over them. Several tests look for them in particular files
  (`test_docs_bilingual.py` checks the bilingual docs). Write a hyphen.
- **On-screen text is never raw Vietnamese or raw English.** In the dashboard, add the key to
  both JSON dictionaries; `tests/js/test_i18n.mjs` fails when runnable JS holds a Vietnamese
  literal that is not on its `NGOAI_LE_DU_LIEU` exception list. On the server, use
  `localefmt.chu(vi, en)`.
- **Comments say why**, not what. Many files begin with the story of why they exist; keep
  writing that way.
- **Each merged PR raises [VERSION](VERSION) and adds an entry to [CHANGELOG.md](CHANGELOG.md).**
  People read the changelog on a phone: 3 or 4 bullets on what the user will notice, with no
  function names.
- **`main.py` is where everything is assembled.** New feature code goes into its own module
  with `register(app, deps)`; no other module may `import main`.
- **Do not add heavy dependencies without a good reason.** Several modules (cron, TOTP, Web
  Push) were written by hand exactly so that `pip install` keeps working everywhere.
- The maintainer's complete dev conventions (branching, reserving a version number before
  writing code, merging) are in [docs/quy-uoc-dev.md](docs/quy-uoc-dev.md), in Vietnamese.
  Outside contributors follow [CONTRIBUTING.en.md](CONTRIBUTING.en.md): fork, create a branch,
  run the tests, and open a PR against `main`.

## Good places to start

Easy first areas, from the smallest to the largest:

1. **Translations.** Correct or add strings in `dashboard/i18n/en.json`, translate connector
   text in `system/mcp-catalog.en.json`, or translate one page of `docs/en/`. A new language
   begins with `dashboard/i18n/<code>.json` (a partial file is fine); see the Translations
   section of [CONTRIBUTING.en.md](CONTRIBUTING.en.md).
2. **A connector.** Put a new entry in `system/mcp-catalog.json` (its transport, its auth fields, which of its
   tools read or write) and its overlay in `system/mcp-catalog.en.json`;
   `test_catalog_ban_dich.py` makes sure the two stay in step. A connector can also ship as a
   pack, without a release: pack-store-index.
3. **A plugin.** Copy a small bundled plugin such as `system/plugins/datetime-vn/`: a
   `plugin.yaml` with `name_en`/`description_en` and `min_mode`, and a `plugin.py` with
   `register(ctx)`. User guide: [docs/en/20-plugins.md](docs/en/20-plugins.md).
4. **A skill.** System skills sit in `.claude/skills/<slug>/SKILL.md` and `system_sync.py`
   copies them into every brain. Keep `description` below 1,024 characters (the Agent Skills
   standard; `skill_hints` ranks skills on their whole text). User guide:
   [docs/en/06-skills.md](docs/en/06-skills.md).

## More to read

- English user documentation: [docs/en/README.md](docs/en/README.md).
- Developer notes and specs, in Vietnamese: README. The older architecture note 01-kien-truc
  still helps with the "why", but some facts in it are out of date: it was written before Grok,
  Antigravity, Groq and Ollama, its `main.py` line numbers no longer match, and the pages 02 to
  06 it points to were never written.
- The background to two big decisions: moving Claude to the Agent SDK, and why the MCP Hub
  exists.
- Extension packs: tang-goi-mo-rong-spec.
- Words you need to read the code: GLOSSARY.
