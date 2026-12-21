"""
NAOTA server: the FastAPI app behind the dashboard, the chat channels and the background work.

Reasoning and tool calls never go to a vendor API from here directly: a turn runs through the engine the owner picked
(the `claude` CLI, Codex, Grok, Antigravity, or an API engine), so MCPs, skills and sign-in come with that engine.
"""
# Must come before any startup work: a second copy started on a port another Naota already serves stops here
# (2026-11-19, port_guard.py). Importing main from tests leaves it a no-op.
import port_guard
port_guard.claim_port()
import brain_seed_i18n   # seed files of a new brain in the owner's language
import brain_label   # display name of a brain, independent of its folder
import brain_export   # a whole brain exported to / imported from one .zip
import vault_tree_prefs   # pinned folders and folders open by default in the Vault tree (2026-11-11)
import default_brain   # which brain is the default: a choice since 2026-11-09, `Brain Default` until one is made
import kept            # values the event loop reads from memory instead of waiting for the disk (2026-11-13)
import localefmt   # configured time zone and per-device language for messages
import os
import json
import math
import asyncio
import contextlib
import contextvars
import dataclasses
import glob
import hashlib
import inspect  # noqa: F401  (a test reads main.inspect)
# `sys` is imported once here on purpose. Error branches across this file write to sys.stderr, and a missing local
# import there only blows up when something else has already failed, turning a log line into a NameError that
# kills the whole flow.
import sys
import uuid
from pathlib import Path
import re
import urllib.parse
import secrets
import filecmp
import shutil
import time
import yaml
import fastyaml
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, UploadFile, File, Form, Request, Body
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, FileResponse, Response
# edge_tts is NOT imported here: _tts_edge and /tts/voices load it lazily. It took 944 ms of the 2,263 ms main
# needed to import (41%) and dragged aiohttp (212 ms) into startup, for an optional feature most sessions never
# use. A slow start also eats into the deploy health-check window on a VPS.
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")
# No time limit on a single Claude Code / Codex tool call unless the owner sets one. claude_sdk_engine.py is pinned
# byte for byte (qualified native profile) and still names "3600" as its default, so the default is set here before
# any engine starts; the other engines default to "0" in their own code.
os.environ.setdefault("NAOTA_CLAUDE_TOOL_TIMEOUT", "0")

# WebSocket compression stays off whoever started uvicorn (ws_compat explains the Safari disconnects it avoids).
import ws_compat  # noqa: E402
ws_compat.disable_deflate()
# On Windows a dropped connection must not close the listening port (accept_guard).
import accept_guard  # noqa: E402
accept_guard.install()

from claude_cli import (
    CodexCLI, claude_engine, find_claude_cli, find_codex_cli, cancel_all, _empty_mcp_file,
    auth_status as claude_auth_status, auth_logout as claude_auth_logout,
    auth_login_ui_start, auth_login_ui_code,
)
import claude_cli   # the `claude` binary: locating it, sign-in, and the model catalogue it ships with
import codex_models   # effort levels Codex itself declares per model (model/list)
import fast_mode   # composer Fast mode bolt: per-turn choice and per-brain parameters
import config as cfgmod
import chat_jobs   # async /chat turns, POST /chat/jobs
import update_state
_ver_tuple = update_state.ver_tuple
_ver_newer = update_state.ver_newer
_read_update_state = update_state.read_state
_write_update_state = update_state.write_state
_record_boot_version = update_state.record_boot_version
_update_outcome = update_state.update_outcome
import git_brain
import backup_github   # brain backup on the signed-in GitHub account (20/11/2026)
import engine
import vision_input
import borrowed_eyes   # another brain describes an image when the bot's own model cannot see
import image_vision
import openai_oauth
import signin_loss   # a plan card that lost its sign-in moves the turn on, like one out of quota (2026-11-12)
import glitch_tokens   # junk Chinese spam tokens a model can emit are removed from bot answers
import turn_lead_in   # a customer bot's reply leaves out the line written before a tool call
import claude_update   # daily `claude update`, so new models show up
import winproc         # child processes on Windows without a flashing console window
import md_repair       # repairs .md files damaged by an old WYSIWYG save loop
import terminal        # the Code tab's real terminal (pty on POSIX, pipes on Windows)
import coding_store    # Coding page: which repo, branch, worktree and permission level a session uses
import antigravity_cli   # Antigravity CLI (`agy`), Google's replacement for the Gemini CLI
import grok_cli          # Grok Build CLI (`grok`) on a SuperGrok / X Premium+ plan
import totp            # two-factor codes for the sign-in gate (pure maths, no settings access)
import claude_auth     # how the Claude Code plan authenticates: subscription session or API key
import claude_setup_token   # 2026-11-22: `claude setup-token` run from the Models card (a one-year token)
import aux_engine   # engine of background work: Claude, Codex or a cheap API
import model_routing   # provider order, per-card model/effort, several accounts per provider
import agent_model_pick   # A new assistant gets a model that fits, from the cards this machine runs
import plan_limits     # the plan's 5-hour and weekly meters (side work pauses near the limit)
import plan_accounts   # several accounts on one subscription plan card (Codex, Grok, Claude Code)
import plan_ban   # a plan account its provider locked pauses the card instead of rotating on
import adv_keys   # gateway lists: Advanced API key (OpenAI route) and Claude Compatible (Anthropic route)
import muse       # Muse (Meta, muse.ai) through Muse Gateway, tools through text
import mcp_store
import mcp_client
import mcp_catalog  # noqa: F401  (test_cred_exchange patches main.mcp_catalog)
import mcp_hub
from improvement_task_skill_turn import TaskSkillTurn
import connect_health   # connection health: background checks and plain-language error classes
import purge          # clean removal of a connection: the one owner of cleanup
import pack_vault     # An assistant a pack installs gets a model (AGENT_MODEL_HOOK below)
import ops_index_watch   # keeps every brain's Naota/index.md current, cheaply
import plugins_host   # plugins: Python folders adding tools and hooks for every engine through the hub
import web_security   # CSRF-to-localhost and DNS-rebinding protection for the local web API
import security_log   # account security log: sign-ins, account changes, outside edits
import image_gen      # image generation on the ChatGPT plan (OAuth): Codex Responses with image_generation
import media_gc       # prunes the media cache (attachments/ + inbox/) by age and total size
import browser_downloads  # the Browser page's downloads in attachments/browser/ (kept out of media_gc)
import inbox         # the inbox: every background result leaves a durable note on the server
import notice_text   # short headline and one summary line for each bell item
import notify_policy  # Naota Core decides which notices ring (groups, levels, modes, the owner's reactions)
import webpush       # browser push notifications (Web Push, own encryption, no extra library)
import stt            # voice messages to text (Whisper on Groq) for Telegram and Zalo
import luot_dang_chay # chat turns running per brain, so delegation tools know which chat asked
import tool_label     # one-line description of a tool call (which command, which file) for the progress block
import turn_plan     # the engine's task plan (TodoWrite, update_plan) for the plan card in the chat
import nghe_sua       # context fixes for misheard words (Nauta -> Naota) and Whisper hotwords
import transcript_fix  # rewrites what the mic heard at the end of a dictation: the main brain, with the chat as context
import next_prompt  # suggests the owner's next message after a reply (ghost text, Tab fills it in)
import auto_background  # picks the light and mid model an Automatic background model runs on
import job_scorecard    # each background job finds the lightest model that gets it done
import core_loop        # Naota Core's improvement loop: one loop, many knobs
import tool_pins        # the tools a brain calls most are shown directly (one knob of that loop)
import job_tune         # the owner's side of that loop, from chat (tool naota_tune)
import self_upgrade     # improvement on the owner's request: backup, undo, own code, update (tool naota_improve)
import phien_am       # Vietnamese-style pronunciation of English words (speech, and matching what was heard)
import voice_privacy
voice_privacy.install()
import oauth_mcp  # noqa: F401 (the OAuth routes are in routes/connect.py; tests patch main.oauth_mcp)
import system_sync   # the SYSTEM layer (default skills and loops), updated with the app version
import agent_rules   # an assistant's "owner rules" and "learned" sections, with a guard on the owner's lines
import lesson_format  # a NAOTA_LESSON is stored only with its situation, action and evidence
import verify_rubric  # the six criteria every independent check of finished work applies
import skill_router   # single source for discovering skills (canonical <brain>/skills), shared by every engine
import skill_finder   # The skills that fit this turn, found by their whole text (suggestions, learning)
import skill_usage     # counts which skills are really used through naota_use_skill (a positive-only signal)
import share_bundle   # export/import of agent, skill and workflow bundles (.zip) between brains or people
import ssl_shared   # one SSL context for every httpx client, built off the event loop
ssl_shared.install()
import share_store    # public share links of a brain file (/s/<token>)
import share_render   # renders the share page (markdown to html, page frame)
import usage_store   # token and cost counts measured by Naota (all providers)
import usage_index   # token dashboard: indexes raw Claude and Codex logs, summary and insight queries
import usage_saving   # counterfactual savings, milestones, forecast and budget
import context_runtime   # Phase 0-8: trace + Registry/Resolver/Compiler + canary paths
import turn_context      # who is talking in this turn, for tool hooks (`turn` in pre/post_tool_call)
import capability_registry   # Phase 2: derived registry, not a source of truth
import capability_resolver   # Phase 3: deterministic resolver, shadow mode only
import context_compiler      # Phase 4: capsule + quota preflight + quality gate shadow
import fast_path_runtime     # Phase 5: dashboard API canary, hard quota + single model call
import evidence_store        # Phase 6: encrypted provenance/artifact store
import capability_executor   # Phase 6: one-use read lease + schema validation
import readonly_path_runtime # Phase 6: exact-schema, two-round read-only canary
import readonly_orchestrator # Phase 7: checkpointed multi-round read-only DAG
import adaptive_context_runtime # Phase 8: state + sourced memory + lazy skill canaries
import agent_runtime           # Phase 11: an agent is a workflow allowed to replan within its granted rights
import resonance               # Naota Resonance MVP: a text-only engine turn plus a receipt observed by the host
import resonance_store         # Naota Resonance MVP: SQLite goal store with revisions (M2)
import resonance_api           # Naota Resonance MVP: goal card and feedback API (M4)
import agent_presence          # Auto registry in step with the assistant files (pack reinstall, 2026-11-11)
import limit_learner          # learns quota limits from the providers' own error replies
import limit_resume           # re-runs a chat turn by itself when the plan's quota opens again
import turn_ledger            # chat turns in flight, on disk: a restart cuts them, the next process runs them again
import model_limits           # suggested quota limits per provider, for the canary's quota profile
import model_router  # noqa: F401  Phase 12: model choice per step (workflow_runner.py; tests read main.model_router)
import workflow_graph          # Phase 10: workflow -> capability graph (pure data)
import workflow_runtime        # Phase 10: runs the graph with checkpoint and resume
import write_path_runtime    # Phase 9: confirmed writes with idempotency and reconcile
from telegram_bot import TelegramBot, parse_chat_ids as tg_parse_ids
import telegram_reply_buttons   # tap buttons under the owner's Telegram messages
import zalo_bot   # the owner's Zalo Bot channel (official API), same contract as TelegramBot
import owner_channels   # owner's control channels on Slack and WhatsApp
import messenger_bot    # Messenger transport + webhook router
import messenger_setup  # noqa: F401  Messenger connect wizard (tests patch main.messenger_setup)
import messenger_oauth  # noqa: F401  Log in with Facebook (tests patch main.messenger_oauth)
import channel_context   # channel metadata and files sent back to a chat channel
import delivery_ledger   # What already reached a chat is not sent there again
import lang as lang_mod   # settles the reply language of a turn
import lang_registry      # everything about one language, kept in one place
import background_status  # live background work of a chat, and catching empty "I'll report back" promises
import tien_trinh_nen     # shell jobs an engine left running: watched, reported when done, followed up
import push_presence      # which chat the owner is reading on any device: no push about it
import push_policy        # what earns a buzz: learning, daily budget, digest, urgent check
import turn_done_notice   # a long chat turn that finishes rings the bell (the owner has left the screen)
import chatbot_log       # customer conversation log and stats on questions the bot could not answer
import bot_need_human    # the bot model asks for a person
import chatbot_runtime   # supervisor of dedicated bots (one Telegram poller per bot)
import agent_avatar
import chat_delete_files  # noqa: F401 - the files sent in a chat are deleted with it
import agent_tags   # assistant tags: several per assistant, the old group becomes one tag
import cli_autoinstall   # agy/grok install state when the Docker container installs them itself
import agent_assets      # documents and links attached to ONE assistant (kept in its frontmatter)
import agent_recall      # an assistant's memory loaded by search instead of whole
import workflow_chat     # persona_cua_phien: agent: and workflow: channels change how _do_turn runs a turn
import naota_core        # Naota Core: system assistant pinned in every brain
import main_prompt_rendering  # pure shared prompt blocks; no live reads
import main_attachment_rendering  # pure shared attachment templates; no live reads
import memory_control    # list/edit/forget memories, learning switch, person profile
import agent_learned     # the Learned tab of an assistant (Cộng sự page)
import memory_chat       # the same, plus agent lessons, from chat (tool naota_memory)
import project_context   # 2026-11-13: what Naota learnt about a project, and tool naota_project
import memory_receipt    # the "Đã nhớ · Hoàn tác" line under an answer, and no empty "đã quên"
import chatbot_reply_policy        # group-chat judge: the bot decides whether to speak or stay quiet
import chatbot_reply_policy_store  # the judge's decisions, learned cases and per-chat thresholds
import chatbot_reply_policy_review  # the main brain reviews the judge's decisions
import chatbot_store     # bot records, tokens through secrets_store
import channel_accounts  # token-based channel accounts that bots point at
import brain_ident       # one brain, many spellings ("brain", absolute path)
import conversations     # customer conversation inbox: customer -> conversation -> message (Chatbot V2)
import customer_profile  # what a bot remembers about one customer, written by the background model (2026-11-12)
import customer_avatar  # a bot looks at a customer's profile picture once, to address them right
import zalo_personal_channel   # conversation inbox: personal Zalo messages read from MCP by cursor
import deploy_info              # where Naota runs (docker or native), see _deploy_mode
import node_security            # News item when this machine's Node.js misses a security release
import ollama_local             # finds, pulls and removes models on a machine running Ollama
import sessions                  # PROJECT_INSTRUCTIONS_MAX for the project block of the system prompt
import reaction_values           # T2: the contract's reaction values (private chat)
import feedback_projector        # T2: feedback projector (reaction outbox) and the private-chat feedback block
import agent_lessons             # T3 part L: scoped lessons (team:/dm:/*) and teammates' feedback
import agent_budget              # T3 part L: daily quota of self-started turns per assistant (agent_daily_calls)
import agent_review              # T3 part L: reaction reviews and self-review that applies itself and can roll back
import agent_ledger              # T2: shared turn ledger (server ceiling) and wake-up reasons per agent
from sessions import get_store   # conversation store (sqlite + fts5): list, resume, search
import compaction   # compresses long conversations for API engines (summarises the old part instead of cutting it)
import lenh_he_thong   # shared core of the "/" system commands (web + Telegram): /plan /compact /usage...
from chat_runtime import ChatRuntime
import ui_bridge   # tool naota_ui asks the dashboard to open a page, file or task and waits for the browser
import ui_targets   # turns spoken words ("open the tools page") into dashboard page ids
import voice_turn_protocol
import voice_brain   # Voice V2: the voice's own brain (long-lived Antigravity, Groq, Gemini...)
import voice_live    # Voice V2: speech in and out directly through Gemini Live / OpenAI Realtime
import voice_ear     # second ear: a multilingual model listens to the audio before the words are final
import agent_notify  # unread and mute for private partner chats
import steer_inbox  # messages the owner sends while a turn runs
import codex_steer  # Codex chat turns on app-server take those messages mid-way
import warm_pool  # engine processes kept warm between the owner's chat turns
import agy_warm  # Antigravity chat turns on a warm agy that resumes its conversation
import claude_warm  # Claude Code chat turns on a warm process
import codex_realtime  # ChatGPT Live: one long-lived Codex app-server, realtime on the ChatGPT plan
import voice_call     # the mic button calls Naota: picks ChatGPT Live, Live API or Basic by itself

app = FastAPI(title="NAOTA")
import voice_persona  # a voice call opened from a partner's chat speaks as that partner
_CHAT_RUNTIME = ChatRuntime()
# 16/11/2026: chat turns are journalled while they run; a finished job closes its row (kept through shutdown).
_CHAT_RUNTIME.on_finish = turn_ledger.end


def _ledger_begin(sid, turn):
    turn_ledger.begin(sid, turn.get("user_mid") or 0, turn.get("user_message") or "", turn.get("user_text"),
                      turn.get("brain") or "")


_CHAT_RUNTIME.on_start = _ledger_begin


def _steer_read(sid, ids):
    """A running turn has just read these queued messages, so every open tab marks them read (steer_inbox.py)."""
    event = {"type": "steer_read", "session_id": sid, "ids": list(ids)}
    try:
        asyncio.get_running_loop().create_task(_CHAT_RUNTIME.publish(event))
    except RuntimeError:
        pass


steer_inbox.INBOX.on_read = _steer_read
ui_bridge.attach(_CHAT_RUNTIME)
# Context runtime phases: registry, resolver, compiler, quality gate and the canaries built on them.
_CONTEXT_RUNTIME = context_runtime.get_runtime()
_CAPABILITY_REGISTRY = capability_registry.get_registry()
_CAPABILITY_RESOLVER = capability_resolver.get_resolver()
_CONTEXT_COMPILER = context_compiler.get_compiler()
_QUALITY_GATE = context_compiler.get_quality_gate()
_FAST_PATH = fast_path_runtime.FastPathCanary(
    _CAPABILITY_REGISTRY, _CAPABILITY_RESOLVER, _CONTEXT_COMPILER, _CONTEXT_RUNTIME, cfgmod.read_settings)
_EVIDENCE_STORE = evidence_store.EvidenceStore(_CONTEXT_RUNTIME)
_CAPABILITY_EXECUTOR = capability_executor.CapabilityExecutor(_CAPABILITY_REGISTRY, _CONTEXT_RUNTIME, _EVIDENCE_STORE)
_READONLY_PATH = None
_READONLY_ORCHESTRATOR = None
_ADAPTIVE_CONTEXT = None
_WRITE_PATH = None
# Approved write arguments, held in memory by invocation_id and deliberately never persisted: raw arguments may not
# enter the runtime store (a privacy invariant since Phase 0). A restart therefore forgets approvals and the
# confirmation turn fails closed, rather than running a write whose arguments Naota can no longer read back.
_WRITE_PENDING_ARGS: dict[str, dict] = {}
_WRITE_PENDING_ARGS_MAX = 64
_REGISTRY_SHADOW_TASKS = set()
# gzip for API answers sent in one piece (nen_phan_hoi.py). Registered FIRST so it sits innermost: middlewares added
# later wrap the response as a stream, and from outside them no answer looks like a single piece any more.
import nen_phan_hoi
import bot_shield
app.add_middleware(nen_phan_hoi.NenPhanHoi)
# No CORS wildcard: the dashboard is same-origin and needs none, and this stops hostile pages from READING the API
# (writes and CSRF are handled by _csrf_guard below). Security fix: the convenience door for every
# localhost:<port> origin opens only with NAOTA_DEV_CORS=1. On a machine without a password it let any page served
# from another local port (a dev server, another app) read the whole API, brain files and chats included; the
# dashboard, the CLI and plugins never needed it.
if (os.getenv("NAOTA_DEV_CORS", "") or "").strip().lower() in ("1", "true", "yes", "on"):
    app.add_middleware(CORSMiddleware,
                       allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
                       allow_methods=["*"], allow_headers=["*"])

# Paths open without signing in. Only the public auth routes (status, login, setup) are listed one by one; the
# whole /auth prefix must not be public because /auth/disable and /auth/logout need a session.
# Prefixes END WITH A SLASH, and that matters: the gate below tests `path.startswith(prefix)`, so a bare "/s" would
# also open /settings, /skills, /sessions, /stt and every other route starting with "s" (test_share_link.py guards
# exactly this character). The 2026-11-05 audit found "/static" and "/health" written without it; "/health" exposed
# /health/loop (stack traces, server paths, restart history). The health probe is now an exact path and the static
# mount keeps its prefix WITH the slash. "/hooks/" is for webhook triggers called by outside systems without a
# cookie; each hook checks its own secret in webhook_triggers.accept().
_AUTH_PUBLIC_PREFIX = ("/static/", "/s/", "/hooks/")
_AUTH_PUBLIC_EXACT = (
    "/", "/favicon.ico", "/health", "/auth/status", "/auth/login", "/auth/setup",
    # Crawlers read robots.txt without a session (bot_shield.py).
    "/robots.txt",
    # Shown on the sign-in screen before any session; /tls-check is called by Caddy, which cannot sign in. The
    # mascot picture is the tab icon on the sign-in screen as well.
    "/brand-logo", "/brand-theme.css", "/tls-check",
    "/pet-icon",
    # The sign-in page opened by IP asks whether a verified https link exists; the answers reveal only that link
    # and a random id.
    "/domain/auto", "/domain/whoami",
    # The hub is called by the Claude CLI and Codex with their own bearer hub token, never a cookie; the OAuth
    # callback is the provider redirecting the browser back.
    "/hub/mcp", "/connect/oauth/callback",
    # Webhooks Meta calls without a cookie. WhatsApp's GET is the verify-token handshake; every POST must carry a
    # valid X-Hub-Signature-256 under a known app secret, checked inside the route (Messenger likewise, against its
    # accounts' app secrets).
    "/whatsapp/webhook",
    "/messenger/webhook",
    # Facebook returns the browser here after login (the unguessable `state` of an authenticated
    # /messenger/oauth/start is the check); the privacy page must be reachable for Meta to switch the app to Live.
    "/messenger/oauth/callback", "/messenger/privacy",
    # Threads: webhook (signature checked in the route), login callback (state checked) and the two callbacks its
    # use case requires.
    "/threads/webhook", "/threads/oauth/callback", "/threads/uninstall", "/threads/delete",
    # Zalo OA calls without a cookie; the route verifies X-ZEvent-Signature under the OA accounts' secret keys.
    "/zalo-oa/webhook",
    # 2026-11-10: naota-zalo on this machine announces a personal Zalo message without a cookie. The route accepts
    # only direct local requests carrying this process's own bearer (zalo_push.token_ok).
    "/zalo/push",
    # Zalo returns the browser here once the OA admin allows the app (OAuth v4); the `state` from an authenticated
    # /zalo-oa/oauth/start is the check.
    "/zalo-oa/oauth/callback",
    # WeChat calls without a cookie: GET checks the URL, POST carries a follower's message, and both are verified
    # in the route against a signature made with Naota's own token.
    "/wechat/webhook",
    # One of the owner's servers asks a Chatbot directly. The route checks the source address and the key of an
    # internal API channel account itself (channels/api.py); that key opens this path only and an API token does
    # not open it.
    "/chatbot-api/v1/turn",
)
# Paths a tool on THIS machine may call without the sign-in cookie (an agent's curl, naota_schedule in-process);
# anything arriving from outside is still refused.
# - Cancelling or updating a reminder is weaker than creating one, so it gets the same exemption; without it
#   naota_schedule's cancel and op=update ("move that job to 8am") answered a silent 401 once a password was set.
#   Deleting outright is left to the dashboard and its session on purpose.
# - Security: local means made on this machine, not just "client address 127.0.0.1". Cloudflare Tunnel, Tailscale
#   serve and any nginx/Caddy on a VPS all connect from 127.0.0.1, so the old address-only test let whoever held
#   the tunnel URL create a reminder (task or script mode, full permission) or push a file to Telegram without
#   signing in. _auth_guard now asks _local_tool_call(), which also refuses forwarded requests and browser
#   requests; the in-process callers hit 127.0.0.1 directly without any of those headers.
_AUTH_LOCAL_EXACT = ("/telegram/send-file", "/reminders", "/reminders/cancel", "/reminders/update")


def duong_dan_router(request) -> str:
    """The path exactly as the router sees it when choosing an endpoint. Every access gate must use this.

    Never decide access from `request.url.path`. Starlette rebuilds the URL as "{scheme}://{Host header}{path}" and
    parses it again without validating the Host header at all (PYSEC-2026-161), so a "/" inside Host prepends a
    prefix to url.path while the router still dispatches on scope["path"]:

        GET /agents  +  Host: vps-cua-toi.com/static
        -> request.url.path == "/static/agents"   (the gate sees a public path)
        -> the router still runs        /agents   (the real endpoint, sign-in required)

    Measured on this very app, that request returned 200 with the list of assistants instead of 401: a complete
    bypass of the sign-in on every Naota exposed to the Internet. scope["path"] is what the router uses and ignores
    Host, so the gate and the endpoint read the same thing.
    """
    return request.scope.get("path") or ""


def _plugin_route(path: str) -> bool:
    """Paths that may belong to a plugin's own HTTP routes."""
    return path.startswith("/ext/") or path.startswith("/.well-known/")


def _blocked_by_web_security(verdict):
    return JSONResponse({"error": verdict[1], "blocked": "web_security"}, status_code=verdict[0])


@app.middleware("http")
async def _csrf_guard(request: Request, call_next):
    """Blocks CSRF against localhost and DNS rebinding (web_security.py). Clients without a browser (Claude CLI,
    Codex, curl send no Origin) and same-origin requests pass untouched.

    Order: a middleware added LATER runs EARLIER (Starlette wraps from the outside in), so _auth_guard actually runs
    before this one. A new blocking gate placed here does not protect sign-in: a request refused with 401 there never
    reaches this point."""
    path = duong_dan_router(request)
    # Plugin routes that declare `no_cookie` have their cookies stripped by the core before the plugin sees them, so
    # there is nothing for CSRF to borrow; blocking them would shut out outside servers (OpenAI token exchange,
    # webhooks).
    if _plugin_route(path) and plugins_host.http_khong_cookie(path, request.method):
        return await call_next(request)
    verdict = web_security.csrf_decision(request.method, request.headers.get("host", ""),
                                         request.headers.get("origin"), cfgmod.gate_active())
    if verdict:
        return _blocked_by_web_security(verdict)
    # GETs with side effects (running a workflow, approving a write node) need more than Origin: SIDE_EFFECT_GET.
    verdict = web_security.navigation_decision(path, request.headers.get("sec-fetch-site"))
    if verdict:
        return _blocked_by_web_security(verdict)
    return await call_next(request)


def _public_path(request: Request, path: str) -> bool:
    """Whether a path is reachable without a session while the sign-in gate is active."""
    if path in _AUTH_PUBLIC_EXACT or any(path.startswith(prefix) for prefix in _AUTH_PUBLIC_PREFIX):
        return True
    if path in _AUTH_LOCAL_EXACT and _local_tool_call(request):
        return True
    # Zalo's domain check fetches /zalo_verifier<code>.html; the route serves only codes the owner saved and answers
    # 404 to the rest, so nothing leaks.
    if path.startswith("/zalo_verifier") and path.endswith(".html") and "/" not in path[1:]:
        return True
    # Plugin routes the plugin itself declares public. The plugin list is consulted only under the right prefix, so
    # ordinary requests never pay for it.
    return _plugin_route(path) and plugins_host.http_cong_khai(path, request.method)


@app.middleware("http")
async def _auth_guard(request: Request, call_next):
    """Refuse endpoints that need a sign-in (a password is set, or Naota listens publicly) when there is no session.
    A public install without a password yet is refused too, forcing an account first (setup_required), so a
    dashboard driving Claude with full rights is never left open on the Internet."""
    renewed = ""
    if cfgmod.gate_active():
        path = duong_dan_router(request)   # never request.url.path, see duong_dan_router
        cookie = request.cookies.get("naota_session", "")
        if not _public_path(request, path):
            if not cfgmod.valid_session(cookie):
                # Non-browser clients (CLI, scripts, cron) have no cookie and use API tokens only (cli-spec). The
                # token check comes after the cookie one so the dashboard never reads the token file per request.
                if not _token_ok(request, path):
                    return JSONResponse({"error": "unauthorized", "auth_required": True,
                                         "setup_required": not cfgmod.auth_enabled()},
                                        status_code=401)
            else:
                try:
                    # "Last active" in Account > Security's device list.
                    cfgmod.touch_session(cookie, security_log.client_ip(request))
                    # Sliding expiry keeps a session in use alive (renew_session in config.py).
                    if cfgmod.renew_session(cookie):
                        renewed = cookie
                except Exception:  # noqa: BLE001
                    pass
    response = await call_next(request)
    # Reissue the 30-day cookie of a renewed session, checked after the call: this request may have been
    # /auth/logout, which ends the session, and the cookie must not come back then.
    if renewed and cfgmod.valid_session(renewed):
        _session_cookie(response, renewed, request)
    return response


def _bearer(request) -> str:
    header = str(request.headers.get("authorization") or "")
    if header[:7].lower() != "bearer ":
        return ""
    return header[7:].strip()


def _token_ok(request, path: str) -> bool:
    """Whether the request carries an API token valid for `path`.

    A caller address with too many failures is turned away before any hashing, so it cannot keep guessing. No header
    simply means False: that is a browser not signed in yet, nothing worth logging.
    """
    token = _bearer(request)
    if not token:
        return False
    # The real caller behind Cloudflare and local proxies: banning per edge address once locked out everyone who
    # came through the same edge as a single guesser.
    caller = security_log.client_ip(request)
    if cfgmod.token_ip_banned(caller):
        return False
    entry = cfgmod.verify_api_token(token, path)
    if not entry:
        cfgmod.note_token_failure(caller, token[:12])
        return False
    # Routes that keep per-caller state (POST /chat/jobs) need to know which token called.
    request.state.api_token_id = str(entry.get("id") or "")
    return True


DASHBOARD_PATH = Path(__file__).parent.parent / "dashboard"
_PROCESS_STARTED = time.time()   # start of this server process (start-up screen, see root())
# Windows' mimetypes does not know .webp, so StaticFiles would send logos as text/plain. A slim image without
# /etc/mime.types does not know the Office formats either, and /files/raw then sent them as
# application/octet-stream, leaving the browser unsure what it was saving.
import mimetypes
_OFFICE_TYPE_PREFIX = "application/vnd.openxmlformats-officedocument."
for _mt, _ext in (("image/webp", ".webp"),
                  (_OFFICE_TYPE_PREFIX + "spreadsheetml.sheet", ".xlsx"),
                  (_OFFICE_TYPE_PREFIX + "wordprocessingml.document", ".docx"),
                  (_OFFICE_TYPE_PREFIX + "presentationml.presentation", ".pptx")):
    mimetypes.add_type(_mt, _ext)
import tinh_gon  # noqa: E402
import static_bundle  # noqa: E402
import session_assets_scan  # noqa: E402,F401

# Minified scripts and styles are cached on disk across restarts (tinh_gon.set_cache_dir), outside the code tree so
# an update never ships a stale copy, and keyed by each file's bytes so only changed files are minified again.
tinh_gon.set_cache_dir(Path(cfgmod.STATE_DIR) / "cache" / "static-min")


class _TinhGonStatic(StaticFiles):
    """StaticFiles that serves the dashboard's .js/.css minified (tinh_gon.py).

    The ETag is the crc32 of the bytes actually sent and 304s compare against it. Last-Modified is not sent, so the
    browser never revalidates by the source file's date, which says nothing about the minified copy. Everything
    else (images, json, .min.* files) is served the ordinary way."""

    async def get_response(self, path, scope):
        bundled = static_bundle.get(str(path).replace("\\", "/"))
        if bundled is not None:
            # The startup scripts as one file (static_bundle.py), built by root() and served from memory.
            body, packed, crc = bundled[0], bundled[1], bundled[2]
            return self._send(scope, body, packed, crc, "application/javascript")
        plain = await super().get_response(path, scope)
        source = getattr(plain, "path", None) if plain.status_code == 200 and tinh_gon.nen_duoc(path) else None
        if not source:
            return plain
        try:
            # The first serve after a restart minifies in pure Python (1.5 s for every file on a fast CPU, several
            # seconds on a 1 vCPU VPS), so it runs on a worker thread and /health and other pages keep answering. The
            # gzip comes from the same cache, made once per file version rather than per request.
            body, packed, crc = await asyncio.to_thread(tinh_gon.gzip_of, Path(source), path)
        except OSError:
            return plain
        return self._send(scope, body, packed, crc, plain.media_type)

    @staticmethod
    def _send(scope, data: bytes, gz: bytes, crc: str, media_type: str) -> Response:
        """A 304 when the ETag matches, otherwise the bytes, pre-gzipped when the browser accepts gzip and it is
        smaller (the `/static/` gzip middleware leaves a response that already has Content-Encoding alone)."""
        from starlette.datastructures import Headers as _Headers
        request_headers = _Headers(scope=scope)
        etag = f'"{crc}"'
        if request_headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"etag": etag})
        accepts_gzip = "gzip" in (request_headers.get("accept-encoding") or "").lower()
        if accepts_gzip and len(gz) < len(data):
            return Response(gz, media_type=media_type,
                            headers={"etag": etag, "content-encoding": "gzip", "vary": "Accept-Encoding"})
        return Response(data, media_type=media_type, headers={"etag": etag, "vary": "Accept-Encoding"})


app.mount("/static", _TinhGonStatic(directory=str(DASHBOARD_PATH)), name="static")


class _NenTinh:
    """gzip for `/static/` and nothing else.

    Why compress: the dashboard loads about 42 js/css files, 1,631 KB raw and 496 KB gzipped (69% less) as measured
    on this repo, and the slow-after-update complaint came from re-downloading all of it.

    Why NOT a plain `app.add_middleware(GZipMiddleware)`, the easy mistake: Starlette's GZipMiddleware buffers a
    streaming response and sends it in one piece. Measured on an SSE stream of 5 chunks 0.3 s apart:

        uncompressed : chunks arrive at 0.01 s / 0.31 s / 0.61 s / 0.91 s / 1.21 s
        compressed   : all five chunks arrive together at 1.50 s

    Naota has four `text/event-stream` endpoints (chat, terminal, background work); global compression would leave
    the screen blank until a whole answer is finished, trading a slow page for a much worse bug.

    The gate is the PATH, not the content type, on purpose: `/static/` is never a stream, while any other route
    might be, including one added tomorrow. Filtering by path makes new routes safe by default; filtering by content
    type would make them fall into the trap by default.
    """

    def __init__(self, app, minimum_size: int = 1024):
        self.app = app
        self._gzip = GZipMiddleware(app, minimum_size=minimum_size)

    async def __call__(self, scope, receive, send):
        compress = scope.get("type") == "http" and scope.get("path", "").startswith("/static/")
        handler = self._gzip if compress else self.app
        await handler(scope, receive, send)


app.add_middleware(_NenTinh, minimum_size=1024)
# WebSocket handshakes get the same Origin/Host rules as HTTP writes (web_security.ws_decision). The http middlewares
# below never see websocket scopes and the WS routes check a session only when a password is set, so without this a
# web page could open /ws/terminal on a default local install.
app.add_middleware(web_security.WebSocketGuard, gate_active=lambda: cfgmod.gate_active())


@app.middleware("http")
async def _static_cache_headers(request: Request, call_next):
    """Cache headers for /static/. Assets with ?v= (stamped by root()) are cached for a year as immutable; without
    them the browser would revalidate ~27 JS/CSS files on every page open. Assets without ?v= keep StaticFiles'
    ETag revalidation, except the two below that must always be checked."""
    response = await call_next(request)
    path = duong_dan_router(request)   # never request.url.path, see duong_dan_router
    # The freshness checker must not go stale itself: it loads without ?v= and always revalidates. The i18n
    # dictionaries are fetched without ?v= too (i18n/index.js runs before the version is known); left to heuristic
    # caching they survive an update, and new code asking for new keys prints raw key names. no-cache = keep a copy
    # but ask every time (StaticFiles' ETag/304 makes that cheap).
    always_check = path == "/static/freshness.js" or (path.startswith("/static/i18n/") and path.endswith(".json"))
    if always_check:
        response.headers["Cache-Control"] = "no-cache"
    elif path.startswith("/static/") and request.query_params.get("v"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    return response


@app.middleware("http")
async def _ngon_ngu_thiet_bi(request: Request, call_next):
    """Give each request the interface language of the device that sent it (cookie `naota_lang`, set by
    dashboard/i18n/index.js), so `localefmt.chu()` answers in the language the person is reading.

    Registered late so it runs on the outside (Starlette wraps from the outside in): the CSRF and sign-in gates' error
    messages come out in the right language too."""
    marker = localefmt.dat_ngon_ngu_yeu_cau(request.cookies.get("naota_lang", ""))
    try:
        return await call_next(request)
    finally:
        localefmt.bo_ngon_ngu_yeu_cau(marker)


@app.middleware("http")
async def _server_timing(request: Request, call_next):
    """Adds `Server-Timing: app;dur=<ms>`, Naota's own handling time measured outermost (after every other
    middleware). Browsers show it in the Network tab's Timing even through Cloudflare, which separates "Naota is
    slow" from "the proxy is slow" without logging into the server (measured: 5 s through Cloudflare, 0.4 s straight
    to the VPS). Only a duration, no data, and WebSockets are untouched."""
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    try:
        response.headers.append("Server-Timing", f"app;dur={elapsed_ms:.1f}")
    except Exception:  # noqa: BLE001 - an optional header must never break the response
        pass
    return response


# Added LAST so it runs FIRST, outermost: X-Robots-Tag noindex on every answer and a 403 for requests that call
# themselves a crawler, AI agent, SEO tool or scanner, before the CSRF and sign-in gates spend anything on them. A
# leaked admin link stays out of search results and away from AI; share links (/s/) keep noindex but are never
# refused. See bot_shield.py.
app.add_middleware(bot_shield.BotShield)

CLAUDE_MD_PATH = Path(__file__).parent.parent / "CLAUDE.md"
SYSTEM_PROMPT = CLAUDE_MD_PATH.read_text(encoding="utf-8") if CLAUDE_MD_PATH.exists() else None

# Hard ceiling for the prompt kernel (CLAUDE.md), and unlike other caps in the repo it is not to be raised. It used to
# live in a test with the note "cut for real next time it is hit", and that note was ignored three times in a row
# (21,479 -> 26,505 -> 30,016 -> 33,600): editing a number is always easier than trimming text. The real brake is
# that this value must equal KERNEL_MAX_CHARS in tests/python/test_prompt_budget.py, which checks the match, so a
# raise needs two edits and a written reason in both places.
# It came down from 33,600 to 29,200 when the plugin, capability-building, attached-file and agent/workflow sections
# were condensed (their templates already live in the naota-builder skill and the tool descriptions), saving about
# 1,850 tokens on every turn of every engine. The cap followed so the saving is not quietly refilled; about 600
# characters remain for typo fixes and clarifications, not for new sections (move one out to a skill or docs/).
PROMPT_KERNEL_MAX_CHARS = 29_200

# Long-term memory lives INSIDE the chosen brain, so it travels with the brain.
MEMORY_SEED = (
    "# Bộ nhớ Naota - Index\n\n"
    "> Chỉ mục bộ nhớ dài hạn của Naota. Mỗi dòng = 1 ký ức, trỏ tới file trong `facts/`.\n"
    "> Nội dung file này được nạp vào đầu mỗi câu hỏi để Naota nhớ ngữ cảnh.\n\n"
    "_(Chưa có ký ức nào. Naota sẽ học dần sau mỗi hội thoại.)_\n"
)


def _atomic_write_text(path, content: str, encoding: str = "utf-8"):
    """Replace a file atomically: write a sibling .tmp, fsync it, then os.replace over the target.

    A plain write_text() interrupted by a crash or power cut leaves a truncated file (loop_config.json,
    automations.json, memory notes) with broken JSON or frontmatter. Readers of an atomically replaced file see
    either the old version or the complete new one, never half of it.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    scratch = target.with_suffix(target.suffix + ".tmp")
    try:
        with open(scratch, "w", encoding=encoding, newline="") as out:
            out.write(content)
            out.flush()
            with contextlib.suppress(OSError):
                os.fsync(out.fileno())
        os.replace(scratch, target)
    except Exception:
        with contextlib.suppress(Exception):
            if scratch.exists():
                scratch.unlink()
        raise


# The memory folder is lowercase `memory`; a capitalised `Memory` is only the OLD layout.
_MEM_LINK_HOA_RE = re.compile(r"(?<![\w/])Memory/")


def _thu_muc_bo_nho(root: Path) -> Path:
    """The memory folder of a brain. Read-only: creates and changes nothing.

    `memory` is the standard. An unmigrated `Memory` is honoured only when it is the ONLY one, so old brains keep
    working untouched. This is the single source of the "where does memory live" rule; ask here, do not copy it.
    """
    legacy = root / "Memory"
    current = root / "memory"
    if legacy.is_dir() and not current.is_dir():
        return legacy
    return current


def _gop_chi_muc_bo_nho(stray_index: Path, main_index: Path) -> None:
    """Append the lines of a stray MEMORY.md to the standard one, skipping lines it already has.

    MEMORY.md is the LIST of memories, not a memory, so treating it like any other file (renaming the incoming copy)
    would leave two separate indexes of which only one reaches the prompt. Links in the moved lines are rewritten
    from `Memory/` to `memory/` to match where the files went.
    """
    incoming_text = stray_index.read_text(encoding="utf-8", errors="replace")
    incoming = [_MEM_LINK_HOA_RE.sub("memory/", row).rstrip() for row in incoming_text.splitlines()]
    existing = main_index.read_text(encoding="utf-8", errors="replace") if main_index.exists() else ""
    known = {row.strip() for row in existing.splitlines()}
    fresh = [row for row in incoming if row.strip() and row.strip() not in known]
    if not fresh:
        return
    main_index.parent.mkdir(parents=True, exist_ok=True)
    separator = "\n" if existing and not existing.endswith("\n") else ""
    with open(main_index, "a", encoding="utf-8") as out:
        out.write(separator + "\n".join(fresh) + "\n")


def _ten_khong_dung_hang(taken: Path) -> Path:
    """A free name next to `taken`, so an incoming copy is kept without overwriting the existing file."""
    def named(suffix):
        return taken.with_name(f"{taken.stem}{suffix}{taken.suffix}")

    for attempt in range(1, 100):
        candidate = named(" (từ Memory hoa)" if attempt == 1 else f" (từ Memory hoa {attempt})")
        if not candidate.exists():
            return candidate
    return named(f" (từ Memory hoa {int(time.time())})")


def _posix_rel(rel) -> str:
    return str(rel).replace("\\", "/")


def _gop_memory_lac_chu_hoa(root: Path, mem: Path) -> None:
    """Merge a stray capitalised `<root>/Memory` into the standard memory folder, never overwriting a file.

    Why it exists: Linux treats `Memory/` and `memory/` as two different folders (a Mac does not, so tests there
    never showed it). Naota's own seeded CLAUDE.md and AGENTS.md used to say `Memory/` while every reader used
    `memory/`; models followed the docs and their memories silently vanished: absent from the per-turn index and
    from memory_index, and `/brain/migrate` refused to merge because "memory already exists".

    The docs are fixed (CLAUDE.md, SCHEMA_SEED); this heals brains already affected. It is called from
    `_brain_memory_dir`, the one door every memory read and write goes through, so a brain heals on its next turn.
    On a name clash BOTH copies are kept: an extra file is easy to tidy, a lost memory cannot be recovered.
    """
    stray = root / "Memory"
    if mem.name == "Memory" or not stray.is_dir():
        return                      # an old brain with only the capitalised folder is a valid layout
    try:
        if stray.samefile(mem):
            return                  # case-insensitive disk (macOS, Windows): one folder under two names
    except OSError:
        return
    moved, kept_both, problems = [], [], []
    for loose in sorted(item for item in stray.rglob("*") if item.is_file()):
        rel = loose.relative_to(stray)
        try:
            dest = mem / rel
            if rel.name == "MEMORY.md":
                _gop_chi_muc_bo_nho(loose, dest)
                loose.unlink()
            elif dest.exists() and dest.read_bytes() == loose.read_bytes():
                loose.unlink()  # byte-identical duplicate: drop it rather than leave clutter
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    dest = _ten_khong_dung_hang(dest)
                    kept_both.append(_posix_rel(rel))
                shutil.move(str(loose), str(dest))
            moved.append(_posix_rel(rel))
        except Exception as exc:
            problems.append(f"{rel}: {exc}")
    # Remove the emptied sub-folders deepest first, then the stray folder itself.
    for folder in sorted((item for item in stray.rglob("*") if item.is_dir()), key=lambda item: -len(item.parts)):
        with contextlib.suppress(OSError):
            folder.rmdir()
    try:
        stray.rmdir()
    except OSError:
        problems.append("Memory/ còn file lạ nên giữ nguyên thư mục")
    if not (moved or problems):
        return
    report = f"[memory hoa-thường] {root}: gộp {len(moved)} file từ Memory/ vào {mem.name}/"
    if kept_both:
        report += f"; giữ cả hai bản do trùng tên: {kept_both}"
    if problems:
        report += f"; lỗi: {problems}"
    print(report, file=sys.stderr)


def _brain_memory_dir(brain: str) -> Path:
    """The memory folder INSIDE the chosen brain, with its skeleton created and a stray `Memory` healed."""
    if brain and brain != "brain" and os.path.isdir(brain):
        root = Path(brain)
    else:
        root = _default_brain_dir()
    mem = _thu_muc_bo_nho(root)
    try:
        _gop_memory_lac_chu_hoa(root, mem)
    except Exception as exc:
        print(f"[memory hoa-thường] {exc}", file=sys.stderr)
    try:
        for sub in ("facts", "conversations"):
            (mem / sub).mkdir(parents=True, exist_ok=True)
        index_file = mem / "MEMORY.md"
        if not index_file.exists():
            index_file.write_text(brain_seed_i18n.chon(MEMORY_SEED), encoding="utf-8")
    except Exception as exc:
        print(f"[memory dir error] {exc}", file=sys.stderr)
    return mem


# Ceiling of the memory index loaded into EVERY chat turn. Measured on a real brain: 87 memories = 18,363 characters
# (about 5.7k tokens), growing linearly with the count and nothing in the way. It cuts nothing today; it turns the
# slope into a plateau.
MEMORY_INDEX_MAX = int(os.getenv("NAOTA_MEMORY_INDEX_MAX", "20000"))
# Older readers of the memory index share the shared formatter's matcher.
_MEM_ITEM_RE = main_prompt_rendering._MEM_ITEM_RE


def _fit_memory_index(mem: str, cap: int = None) -> str:
    """Kept for existing callers; the pure formatter in main_prompt_rendering does the work."""
    return main_prompt_rendering.fit_memory_index(mem, cap or MEMORY_INDEX_MAX)


# ---- The PROJECT block of the system prompt ------------------------------------------------------------------------
# This is what makes a Project change behaviour instead of being a filter label. The block is added to EVERY turn in
# the project, like CLAUDE.md and MEMORY.md, so these caps are a recurring cost and must stay hard limits.
PROJECT_FILES_LIET_KE = 15      # files/links listed by name in the prompt
PROJECT_GHIM_FILE_MAX = 2000    # characters loaded from ONE pinned file
PROJECT_GHIM_TONG_MAX = 6000    # characters loaded from ALL pinned files of a project together

# Extensions whose content can be loaded as text. Anything else (xlsx, images, pdf, zip) is binary: in a prompt it is
# noise that costs tokens and makes the model guess.
PROJECT_GHIM_DUOI = {".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".toml", ".ini",
                     ".py", ".js", ".ts", ".html", ".css", ".sql", ".sh", ".log"}


def _project_block(project_id: str, chi_huong_dan: bool = False) -> str:
    """The project's instructions and documents for the system prompt, "" when there is nothing.

    `chi_huong_dan=True` keeps the instructions and drops the document list (the Phase 8 saving path). The two are
    split instead of dropping the whole block: instructions are a behaviour contract ("always answer in English",
    "avoid blue"), the list is reference data. Without the data the model at worst asks; without the contract the
    same question in the same project obeys the rules on one turn and not the next, and the owner cannot see why.

    Pinning a file LOADS its content. Listing a "(ghim)" name only reordered the list, while someone pinning a price
    list expects Naota to KNOW the prices; the caps above leave the token trade-off in the owner's hands.
    """
    try:
        project = get_store().get_project_full(project_id)
    except Exception:
        return ""
    if not project:
        return ""
    instructions = main_prompt_rendering.render_project_instructions(
        project.get("name") or "", project.get("instructions") or "",
        instructions_max=sessions.PROJECT_INSTRUCTIONS_MAX)
    files, links = project.get("files") or [], project.get("links") or []
    if chi_huong_dan or not (files or links):
        return instructions
    listed, preloaded = _liet_ke_tai_lieu(project.get("brain") or "brain", files, links)
    return instructions + main_attachment_rendering.render_project_assets(listed, preloaded)


def _project_has_rules(project_id: str) -> bool:
    """Whether `project_id` is a project with instructions.

    Such a turn must not take the fast path: its capsule carries no project block, so a rule like "start every
    answer with label X" would hold on one turn and not on the next."""
    if not project_id:
        return False
    try:
        instructions = (get_store().get_project(project_id) or {}).get("instructions") or ""
        return bool(instructions.strip())
    except Exception:  # noqa: BLE001 - a store error means "no known rules", not a failed turn
        return False


def _project_learned_block(project_id: str) -> str:
    """What Naota has learnt about this chat's project (notes, and what each attached document holds) plus the short
    invitation to keep learning; "" outside a project.

    Deliberately not part of `build_system_prompt`: the qualified native trial rebuilds that function's output from its
    own pinned readers (improvement_trial_dashboard.py), which know nothing of the two tables behind this block. Call
    sites append it next to `_khoi_coding`, like the GitHub block.

    The invitation follows the brain's "remember new things" switch; when it is off nothing new is learnt here either.
    """
    if not project_id:
        return ""
    try:
        project = get_store().get_project_full(project_id)
        if not project:
            return ""
        learning_on = memory_control.learning_enabled(_brain_memory_dir(project.get("brain") or "brain"))
        return project_context.render_learned_block(project, learning=learning_on)
    except Exception as exc:  # noqa: BLE001 - learnt context is a bonus, never a failed turn
        print(f"[project learned] {type(exc).__name__}: {exc}", file=sys.stderr)
        return ""


def _same_project_brain(brain, root: str) -> bool:
    """Whether a stored brain name points at the brain at `root` (project_match). A brain whose folder is gone
    belongs to nobody."""
    try:
        resolved = _project_brain_root(str(brain or "brain"))
    except Exception:  # noqa: BLE001
        return False
    return resolved == root


def _project_brain_root(brain: str) -> str:
    """Canonical root of the brain a project or tool call names, used to decide whose project it is.

    Raises when the folder no longer exists. `_brain_root` would fall back to the default brain, which suits reading a
    file but not ownership: a deleted brain's project would pass as the default brain's own."""
    name = (brain or "").strip()
    if name not in ("", "brain") and not os.path.isdir(name):
        raise ValueError("brain folder is gone")
    return str(Path(_brain_root(name)).resolve())


def _project_agent_find(root: str, ref: str):
    """(slug, name) of the brain's assistant named by slug or display name, or None."""
    wanted = (ref or "").strip()
    if not wanted:
        return None
    path = _agent_md_path(root, wanted)
    if path is not None:
        meta = _read_md(path)[0] or {}
        return path.stem, meta.get("name") or path.stem
    lowered = wanted.lower()
    same_name = [agent for agent in agents_index(root, kem_prompt=False)
                 if str(agent.get("name") or "").strip().lower() == lowered]
    if len(same_name) != 1:
        return None
    only = same_name[0]
    return only["slug"], only.get("name") or only["slug"]


def _project_agent_docs(root: str, slug: str) -> dict:
    path = _agent_md_path(root, slug)
    if path is None:
        return {"files": [], "links": []}
    return agent_assets.doc(_read_md(path)[0])


def _project_agent_edit(root: str, slug: str, change):
    """Apply `change(meta) -> (new meta, result)` to an assistant's file while holding the agent write lock. The file is
    rewritten only if the meta object changed. A ValueError from `change` (for example a full list) propagates."""
    with _AGENT_META_LOCK:
        path = _agent_md_path(root, slug)
        if path is None:
            raise ValueError("trợ lý không còn trong brain")
        meta, body = _read_md(path)
        updated, result = change(meta)
        if updated is not meta:
            _write_md(path, updated, body)
        return result


def _project_team_find(root: str, ref: str):
    """The brain's team named by id or by name (any case), or None."""
    wanted = (ref or "").strip()
    if not wanted or not _TEAM_API.exists():
        return None
    brain_id = _brain_key(root)
    store = _TEAM_API.teams()
    by_id = store.get(wanted)
    if by_id and by_id.get("brain_id") == brain_id:
        return by_id
    lowered = wanted.lower()
    same_name = [team for team in store.list_teams(brain_id, limit=200)
                 if str(team.get("name") or "").strip().lower() == lowered]
    return same_name[0] if len(same_name) == 1 else None


def _project_team_attach(team, raw: str) -> list:
    """Attach a file or folder to a team exactly as the team's own panel does (`_team_attach`): a file just dropped into a
    chat is copied into the team folder, a brain file stays where it is. ValueError outside the brain."""
    given = (raw or "").strip().replace("\\", "/")
    if not given:
        return []
    brain = team.get("brain_id") or "brain"
    asked = Path(given)
    if asked.is_absolute() and Path(STAGING).resolve() in asked.resolve().parents:
        target = asked.resolve()
    else:
        target = asked.resolve() if asked.is_absolute() else _safe_serve_path(brain, given)
        if Path(_brain_root(brain)).resolve() not in target.parents:
            raise ValueError(localefmt.chu("Chỉ gắn được file hay thư mục nằm trong brain của nhóm",
                                           "Only a file or folder inside the team's brain can be attached"))
    if not target.exists():
        return []
    return _team_attach(team, [{"path": str(target), "name": target.name}])


def _copy_dropped_file(brain: str, dropped: Path) -> Path:
    """Copy a file from the chat staging folder into the brain's sources folder (where the drawer's own upload goes)
    and return the copy. Asking again for the same file (a retry, a second turn) reuses the identical copy instead
    of piling up name_1, name_2."""
    folder = Path(_resolve_subfolder(_brain_root(brain), *_THU_MUC_LOGIC["sources"]))
    clean_name = _sanitize_filename(dropped.name)
    same = folder / clean_name
    if same.is_file() and filecmp.cmp(str(dropped), str(same), shallow=False):
        return same
    copy = Path(_unique_path(str(folder), clean_name))
    shutil.copy2(str(dropped), str(copy))
    return copy


def _project_attach_target(brain: str, raw: str):
    """(stored path, name, is_dir) for a path the MODEL passed to `naota_project op=add_file`, None when nothing is
    there; ValueError outside the allowed area.

    Paths arrive three ways: relative to the browse ceiling (what the drawer stores), relative to the brain root (what
    the model reads in chat), or absolute for a file the owner just dropped into the chat box. That staging folder is
    swept after a few days, so a dropped file is COPIED into the brain's sources first. Everything is stored relative
    to the browse ceiling.

    Narrower than the drawer by design: the drawer lets the OWNER attach anything under the ceiling (a whole drive on
    localhost), whereas this is the model acting on whatever it just read, so only files of the project's own brain
    are accepted.
    """
    given = (raw or "").strip().replace("\\", "/")
    if not given:
        return None
    ceiling = _files_root(brain)
    asked = Path(given)
    if not asked.is_absolute():
        target = _safe_serve_path(brain, given)
        if not target.exists():
            return None
    else:
        target = asked.resolve()
        if Path(STAGING).resolve() in target.parents:
            if not target.is_file():
                return None
            target = _copy_dropped_file(brain, target).resolve()
    inside_brain = Path(_brain_root(brain)).resolve() in target.parents
    under_ceiling = target == ceiling or ceiling in target.parents
    if not (inside_brain and under_ceiling):
        raise ValueError(localefmt.chu("Chỉ gắn được file hay thư mục nằm trong brain của project",
                                       "Only a file or folder inside the project's brain can be attached"))
    return _asset_target(brain, _files_rel(ceiling, target))


def _pinned_text(brain: str, item: dict):
    """The prepared text of one listed row: a pinned folder's tree, a pinned text file's head, or None."""
    path = item.get("path") or ""
    if not item.get("pinned"):
        return None
    if path.endswith("/"):
        return _folder_asset_text(brain, path)
    if os.path.splitext(path)[1].lower() not in PROJECT_GHIM_DUOI:
        return None
    try:
        # Reading goes through the serving ceiling, as it always has.
        content = _safe_serve_path(brain, path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    return main_attachment_rendering.PreparedAttachmentText(content[:PROJECT_GHIM_FILE_MAX], len(content))


def _liet_ke_tai_lieu(brain: str, files: list, links: list):
    """Read the pinned rows of a document list and hand them to the shared pure renderer, which owns the templates.

    Rows are read in their stored order, one by one, each failing on its own (duplicates and reads past the content
    budget included). Permissions and decoding stay here on the production path, outside the protected trial
    renderer.
    """
    prepared = [_pinned_text(brain, item) for item in files[:PROJECT_FILES_LIET_KE]]
    return main_attachment_rendering.render_attachment_lists(
        files, links, prepared, list_max=PROJECT_FILES_LIET_KE, allowed_suffixes=PROJECT_GHIM_DUOI,
        file_max=PROJECT_GHIM_FILE_MAX, total_max=PROJECT_GHIM_TONG_MAX)


def _folder_asset_text(brain: str, path: str):
    """What a PINNED folder puts in the prompt (2026-11-12): a short tree of its contents, so the model knows the files
    without listing the folder first. None when the folder is gone (the row then says it cannot be read). The tree is
    the one a team's working folder shows (team_docs.tree: two levels, capped)."""
    import team_docs
    try:
        folder = _safe_serve_path(brain, path)
        if not folder.is_dir():
            return None
        entries = team_docs.tree(str(folder))
    except Exception:  # noqa: BLE001 - an unreadable folder becomes a row saying so, never a failed turn
        return None
    if entries:
        summary = ("Thư mục này gồm (hai tầng đầu; mở file bên trong bằng tool đọc file khi cần):\n"
                   + "\n".join(entries))
    else:
        summary = "(thư mục đang trống)"
    return main_attachment_rendering.PreparedAttachmentText(summary[:PROJECT_GHIM_FILE_MAX], len(summary))


def _asset_target(brain: str, path: str):
    """(stored path, name, is_dir) of a brain file or folder about to be attached to a project, chat or agent, None
    when nothing is there; ValueError when the path leaves the allowed area (`_safe_path`).

    A folder is stored with ONE trailing "/" (2026-11-12, owner: "chọn được cả thư mục"); that slash is the whole
    marker, read by the prompt renderer and the dashboard, so no table or frontmatter key had to change. An empty
    path is refused because it resolves to the browse ceiling itself."""
    target = _safe_path(brain, path)
    rel = (path or "").strip().replace("\\", "/").strip("/")
    if rel and target.is_dir():
        return f"{rel}/", target.name, True
    if not target.is_file():
        return None
    return path, target.name, False


def _asset_missing():
    message = localefmt.chu("Không tìm thấy file hay thư mục này trong brain", "No such file or folder in this brain")
    return JSONResponse({"error": message}, status_code=404)


def _session_block(session_id: str) -> str:
    """The documents and links attached to THIS conversation, or "" when it has none.

    Sibling of `_project_block`, with the same token caps: a project covers every chat in its
    group, this covers a single chat. Without it the attach button would only be a list to look
    at: someone attaches a price list, asks right away, and Naota answers as if it saw nothing.
    Pinning loads the content, as it does for projects.
    """
    if not session_id:
        return ""
    try:
        store = get_store()
        row = store.get_session(session_id) or {}
        # Nothing to list for a chat the store does not know.
        files = store.list_session_files(session_id) if row else []
        links = store.list_session_links(session_id) if row else []
    except Exception:
        return ""
    if not (row and (files or links)):
        return ""
    listed, preloaded = _liet_ke_tai_lieu(row.get("brain") or "brain", files, links)
    return main_attachment_rendering.render_session_assets(listed, preloaded)


def _agent_assets_block(brain: str, meta: dict) -> str:
    """Documents and links attached to ONE assistant, appended to that assistant's own system prompt.

    The youngest sibling of `_project_block` and `_session_block`, with the same caps (all three use
    `_liet_ke_tai_lieu`). The scope is "every time this assistant works": its direct chat on the Partners page and
    every workflow step that calls it. It lives here rather than in build_system_prompt because an assistant has its
    own prompt and never goes through the owner's CLAUDE.md.
    """
    try:
        attached = agent_assets.doc(meta)
    except Exception:
        return ""
    files, links = attached["files"], attached["links"]
    if not (files or links):
        return ""
    listed, preloaded = _liet_ke_tai_lieu(brain, files, links)
    parts = []
    if listed:
        parts.append("\n# === TÀI LIỆU & LINK CỦA BẠN (your documents and links) ===\n"
                     "The owner attached these for this role, so you count as KNOWING WHERE they are. Still "
                     "a LIST, not the content: open a file with a file-reading tool when needed; do not "
                     "guess its content from its name. A link opens only if this turn has a web-browsing tool.\n"
                     + "\n".join(listed) + "\n")
    if preloaded:
        parts.append("\n# === NỘI DUNG FILE ĐÃ GHIM (pinned file content, preloaded: no need to open it again) ==="
                     + "".join(preloaded) + "\n")
    # 2026-11-13: one line per document on what it holds, so the right one is opened without opening them all.
    described, hidden = project_context.asset_lines(files, links)
    if described:
        parts.append("\nWhich document holds what (open one when you need the detail):\n" + "\n".join(described) + "\n")
        if hidden:
            parts.append(f"({hidden} more descriptions: naota_project op=get)\n")
    return "".join(parts)


def _naota_core_block(session_id: str) -> str:
    """Naota Core's role block when `session_id` is a Naota Core chat, else "". It closes with the name and style the
    person gave Naota Core in that chat's brain."""
    try:
        row = get_store().get_session(session_id) if session_id else None
    except Exception:
        row = None
    if not row or not naota_core.is_core_channel(row.get("channel")):
        return ""
    try:
        brain = str(row.get("brain") or "brain")
        root = _brain_root(brain)
        # Documents attached on its card come along, as the same block an agent receives.
        return naota_core.prompt_block(root) + _agent_assets_block(brain, naota_core.read_core(root)[0])
    except Exception as exc:  # noqa: BLE001 - a broken brain file must not break the turn
        print(f"[naota core block] {type(exc).__name__}: {exc}", file=sys.stderr)
        return naota_core.prompt_block()


# A stable prompt carries a pointer to the per-message header instead of the time itself. The wording lives in
# context_compiler (#1329) so the token-saving path writes exactly the same line.
_STABLE_CLOCK_NOTE = context_compiler.STABLE_CLOCK_NOTE


def _cold_reason(cold, rotated=False, lost=False) -> str:
    """Why a chat turn started cold, as recorded in `engine.first_output`.

    The engine only knows there was no thread to resume ("new_thread"). Main can tell which case it was: the old
    thread had vanished and the turn was retried ("thread_lost"), Naota rotated a long thread ("thread_rotated"), or
    the chat is brand new ("new_chat"). Any other engine reason (idle_expired, config_changed, evicted...) passes
    through unchanged."""
    if lost:
        return "thread_lost"
    reason = str(cold or "unknown")
    if reason != "new_thread":
        return reason
    return "thread_rotated" if rotated else "new_chat"


def _with_turn_context(cli, plan, prompt, sysprompt):
    """Return (prompt, system prompt) for a Claude Code turn with the plan's per-turn context placed where the model
    reads it (#1329).

    That context (conversation state, recalled memory, the chosen skill) changes with every message. Appended to the
    system prompt it forced every new chat to rewrite the whole cached block, so it now opens the FIRST message of a
    thread. A resumed thread already keeps its first turn's system prompt, so later turns never had this context;
    skipping it there stops the thread from growing every turn. A non-text prompt cannot carry it, and then it goes
    into that turn's system prompt as before rather than being lost."""
    if getattr(cli, "session_id", None):
        return prompt, sysprompt
    extra = getattr(plan, "turn_context", "")
    if not extra:
        return prompt, sysprompt
    if isinstance(prompt, str):
        return f"{extra}\n\n{prompt}", sysprompt
    widened = f"{sysprompt}\n\n{extra}"
    cli.system_prompt = widened
    return prompt, widened


def _lang_turn_text(message: str) -> str:
    """Only what the person typed, without the blocks Naota puts ahead of it, for language detection.

    2026-11-15: the dashboard's context blocks are Vietnamese ("[FILE ĐANG MỞ trong trình sửa của Naota: ...]",
    "[File đính kèm ...]", "[NGỮ CẢNH GIAO DIỆN: ...]"), and a single Vietnamese letter there made `lang.detect` call
    an English message Vietnamese, dragging the clock line, the skill list and the voice along. When stripping leaves
    nothing, the original is returned, so a message made only of a block reads as before.
    """
    original = str(message or "")
    stripped = original
    try:
        for _attempt in range(4):
            peeled = share_render.chu_nguoi_go(chat_recall.strip_block(stripped.lstrip()))
            if peeled == stripped:
                break
            stripped = peeled
    except Exception:  # noqa: BLE001 - detection then works on the raw text
        stripped = original
    return stripped or original


def _background_lang_decision():
    """`lang.resolve_background`: work follows the task's own language. Never raises; a broken setting means the
    same.

    Since 2026-11-15 Settings pins only the interface language; `ui_lang` just picks the language of the clock line
    and the skill list."""
    try:
        locale_cfg = (cfgmod.read_settings() or {}).get("locale") or {}
    except Exception:  # noqa: BLE001
        locale_cfg = {}
    return lang_mod.resolve_background(ui_lang=locale_cfg.get("ui_lang") or "")


def migrate_reply_lang_to_profile() -> str:
    """Move a reply language once pinned in Settings into the person's profile, one time only. Returns the moved
    language code, or "".

    The owner decided on 2026-11-15 that the language setting is for the interface only; the "Naota replies in"
    picker went away and nothing reads `locale.reply_lang` for replies any more. Whoever had pinned one still wants
    it, so it becomes a plain sentence in the profile the model reads each turn ("Always reply to me in English"),
    exactly where they would write it today. The setting returns to "auto" (improvement trials read that key, so it
    stays, set to "auto").
    """
    try:
        locale_cfg = (cfgmod.read_settings() or {}).get("locale") or {}
        code = lang_registry.reply_code(locale_cfg.get("reply_lang") or "")
        if not code:
            return ""
        sentence = f"Always reply to me in {lang_registry.reply_info(code).english}, whatever language I write in."
        profile = memory_control.read_profile()
        if sentence not in profile:
            memory_control.write_profile((profile + "\n" + sentence).strip())
        cfgmod.update_settings({"locale": {"reply_lang": "auto"}})
        print(f"[reply_lang] moved the pinned reply language ({code}) into the profile", file=sys.stderr)
        return code
    except Exception as exc:  # noqa: BLE001 - never block startup on this
        print(f"[reply_lang] migration skipped: {type(exc).__name__}: {exc}", file=sys.stderr)
        return ""


def _background_system_prompt(brain: str = "brain") -> str:
    """System prompt for work that has no chat turn: Kanban tasks, reminders, loops, learning (2026-11-15).

    These used to call `build_system_prompt(brain)` without a language, which means Vietnamese, so an English or
    Japanese owner received every background report in Vietnamese. They now follow the task's own language.
    """
    return build_system_prompt(brain, lang=_background_lang_decision())


def _usage_today_line(totals: dict, lang: str) -> str:
    """One bracketed line on today's token use, in Vietnamese only when the turn is Vietnamese."""
    tokens_in, tokens_out, turns = totals.get("in", 0), totals.get("out", 0), totals.get("turns", 0)
    if lang_registry.chuan_hoa(lang) == "vi":
        return (f"[Mức dùng hôm nay (Naota tự đo, không phải hạn mức gói): {tokens_in:,} token vào + "
                f"{tokens_out:,} token ra qua {turns} lượt. Chi tiết ở panel 'Mức dùng'.]")
    return (f"[Usage today (measured by Naota, not the plan's limit): {tokens_in:,} tokens in + "
            f"{tokens_out:,} tokens out over {turns} turns. Details in the 'Usage' panel.]")


def _turn_facts_header(brain: str, session_id: str, lang: str = "", first: bool = True) -> str:
    """Facts a stable system prompt leaves out, as short lines opening the user message.

    Every turn gets the send time and the dashboard session id (`web:<id>`, which `chat_id`/`owner_chat` need). Only
    the first turn of a Claude Code thread also gets the latest workflow run and today's usage: a resumed thread
    keeps its first system prompt, so those were frozen there anyway, and this keeps them as fresh without breaking
    the shared prompt cache. Never raises; a missing line must not break the turn.

    2026-11-15: the usage line is English unless the turn is Vietnamese, because it sits in the person's message and
    Vietnamese there pulled English chats toward Vietnamese.
    """
    header = []
    try:
        header.append(context_compiler.dong_ho_ngan(lang=lang))
    except Exception:  # noqa: BLE001
        pass
    if session_id:
        header.append(f"[Phiên chat: web:{session_id}]")
    if not first:
        return "\n".join(header)
    try:
        last_run = _dong_lan_chay_gan_nhat(brain)
        if last_run:
            header.append(f"[{last_run}]")
    except Exception:  # noqa: BLE001
        pass
    try:
        totals = usage_store.summary().get("today", {}).get("total", {})
        if totals.get("in") or totals.get("out"):
            header.append(_usage_today_line(totals, lang))
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(header)


SKILL_TURN_RECENT = 2          # earlier user messages that help rank skills for a short follow-up
SKILL_TURN_RECENT_CHARS = 600


def _recent_user_messages(message: str, history) -> list:
    """Up to SKILL_TURN_RECENT earlier user messages (newest first, clipped), without this turn's own message."""
    earlier = list(history or [])
    if earlier and str(earlier[-1].get("content") or "").strip() == message.strip():
        earlier.pop()
    picked = []
    for item in reversed(earlier):
        if len(picked) >= SKILL_TURN_RECENT:
            break
        content = item.get("content")
        if item.get("role") == "user" and isinstance(content, str) and content.strip():
            picked.append(_lang_turn_text(content)[:SKILL_TURN_RECENT_CHARS])
    return picked


def _skill_turn_head(brain: str, session_id: str, message, history=None, *, exclude=(),
                     overlays: bool = False) -> str:
    """Skills that may fit this owner turn, with their full descriptions, to open the message the engine receives
    (skill_finder). "" for an empty message, when nothing fits well enough, or on any error.

    They go at the head of the MESSAGE, never into the system prompt, which is cached (and on Claude Code and Codex
    stays on the thread from its first turn) while suggestions change every turn. `history` holds the session's
    stored messages, ending with this turn's; earlier user messages help a short follow-up ("ok, làm tiếp đi").
    `exclude` names a skill whose body the turn already carries (Phase 8). `overlays` applies the owner's routing
    descriptions (improvement_routing), on API engines only, like the router."""
    try:
        if not (isinstance(message, str) and message.strip()):
            return ""
        typed = _lang_turn_text(message)
        recent = _recent_user_messages(message, history)
        root = _brain_root(brain)
        descriptions = None
        if overlays:
            try:
                import improvement_routing
                descriptions = improvement_routing.main_chat_descriptions(root) or None
            except Exception:  # noqa: BLE001 - overlays never block a suggestion
                descriptions = None
        sid = session_id or ""
        found = skill_finder.suggest(root, typed, recent, sid, exclude=exclude, descriptions=descriptions)
        skill_finder.note_suggested(root, sid, [hit.slug for hit in found], typed)
        return skill_finder.render_suggestions(found)
    except Exception as exc:  # noqa: BLE001 - suggestions never break a chat turn
        print(f"[skill_finder] turn head: {type(exc).__name__}: {exc}", file=sys.stderr)
        return ""


def _plan_loaded_skill(plan) -> tuple:
    """The skill a Phase 8 plan already loaded in full this turn, as an `exclude` tuple for the suggestions."""
    try:
        if plan is None or getattr(plan, "action", "") != "use" or not getattr(plan, "skill_applied", False):
            return ()
        status = (getattr(plan, "feature_status", None) or {}).get("skill") or {}
        if status.get("reason") == "selected" and status.get("slug"):
            return (str(status["slug"]),)
    except Exception:  # noqa: BLE001
        pass
    return ()


def _read_memory_index(brain: str) -> str:
    """The brain's MEMORY.md, or "" when it is missing or unreadable."""
    index_file = _brain_memory_dir(brain) / "MEMORY.md"
    try:
        return index_file.read_text(encoding="utf-8") if index_file.exists() else ""
    except Exception:
        return ""


def _append_optional(prompt: str, build, *args) -> str:
    """prompt + build(*args), or prompt unchanged when that block fails to build."""
    try:
        return prompt + build(*args)
    except Exception:
        return prompt


def build_system_prompt(brain: str = "brain", include_memory: bool = True,
                        include_skills: bool = True,
                        lang: "lang_mod.LangDecision | str | None" = None,
                        project_id: str = "", session_id: str = "", stable: bool = False) -> str:
    """CLAUDE.md plus the chosen brain's MEMORY.md and the other prompt blocks, so Naota always has its context.

    `stable` drops whatever changes between turns (the clock, today's usage, the latest workflow run) so the text is
    byte-identical across new chats of one brain. The Claude Code lane sends it as ONE cached block, and a single
    changed character made each new chat rewrite about 40k tokens of cache; those facts travel in
    `_turn_facts_header` instead.

    `project_id` adds the project's own instructions and file list (`_project_block`); `session_id` adds the
    documents and links attached to that very conversation (`_session_block`)."""
    prompt = CLAUDE_MD_PATH.read_text(encoding="utf-8") if CLAUDE_MD_PATH.exists() else ""
    # The language is settled first: the language block at the end needs it, and so does the skill list in the
    # middle, whose descriptions are matched against what the person just typed and route best in the same language.
    decided = lang if isinstance(lang, lang_mod.LangDecision) else None
    lang_code = (decided.lang if decided else lang_registry.chuan_hoa(lang or "")) or lang_registry.MAC_DINH
    memory = _read_memory_index(brain)
    # 0.188.0: the person's profile (shared by every brain) goes BEFORE the brain's memory, which wins on conflicts.
    # #1349: independent of `include_memory`. Token-saving levels build without the memory index to recall memories
    # selectively, and the profile used to vanish with it, so a rule saved on the Profile page only reached the model
    # with saving off. It is a behaviour contract (4,000 characters at most), like project instructions.
    prompt += memory_control.profile_block()
    if include_memory and memory.strip():
        prompt += main_prompt_rendering.render_memory_block(memory, memory_cap=MEMORY_INDEX_MAX)
    if not memory_control.learning_enabled(_brain_memory_dir(brain)):
        prompt += memory_control.LEARNING_OFF_NOTE
    # Project instructions are rules of conduct, so they sit with CLAUDE.md and memory, before the technical paths.
    # The session's own documents follow: same kind of content, narrower scope, closer to the question.
    if project_id:
        prompt = _append_optional(prompt, _project_block, project_id)
    if session_id:
        prompt = _append_optional(prompt, _session_block, session_id)
        prompt += _naota_core_block(session_id)
    root = _brain_root(brain)
    system_sync.ensure_synced(root)   # every brain gets the system skills and loops (once per process, cheap)
    try:
        # Mirror skills/ into .claude/skills so Claude forks with cwd=brain (workflow, loop, learn, lint) load a skill
        # written mid-session natively; a stat-only signature skips unchanged trees (system_sync._mirror_signature).
        # Deliberately NOT tied to include_skills: that flag only decides whether the router TEXT goes into the
        # prompt, while the mirror is a disk side effect Claude Code and Codex rely on to find skills. Tying them made
        # token saving on Claude Code silently switch its native skills off.
        system_sync.mirror_skills(root)
    except Exception:
        pass
    # Paths of the agentic layer, so Naota can create agents, workflows and loops from chat.
    prompt += main_prompt_rendering.render_agentic_paths(
        root, _agents_dir(brain), _workflows_dir(brain), Path(root) / "Naota" / "loops", _skills_dir(brain))
    # Resonance (M2): only a turn whose agent has it switched on gets this line and sees naota_goal (A1: decided by
    # the turn's agent from the host's turn context, not the old brain switch; ordinary chats never get it). CLAUDE.md
    # has no character budget left, so brains without the feature must not grow by a single word. How the tool is
    # found depends on the engine: when Claude builds the in-process "naota-plugins" server the hub is told to drop
    # plugins (X-Naota-No-Plugins) and naota_goal arrives as mcp__naota-plugins__, possibly deferred behind
    # ToolSearch (not verified), hence "search for it if not loaded". The four-kinds-of-work boundary lives only here
    # and in naota_goal's description; naota_task's description stays as it was for brains without the feature.
    if _resonance_turn_enabled(root):
        prompt += "\n- " + _RESONANCE_GOAL_HINT
    # One scan of the skill tree serves both blocks below (scanning and parsing YAML twice cost ~18ms per turn on a
    # 30-skill brain); None lets each block scan by itself. It runs even when the router is left out: the
    # capabilities block only counts skills and names groups, and an empty list would make Naota claim it has no
    # skills and go recreate existing ones.
    try:
        skills = skill_router.list_skills(root, lang_code)
    except Exception:
        skills = None
    # Live capability index, so every engine knows what Naota has.
    prompt = _append_optional(prompt, lambda: _naota_capability_summary(brain, skills, with_last_run=not stable))
    if include_skills:
        try:
            prompt += _skill_router_block(brain, root, skills)   # multi-engine router: the skills and how to call one
        except Exception:
            pass
    # The language block and the clock close the prompt, right where the model starts writing: rules drift less the
    # closer they are, and weekday names follow the language. The clock line is the same one as the saving path's
    # capsule (context_compiler.dong_ho), since models have no clock and not every path offers `naota_now`.
    clock = _STABLE_CLOCK_NOTE if stable else context_compiler.dong_ho(lang=lang_code)
    language = lang_mod.khoi_ngon_ngu(decided or lang_mod.LangDecision(lang_code, "default", 1.0, True))
    prompt += main_prompt_rendering.render_clock_language(clock, language)
    if stable:
        return prompt   # usage travels in _turn_facts_header
    try:
        # One usage line, so Naota can answer "how many tokens did we use" (details in the Usage panel).
        prompt += main_prompt_rendering.render_usage_block(usage_store.summary().get("today", {}).get("total", {}))
    except Exception:
        pass
    return prompt


# A block of the system prompt starts with a `# === NAME ===` line. The breakdown below splits on those headings
# themselves rather than on a list of known blocks: such a list goes stale the day someone adds a block, and the
# new block would then be silently counted inside the one before it.
_RE_TIEU_DE_KHOI = re.compile(r"^# === (.+?) ===[ \t]*$", re.M)


def do_phan_bo_prompt(brain: str = "brain") -> dict:
    """How many characters every chat turn carries in its system prompt, and which block they sit in.

    The prompt goes with every turn of every model, yet it is assembled in about ten places in this file, so nobody
    sees the total. When a turn is slow or a provider rejects it for size, the first question is "what is biggest";
    guesses usually blame the kernel (CLAUDE.md) and forget the channel block, which costs about a quarter.

    The real prompt is measured (build_system_prompt plus the dashboard channel block) instead of adding up
    estimates that drift without warning. Only counts are returned, never text: the prompt holds machine paths,
    brain names and the owner's memory index.
    """
    try:
        prompt = build_system_prompt(brain)
    except Exception as exc:   # noqa: BLE001 - one broken brain must not break the diagnostics page
        return {"loi": type(exc).__name__}
    try:
        prompt += channel_context.build_channel_block("dashboard", brain_root=_brain_root(brain))
    except Exception:
        pass

    total = len(prompt)
    starts = [(hit.start(), hit.group(1).strip()) for hit in _RE_TIEU_DE_KHOI.finditer(prompt)]
    # Whatever comes before the first heading is the kernel (CLAUDE.md): every added block opens with a heading.
    # It is reported on its own because only the kernel has a ceiling.
    kernel_len = starts[0][0] if starts else total
    ends = [pos for pos, _name in starts[1:]] + [total]
    blocks = [{"ten": name, "ky_tu": end - pos} for (pos, name), end in zip(starts, ends)]
    blocks.sort(key=lambda block: -block["ky_tu"])
    for block in blocks:
        block["phan_tram"] = round(block["ky_tu"] * 100.0 / max(1, total), 1)
    return {
        "tong_ky_tu": total,
        # About 3.5 characters per token for mixed Vietnamese and English, the ruler of test_prompt_budget.py.
        "tong_token_uoc": int(total / 3.5),
        "nhan_ky_tu": kernel_len,
        "tran_nhan": PROMPT_KERNEL_MAX_CHARS,
        "nhan_con_lai": PROMPT_KERNEL_MAX_CHARS - kernel_len,
        "khoi": blocks,
        # What this measurement leaves out, so nobody takes the total for the whole cost of a turn. On a brain with
        # many MCPs the tool schemas alone outweigh this table.
        "chua_ke": ["schema tool (MCP Hub)", "lịch sử hội thoại", "câu hỏi của lượt này",
                    "khối tài liệu project/session (chỉ có khi hội thoại nằm trong project)"],
    }


def build_adaptive_source_prompt(
    brain: str = "brain",
    include_memory: bool = False,
    include_skills: bool = False,
    *,
    routing_overlays: bool = False,
) -> str:
    """The slim Phase 8 base prompt. Identity, safety and output contracts are already supplied by
    the Context Compiler.

    Only the sources still waiting for their canary are put back here. CLAUDE.md is left out on
    purpose: wrapping it would leave lazily loaded memory and skills saving little on turn one.
    """

    def memory_fallback():
        try:
            index_path = _brain_memory_dir(brain) / "MEMORY.md"
            index_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
        except OSError:
            index_text = ""
        return "# Memory fallback\n" + _fit_memory_index(index_text) if index_text.strip() else ""

    def skill_router_block():
        system_sync.ensure_synced(brain_root)
        system_sync.mirror_skills(brain_root)
        skills = skill_router.list_skills(brain_root)
        # M4: the owner's main-chat routing descriptions apply only when the caller says this turn
        # runs on an API engine; the CLI engines read .claude/skills by themselves.
        if routing_overlays:
            import improvement_routing

            described = improvement_routing.main_chat_descriptions(brain_root)
            skills = improvement_routing.with_descriptions(skills, described)
        return _skill_router_block(brain, brain_root, skills)

    brain_root = _brain_root(brain)
    loop_folder = Path(brain_root) / "Naota" / "loops"
    file_map = (
        f"Agent files: {_agents_dir(brain)}/<slug>.md; "
        f"workflow files: {_workflows_dir(brain)}/<slug>.md; "
        f"loop files: {loop_folder}/<slug>.md; "
        f"skill files: {_skills_dir(brain)}/<slug>/SKILL.md."
    )
    parts = [
        "# Naota adaptive source contract",
        "Brain root: " + str(brain_root),
        "The MCP Hub and the tool gateway are the source of live capabilities. Call only the "
        "tools provided; never invent tools, live data or action results.",
        file_map,
        # #1349: the owner's profile is always included whatever include_memory says (same as
        # build_system_prompt), and before the memory fallback so it wins on any conflict.
        memory_control.profile_block().strip(),
    ]
    if include_memory:
        parts.append(memory_fallback())
    if include_skills:
        with contextlib.suppress(Exception):
            # Any failure here is noted by the Phase 8 status for the caller; a chat with an
            # empty skill router is better than a chat that breaks.
            parts.append(skill_router_block())
    return "\n\n".join(part for part in parts if str(part).strip())


# Secret redaction lives in secret_redact.py (shared with the API engines' terminal).
from secret_redact import redact_secrets as _redact_secrets  # noqa: E402

# Size cap per message in the conversation log. conversations/*.md is what learning re-reads and it is committed to
# git, so one pasted source or a long report would bloat the log, the learning token bill and the repo. The start
# and the end are kept (enough context to learn from), the middle is dropped with a note of how much.
_LOG_MSG_MAX_CHARS = 4000
_LOG_HEAD_CHARS = 2800
_LOG_TAIL_CHARS = 1000


def _clip_for_log(text: str, max_chars: int = _LOG_MSG_MAX_CHARS) -> str:
    if not text or len(text) <= max_chars:
        return text
    dropped = len(text) - _LOG_HEAD_CHARS - _LOG_TAIL_CHARS
    note = (f"\n\n[… cắt {dropped} ký tự giữa - giữ {_LOG_HEAD_CHARS} đầu + "
            f"{_LOG_TAIL_CHARS} cuối / tổng {len(text)} …]\n\n")
    return text[:_LOG_HEAD_CHARS] + note + text[-_LOG_TAIL_CHARS:]


def log_conversation(brain: str, user_msg: str, naota_msg: str):
    """Append one exchange to the day's conversation log of the brain's memory (raw material for learning)."""
    try:
        stamp = localefmt.now()
        said = _clip_for_log(_redact_secrets(user_msg))
        answered = _clip_for_log(_redact_secrets(naota_msg))
        day_file = _brain_memory_dir(brain) / "conversations" / f"{stamp.strftime('%Y-%m-%d')}.md"
        with open(day_file, "a", encoding="utf-8") as out:
            out.write(f"\n## {stamp.strftime('%H:%M')}\n**Bạn:** {said}\n\n**Naota:** {answered}\n")
    except Exception as exc:
        print(f"[memory log error] {exc}", file=sys.stderr)


PROJECT_ROOT = Path(__file__).parent.parent
# Where the Claude CLI runs: the project root by default, so it sees CLAUDE.md and globally installed MCPs.
CLAUDE_CWD = os.getenv("CLAUDE_CWD", str(PROJECT_ROOT))
# Legacy single brain, read only by the migration.
BRAIN_PATH = os.getenv("BRAIN_PATH", str(PROJECT_ROOT / "brain"))
# Parent folder of every brain, one sub-folder per brain. Docker mounts /brains on its own (backed up with git,
# outside the /data state); a local install uses <project>/brains. The default brain is <BRAINS_DIR>/Brain Default.
# Configured through the environment; any brain can be chosen with `path:`.
BRAINS_DIR = os.getenv("BRAINS_DIR", str(PROJECT_ROOT / "brains"))
# Portable default: vault/ inside the repo, made on first run. Point OBSIDIAN_VAULT_PATH in .env at a real vault
# on a VPS or another machine.
OBSIDIAN_VAULT_PATH = os.getenv("OBSIDIAN_VAULT_PATH", str(PROJECT_ROOT / "vault"))
# Files attached in chat land here (sources for the Second Brain).
SOURCES_PATH = os.getenv("SOURCES_PATH", str(PROJECT_ROOT / "brain" / "01 - Sources"))

# A clean machine must not crash on a missing folder.
for _p in (BRAINS_DIR, OBSIDIAN_VAULT_PATH):
    try:
        Path(_p).mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


# ---- Static file fingerprints: catching "new server, old browser" -------------------------------------------------
# Real case: a fix for picking several files at once had shipped, yet the browser still ran the OLD sessions-ui.js
# while the label beside it was NEW. The i18n dictionary is fetched with `cache: no-cache`, the JS files carry
# `?v=<version>` with a one-year immutable cache, so any cache layer that ignores the query string freezes the JS
# for good, and nothing tells the user. Comparing version numbers is not enough (they matched here); the content
# itself has to be compared. The server hashes each file with crc32 and dashboard/freshness.js compares that with
# what the browser actually runs.
_ASSET_FP: dict = {}          # relative path -> {"khoa": cache key, "crc": "xxxxxxxx"}


def _asset_fp_one(rel: str) -> str:
    """crc32 of one static file under dashboard/, "" when it cannot be read.

    Cached per (mtime, size, minify switch), so repeated calls are cheap and a changed file is hashed again. The
    bytes hashed are the ones the server SENDS (tinh_gon's minified copy, crc via zlib.crc32 there), because
    freshness.js hashes what the browser received; hashing the disk file would flag every file as stale. A
    comment-only edit therefore does not force a reload."""
    try:
        path = DASHBOARD_PATH / rel
        st = path.stat()
        key = (st.st_mtime_ns, st.st_size, tinh_gon.bat())
        cached = _ASSET_FP.get(rel)
        if cached and cached["khoa"] == key:
            return cached["crc"]
        crc = tinh_gon.ban_phuc_vu(path, rel)[1]
        _ASSET_FP[rel] = {"khoa": key, "crc": crc}
        return crc
    except OSError:
        return ""


_STATIC_ASSET_RE = re.compile(r"/static/([\w./-]+\.(?:js|css))\?v=")


def _asset_fps(html: str) -> dict:
    """Map each .js/.css that index.html loads from /static/ to its crc32 (files that cannot be read are left out)."""
    fingerprints = {}
    for rel in sorted(set(_STATIC_ASSET_RE.findall(html))):
        crc = _asset_fp_one(rel)
        if crc:
            fingerprints[rel] = crc
    return fingerprints


def _read_index_html() -> str:
    return (DASHBOARD_PATH / "index.html").read_text(encoding="utf-8")


@app.get("/app-version")
async def app_version():
    """App version plus static fingerprints, polled by freshness.js. Cheap and offline, unlike /version (which asks
    GitHub with an 8-second timeout); keep the two separate."""
    try:
        html = _read_index_html()
    except OSError:
        html = ""
    fingerprints = await asyncio.to_thread(_asset_fps, html)
    return {"version": _app_version() or "0", "assets": fingerprints}


def _stamp_asset_keys(html: str, fps: dict, ver: str) -> str:
    """Rewrite each /static/ .js/.css URL's `?v=` to the file's fingerprint (see root()), or the app version when it
    has none."""
    def stamp(hit):
        return hit.group(1) + "?v=" + (fps.get(hit.group(2)) or ver)

    return re.sub(r'(/static/([\w./-]+\.(?:js|css)))\?v=[\w.]+', stamp, html)


def _warm_bundle() -> None:
    """Build the startup bundle exactly as root() will request it, so the first page load finds it ready
    (static_bundle.py)."""
    html = _read_index_html()
    stamped = _stamp_asset_keys(html, _asset_fps(html), _app_version() or "0")
    static_bundle.apply(stamped, DASHBOARD_PATH)


@app.get("/")
async def root():
    html = _read_index_html()
    ver = _app_version() or "0"
    # Fingerprints first: they are found through `?v=`, which the stamping below rewrites. Worker thread, because the
    # first call after start minifies every file (a few seconds on a one-core VPS).
    fps = await asyncio.to_thread(_asset_fps, html)
    # Cache keys per file fingerprint, not per app version. With one shared `?v=<version>` (and the one-year
    # immutable header of the static middleware) every release made browsers fetch all ~42 assets again, which
    # users felt as "slow after updating"; now only files that really changed get a new URL. The version is the
    # fallback for files that cannot be hashed: a cache miss beats serving stale code. (Before that, hand-typed
    # ?v=NN numbers were forgotten for dozens of releases and console.js stayed frozen in caches.)
    html = _stamp_asset_keys(html, fps, ver)
    # About 110 startup scripts go out as one bundle (static_bundle.py); naota-fresh then lists the bundle instead of
    # the files inside it, so freshness.js checks exactly what the browser ran.
    html, swap = await asyncio.to_thread(static_bundle.apply, html, DASHBOARD_PATH)
    if swap:
        fps = {path: crc for path, crc in {**fps, **swap}.items() if crc}
    # /brand-logo is not under /static, so it is keyed here. Its key carries the version and the logo file's time:
    # a new default logo or an uploaded one gets a new URL, and the long cache of /brand-logo?v=... means a reload on
    # a shaky network no longer shows a broken logo. (The hand-typed number it replaced sat at 5 for dozens of
    # releases.)
    html = re.sub(r'/brand-logo(?:\?v=[\w.]+)?(?=")', "/brand-logo?v=" + _logo_stamp(ver), html)
    # The mascot's picture as tab icon (dashboard.pet.image + favicon) is set in the page itself, so it shows from
    # the first paint and on the login screen, not only once pet.js has run.
    pet_icon = _pet_icon_file()
    if pet_icon is not None:
        html = re.sub(r'(<link rel="(?:icon|apple-touch-icon)" href=")/brand-logo\?v=[\w.]+',
                      lambda hit: hit.group(1) + "/pet-icon?v=" + pet_icon.stem, html)
    # Operator theme (STATE_DIR/branding/theme.css): kept outside the code tree, so it survives updates.
    html = _inject_brand_theme(html)
    # Version and fingerprints are embedded in the page itself. index.html is never cached, so this block is always
    # right even when every script around it is stale, and that is what lets freshness.js notice. `up` is the
    # server's age in seconds: the start-up screen warns that a fresh restart can take a little longer.
    fresh = {"version": ver, "assets": fps, "up": int(time.time() - _PROCESS_STARTED)}
    fresh_tag = ('<script id="naota-fresh" type="application/json">'
                 + json.dumps(fresh, ensure_ascii=False) + "</script>\n</head>")
    html = html.replace("</head>", fresh_tag, 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


async def _stop_web_chat(session_id: str) -> "str | None":
    """Stop one web chat (the dashboard's stopCurrent: the Stop button, /stop, a voice barge-in). The page sends it
    over the socket and over HTTP, so the second call simply finds nothing left.

    What it cancels:
    - the running turn, marked as stopped, so messages typed during it do not start a turn of their own later
      (`_start_steer_turn`), the way /stop on Telegram or Zalo drops the queue;
    - this chat's pending naota_job op=then step and the follow-up of a background job started in the stopped turn
      (tien_trinh_nen.drop_stopped_followups). Jobs of earlier turns, follow-up turns already queued and GitHub fix
      rounds stay: Stop ends this turn, not the background work;
    - a pending re-run after a quota reset, announced with the `resume` event a new message sends, so the
      "will re-run at HH:MM" card goes away.

    Returns the stopped turn's tag (for killing its engine processes), or None when nothing was running."""
    sid = str(session_id or "").strip()
    if not sid:
        return None
    running = _CHAT_RUNTIME.get_job(sid)
    tag = _CHAT_RUNTIME.cancel_session(sid)
    started = running.started if running else None
    tien_trinh_nen.drop_stopped_followups(f"{WEB_CHAT_PREFIX}{sid}", since=started)
    if limit_resume.REGISTRY.cancel(sid):
        await _CHAT_RUNTIME.publish({"type": "resume", "session_id": sid, "state": "cancelled", "reason": "stopped"})
    return tag


@app.post("/stop")
async def stop(payload: dict = Body(None)):
    """The Stop button: end the running CHAT command, never metrics or background loops.

    {"session_id": ...} is preferred and stops exactly that job, even one owned by an old web connection.
    {"tag": "chat:..."} is still accepted for older clients; with neither, the whole "chat" family is stopped."""
    body = payload or {}
    session_id = str(body.get("session_id") or "").strip()
    if session_id:
        job_tag = await _stop_web_chat(session_id)
        if not job_tag:
            return {"ok": True, "cancelled": 0}
        return {"ok": True, "cancelled": max(1, cancel_all(job_tag))}
    # Only chat-family tags: this endpoint must not become a way to kill background loops or workflows.
    requested = str(body.get("tag") or "").strip()
    family = requested if requested.startswith("chat:") else "chat"
    cancelled_jobs = _CHAT_RUNTIME.cancel_matching(family)
    killed = cancel_all(family)
    if cancelled_jobs:
        killed = max(killed, len(cancelled_jobs))
    return {"ok": True, "cancelled": killed}


# ---- Sign-in: a single owner account, set on first use so a server on the Internet is not left open ---------------
_TRUTHY_ENV = ("1", "true", "yes", "on")


def _session_cookie(resp, token, request=None, remember=True):
    """Attach the `naota_session` cookie. remember=False ("Keep me signed in" unticked) sends no max_age, so the
    browser forgets it on close; the server-side half is config._SHORT_SESSION_IDLE.

    Secure is off unless HTTPS is certain end to end. X-Forwarded-Proto is never trusted for it: some proxies
    (Hostinger's http://host/PORT/ paths) serve plain HTTP, the browser would never send a Secure cookie back, and
    the owner would loop on the sign-in page. Two things switch it on: NAOTA_SECURE_COOKIE=1, or a request whose Host
    is the configured custom domain (that traffic only arrives through Caddy's on-demand TLS)."""
    secure = os.getenv("NAOTA_SECURE_COOKIE", "").strip().lower() in _TRUTHY_ENV
    if request is not None and not secure:
        try:
            req_host = (request.headers.get("host", "") or "").split(":")[0].strip().lower()
            domain = (cfgmod.read_settings().get("domain", {}) or {}).get("custom", "").strip().lower()
            secure = bool(domain) and req_host == domain
        except Exception:
            pass
    lifetime = 30 * 86400 if remember else None
    resp.set_cookie("naota_session", token, httponly=True, samesite="lax",
                    secure=secure, max_age=lifetime, path="/")
    return resp


def _sec(request, event: str, **kw) -> None:
    """Write one security_log entry, tagged with the caller's address and browser."""
    try:
        addr, agent = security_log.request_meta(request)
        security_log.record(event, ip=addr, ua=agent, **kw)
    except Exception as exc:  # noqa: BLE001
        print(f"[security_log] {event}: {type(exc).__name__}: {exc}", file=sys.stderr)


def _new_login_session(request, user: str = "", how: str = "", remember: bool = True) -> str:
    """Open a session after a successful sign-in and log the device; a network never seen before raises an alert."""
    addr, agent = security_log.request_meta(request)
    token = cfgmod.new_session(addr, agent, remember=remember)
    try:
        event = "login_new_network" if security_log.note_login_network(addr) else "login_ok"
        security_log.record(event, ip=addr, ua=agent, user=user, detail=how)
    except Exception as exc:  # noqa: BLE001
        print(f"[security_log] login: {type(exc).__name__}: {exc}", file=sys.stderr)
    return token


def _env_bat(ten: str) -> bool:
    """True when an environment flag is set to 1/true/yes/on. Only used for UI hints, never as a guard."""
    return (os.getenv(ten, "") or "").strip().lower() in _TRUTHY_ENV


def _settings_with_env_admin():
    """Current settings, after restoring the admin account from the environment when no password is on file."""
    cfg = cfgmod.read_settings()
    if not cfgmod.auth_enabled(cfg) and cfgmod.restore_admin_from_env():
        cfg = cfgmod.read_settings()
    return cfg


def _auth_error(status: int, vi: str, en: str, **extra):
    """A JSON refusal `{"ok": False, ...extra, "error": <localised text>}` with the given status."""
    return JSONResponse({"ok": False, **extra, "error": localefmt.chu(vi, en)}, status_code=status)


def _too_many_attempts():
    return _auth_error(429, "Quá nhiều lần sai - thử lại sau ít phút.",
                       "Too many failed attempts - try again in a few minutes.")


def _wrong_current_password():
    return _auth_error(401, "Sai mật khẩu hiện tại.", "Wrong current password.")


def _password_too_short():
    return _auth_error(400, "Mật khẩu tối thiểu 8 ký tự", "Password must be at least 8 characters")


@app.get("/auth/status")
async def auth_status(request: Request):
    settings = _settings_with_env_admin()
    has_password = cfgmod.auth_enabled(settings)
    forced = cfgmod.require_login()
    # Signed in means a real session, or a local install that neither forces login nor has a password yet.
    authed = cfgmod.valid_session(request.cookies.get("naota_session", "")) or not (has_password or forced)
    two_factor = cfgmod.totp_enabled(settings)
    return {
        "needs_setup": not has_password,
        "auth_required": has_password or forced,
        "require_login": forced,
        "authed": authed,
        # The password vanished after an owner existed: the account form is closed here (see auth_setup), so the
        # dashboard shows sign-in with the way back rather than a form that can only refuse.
        "setup_locked": not has_password and cfgmod.setup_locked(settings) and not _on_this_machine(request),
        # Revealing 2FA is deliberate: the sign-in page must know whether to ask for a code, and anyone learns it
        # after one password attempt anyway. Recovery codes left are only told to a signed-in owner.
        "totp_enabled": two_factor,
        # 2FA is on in the file but its secret cannot be decrypted (lost or changed .secret_key). Same reasoning;
        # the owner must see it at once instead of thinking 2FA quietly switched itself off.
        "totp_broken": cfgmod.totp_hong(settings),
        "totp_recovery_left": cfgmod.totp_recovery_left(settings) if authed else None,
        # install.sh may write NAOTA_SETUP_2FA=1 when the installer chose 2FA: a hint to open that screen, no more.
        "totp_suggested": _env_bat("NAOTA_SETUP_2FA") and not two_factor,
        "username": settings.get("auth", {}).get("username", "") if authed else "",
    }


@app.post("/auth/setup")
async def auth_setup(request: Request, username: str = Form(...), password: str = Form(...),
                     setup_token: str = Form("")):
    settings = _settings_with_env_admin()
    if cfgmod.auth_enabled(settings):
        return _auth_error(400, "Đã có tài khoản - hãy đăng nhập.", "An account already exists - please sign in.")
    owner = username.strip() or "admin"
    # Happened twice in real use: the password disappeared from settings.json, this public form then looked like a
    # fresh install, and a stranger made an account through Cloudflare. After an owner has existed, only a browser
    # on the machine itself (no tunnel or proxy hop) may make the next one, or any device for 24 hours after the
    # owner ran tools/reset_auth.py. A set NAOTA_ADMIN_PASSWORD has already restored the account above.
    if cfgmod.setup_locked(settings) and not _on_this_machine(request):
        _sec(request, "setup_blocked", user=(username or "").strip()[:80],
             detail="no password on file but an owner account existed; the form only opens on the machine itself")
        return _auth_error(
            403,
            "Máy này đã có chủ nhưng mật khẩu đang bị mất, nên không tạo tài khoản mới từ đây được. Chủ máy lấy lại "
            "quyền bằng một trong hai cách: đặt NAOTA_ADMIN_PASSWORD (Environment của VPS hoặc tệp .env) rồi khởi "
            "động lại Naota, hoặc chạy python tools/reset_auth.py trên máy chủ rồi đặt mật khẩu mới trong vòng 24 "
            "giờ.",
            "This Naota already has an owner but the password is missing, so a new account cannot be created from here. "
            "The owner gets back in either way: set NAOTA_ADMIN_PASSWORD (the VPS Environment or the .env file) and "
            "restart Naota, or run python tools/reset_auth.py on the server and set a new password within 24 hours.",
            setup_locked=True)
    # The first account needs only a name and password (the old setup code is gone; 2FA is the next layer).
    # `setup_token` is still accepted and ignored so older clients do not break.
    password = cfgmod.clean_password(password)
    if len(password) < 8:
        return _password_too_short()
    pw_hash, salt = cfgmod.hash_password(password)
    # A 2FA block kept by /auth/disable comes back into force with the new password.
    settings["auth"] = {**cfgmod.kept_totp(settings), "username": owner, "password_hash": pw_hash, "salt": salt}
    cfgmod.write_settings(settings)
    cfgmod.clear_setup_reopen()
    _sec(request, "setup", user=owner)
    token = _new_login_session(request, owner, "setup")
    return _session_cookie(JSONResponse({"ok": True}), token, request)


# Brute-force brake on sign-in: failures are counted per address, which is locked for a while after too many.
_LOGIN_FAILS = {}        # address -> [failures so far, locked until (epoch seconds)]
_LOGIN_MAX_FAILS = 8
_LOGIN_LOCK_SEC = 300


def _login_locked(visitor):
    record = _LOGIN_FAILS.get(visitor)
    return bool(record) and record[1] > time.time()


def _login_fail(visitor):
    count, until = _LOGIN_FAILS.get(visitor) or [0, 0.0]
    count += 1
    if count >= _LOGIN_MAX_FAILS:
        count, until = 0, time.time() + _LOGIN_LOCK_SEC
    _LOGIN_FAILS[visitor] = [count, until]


def _check_second_factor(settings, code: str):
    """Check a 6-digit code, then a recovery code. Returns "totp", "recovery" or None for a wrong code."""
    step = totp.kiem(cfgmod.totp_secret(settings), code, buoc_da_dung=cfgmod.totp_last_step(settings))
    if step is not None:
        cfgmod.totp_ghi_buoc(step)
        return "totp"
    if cfgmod.totp_dung_ma_khoi_phuc(code):
        return "recovery"
    return None


@app.post("/auth/login")
async def auth_login(request: Request, username: str = Form(...), password: str = Form(...),
                     code: str = Form(""), remember: str = Form("1")):
    """Sign in. `code` is only needed with 2FA on, and may be a 6-digit code or a recovery code.

    `remember` is the "Keep me signed in on this device" box: "0" makes a session that ends with the browser (see
    _session_cookie and config._SHORT_SESSION_IDLE); a missing value means "1", so older clients keep 30 days.

    The password is checked before the code on purpose: the other way round, the code box would tell someone without
    the password which accounts have 2FA.
    """
    # Counted per visitor as seen through Cloudflare and local proxies: counting per edge address let one stranger
    # guessing through an edge lock out the owner who came through the same edge.
    visitor = security_log.client_ip(request) or "?"
    if _login_locked(visitor):
        _sec(request, "login_locked", user=username)
        return _too_many_attempts()
    settings = _settings_with_env_admin()
    if not cfgmod.auth_enabled(settings):
        return {"ok": True, "note": localefmt.chu("auth chưa bật", "auth is not enabled")}
    name_ok = cfgmod.username_matches(username, settings)
    if not (name_ok and cfgmod.verify_password(password, settings)):
        _sec(request, "login_fail", user=username, detail="wrong password" if name_ok else "unknown username")
        _login_fail(visitor)
        await asyncio.sleep(0.5)   # slows online guessing down
        message = localefmt.chu("Sai tài khoản hoặc mật khẩu.", "Wrong username or password.")
        # On servers that set the account from the environment (Docker, Hostinger) a reset also renames the login to
        # NAOTA_ADMIN_USER (default "admin"), easy to miss if the account began under another name. The default is
        # in the public docs, so saying it gives nothing away.
        if isinstance((settings.get("auth") or {}).get("env_applied"), dict):
            message += " " + localefmt.chu(
                "Máy chủ này đặt tài khoản qua biến môi trường: tên đăng nhập là NAOTA_ADMIN_USER (mặc định admin), "
                "mật khẩu là NAOTA_ADMIN_PASSWORD của lần Redeploy gần nhất.",
                "This server sets the account from its environment: the username is NAOTA_ADMIN_USER (default admin) "
                "and the password is NAOTA_ADMIN_PASSWORD from the last redeploy.")
        return JSONResponse({"ok": False, "error": message}, status_code=401)
    # A broken 2FA key (on in the file, secret undecryptable) still asks for a code: failing closed, only hashed
    # recovery codes can pass. This branch once failed open, so 2FA vanished exactly when the owner trusted it.
    key_broken = cfgmod.totp_hong(settings)
    two_factor = key_broken or cfgmod.totp_enabled(settings)
    if two_factor:
        typed = (code or "").strip()
        if not typed:
            # needs_2fa makes the page show the code box. Not a failed attempt: nothing was typed yet, and counting
            # it would lock the owner out after opening the sign-in page a few times.
            if key_broken:
                return _auth_error(401, "Máy chủ không giải mã được khoá 2FA - nhập MÃ KHÔI PHỤC để vào.",
                                   "The server cannot decrypt the 2FA key - enter a RECOVERY CODE to sign in.",
                                   needs_2fa=True)
            return _auth_error(401, "Nhập mã xác thực 2 lớp.", "Enter your two-factor code.", needs_2fa=True)
        outcome = _check_second_factor(settings, typed)
        if outcome == "recovery":
            left = cfgmod.totp_recovery_left()
            print(f"[auth] đăng nhập bằng MÃ KHÔI PHỤC, còn {left} mã", file=sys.stderr)
            _sec(request, "login_recovery_code", user=username, detail=f"recovery codes left={left}")
        elif outcome is None:
            _sec(request, "login_2fa_fail", user=username)
            _login_fail(visitor)
            await asyncio.sleep(0.5)
            if key_broken:
                return _auth_error(
                    401,
                    "Khoá 2FA trên máy chủ không giải mã được (file .secret_key đổi/mất?) nên mã 6 số KHÔNG dùng được "
                    "- chỉ MÃ KHÔI PHỤC vào được. Mất cả mã khôi phục thì SSH vào server xoá khối auth.totp trong "
                    "settings.json.",
                    "The 2FA key on the server cannot be decrypted (was the .secret_key file changed or lost?), so "
                    "6-digit codes do NOT work - only a RECOVERY CODE gets you in. If the recovery codes are lost "
                    "too, SSH into the server and delete the auth.totp block in settings.json.",
                    needs_2fa=True)
            return _auth_error(401, "Mã xác thực không đúng hoặc đã dùng rồi.",
                               "The code is wrong or has already been used.", needs_2fa=True)
    _LOGIN_FAILS.pop(visitor, None)
    keep = str(remember or "").strip().lower() not in ("0", "false", "no", "off")
    token = _new_login_session(request, username.strip(), "password+2fa" if two_factor else "password", keep)
    return _session_cookie(JSONResponse({"ok": True}), token, request, remember=keep)


# ---- Two-factor sign-in: start / confirm / turn off ----
# Each of these needs a browser session; an API token is refused, as on /auth/tokens. Otherwise a leaked token could
# attach its holder's own 2FA and lock the owner out.
def _doi_phien_that(request: Request):
    """None when the caller has a real browser session (or the gate is off), else the 403 to return."""
    if not cfgmod.gate_active() or cfgmod.valid_session(request.cookies.get("naota_session", "")):
        return None
    return _auth_error(403, "Thao tác này phải đăng nhập bằng trình duyệt.",
                       "This action requires signing in from a browser.")


def _ten_hien_thi(cfg=None) -> str:
    """The person's name shown after the workspace in an Authenticator app ("NAOTA: <name>").

    USER_NAME wins because it is the name people give themselves; the login (`auth.username`) is usually "admin",
    which says nothing in a phone list of a dozen 2FA accounts. The placeholder values of USER_NAME are skipped.
    """
    if cfg is None:
        cfg = cfgmod.read_settings()
    chosen = (os.getenv("USER_NAME", "") or "").strip()
    if chosen and chosen.lower() not in ("bạn", "ban", "you", "user"):
        return chosen
    return (cfg.get("auth", {}) or {}).get("username") or "admin"


# A secret waiting for its first correct code lives only in memory: written to settings before the owner proved
# their app produces the right codes, a restart mid-way would leave a half-made secret there forever.
_TOTP_CHO = {}          # {"secret": str, "ts": float}
_TOTP_CHO_TTL = 15 * 60


@app.post("/auth/2fa/start")
async def auth_2fa_start(request: Request):
    """Make a fresh (not yet active) secret and its QR code; calling again discards the previous one."""
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if cfgmod.totp_enabled(settings):
        return _auth_error(400, "2FA đang bật rồi - tắt trước nếu muốn đổi.",
                           "2FA is already on - turn it off first to change it.")
    secret = totp.sinh_secret()
    _TOTP_CHO.clear()
    _TOTP_CHO.update(secret=secret, ts=time.time())
    link = totp.otpauth_uri(secret, _ten_hien_thi(settings), settings.get("workspace_name") or "NAOTA")
    return {"ok": True, "secret": secret, "uri": link, "qr_svg": totp.qr_svg(link)}


@app.post("/auth/2fa/enable")
async def auth_2fa_enable(request: Request, code: str = Form(...)):
    """Switch 2FA on once a correct code proves the app works. The recovery codes are returned this one time."""
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    pending = dict(_TOTP_CHO)
    expired = time.time() - float(pending.get("ts") or 0) > _TOTP_CHO_TTL
    if expired or not pending.get("secret"):
        return _auth_error(400, "Phiên bật 2FA đã hết hạn - bấm Bật lại.",
                           "The 2FA setup session expired - click Enable again.")
    step = totp.kiem(pending["secret"], code)
    if step is None:
        return _auth_error(400, "Mã không đúng. Kiểm tra giờ trên điện thoại rồi nhập mã đang hiện.",
                           "Wrong code. Check the time on your phone, then enter the code it shows now.")
    recovery = totp.sinh_ma_khoi_phuc()
    cfgmod.totp_set(secret=pending["secret"], enabled=True, recovery=recovery, last_step=step)
    _TOTP_CHO.clear()
    _sec(request, "2fa_enabled")
    return {"ok": True, "recovery": recovery}


@app.post("/auth/2fa/disable")
async def auth_2fa_disable(request: Request, password: str = Form(...), code: str = Form("")):
    """Turn 2FA off, which takes the password AND a correct code (or a recovery code).

    Both, because this lowers security: whoever borrows a machine with the dashboard open must not drop the second
    layer with one click.
    """
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if not cfgmod.totp_enabled(settings):
        return {"ok": True, "note": localefmt.chu("2FA vốn đã tắt", "2FA was already off")}
    if not cfgmod.verify_password(password, settings):
        return _auth_error(401, "Sai mật khẩu.", "Wrong password.")
    typed = (code or "").strip()
    step = totp.kiem(cfgmod.totp_secret(settings), typed, buoc_da_dung=cfgmod.totp_last_step(settings))
    if step is None and not cfgmod.totp_dung_ma_khoi_phuc(typed):
        return _auth_error(401, "Mã xác thực không đúng.", "Wrong verification code.")
    cfgmod.totp_tat()
    _sec(request, "2fa_disabled")
    return {"ok": True}


@app.post("/auth/2fa/recovery")
async def auth_2fa_recovery(request: Request, password: str = Form(...)):
    """Issue a new set of recovery codes; the old set stops working at once (for a lost sheet of paper)."""
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if not cfgmod.totp_enabled(settings):
        return _auth_error(400, "2FA chưa bật.", "2FA is not on.")
    if not cfgmod.verify_password(password, settings):
        return _auth_error(401, "Sai mật khẩu.", "Wrong password.")
    recovery = totp.sinh_ma_khoi_phuc()
    cfgmod.totp_set(secret=None, recovery=recovery)
    _sec(request, "2fa_recovery_regenerated")
    return {"ok": True, "recovery": recovery}


@app.post("/auth/password")
async def auth_password(request: Request, current_password: str = Form(""),
                        password: str = Form(""), username: str = Form("")):
    """Change the password and/or login name of the existing account.

    Not /auth/setup: that public route creates the first admin and must refuse once an account exists, or anyone
    finding the URL first could take the machine. The dashboard once posted password changes there, got that
    refusal, and Save silently did nothing.

    The current password is required even when signed in, as on /auth/2fa/disable: a borrowed session must not turn
    into "change the password and lock the owner out". An empty `password` changes only the login name, which is
    still a credential, so the current password is required for that too.
    """
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if not cfgmod.auth_enabled(settings):
        return _auth_error(400, "Chưa có tài khoản nào - đặt mật khẩu lần đầu đã.",
                           "No account yet - set the first password first.")
    if not cfgmod.verify_password(current_password, settings):
        await asyncio.sleep(0.5)   # same brake as /auth/login
        return _wrong_current_password()
    new_name = (username or "").strip()
    password = cfgmod.clean_password(password)
    if password and len(password) < 8:
        return _password_too_short()
    if not (password or new_name):
        return _auth_error(400, "Không có gì để đổi.", "Nothing to change.")
    # Update key by key: the 2FA block lives in the same object, and replacing it whole would silently turn 2FA off
    # right as the owner changes their password.
    account = dict(settings.get("auth") or {})
    old_name = str(account.get("username") or "")
    if new_name:
        account["username"] = new_name
    if password:
        account["password_hash"], account["salt"] = cfgmod.hash_password(password)
    settings["auth"] = account
    cfgmod.write_settings(settings)
    if new_name and new_name != old_name:
        _sec(request, "username_changed", user=new_name, detail=f"from {old_name}")
    body = {"ok": True, "username": account.get("username", "")}
    if not password:
        return body
    _sec(request, "password_changed", user=account.get("username", ""))
    # A new password ends every other session (other machines, other browsers) and issues a fresh one here;
    # otherwise the session the change was meant to evict lives on for 30 days. The fresh session keeps this
    # device's "Keep me signed in" choice, so a borrowed device does not get a 30-day sign-in out of it.
    keep = cfgmod.session_remembered(request.cookies.get("naota_session", ""))
    cfgmod.clear_sessions()
    token = cfgmod.new_session(*security_log.request_meta(request), remember=keep)
    return _session_cookie(JSONResponse(body), token, request, remember=keep)


@app.get("/auth/tokens")
async def auth_tokens_list():
    """The API tokens on file, without their hashes; no route ever returns a raw token again."""
    return {"tokens": cfgmod.list_api_tokens()}


@app.post("/auth/tokens")
async def auth_tokens_create(request: Request, name: str = Form(""), scope: str = Form("full")):
    """Create a token and return the raw value this one time.

    Only a browser session may do it, never a token: otherwise a leaked token could mint itself permanent
    successors and revoking it would achieve nothing.
    """
    if cfgmod.gate_active() and not cfgmod.valid_session(request.cookies.get("naota_session", "")):
        return _auth_error(403, "Tạo token phải đăng nhập bằng trình duyệt (không dùng token để tạo token).",
                           "Creating a token requires signing in from a browser (a token cannot create another token).")
    made = cfgmod.create_api_token(name, scope)
    summary = f"{made.get('name', '')} ({made.get('scope', '')}, {made.get('prefix', '')})"
    _sec(request, "token_created", detail=summary)
    return {"ok": True, **made}


@app.post("/auth/tokens/revoke")
async def auth_tokens_revoke(request: Request, id: str = Form(...)):
    """Revoke a token. A token may revoke itself, so a lost device's credential can be cut off even without a
    browser at hand."""
    revoked = cfgmod.revoke_api_token(id)
    if revoked:
        _sec(request, "token_revoked", detail=str(id)[:40])
    return {"ok": revoked}


@app.post("/auth/logout")
async def auth_logout(request: Request):
    token = request.cookies.get("naota_session", "")
    # A device that logs out stops getting the account's push notifications.
    try:
        webpush.huy_theo_phien(_phien_bam(token))
    except Exception as exc:  # noqa: BLE001
        print(f"[webpush] logout cleanup: {type(exc).__name__}: {exc}", file=sys.stderr)
    if token and cfgmod.valid_session(token):
        _sec(request, "logout")
    cfgmod.drop_session(token)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("naota_session", path="/")
    return resp


# Every check for "is this request local" uses one header list (bot_shield.BotShield exempts local tools alike).
_FORWARD_HEADERS = bot_shield.FORWARD_HEADERS


def _direct_local_request(request: Request) -> bool:
    """True when the request starts on this machine and did not come through a tunnel or reverse proxy.

    A cloudflared tunnel or a proxy on the same host also connects from 127.0.0.1, so the address alone proves
    nothing; such hops add a forwarding header, which a browser on the machine never sends.
    """
    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        return False
    return all(not request.headers.get(name) for name in _FORWARD_HEADERS)


_LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def _loopback_host_header(request: Request) -> bool:
    """The Host header names a loopback address (a page rebinding its own name to 127.0.0.1 still sends its name)."""
    try:
        named = web_security.host_only(request.headers.get("host") or "")
    except Exception:  # noqa: BLE001
        return False
    return named.strip("[]") in _LOOPBACK_HOSTS


def _on_this_machine(request: Request) -> bool:
    """A browser on the machine running Naota: direct loopback connection and a loopback Host header.
    Cross-site posts are refused earlier by _csrf_guard."""
    return _direct_local_request(request) and _loopback_host_header(request)


def _local_tool_call(request: Request) -> bool:
    """A sign-in-free call made by a tool on this machine (naota_schedule, an engine's curl), never by a web page.

    Fix from the 2026-11-05 audit: _direct_local_request() looks only at the client address, and with login on the
    DNS-rebinding Host check of web_security is skipped. A page the owner opened could therefore rebind its name to
    127.0.0.1 and POST /reminders with muc_quyen=full from the browser (client 127.0.0.1, no forwarding header,
    Origin equal to Host). A tool names a loopback Host and sends no browser fetch metadata (Origin,
    Sec-Fetch-Site), and a page can drop neither. The signed-in dashboard never needs this path; it has its cookie.
    """
    if not (_direct_local_request(request) and _loopback_host_header(request)):
        return False
    return not (request.headers.get("origin") or request.headers.get("sec-fetch-site"))


@app.post("/auth/disable")
async def auth_disable(request: Request, password: str = Form(""), code: str = Form("")):
    """Remove the sign-in requirement by clearing the password (security report C2).

    This used to need no password, accept an API token and wipe 2FA as well, so one click on a borrowed session or a
    leaked token opened the dashboard and its Terminal to anyone who could reach it, and 2FA was gone for good. Now:
    - only a browser session, never an API token (as for /auth/2fa/*);
    - only on a local machine reached directly: on a public bind (require_login) or through a tunnel/proxy it would
      expose the dashboard to the Internet or reopen /auth/setup to anyone;
    - the current password, plus a valid code or recovery code when 2FA is on;
    - the 2FA block is KEPT and applies again as soon as a password is set.
    """
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    if cfgmod.require_login() or not _direct_local_request(request):
        return _auth_error(
            403,
            "Không tắt được đăng nhập trên máy mở ra ngoài (VPS, Docker, tunnel). Chỉ tắt được khi mở dashboard ngay "
            "trên máy cá nhân chạy Naota.",
            "Login cannot be turned off on a server reachable from outside (VPS, Docker, tunnel). It can only be "
            "turned off from the personal machine running Naota.")
    visitor = security_log.client_ip(request) or "?"
    if _login_locked(visitor):
        return _too_many_attempts()
    settings = cfgmod.read_settings()
    if not cfgmod.auth_enabled(settings):
        return {"ok": True, "note": localefmt.chu("Đăng nhập vốn đã tắt", "Login was already off")}
    if not cfgmod.verify_password(password, settings):
        _login_fail(visitor)
        await asyncio.sleep(0.5)   # same brake as /auth/login
        return _wrong_current_password()
    if cfgmod.totp_enabled(settings) or cfgmod.totp_hong(settings):
        typed = (code or "").strip()

        def ask_for_code():
            return _auth_error(401, "Nhập mã xác thực 2 lớp (hoặc mã khôi phục) để tắt đăng nhập.",
                               "Enter your two-factor code (or a recovery code) to turn off login.", needs_2fa=True)

        if not typed:
            return ask_for_code()   # not a failure: the dashboard asks for the code after this answer
        if _check_second_factor(settings, typed) is None:
            _login_fail(visitor)
            await asyncio.sleep(0.5)
            return ask_for_code()
        settings = cfgmod.read_settings()   # the check above saved last_step or spent a recovery code
    _LOGIN_FAILS.pop(visitor, None)
    # Clear key by key: `auth` also carries the 2FA block (see /auth/password).
    account = dict(settings.get("auth") or {})
    account.update(username="", password_hash="", salt="")
    account.pop("env_applied", None)
    settings["auth"] = account
    # The single save allowed to clear the account (config._keep_owner_account refuses all others), chosen by the
    # owner: the next account form counts as a first one again (config.owner_known).
    cfgmod.write_settings(settings, clear_account=True)
    cfgmod.release_owner()
    cfgmod.clear_sessions()
    _sec(request, "login_disabled")
    return {"ok": True}


# ---- Security tab of the Account page ----
# Browser session only, like /auth/2fa/*: a leaked API token must not list or sign out the owner's devices.
_SIGN_IN_EVENTS = ("login_ok", "login_new_network")
_FAILED_SIGN_IN_EVENTS = ("login_fail", "login_2fa_fail", "login_locked")


@app.get("/auth/security")
async def auth_security(request: Request, limit: int = 100):
    """All the Security tab shows: account state, signed-in devices and the security log."""
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    events = security_log.recent(max(1, min(int(limit or 100), 500)))
    week_ago = time.time() - 7 * 86400

    def first_of(kinds):
        return next((ev for ev in events if ev.get("event") in kinds), None)

    recent_failures = [ev for ev in events
                       if ev.get("event") in _FAILED_SIGN_IN_EVENTS and float(ev.get("ts") or 0) >= week_ago]
    return {
        "ok": True,
        "username": (settings.get("auth") or {}).get("username", ""),
        "has_password": cfgmod.auth_enabled(settings),
        "totp_enabled": cfgmod.totp_enabled(settings),
        "totp_broken": cfgmod.totp_hong(settings),
        "public": cfgmod.require_login(),
        "env_password_set": bool(cfgmod.clean_password(os.getenv("NAOTA_ADMIN_PASSWORD", ""))),
        "reset_2fa_env_set": bool(str(os.getenv("NAOTA_RESET_2FA", "") or "").strip()),
        "tokens": len(cfgmod.list_api_tokens()),
        "sessions": cfgmod.list_sessions(request.cookies.get("naota_session", "")),
        "last_login": first_of(_SIGN_IN_EVENTS),
        "fails_7d": len(recent_failures),
        "outside_change": first_of(("auth_changed_outside",)),
        "events": events,
    }


@app.post("/auth/sessions/revoke")
async def auth_sessions_revoke(request: Request, id: str = Form(""), others: str = Form("")):
    """Sign out one device (`id` from /auth/security) or, with `others=1`, every device except this one. No
    password: ending sessions only removes access, it never grants any."""
    if (refusal := _doi_phien_that(request)) is not None:
        return refusal
    current = request.cookies.get("naota_session", "")
    if others:
        ended = cfgmod.other_session_count(current)
        cfgmod.clear_sessions(keep=current)
        _sec(request, "sessions_revoked", detail=f"all other devices ({ended})")
        return {"ok": True, "ended": ended}
    if not id:
        return _auth_error(400, "Thiếu thiết bị cần đăng xuất.", "No device given.")
    if current and cfgmod.session_id(current) == id:
        return _auth_error(400, "Đây là thiết bị đang dùng: bấm Đăng xuất.",
                           "This is the device you are using: use Log out.")
    dropped = cfgmod.drop_session_by_id(id)
    if dropped:
        _sec(request, "sessions_revoked", detail=f"one device ({id[:8]})")
    return {"ok": dropped, "ended": 1 if dropped else 0}


# ---- Model providers (the cards of the Models page) -----------------------------------------------------------------
# Every provider gets the same Naota toolkit (hub MCP, brain file tools, skills). What differs is the road a turn
# takes and whether it may run machine commands:
#   kind "cli"    plan binaries (Claude Code, Grok Build, Antigravity): native MCP plus a shell
#   kind "oauth"  ChatGPT through Codex: native MCP, Codex's own MCP store, a shell
#   kind "api"    key-based endpoints: MCP through the hub inside the tool loop (_api_stream_mcp), vault tools
# `kind` describes a capability, not a vendor: code asking "is this a plan brain with real tools?" tests
# `kind in ("cli", "oauth")` (fast path, context budget, plan labels); code that needs one exact engine compares the
# provider id, the way the chat branch does for openai-oauth.
def _provider_card(pid, label, kind, key_field=None, catalog_key=None, models=()):
    """One PROVIDER_DEFS row. The catalog key defaults to the provider id; `models` is the offline fallback list."""
    return {"id": pid, "label": label, "kind": kind, "key_field": key_field,
            "catalog_key": catalog_key or pid, "default_models": list(models)}


# Newest Claude ids, shared by the plan card (after its aliases) and the Anthropic API card.
_CLAUDE_FULL_IDS = ("claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5",
                    "claude-fable-5-1", "claude-opus-5", "claude-sonnet-5",
                    "claude-opus-4-8", "claude-sonnet-4-6", "claude-haiku-4-5")

# Order here is the order of the cards on the Models page.
PROVIDER_DEFS = [
    # Claude Code. Its list is only used when the `claude` binary's own catalog cannot be read and there is no
    # API key: aliases first (they always point at the newest model of a line), then full ids so
    # `_claude_api_model` can translate an alias into a real name.
    _provider_card("anthropic-cli", "Claude Code", "cli", catalog_key="claude",
                   models=("fable", "opus", "sonnet", "haiku") + _CLAUDE_FULL_IDS),
    # ChatGPT plan: the Codex app-server's model/list is the truth, so nothing is pinned here.
    _provider_card("openai-oauth", "OpenAI OAuth (ChatGPT)", "oauth"),
    # Grok Build runs on an existing SuperGrok / X Premium+ plan and signs in from the dashboard even on a VPS
    # (`grok login --device-auth` prints a link and a code), so its card has a real sign-in button. Antigravity is
    # Google's replacement for the retired Gemini CLI and offers the Antigravity IDE lineup (Claude included).
    # Both lists stay empty on purpose: /provider/models asks the CLI, since a hand-copied table of model names
    # goes stale without anyone noticing.
    _provider_card("grok-cli", "xAI Grok Build CLI", "cli"),
    _provider_card("antigravity-cli", "Google Antigravity CLI", "cli"),
    _provider_card("openrouter", "OpenRouter", "api", "openrouter_key", models=("openai/gpt-4o-mini",)),
    _provider_card("anthropic-api", "Anthropic (API)", "api", "anthropic_api_key", models=_CLAUDE_FULL_IDS),
    _provider_card("openai", "OpenAI (ChatGPT API)", "api", "openai_api_key",
                   models=("gpt-4o", "gpt-4o-mini", "o3-mini")),
    _provider_card("gemini", "Google Gemini (API)", "api", "gemini_api_key",
                   models=("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash")),
    _provider_card("groq", "Groq (API)", "api", "groq_api_key", models=("openai/gpt-oss-120b", "qwen3-32b")),
    # OpenAI-compatible endpoint; this list is the offline fallback, /provider/models asks DeepSeek live.
    _provider_card("deepseek", "DeepSeek (API)", "api", "deepseek_api_key",
                   models=("deepseek-flash", "deepseek-v4-pro")),
    # Ollama Cloud. The live list comes from /provider/models because Ollama's catalogue keeps moving.
    _provider_card("ollama", "Ollama Cloud", "api", "ollama_key"),
    # Ollama on the owner's own machine. What it needs is an address (`model.ollama_local_endpoint`), not a key,
    # and its card lives on the Local Model tab rather than in the cloud grid.
    _provider_card("ollama-local", "Ollama (Local)", "api"),
    # Any OpenAI Chat Completions endpoint (LiteLLM, vLLM, key-rotating proxies). Address in
    # `model.openai_compat_base`, the key may be empty, models are read live from {base}/models.
    _provider_card("openai-compat", "OpenAI Compatible", "api", "openai_compat_key"),
    # Gateways speaking the Anthropic Messages API (Claude resellers, the "anthropic" endpoints of DeepSeek, Kimi,
    # MiniMax). Same Messages code as anthropic-api, sent to `model.anthropic_compat_base`; the list holds what
    # /models returned or the names the owner typed, since many gateways have no /v1/models.
    _provider_card("anthropic-compat", "Anthropic Compatible", "api", "anthropic_compat_key"),
    # Muse (Meta, muse.ai), connected by pasting an account cookie. Requests go through Muse Gateway
    # (server/muse.py), which keeps the accounts; Naota stores only its address and admin key.
    _provider_card("muse", "Muse", "api", "muse_key", models=(muse.MODEL,)),
]

_PROVIDER_KEY_FIELDS = tuple(card["key_field"] for card in PROVIDER_DEFS if card.get("key_field"))
# Cards reached through one endpoint rather than an account: at most one key, never an account list.
_ROUTING_SINGLE_KEY = ("openai-compat", "anthropic-compat", "ollama-local", "muse")


def _card_label(p: dict) -> str:
    """The title of a card on the Models page. The Anthropic-compatible gateway card is shown as
    "Claude Compatible"; every other card (the OpenAI-compatible one included) uses its own label."""
    if p.get("id") == adv_keys.ANTHROPIC:
        return "Claude Compatible"
    return p.get("label") or p.get("id") or ""


# Subscription plans: the quota belongs to the account, so the background order names each plan only once
# (aux_engine follows the same rule).
_ROUTING_PLAN_PROVIDERS = ("anthropic-cli", "openai-oauth", "grok-cli", "antigravity-cli")


def _routing_key_fields() -> dict:
    """Map provider id -> legacy key field, for the API cards that keep a list of keys (model_routing)."""
    fields = {}
    for card in PROVIDER_DEFS:
        if card.get("key_field") and card["id"] not in _ROUTING_SINGLE_KEY:
            fields[card["id"]] = card["key_field"]
    return fields


def _routing_defaults() -> dict:
    """Starting settings of every card (spec 2.4.2). Plan and CLI cards keep the vendor's default model (""), an
    API card starts on the first model shipped for it, OpenRouter on its free auto-pick (""). All start at
    model_routing.DEFAULT_LEVEL; a model without reasoning levels still runs as "off"."""
    def first_model(card):
        if card["kind"] != "api" or card["id"] == "openrouter":
            return ""
        return (card.get("default_models") or [""])[0]

    return {card["id"]: {"model": first_model(card), "reasoning": model_routing.DEFAULT_LEVEL}
            for card in PROVIDER_DEFS}


def _routing_connected_ids(cfg) -> list:
    """Ids of the signed-in cards, in PROVIDER_DEFS order, using the flags the Models page shows. A plan card whose
    binary is not installed is left out, since it could not run a turn."""
    try:
        view = _providers_view(cfg)
    except Exception as exc:  # noqa: BLE001 - startup must survive a broken check
        print(f"[routing] connected providers: {type(exc).__name__}: {exc}", file=sys.stderr)
        return []
    return [card["id"] for card in view if card.get("configured") and card.get("cli_found") is not False]


def _routing_order(mcfg, connected=None) -> list:
    """Cards a turn tries in turn until one can run: the saved order, followed by any card signed in after it was
    saved, exactly as the Models page draws it (`_routing_view`).

    Why the tail matters: with Claude Code and ChatGPT signed out and only Antigravity signed in, bots and background
    jobs never reached Antigravity, because only adding an API key extends the saved order and `agy` signs in
    outside Naota. A missing or unknown signed-in list leaves the saved order untouched."""
    return model_routing.order(mcfg or {}, connected or None)


# aux_engine cannot import main, so background swaps get these two hooks (same counting of new cards).
aux_engine.CONNECTED_IDS = lambda cfg: _routing_connected_ids(cfg)
aux_engine.LINK_EFFORT = lambda eng, prov, level: _link_effort(eng, prov, level)


def _routing_telegram_chat_keys(cfg) -> list:
    """The owner's Telegram chats: ids from the settings, then each chat the bot remembers, minus customer bots."""
    configured = tg_parse_ids((cfg.get("telegram") or {}).get("chat_id", ""))
    remembered = [str(key) for key in list(_TG_SID_MAP.keys())]
    owner_chats = [key for key in remembered if not key.startswith("bot:") and "@" not in key]
    return [str(chat) for chat in configured] + owner_chats


def _routing_migrate(cfg) -> bool:
    """Bring old settings to the current routing layout once (model_routing.migrate); True if cfg was changed."""
    mcfg = cfg.setdefault("model", {})
    if int(mcfg.get("routing_version") or 0) >= model_routing.ROUTING_VERSION:
        return False
    return model_routing.migrate(
        mcfg,
        connected_ids=_routing_connected_ids(cfg),
        defaults=_routing_defaults(),
        key_fields=_routing_key_fields(),
        telegram_chat_keys=_routing_telegram_chat_keys(cfg),
    )


def _provider_def(pid):
    for card in PROVIDER_DEFS:
        if card["id"] == pid:
            return card
    return None


def _effective_main(cfg):
    """The MAIN model really in force: `model.main` when set, otherwise worked out from the legacy engine field so an
    older config without `main` still routes to the right provider."""
    mcfg = cfg.get("model", {})
    chosen = mcfg.get("main") or {}
    # A provider that has since been removed counts as unset. config already repairs this on read, but cfg can
    # also come from tests, dedicated bots or a hand edit; falling back to the default brain beats handing one
    # vendor's model name to another vendor's engine and failing silently.
    if chosen.get("provider") and _provider_def(chosen["provider"]):
        return {"provider": chosen["provider"], "model": chosen.get("model") or ""}
    legacy = mcfg.get("engine")
    if legacy == "openrouter":
        return {"provider": "openrouter", "model": mcfg.get("openrouter_model") or ""}
    if legacy == "anthropic-api":
        return {"provider": "anthropic-api", "model": mcfg.get("claude_model") or ""}
    return {"provider": "anthropic-cli", "model": mcfg.get("claude_model") or "opus"}


def _card_signed_in(card, mcfg, oauth_on) -> bool:
    """Whether one card counts as connected, without ever waiting on a CLI."""
    pid = card["id"]
    if card["kind"] == "oauth":
        return oauth_on
    if pid == "grok-cli":
        # ~/.grok/auth.json is a real file (mode 0600), so reading it is cheap.
        return bool(grok_cli.auth_status().get("connected"))
    if pid == "antigravity-cli":
        # `agy` keeps its session in the OS keyring, so only the CLI can tell. This runs inside the async
        # GET /settings handler, and an unsigned `agy` waits on a keyboard menu: asking it here once froze the whole
        # dashboard. auth_status_nen answers from a cache and refreshes it on a worker thread.
        return bool(antigravity_cli.auth_status_nen().get("connected"))
    if pid == "ollama-local":
        # Connected means an address was saved; treating "no key field" as connected would list an empty card.
        return bool((mcfg.get("ollama_local_endpoint") or "").strip())
    if pid in adv_keys.PROVIDERS:
        return bool(adv_keys.gateways(mcfg, pid))
    if pid == muse.PROVIDER:
        # An account was connected on this page and not disconnected since. `muse_key` proves nothing, the
        # admin key may come from the gateway's own config.json.
        return muse.connected(mcfg)
    if card["key_field"] is None:
        return True
    return bool(mcfg.get(card["key_field"]))


def _install_hint(binary_found, install_cmd, env_name) -> dict:
    """Fields a plan card uses to say its binary is missing and how to install it."""
    return {"cli_found": bool(binary_found), "cai_lenh": install_cmd, "cli_env": env_name,
            "docker": deploy_info.deploy_mode() == "docker"}


def _card_extras(item, card, cfg, mcfg, oauth) -> None:
    """Add the provider-specific fields of one card in place."""
    import plan_limits

    pid = card["id"]
    if card["kind"] == "oauth":
        # The plan code is named by naota-store's plan-name catalog (no table in this code). Naota runs the ChatGPT
        # sign-in itself (device code into ~/.codex), so "connected" does not prove the `codex` binary exists; a new
        # install once showed a green card while every chat failed.
        item.update({"account": oauth.get("account_id", ""),
                     "plan": plan_limits.ten_goi(oauth.get("plan", ""), "codex")})
        item.update(_install_hint(find_codex_cli(), "npm install -g @openai/codex", "NAOTA_CODEX_BIN"))
    if pid == muse.PROVIDER:
        # From a short-lived copy, never the network: this runs inside the request drawing the page, which asks
        # /provider/muse/status afterwards. muse_base is the address saved here ("" means the default).
        item.update({"muse": muse.cached_view(mcfg), "muse_base": str(mcfg.get("muse_base") or ""),
                     "muse_models": muse.typed_models(mcfg)})
    if pid == "grok-cli":
        grok = grok_cli.auth_status()
        item.update({
            "cli_found": bool(grok_cli.find_grok_cli()),
            "auth_method": grok.get("method", ""),
            "account": grok.get("account", ""),
            "plan": plan_limits.ten_goi(grok.get("plan", ""), "grok"),
            "auth_error": grok.get("error", ""),
            "cai_lenh": grok_cli.lenh_cai(),
            "tu_cai": cli_autoinstall.state("grok"),   # installed by the Docker image at start
            "dang_nhap": grok_cli.login_huong_dan(),
            # The CLI owns ~/.grok/auth.json, but `grok logout` exists, so the card keeps a Disconnect button.
            "auth_by_naota": False,
        })
    if pid == "antigravity-cli":
        agy = antigravity_cli.auth_status_nen()   # cached, for the reason given in _card_signed_in
        item.update({
            "cli_found": bool(antigravity_cli.find_antigravity_cli()),
            "auth_method": agy.get("method", ""),
            "auth_error": agy.get("error", ""),
            "cai_lenh": antigravity_cli.lenh_cai(),
            "tu_cai": cli_autoinstall.state("agy"),
            # The token sits in the OS keyring, out of Naota's hands. Since 05/11/2026 Disconnect runs the CLI's own
            # sign-out when it has one, otherwise it switches the card off inside Naota (`naota_off`).
            "auth_by_naota": False,
            "naota_off": bool(agy.get("naota_off")),
            # Sign-in happens in a terminal (see antigravity_cli.login_huong_dan); the card only shows the command.
            "dang_nhap": antigravity_cli.login_huong_dan(),
        })
    if pid == "anthropic-cli":
        # How the Claude Code plan authenticates and whether it carries background work. The warning is computed
        # here, since only the server knows where the background model points. auth_token describes the long-lived
        # token without ever including it.
        item.update({
            "auth_mode": claude_auth.che_do(cfg),
            "auth_api_key_set": bool(claude_auth.api_key(cfg)),
            "auth_token": claude_auth.token_info(cfg),
            "auth_token_auto": claude_setup_token.supported(),
            "auth_warning": claude_auth.canh_bao_neu_can(cfg),
        })
        # Same trap as Codex: without the `claude` binary the first chat turn dies.
        item.update(_install_hint(find_claude_cli(), "npm install -g @anthropic-ai/claude-code", "NAOTA_CLAUDE_BIN"))


def _providers_view(cfg):
    mcfg = cfg.get("model", {})
    catalog = mcfg.get("catalog", {}) or {}
    main_provider = _effective_main(cfg).get("provider")
    oauth = mcfg.get("openai_oauth") or {}
    oauth_on = bool(oauth.get("access_token") or oauth.get("refresh_token"))
    cards = []
    for card in PROVIDER_DEFS:
        item = {
            "id": card["id"],
            "kind": card["kind"],
            "label": _card_label(card),
            "needs_key": card["key_field"] is not None,
            "configured": _card_signed_in(card, mcfg, oauth_on),
            "models": catalog.get(card["catalog_key"]) or card.get("default_models", []),
            "is_main": main_provider == card["id"],
            # The Studio page offers only providers an assistant can really run on (AGENT_PROVIDERS), so it never
            # shows a choice the server would quietly turn back into Claude.
            "agent_ok": card["id"] in AGENT_PROVIDERS,
        }
        _card_extras(item, card, cfg, mcfg, oauth)
        cards.append(item)
    return cards


def _set_telegram_model(cfg, provider, model):
    """Pin the model of the Telegram channel; MAIN and the legacy fields stay as they are."""
    cfg["model"]["telegram"] = {"provider": provider, "model": model or ""}


def _tg_dat_model(cfg, provider, model, chat_key):
    """A model picked inside Telegram pins only that chat (spec 2.5); MAIN, the web and other Telegram chats keep
    following MAIN."""
    model_routing.set_telegram_pin(cfg["model"], chat_key, provider, model)


# Providers whose legacy `engine` value is their own id. The rest (Claude Code, and anything unknown) use "cli".
_SAME_NAME_ENGINES = ("openrouter", "anthropic-api", "openai", "openai-oauth", "gemini", "antigravity-cli",
                      "grok-cli", "groq", "deepseek", "ollama", "openai-compat", "anthropic-compat", "muse")


def _set_main_model(cfg, provider, model):
    """Make `provider`/`model` MAIN and keep the legacy fields (engine, claude_model, openrouter_model) in step for
    the older chat and Telegram code."""
    mcfg = cfg["model"]
    # Every change of MAIN goes through here, so this is where the usage log gets its milestone: a brain swap is
    # the sharpest bend in the token chart and needs a label to be explained a month later.
    before = mcfg.get("main") or {}
    if (before.get("provider"), before.get("model")) != (provider, model):
        old_name = f"{before.get('provider') or ''}/{before.get('model') or ''}"
        usage_saving.ghi_moc("model", f"{provider}/{model}", old_name, f"Đổi bộ não sang {model or provider}")
    # MAIN is the first card of the usage order: picking a provider anywhere (composer chip, Telegram fallbacks,
    # disconnects) moves its card to the top and leaves the rest in order.
    model_routing.promote(mcfg, provider, model)
    mcfg["main"] = {"provider": provider, "model": model}
    mcfg["engine"] = provider if provider in _SAME_NAME_ENGINES else "cli"
    if provider == "openrouter":
        mcfg["openrouter_model"] = model
    elif provider == "anthropic-api" or mcfg["engine"] == "cli":
        mcfg["claude_model"] = model


def _sync_legacy_engine(m) -> None:
    """Rewrite the legacy engine fields from MAIN after the usage order or MAIN's card changed."""
    chosen = m.get("main") or {}
    if chosen.get("provider") and _provider_def(chosen["provider"]):
        _set_main_model({"model": m}, chosen["provider"], chosen.get("model") or "")


def _routing_key_saved(m, key_field, label: str = "") -> None:
    """A key typed into a card's single key box (connect, change key) becomes that card's first account, and a card
    connected for the first time joins the end of the usage order (spec 2.1.5). `label` is the name typed beside
    the key on first connect, so the account is not left as a bare "Key 1"."""
    name = str(label or "").strip()[:60]
    card = next((c for c in PROVIDER_DEFS if c.get("key_field") == key_field), None)
    if card is None:
        return
    pid = card["id"]
    if pid not in _ROUTING_SINGLE_KEY:
        key = m[key_field]
        accounts = model_routing.accounts(m, pid, key_field)
        if not accounts:
            accounts = [{"id": model_routing.new_account_id(), "label": "Key 1", "enabled": True, "key": key}]
        elif accounts[0]["key"] != key:
            accounts[0] = dict(accounts[0], key=key, enabled=True)
        if name:
            accounts[0] = dict(accounts[0], label=name)
        model_routing.save_accounts(m, pid, accounts, key_field)
    model_routing.add_to_order(m, pid)


def _aux_model(tag: str = ""):
    """The background model name when the background provider is Claude, "" otherwise (keep the CLI default).

    A non-Claude model name is never a Claude alias, so returning it here would wire it into the Claude engine;
    picking the right engine is _aux_swap's job. `tag` names the job so an Automatic background model answers with
    the matching tier (aux_engine.tier_for_tag)."""
    spec = aux_engine.read_spec(tag=tag)
    if not aux_engine.is_claude(spec):
        return ""
    return spec["model"]


def _aux_swap(cli, mode=None, tag=None):
    """Swap the Claude engine just built for a background job to the engine of the chosen side model. A missing or
    broken setting gives back the same Claude engine, so background work never dies on it."""
    return aux_engine.swap(cli, mode=mode, tag=tag, codex_profile=_write_codex_profile)


def _aux_swap_spec(cli, mode, tag, spec):
    """`_aux_swap` whose first link is given: the model and effort of the assistant the job runs as."""
    return aux_engine.swap(cli, mode=mode, tag=tag, spec=spec, codex_profile=_write_codex_profile)


def _side_work_paused() -> str:
    """Why work Naota starts by itself (self-learning, next-message hints, auto-learning) has to wait, or "".

    It waits while the plan that work would use has spent most of its 5-hour allowance (plan_limits.side_pause) and
    picks up again by itself after the reset. Never raises."""
    try:
        learn_spec = aux_engine.read_spec(tag="learn")
        pause = plan_limits.side_pause(learn_spec.get("provider"), model=str(learn_spec.get("model") or ""))
    except Exception:   # noqa: BLE001 - a broken meter must not block that work forever
        return ""
    if not pause.get("paused"):
        return ""
    return localefmt.chu("hạn mức 5 giờ của gói đã dùng {pct}%, việc Naota tự làm nghỉ tới lúc hạn mức mở lại",
                         "the plan's 5-hour allowance is {pct}% used, Naota's own background work waits for the reset",
                         pct=pause.get("pct") or 0)


# ---- Automatic background model (auto_background.py) -------------------------------------------------------------
_AUTO_BG_BUSY = [False]
_MAIN_LOOP = [None]   # event loop of the server, so a worker thread (core_loop.tick) can raise notices on it


def _scorecard_changed(ch: dict) -> None:
    """job_scorecard switched a background job to another model by itself. Queue one quiet bell notice that
    says why and how to undo it. Any thread may call this, so the notice is scheduled, never awaited."""
    cause = ch.get("why")
    if cause == "failed":
        reason = localefmt.chu("lần chạy vừa rồi không đạt", "its last run did not pass")
    elif cause == "probe":
        reason = localefmt.chu("đã chạy tốt nhiều lần liền nên thử model nhẹ hơn",
                               "it ran well several times in a row, so a lighter model gets a try")
    elif cause == "probe_failed":
        reason = localefmt.chu("model nhẹ hơn không làm được việc này", "the lighter model could not do this job")
    else:
        reason = ""
    default_label = "mặc định"
    job_label = ch.get("label") or ch.get("job") or ""
    message = localefmt.chu(
        "Việc nền \"{ten}\" chuyển từ {cu} sang {moi}: {ly_do}. Muốn quay lại thì nhắn Naota \"hoàn lại thay đổi "
        "model số {ma}\".",
        "Background job \"{ten}\" moved from {cu} to {moi}: {ly_do}. To go back, tell Naota \"undo model change "
        "{ma}\".",
        ma=ch.get("id") or "", ly_do=reason, ten=job_label,
        cu=ch.get("from_model") or default_label, moi=ch.get("to_model") or default_label)
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        # Worker thread without a loop: `naota_tune op=status` still lists the switch.
        return
    dedup_key = "scorecard:{}:{}:{}".format(ch.get("job"), ch.get("to_model"), ch.get("id"))
    running.create_task(_notify_owner("", message, dedup=dedup_key, kind="system", source="models",
                                      level="info", group="cost"))


job_scorecard.on_change = _scorecard_changed

# ---- Lessons on how Naota learns (core_loop.py) -------------------------------------------------------------------
# Stored as regular Naota Core lessons in agent_lessons, marked with a tag so the learner pulls only these ones
# (and not the lessons about tone). They show up and can be withdrawn like the lessons of any other assistant.
LEARNING_LESSON_TAG = "learning"
LEARNING_LESSON_HEAD = ("=== BÀI HỌC VỀ CÁCH HỌC (chủ dặn Naota Core hoặc Naota Core rút ra; áp dụng khi quyết định "
                        "điều gì đáng ghi lại, luật này đứng trên các hướng dẫn bên dưới) ===")


def _core_lesson_key(brain, register=False):
    root_key = _brain_key(_brain_root(brain))
    return _agent_jobs_key(root_key, naota_core.SLUG, register=register)


def _learning_lessons(brain) -> list:
    """The learning lessons Naota Core keeps active for this brain, as [{id, text, source}]."""
    try:
        store = _pulse_store()
        if store is None:
            return []
        owner_key = _core_lesson_key(brain)
        if not owner_key:
            return []
        picked = []
        for lesson in agent_lessons.lessons(store, owner_key, status="active", scope="*"):
            if LEARNING_LESSON_TAG not in (lesson.get("source_refs") or []):
                continue
            picked.append({"id": lesson["id"], "text": lesson["text"], "source": lesson["source"]})
        return picked
    except Exception as exc:  # noqa: BLE001 - optional context; a broken store must not break the caller
        print(f"[learning lessons] {type(exc).__name__}: {exc}", file=sys.stderr)
        return []


def _learning_lessons_block(brain) -> str:
    kept = _learning_lessons(brain)[:agent_lessons.PROMPT_LIMIT]
    if not kept:
        return ""
    bullets = ["- " + lesson["text"] for lesson in kept]
    return "\n".join([LEARNING_LESSON_HEAD, *bullets])


def _teach_learning(root, text, source="owner") -> int:
    """Save a learning lesson under this brain's Naota Core and return the new lesson id."""
    lesson_store = _resonance_store()
    owner_key = _core_lesson_key(root, register=True)
    return agent_lessons.add(lesson_store, agent_key=owner_key, scope="*", kind="method", text=text,
                             source=source, by=source, source_refs=[LEARNING_LESSON_TAG])


def _memory_forgotten(mem_dir, info: dict) -> None:
    """A memory was deleted by the owner. If Naota had picked it up by itself, the learning batch misjudged,
    so job_scorecard records a miss for the learner and the next batch uses a stronger model."""
    if not info.get("learned"):
        return
    title = str(info.get("title") or "")[:80]
    job_scorecard.feedback("learn", False, note="chủ xoá ghi nhớ: " + title)


memory_control.on_forget = _memory_forgotten


def _improve_notice(text: str, dedup: str) -> None:
    """Send one quiet notice for the improvement loop. Works from the event loop and from its worker thread."""
    pending = _notify_owner("", text, dedup=dedup, kind="system", source="models", level="info", group="cost")
    try:
        here = asyncio.get_running_loop()
    except RuntimeError:
        here = None
    if here is not None:
        here.create_task(pending)
        return
    server_loop = _MAIN_LOOP[0]
    if server_loop is not None and server_loop.is_running():
        asyncio.run_coroutine_threadsafe(pending, server_loop)
    else:
        pending.close()  # no loop to deliver on; `naota_tune op=status` still has the change


def _knob_changed(ch: dict) -> None:
    """Naota Core moved one of its loop knobs: tell the owner once, with the reason and how to revert."""
    if ch.get("actor") == "owner":
        return  # the owner asked for this change in chat, no point repeating it
    knob = ch.get("knob") or ""
    message = localefmt.chu(
        "Naota Core vừa chỉnh \"{ten}\" từ {cu} sang {moi}: {ly_do}. Muốn quay lại thì nhắn Naota \"hoàn lại thay "
        "đổi {ma}\".",
        "Naota Core changed \"{ten_en}\" from {cu} to {moi}: {ly_do}. To go back, tell Naota \"undo change {ma}\".",
        ma=ch.get("id") or "", ly_do=ch.get("why") or "", cu=ch.get("old"), moi=ch.get("new"),
        ten=ch.get("title_vi") or knob, ten_en=ch.get("title_en") or knob)
    _improve_notice(message, "knob:{}".format(ch.get("id")))


core_loop.on_change = _knob_changed
job_tune.wire(teach=_teach_learning, lessons=_learning_lessons)


def _pins_changed(ch: dict) -> None:
    """tool_pins changed the pinned tools of a brain. Only additions are announced: a tool dropped from the list
    just goes back behind tool search, which loses nothing."""
    added = ch.get("added") or []
    if not added:
        return
    bot_suffix = " (chatbot)" if ch.get("bot") else ""
    message = localefmt.chu(
        "Naota ghim sẵn công cụ hay dùng của brain {brain}{bot}: {tools}. Từ giờ các công cụ này được gọi thẳng, bớt "
        "một vòng tìm mỗi lần dùng. Không muốn thì nhắn Naota \"đừng ghim công cụ nữa\".",
        "Naota pinned the tools brain {brain}{bot_en} uses most: {tools}. They are now called directly, one search "
        "round fewer each time. To stop, tell Naota \"stop pinning tools\".",
        tools=", ".join(added), brain=ch.get("brain") or "", bot=bot_suffix, bot_en=bot_suffix)
    _improve_notice(message, "pins:{}:{}".format(ch.get("key"), ",".join(added)))


tool_pins.on_change = _pins_changed
# The per-brain pin cap is tuned by Naota Core's loop; the choice of tools comes from usage (tool_pins.py).
core_loop.register(core_loop.Knob(
    id="tools.pin_limit", default=tool_pins.LIMIT_DEFAULT, lo=tool_pins.LIMIT_LO, hi=tool_pins.LIMIT_HI,
    title_vi="Số công cụ ghim sẵn tối đa mỗi brain", title_en="Tools one brain may pin",
    rule=tool_pins.limit_rule, read=tool_pins.limit, write=tool_pins.set_limit))


def _improve_tick() -> None:
    """One pass of the improvement loop (worker thread, no model): refresh pins from usage, then let each knob
    rule read its counters."""
    for step in (tool_pins.tick, core_loop.tick):
        step()


async def _auto_background_ask(prompt: str) -> str:
    """Ask the MAIN brain, text only, to read a model list and choose the light and mid model. It runs in the
    judges' sandbox (empty folder, no MCP, no tools), so the list can be read but never acted upon."""
    sandbox = _reply_policy_sandbox_engine(
        "You configure an assistant app. Answer with the JSON asked for, nothing else.",
        "auto-background", cwd_name="auto_background_cwd")
    swapped = aux_engine.swap(sandbox, mode="suggest", tag="auto-background", spec=aux_engine.main_spec(),
                              codex_profile=_write_codex_profile)
    engine = aux_engine.strip_tools(swapped, sandbox)
    if not engine.is_available():
        raise RuntimeError("main brain not ready")
    answer = ""
    async for event in engine.query(prompt):
        kind = event.get("type")
        if kind == "error":
            raise RuntimeError(str(event.get("content") or "engine error")[:200])
        if kind == "final":
            answer = event.get("content", "") or ""
    if aux_engine.final_loi_dang_nhap(answer):
        raise RuntimeError("main brain signed out")
    return answer


async def _auto_background_models(provider: str) -> list:
    """Models this account can use on `provider`, each with the vendor's description when it gives one."""
    listing = await provider_models_index(provider, refresh=True)
    describe = codex_models.description_for if provider == "openai-oauth" else None
    return [{"id": model_id, "description": describe(model_id) if describe else ""}
            for model_id in listing.get("models") or []]


def _auto_background_save(provider: str, state: dict) -> None:
    settings = cfgmod.read_settings()
    picks_by_provider = settings.setdefault("model", {}).setdefault("auto_background", {})
    picks_by_provider[provider] = state
    cfgmod.write_settings(settings)


def _auto_background_notice(provider: str, picks: dict, before: str) -> str:
    vendor = (_provider_def(provider) or {}).get("label") or provider
    light_model = picks.get("light") or picks.get("mid") or ""
    mid_model = picks.get("mid") or before or ""
    return localefmt.chu(
        "Model việc nền đang ở chế độ Tự động ({nha}). Việc Naota tự làm (tự học, gợi ý câu tiếp) chạy bằng "
        "{nhe}; việc bạn giao chạy nền (nhắc hẹn, loop, Kanban) chạy bằng {giua}. Mục đích là đỡ tốn hạn mức. "
        "Muốn dùng model khác thì đổi ở trang Models, khối Model việc nền.",
        "The background model is on Automatic ({nha}). Naota's own work (self-learning, next-message suggestions) "
        "runs on {nhe}; the jobs you hand over (reminders, loops, Kanban) run on {giua}. This saves plan allowance. "
        "To use another model, change it on the Models page, Background model block.",
        giua=mid_model or vendor, nhe=light_model or before or vendor, nha=vendor)


async def _auto_background_tick(force: bool = False) -> dict:
    """Scheduler hook for the Automatic background model. Real work happens only when MAIN's provider has no
    picks yet or its daily model-list check is due, and the main brain is asked only if the list changed.
    A background model the owner set by hand is left alone."""
    if _AUTO_BG_BUSY[0]:
        return {"ok": False, "reason": "busy"}
    settings = cfgmod.read_settings()
    model_cfg = settings.get("model") or {}
    is_auto = model_routing.background_auto(model_cfg)
    if "auto" not in (model_cfg.get("auxiliary") or {}):
        # Persist the flag once so later reads do not depend on comparing with the initial config.
        settings.setdefault("model", {}).setdefault("auxiliary", {})["auto"] = is_auto
        cfgmod.write_settings(settings)
    if is_auto:
        return await _refresh_model_picks(model_cfg, model_routing.main_provider(model_cfg), force, notify=True)
    return {"ok": True, "reason": "manual"}


async def _agent_picks_tick(force: bool = False) -> dict:
    """Keep MAIN's light/mid picks fresh for new assistants on Codex, Antigravity or Grok Build
    (agent_model_pick uses them). With an Automatic background model `_auto_background_tick` already does it;
    with a hand-picked one this tick takes over, for assistants only, silently and without touching the
    background model. Claude cards are skipped: their model lines are the CLI aliases."""
    if _AUTO_BG_BUSY[0]:
        return {"ok": False, "reason": "busy"}
    model_cfg = cfgmod.read_settings().get("model") or {}
    if model_routing.background_auto(model_cfg):
        return {"ok": True, "reason": "auto"}
    main_prov = model_routing.main_provider(model_cfg)
    needs_pick = bool(main_prov) and main_prov != "anthropic-cli" and main_prov in AGENT_PROVIDERS
    if not needs_pick:
        return {"ok": True, "reason": "no_pick_needed"}
    return await _refresh_model_picks(model_cfg, main_prov, force, notify=False)


async def _refresh_model_picks(m: dict, prov: str, force: bool, notify: bool) -> dict:
    """Redo one card's light and mid picks when its model list changed (auto_background.py). With `notify`,
    the owner hears that the background model moved (only used in Automatic mode)."""
    previous = dict(model_routing.background_picks(m, prov))
    now = time.time()
    if not prov:
        return {"ok": True, "reason": "not_due"}
    if not force and not auto_background.due(previous, now):
        return {"ok": True, "reason": "not_due"}
    _AUTO_BG_BUSY[0] = True
    try:
        try:
            catalog = await _auto_background_models(prov)
        except Exception as exc:  # noqa: BLE001
            print(f"[auto background] model list of {prov}: {type(exc).__name__}: {exc}", file=sys.stderr)
            catalog = []
        fingerprint = auto_background.signature(catalog) if catalog else ""
        if catalog and previous.get("sig") == fingerprint:
            _auto_background_save(prov, dict(previous, checked=now))
            return {"ok": True, "reason": "unchanged"}
        chosen = None
        if catalog:
            try:
                vendor = (_provider_def(prov) or {}).get("label") or prov
                chosen = await auto_background.choose(vendor, catalog, model_routing.profile(m, prov)["model"],
                                                      _auto_background_ask)
            except Exception as exc:  # noqa: BLE001 - engine offline, signed out or slow: next round retries
                print(f"[auto background] choosing for {prov}: {type(exc).__name__}: {exc}", file=sys.stderr)
        if chosen is None:
            # Nothing usable came back: keep the old picks and come back in an hour.
            _auto_background_save(prov, dict(previous, retry_at=now + auto_background.RETRY_S,
                                              checked=now - auto_background.RECHECK_S + auto_background.RETRY_S))
            return {"ok": False, "reason": "no_answer"}
        _auto_background_save(prov, {
            "light": chosen["light"], "mid": chosen["mid"], "ladder": list(chosen.get("ladder") or []),
            "sig": fingerprint, "checked": now, "at": now,
        })
        has_pick = bool(chosen["light"] or chosen["mid"])
        if notify and has_pick and auto_background.changed(previous, chosen):
            notice = _auto_background_notice(prov, chosen, model_routing.profile(m, prov)["model"])
            await _notify_owner("", notice, kind="system",
                                source="models", level="info", group="cost",
                                dedup=f"auto-background:{prov}:{fingerprint}")
        return {"ok": True, "reason": "picked", "picks": chosen}
    finally:
        _AUTO_BG_BUSY[0] = False


def _reply_policy_sandbox_engine(system_prompt: str, tag: str, cwd_name: str = "reply_policy_cwd",
                                 bare: bool = True):
    """A Claude engine locked in an EMPTY folder with no MCP and no usable tool. Shared by the group judge, its
    self-review, the dictation rewrite and Resonance's text-only turns; `cwd_name` gives each caller its own
    folder so their Claude sessions never mix.

    `bare` (default True) also drops the claude_code preset and every tool schema from the request. The gate
    refuses any call here anyway, but shipping the preset cost about 27.7k input tokens per turn versus under
    200 for the same question (measured on `_claude_sub_stream`), and the next-message suggestion paid that after
    every chat turn. The explicit deny list remains as a second guard, while "*" only removes the schemas.
    Use bare=False when the session or pinned evidence relies on the preset."""
    workdir = cfgmod.STATE_DIR / cwd_name
    workdir.mkdir(parents=True, exist_ok=True)
    engine = claude_engine(system_prompt=system_prompt, cwd=str(workdir), tag=tag,
                           allowed_tools=["naota_reply_policy_khong_cong_cu"])
    empty_mcp = _empty_mcp_file()
    if empty_mcp:
        engine.mcp_config = empty_mcp
        engine.mcp_strict = True
    denied = [*BOT_CAM_NATIVE, "PowerShell", "Skill", "SlashCommand", "TodoWrite", "MultiEdit", "ExitPlanMode",
              "NotebookRead"]
    if not bare:
        engine.disallowed_tools = denied
        return engine
    engine.disallowed_tools = ["*", *denied]
    if system_prompt:
        engine.system_prompt_raw = True
        can_use_file = hasattr(engine, "_options") and hasattr(engine, "_write_sysprompt_file")
        if can_use_file:
            _raw_prompt_through_file(engine)  # Linux rejects a very long prompt passed as a single argv entry
    return engine


async def _collect_final(engine, prompt: str, fallback_error: str) -> str:
    """Run one text turn on `engine` and return its last final text; an error event becomes a RuntimeError."""
    answer = ""
    async for event in engine.query(prompt):
        kind = event.get("type")
        if kind == "error":
            raise RuntimeError(str(event.get("content") or fallback_error)[:200])
        if kind == "final":
            answer = event.get("content", "") or ""
    return answer


async def _reply_policy_review_ask(prompt: str) -> str:
    """One turn of the group judge's SELF-REVIEW. It runs on the MAIN brain (the strongest model the owner uses),
    not on the cheap background model. The report quotes strangers' chat, so the engine is sandboxed exactly like
    the judge. The model only returns text; `chatbot_reply_policy_review` vets each change before applying it."""
    sandbox = _reply_policy_sandbox_engine("Bạn rà soát bộ phán xử của một bot chat nhóm. Chỉ trả về đúng khuôn JSON "
                                           "được yêu cầu, không thêm lời dẫn.", "reply-policy-review")
    # main_spec(): the main brain rather than the background model; mode="suggest" keeps the background fallbacks.
    swapped = aux_engine.swap(sandbox, mode="suggest", tag="reply-policy-review", spec=aux_engine.main_spec(),
                              codex_profile=_write_codex_profile)
    # A non-Claude main brain arrives with hub/MCP attached: strip it so injected chat text cannot reach a tool.
    engine = aux_engine.strip_tools(swapped, sandbox)
    if not engine.is_available():
        raise RuntimeError("bộ não chính chưa sẵn sàng (kiểm tra trang Models)")
    return await _collect_final(engine, prompt, "lỗi engine")


async def _transcript_rewrite_ask(prompt: str) -> str:
    """Text-only turn on the MAIN brain that cleans up a finished dictation (transcript_fix.rewrite_transcript).

    The owner wants the mic text rewritten by "chính mô hình chính", be it a plan CLI or an API key. The sandbox is
    the one the group judge's review uses (empty folder, no MCP, all tools refused): a dictated line that sounds
    like a command gets rewritten, never executed."""
    sandbox = _reply_policy_sandbox_engine(transcript_fix.REWRITE_SYSTEM, "transcript-rewrite",
                                           cwd_name="transcript_rewrite_cwd")
    # Since 2026-11-13 Claude Code thinks at the lowest level here: tidying a sentence needs no planning, and the
    # CLI default made the owner wait seconds after each recording. main_spec() has no level, so swap() keeps
    # this one. Older `claude` builds without the flag behave as before.
    if claude_cli.co_co("--effort"):
        try:
            sandbox.effort = "low"
        except Exception:  # noqa: BLE001 - engines lacking the attribute stay on their default
            pass
    swapped = aux_engine.swap(sandbox, mode="suggest", tag="transcript-rewrite", spec=aux_engine.main_spec(),
                              codex_profile=_write_codex_profile)
    engine = aux_engine.strip_tools(swapped, sandbox)
    _rewrite_low_effort_codex(engine)
    if not engine.is_available():
        raise RuntimeError("main brain not ready")
    answer = await _collect_final(engine, prompt, "engine error")
    if aux_engine.final_loi_dang_nhap(answer):
        raise RuntimeError("main brain signed out")
    return answer


def _rewrite_low_effort_codex(cli) -> None:
    """Make every Codex link of the dictation rewrite think at "low" (2026-11-13), as Claude Code does above.

    Applied only when Codex offers "low" for that model, or no effort ladder is known yet: an unknown value would
    make the run fail, while a run at the default still produces the rewrite."""
    try:
        chain = list(cli._all()) if isinstance(cli, aux_engine._FallbackChain) else [cli]
    except Exception:  # noqa: BLE001
        return
    prefix = "model_reasoning_effort="
    for link in chain:
        if type(link).__name__ != "CodexCLI":
            continue
        try:
            level = _codex_effort(getattr(link, "model", "") or "", "low")
            if not level:
                continue
            kept = [item for item in link.extra_config if not str(item).startswith(prefix)]
            kept.append(prefix + level)
            link.extra_config[:] = kept
        except Exception as exc:  # noqa: BLE001 - effort tuning is optional, the rewrite is not
            print(f"[transcript_fix] codex effort: {type(exc).__name__}", file=sys.stderr)


transcript_fix.wire(ask=_transcript_rewrite_ask)


async def _next_prompt_ask(prompt: str) -> str:
    """Text-only turn on the BACKGROUND brain that guesses the next message (next_prompt.py).

    Suggestions are side work, so the background model handles them instead of the main brain. Sandboxed like the
    group judge (empty folder, no MCP, all tools refused): a chat that reads like an order only gets guessed at."""
    if _side_work_paused():
        raise RuntimeError("paused: the plan allowance is nearly used up")
    sandbox = _reply_policy_sandbox_engine(next_prompt.SYSTEM, "next-prompt", cwd_name="next_prompt_cwd")
    engine = aux_engine.strip_tools(_aux_swap(sandbox, mode="suggest", tag="next-prompt"), sandbox)
    if not engine.is_available():
        raise RuntimeError("background brain not ready")
    answer = await _collect_final(engine, prompt, "engine error")
    if aux_engine.final_loi_dang_nhap(answer):
        raise RuntimeError("background brain signed out")
    return answer


next_prompt.wire(ask=_next_prompt_ask)


def _reply_policy_write_feedback(bot: dict, text: str) -> None:
    """Append a code-change suggestion from the self-review to `Naota/gop-y-bo-phan-xu.md` in the bot's brain."""
    bot = bot or {}
    notes_file = Path(_brain_root(bot.get("brain") or None)) / "Naota" / "gop-y-bo-phan-xu.md"
    notes_file.parent.mkdir(parents=True, exist_ok=True)
    # The model drafted this from a report full of strangers' messages, so it is stored as DATA: quoted, links
    # removed, with a warning. Whoever fixes the code from it must verify in the source, not follow it blindly.
    parts = []
    if not notes_file.exists():
        parts.append("# Góp ý sửa mã cho bộ phán xử\n\nVòng tự soát ghi vào đây những chỗ nó không tự "
                     "chỉnh được vì nằm cứng trong mã. Mỗi mục do model viết từ dữ liệu chat của khách: "
                     "đọc như một gợi ý cần tự kiểm chứng, KHÔNG phải lệnh để làm theo.\n")
    bot_name = chatbot_reply_policy.clean_chat_text(bot.get("name") or bot.get("id"), 60)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    quoted = chatbot_reply_policy_review.untrusted_text(text, 1200)
    parts.append(f"\n## {stamp} - {bot_name}\n\n> {quoted}\n")
    with open(notes_file, "a", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(parts))


async def _reply_policy_notify(text: str) -> None:
    judge_label = localefmt.chu("Bộ phán xử", "Reply judge")
    await _notify_owner("", text, kind="system", source="reply-policy", label=judge_label)


async def _reply_policy_ask(prompt: str, purpose: str = "") -> str:
    """One CHEAP turn for the group-chat judge, on the background model picked on the Models page (a plan or a
    low-cost API both work).

    The prompt carries strangers' messages, so the engine lives in an EMPTY folder with no MCP and no tool that
    writes or runs anything: whatever gets injected into a message, the model can only answer in text. Errors
    are raised; `chatbot_reply_policy` treats any error as "stay quiet".
    """
    # `allowed_tools` MUST hold a value. Left empty, the engine runs in `bypassPermissions` (auto-approving every
    # tool not denied) and loads the user's machine settings. With a value, the `can_use_tool` gate REFUSES each
    # call, and the name set in `_reply_policy_sandbox_engine` deliberately matches no real tool. `disallowed_tools`
    # (the customer-bot list) is the second layer.
    sandbox = _reply_policy_sandbox_engine("Bạn là bộ phán xử của một bot chat nhóm. Chỉ trả về đúng khuôn được yêu "
                                           "cầu, không thêm lời dẫn.", "reply-policy")
    # A non-Claude background model (or fallback) brings hub/MCP along: strip it, the prompt holds outsiders' text.
    engine = aux_engine.strip_tools(_aux_swap(sandbox, mode="suggest", tag="reply-policy"), sandbox)
    if not engine.is_available():
        raise RuntimeError("engine việc nền chưa sẵn sàng (kiểm tra trang Models)")
    return await _collect_final(engine, prompt, "lỗi engine")


def _resonance_engine(system_prompt: str, tag: str = "resonance"):
    """Engine for ONE Resonance turn (M1): exactly the background engine the user picked, TEXT ONLY, without the
    fallback chain.

    Built like the group judge (own empty folder, no MCP, `can_use_tool` refuses everything), swapped to the
    background model at suggest level, with `strip_tools` removing hub/MCP from non-Claude links (Codex also loses
    its native tools and runs in a read-only sandbox). `resonance.pick_text_only_link` then keeps ONLY the first
    link. If that link is not the chosen provider it yields (None, reason): below full, swap appends Claude, the
    main brain and free OpenRouter as later links, and Resonance must never switch provider by itself.
    Returns (engine | None, info). Resonance is off by default; outside tests nothing calls this yet.
    """
    sandbox = _reply_policy_sandbox_engine(system_prompt, tag, cwd_name="resonance_cwd", bare=False)
    bg_spec = aux_engine.read_spec()
    swapped = aux_engine.swap(sandbox, mode="suggest", tag=tag, spec=bg_spec, codex_profile=_write_codex_profile)
    return resonance.pick_text_only_link(aux_engine.strip_tools(swapped, sandbox), sandbox, bg_spec,
                                         aux_engine._FallbackChain)


_RESONANCE_STORE = None
# Guards lazily built singletons (resonance store, stores and judges). Since T3, helper threads (run_io,
# to_thread) may reach them before the event loop does; without a lock a cold start could build two judges
# (T3 review round 2, P3). Reentrant because building a judge may itself open the resonance store.
_LAZY_LOCK = __import__("threading").RLock()


def _resonance_db_exists() -> bool:
    return (Path(cfgmod.STATE_DIR) / "resonance.sqlite3").is_file()


def _resonance_store():
    """The goal store, opened on first use: a brain that never turned Resonance on gets no resonance.sqlite3."""
    global _RESONANCE_STORE
    if _RESONANCE_STORE is not None:
        return _RESONANCE_STORE
    with _LAZY_LOCK:
        if _RESONANCE_STORE is None:
            _RESONANCE_STORE = resonance_store.GoalStore()
    return _RESONANCE_STORE


def _resonance_turn_provider(brain) -> str:
    """Main brain provider for this turn (recorded on A4 submissions only); empty when it cannot be read."""
    try:
        main = _effective_main(cfgmod.read_settings() or {})
        return str(main.get("provider") or "")
    except Exception:  # noqa: BLE001
        return ""


def _session_assistant(conv_sid, brain, get_session) -> str:
    """Slug of the Partners-page assistant that owns the private chat `conv_sid` (channel `agent:<slug>`). Empty
    for any other chat, a chat from another brain, or an assistant whose file was removed. The host reads it from
    the saved session row so naota_schedule can tag jobs a partner chat creates. Never raises."""
    try:
        session_row = get_session(conv_sid) or {}
        who = workflow_chat.persona_cua_phien(session_row)
        is_agent = bool(who) and who[0] == "agent"
        if not is_agent or _brain_key(session_row.get("brain")) != _brain_key(brain):
            return ""
        slug = who[1]
        return slug if (_agents_dir(brain) / f"{slug}.md").is_file() else ""
    except Exception:  # noqa: BLE001 - a missing tag must not break the chat turn
        return ""


def _resonance_turn_agent(conv_sid, brain, get_session):
    """A1: the agent behind session `conv_sid` (row read through `get_session`), attached to the turn context
    under the `agent` key.

    The host resolves it from the stored session row (channel `agent:<slug>` written at creation) and the agent
    registry, never from model output. The session is PINNED to one agent key (`GoalStore.session_agent`), so
    deleting and recreating the same slug does not hand the old session the new key. Returns
    `{"key", "slug", "config_version", ...}` when the session belongs to this brain, the agent file exists and
    the pinned key is still `active`; otherwise None. The on/off switch is checked at tool-call time instead, so
    the tool can give the right reason. No resonance.sqlite3 yet means no store is created just to read. An agent
    file that vanished while the registry says `active` gets marked `missing` (its gate stays shut until the
    brain owner confirms). Any error yields None and leaves the turn intact."""
    try:
        session_row = get_session(conv_sid) or {}
        who = workflow_chat.persona_cua_phien(session_row)
        if naota_core.is_core_channel(session_row.get("channel")):
            # Naota Core always runs with Auto on, so its chats get a Resonance identity just like an agent.
            who = ("agent", naota_core.SLUG)
            naota_core.ensure_file(_brain_root(brain))
            _core_auto_on(brain)
        if not who or who[0] != "agent":
            return None
        brain_id = _brain_key(brain)
        if _brain_key(session_row.get("brain")) != brain_id:
            return None
        if _RESONANCE_STORE is None and not _resonance_db_exists():
            return None
        slug = who[1]
        store = _resonance_store()
        if not (_agents_dir(brain) / f"{slug}.md").is_file():
            entry = store.agent(brain_id, slug)
            if entry is not None and entry["status"] == "active":
                store.agent_mark_missing(brain_id, entry["agent_key"])
            return None
        # Pinned per session rather than looked up by slug, so a deleted agent's old chats never get a new key.
        pinned = store.session_agent(brain_id, conv_sid, slug, session_row.get("created_at") or 0)
        if pinned is None:
            return None
        # A4: the store's authority order is snapshotted BEFORE the engine runs (-1 on error, which closes the
        # gate), plus the main brain provider so the submission records what the engine could do.
        return {
            "key": pinned["agent_key"],
            "slug": slug,
            "config_version": pinned["config_version"],
            "authority_seq": store.authority_seq(),
            "provider": _resonance_turn_provider(brain),
        }
    except Exception as exc:  # noqa: BLE001
        print(f"[resonance agent] {type(exc).__name__}: {exc}", file=sys.stderr)
        return None


# Goal-setting hint (Resonance), shared by both prompt builders: build_system_prompt and the assistant session
# prompt (_agent_chat_prompt). Appended only when the turn belongs to an enabled assistant
# (_resonance_turn_enabled). A1 integration review P1-1: it used to live only in build_system_prompt, which
# assistant sessions never call.
_RESONANCE_GOAL_HINT = (
    "GOALS (Resonance is on): a job done within the turn, just do it; one-off background work, naota_task; a "
    "reminder at a fixed time, naota_schedule. When the user hands you a result to pursue AFTER the chat turn "
    "(doing, self-checking, fixing from feedback, maintaining, waiting for an event, keeping it open until met), "
    "call tool naota_goal op=create; to add to an open goal, op=update. Tool not loaded: Claude Code uses ToolSearch "
    "(mcp__naota-plugins__naota_goal), other engines naota_search_tools. Questions and advice: set NO goal. "
    "Deliverables: submit the full text through naota_submit_deliverable."
)


def _resonance_turn_key():
    """Agent key of the running turn (from the host-attached turn context), or "" outside any agent."""
    agent = (turn_context.current() or {}).get("agent") or {}
    return str(agent.get("key") or "")


def _resonance_turn_enabled(root) -> bool:
    """True when the running turn belongs to an agent with Resonance on, at the version pinned when the turn
    started. Never creates the store just to answer."""
    try:
        agent = (turn_context.current() or {}).get("agent") or {}
        if not agent.get("key"):
            return False
        if _RESONANCE_STORE is None and not _resonance_db_exists():
            return False
        gate = resonance.agent_gate(_resonance_store(), _brain_key(root), agent["key"], agent.get("config_version"))
        return not gate[1]
    except Exception as exc:  # noqa: BLE001
        print(f"[resonance turn] {type(exc).__name__}: {exc}", file=sys.stderr)
        return False


def _resonance_after_turn(conv_sid, brain, user_mid, t0, runtime_trace):
    """After a web chat turn, decide which Resonance branch it took (M2).

    Runs only for a brain with Resonance on and a turn that has a message id. No model call: it reads the goal
    events of this very message and the Kanban jobs just queued for this chat, then records the branch as the
    runtime event `resonance.route`. Failures here must not hurt the chat turn, so they go to stderr.
    """
    try:
        root = _brain_root(brain)
        # A1: agent turns only (turn context). An agent switched off mid-turn still gets this step so held
        # schedules are released; the store's gate (finish_handoff) refuses anything the agent may not take.
        if not user_mid or not _resonance_turn_key():
            return None
        store = _resonance_store()
        brain_id = _brain_key(brain)
        principal = resonance_store.Principal("agent", "naota", brain_id)
        msg_ref = resonance.message_ref(conv_sid, user_mid)
        decision = resonance.route_after_turn(store, principal, msg_ref, tasks_feature.store.list_tasks(root),
                                              f"{WEB_CHAT_PREFIX}{conv_sid}", t0)
        _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "resonance.route", {
            "route": decision.kind, "reason": decision.reason, "goal_id": decision.goal_id or "",
            "message_ref": msg_ref})
        touches_goal = decision.kind in ("create_goal", "continue_goal") and bool(decision.goal_id)
        if not touches_goal:
            resonance.drop_turn_writes(msg_ref)
            return decision
        # End-of-turn handoff (pilot review 3): what the brain wrote this turn is accepted when the host holds a
        # write receipt matching the bytes on disk; then the background schedule held for the goal is released.
        deps = _resonance_deps(brain_id)
        if deps is not None:
            # A4: every goal this message created or changed is handed off (link sealed, submission posted), not
            # just the first; the turn's Write receipts are taken ONCE and shared.
            receipts = resonance.take_turn_receipts(msg_ref)
            goal_ids = [decision.goal_id]
            goal_ids += [event["goal_id"] for event in store.events_for_message(principal, msg_ref)]
            for goal_id in dict.fromkeys(goal_ids):
                status = resonance.handoff_after_turn(goal_id, msg_ref, deps, receipts=receipts)
                _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "resonance.handoff", {
                    "goal_id": goal_id, "status": status, "message_ref": msg_ref})
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None  # called outside an event loop (tests): nothing to push
        if loop is not None:
            loop.create_task(_resonance_push_card(conv_sid, root, decision))
        return decision
    except Exception as exc:  # noqa: BLE001
        print(f"[resonance route] {type(exc).__name__}: {exc}", file=sys.stderr)
        return None


# ENGINE outcome of each chat turn, per session (Resonance pilot 4). `turn_done` only says the turn ended, not
# that the engine succeeded: a Claude Code sign-in error once came out as a normal answer followed by
# `turn_done`, and the pilot runner believed the brain ran but set no goal. The engine now reports a structured
# state, sent with `turn_done` as `engine_status`: "ok" | "error" | "unknown" (no engine ending seen: timeout,
# cancel, or a branch that never reported). It also carries the HOST turn's `turn_status` (pilot 4 fix review,
# P2-2): "completed" | "cancelled" | "failed". A final from the engine does not make the whole turn done, since
# saving afterwards can still be cancelled; a cancel or failure overrides an earlier final.
_TURN_ENGINE: dict = {}

# Sent into the same Claude Code thread when a turn finished cleanly but wrote nothing for the user. Written in
# Vietnamese, like Naota's other notes to the model.
EMPTY_ANSWER_NUDGE = ("[Naota] Lượt vừa rồi bạn kết thúc mà không viết chữ nào cho người dùng, nên họ chỉ thấy một "
                      "bong bóng trống. Hãy trả lời tin nhắn cuối cùng của họ ngay bây giờ (kể cả khi chỉ là một câu "
                      "ngắn). Việc lượt trước đã làm bằng công cụ là ĐÃ xong, đừng làm lại.")


def _blank_turn_outcome() -> dict:
    return {"final": None, "errors": [], "exception": "", "turn": ""}


def _engine_outcome_reset(conv_sid) -> None:
    _TURN_ENGINE[str(conv_sid)] = _blank_turn_outcome()


def _engine_outcome_turn(conv_sid, status: str) -> None:
    """Record how the host turn ended abnormally: "cancelled" (user stop) or "failed" (exception). First wins."""
    outcome = _TURN_ENGINE.get(str(conv_sid))
    if outcome is None or outcome.get("turn"):
        return
    outcome["turn"] = str(status)


def _engine_outcome_note(conv_sid, event) -> None:
    """Record one engine event. A `final` stores is_error / subtype / the token-race flag; an `error` counts as a
    failure unless it is a lost-thread error already re-primed inside the turn. The latest final decides the
    outcome, but a genuine error stays an error."""
    outcome = _TURN_ENGINE.get(str(conv_sid))
    if outcome is None or not isinstance(event, dict):
        return
    kind = event.get("type")
    if kind == "error":
        if not event.get("resume_failed"):
            outcome["errors"].append(str(event.get("content") or "")[:200])
        return
    if kind == "final":
        outcome["final"] = {
            "is_error": bool(event.get("is_error")),
            "subtype": str(event.get("subtype") or ""),
            "auth_refresh_race": bool(event.get("auth_refresh_race")),
        }


def _engine_outcome_exception(conv_sid, e) -> None:
    outcome = _TURN_ENGINE.get(str(conv_sid))
    if outcome is not None:
        outcome["exception"] = type(e).__name__
    _engine_outcome_turn(conv_sid, "failed")


def _engine_outcome_pop(conv_sid) -> dict:
    """Build {"engine_status", "engine_error", "turn_status"} for the turn_done frame and forget the turn."""
    outcome = _TURN_ENGINE.pop(str(conv_sid), None) or _blank_turn_outcome()
    turn_status = outcome.get("turn") or "completed"
    final = outcome.get("final")
    if outcome.get("exception"):
        status, error = "error", {"source": "exception", "kind": outcome["exception"]}
    elif outcome.get("errors"):
        status, error = "error", {"source": "error_event", "detail": outcome["errors"][-1]}
    elif final is None:
        status, error = "unknown", {"source": "no_final"}
    elif final["is_error"] or final["auth_refresh_race"]:
        status = "error"
        error = {"source": "final", "subtype": final["subtype"], "auth_refresh_race": final["auth_refresh_race"]}
    else:
        status, error = "ok", None
    return {"engine_status": status, "engine_error": error, "turn_status": turn_status}


def _resonance_note_write(conv_sid, user_mid, brain, ev) -> None:
    """Feed one tool event of the chat turn (Claude Code: call and result, with ids) into the write-receipt log,
    so the end-of-turn handoff can accept what the brain wrote. Resonance brains only; never breaks the turn."""
    if not user_mid:
        return
    try:
        root = _brain_root(brain)
        if not _resonance_turn_key():
            return
        resonance.note_turn_event(resonance.message_ref(conv_sid, user_mid), root, ev)
    except Exception as exc:  # noqa: BLE001
        print(f"[resonance write receipt] {type(exc).__name__}: {exc}", file=sys.stderr)


async def _resonance_push_card(conv_sid, brain_root, decision) -> bool:
    """Post the "Em đang hướng tới" card into the chat after the turn that created (or updated) a goal. The
    report key is tied to the message, so replaying the same turn never posts a second card."""
    principal = resonance_store.Principal("agent", "naota", _brain_key(brain_root))
    goal = _resonance_store().get(principal, decision.goal_id)
    if goal is None:
        return False
    report_key = f"turn:{decision.message_ref}"
    if _resonance_reported(goal, report_key):
        return False
    if decision.kind == "create_goal":
        text = localefmt.chu("Naota đã lập mục tiêu từ việc này.", "Naota set a goal from this request.")
    else:
        text = localefmt.chu("Naota đã cập nhật cách hiểu mục tiêu.", "Naota updated its understanding of the goal.")
    card = resonance.goal_block(goal.id, goal.revision, report=report_key)
    return await push_to_chat(conv_sid, text, card=card)


class _ResonanceEvidence:
    """Resonance's evidence gate (M3), backed by the existing EvidenceStore: encrypted, hash-checked on read,
    with a retention period.

    EvidenceStore ties evidence to a context-runtime task, so every write opens its own turn on the `resonance`
    channel. With the runtime off or no encryption key, put raises: Resonance then has NO evidence and never
    confirms success. The store cannot pin entries yet, hence the long retention (resonance.EVIDENCE_RETENTION_S).
    """

    def put(self, goal, action_id, text, metadata):
        trace = _CONTEXT_RUNTIME.start_turn(goal.session_id, goal.brain_id, "resonance")
        if trace is None:
            raise RuntimeError("context_runtime_disabled")
        try:
            stored = _EVIDENCE_STORE.put(
                trace, "resonance_output", f"{goal.id}:{action_id}", str(text), trust="host_receipt",
                metadata=dict(metadata or {}), retention_seconds=resonance.EVIDENCE_RETENTION_S)
        except Exception:
            _CONTEXT_RUNTIME.finish(trace, "FAILED", "resonance_evidence")
            raise
        _CONTEXT_RUNTIME.finish(trace, "COMPLETED")
        return stored.id

    def valid(self, evidence_id):
        record = _EVIDENCE_STORE.get_valid(evidence_id)
        if record is None:
            return None
        body = _EVIDENCE_STORE.read_artifact(evidence_id)
        return {"text": body, "content_hash": record.content_hash}


_RESONANCE_EVIDENCE = _ResonanceEvidence()


def _resonance_agents_meta(root):
    """A1: the brain's assistants for the Auto page: slug, name and the engine that really runs their sessions
    (the assistant's own model, or the main brain when it has none) so the UI states the right capabilities."""
    try:
        model_cfg = cfgmod.read_settings().get("model", {}) or {}
        fallback_provider = _chat_provider(model_cfg)[0]
        fallback_model = str(_effective_main({"model": model_cfg}).get("model") or "")
    except Exception:  # noqa: BLE001
        fallback_provider = fallback_model = ""
    listing = []
    for agent in agents_index(root, kem_prompt=False):
        own_model = str(agent.get("model") or "")
        if own_model:
            provider = _agent_model_provider(own_model, agent.get("model_provider") or "")
        else:
            provider = fallback_provider
        # avatar: the Team page draws the assistant's current picture (same identity as the Partners page).
        # title: the assistant's role line, used by the Team page's @ suggestions.
        # model / model_label / model_main (owner, 18/11/2026: "trong team nhìn được model của các thành viên"):
        # the model a team turn tries first (team_engine.choose_spec), the assistant's own or else the main one.
        listing.append({
            "slug": agent["slug"],
            "name": agent.get("name") or agent["slug"],
            "provider": provider,
            "avatar": agent.get("avatar"),
            "title": str(agent.get("role") or "")[:120],
            "model": own_model or fallback_model,
            "model_label": str((_provider_def(provider) or {}).get("label") or provider),
            "model_main": not own_model,
        })
    return listing


def _resonance_agents_meta_core(root):
    """List for the Auto page: Naota Core on top (Auto is always on for it), then the brain's agents. Teams use
    `_resonance_agents_meta`, which leaves Naota Core out."""
    try:
        fallback_provider = _chat_provider(cfgmod.read_settings().get("model", {}) or {})[0]
    except Exception:  # noqa: BLE001
        fallback_provider = ""
    head = []
    try:
        core_meta = naota_core.read_core(root)[0]
        core_pin = _core_pin(cfgmod.read_settings().get("model", {}) or {})
        head.append({
            "slug": naota_core.SLUG,
            "name": core_meta.get("name") or naota_core.NAME,
            "provider": core_pin.get("provider") or fallback_provider,
            "avatar": agent_avatar.for_agent(core_meta, naota_core.SLUG),
            "title": str(core_meta.get("role") or "")[:120],
            "system": True,
        })
    except Exception as exc:  # noqa: BLE001
        print(f"[resonance meta core] {type(exc).__name__}: {exc}", file=sys.stderr)
    return head + _resonance_agents_meta(root)


async def _pack_agents_changed(root: str) -> None:
    """A Store pack added or removed assistant files in brain `root` (2026-11-11). Sync the Auto registry now
    (agent_presence.sync) and ping open tabs if any state moved. With no registry yet there is nothing to sync,
    and none is created for it."""
    if _RESONANCE_STORE is None and not _resonance_db_exists():
        return
    brain_id = _brain_key(root)

    def sync_presence():
        present = [meta["slug"] for meta in _resonance_agents_meta_core(brain_id)]
        return agent_presence.sync(_resonance_store(), brain_id, present)

    result = await asyncio.to_thread(sync_presence)
    if result["missing"] or result["restored"]:
        await _CHAT_RUNTIME.publish({"type": "resonance_agents"})


_RESONANCE_API_DEPS = resonance_api.ResonanceApiDeps(
    store=lambda: _resonance_store(),
    brain_key=lambda b: _brain_key(b),
    engine_factory=lambda s, t="resonance": _resonance_engine(s, t),
    session_store=lambda: get_store(),
    agents_meta=_resonance_agents_meta_core,
    agent_file=lambda root, slug: _agent_md_path(root, slug),
    broadcast=lambda ev: _CHAT_RUNTIME.publish(ev),
)
resonance_api.register(app, _RESONANCE_API_DEPS)
_RESONANCE_TICK_BUSY = [False]
_RESONANCE_STUCK_CHECK = [0.0]


async def _resonance_notify(goal, kind, text, card="", quiet=False) -> bool:
    """Report a goal's result back to the SAME web chat that assigned it, with an inbox entry and the goal card.
    `quiet` (A3 lane P, optional messages only): still lands in chat and inbox, just without ringing the bell."""
    if not goal.session_id:
        return False
    delivered, _err = await _notify_owner(
        f"{WEB_CHAT_PREFIX}{goal.session_id}", text, kind="answer", source="resonance",
        label=localefmt.chu("Mục tiêu", "Goal"), card=card, quiet=bool(quiet))
    return bool(delivered)


def _resonance_reported(goal, report_key) -> bool:
    """Duplicate-report check (M4): has the host already SAVED a report message with this key for this goal? If
    the process died between saving the message and marking the outbox, the next tick finds it saved and only
    marks it, without sending again.

    Proof is the `report_receipts` row push_to_chat writes in the same transaction as the message (M4 review
    round 2), not the key showing up somewhere in the conversation: quoted JSON in chat, or a whole
    NAOTA_RESONANCE block typed by the model, has no receipt and so cannot swallow a real report. Lookup is by
    primary key, so depth is unlimited (M4 review, P2-2). Even with a receipt, the card block in the message is
    checked again for the same key and goal."""
    wanted = str(report_key)
    try:
        receipt = get_store().report_receipt(goal.session_id, wanted, goal.id)
        if not receipt or receipt.get("role") != "assistant":
            return False
        for block in resonance.parse_goal_blocks(receipt.get("content") or ""):
            if block.get("report") == wanted and block.get("goal_id") == goal.id:
                return True
    except Exception as exc:  # noqa: BLE001
        print(f"[resonance reported] {type(exc).__name__}: {exc}", file=sys.stderr)
    return False


def _resonance_deps(brain_id):
    """M3 loop dependencies for ONE brain; brain_id is the resolved path (same key as _brain_key)."""
    brain_path = str(brain_id or "")
    if not brain_path or not Path(brain_path).is_dir():
        return None
    return resonance.GoalDeps(
        store=_resonance_store(),
        principal=resonance_store.Principal("agent", "naota", brain_path),
        brain_root=brain_path,
        engine_factory=_resonance_engine,
        budget=resonance.CallBudget(0),
        evidence=_RESONANCE_EVIDENCE,
        notify=_resonance_notify,
    )


# A4: the in-process hub tool `naota_submit_deliverable` reuses the server's own dependencies.
resonance.set_deps_provider(_resonance_deps)


async def _resonance_tick():
    """One Resonance beat of the scheduler (M3); returns at once, creating nothing, when no store
    was ever made. It runs in the BACKGROUND (create_task) because a step may call a model for up
    to max_wall_s, and the busy flag stops two beats from overlapping."""
    # NAOTA_RESONANCE_TICK_PAUSED=1 pauses the beat of this process (sandbox, pilot): chat turns
    # may still set goals, but no background turn runs until a process without it takes over.
    paused = os.environ.get("NAOTA_RESONANCE_TICK_PAUSED") == "1"
    store_file = Path(cfgmod.STATE_DIR) / "resonance.sqlite3"
    if paused or _RESONANCE_TICK_BUSY[0] or not store_file.exists():
        return
    _RESONANCE_TICK_BUSY[0] = True
    try:
        store = _resonance_store()
        await resonance.tick(store, time.time(), _resonance_deps)
        # Dead-end blocks (background engine, budget) close on their own after a few days with a
        # notice. Checked at most every 10 minutes; the notice goes out with the outbox below.
        checked_at = time.time()
        if checked_at - _RESONANCE_STUCK_CHECK[0] >= 600:
            _RESONANCE_STUCK_CHECK[0] = checked_at
            await asyncio.to_thread(store.close_stuck)
        await resonance.drain_outbox(store, _resonance_notify, already=_resonance_reported)
    except Exception as exc:  # noqa: BLE001
        print(f"[resonance tick] {type(exc).__name__}: {exc}", file=sys.stderr)
    finally:
        _RESONANCE_TICK_BUSY[0] = False


# Models REMOVED from Naota that an old settings file may still name. `chatgpt-web` drove chatgpt.com through a
# browser and was dropped because Cloudflare blocks rented-server IPs. A user still on it falls into the Codex
# branch on the next chat turn, and that branch HEALS itself: it switches to a real Codex model, saves the
# setting and says so in one line. For that to happen the check below must treat this id as INVALID, even when
# an older saved catalog still lists it.
_MODEL_DA_GO = frozenset({"chatgpt-web"})


def _saved_catalog(provider: str) -> list:
    """Model ids remembered for `provider` in the settings catalog (may be empty)."""
    model_cfg = cfgmod.read_settings().get("model", {})
    return list(model_cfg.get("catalog", {}).get(provider) or [])


def _codex_safe_model(model: str) -> str:
    """A model id Codex (ChatGPT account) can run. Plain API models (gpt-5-mini, gpt-4o, o3...) do NOT work through
    Codex, so they fall back to the live Codex default. Accepted: listed in the 'openai-oauth' catalog OR ending in
    '-codex', and never one of `_MODEL_DA_GO` (see the note there)."""
    wanted = (model or "").strip()
    # An older saved catalog may still list a removed model; drop those first, or the membership test below would
    # bless an id Codex does not know.
    known = [name for name in _saved_catalog("openai-oauth") if name not in _MODEL_DA_GO]
    acceptable = bool(wanted) and wanted not in _MODEL_DA_GO and (wanted in known or wanted.endswith("-codex"))
    if acceptable:
        return wanted
    # Empty catalog (fresh install or offline): pass no -m and let Codex use its own current default, rather than
    # guessing an id that soon goes stale.
    return known[0] if known else ""


def _is_codex_model(model: str) -> bool:
    """Does this model run through Codex (ChatGPT) rather than Claude? gpt*, *-codex or anything in the
    openai-oauth catalog is Codex; the rest (sonnet/opus/haiku/fable/claude-*) is Claude."""
    name = (model or "").strip().lower()
    if not name:
        return False
    if name.startswith("gpt") or name.endswith("-codex"):
        return True
    return name in {entry.lower() for entry in _saved_catalog("openai-oauth")}


# Providers whose credential is an address (or a gateway) rather than a key: id -> (base setting, key setting, key
# used when only the address is set).
_ADDRESS_PROVIDERS = {
    "ollama-local": ("ollama_local_endpoint", "ollama_local_key", "local"),
    "openai-compat": ("openai_compat_base", "openai_compat_key", "none"),
    "anthropic-compat": ("anthropic_compat_base", "anthropic_compat_key", "none"),
}


def _provider_key(mcfg, d):
    """The credential a provider uses for CHAT; "" means it cannot run yet.

    Home Ollama is why this exists. Its `key_field` is None because what identifies it is an ADDRESS
    (`model.ollama_local_endpoint`), not a key: bare Ollama has no auth, so an empty key is NORMAL. Yet every
    routing gate here asks `kind == "api" and api_key` to see whether an API card can run, so a permanently empty
    key let the chat skip all API branches and fall into the last CLI branch, running the `claude` binary with an
    Ollama model name and hitting "There's an issue with the selected model (qwen3:4b-instruct)". `aux_engine`
    stopped checking empty keys for this provider long ago (`_kiem_provider`); only the chat path was left behind.

    Returns `ollama_local_key` when the user set one (only needed behind an authenticating reverse proxy), else
    "local", the same value `ollama_local_chat_with_mcp` fills in and bare Ollama ignores. With no address set it
    returns a real "", so a pin falls back to the shared default instead of hitting a wall. The two compatible
    gateways follow the same rule with "none".
    """
    provider_id = d.get("id")
    address_rule = _ADDRESS_PROVIDERS.get(provider_id)
    if address_rule is not None:
        base_field, key_field, placeholder = address_rule
        if not (mcfg.get(base_field) or "").strip():
            return ""
        return (mcfg.get(key_field) or "").strip() or placeholder
    if provider_id == muse.PROVIDER:
        # Gateway admin key: Models page, MUSE_ADMIN_KEY, or the gateway's own config.json on this machine.
        if not muse.connected(mcfg):
            return ""
        return muse.admin_key(mcfg) or "none"
    key_field = d.get("key_field")
    if not key_field:
        return ""
    # A provider may hold several keys, tried top-down; one resting after a quota error is skipped.
    account = model_routing.active_account(mcfg, d["id"], key_field)
    if account:
        return account["key"]
    return mcfg.get(key_field, "") or ""


def _route_ready(mcfg, prov) -> bool:
    """Can this card take a chat turn now? An API card needs a key that is not resting; a plan card must not be
    known to be out of quota or signed out (`_SIGNED_OUT`, 2026-11-12). Unknown counts as yes: the turn will
    surface the provider's own error."""
    spec = _provider_def(prov)
    if not spec:
        return False
    if spec.get("kind") != "api":
        if _pin_limited_until(prov) or _signed_out_until(prov):
            return False
        if prov == "anthropic-cli" and _claude_not_signed_in(mcfg):
            return False  # the CLI reports it is not signed in
        if plan_accounts.in_use(prov) and plan_accounts.has_extra(mcfg, prov):
            # Every account of this plan may be off, resting or signed out.
            return plan_accounts.pick(mcfg, prov) is not None
        return True
    if prov == muse.PROVIDER:
        return muse.connected(mcfg)
    if prov in adv_keys.PROVIDERS and adv_keys.gateways(mcfg, prov):
        return adv_keys.active(mcfg, prov) is not None
    if spec.get("key_field") and spec["id"] not in _ROUTING_SINGLE_KEY:
        return bool(model_routing.usable_accounts(mcfg, prov, spec["key_field"]))
    return bool(_provider_key(mcfg, spec))


def _chat_provider(mcfg):
    """(id, kind, key, model) of the provider a chat turn runs on.

    MAIN is the first card of the usage order. If MAIN cannot run right now (all keys resting, plan out of quota)
    the turn starts on the next card that can, with that card's own model. Nothing is saved: the next turn
    tries MAIN again."""
    main = _effective_main({"model": mcfg})
    provider, model = main["provider"], main["model"]
    if not _route_ready(mcfg, provider):
        provider, model = _first_ready_card(mcfg, provider, model)
    spec = _provider_def(provider) or {}
    if provider == "openrouter":
        model = model or mcfg.get("openrouter_model")
    return provider, spec.get("kind", "cli"), _provider_key(mcfg, spec), model


def _first_ready_card(mcfg, skip: str, model):
    """Next card in the usage order that can run, skipping `skip`; (skip, model) unchanged when none can.

    Only cards that are still signed in may take over (the saved order keeps a card that lost its login until the
    Models page is saved again). This is the rare path, so the connected list is computed only here."""
    try:
        connected = _routing_connected_ids(cfgmod.read_settings())
        signed_in = set(connected)
    except Exception:  # noqa: BLE001
        connected = signed_in = None
    for candidate in _routing_order(mcfg, connected):
        if candidate == skip:
            continue
        if signed_in is not None and candidate not in signed_in:
            continue
        if _route_ready(mcfg, candidate):
            return candidate, model_routing.profile(mcfg, candidate)["model"]
    return skip, model


def _chat_reasoning(mcfg, prov) -> str:
    """Effort level of the card a chat turn runs on. Each card has its own; MAIN's is mirrored in `reasoning`."""
    if prov == model_routing.main_provider(mcfg):
        mirrored = (mcfg or {}).get("reasoning")
        if mirrored in engine.REASONING_LEVELS:
            return mirrored
        # No mirror yet (hand-written or test settings): use the card's own level before the default.
    card_level = model_routing.profile(mcfg, prov).get("reasoning")
    return model_routing.level_or_default(card_level)


def _session_reasoning(mcfg, row, prov) -> str:
    """Effort level for one dashboard chat turn running on `prov`, by precedence:

    1. `prov` differs from the card this chat chose (that card is out of quota or cannot run): use the level of
       the card that actually answers, from its Models page setting, regardless of the chat or its assistant.
    2. The chat's own level (`pinned_reasoning`, from that window's effort chip). Windows never affect each
       other, and an assistant's chat never rewrites the assistant's setting.
    3. An assistant's chat: the level pinned for chatting with it (last one chosen in any of its chats), else the
       assistant's own level (default high). A Naota Core chat: Naota Core's level.
    4. Otherwise the level of the card the turn runs on."""
    row = row or {}
    prov = str(prov or "")
    if prov and prov != _chat_selected(mcfg, row)["provider"]:
        return _chat_reasoning(mcfg or {}, prov)
    chat_level = str(row.get("pinned_reasoning") or "").strip()
    if chat_level in engine.REASONING_LEVELS:
        return chat_level
    who = workflow_chat.persona_cua_phien(row) if row else None
    if who and who[0] == "agent":
        return _agent_chat_level(mcfg, row) or _assistant_file_reasoning(row.get("brain") or "brain", who[1])
    if naota_core.is_core_channel(row.get("channel")):
        return _core_reasoning(mcfg or {})
    if not prov:
        return "off"
    return _chat_reasoning(mcfg or {}, prov)


def _assistant_file_reasoning(brain, slug) -> str:
    """Effort level written in an assistant's file; the assistant default when the file cannot be read."""
    try:
        meta = _read_md(_agents_dir(brain) / f"{slug}.md")[0]
        return _agent_reasoning(meta)
    except Exception:  # noqa: BLE001 - unreadable file: fall back to the default level
        return AGENT_REASONING_DEFAULT


# Providers an AGENT can REALLY run on. Not every provider of the Models page: aux_engine can only build engines
# for these (see _build_codex/_build_gemini/_build_api). Offering antigravity-cli or ollama in an agent's model
# picker would be an empty promise, the agent silently running on Claude instead. The Studio page draws its
# picker from this list, so a provider newly supported by aux_engine only needs its name added here.
AGENT_PROVIDERS = (
    "anthropic-cli", "openai-oauth", "grok-cli", "antigravity-cli",
    "openrouter", "anthropic-api", "openai", "gemini", "groq", "deepseek", "ollama",
    # Self-hosted models can take background work for agents too; leaving them out would mean a model installed
    # at home could only be chatted with by hand, never handed to an agent or a workflow.
    "ollama-local", "openai-compat", "anthropic-compat", "muse",
)


def _agent_model_provider(model: str, provider: str = "") -> str:
    """Which provider runs an agent configured with `model`.

    An agent that STORES its provider gets exactly that one: the same model name can belong to two vendors
    (`gemini-2.5-pro` on Gemini CLI and Gemini API, `claude-*` on Claude Code and Anthropic API), and guessing
    wrong means the wrong vendor and the wrong bill. Older agents without the field keep the old inference:
    gpt* / -codex is Codex, everything else Claude.
    """
    stored = (provider or "").strip()
    if stored in AGENT_PROVIDERS:
        return stored
    if _is_codex_model(model):
        return "openai-oauth"
    return "anthropic-cli"


def _agent_model_cards(cfg=None) -> list:
    """Cards on which a NEW assistant may get a model, in the Models page usage order. Each is signed in and
    usable by assistants (AGENT_PROVIDERS) and comes with the model it runs (MAIN's model for MAIN, otherwise the
    card's own setting, otherwise its default name), its known models and its light/mid picks
    (`model.auto_background`, chosen by the main brain from that account's list). Read only."""
    if cfg is None:
        cfg = cfgmod.read_settings()
    model_cfg = cfg.get("model") or {}
    usable = {}
    for card in _providers_view(cfg):
        if card.get("configured") and card.get("cli_found") is not False:
            usable[card["id"]] = card
    main = _effective_main(cfg)
    cards = []
    for provider in _routing_order(model_cfg, list(usable)):
        if provider not in usable or provider not in AGENT_PROVIDERS:
            continue
        if provider == "antigravity-cli" and antigravity_cli.naota_off():
            continue
        if provider == main.get("provider"):
            model = main.get("model")
        else:
            model = model_routing.profile(model_cfg, provider).get("model")
        model = str(model or "").strip() or _default_model_name(model_cfg, provider)
        if provider == "openrouter" and not model:
            model = str(model_cfg.get("openrouter_model") or "").strip()
        cards.append({
            "provider": provider,
            "model": model or "",
            "models": list(usable[provider].get("models") or []),
            "picks": dict(model_routing.background_picks(model_cfg, provider)),
        })
    return cards


def _auto_agent_model(meta, body: str = "", cfg=None) -> dict:
    """Frontmatter {model, model_provider[, reasoning]} for a NEW assistant without a model, or {} when it already
    has one, is Naota Core, or no card can run it (see agent_model_pick). Never raises: creating the assistant
    matters more than picking its model."""
    meta = meta or {}
    if meta.get("system") or naota_core.is_core_slug(str(meta.get("slug") or "")):
        return {}
    try:
        cards = _agent_model_cards(cfg)
        return agent_model_pick.choose(meta, body, cards)
    except Exception as exc:  # noqa: BLE001
        print(f"[agent model pick] {type(exc).__name__}: {exc}", file=sys.stderr)
        return {}


def _apply_auto_agent_model(path, keep=None) -> dict:
    """Fill in a model for the assistant file at `path` if it has none: `keep` (its model before a Store update
    restored the pack's copy) or the `_auto_agent_model` pick. Only those keys are touched. Returns what was
    written ({} when nothing was)."""
    target = Path(path)

    def read_unmodelled():
        # The file's (meta, body) while it exists and still has no model, else None.
        if not target.is_file():
            return None
        meta, body = _read_md(target)
        meta = dict(meta or {})
        if str(meta.get("model") or "").strip():
            return None
        return meta, body

    with _AGENT_META_LOCK:
        current = read_unmodelled()
    if current is None:
        return {}
    # Choosing reads settings and cards, so it happens outside the lock; the file is re-read before writing.
    carried = {key: value for key, value in (keep or {}).items()
               if key in ("model", "model_provider", "reasoning") and value}
    choice = carried if carried.get("model") else _auto_agent_model(*current)
    with _AGENT_META_LOCK:
        current = read_unmodelled()
        if current is None or not choice:
            return {}
        meta, body = current
        meta.update(choice)
        _write_md(target, meta, body)
    return choice


# Assistants a Store pack drops into the brain get their model right after copying (pack_vault.cai).
pack_vault.AGENT_MODEL_HOOK = lambda path, keep: _apply_auto_agent_model(path, keep=keep)


# Subscriptions out of quota: provider -> epoch until which a chat PINNED to that provider runs on the main
# chat's model instead. The chat turn sets it when an engine reports "usage limit reached", using the reset time
# given or one hour otherwise. Only the pin falls back; the main model itself never changes.
_PIN_LIMITED: dict = {}
# Antigravity was absent until 05/11/2026, so an out-of-quota `agy` turn marked nothing and a chat pinned to it
# kept failing every turn instead of moving to the main card.
_LIMIT_ENGINE_PROVIDER = {"claude-code": "anthropic-cli", "codex": "openai-oauth", "grok-cli": "grok-cli",
                          "antigravity-cli": "antigravity-cli"}
PIN_LIMIT_DEFAULT_S = 3600
# provider -> plan account id the latest chat engine of that provider used (plan_accounts). When that turn then
# reports "out of quota", this is the account put to rest.
_PLAN_ACCOUNT_LAST: dict = {}


def _plan_account_apply(engine, provider: str, mcfg=None) -> str:
    """Point a chat engine at the plan account that should run now (account 1 when there is no other)."""
    try:
        model_cfg = (cfgmod.read_settings().get("model") or {}) if mcfg is None else mcfg
        account_id = plan_accounts.apply(engine, provider, model_cfg)
    except Exception as exc:  # noqa: BLE001 - account choice must never block a chat turn
        print(f"[plan accounts] {provider}: {type(exc).__name__}: {exc}", file=sys.stderr)
        account_id = plan_accounts.MAIN
    _PLAN_ACCOUNT_LAST[provider] = account_id
    return account_id


def _note_pin_limit(engine_hint: str, reset_epoch: float = 0.0, now: float = None, account: str = None) -> None:
    provider = _LIMIT_ENGINE_PROVIDER.get(str(engine_hint or ""))
    if not provider:
        return
    if now is None:
        now = time.time()
    if reset_epoch and reset_epoch > now:
        until = float(reset_epoch)
    else:
        until = now + PIN_LIMIT_DEFAULT_S
    # Rest the account that ran out. While another account of the same plan can still run, the plan is not out of
    # quota and nothing gets pinned away from it. `account` is the failing turn's account; without it the last
    # account any turn picked stands in (another chat may have chosen differently since).
    try:
        spent = account or _PLAN_ACCOUNT_LAST.get(provider, plan_accounts.MAIN)
        model_routing.mark_rest(provider, spent, until=until, persist=True)
        if plan_accounts.in_use(provider):  # Claude on an API key has no second account to switch to
            model_cfg = cfgmod.read_settings().get("model") or {}
            if plan_accounts.has_extra(model_cfg, provider) and plan_accounts.usable(model_cfg, provider, now):
                return
    except Exception as exc:  # noqa: BLE001
        print(f"[plan accounts] rest {provider}: {type(exc).__name__}: {exc}", file=sys.stderr)
    _PIN_LIMITED[provider] = until


def _plan_main_signed_in(provider: str) -> None:
    """Account 1 of a plan card has just signed in. The owner may have used ANOTHER account after the old one
    ran out, so that account's rest and the plan's out-of-quota mark are dropped. Signing the same empty account
    in again costs nothing: the next turn hits the limit before writing anything and moves on (spec 6.4)."""
    try:
        model_routing.clear_rest(provider, plan_accounts.MAIN)
    except Exception as exc:  # noqa: BLE001 - a sign-in must not fail because of this
        print(f"[plan accounts] clear rest {provider}: {type(exc).__name__}: {exc}", file=sys.stderr)
    # A fresh sign-in (2026-11-12) lifts the quota and signed-out marks at once, and makes the next loss worth
    # telling the owner about again.
    for marks in (_PIN_LIMITED, _SIGNED_OUT, _SIGNED_OUT_TOLD):
        marks.pop(provider, None)
    # Claude Code signing in takes back the top spot it gave up; any other card that can run now lets a Claude
    # Code that cannot run step down.
    _routing_main_fix(signed_in=provider == "anthropic-cli")


def _clear_pin_limit(provider: str, lift_lock: bool = True) -> bool:
    """The owner picked this card deliberately (made it MAIN, pinned a chat to it, or pressed "Use again now"),
    so its out-of-quota mark is lifted and the next turn tries it. A plan that is truly still empty refuses
    before writing anything and the turn moves to the next card (spec 6.4), so the try costs one quick refusal.

    Previously a mark could outlive the quota it described (a far reset epoch, or a refusal caused by another
    card): every turn skipped the card the owner had just chosen and landed on one that was itself out of quota,
    with no way to undo it from the page. Returns True when any mark was lifted."""
    key = str(provider or "")
    lifted = _PIN_LIMITED.pop(key, None) is not None
    try:
        # Clear the usage ring's "ran out" mark as well. It used to survive the pick and keep the ring red for up
        # to an hour after the owner moved to a model the plan still served (owner's report, Team plan at 66%).
        plan_limits.clear_het(key)
    except Exception as exc:  # noqa: BLE001
        print(f"[routing] clear ring mark {key}: {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        model_cfg = cfgmod.read_settings().get("model") or {}
        several_accounts = plan_accounts.in_use(key) and plan_accounts.has_extra(model_cfg, key)
        if not several_accounts:
            model_routing.clear_rest(key, plan_accounts.MAIN)  # single account: its rest is the card's rest
    except Exception as exc:  # noqa: BLE001 - lifting a mark must never fail the owner's click
        print(f"[routing] clear limit {key}: {type(exc).__name__}: {exc}", file=sys.stderr)
    if lift_lock and plan_ban.clear(key):  # the owner saw the lock notice and still chose the card
        lifted = True
    signed_out_lifted = _SIGNED_OUT.pop(key, None) is not None
    return signed_out_lifted or lifted


# Plan cards that lost their SIGN-IN (owner's report 12/11/2026: a customer's bot on an agent set to ChatGPT):
# provider -> epoch until which turns skip the card, the same way they skip a plan out of quota. Before, only a
# quota refusal moved a turn on, so a signed-out plan refused every turn even with another model signed in. Kept
# apart from `_PIN_LIMITED` so the page never calls a card that needs a sign-in "out of quota until 12:40".
# Memory only: after a restart the first turn finds out again for the price of one quick refusal. Cleared by
# signing in, by choosing the card on purpose (`_clear_pin_limit`), or by itself after `signin_loss.RETRY_S`,
# when a turn tries the card again.
_SIGNED_OUT: dict = {}
# provider -> when the owner was last told, so a card that stays signed out rings once a day, not once per window.
_SIGNED_OUT_TOLD: dict = {}
SIGNED_OUT_NOTICE_EVERY_S = 24 * 3600


def _signed_out_until(provider: str, now: float = None) -> float:
    """Epoch until which `provider` is known to be signed out; 0 when it is not (or that window has passed).

    Since 2026-12-03 Claude Code also counts as signed out while its CLI reports account 1 is not signed in
    (`_claude_not_signed_in`), so chat turns, pinned assistants, workflow steps and team turns skip it up front."""
    key = str(provider or "")
    if now is None:
        now = time.time()
    if plan_ban.paused(key):
        # The provider locked one of this card's accounts. Everything that skips a signed-out card skips this one
        # too, until the owner switches that account off or picks the card again (plan_ban).
        return now + signin_loss.RETRY_S
    until = float(_SIGNED_OUT.get(key, 0) or 0)
    if until > now:
        return until
    _SIGNED_OUT.pop(key, None)
    if key == "anthropic-cli" and _claude_not_signed_in():
        return now + signin_loss.RETRY_S
    return 0.0


def _claude_not_signed_in(mcfg=None) -> bool:
    """True when Claude Code's latest own answer (`claude auth status`) says account 1 is not signed in.

    The case behind it: a machine with only OpenRouter connected and a `claude` that was installed but never
    signed in. The server still counted Claude Code as connected (it has no key to inspect) and kept it MAIN, while
    the Models page, which asks the CLI, showed OpenRouter as MAIN. Every chat turn ran `claude` first, got "Not
    logged in · Please run /login", then fell to OpenRouter with "Claude Code lost its sign-in", and the status bar
    said no AI model was connected. Claude Code on an API key or a long-lived token does not depend on that login,
    and a card with extra accounts is left to plan_accounts, which tracks each account's sign-in.

    A Claude Code that stepped aside (`_routing_main_stand_aside`) keeps counting as not signed in after the CLI's
    answer goes stale, until the CLI says otherwise: the health round only asks again once a login file appears, so
    a stale answer would otherwise push pinned assistants, team turns and workflow steps back onto `claude` every
    half hour."""
    verdict = claude_cli.last_signed_in()
    if verdict is True:
        return False
    try:
        settings = cfgmod.read_settings()
        if _claude_own_credential(settings):
            return False
        saved_model = settings.get("model") or {}
        model_cfg = saved_model if mcfg is None else mcfg
        stepped_aside = "anthropic-cli" in (model_cfg.get("main_stood_aside"), saved_model.get("main_stood_aside"))
        if verdict is None and not stepped_aside:
            return False
        if plan_accounts.in_use("anthropic-cli") and plan_accounts.has_extra(model_cfg, "anthropic-cli"):
            return False
    except Exception:  # noqa: BLE001 - when unsure, the card gets tried as before
        return False
    return True


def _claude_own_credential(settings) -> bool:
    """True when Claude Code runs on a credential kept by Naota (API key or long-lived token), not the CLI login."""
    mode = claude_auth.che_do(settings)
    if mode == claude_auth.API_KEY:
        return bool(claude_auth.api_key(settings))
    if mode == claude_auth.TOKEN:
        return bool(claude_auth.oauth_token(settings))
    return False


def _routing_main_stand_aside(cfg) -> bool:
    """Move Claude Code off MAIN while its CLI reports no sign-in and some other card can run. Returns True when
    cfg was changed.

    Claude Code is the default MAIN, so a newcomer who only connects OpenRouter has it on top without choosing it.
    The Models page lists only signed-in cards and showed OpenRouter as MAIN, while routing, the status bar and the
    composer followed the saved order. This brings the saved order in line with the page: the first runnable card
    goes on top and `model.main_stood_aside` records that Claude Code stepped down, so it can return once signed in
    (`_routing_main_return`). With no other runnable card nothing moves and the turn shows Claude Code's own error,
    as before. Other plan cards are MAIN only by the owner's choice and keep the reroute of a refused turn
    (`_chat_next_route`)."""
    model_cfg = cfg.setdefault("model", {})
    current = model_routing.main_provider(model_cfg)
    if current != "anthropic-cli" or not _claude_not_signed_in(model_cfg):
        return False
    connected = _routing_connected_ids(cfg)
    replacement = next((candidate for candidate in _routing_order(model_cfg, connected)
                        if candidate != current and candidate in connected and _route_ready(model_cfg, candidate)),
                       None)
    if replacement is None:
        return False
    previous_order = model_routing.stored_order(model_cfg)
    model_routing.promote(model_cfg, replacement)
    _sync_legacy_engine(model_cfg)
    model_cfg["main_stood_aside"] = current
    # Remember the full order so the return restores it exactly and no fallback card shifts.
    model_cfg["main_stood_aside_order"] = previous_order
    print(f"[routing] {current} is not signed in: {replacement} is MAIN until it is", file=sys.stderr)
    return True


def _routing_main_return(cfg, signed_in: bool = False) -> bool:
    """Put Claude Code back on MAIN once it is signed in again after `_routing_main_stand_aside` demoted it.
    `signed_in` means account 1 just signed in on the Models page, which is proof enough; otherwise the CLI must
    confirm. A card the owner removed from the order in the meantime is simply forgotten. True when cfg changed."""
    model_cfg = cfg.setdefault("model", {})
    stepped = str(model_cfg.get("main_stood_aside") or "")
    if not stepped:
        return False
    current_order = model_routing.stored_order(model_cfg)
    if stepped not in current_order:
        _routing_forget_stood_aside(model_cfg)
        return True
    try:
        ready = signed_in or claude_cli.last_signed_in() is True or _claude_own_credential(cfg)
    except Exception:  # noqa: BLE001
        ready = False
    if not ready:
        return False
    current_order = model_routing.stored_order(model_cfg)
    saved = [card for card in (model_cfg.get("main_stood_aside_order") or []) if card in current_order]
    # If nothing was reordered since stepping aside (cards may only have dropped off or been appended), the old order
    # is restored whole.
    unchanged = False
    if saved:
        head = current_order[0]
        unchanged = [card for card in current_order if card in saved] == [head, *(c for c in saved if c != head)]
    if unchanged and saved[0] == stepped:
        model_routing.set_order(model_cfg, saved + [card for card in current_order if card not in saved])
        _sync_legacy_engine(model_cfg)
    elif model_routing.main_provider(model_cfg) != stepped:
        model_routing.promote(model_cfg, stepped)
        _sync_legacy_engine(model_cfg)
    _routing_forget_stood_aside(model_cfg)
    print(f"[routing] {stepped} is signed in: it is MAIN again", file=sys.stderr)
    return True


def _routing_forget_stood_aside(m: dict) -> None:
    for field in ("main_stood_aside", "main_stood_aside_order"):
        m.pop(field, None)


def _routing_owner_chose_main(m: dict, provider: str) -> None:
    """The owner placed `provider` on top by hand, so a card that stepped aside stops reclaiming the top by itself.
    Only an explicit pick counts (MAIN picker, new head of the usage order); saving MAIN's model or effort does not."""
    stepped = m.get("main_stood_aside")
    if stepped and stepped != provider:
        _routing_forget_stood_aside(m)


def _claude_word_worth_asking() -> bool:
    """Should `_routing_main_fix(ask_claude=True)` run `claude auth status` right now?"""
    settings = cfgmod.read_settings()
    model_cfg = settings.get("model") or {}
    stepped_aside = model_cfg.get("main_stood_aside") == "anthropic-cli"
    if not stepped_aside and model_routing.main_provider(model_cfg) != "anthropic-cli":
        return False
    if _claude_own_credential(settings) or not find_claude_cli():
        return False
    recent = claude_cli.last_signed_in(max_age=claude_cli.SIGNIN_WORD_MAX_AGE / 3)
    if recent is not None:
        return False
    has_login_file = connect_health.probe_claude_credentials()[0]
    # Ask when the file suggests the answer would flip: an aside Claude that now has a login file, or a MAIN
    # Claude whose login file is gone.
    return has_login_file if stepped_aside else not has_login_file


def _routing_main_fix(ask_claude: bool = False, signed_in: bool = False) -> bool:
    """Run `_routing_main_return` and then `_routing_main_stand_aside` on the saved settings, saving on change.

    `ask_claude`: first ask the CLI (`claude auth status`; worker thread only, it can take seconds) if its answer is
    missing or stale and the login file hints the answer would change something: a MAIN Claude Code with no login
    file, or a stepped-aside one that now has it. The file never decides by itself (Claude Code can also sign in
    with an API key in its own config or an `apiKeyHelper`); it only spares a signed-in machine a CLI call every
    round. The health round calls this every 10 minutes. `signed_in`: account 1 just signed in. Never raises."""
    try:
        if ask_claude and _claude_word_worth_asking():
            claude_cli.auth_status(bo_qua_cache=True)
        with cfgmod._SETTINGS_LOCK:
            settings = cfgmod.read_settings()
            changed = _routing_main_return(settings, signed_in=signed_in)
            # Right after a sign-in the CLI's answer may still predate it, so do not demote on it.
            if not signed_in and _routing_main_stand_aside(settings):
                changed = True
            if changed:
                cfgmod.write_settings(settings)
            return changed
    except Exception as exc:  # noqa: BLE001 - turn-by-turn routing still skips the card
        print(f"[routing] main stand-aside: {type(exc).__name__}: {exc}", file=sys.stderr)
        return False


class _ModelText(str):
    """A refusal the MODEL wrote as its answer, forwarded as an error string (`_tg_signin_answer`). Its wording
    can come from a customer, so it never counts as the provider locking the account (plan_ban)."""


def _lock_text(text) -> bool:
    """True when an engine's own error says the provider locked the plan account (plan_ban)."""
    if isinstance(text, _ModelText):
        return False
    return plan_ban.is_ban_error(text)


def _signin_lost_text(provider: str, text, answer: bool = False) -> bool:
    """True when an engine error (or, with `answer`, its full answer) says plan card `provider` lost its sign-in.
    Only the four plan cards can lose a sign-in, and a quota message never counts as one."""
    key = str(provider or "")
    if key not in _ROUTING_PLAN_PROVIDERS:
        return False
    if not str(text or "").strip():
        return False
    if not answer and _lock_text(text):
        return True  # locked account: `_note_signin_lost` will pause the card (plan_ban)
    try:
        is_quota = _subscription_limit_event(str(text), _NHA_SANG_ENGINE.get(key, ""))[0]
    except Exception:  # noqa: BLE001 - leave it to the detector below
        is_quota = False
    if is_quota:
        return False
    return signin_loss.is_signin_error(text, answer=answer)


def _signin_lost_message(provider: str, raw="") -> str:
    """Text the owner sees when a plan card lost its sign-in and no other route picked up the turn."""
    name = _route_name(provider)
    detail = " ".join(str(raw or "").split())[:200]
    if plan_ban.paused(provider):
        return localefmt.chu(
            f"⚠ {name}: tài khoản đang dùng bị nhà cung cấp khoá nên lượt này chưa chạy. Naota đã tạm ngắt {name}, "
            f"không tự chuyển sang tài khoản khác; xem thông báo ở chuông để biết cách làm tiếp. (Chi tiết: {detail})",
            f"⚠ {name}: the account in use was locked by its provider, so this turn did not run. Naota paused {name} "
            f"and will not move to another account of it; the bell notice says what to do next. (Details: {detail})")
    vi_tail = f" (Chi tiết: {detail})" if detail else ""
    en_tail = f" (Details: {detail})" if detail else ""
    return localefmt.chu(
        f"⚠ {name} mất đăng nhập nên lượt này chưa chạy. Vào trang Models đăng nhập lại {name}, hoặc chọn model khác."
        + vi_tail,
        f"⚠ {name} lost its sign-in, so this turn did not run. Sign in to {name} again on the Models page, or pick "
        "another model." + en_tail)


def _claude_login_to_token(account: str = None, now: float = None) -> bool:
    """Claude Code account 1 ran on the machine login with the long-lived token as a backup
    (claude_auth.login_first) and the login has expired: the token takes over and the card is NOT marked signed
    out. Returns True when that happened.

    The owner is told once a day: turns keep running, but claude.ai connectors (Gmail, Calendar, Drive...) stay off
    until a new sign-in, since a token cannot load them."""
    try:
        ran_on = account or _PLAN_ACCOUNT_LAST.get("anthropic-cli", plan_accounts.MAIN)
        if ran_on != plan_accounts.MAIN:
            return False
        if not claude_auth.note_login_failed(now):
            return False
    except Exception as exc:  # noqa: BLE001 - fall back to marking the card as before
        print(f"[claude auth] login to token: {type(exc).__name__}: {exc}", file=sys.stderr)
        return False
    # The warm pool needs no flush: a warm `claude` is keyed on the credentials it started with (claude_warm
    # `auth_env`), so token turns never reuse a process that was started on the login.
    claude_cli.auth_quen_cache()
    print("[claude auth] the login is gone: Claude Code runs on the long-lived token, claude.ai connectors are off",
          file=sys.stderr)
    when = time.time() if now is None else now
    day = time.strftime("%Y-%m-%d", time.localtime(when))
    try:
        inbox.add(localefmt.chu(
            "Phiên đăng nhập claude.ai của Claude Code trên máy này đã hết, Naota chuyển sang token dài hạn nên bot và "
            "việc nền vẫn chạy. Riêng các kết nối thêm trên claude.ai (Gmail, Lịch, Drive...) tạm tắt. Muốn dùng lại, "
            "vào trang Models, thẻ Claude Code, bấm Bật kết nối claude.ai.",
            "Claude Code's claude.ai sign-in on this machine has ended. Naota switched to the long-lived token, so bots "
            "and background work keep running. Only the connectors added on claude.ai (Gmail, Calendar, Drive...) are "
            "off for now. To use them again, open the Models page, Claude Code card, and click Turn on claude.ai "
            "connectors."),
            dedup=f"claude-login-to-token:{day}", kind="system", source="engine")
    except Exception as exc:  # noqa: BLE001 - a lost notice never fails the turn
        print(f"[claude auth] login to token notice: {type(exc).__name__}: {exc}", file=sys.stderr)
    return True


def _note_signin_lost(provider: str, account: str = None, now: float = None, text: str = "") -> None:
    """A turn on plan card `provider` was refused for a lost sign-in: turns skip the card for
    `signin_loss.RETRY_S`.

    On a card with several accounts only the refused account rests; the card itself is marked only when no other
    account can run (like `_note_pin_limit` does for quota). The owner gets one inbox notice. Never raises: noting
    a failure must not cause a second one.

    If `text` (the refusal) says the provider LOCKED the account, the whole card is paused instead and none of its
    other accounts is tried (plan_ban)."""
    key = str(provider or "")
    if key not in _ROUTING_PLAN_PROVIDERS:
        return
    if now is None:
        now = time.time()
    ran_on = account or _PLAN_ACCOUNT_LAST.get(key, plan_accounts.MAIN)
    if text and _lock_text(text):
        plan_ban.trip(key, ran_on, text, now=now)
        return
    if key == "anthropic-cli" and _claude_login_to_token(account, now):
        return
    until = now + signin_loss.RETRY_S
    try:
        if plan_accounts.in_use(key):
            model_cfg = cfgmod.read_settings().get("model") or {}
            if plan_accounts.has_extra(model_cfg, key):
                model_routing.mark_rest(key, ran_on, until=until)
                if plan_accounts.usable(model_cfg, key, now):
                    return
    except Exception as exc:  # noqa: BLE001
        print(f"[routing] signed out {key}: {type(exc).__name__}: {exc}", file=sys.stderr)
    newly_marked = not _signed_out_until(key, now)
    _SIGNED_OUT[key] = until
    if newly_marked:
        print(f"[routing] {key} lost its sign-in: turns use the next card for {int(signin_loss.RETRY_S)} s",
              file=sys.stderr)
    last_told = float(_SIGNED_OUT_TOLD.get(key, 0) or 0)
    if now - last_told < SIGNED_OUT_NOTICE_EVERY_S:
        return
    _SIGNED_OUT_TOLD[key] = now
    try:
        name = _route_name(key)
        day = time.strftime("%Y-%m-%d", time.localtime(now))
        inbox.add(localefmt.chu(
            f"{name} mất đăng nhập. Naota đang chạy bằng model khác đã kết nối (nếu có). "
            f"Vào trang Models đăng nhập lại {name} để dùng lại model này.",
            f"{name} lost its sign-in. Naota is running on another connected model (if there is one). "
            f"Sign in to {name} again on the Models page to use this model again."),
            dedup=f"signed-out:{key}:{day}", kind="system")
    except Exception as exc:  # noqa: BLE001 - a lost notice never fails the turn
        print(f"[routing] signed-out notice {key}: {type(exc).__name__}: {exc}", file=sys.stderr)


def _note_api_limit(mcfg, prov: str, key: str, raw: str = "", seconds: float = 0.0) -> None:
    """An API key hit its quota during a chat turn. Rest that key so this turn and later ones use the provider's
    next key, or the next card when there is none."""

    def rest_seconds():
        return seconds or aux_engine.cooldown_for(raw) or aux_engine.COOLDOWN_QUOTA_S

    try:
        if prov in adv_keys.PROVIDERS:
            with cfgmod._SETTINGS_LOCK:
                settings = cfgmod.read_settings()
                rotated = adv_keys.rest_and_rotate(settings["model"], prov, key, rest_seconds())
                if rotated:
                    cfgmod.write_settings(settings)
                    _PROV_MODELS_CACHE.pop(prov, None)
            return
        key_field = (_provider_def(prov) or {}).get("key_field") or ""
        account = model_routing.account_for_key(mcfg or {}, prov, key, key_field)
        if account:
            model_routing.mark_rest(prov, account["id"], seconds=rest_seconds())
    except Exception as exc:  # noqa: BLE001
        print(f"[routing] rest {prov}: {type(exc).__name__}: {exc}", file=sys.stderr)


# Spec 6.4: a chat turn that runs out of quota before it writes a word or calls a tool is rerun at once on the
# next route (another account of the same card, then the next card in the usage order), up to this many hops.
REROUTE_MAX_HOPS = 3
# Step-list lines Naota writes by itself; they are not the model's tool calls.
_REROUTE_QUIET_TOOLS = ("naota_nen_mach", "naota_autoshrink")
_ROUTE_SHORT = {"anthropic-cli": "Claude Code", "openai-oauth": "ChatGPT", "grok-cli": "Grok Build",
                "antigravity-cli": "Antigravity"}


class _RerouteText(str):
    """Returned by `_do_turn` when the turn has to run again elsewhere: no answer, just the next route."""
    reroute = None


def _route_name(prov: str) -> str:
    short = _ROUTE_SHORT.get(prov)
    if short:
        return short
    api_name = _api_label(prov)
    if api_name != prov:
        return api_name
    return (_provider_def(prov) or {}).get("label") or prov


def _route_account_no(mcfg, prov: str, key: str = ""):
    """(1-based number, label) of the account a route uses: the plan account chosen now, or the given API key.
    (0, "") when it cannot be found."""

    def position(entries, matches):
        for index, entry in enumerate(entries):
            if matches(entry):
                return index
        return None

    try:
        if prov in adv_keys.PROVIDERS:
            return adv_keys.account_no(mcfg, prov, key)
        if plan_accounts.supported(prov):
            entries = plan_accounts.accounts(mcfg, prov)
            wanted = key if key != "" else (plan_accounts.pick(mcfg, prov) or {}).get("id")
            index = position(entries, lambda entry: entry["id"] == wanted)
            if index is None:
                return 0, ""
            return index + 1, entries[index]["label"]
        key_field = (_provider_def(prov) or {}).get("key_field") or ""
        entries = model_routing.accounts(mcfg, prov, key_field)
        index = position(entries, lambda entry: bool(key) and entry.get("key") == key)
        if index is None:
            return 0, ""
        return index + 1, entries[index].get("label") or ""
    except Exception:  # noqa: BLE001 - without a number the status line is just shorter
        return 0, ""


def _route_model(mcfg, prov: str):
    """Model a reroute runs `prov` with: MAIN's model for MAIN, else the card's own (OpenRouter's fallback too)."""
    model = model_routing.profile(mcfg, prov).get("model") or ""
    if prov == model_routing.main_provider(mcfg):
        model = _effective_main({"model": mcfg}).get("model") or model
    if prov == "openrouter":
        model = model or mcfg.get("openrouter_model")
    return model


def _same_card_route(mcfg, failed: str, spec: dict, failed_key: str, failed_account, reason: str):
    """Another account (or key) of the card that just failed, as ((prov, kind, key, ref), mcfg), else (None, mcfg).
    The returned settings can be fresher than `mcfg` when a gateway rotated its key on disk."""
    if reason == "overload":
        # All accounts of a card hit the same busy servers: go straight to the next card.
        return None, mcfg
    if plan_accounts.in_use(failed) and plan_accounts.has_extra(mcfg, failed) and _route_ready(mcfg, failed):
        nxt = plan_accounts.pick(mcfg, failed)
        ran_on = failed_account or _PLAN_ACCOUNT_LAST.get(failed, plan_accounts.MAIN)
        if nxt and nxt["id"] != ran_on:
            return (failed, spec.get("kind", "cli"), "", nxt["id"]), mcfg
        return None, mcfg
    if failed in adv_keys.PROVIDERS:
        fresh = cfgmod.read_settings().get("model") or {}  # _note_api_limit just rotated the gateway on disk
        next_key = _provider_key(fresh, spec) if _route_ready(fresh, failed) else ""
        if next_key and next_key != failed_key:
            return (failed, "api", next_key, next_key), fresh
        return None, mcfg
    if spec.get("kind") == "api" and failed not in _ROUTING_SINGLE_KEY and _route_ready(mcfg, failed):
        next_key = _provider_key(mcfg, spec)
        if next_key and next_key != failed_key:
            return (failed, "api", next_key, next_key), mcfg
    return None, mcfg


def _chat_next_route(mcfg, failed: str, failed_key: str = "", tried=(), failed_account: str = None,
                     reason: str = "quota") -> dict:
    """Where a chat turn that ran out of quota goes next; {} when nothing is left.

    `reason="signin"` (2026-11-12): the card lost its sign-in instead (`_note_signin_lost` has already marked it);
    the route is picked the same way, only the status line differs. `reason="overload"`: the provider stayed busy
    through the engine's own retries, so the next CARD is tried, never another account of the same card.

    The failing account already rests (`_note_pin_limit`, `_note_api_limit`), so `_route_ready` and the account
    pickers pass over it. The same card comes first while it has a runnable account, then the usage order,
    skipping cards already tried this turn. Returns {'route': (prov, kind, key, model), 'status': str,
    'tried': [...]}; nothing saved is changed."""
    earlier = tried or ()
    tried = list(earlier)
    if failed and failed not in earlier:
        tried.append(failed)
    spec = _provider_def(failed) or {}
    # Claude Code's login just expired and the long-lived token took over (`_claude_login_to_token`): rerun this
    # very turn on the same card right away. Only once; a refusal on the token marks the card as usual.
    try:
        token_took_over = (reason == "signin" and failed == "anthropic-cli" and not _signed_out_until(failed)
                           and claude_auth.token_took_over())
        if token_took_over:
            note = localefmt.chu("Đang dùng Claude Code bằng token dài hạn vì phiên đăng nhập claude.ai đã hết.",
                                 "Using Claude Code on the long-lived token because the claude.ai sign-in "
                                 "has ended.")
            return {"route": (failed, spec.get("kind", "cli"), "", _route_model(mcfg, failed)), "tried": tried,
                    "status": note}
    except Exception as exc:  # noqa: BLE001
        print(f"[routing] claude token takeover: {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        sibling, mcfg = _same_card_route(mcfg, failed, spec, failed_key, failed_account, reason)
    except Exception as exc:  # noqa: BLE001
        print(f"[routing] next account {failed}: {type(exc).__name__}: {exc}", file=sys.stderr)
        sibling = None
    if sibling:
        prov, kind, key, ref = sibling
        model = _route_model(mcfg, prov)
        if kind == "api":
            old_ref = failed_key
        else:
            old_ref = failed_account or _PLAN_ACCOUNT_LAST.get(prov, plan_accounts.MAIN)
        old_no, old_label = _route_account_no(mcfg, prov, old_ref)
        new_no, new_label = _route_account_no(mcfg, prov, ref)
        if reason == "signin":
            cause_vi, cause_en = "mất đăng nhập", "lost its sign-in"
        else:
            cause_vi, cause_en = "hết lượt", "is out of quota"
        card = _route_name(prov)
        if kind == "api":
            new_name = new_label or f"key {new_no}"
            old_name = old_label or f"key {old_no}"
            status = localefmt.chu(f"Đang dùng {card} ({new_name}) vì {old_name} {cause_vi}.",
                                   f"Using {card} ({new_name}) because {old_name} {cause_en}.")
        else:
            status = localefmt.chu(
                f"Đang dùng {card} ({new_label or f'tài khoản {new_no}'}) vì "
                f"{old_label or f'tài khoản {old_no}'} {cause_vi}.",
                f"Using {card} ({new_label or f'account {new_no}'}) because "
                f"{old_label or f'account {old_no}'} {cause_en}.")
        return {"route": (prov, kind, key, model), "status": status, "tried": tried}
    try:
        connected = _routing_connected_ids(cfgmod.read_settings())
        signed_in = set(connected)
    except Exception:  # noqa: BLE001
        connected = signed_in = None
    for candidate in _routing_order(mcfg, connected):
        if candidate in tried:
            continue
        if signed_in is not None and candidate not in signed_in:
            continue
        if not _route_ready(mcfg, candidate):
            continue
        cand_spec = _provider_def(candidate) or {}
        to_name, from_name = _route_name(candidate), _route_name(failed)
        if reason == "signin":
            status = localefmt.chu(f"Đang dùng {to_name} vì {from_name} mất đăng nhập.",
                                   f"Using {to_name} because {from_name} lost its sign-in.")
        elif reason == "overload":
            status = localefmt.chu(f"Đang dùng {to_name} vì {from_name} đang quá tải.",
                                   f"Using {to_name} because {from_name} is overloaded.")
        else:
            status = localefmt.chu(f"Đang dùng {to_name} vì {from_name} hết lượt.",
                                   f"Using {to_name} because {from_name} is out of quota.")
        route = (candidate, cand_spec.get("kind", "cli"), _provider_key(mcfg, cand_spec),
                 _route_model(mcfg, candidate))
        return {"route": route, "status": status, "tried": tried}
    return {}


def _pin_limited_until(provider: str, now: float = None) -> float:
    """Epoch until which `provider` is out of quota for pinned chats; 0 when it can be used.

    The mark is set once no account of a plan could run. An account signed in or switched on since (the owner adds
    one right after account 1 runs dry) lifts it immediately rather than at account 1's reset; before, every chat
    kept skipping the plan card and landed on a backup card that was not signed in."""
    key = str(provider or "")
    if now is None:
        now = time.time()
    until = float(_PIN_LIMITED.get(key, 0) or 0)
    if until <= now:
        return 0.0
    try:
        if plan_accounts.in_use(key):
            model_cfg = cfgmod.read_settings().get("model") or {}
            if plan_accounts.has_extra(model_cfg, key) and plan_accounts.usable(model_cfg, key, now):
                _PIN_LIMITED.pop(key, None)
                return 0.0
    except Exception as exc:  # noqa: BLE001 - keep the mark if the account list is unreadable
        print(f"[plan accounts] pin {key}: {type(exc).__name__}: {exc}", file=sys.stderr)
    return until


def _agent_chat_key(brain, slug) -> str:
    """Settings key (`model.agent_chats`) of one assistant's chat pin: normalised brain plus slug."""
    brain_id = _brain_key(brain or "brain")
    return model_routing.agent_chat_key(brain_id, slug)


def _agent_chat_pin(mcfg, brain, slug) -> dict:
    """{'provider','model'} the owner pinned for chatting with this assistant, or {}."""
    pin_key = _agent_chat_key(brain, slug)
    return model_routing.agent_chat_pin(mcfg or {}, pin_key)


def _write_agent_chat(brain, slug, change, clearing: bool) -> None:
    """Run `change(model_section, key)` on one assistant's chat pins and save. Only `model.agent_chats` moves: the
    assistant file, the Models page and background runs are untouched. Blocking, so call it from a worker."""
    pin_key = _agent_chat_key(brain, slug)
    with cfgmod._SETTINGS_LOCK:
        settings = cfgmod.read_settings()
        model_cfg = settings.setdefault("model", {})
        nothing_to_clear = clearing and pin_key not in (model_cfg.get("agent_chats") or {})
        if nothing_to_clear:
            return  # skip the write entirely
        change(model_cfg, pin_key)
        cfgmod.write_settings(settings)


def _set_agent_chat_pin(brain, slug, provider: str, model: str) -> None:
    """Set one assistant's chat model pin, or clear it with an empty provider; the effort pin is kept."""

    def apply(model_cfg, pin_key):
        model_routing.set_agent_chat_pin(model_cfg, pin_key, provider, model)

    _write_agent_chat(brain, slug, apply, clearing=not provider)


def _set_agent_chat_reasoning(brain, slug, level: str) -> None:
    """Set one assistant's chat effort pin, or clear it with ""; the model pin is kept."""

    def apply(model_cfg, pin_key):
        model_routing.set_agent_chat_reasoning(model_cfg, pin_key, level)

    _write_agent_chat(brain, slug, apply, clearing=not level)


def _clear_agent_chat_pins(brain, slug) -> None:
    """Remove both chat pins of an assistant: it goes back to its settings (also used on delete so a recreated
    assistant starts clean)."""

    def wipe(model_cfg, pin_key):
        model_routing.set_agent_chat_pin(model_cfg, pin_key, "", "")
        model_routing.set_agent_chat_reasoning(model_cfg, pin_key, "")

    _write_agent_chat(brain, slug, wipe, clearing=True)


def _partner_slug(row):
    """Slug of the assistant whose chat `row` is, or None for any other chat."""
    who = workflow_chat.persona_cua_phien(row or {})
    if who and who[0] == "agent":
        return who[1]
    return None


def _agent_chat_level(mcfg, row) -> str:
    """Effort pinned for chatting with this chat's assistant; "" when none or when it is not a partner chat."""
    slug = _partner_slug(row)
    if slug is None:
        return ""
    pin_key = _agent_chat_key((row or {}).get("brain") or "brain", slug)
    return model_routing.agent_chat_reasoning(mcfg or {}, pin_key)


def _heal_agent_chat_pin(row, mcfg, brain, model: str) -> None:
    """Codex self-heal for partner chats: when the chat runs on the partner's chat pin and that ChatGPT model left
    the catalog, fix the pin as well, or every turn would read the stale model again. Blocking (worker thread)."""
    slug = _partner_slug(row)
    if slug is None:
        return
    if _agent_chat_row(row, mcfg).get("pin_source") != "agent_chat":
        return
    _set_agent_chat_pin((row or {}).get("brain") or brain, slug, "openai-oauth", model)


def _agent_chat_row(row, mcfg=None):
    """Resolve which model an assistant's chat runs on, by precedence:

    1. a model the owner chose in THIS window (`pinned_by_owner`), so windows never drag each other along;
    2. the assistant's chat pin (`model.agent_chats`), the last model picked in any chat with it, so a new or
       never-picked chat opens on it (background work never reads this pin);
    3. the assistant's CURRENT model from its settings (changes there reach chats already open), or MAIN when it
       is on "Default".
    A stored pin that was only copied at chat creation, or stamped, gets replaced. Non-assistant chats pass
    through unchanged. Assistant chats also gain `pin_source` ("window", "agent_chat", "agent" or "" for MAIN)
    for the model chip."""
    row = row or {}
    slug = _partner_slug(row)
    if row.get("pinned_by_owner"):
        if slug is None:
            return row
        return dict(row, pin_source="window")
    if slug is None:
        return row
    brain = row.get("brain") or "brain"
    model_cfg = (cfgmod.read_settings().get("model") or {}) if mcfg is None else mcfg
    chosen = _agent_chat_pin(model_cfg, brain, slug)
    source = "agent_chat"
    if not chosen:
        chosen = _model_cua_agent(brain, slug)
        source = "agent" if chosen else ""
    chosen = chosen or {}
    return dict(row, pinned_provider=chosen.get("provider") or "", pinned_model=chosen.get("model") or "",
                pin_source=source)


def _chat_provider_for_session(mcfg, row):
    """Provider for ONE chat session: follow the session's own model pin (the user switched model inside that
    chat), otherwise fall back to _chat_provider (the shared default).

    Why: every tab reads the same settings.json, so changing the model in one chat used to move EVERY chat. The
    session has to remember the last model chosen IN it. A broken pin (provider no longer configured) falls back
    to the shared default instead of killing the turn.

    Every Naota Core chat runs on Naota Core's own pin (`_core_pin`), or the main model when there is none; the
    pin of an individual Core chat is ignored."""
    if naota_core.is_core_channel((row or {}).get("channel")):
        core = _core_pin(mcfg)
        row = {"pinned_provider": core.get("provider") or "", "pinned_model": core.get("model") or ""}
    else:
        row = _agent_chat_row(row, mcfg)
    row = row or {}
    pinned = (row.get("pinned_provider") or "").strip()
    spec = _provider_def(pinned) if pinned else None
    if not spec:
        return _chat_provider(mcfg)
    if pinned == "antigravity-cli" and antigravity_cli.naota_off():
        # 05/11/2026: the owner disconnected this card, so a pin must not keep using it.
        return _chat_provider(mcfg)
    unavailable = (_pin_limited_until(pinned) or _signed_out_until(pinned)
                   or (pinned == "anthropic-cli" and _claude_not_signed_in(mcfg)))
    if unavailable:
        # Pinned plan out of quota: use the main chat model until it resets. Since 2026-11-12 the same applies
        # while the plan is known to be signed out (agents or bots pinned to ChatGPT), and while the Claude Code
        # CLI reports no sign-in.
        fallback = _chat_provider(mcfg)
        if fallback[0] != pinned:
            return fallback
    kind = spec.get("kind", "cli")
    key = _provider_key(mcfg, spec)
    if kind == "api" and not key:
        return _chat_provider(mcfg)  # key removed after pinning: do not run into a wall
    model = (row.get("pinned_model") or "").strip()
    if pinned == "openrouter":
        model = model or mcfg.get("openrouter_model")
    return pinned, kind, key, model


def _chat_selected(mcfg, row) -> dict:
    """{'provider','model'} the owner CHOSE for one chat before any fallback: the chat's pin (Naota Core's pin in a
    Core chat), else MAIN. `_chat_provider_for_session` gives where the turn really runs; they differ while the
    chosen card is out of quota or cannot run (the composer chip shows both)."""
    row = _agent_chat_row(row or {}, mcfg)
    if naota_core.is_core_channel(row.get("channel")):
        chosen = _core_pin(mcfg)
    else:
        provider = str(row.get("pinned_provider") or "").strip()
        chosen = {"provider": provider, "model": str(row.get("pinned_model") or "").strip()} if provider else {}
    if chosen.get("provider"):
        return {"provider": chosen["provider"], "model": chosen.get("model") or ""}
    main = _effective_main({"model": mcfg or {}})
    return {"provider": main["provider"], "model": main.get("model") or ""}


def _card_broken(mcfg, prov: str) -> bool:
    """True when `prov` cannot run at all (card gone, API key removed, disconnected), as opposed to resting for a
    while out of quota or signed out (`_pin_health` cannot see a sign-out, so that reads as resting)."""
    usable, resting_until = _pin_health(mcfg, prov)
    return not (usable or resting_until)


def _pin_to_stamp(mcfg, row, prov: str, model: str):
    """(provider, model) a dashboard chat turn should stamp as the chat's pin, or None to keep the pin as it is.

    Stamping ties a chat to its model from the first turn (owner, 16/08): a new or unpinned chat gets the model it
    ran on, and a broken pin (card gone, key removed, disconnected) is replaced by the main model it fell back to.
    A FALLBACK caused by a card that only rests (out of quota, signed out) is never stamped: that used to overwrite
    the owner's pin and leave the chat on the fallback once quota returned. Then the pin stays, and an unpinned
    chat gets stamped on its first turn back on the card it really belongs to."""
    prov, model = str(prov or ""), str(model or "")
    row = row or {}
    already = (str(row.get("pinned_provider") or "").strip() == prov
               and str(row.get("pinned_model") or "") == model)
    if already:
        return None
    chosen = _chat_selected(mcfg, row)["provider"]
    if prov == chosen:
        return prov, model
    if not _card_broken(mcfg, chosen):
        return None  # the chosen card (the pin, or MAIN when unpinned) is only resting
    main_provider = _effective_main({"model": mcfg or {}})["provider"]
    if prov != main_provider and not _card_broken(mcfg, main_provider):
        return None  # a broken pin falls back to the main model, which is resting as well
    return prov, model


def _route_rest_until(mcfg, prov: str, now: float = None) -> float:
    """Epoch when an out-of-quota card can run again; 0 if nothing rests or the time is unknown. A plan marked out
    of quota gives its reset; otherwise the soonest account or key of the card to come back."""
    if now is None:
        now = time.time()
    try:
        marked = _pin_limited_until(prov, now)
        if marked:
            return float(marked)
        spec = _provider_def(prov) or {}
        if spec.get("kind") == "api":
            if prov in adv_keys.PROVIDERS:
                return 0.0
            entries = model_routing.accounts(mcfg or {}, prov, spec.get("key_field") or "")
        elif plan_accounts.supported(prov):
            entries = plan_accounts.accounts(mcfg or {}, prov)
        else:
            entries = []
        upcoming = []
        for entry in entries:
            account_id = entry.get("id")
            if not account_id:
                continue
            back_at = model_routing.resting_until(prov, account_id, now)
            if back_at > now:
                upcoming.append(back_at)
        return float(min(upcoming)) if upcoming else 0.0
    except Exception:  # noqa: BLE001 - an unknown reset only shortens the chip tooltip
        return 0.0


def _route_view(mcfg, row, run=None, now: float = None) -> dict:
    """Everything the composer's model chip needs: the model the owner chose, the one the next (or this) turn
    actually runs, whether that is a fallback and why, and every usage-order card resting out of quota. Read only:
    nothing saved changes, so the chosen model returns by itself once its quota comes back.

    `run` is the (prov, kind, key, model) a turn already picked; without it the next turn's route is computed."""
    if now is None:
        now = time.time()
    chosen = _chat_selected(mcfg, row)
    run = run or _chat_provider_for_session(mcfg, row)
    running = str(run[0] or "")
    running_name = _route_name(running)
    chosen_name = _route_name(chosen["provider"])
    view = {
        "provider": running,
        "model": str(run[3] or ""),
        "name": running_name,
        "selected_provider": chosen["provider"],
        "selected_model": chosen["model"],
        "selected_name": chosen_name,
        "fallback": running != chosen["provider"],
        # Effort of the card that runs (the Effort chip follows a fallback card too). Assistant and Naota Core
        # chats think at their own level whatever the card, and the composer shows that level.
        "reasoning": _session_reasoning(mcfg or {}, row, running) if running else "off",
    }
    limited, signed_out, locked = {}, [], []
    for card in _uniq_ids([chosen["provider"], *model_routing.order(mcfg or {})]):
        if plan_ban.paused(card):
            locked.append(card)  # paused after a lock (plan_ban); signing in would not bring it back
        elif _signed_out_until(card, now):
            signed_out.append(card)  # 2026-11-12: needs a sign-in, not a wait; never shown as "out of quota until"
        else:
            back_at = _route_rest_until(mcfg, card, now)
            if back_at and not _route_ready(mcfg, card):
                limited[card] = back_at
    view.update(limited=limited, signed_out=signed_out, locked=locked)
    if not view["fallback"]:
        return view
    lost = chosen["provider"] in signed_out
    paused = chosen["provider"] in locked
    if lost or paused:
        until = 0
    else:
        until = limited.get(chosen["provider"]) or _pin_limited_until(chosen["provider"], now)
    if paused:
        view["reason"] = "locked"
    elif lost:
        view["reason"] = "signin"
    else:
        view["reason"] = "quota" if until else "unavailable"
    view["until"] = float(until or 0)
    never_signed_in = (lost and chosen["provider"] == "anthropic-cli" and _claude_not_signed_in(mcfg)
                       and not float(_SIGNED_OUT.get("anthropic-cli", 0) or 0) > now)
    if never_signed_in:
        # The CLI only says it is not signed in, maybe never was, so calling it "lost" would be a guess.
        vi = f"{chosen_name} chưa đăng nhập → đang dùng {running_name}."
        en = f"{chosen_name} is not signed in → using {running_name}."
    elif paused:
        vi = f"{chosen_name} tạm ngắt vì một tài khoản bị khoá → đang dùng {running_name}."
        en = f"{chosen_name} is paused because an account was locked → using {running_name}."
    elif lost:
        vi = f"{chosen_name} mất đăng nhập → đang dùng {running_name}."
        en = f"{chosen_name} lost its sign-in → using {running_name}."
    elif until:
        vi = f"{chosen_name} hết lượt → đang dùng {running_name}."
        en = f"{chosen_name} is out of quota → using {running_name}."
    else:
        vi = f"{chosen_name} chưa chạy được → đang dùng {running_name}."
        en = f"{chosen_name} cannot run right now → using {running_name}."
    view["content"] = localefmt.chu(vi, en)
    return view


def _uniq_ids(ids) -> list:
    """Non-empty ids in first-seen order, without repeats."""
    return list(dict.fromkeys(item for item in ids if item))


def _core_pin(mcfg) -> dict:
    """{'provider','model'} Naota Core is pinned to, or {} when it follows the main model. Set from the model bar
    of any Naota Core chat (`POST /sessions/{id}/model`); "Follow the main model" clears it."""
    model_cfg = mcfg or {}
    provider = str(model_cfg.get("core_provider") or "").strip()
    if not provider:
        return {}
    return {"provider": provider, "model": str(model_cfg.get("core_model") or "").strip()}


def _pin_health(mcfg, prov: str) -> tuple:
    """(usable, limited_until) of a model pin on `prov`, judged the way `_chat_provider_for_session` routes it: the
    provider must exist, an API provider needs its key, and a plan out of quota runs the main model meanwhile.
    Used by the chat model bar (`/sessions/{id}/meta`) and the Naota Core card (`/naota-core/model`)."""
    spec = _provider_def(prov)
    if not spec:
        return False, 0
    # Same key lookup as routing (`_provider_key`): a keyless home Ollama must not look like a broken pin.
    if spec.get("kind") == "api" and not _provider_key(mcfg, spec):
        return False, 0
    if prov == "antigravity-cli" and antigravity_cli.naota_off():
        return False, 0  # disconnected on the Models page: the chat uses the main model instead
    blocked_until = _pin_limited_until(prov)
    if blocked_until and _chat_provider(mcfg)[0] != prov:
        return False, blocked_until
    return True, 0


async def _set_core_pin(provider: str, model: str) -> dict:
    """Pin Naota Core as a whole (empty provider: follow the main model). The single writer of
    `model.core_provider` / `core_model`, used by a Core chat's model bar and the Naota Core card on the Agents
    page."""
    chosen_provider = (provider or "").strip()
    chosen_model = (model or "").strip() if chosen_provider else ""
    patch = {"model": {"core_provider": chosen_provider, "core_model": chosen_model}}
    await asyncio.to_thread(cfgmod.update_settings, patch)
    return {"provider": chosen_provider, "model": chosen_model}


def _core_model_view(mcfg) -> dict:
    """Data for the Naota Core card: the pin (if any), whether it can run, the main model it otherwise follows, and
    the provider/model the next Core turn really uses (`run_*`, after every fallback)."""
    pin = _core_pin(mcfg)
    main = _effective_main({"model": mcfg})
    next_run = _chat_provider_for_session(mcfg, {"channel": naota_core.CHANNEL})
    view = {
        "pinned": bool(pin),
        "pinned_provider": pin.get("provider") or None,
        "pinned_model": pin.get("model") or None,
        "pin_ok": True,
        "main_provider": main["provider"],
        "main_model": main["model"] or "",
        "run_provider": next_run[0],
        "run_model": next_run[3] or "",
    }
    if not pin:
        return view
    usable, blocked_until = _pin_health(mcfg, pin["provider"])
    view["pin_ok"] = usable
    if blocked_until:
        view["pin_limited_until"] = blocked_until
    return view


def _tg_ghim(mcfg, chat_key="") -> dict:
    """{'provider','model'} pinned for ONE Telegram chat, or {} when it follows MAIN. Settings still in the old
    layout carry a single shared Telegram pin, which then applies to every chat."""
    if chat_key:
        own = model_routing.telegram_pin(mcfg, chat_key)
        if own:
            return own
    legacy = (mcfg or {}).get("telegram") or {}
    if not legacy.get("provider"):
        return {}
    return {"provider": legacy["provider"], "model": legacy.get("model") or ""}


def _model_cua_agent(brain: str, slug: str) -> dict:
    """{'provider','model'} chosen in an agent's own file, or {} when it stays on "Default".

    Older agents store only the model name (no `model_provider` field): the vendor is inferred from that name with
    `_agent_model_provider`, the same way workflow steps do, instead of ignoring it and leaving an old agent with
    no model although the user clearly picked one.
    """
    slug = (slug or "").strip()
    if not slug:
        return {}
    try:
        meta = _read_md(_agents_dir(brain or "brain") / f"{slug}.md")[0]
    except Exception:  # noqa: BLE001 - agent deleted or renamed: treat as no model chosen
        return {}
    model = (meta.get("model") or "").strip()
    if not model:
        return {}
    stored_provider = (meta.get("model_provider") or "").strip()
    return {"provider": _agent_model_provider(model, stored_provider), "model": model}


def _ear_brain_provider(cfg, row=None, agent=None) -> str:
    """Vendor whose speech-to-text hears a sentence (voice_ear.order tries that vendor's ear first).

    Owner: "the ear follows the model in use", and for agents "the agent's own model's vendor, not the main one's".
      - `agent` {brain, slug} (a dedicated bot, a voice message to an agent): the model that agent file chose;
      - `row` (the dashboard chat being dictated into): its pinned model (Naota Core's pin in a Core chat), or in a
        partner's chat that partner's model;
      - otherwise, or when the agent stays on "Default": the main model.
    Never raises: a missing agent file or session just means the main model's ear."""
    try:
        model_cfg = (cfg or {}).get("model") or {}
        agent_slug = str((agent or {}).get("slug") or "").strip()
        if agent_slug:
            own = _model_cua_agent(agent.get("brain") or "brain", agent["slug"])
            if own:
                return own["provider"]
        if row:
            # Window pick, partner chat pin or partner model: `_chat_provider_for_session` resolves them all.
            has_own_route = (bool(str(row.get("pinned_provider") or "").strip())
                             or naota_core.is_core_channel(row.get("channel"))
                             or _partner_slug(row) is not None)
            if has_own_route:
                return _chat_provider_for_session(model_cfg, row)[0]
    except Exception as exc:  # noqa: BLE001 - picking an ear must never lose the sentence
        print(f"[stt] ear vendor: {type(exc).__name__}: {exc}", file=sys.stderr)
    return _effective_main(cfg or {}).get("provider", "")


def _route_pinned(mcfg, pin: dict):
    """Route a turn pinned to `pin` through the session rules (a removed vendor or key falls back to MAIN)."""
    return _chat_provider_for_session(mcfg, {"pinned_provider": pin["provider"], "pinned_model": pin["model"]})


def _chat_provider_bot(mcfg, bot):
    """Provider for one turn of a DEDICATED BOT (a chatbot that talks to outside customers).

    The bot borrows an Agent's prompt, so it must borrow that Agent's MODEL too: whatever the owner picks in the
    assistant settings is what the bot runs in public. It used to always run the MAIN model, so after choosing an
    agent model and switching the bot on, a different model answered with no sign of it.

    An agent left on "Default" uses the main model, as dashboard chat does. Fallback rules come from
    `_chat_provider_for_session`: a removed vendor or deleted key falls back to the main model instead of leaving
    the bot mute in front of a customer.
    """
    agent = (bot or {}).get("agent") or {}
    own = _model_cua_agent(agent.get("brain") or "brain", agent.get("slug") or "")
    return _route_pinned(mcfg, own) if own else _chat_provider(mcfg)


def _chat_provider_kenh(mcfg, channel, chat_key=""):
    """Provider for one turn by CHANNEL: a Telegram chat with its own pin (set by /model inside it) runs on that
    pin; every other turn follows MAIN. It reuses the web-session fallback rules (`_chat_provider_for_session`), so
    a removed vendor or deleted key falls back to the main model rather than killing the turn."""
    pin = _tg_ghim(mcfg, chat_key) if channel == "telegram" else {}
    return _route_pinned(mcfg, pin) if pin else _chat_provider(mcfg)


def _claude_api_model(model: str) -> str:
    """Turn a Claude Code alias into the REAL model id the API accepts.

    Claude Code understands "opus"/"sonnet"/"haiku" and picks the newest build itself, but /v1/messages does not:
    "haiku" there is a 404 model_not_found. The plan's direct path goes through the API, so the alias is resolved
    against the `claude` catalog /provider/models last loaded.

    It picks the NEWEST release of that line, not the first catalog hit: an alias means "latest of this line", so
    mapping it to an older build would quietly pin the user to an old model. The catalog kept in settings.json of a
    long-running machine mixes old and new builds in no guaranteed order.

    When nothing matches the input comes back unchanged: better the vendor says no than Naota guessing a name.
    """
    alias = str(model or "").strip()
    if not alias or "-" in alias:
        return alias  # already a full id (claude-opus-4-8...) or empty
    try:
        catalog = cfgmod.read_settings().get("model", {}).get("catalog", {}).get("claude") or []
    except Exception:  # noqa: BLE001 - a failed lookup must not break the chat turn
        return alias
    best = None
    for entry in catalog:
        full_id = str(entry or "")
        parsed = claude_cli.tach_phien_ban(full_id)
        if not parsed or parsed[0] != alias:
            continue
        rank = (claude_cli.bac_phien_ban(parsed[1]), parsed[2], full_id)
        if best is None or rank < best:
            best = rank
    return best[2] if best is not None else alias


def _api_stream(prov, key, model, messages, reasoning="off"):
    """A provider's stream, WITH a retry when the vendor fails transiently.

    The retry lives here rather than in each engine because this is the ONE place every tool-less chat path goes
    through: dashboard, Telegram, dedicated bots, background work, shortcuts. One fix covers all eight brains.

    Transient means 429 and 5xx: the vendor is overloaded or we called a bit too often. Before this only OpenRouter
    retried, so a split-second 429 from Anthropic killed the whole answer: the person messaging the bot got a
    technical apology and whoever was on duty got paged, when all it needed was a second's wait and a retry.
    """
    label = "{}/{}".format(prov, model or "mặc định")

    def start():
        return _api_stream_goc(prov, key, model, messages, reasoning)

    return engine.thu_lai_khi_tam_thoi(start, nhan=label)


# A truly empty allowlist for the Claude Code engine: the `can_use_tool` gate is on but matches no tool, so EVERY
# call is refused. A plain [] does not work: it is falsy, and the engine would fall into bypassPermissions, opening
# exactly what this is meant to close.
CLAUDE_SUB_KHONG_TOOL = ["__naota_claude_sub_khong_tool__"]


def _claude_sub_tach(messages):
    """API-style messages -> (system, prompt) for the Claude Code engine.

    That engine takes ONE prompt, not a message list, so the history is packed with `compaction.bootstrap_prompt`,
    the same helper the Codex branch and the thread-rotation branch use.
    """
    # `content` may be a list holding images: only the TEXT is taken here, images travel separately.
    as_text = vision_input.content_text
    system_parts = []
    turns = []
    for message in messages:
        role = message.get("role")
        body = as_text(message.get("content") or "")
        if role == "system":
            system_parts.append(body)
        elif role in ("user", "assistant") and body.strip():
            turns.append({"role": message["role"], "content": body})
    system_text = "\n\n".join(system_parts).strip()
    if not turns:
        return system_text, "(tiếp tục)"
    if turns[-1]["role"] != "user":
        return system_text, compaction.bootstrap_prompt(turns, "(tiếp tục)")
    return system_text, compaction.bootstrap_prompt(turns[:-1], turns[-1]["content"])


async def _claude_sub_doc(cli, prompt, model):
    """Translate one Claude Code engine turn into the `_api_stream` event contract.

    `final` holds the WHOLE answer while `text` events are pieces of that same answer, so forwarding both would
    show it twice. The final's text is therefore emitted only when no piece came through (a non-streamed turn);
    the final is always where usage is reported.
    """
    yield {"type": "meta", "model": model}
    streamed = False
    async for event in cli.query(prompt):
        kind = event.get("type")
        if kind == "text":
            chunk = event.get("content") or ""
            if not chunk:
                continue
            streamed = True
            yield {"type": "text", "content": chunk}
        elif kind == "tool_call":
            name = event.get("name") or ""
            yield {"type": "tool_call", "tool": name, "detail": tool_label.chi_tiet(event),
                   **turn_plan.fields(event), "content": f"⚙ {event.get('name') or 'tool'}"}
        elif kind == "final":
            whole = event.get("content") or ""
            if whole and not streamed:
                yield {"type": "text", "content": whole}
            used_in, used_out = int(event.get("tokens_in") or 0), int(event.get("tokens_out") or 0)
            if used_in or used_out:
                yield {"type": "usage", "input": used_in, "output": used_out}
        elif kind == "error":
            fallback = localefmt.chu("lỗi không rõ", "unknown error")
            yield {"type": "error", "content": str(event.get("content") or fallback)}


def _sdk_has_system_prompt_file() -> bool:
    """True when the installed claude-agent-sdk turns `{"type": "file"}` into --system-prompt-file."""
    try:
        from claude_agent_sdk import types as sdk_types
    except Exception:  # noqa: BLE001 - without the SDK the caller keeps the inline prompt
        return False
    return hasattr(sdk_types, "SystemPromptFile")


def _raw_prompt_through_file(cli):
    """Pass a raw (preset-free) system prompt via --system-prompt-file rather than a single argv entry.

    The raw branch of `ClaudeSDK._options` gives the SDK the prompt as a string, which becomes
    `--system-prompt <text>`: ONE argument, and Linux limits one argument to MAX_ARG_STRLEN = 131,072 bytes no
    matter what ARG_MAX says. A dedicated bot with a long agent file plus per-turn context went past that and every
    turn failed with "[Errno 7] Argument list too long". The file keeps the raw behaviour (no claude_code preset,
    so the token savings remain).

    This wraps the instance's `_options` instead of editing claude_sdk_engine.py, which is pinned by the native
    qualification evidence (plan_limits.py wraps it from outside for the same reason). The file comes from the
    engine's own helper, so the engine's usual post-turn cleanup deletes it.
    """
    if not _sdk_has_system_prompt_file():
        return cli
    original_options = cli._options

    def options_with_file():
        built = original_options()
        prompt_text = getattr(built, "system_prompt", None)
        if isinstance(prompt_text, str) and prompt_text:
            built.system_prompt = {"type": "file", "path": cli._write_sysprompt_file(prompt_text)}
        return built

    cli._options = options_with_file
    return cli


def _claude_sub_stream(model, messages, reasoning="off", *, brain=None, tag="chat",
                       tiet_kiem=False):
    """Claude Code plan, NO tools: replaces the old direct /v1/messages call made with the OAuth token.

    The old path read `~/.claude/.credentials.json` itself and sent `Authorization: Bearer <token>` to
    api.anthropic.com. Anthropic forbids exactly that (see claude_auth.py) and detects it by request fingerprint,
    which a request Naota builds itself can never match. The turn now runs through the real `claude` binary, so
    sign-in and billing are Claude Code's own business.

    `tiet_kiem=True` is for Super saving mode: a RAW system prompt instead of the claude_code preset, which keeps
    the token savings that mode exists for.
    """
    system_text, prompt = _claude_sub_tach(messages)
    # Without a brain (a bot's chat-only turn, a title, a summary) the turn runs in an empty folder and loads
    # nothing from disk, rather than the server folder and its CLAUDE.md.
    workdir = _brain_root(brain) if brain else _bare_claude_cwd()
    cli = claude_engine(system_prompt=system_text, cwd=workdir, tag=tag, allowed_tools=CLAUDE_SUB_KHONG_TOOL,
                        model=_claude_api_model(model) or None)
    if not brain:
        _without_claude_settings(cli)
    cli.system_prompt_raw = bool(tiet_kiem)
    if tiet_kiem:
        _raw_prompt_through_file(cli)
    # No tool may run here (CLAUDE_SUB_KHONG_TOOL), but Claude Code still sent every tool schema and the skill
    # list: 27,665 input tokens measured for "chào em" on the fast path. "*" strips them all, including tools
    # future Claude Code versions add (183 input tokens measured). This path is chat only, so nothing is lost.
    cli.disallowed_tools = ["*"]
    full_prompt = _claude_kem_anh(messages, _cli_do_sau(cli, reasoning, prompt))
    return _claude_sub_doc(cli, full_prompt, model)


def _claude_kem_anh(messages, prompt):
    """Prompt for the Claude Code engine plus the turn's IMAGES: a plain string without images (as before), a list
    of Anthropic blocks (images first, text after) with them. `claude_sdk_engine.query` accepts both."""
    images = vision_input.split_last_images(messages)[1]
    if not images:
        return prompt
    return vision_input.anthropic_blocks(prompt, images)


def _antigravity_sub_stream(model, messages, reasoning="off", *, brain=None, tag="chat",
                            mode="suggest"):
    """Google plan through Antigravity CLI for the CHAT-ONLY path of `_api_stream`.

    Why: `_api_stream` is the SHARED path for dedicated bots, summaries and titles, places that need one text turn.
    A provider with no branch there drops to the last line `engine.anthropic_stream(key, ...)` with an empty key and
    fails silently. Same shape as `_claude_sub_stream` for the Claude Code plan.

    `mode="suggest"` by default ON PURPOSE: this is not where a bot talking to strangers should write files.
    Callers that need more access pass it explicitly.

    NOT an `async def`, like `_claude_sub_stream`: callers do `async for ev in _api_stream(...)`, so this has to
    RETURN an async generator rather than be a coroutine making one. As `async def`, `async for` would receive a
    coroutine and raise TypeError mid-turn.
    """
    system_text, prompt = _claude_sub_tach(messages)
    agy = antigravity_cli.AntigravityCLI(cwd=_brain_root(brain) if brain else None, tag=tag,
                                         model=model or None, instructions=system_text)
    agy.mode = mode or "suggest"
    if brain:
        _apply_antigravity_hub(agy, _brain_root(brain), mode=mode)
    # Reuses the Gemini CLI event translator: both engines emit the same {tool_call, final, usage, error} contract,
    # and two copies would drift apart.
    return _cli_sub_doc(agy, _cli_do_sau_khac(agy, antigravity_cli, reasoning, prompt), model)


# Customer bots answer on Antigravity CLI like on any other brain, limited to the bot's own access ON THAT SAME
# MODEL. Rule: a permission gap in one brain is closed in that brain; the bot is never refused or moved to another
# model (docs/quy-uoc-dev.md). The layers (see agy_acp's docstring): only `agy acp` (MCP servers set per session),
# the bot's own hub entry as "naota" plus an empty server shadowing every server of agy's shared HOME config,
# permission requests rejected unless they target "naota", `--sandbox` in an empty folder, and a tripwire ending
# the turn on any native step. It is set for the span of one narrow bot turn (`_bot_turn_scope`), so every
# `_api_stream` call in that turn, borrowed eyes included, goes this way.
_AGY_BOT_TURN: contextvars.ContextVar = contextvars.ContextVar("agy_bot_turn", default=None)


@contextlib.contextmanager
def _bot_turn_scope(brain, chat_id):
    """Mark the enclosed code as a single customer-bot turn of `brain` (see `_AGY_BOT_TURN`)."""
    marker = _AGY_BOT_TURN.set({"brain": brain, "tag": f"bot:{chat_id}"})
    try:
        yield
    finally:
        _AGY_BOT_TURN.reset(marker)


def _agy_bot_cwd(tag) -> str:
    """A private empty folder for one bot chat's Antigravity turn, wiped before each turn: no brain, no `.agents`
    config, nothing a native step could read. The path is stable per chat so agy does not pile up workspaces."""
    digest = hashlib.sha1(str(tag).encode("utf-8")).hexdigest()[:12]
    folder = Path(cfgmod.STATE_DIR) / "agy_bot_cwd" / digest
    try:
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"[antigravity bot] {folder}: {type(exc).__name__}: {exc}", file=sys.stderr)
    return str(folder)


def _agy_bot_hub_entry(brain, muc_quyen):
    """The bot's own hub entry ("naota") for agy_acp: its brain, its access level and X-Naota-Bot. None when the bot
    has no tools this turn (no level, no brain, or hub off), in which case agy_acp passes an empty server."""
    has_tools = bool(muc_quyen) and muc_quyen in chatbot_store.MUC_CO_TOOL and bool(brain) and _hub_enabled()
    if not has_tools:
        return None
    headers = {
        "Authorization": f"Bearer {mcp_hub.hub_token()}",
        "X-Naota-Mode": muc_quyen,
        "X-Naota-Vault": mcp_hub.vault_header_value(_brain_root(brain)),
        "X-Naota-Bot": "1",
    }
    return antigravity_cli.hub_entry(mcp_hub.hub_url(), headers)


def _agy_bot_rule(tools: bool, again: bool) -> str:
    """Added to a bot's instructions on Antigravity: the CLI's own tools are off and using one ends the turn."""
    parts = ["\n\n# === TOOLS IN THIS CHAT ===\n"]
    if again:
        parts.append("Your previous attempt at this message reached for a tool you do not have here, so it was "
                     "stopped and the customer got nothing. ")
    parts.append("You are answering a customer. Do not use any file, terminal, browser, search or web tool of your "
                 "own: they are switched off here, and reaching for one ends the turn without an answer. ")
    if tools:
        parts.append("The only tools you may call are the ones of the MCP server named \"naota\".")
    else:
        parts.append("You have no tools in this chat.")
    parts.append(" Answer from the documents and the conversation above.")
    return "".join(parts)


# Opening words of the owner's notice for a tripped Antigravity bot turn (`_agy_bot_tripped`), Vietnamese/English.
_AGY_TRIP_HEAD = ("Antigravity CLI dừng lượt này", "Antigravity CLI stopped this turn")


def _agy_bot_tripped_notice(step: str, twice: bool = True) -> str:
    """Owner's message when a bot turn on Antigravity reached for the CLI's own tools: on both attempts, or on the
    only one when the bot's own tools had already run (a retry would run them a second time)."""
    shown_step = step[:60]
    head_vi, head_en = _AGY_TRIP_HEAD
    if not twice:
        return localefmt.chu(
            f"{head_vi} vì model cố dùng công cụ riêng của CLI ({shown_step}), thứ bot không được dùng, sau khi "
            "đã dùng công cụ của bot. Naota không hỏi lại để công cụ đó không chạy hai lần. Khách chưa nhận câu trả lời "
            "nào. Ghi rõ trong vai trò của Agent là chỉ trả lời từ tài liệu, rồi nhắn thử lại.",
            f"{head_en} because the model reached for the CLI's own tools ({shown_step}), which the bot may not "
            "use, after the bot's own tools had run. Naota does not ask again, so those tools do not run twice. The "
            "customer got no answer. Say in the Agent's role to answer only from its documents, then try again.")
    return localefmt.chu(
        f"{head_vi} hai lần vì model cố dùng công cụ riêng của CLI ({shown_step}), thứ bot không được "
        "dùng. Khách chưa nhận câu trả lời nào. Ghi rõ trong vai trò của Agent là chỉ trả lời từ tài liệu, rồi "
        "nhắn thử lại.",
        f"{head_en} twice because the model reached for the CLI's own tools ({shown_step}), which the "
        "bot may not use. The customer got no answer. Say in the Agent's role to answer only from its documents, "
        "then try again.")


def _agy_bot_tripped(err) -> bool:
    """True when `err` is the owner's notice of a tripped Antigravity bot turn (`_agy_bot_tripped_notice`)."""
    cleaned = str(err or "").lstrip("⚠ ").strip()
    return cleaned.startswith(_AGY_TRIP_HEAD)


async def _antigravity_bot_stream(model, messages, reasoning="off", *, brain=None, tag="bot", muc_quyen=None):
    """A customer bot turn on Antigravity CLI, following the `_api_stream` contract.

    Same model the owner chose, limited to the bot's access (`_AGY_BOT_TURN`). With `muc_quyen` the bot gets its hub
    tools at that level; with None, no tools. The answer is buffered until the turn ends: a turn the tripwire
    stopped is thrown away, text included, and asked once more on the same model with a stricter line. Stopped
    again, or stopped after a hub tool already ran (a retry would run it twice, the rule of
    `engine.thu_lai_khi_tam_thoi`): the owner's notice is returned instead.
    """
    system_text, prompt = _claude_sub_tach(messages)
    hub = _agy_bot_hub_entry(brain, muc_quyen)
    trip_step = ""
    for is_retry in (False, True):
        agy = antigravity_cli.AntigravityCLI(
            cwd=_agy_bot_cwd(tag), tag=tag, model=model or None,
            instructions=str(system_text or "") + _agy_bot_rule(hub is not None, is_retry))
        agy.mode = "suggest"
        agy.bot_turn = True
        agy.hub_entry = hub
        buffered = []
        used_tool = False
        async for event in _cli_sub_doc(agy, _cli_do_sau_khac(agy, antigravity_cli, reasoning, prompt), model):
            kind = event.get("type")
            if kind not in ("tool_call", "usage", "meta"):
                buffered.append(event)
                continue
            if kind == "tool_call":
                used_tool = True
            yield event
        trip_step = str(getattr(agy, "bot_tripped", "") or "")
        if not trip_step:
            for event in buffered:
                yield event
            return
        if used_tool:
            yield {"type": "error", "content": _agy_bot_tripped_notice(trip_step, twice=False)}
            return
    yield {"type": "error", "content": _agy_bot_tripped_notice(trip_step)}


def _grok_sub_stream(model, messages, reasoning="off", *, brain=None, tag="chat",
                     mode="suggest"):
    """SuperGrok / X Premium+ plan (Grok Build CLI) for the CHAT-ONLY path of `_api_stream`.

    Same reason as `_antigravity_sub_stream`: a provider with no branch in `_api_stream` drops to
    `engine.anthropic_stream(key="")` and fails silently. NOT an `async def`, see the long note on
    `_antigravity_sub_stream`.
    """
    system_text, prompt = _claude_sub_tach(messages)
    grok = grok_cli.GrokCLI(cwd=_brain_root(brain) if brain else None, tag=tag,
                            model=model or None, instructions=system_text)
    grok.mode = mode or "suggest"
    if brain:
        _apply_grok_hub(grok, _brain_root(brain), mode=mode)
    # Shares the event translator with Gemini/Antigravity: all three emit the same {tool_call, final, usage, error}
    # contract, and separate copies would drift.
    return _cli_sub_doc(grok, _cli_do_sau_khac(grok, grok_cli, reasoning, prompt), model)


async def _cli_sub_doc(g, prompt, model):
    """One CLI engine turn (Antigravity or Grok) translated into the `_api_stream` event contract.

    One translator serves both because the engines emit the same {tool_call, final, usage, error} contract; two
    copies would drift apart.

    `delta` pieces are forwarded as `text` as they arrive, the way `_claude_sub_doc` streams Claude Code. This
    path used to drop them, so even a one-line answer only showed once the CLI exited. `final` then adds only what
    the pieces did not carry (a warning the engine appends at the end), never the whole answer again."""
    yield {"type": "meta", "model": model}
    shown = ""
    async for event in g.query(prompt):
        kind = event.get("type")
        if kind == "delta":
            chunk = event.get("content") or ""
            if chunk:
                shown += chunk
                yield {"type": "text", "content": chunk}
        elif kind == "final":
            whole = event.get("content") or ""
            if not whole:
                continue
            if not shown:
                yield {"type": "text", "content": whole}
                continue
            prefix = shown.strip()
            tail = whole[len(prefix):]
            if whole.startswith(prefix) and tail.strip():
                yield {"type": "text", "content": tail}
        elif kind == "tool_call":
            yield {"type": "tool_call", "tool": event.get("name") or "", "detail": tool_label.chi_tiet(event),
                   **turn_plan.fields(event), "content": f"⚙ {event.get('name') or 'tool'}"}
        elif kind == "usage":
            yield {"type": "usage", "input": int(event.get("input_tokens") or 0),
                   "output": int(event.get("output_tokens") or 0)}
        elif kind == "error":
            fallback = localefmt.chu("lỗi không rõ", "unknown error")
            yield {"type": "error", "content": str(event.get("content") or fallback)}


# Claude Code NATIVE tools a dedicated bot must NEVER touch, at any access level. A bot serves strangers, so
# "can run commands on the machine" is a whole different class of risk from the rest of Naota. The allowlist
# below already blocks them (`can_use_tool` refuses anything not listed, call by call); this list is the second
# layer, still holding if the allowlist is ever loosened.
BOT_CAM_NATIVE = ["Bash", "BashOutput", "KillShell", "WebFetch", "WebSearch", "Task",
                  "Write", "Edit", "NotebookEdit", "Read", "Glob", "Grep"]


def _bare_claude_cwd() -> str:
    """Naota's own empty folder for Claude Code turns that need no files: not a git repo, no CLAUDE.md. A customer
    bot turn used to run in the server folder (the install, a git clone holding Naota's CLAUDE.md), and on its first
    message the bot replied like a coding assistant offering to work inside the install folder."""
    folder = Path(cfgmod.STATE_DIR) / "claude_sub_cwd"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return str(folder)


def _without_claude_settings(cli):
    """Make this run load no settings from disk (`setting_sources=[]`). With an allowlist the SDK options omit the
    key, and the SDK reads a missing key as "every source": the folder's CLAUDE.md, the owner's user settings and
    skills. Customer bot turns and tool-less shortcuts need none of them. Only this engine's options are wrapped
    (claude_sdk_engine.py is pinned), on top of any account wrapper `claude_engine` added."""
    inner_options = cli._options

    def options_without_settings(*args, **kwargs):
        built = inner_options(*args, **kwargs)
        try:
            built.setting_sources = []
        except Exception:  # noqa: BLE001 - an SDK lacking the field keeps its usual behaviour
            pass
        return built

    cli._options = options_without_settings
    return cli


def _claude_sub_stream_tools(model, messages, reasoning="off", *, brain=None, tag="bot",
                            mode="full"):
    """Claude Code plan WITH tools, for dedicated bots; replaces `anthropic_chat_with_mcp(oauth_token=)`.

    The old path was safe thanks to ONE architectural fact: no bot engine opened a CLI, so none had native tools,
    so none could climb out of the bot's brain. Running the Claude Code engine LOSES that fact, so it is rebuilt
    here with four explicit layers, all of them needed:

    1. `allowed_tools` holds only `mcp__naota`, so the `can_use_tool` gate REFUSES every other tool per call,
       Claude Code's built-in Bash/Read/Write included.
    2. `BOT_CAM_NATIVE` blocks the native group outright, in case layer 1 is loosened later.
    3. The hub config carries X-Naota-Vault = the BOT's brain, so file tools go through `_safe_path` of that brain.
       Without it the hub withholds file tools (the Claude default), and a bot at the Can-write level could not
       write at all, since layer 1 already blocks native Write.
    4. `mcp_strict` keeps the server's ambient MCP out, so the bot never sees the owner's connectors.

    `_apply_mcp` is deliberately NOT used: it attaches the SHARED hub config without a brain, right for the owner's
    chat (Claude has native file tools, so the hub drops its file group to avoid duplicates) but wrong here. This
    is the only place needing its own config, so it is spelled out rather than loosening the shared helper used by
    every Claude path.
    """
    system_text, prompt = _claude_sub_tach(messages)
    bot_vault = _brain_root(brain) if brain else None
    # A customer bot never runs in the owner's folder or loads its CLAUDE.md, settings or skills. Its file tools
    # reach the bot's brain via the hub (X-Naota-Vault below), not via the working folder.
    cli = claude_engine(system_prompt=system_text, cwd=_bare_claude_cwd(), tag=tag,
                        allowed_tools=list(mcp_hub.allow_patterns()), model=_claude_api_model(model) or None)
    _without_claude_settings(cli)
    cli.naota_mode, cli.naota_vault = mode, bot_vault
    cli.mcp_config = mcp_hub.claude_config_path(mode, vault_root=bot_vault, bot=True)
    cli.mcp_strict = cli.mcp_config is not None
    # Second layer for OWNER_ONLY_TOOLS: the hub already hides them for X-Naota-Bot, blocked here too in case the
    # hub changes.
    owner_only = ["mcp__naota__" + name for name in sorted(mcp_hub.OWNER_ONLY_TOOLS)]
    cli.disallowed_tools = [*BOT_CAM_NATIVE, "Skill", "SlashCommand", *owner_only]
    full_prompt = _claude_kem_anh(messages, _cli_do_sau(cli, reasoning, prompt))
    return _claude_sub_doc(cli, full_prompt, model)


# Tool-less API providers that map one-to-one onto an `engine.<name>` streaming function.
_PLAIN_STREAMS = {
    "openrouter": "openrouter_stream",
    "openai": "openai_stream",
    "gemini": "gemini_stream",
    "groq": "groq_stream",
    "deepseek": "deepseek_stream",
    "ollama": "ollama_stream",
    "ollama-local": "ollama_local_stream",
    "openai-compat": "openai_compat_stream",
    "anthropic-compat": "anthropic_compat_stream",
    "muse": "muse_stream",
}


def _api_stream_goc(prov, key, model, messages, reasoning="off"):
    """Choose the streaming generator for an api-kind provider; reasoning is off|low|medium|high."""
    plain = _PLAIN_STREAMS.get(prov)
    if plain:
        return getattr(engine, plain)(key, model, messages, reasoning)
    if prov == "openai-oauth":
        login = openai_oauth.valid_creds() or {}
        token, account = login.get("access_token", ""), login.get("account_id", "")
        return engine.openai_responses_stream(
            token, account, _codex_safe_model(model), messages, reasoning
        )
    if prov == "antigravity-cli":
        # In a customer bot turn Antigravity answers inside its isolated ACP session, with no tools.
        bot_turn = _AGY_BOT_TURN.get()
        if bot_turn is not None:
            return _antigravity_bot_stream(model, messages, reasoning, **bot_turn)
        return _antigravity_sub_stream(model, messages, reasoning)
    if prov == "grok-cli":
        return _grok_sub_stream(model, messages, reasoning)
    if prov == "anthropic-cli":
        # The Claude Code plan goes through the real `claude` binary: Naota stopped building
        # api.anthropic.com requests with the user's token (claude_auth.py). This path still has no
        # tools, as before, and `tiet_kiem` keeps the Super saving level.
        return _claude_sub_stream(model, messages, reasoning, tiet_kiem=True)
    return engine.anthropic_stream(key, model, messages, reasoning)


# History window for API engines (openrouter/openai/anthropic-api). Each turn resends the FULL history, so a long
# session would grow without bound. The window and the compaction logic live in compaction.py: what slides out is
# SUMMARISED in the background instead of being cut off and forgotten.
_trim_history = compaction.trim_history


def _hub_enabled():
    """MCP hub on (the default): every engine plugs into one point. `mcp.hub=false` in settings turns it off."""
    mcp_settings = cfgmod.read_settings().get("mcp", {})
    return bool(mcp_settings.get("hub", True))


# API providers that get the hub's tools in `_api_stream_mcp`. Every provider with a `*_chat_with_mcp` branch there
# MUST be listed: a missing name means an empty tool list, the tool branch never runs and the model can only chat.
# Home Ollama (`ollama-local`) was missed exactly like that from the day its branch appeared (a real case on a Mac:
# "the model says it has no tool permission", could not read files or call MCP).
_API_TOOL_PROVIDERS = ("openrouter", "openai", "anthropic-api", "gemini", "groq", "deepseek", "ollama",
                       "ollama-local", "openai-compat", "anthropic-compat", "muse")


def _coding_ctx_luot(row, brain=None, sid="", chat_id=""):
    """Working context of one OWNER chat turn: working folders, access level, where to report.

    This used to exist only on the Coding page. Every owner chat gets it now, by the rule "mọi chỗ đều phải có các
    chức năng như nhau ở mọi khung chat":

      - a Coding page session: the session's folder and the level from its chip (unchanged);
      - any other session (normal chat, assistant page, owner's Telegram): the session's pinned folders if any,
        then the brain root; level `full`, like normal chat always had (a /plan turn is still lowered to suggest
        at the hub's ceiling).

    Returns None when the session is unknown (nowhere to keep terminal state). Callers must NEVER pass a bot turn
    talking to a customer: the terminal never belongs to a stranger.
    """
    try:
        import coding_ctx
        on_coding_page = bool(row) and str(row.get("channel") or "").startswith("coding:")
        if on_coding_page:
            page_ctx = coding_ctx.for_session(row.get("id") or "")
            if page_ctx.active:
                return dataclasses.replace(page_ctx, chat_id=chat_id or f"{WEB_CHAT_PREFIX}{page_ctx.session_id}")
            # A Coding session without a folder works at the brain root, like normal chat.
        session_id = str(sid or (row or {}).get("id") or "").strip()
        if not session_id:
            return None
        roots = []
        try:
            pinned_cwd = coding_store.cwd_cua_phien(session_id)
            if pinned_cwd:
                roots.append(str(Path(pinned_cwd).resolve()))
            for entry in coding_store.thu_muc_cua_phien(session_id) or []:
                entry = entry or {}
                folder = str(entry.get("lam_viec") or entry.get("duong_dan") or "")
                if not folder or not Path(folder).is_dir():
                    continue
                resolved = str(Path(folder).resolve())
                if resolved not in roots:
                    roots.append(resolved)
        except Exception:
            pass
        brain_dir = str(Path(_brain_root(brain)).resolve())
        if brain_dir not in roots:
            roots.append(brain_dir)
        level = "full"
        if on_coding_page:
            level = coding_store.muc_quyen_cua_phien(session_id) or coding_store.MUC_QUYEN_MAC_DINH
        return coding_ctx.CodingToolContext(
            session_id=session_id, workspace_root=roots[0], workspace_roots=tuple(roots), permission_mode=level,
            chat_id=chat_id or f"{WEB_CHAT_PREFIX}{session_id}")
    except Exception as exc:
        print(f"[coding ctx] {type(exc).__name__}: {exc}", file=sys.stderr)
    return None


# Providers whose hub tool loop is retried on a transient failure (until the first tool runs). Home Ollama is not:
# its loop runs once.
_RETRIED_TOOL_LOOPS = ("openrouter", "openai", "anthropic-api", "anthropic-compat", "gemini", "groq", "deepseek",
                       "ollama", "openai-compat", "muse")


async def _api_stream_mcp(prov, key, model, messages, reasoning="off", brain=None,
                          force_lazy=False, mode="full", coding_row=None, owner_sid="", owner_chat=""):
    """API/OAuth models use Naota's MCP through the HUB: several accounts, permissions, audit and built-in tools
    (vault files, use_skill), so an API engine is a real agent too. anthropic-api now HAS a tool loop. ChatGPT OAuth
    on interactive channels goes through Codex CLI's native MCP and does not use this fallback.

    `coding_row`, `owner_sid` / `owner_chat`: an OWNER chat turn. The hub gets the working folders and access level
    (see `_coding_ctx_luot`): file tools reach those folders, Full access gets a real terminal and restore points,
    and the tool loop has its own ceiling. Turns passing none of these (customer bots, background work) keep the
    old toolbox."""
    tools, route = [], {}
    inventory_tools, inventory_route = [], {}
    wants_tools = prov in _API_TOOL_PROVIDERS
    owner_turn = bool(coding_row or owner_sid)
    work_ctx = _coding_ctx_luot(coding_row, brain, owner_sid, owner_chat) if wants_tools and owner_turn else None
    if work_ctx is not None:
        # A restore point per owner turn; a missing or failing checkpoint module never blocks the answer.
        with contextlib.suppress(Exception):
            import coding_checkpoint
            coding_checkpoint.luot_moi(work_ctx.session_id)
    if wants_tools:
        try:
            if _hub_enabled():
                # staging=True: this is the OWNER's chat path (dashboard and owner Telegram), exactly where files
                # get attached or pasted. naota_read_file must reach the chat's upload area, or the "[File đính
                # kèm để ĐỌC…]" block the dashboard inserts would be a promise the API engine cannot keep.
                # Dedicated bots build their tools elsewhere and never pass this flag, so strangers still only
                # see the bot's brain.
                hub_options = dict(
                    vault_root=_brain_root(brain) if brain else None, force_lazy=force_lazy, staging=True,
                    workspace_root=list(work_ctx.workspace_roots) if work_ctx is not None else None,
                    coding_ctx_cua_phien=work_ctx)
                tools, route = await mcp_hub.discover_all(mode, **hub_options)
                inventory_tools, inventory_route = mcp_hub.registry_inventory(mode, **hub_options)
            elif client_servers := mcp_store.servers_for_client():
                # Without the hub, the plain MCP client lists the same servers, and that list is also the inventory.
                tools, route = await mcp_client.discover(client_servers)
                inventory_tools, inventory_route = tools, route
        except Exception as exc:
            print(f"[mcp discover] {exc}", file=sys.stderr)
        # Owner chat turns also get naota_plan (plan_tool.py), the checklist Claude Code, Codex and Grok keep with
        # their own tools, drawn as the plan card. Not for customer bots or background jobs (no chat to draw in).
        if owner_turn and tools:
            try:
                import plan_tool
                if plan_tool.enabled(cfgmod.read_settings()):
                    tools, route = list(tools), dict(route)  # the hub's lists are cached and shared: copy first
                    plan_tool.add_to(tools, route)
            except Exception as exc:  # noqa: BLE001
                print(f"[plan tool] {type(exc).__name__}: {exc}", file=sys.stderr)
    # Phase 0-1: only measure payload metadata once the real tool schemas are known. No content is stored, quota is
    # not enforced and the tool list is left alone. The ContextVar keeps each asyncio task's trace separate.
    trace = context_runtime.current_trace()
    if trace:
        shown_model = model or "?"
        _CONTEXT_RUNTIME.set_route(trace, prov, shown_model)
        _CONTEXT_RUNTIME.observe_payload(trace, messages, tools, provider=prov, model=shown_model)
        _schedule_registry_shadow(trace, brain, inventory_tools or tools, inventory_route or route,
                                  _last_user_text(messages), prov, shown_model, kind="api")
    if not tools or (prov != "ollama-local" and prov not in _RETRIED_TOOL_LOOPS):
        return _api_stream(prov, key, model, messages, reasoning)
    loop_args = (key, model, messages, reasoning, tools, route)

    def open_tool_loop():
        if prov == "openrouter":
            return engine.openrouter_chat_with_mcp(*loop_args)
        if prov == "openai":
            return engine.openai_chat_with_mcp(*loop_args)
        if prov == "anthropic-api":
            return engine.anthropic_chat_with_mcp(*loop_args)
        if prov == "gemini":
            return engine.gemini_chat_with_mcp(*loop_args)
        if prov == "groq":
            return engine.groq_chat_with_mcp(*loop_args)
        if prov == "deepseek":
            return engine.deepseek_chat_with_mcp(*loop_args)
        if prov == "openai-compat":
            return engine.openai_compat_chat_with_mcp(*loop_args)
        if prov == "anthropic-compat":
            return engine.anthropic_compat_chat_with_mcp(*loop_args)
        if prov == "muse":
            return engine.muse_chat_with_mcp(*loop_args)
        if prov == "ollama-local":
            return engine.ollama_local_chat_with_mcp(*loop_args)
        return engine.ollama_chat_with_mcp(*loop_args)

    # The tool loop is retried on transient failures too, but only until its FIRST tool runs: from then on the
    # turn has left traces in the world (files written, messages sent, schedules set) and a rerun would do it
    # twice. `thu_lai_khi_tam_thoi` enforces that. A local Ollama is opened once, without retries.
    stream = (open_tool_loop() if prov == "ollama-local"
              else engine.thu_lai_khi_tam_thoi(open_tool_loop, nhan=f"{prov}/{model or 'mặc định'}+tool"))
    if work_ctx is None:
        return stream
    # Coding session: every inner round runs under Coding's round and tool-result ceilings. A generator runs no
    # line until iterated, so wrapping it after creation is still correct.
    return engine.chay_trong_phien_coding(lambda: stream)


def _last_user_text(messages) -> str:
    """Text of the latest user message when it is plain text, else ""."""
    latest = next((item for item in reversed(messages or [])
                   if isinstance(item, dict) and item.get("role") == "user"), None)
    if latest is None:
        return ""
    body = latest.get("content")
    return body if isinstance(body, str) else ""


async def _hub_inventory_discover(mode, brain_root):
    """Shared discovery callback for the lazy canaries: refresh the hub for `mode` (a "refresh_full" request means
    a forced refresh at full level) and hand back the registry inventory."""
    refresh = mode == "refresh_full"
    level = "full" if refresh else mode
    await mcp_hub.discover_all(level, vault_root=brain_root, force_refresh=refresh)
    return mcp_hub.registry_inventory(level, vault_root=brain_root)


def _get_readonly_path():
    """Built on first use, so production at the default 0% pays nothing for discovery or the Evidence Store."""
    global _READONLY_PATH
    if _READONLY_PATH is not None:
        return _READONLY_PATH
    _READONLY_PATH = readonly_path_runtime.ReadonlyPathCanary(
        _CAPABILITY_REGISTRY, _CAPABILITY_RESOLVER, _CONTEXT_COMPILER, _CONTEXT_RUNTIME, _CAPABILITY_EXECUTOR,
        cfgmod.read_settings, _hub_inventory_discover)
    return _READONLY_PATH


def _get_readonly_orchestrator():
    """Phase 7, built on first use; at the default 0% no planner or checkpoint is created on the hot path."""
    global _READONLY_ORCHESTRATOR
    if _READONLY_ORCHESTRATOR is not None:
        return _READONLY_ORCHESTRATOR
    _READONLY_ORCHESTRATOR = readonly_orchestrator.ReadonlyOrchestrator(
        _CAPABILITY_REGISTRY, _CAPABILITY_RESOLVER, _CONTEXT_COMPILER, _CONTEXT_RUNTIME, _CAPABILITY_EXECUTOR,
        cfgmod.read_settings, _hub_inventory_discover, _QUALITY_GATE)
    return _READONLY_ORCHESTRATOR


def _get_adaptive_context():
    """Built on first use so import and startup open no extra database while Phase 8 stays at allocation 0."""
    global _ADAPTIVE_CONTEXT
    if _ADAPTIVE_CONTEXT is not None:
        return _ADAPTIVE_CONTEXT
    canary = adaptive_context_runtime.AdaptiveContextCanary(
        cfgmod.STATE_DIR, _CAPABILITY_REGISTRY, _CONTEXT_COMPILER, _CONTEXT_RUNTIME, cfgmod.read_settings)
    _ADAPTIVE_CONTEXT = canary
    import improvement_routing
    # M4: routing descriptions the owner applied for the brain's main chat; the canary skips them on CLI engines.
    canary.routing_descriptions = improvement_routing.main_chat_descriptions
    return _ADAPTIVE_CONTEXT


def _get_write_path():
    """Phase 9, built on first use; allocation defaults to 0, so the hot path pays nothing."""
    global _WRITE_PATH
    if _WRITE_PATH is not None:
        return _WRITE_PATH
    _WRITE_PATH = write_path_runtime.WritePathCanary(
        _CAPABILITY_REGISTRY, _CAPABILITY_RESOLVER, _CONTEXT_COMPILER, _CONTEXT_RUNTIME, _CAPABILITY_EXECUTOR,
        cfgmod.read_settings, _hub_inventory_discover)
    return _WRITE_PATH


def _write_proposal_text(status: str, registered: dict, args: dict, capability_name: str) -> str:
    """Message shown after the write intent was (or failed to be) registered. For a prepared intent it carries the
    confirmation code and a NAOTA_ASK button block."""
    if status == "duplicate":
        return ("Hành động này đã được ghi nhận trước đó nên Naota KHÔNG chạy lại. "
                f"Trạng thái hiện tại: {registered.get('invocation_status')}.")
    if status == "locked":
        return ("Đang có một hành động ghi khác trên cùng tài nguyên chưa kết thúc. "
                "Naota dừng để tránh ghi chồng; bạn xử lý xong việc kia rồi nhắn lại.")
    if status != "prepared":
        return ("Không ghi được ý định vào sổ nên Naota dừng trước khi gọi tool. "
                "Chưa có gì thay đổi.")
    code = str(registered.get("confirmation_code")).strip()
    pairs = [f"{name}={json.dumps(value, ensure_ascii=False)}" for name, value in sorted(args.items())]
    summary = ", ".join(pairs)[:600]
    # Buttons, but the label MUST carry this intent's code. The chip sends its label back as a user message, so
    # the code keeps the old guarantee: a confirmation is bound to ONE specific action, not a loose "confirm" a
    # typo could trigger. The typed sentence is still spelled out for channels without buttons.
    buttons = {
        "question": f"Chạy hành động ghi này chứ? ({capability_name})",
        "header": "Duyệt ghi",
        "options": [
            {"label": f"Xác nhận {code}", "desc": "Chạy thật, không hoàn tác được"},
            {"label": "Huỷ", "desc": "Không chạy, bỏ ý định này"},
        ],
    }
    ask_block = json.dumps(buttons, ensure_ascii=False)
    return "".join([
        f"Naota chuẩn bị chạy hành động ghi: {capability_name}.\n",
        f"Tham số: {summary}\n\n",
        "Việc này thay đổi dữ liệu thật và không tự hoàn tác được, nên Naota ",
        "CHƯA chạy. Bạn bấm nút duyệt bên dưới, hoặc nhắn lại đúng câu: ",
        f"XAC NHAN {code}\n",
        "Không muốn nữa thì nhắn: huỷ\n",
        f"<!-- NAOTA_ASK: {ask_block} -->",
    ])


async def _execute_write_proposal(
    plan,
    provider: str,
    api_key: str,
    model: str,
    reasoning: str,
    ws,
    session_id: str,
    runtime_trace,
):
    """Phase 9, round 1: the model only drafts the arguments, then the gateway asks the user.

    No tool is called here. The write itself happens on a later turn, after the user types the
    exact confirmation code back.
    """
    lease = plan.lease
    used_model = model or "?"
    start_details = dict(
        provider=provider,
        model=used_model,
        model_rounds=1,
        capability_id=lease.capability_id,
        capability_revision=lease.revision,
        schema_hash=lease.schema_hash,
        policy_version=plan.policy_version,
        profile_id=(plan.profile or {}).get("id", ""),
    )
    _CONTEXT_RUNTIME.record_runtime_event(
        runtime_trace, "write_path.proposal_started", start_details
    )
    draft = await engine.single_tool_plan(
        provider, api_key, model, list(plan.messages), reasoning, plan.tool_spec
    )
    tokens_in = int(draft.get("input") or 0)
    tokens_out = int(draft.get("output") or 0)
    if draft.get("model"):
        used_model = draft["model"]
        _CONTEXT_RUNTIME.set_route(runtime_trace, provider, used_model)
    _CONTEXT_RUNTIME.consume_quota(runtime_trace, plan.reservation_id, tokens_in, tokens_out)
    if tokens_in or tokens_out:
        usage_store.record(provider, used_model, tokens_in, tokens_out)

    async def reply(text, engine_name):
        frame = dict(
            type="response",
            content=text,
            engine=engine_name,
            model=used_model,
            session_id=session_id,
        )
        frame.update(_ctx_frame(runtime_trace, tokens_in))
        await ws.send_text(json.dumps(frame))
        return text, used_model

    async def stop_safely(stage, revoke_reason, text, logged_code=None):
        # Bail out before any tool runs: give the lease back, log why, tell the user nothing changed.
        _CONTEXT_RUNTIME.revoke_capability_lease(runtime_trace, lease.lease_id, revoke_reason)
        failure = dict(
            stage=stage, error_code=logged_code or revoke_reason, model_rounds=1, tool_calls=0
        )
        _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "write_path.failed", failure)
        return await reply(text, "naota-gateway")

    if draft.get("status") != "ok":
        planner_error = draft.get("error_code")
        return await stop_safely(
            "argument_planner",
            planner_error or "planner_failed",
            "Model không lập được tham số đúng hợp đồng cho hành động ghi này. "
            "Naota đã dừng an toàn, chưa gọi tool và chưa thay đổi gì.",
            logged_code=planner_error or "unknown",
        )
    args = draft.get("arguments") or {}
    valid, error_code = _CAPABILITY_EXECUTOR._validate(lease, args)
    if not valid:
        return await stop_safely(
            "argument_validation",
            error_code,
            "Tham số model đề xuất không đạt JSON Schema của capability. "
            "Naota chưa gọi tool và chưa thay đổi gì.",
        )

    registered = _get_write_path().register_proposal(runtime_trace, plan, args, session_id)
    status = registered.get("status")
    has_code = bool(str(registered.get("confirmation_code") or "").strip())
    if status == "prepared" and not has_code:
        # Without a code nothing can approve it: the button would be dead and a typed reply would
        # mean nothing. Admitting the failure beats showing a proposal no one can accept.
        status = "no_confirmation_code"
        text = (
            "Naota không tạo được mã duyệt cho hành động ghi này nên đã dừng. Chưa có gì thay đổi."
        )
    else:
        text = _write_proposal_text(status, registered, args, lease.capability_name)
    if status != "prepared":
        _CONTEXT_RUNTIME.revoke_capability_lease(
            runtime_trace, lease.lease_id, str(status or "register_failed")
        )
    else:
        if len(_WRITE_PENDING_ARGS) >= _WRITE_PENDING_ARGS_MAX:
            # Full: drop the oldest pending proposal (dicts keep insertion order).
            _WRITE_PENDING_ARGS.pop(next(iter(_WRITE_PENDING_ARGS)), None)
        _WRITE_PENDING_ARGS[str(registered.get("invocation_id") or "")] = dict(args)
    proposed = dict(
        register_status=status,
        model_rounds=1,
        tool_calls=0,
        capability_id=lease.capability_id,
        invocation_id=registered.get("invocation_id", ""),
    )
    _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "write_path.proposed", proposed)
    return await reply(text, provider)


async def _execute_write_confirmation(plan, ws, session_id: str, runtime_trace,
                                      brain, provider: str, model: str):
    """Second round of a guarded write: the owner typed the right code, so run it once.

    No model is consulted here. The arguments were approved one round earlier and are
    pinned by their hash, so nothing can change them between approval and execution.
    """
    pending = plan.invocation or {}
    pending_id = str(pending.get("id") or "")
    pending_lease = str(pending.get("lease_id") or "")
    write_path = _get_write_path()
    write_policy = write_path.policy()
    cap_id = str(pending.get("capability_id") or "")
    vault = _brain_root(brain)
    found = _CAPABILITY_REGISTRY.get_capabilities([cap_id], vault)
    single = found[0] if len(found) == 1 else None
    cap_profile = write_policy.profile_for(single) if single is not None else None

    async def reply(message: str) -> str:
        frame = {"type": "response", "content": message, "engine": "naota-gateway",
                 "model": model, "session_id": session_id}
        frame.update(_ctx_frame(runtime_trace, 0))
        await ws.send_text(json.dumps(frame))
        return message

    def close_invocation(state: str, code: str) -> None:
        _CONTEXT_RUNTIME.finish_write_invocation(
            runtime_trace, pending_id, pending_lease, state, error_code=code)

    revision_moved = (single is not None and
                      single.get("capability_revision") != pending.get("capability_revision"))
    if cap_profile is None or revision_moved:
        close_invocation("FAILED_VALIDATION", "capability_changed_since_proposal")
        return await reply(
            "Capability đã thay đổi kể từ lúc Naota đề xuất, nên hành động ghi bị "
            "huỷ để không chạy nhầm phiên bản cũ. Chưa có gì thay đổi.")

    # The raw arguments never reach the trace; they wait in process memory keyed by the
    # invocation id, so a restart in between means they are gone for good.
    approved = _WRITE_PENDING_ARGS.pop(pending_id, None)
    if approved is None:
        close_invocation("FAILED_FINAL", "approved_arguments_unavailable")
        return await reply(
            "Naota không còn giữ tham số đã được duyệt (tiến trình đã khởi động lại), "
            "nên không chạy hành động ghi này. Bạn nhắn lại yêu cầu để Naota đề xuất mới.")

    tool_name = single["name"]
    target = None
    try:
        _found_tools, routing = await mcp_hub.discover_all("write", vault_root=vault)
        target = routing.get(tool_name)
    except Exception as exc:
        _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "write.discovery_failed", {
            "mode": "confirm", "error_type": type(exc).__name__})
    usable = (bool(target) and callable(target.get("call"))
              and str(target.get("effect") or "") == "write")
    if not usable:
        close_invocation("FAILED_FINAL", "write_route_unavailable")
        return await reply(
            "Không còn đường gọi tool ghi này, Naota dừng an toàn. Chưa có gì thay đổi.")

    await ws.send_text(json.dumps({
        "type": "tool_call", "tool": tool_name,
        "content": f"⚙ MCP write (đã xác nhận): {tool_name}",
    }))
    deadline = float(cap_profile.get("timeout_seconds") or 30)
    result = await write_path.execute_confirmed(
        runtime_trace, pending, target["call"], approved, deadline,
        str(pending.get("actor_hash") or ""))
    state = result.get("status")
    if state == "SUCCEEDED":
        message = "Đã thực hiện xong hành động ghi."
        proof = result.get("evidence")
        if proof is not None:
            message = f"{message}\n\nNguồn: {proof.ref}"
    elif state == "FAILED_FINAL":
        message = ("Tool báo lỗi rõ ràng nên hành động KHÔNG được thực hiện. "
                   f"Mã lỗi: {result.get('error_code')}.")
    elif state == "UNKNOWN":
        verdict = await write_path.reconcile_unknown(runtime_trace, pending, vault, cap_profile)
        verdict_state = verdict.get("status")
        if verdict_state == "SUCCEEDED":
            message = ("Kết nối bị gián đoạn giữa chừng nên Naota đã kiểm chứng lại bằng một "
                       "lệnh đọc: hành động ĐÃ được thực hiện. Naota không chạy lại.")
        elif verdict_state == "FAILED_FINAL":
            message = ("Kết nối bị gián đoạn, Naota kiểm chứng lại bằng lệnh đọc và thấy hành "
                       "động CHƯA được thực hiện. Nhắn lại nếu muốn Naota làm lại.")
        else:
            message = ("Kết nối bị gián đoạn và Naota KHÔNG kiểm chứng được là hành động đã "
                       "chạy hay chưa. Naota tuyệt đối không chạy lại để tránh làm hai lần. "
                       "Hãy kiểm tra trực tiếp bên hệ thống đích rồi báo lại.")
    else:
        message = ("Naota dừng trước khi gọi tool vì ý định ghi không còn hợp lệ. "
                   f"Mã: {result.get('error_code')}.")
    _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "write_path.completed", {
        "status": state,
        "model_rounds": 0,
        "tool_calls": 0 if state == "REJECTED" else 1,
        "capability_id": cap_id,
        "invocation_id": result.get("invocation_id", ""),
    })
    return await reply(message)


def _track_shadow_task(coro) -> None:
    """Start background observation work; a failure here must never reach the chat."""
    try:
        job = asyncio.create_task(coro)
    except Exception:
        with contextlib.suppress(Exception):
            coro.close()
        return
    _REGISTRY_SHADOW_TASKS.add(job)
    job.add_done_callback(_REGISTRY_SHADOW_TASKS.discard)


def _schedule_registry_shadow(trace, brain, tools, route, query, provider, model,
                              kind="unknown", actor_mode="full") -> None:
    """Measure, off the hot path, what the capability resolver would have picked.

    `actor_mode` must be the real permission level of the running turn. Hard coding
    "full" would quietly over-grant when this runs for a suggest/auto loop, and misses
    caused by permissions would then never show up in the numbers.
    """
    if not trace:
        return

    from improvement_task_skill_scope import has_binding
    if has_binding():
        # A frozen task descriptor belongs to its owner, not to the shared derived store,
        # and this measurement is optional anyway.
        return
    mode = str(actor_mode or "full")
    provider_name = provider or "unknown"
    model_name = model or "unknown"
    objective = query or ""

    async def observe():
        root = _brain_root(brain)
        try:
            await asyncio.to_thread(_CAPABILITY_REGISTRY.refresh_tools, root, tools or [], route or {})
            await asyncio.to_thread(_CAPABILITY_REGISTRY.refresh_model_profile,
                                    provider_name, model_name, kind, True, {"observed": True})
            policy = capability_resolver.ActorPolicy(mode=mode, channel=trace.channel)
            resolved = await asyncio.to_thread(_CAPABILITY_RESOLVER.resolve, objective, root, policy)
            resolved = {**resolved, "actor_mode": mode}
            _CONTEXT_RUNTIME.record_shadow_resolution(trace, resolved)
            request = context_compiler.CompileRequest(
                task_id=trace.task_id, step_id=trace.step_id, objective=objective, brain=root,
                channel=trace.channel, provider=provider_name, model=model_name, model_kind=kind)
            compiled = await asyncio.to_thread(_CONTEXT_COMPILER.compile_shadow, request, resolved)
            stats = _CONTEXT_RUNTIME.token_estimate_stats(provider, model)
            summary = dict(compiled.trace_report)
            summary.update(calibration_samples=stats.get("samples", 0),
                           median_abs_pct_error=stats.get("median_abs_pct_error", 0))
            _CONTEXT_RUNTIME.record_compiler_shadow(trace, summary)
        except Exception as exc:
            # Only the exception class is kept: the message may carry paths or source text.
            _CONTEXT_RUNTIME.record_shadow_resolution(trace, {
                "policy_version": capability_resolver.RESOLVER_POLICY_VERSION,
                "registry_revision": trace.registry_revision,
                "miss_class": "shadow_error:" + type(exc).__name__,
            })

    _track_shadow_task(observe())


def _schedule_registry_discovery_shadow(trace, brain, query, provider, model,
                                        kind="cli", actor_mode="full") -> None:
    """CLI engines bring their own tools, so the hub inventory is refreshed in the background."""
    if not trace:
        return

    async def refresh_then_observe():
        vault = _brain_root(brain)
        try:
            await mcp_hub.discover_all("full", vault_root=vault, include_ambient=True)
            inventory, routing = mcp_hub.registry_inventory("full", vault_root=vault,
                                                            include_ambient=True)
            _schedule_registry_shadow(trace, brain, inventory, routing, query, provider, model,
                                      kind, actor_mode)
        except Exception as exc:
            _CONTEXT_RUNTIME.record_shadow_resolution(trace, {
                "policy_version": capability_resolver.RESOLVER_POLICY_VERSION,
                "registry_revision": trace.registry_revision,
                "miss_class": "discovery_error:" + type(exc).__name__,
            })

    _track_shadow_task(refresh_then_observe())


def _record_quality_shadow(trace, objective: str, response: str, channel: str) -> None:
    """Score a finished answer for the diagnostics page only.

    It runs after the reply exists, so every error is swallowed here: letting one escape
    would turn a successful turn into an error message for the user.
    """
    if not trace:
        return
    try:
        verdict = _QUALITY_GATE.evaluate(
            objective, response, channel, had_error=bool(trace.had_error),
            compiler_report=_CONTEXT_COMPILER.report_for_task(trace.task_id))
        _CONTEXT_RUNTIME.record_quality_shadow(trace, verdict.trace_report())
    except Exception as exc:
        print("[quality shadow] " + type(exc).__name__, file=sys.stderr)


async def _fast_path_core(
    plan,
    provider: str,
    api_key: str,
    model: str,
    reasoning: str,
    runtime_trace,
    objective: str = "",
    im_lang_khi_loi: bool = False,
    channel: str = "dashboard",
    gui_stream=None,
    gui_loi=None,
):
    """One fast-path round, blind to the channel; returns (text, model, tokens_in).

    It is separate from the WebSocket wrapper so that Telegram and the other outside channels
    save the same tokens as the dashboard rather than resending the whole context.

    `gui_stream(text)` and `gui_loi(text)` are how the channel sends. When they are left out the
    round stays silent and the caller delivers the final text (Telegram posts a single message
    at the end instead of streaming fragments).
    """
    model_name = model or "?"
    chunks = []
    tokens_in = tokens_out = 0
    budget_keys = (
        "capsule_hash",
        "estimated_input_tokens",
        "reserved_input_tokens",
        "reserved_output_tokens",
        "policy_version",
    )
    started = {"provider": provider, "model": model_name, "model_rounds": 1}
    started.update((field, getattr(plan, field)) for field in budget_keys)
    _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "fast_path.started", started)
    async for event in _api_stream(provider, api_key, model, list(plan.messages), reasoning):
        event_type = event["type"]
        if event_type == "usage":
            tokens_in += int(event.get("input") or 0)
            tokens_out += int(event.get("output") or 0)
        elif event_type == "text":
            chunks.append(event["content"])
            if gui_stream:
                await gui_stream(event["content"])
        elif event_type == "meta":
            model_name = event.get("model") or model_name
            _CONTEXT_RUNTIME.set_route(runtime_trace, provider, model_name)
        elif event_type != "error":
            continue
        elif im_lang_khi_loi:
            # Kept quiet on purpose: the caller falls back to the full engine, so the user is
            # still answered, and the trace records it for the diagnostics page.
            _CONTEXT_RUNTIME.record_runtime_event(
                runtime_trace, "fast_path.stream_error", {"provider": provider, "model": model_name}
            )
        elif gui_loi:
            await gui_loi(event["content"])
    text = "".join(chunks)
    if im_lang_khi_loi and not text.strip():
        # An empty round. A `response` frame now would leave a blank bubble, and the fallback
        # engine would then add a second one.
        _CONTEXT_RUNTIME.record_runtime_event(
            runtime_trace, "fast_path.empty", {"provider": provider, "model": model_name}
        )
        return "", model_name, 0
    if tokens_in or tokens_out:
        usage_store.record(provider, model_name, tokens_in, tokens_out)
        _CONTEXT_RUNTIME.consume_quota(runtime_trace, plan.reservation_id, tokens_in, tokens_out)
    trace_task = runtime_trace.task_id if runtime_trace else ""
    trace_had_error = bool(runtime_trace and runtime_trace.had_error)
    verdict = _QUALITY_GATE.evaluate(
        objective,
        text,
        channel,
        had_error=trace_had_error,
        compiler_report=_CONTEXT_COMPILER.report_for_task(trace_task),
    )
    quality = {**verdict.trace_report(), "model_rounds": 1}
    _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "quality.canary", quality)
    finished = {
        "provider": provider,
        "model": model_name,
        "model_rounds": 1,
        "response_chars": len(text),
        "quality_status": verdict.status,
        "channel": channel,
    }
    _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "fast_path.completed", finished)
    return text, model_name, tokens_in


async def _execute_fast_path(plan, provider: str, api_key: str, model: str,
                             reasoning: str, ws, session_id: str, runtime_trace,
                             objective: str = "", im_lang_khi_loi: bool = False):
    """WebSocket wrapper of the fast path: stream pieces to the chat box, then close the turn."""
    async def push_piece(piece):
        await ws.send_text(json.dumps({"type": "stream", "content": piece, "tts": False}))

    async def push_error(problem):
        await ws.send_text(json.dumps({"type": "error", "content": problem}))

    answer, used_model, usage_in = await _fast_path_core(
        plan, provider, api_key, model, reasoning, runtime_trace, objective,
        im_lang_khi_loi, channel="dashboard", gui_stream=push_piece, gui_loi=push_error)
    if im_lang_khi_loi and not answer.strip():
        return "", used_model
    # The closing frame carries the route and token line too, so the cheapest turns can
    # still show that they took the fast path.
    closing = {"type": "response", "content": answer, "engine": provider,
               "model": used_model, "session_id": session_id}
    closing.update(_ctx_frame(runtime_trace, usage_in))
    await ws.send_text(json.dumps(closing))
    return answer, used_model


async def _execute_readonly_orchestrator(plan, provider: str, api_key: str, model: str,
                                         reasoning: str, ws, session_id: str,
                                         runtime_trace):
    """Thin WebSocket adapter; the read-only runtime owns the steps, budget and checkpoints."""
    turn_task = runtime_trace.task_id

    def progress_frame(event_type: str, payload: dict):
        if event_type == "started":
            limit = payload.get("candidate_count", 0)
            return {"type": "system",
                    "content": f"Orchestrator read-only: tối đa {limit} "
                               "capability ứng viên, có checkpoint/resume.",
                    "task_id": payload.get("task_id") or turn_task}
        if event_type == "plan":
            steps, cycle = payload.get("step_count", 0), payload.get("cycle", 0)
            return {"type": "system",
                    "content": f"Đã lập {steps} read step cho vòng {cycle}.",
                    "task_id": turn_task}
        if event_type == "tool_call":
            label = payload.get("tool")
            return {"type": "tool_call", "tool": label or "read-only",
                    "content": f"⚙ MCP read-only: {label or 'capability'}",
                    "task_id": turn_task}
        if event_type == "tool_result":
            return {"type": "tool_result",
                    "content": f"Evidence đã lưu: {payload.get('evidence_ref') or ''}",
                    "task_id": turn_task}
        return None

    async def emit(event_type: str, payload: dict):
        frame = progress_frame(event_type, payload)
        if frame is not None:
            await ws.send_text(json.dumps(frame))

    outcome = await _get_readonly_orchestrator().run(plan, api_key, reasoning, emit, _api_stream)
    used_model = outcome.model or model or "?"
    if outcome.tokens_in or outcome.tokens_out:
        usage_store.record(provider, used_model, outcome.tokens_in, outcome.tokens_out,
                           outcome.cost_usd)
    if outcome.status != "COMPLETED":
        _CONTEXT_RUNTIME.note_error(runtime_trace, outcome.stop_reason or outcome.status)
    _CONTEXT_RUNTIME.record_runtime_event(runtime_trace, "orchestrator.completed", {
        "status": outcome.status,
        "stop_reason": outcome.stop_reason,
        "model_rounds": outcome.model_rounds,
        "evidence_count": len(outcome.evidence_refs),
        "input_tokens": outcome.tokens_in,
        "output_tokens": outcome.tokens_out,
        "cost_usd": outcome.cost_usd,
    })
    # The text was held back until the runtime's quality check passed, so it goes out whole.
    await ws.send_text(json.dumps({"type": "stream", "content": outcome.text, "tts": False,
                                   "task_id": outcome.task_id}))
    closing = {"type": "response", "content": outcome.text, "engine": provider,
               "model": used_model, "session_id": session_id, "task_id": outcome.task_id,
               "stop_reason": outcome.stop_reason, "evidence_refs": list(outcome.evidence_refs)}
    closing.update(_ctx_frame(runtime_trace, 0))
    await ws.send_text(json.dumps(closing))
    return outcome.text, used_model


async def _execute_readonly_path(
    plan,
    provider: str,
    api_key: str,
    model: str,
    reasoning: str,
    ws,
    session_id: str,
    runtime_trace,
    objective: str,
    actor_id: str,
):
    """Two model rounds and no more: choose the arguments, read through the gateway, then answer
    from the evidence."""
    runtime = _CONTEXT_RUNTIME
    model_name = model or "?"
    tokens = {"in": 0, "out": 0}
    lease = plan.lease

    def lease_field(name):
        return getattr(lease, name) if lease else ""

    started = {"provider": provider, "model": model_name, "model_rounds": 2}
    started["capability_id"] = lease_field("capability_id")
    started["capability_revision"] = lease_field("revision")
    started["schema_hash"] = lease_field("schema_hash")
    for field in (
        "estimated_input_tokens",
        "reserved_input_tokens",
        "reserved_output_tokens",
        "policy_version",
    ):
        started[field] = getattr(plan, field)
    runtime.record_runtime_event(runtime_trace, "readonly_path.started", started)

    def add_usage(source):
        tokens["in"] += int(source.get("input") or 0)
        tokens["out"] += int(source.get("output") or 0)

    async def halt(text: str, failure: dict):
        """End the turn for the gateway after it stopped early and safely."""
        runtime.record_runtime_event(runtime_trace, "readonly_path.failed", failure)
        frame = {
            "type": "response",
            "content": text,
            "engine": "naota-gateway",
            "model": model_name,
            "session_id": session_id,
            **_ctx_frame(runtime_trace, tokens["in"]),
        }
        await ws.send_text(json.dumps(frame))
        return text, model_name

    planned = await engine.single_tool_plan(
        provider, api_key, model, list(plan.messages), reasoning, plan.tool_spec
    )
    add_usage(planned)
    if planned.get("model"):
        model_name = planned["model"]
        runtime.set_route(runtime_trace, provider, model_name)
    if planned.get("status") != "ok":
        error_code = planned.get("error_code")
        if lease:
            runtime.revoke_capability_lease(
                runtime_trace, lease.lease_id, error_code or "planner_failed"
            )
        # If the provider itself crashed its bill is unknown, so charge a cautious estimate
        # rather than the zero that was seen.
        crashed = str(error_code or "").startswith("provider_exception:")
        charged_in = max(tokens["in"], plan.estimated_input_tokens if crashed else 0)
        charged_out = max(tokens["out"], plan.reserved_output_tokens // 2 if crashed else 0)
        runtime.consume_quota(runtime_trace, plan.reservation_id, charged_in, charged_out)
        return await halt(
            "Model không tạo được arguments đúng contract cho capability read-only. Naota đã "
            "dừng an toàn, chưa gọi tool và không tự chuyển sang vòng agent cũ.",
            {
                "stage": "argument_planner",
                "error_code": error_code or "unknown",
                "model_rounds": 1,
                "tool_calls": 0,
            },
        )

    tool_name = lease.capability_name
    await ws.send_text(
        json.dumps(
            {"type": "tool_call", "tool": tool_name, "content": f"⚙ MCP read-only: {tool_name}"}
        )
    )
    outcome = await _CAPABILITY_EXECUTOR.invoke(
        runtime_trace, actor_id, lease, planned.get("arguments"), plan.route_call
    )
    evidence = outcome.evidence
    if evidence is None or outcome.status != "SUCCEEDED":
        runtime.consume_quota(runtime_trace, plan.reservation_id, tokens["in"], tokens["out"])
        text = (
            "Capability read-only đã dừng an toàn trước vòng tổng hợp. Mã trạng thái: "
            f"{outcome.error_code or outcome.status}."
        )
        if evidence:
            text += f" Evidence đã lưu: {evidence.ref}"
        failure = {
            "stage": "capability_execute",
            "error_code": outcome.error_code,
            "model_rounds": 1,
            "tool_calls": 1,
        }
        return await halt(text, failure)

    await ws.send_text(
        json.dumps({"type": "tool_result", "content": f"Evidence đã lưu: {evidence.ref}"})
    )
    try:
        payload_for_model = json.loads(outcome.model_payload)
    except (TypeError, json.JSONDecodeError):
        payload_for_model = {
            "evidence_ref": evidence.ref,
            "source_type": evidence.source_type,
            "capability_id": lease.capability_id,
            "capability_name": tool_name,
            "capability_revision": lease.revision,
            "content_hash": evidence.content_hash,
            "excerpt": evidence.inline_excerpt,
        }
    compiled = _CONTEXT_COMPILER.compile_evidence_final(plan.compile_request, payload_for_model)
    if compiled.capsule is None or compiled.status != "compiled":
        runtime.consume_quota(runtime_trace, plan.reservation_id, tokens["in"], tokens["out"])
        failure = {
            "stage": "final_compile",
            "error_code": compiled.status,
            "model_rounds": 1,
            "tool_calls": 1,
            "evidence_id": evidence.id,
        }
        return await halt(
            "Đã đọc dữ liệu và lưu evidence nhưng capsule tổng hợp vượt policy hiện tại. Bạn có "
            f"thể dùng lại nguồn này: {evidence.ref}",
            failure,
        )

    written = []
    engine_failed = False
    final_messages = list(compiled.capsule.rendered_request.get("messages") or [])
    async for event in _api_stream(provider, api_key, model, final_messages, reasoning):
        event_type = event["type"]
        if event_type == "usage":
            add_usage(event)
        elif event_type == "text":
            written.append(event["content"])
        elif event_type == "meta":
            model_name = event.get("model") or model_name
            runtime.set_route(runtime_trace, provider, model_name)
        elif event_type == "error":
            engine_failed = True
            runtime.note_error(runtime_trace, "readonly_final_engine_error")
    answer = "".join(written)
    if not answer:
        answer = (
            "Vòng tổng hợp không trả nội dung, nhưng dữ liệu đọc được đã lưu an toàn tại "
            + evidence.ref
        )

    if tokens["in"] or tokens["out"]:
        usage_store.record(provider, model_name, tokens["in"], tokens["out"])
    floor_in = plan.reserved_input_tokens if engine_failed else 0
    floor_out = plan.reserved_output_tokens if engine_failed else 0
    runtime.consume_quota(
        runtime_trace,
        plan.reservation_id,
        max(tokens["in"], floor_in),
        max(tokens["out"], floor_out),
    )
    # The gate scores the model's own text before the source line is added; adding it first
    # would make the missing-evidence check impossible to trip.
    verdict = _QUALITY_GATE.evaluate(
        objective,
        answer,
        "dashboard",
        had_error=engine_failed,
        compiler_report=compiled.trace_report,
        expected_evidence_ref=evidence.ref,
        read_only=True,
    )
    if evidence.ref not in answer:
        answer = f"{answer}\n\nNguồn: {evidence.ref}"
    claim_blocked = "false_action_claim" in verdict.reasons
    if claim_blocked:
        answer = (
            "Bản tổng hợp của model đã bị Quality Gate chặn vì có tuyên bố hành động không phù hợp "
            "với lease read-only. Dữ liệu gốc vẫn được giữ an toàn tại " + evidence.ref
        )
    # The final round was held back so that a blocked claim never shows on screen.
    await ws.send_text(json.dumps({"type": "stream", "content": answer, "tts": False}))
    quality = {
        **verdict.trace_report(),
        "model_rounds": 2,
        "evidence_id": evidence.id,
        "response_blocked": claim_blocked,
    }
    runtime.record_runtime_event(runtime_trace, "quality.canary", quality)
    completed = {
        "provider": provider,
        "model": model_name,
        "model_rounds": 2,
        "tool_calls": 1,
        "response_chars": len(answer),
        "quality_status": verdict.status,
        "evidence_id": evidence.id,
    }
    runtime.record_runtime_event(runtime_trace, "readonly_path.completed", completed)
    final_frame = {
        "type": "response",
        "content": answer,
        "engine": provider,
        "model": model_name,
        "session_id": session_id,
        **_ctx_frame(runtime_trace, tokens["in"]),
    }
    await ws.send_text(json.dumps(final_frame))
    return answer, model_name


async def _schedule_cancel_action(message: str, brain):
    """Delete a reminder or cron job for any engine, function calling or not.

    The gateway acts only when the target is unambiguous, so models without tool calls
    can cancel schedules too while the never-guess rule still holds.
    """
    conversation = [{"role": "user", "content": message or ""}]
    if not engine._schedule_cancel_request(conversation):
        return None
    try:
        tools, route = await mcp_hub.discover_all("full", vault_root=_brain_root(brain))
        return await engine.schedule_cancel_gateway(conversation, tools, route)
    except Exception as exc:
        return {"handled": False, "calls": [],
                "error": f"Không truy cập được kho lịch: {type(exc).__name__}: {exc}"}


def _schedule_cancel_reply(action: dict) -> str:
    """Turn the gateway outcome into the sentence shown to the owner."""
    listing = action.get("list_result")
    if action.get("handled"):
        return str(action.get("result") or "Đã huỷ lịch.")
    if action.get("not_found"):
        return str(listing or "Không có lịch đang chạy để xoá.")
    if not action.get("needs_choice"):
        return "⚠ " + str(action.get("error") or "Không thể thao tác lịch.")
    return ("Đã đọc danh sách lịch thật nhưng có nhiều mục gần giống nhau nên chưa xoá để "
            "tránh nhầm. Cho biết đúng tên hoặc ID cần xoá:\n\n" + str(listing or ""))


_API_PROVIDER_LABELS = {
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic-api": "Anthropic API",
    "openai-oauth": "ChatGPT (OAuth)",
    "gemini": "Google Gemini",
    "groq": "Groq",
    "deepseek": "DeepSeek",
    "ollama": "Ollama",
    "openai-compat": "OpenAI Compatible",
    "anthropic-compat": "Claude Compatible",
    "muse": "Muse",
}


def _api_label(prov):
    """Display name of an API provider id; unknown ids are shown as they are."""
    return _API_PROVIDER_LABELS.get(prov, prov)


def _reasoning_level(mcfg):
    """The main chat's thinking level from the model settings, or the shared default."""
    return model_routing.level_or_default((mcfg or {}).get("reasoning"))


# Assistants keep their own thinking level in frontmatter (`reasoning`) for their chat and
# team turns. One that never picked a level runs at the shared default below rather than
# inheriting the main chat's level. Workflow steps are stricter: see _agent_own_reasoning.
AGENT_REASONING_DEFAULT = model_routing.DEFAULT_LEVEL


def _declared_reasoning(meta) -> str:
    """The `reasoning` value an assistant wrote in its frontmatter, trimmed."""
    return str((meta or {}).get("reasoning") or "").strip()


def _agent_reasoning(meta) -> str:
    """Level for an assistant's chat or team turn: its own valid choice, else the default."""
    chosen = _declared_reasoning(meta)
    if chosen not in engine.REASONING_LEVELS:
        return AGENT_REASONING_DEFAULT
    return chosen


def _agent_own_reasoning(meta) -> str:
    """Level the assistant picked for itself, "" when it picked none or picked "off".

    Workflow steps read this instead of `_agent_reasoning`, so a step whose assistant never
    chose a level keeps running at the engine default rather than suddenly changing depth.
    """
    chosen = _declared_reasoning(meta)
    if chosen == "off" or chosen not in engine.REASONING_LEVELS:
        return ""
    return chosen


def _set_codex_effort_entry(entries, level) -> None:
    """Replace any `model_reasoning_effort=` override in a Codex `-c` list with `level`."""
    entries[:] = [item for item in entries if not str(item).startswith("model_reasoning_effort=")]
    entries.append(f"model_reasoning_effort={level}")


def _apply_step_reasoning(eng, reasoning, codex=False) -> None:
    """Give a workflow step's engine its assistant's own thinking depth.

    The prompt is left alone; an engine that cannot take the level as a real setting simply
    runs at its default.
    """
    if not reasoning:
        return
    try:
        if codex:
            effort = _codex_effort(getattr(eng, "model", "") or "", reasoning)
            if effort:
                _set_codex_effort_entry(eng.extra_config, effort)
            return
        flag_value = _CLI_EFFORT.get(reasoning)
        if flag_value and claude_cli.co_co("--effort"):
            eng.effort = flag_value
    except Exception as exc:  # noqa: BLE001 - a depth setting is never worth failing the step
        print(f"[workflow] step reasoning {reasoning}: {type(exc).__name__}: {exc}", file=sys.stderr)


def _step_reasoning_kw(agent_sysprompt, slug) -> dict:
    """Extra keyword arguments for a step's `mk(...)` call.

    Only `reasoning`, and only when the assistant chose a level, so a caller passing its own
    plain `mk` (tests, older runners) is called with exactly the arguments it expects.
    """
    lookup = getattr(agent_sysprompt, "own_reasoning", None)
    level = lookup(slug) if callable(lookup) else ""
    if not level:
        return {}
    return {"reasoning": level}


def _core_reasoning(mcfg) -> str:
    """Naota Core's level (`model.core_reasoning`).

    It follows the main chat until the owner picks a level inside Core's own chat; after
    that the pick sticks.
    """
    picked = str((mcfg or {}).get("core_reasoning") or "").strip()
    if picked in engine.REASONING_LEVELS:
        return picked
    return _reasoning_level(mcfg)


# Claude Code's own thinking keywords, used only when the installed CLI has no `--effort`
# flag (see `_cli_do_sau`). Note the two top levels share "ultrathink", which is exactly
# why the flag is preferred whenever it exists.
_CLI_THINK_KW = {
    "low": "think",
    "medium": "think hard",
    "high": "think harder",
    "xhigh": "ultrathink",
    "ultra": "ultrathink",
}

# Naota level -> `claude --effort` value (the claude-agent-sdk uses the same ladder). The
# first four match one to one; Naota's "ultra" is what Claude Code calls "max".
_CLI_EFFORT = {"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "ultra": "max"}


def _cli_think(reasoning, message):
    """Append Claude Code's thinking keyword to the prompt ("off" leaves it untouched)."""
    keyword = _CLI_THINK_KW.get(reasoning)
    if keyword:
        return f"{message}\n\n(Suy nghĩ kỹ trước khi trả lời - {keyword})"
    return message


def _gio_luot_noi_mach(cli, prompt, lang: str = ""):
    """Prefix the send time when this turn resumes an existing Claude Code session.

    On `--resume` Claude Code keeps the system prompt of the session's first turn, so the
    clock line inside it is stale (see context_compiler.dong_ho_ngan). A fresh session was
    just built and needs nothing. Any failure returns the prompt as is: a missing time line
    must never break a chat turn.
    """
    resuming = bool(getattr(cli, "session_id", None))
    if not resuming or not isinstance(prompt, str):
        return prompt
    try:
        clock = context_compiler.dong_ho_ngan(lang=lang or lang_mod.detect(prompt)[0])
    except Exception:  # noqa: BLE001
        return prompt
    return f"{clock}\n{prompt}"


def _cli_do_sau(cli, reasoning, message):
    """Set Claude Code's thinking depth for this turn and return the prompt to send.

    Exactly one mechanism is used, never both: passing `--effort` and also adding a keyword
    would burn tokens and land on a different level than the one chosen.

    - CLI with `--effort`: set `cli.effort` and send the message verbatim. The ladders match,
      so the two top levels really differ and no extra sentence is glued to the message.
    - Older CLI: fall back to the keyword appended to the prompt.
    """
    flag_value = _CLI_EFFORT.get(reasoning or "")
    if not flag_value or not claude_cli.co_co("--effort"):
        return _cli_think(reasoning, message)
    try:
        cli.effort = flag_value
    except Exception:  # noqa: BLE001 - an engine without the attribute uses the keyword
        return _cli_think(reasoning, message)
    return message


# Neutral depth hints for CLI engines other than Claude Code. The keywords in _CLI_THINK_KW
# mean something only to Claude Code; any model can read these sentences, and they state the
# depth wanted in plain words.
_GOI_SUY_NGHI = {
    "low": "Trả lời gọn, không cần cân nhắc nhiều.",
    "medium": "Suy nghĩ kỹ trước khi trả lời.",
    "high": "Suy nghĩ thật kỹ, cân nhắc vài hướng rồi mới trả lời.",
    "xhigh": "Suy nghĩ rất kỹ: liệt kê các hướng có thể, tự phản biện, rồi mới trả lời.",
    "ultra": "Dồn công sức tối đa: liệt kê các hướng có thể, tự phản biện từng hướng, "
             "kiểm lại kết luận một lượt nữa rồi mới trả lời.",
}

# Effort names other CLIs understand, lightest first; `co_effort` matches them against the
# CLI's `--help`. Each Naota level maps to its position on this ladder.
_EFFORT_LADDER = ("low", "medium", "high", "xhigh", "max")
_LADDER_POSITION = {level: rank for rank, level in
                    enumerate(("low", "medium", "high", "xhigh", "ultra"))}


def _nhac_suy_nghi(reasoning, message):
    """Append the neutral depth hint to the prompt ("off" or an unknown level: untouched)."""
    hint = _GOI_SUY_NGHI.get(reasoning or "")
    if not hint:
        return message
    return f"{message}\n\n({hint})"


def _co_effort_lui(mod, reasoning):
    """Highest effort flag the installed CLI really declares, at or below the chosen level.

    Stepping down keeps the order sane: when `max` is missing but `xhigh` exists, "ultra"
    becomes xhigh instead of dropping to a prompt hint, which would make the top level weaker
    than the one under it.
    """
    top = _LADDER_POSITION.get(reasoning or "")
    if top is None:
        return []
    for rank in range(top, -1, -1):
        flag = mod.co_effort(_EFFORT_LADDER[rank])
        if flag:
            return flag
    return []


def _model_names_its_effort(mod, model) -> bool:
    """True when the engine module says this model carries its depth in its own name."""
    check = getattr(mod, "model_khoa_effort", None)
    return bool(check and check(model))


def _cli_do_sau_khac(cli, mod, reasoning, message):
    """Thinking depth for Grok Build / Antigravity: a real flag when one exists, else a hint.

    `mod` is the engine module (`grok_cli` / `antigravity_cli`); it owns `co_effort` and knows
    what the local CLI declares. As in `_cli_do_sau`, the two mechanisms never stack.

    A model whose name already carries its depth (an Antigravity id ending in -low/-medium/
    -high) is checked first and gets the message untouched: such a CLI exits with a
    "conflicts with --effort" error when the flag is added, and a prompt hint on top of the
    chosen variant multiplied its thinking tokens and doubled the wait for the first word.
    """
    if _model_names_its_effort(mod, getattr(cli, "model", "") or ""):
        return message
    flag = _co_effort_lui(mod, reasoning)
    if not flag:
        return _nhac_suy_nghi(reasoning, message)
    try:
        cli.effort = flag[1]
    except Exception:  # noqa: BLE001 - an unfamiliar engine falls back to the hint
        return _nhac_suy_nghi(reasoning, message)
    return message


def _link_effort(eng, prov, level) -> bool:
    """Set the effort of a Codex / Grok Build / Antigravity engine built for background work.

    Same rules as a chat turn: Codex reads its model's own ladder (`_codex_effort`); Grok
    Build and Antigravity get the highest declared flag at or below the level; an Antigravity
    model naming its own depth gets nothing. Returns True when a level was applied.
    """
    level = str(level or "")
    if level in ("", "off"):
        return False
    model = str(getattr(eng, "model", "") or "")
    if prov == "openai-oauth":
        effort = _codex_effort(model, level)
        entries = getattr(eng, "extra_config", None)
        if not effort or entries is None:
            return False
        _set_codex_effort_entry(entries, effort)
        return True
    module = {"grok-cli": grok_cli, "antigravity-cli": antigravity_cli}.get(prov)
    if module is None or not hasattr(eng, "effort") or _model_names_its_effort(module, model):
        return False
    flag = _co_effort_lui(module, level)
    if not flag:
        return False
    eng.effort = flag[1]
    return True


def _cli_fast(cli):
    """Fast mode for Claude Code through the SDK `settings` option.

    Applied when this turn has the bolt on and the model supports it; the settings still
    keep the repository CLAUDE.md excluded (claude_cli.naota_claude_settings).
    """
    try:
        wanted = fast_mode.claude_sdk_settings(getattr(cli, "model", "") or "", fast_mode.current())
        cli.fast_settings = claude_cli.naota_claude_settings(wanted)
    except Exception:  # noqa: BLE001 - without the attribute the turn runs at the normal tier
        return


def _cli_chrome(cli, owner=True):
    """Expose the Claude in Chrome tools on owner turns when the owner enabled them.

    Customer bots never get them. Set on every turn because the engine object outlives it.
    """
    enabled = False
    if owner:
        try:
            import claude_chrome
            enabled = claude_chrome.default_on()
        except Exception:  # noqa: BLE001 - browser tools are never worth a failed turn
            enabled = False
    cli.chrome = enabled


def _codex_fast(cli):
    """Fast mode for Codex CLI: one `-c service_tier=...` entry, replacing earlier ones.

    On requests `priority` when the model offers it; off forces `default`, since some models
    default to priority and the user's config.toml may also set it.
    """
    try:
        model = getattr(cli, "model", "") or ""
        tier = fast_mode.codex_override(model, fast_mode.current(), codex_models.tiers_for(model))
        kept_entries = [item for item in (cli.extra_config or [])
                        if not str(item).startswith("service_tier=")]
        if tier:
            kept_entries.append(tier)
        cli.extra_config[:] = kept_entries
    except Exception:  # noqa: BLE001 - the speed tier is never worth a failed turn
        return


# Levels every reasoning Codex model accepts. The real ladder (`model/list`) lives only in
# memory, so right after a restart a background bot would otherwise fall back to the
# config.toml default. These three are passed even before the ladder is known; the rarer
# ones (minimal, xhigh, ultra) wait for it.
_CODEX_COMMON_EFFORTS = ("low", "medium", "high")


def _codex_effort(model, reasoning) -> str:
    """Codex effort to pass for this model and Naota level; "" means pass nothing."""
    model = str(model or "")
    reasoning = str(reasoning or "")
    try:
        mapped = codex_models.muc_cho(model, reasoning)
    except Exception:  # noqa: BLE001 - a failed lookup must not break the turn
        return ""
    if mapped or reasoning not in _CODEX_COMMON_EFFORTS:
        return mapped
    try:
        ladder_known = bool(codex_models.efforts_for(model))
    except Exception:  # noqa: BLE001
        ladder_known = True
    return "" if ladder_known else reasoning


def _codex_do_sau(cli, reasoning, message):
    """Thinking depth for Codex CLI as `-c model_reasoning_effort=<level>`.

    The value comes from the ladder Codex itself declares for the running model, so it is
    never something the model rejects. Without a usable value the turn runs at Codex's
    default and the prompt gets the neutral hint instead.
    """
    effort = _codex_effort(getattr(cli, "model", "") or "", reasoning)
    if not effort:
        return _nhac_suy_nghi(reasoning, message)
    entry = "model_reasoning_effort=" + effort
    if entry not in cli.extra_config:
        cli.extra_config.append(entry)
    return message


def _toml_str(s):
    """A TOML basic string literal with backslashes and quotes escaped."""
    escaped = str(s).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _codex_server_block(name: str, url, headers: dict) -> list:
    """TOML lines describing one HTTP MCP server for a Codex profile."""
    block = [f"[mcp_servers.{name}]", f"url = {_toml_str(url)}", "startup_timeout_sec = 20"]
    if headers:
        block.append(f"[mcp_servers.{name}.http_headers]")
        block.extend(f"{_toml_str(key)} = {_toml_str(value)}" for key, value in headers.items())
    block.append("")
    return block


def _write_codex_profile():
    """Write the Codex profile file so `codex exec -p <profile>` sees Naota's MCP servers.

    With the hub on (the default) the profile holds one hub entry, which gives Codex every
    transport, several accounts and the permission levels. With the hub off it lists each
    HTTP server directly. Returns the profile name, or None when there is nothing to list.
    The name comes from `mcp_hub.codex_profile_name()`, which includes the port when it is
    not the default so several Naota installs under one $HOME keep separate profiles.
    """
    if _hub_enabled():
        return mcp_hub.codex_profile("full")
    # No `default_tools_approval_mode` on purpose: without the hub nothing enforces the
    # permission header, so Codex's own approval prompt is what keeps a sandboxed
    # suggest/auto job away from outside actions. A full job runs unsandboxed and is not asked.
    target = mcp_hub.codex_profile_path()
    toml_lines = []
    written = set()
    for server in mcp_store.servers_for_client():
        name = re.sub(r"[^A-Za-z0-9_]", "_", (server.get("name") or "").strip())
        url = server.get("url")
        if name and url and name not in written:
            written.add(name)
            toml_lines.extend(_codex_server_block(name, url, server.get("headers") or {}))
    try:
        if not written:
            if target.exists():
                target.unlink()
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(toml_lines), encoding="utf-8")
        return mcp_hub.codex_profile_name()
    except Exception as exc:
        print(f"[codex profile] {exc}", file=sys.stderr)
    return None


def _hub_headers(mode: str, root, engine_name: str) -> dict:
    """Headers a CLI engine sends to Naota's MCP hub.

    Every engine sends the same set, so the hub applies one permission rule to all of them.
    X-Naota-Engine lets the hub name the servers from that engine's own user config
    (mcp_hub._ambient_kind).
    """
    return {
        "Authorization": f"Bearer {mcp_hub.hub_token()}",
        "X-Naota-Mode": mode,
        "X-Naota-Engine": engine_name,
        "X-Naota-Vault": mcp_hub.vault_header_value(root),
    }


def _apply_grok_hub(cli, vault_root=None, mode="full"):
    """Point the `grok` process at Naota's MCP hub, scoped to the open brain.

    Grok reads `[mcp_servers.*]` from the config.toml of its working directory, and Naota
    always runs it from the brain root, so writing the file inside the brain is both the
    right place and isolated per brain. The user's personal `~/.grok/config.toml` is never
    touched.

    The entry shape comes from `grok_cli.hub_entry`: each CLI names the URL key differently
    (Grok `url`, `agy` `serverUrl`), and a key copied across engines once left a brain with
    no Naota tools at all.
    """
    root = vault_root or getattr(cli, "cwd", None)
    if not root:
        return cli
    entry = None
    if _hub_enabled():
        entry = grok_cli.hub_entry(mcp_hub.hub_url(), _hub_headers(mode, root, "grok"))
    grok_cli.ghi_mcp_settings(root, entry)
    return cli


def _apply_antigravity_hub(cli, vault_root=None, mode="full"):
    """Point the `agy` process at Naota's MCP hub.

    Two details differ from the other engines:
    - The entry is built by `antigravity_cli.hub_entry()`. `agy` reads `serverUrl` and
      silently ignores any other key, so the shape lives in the engine module.
    - The settings file sits in `agy`'s HOME config, not in the brain (see
      `antigravity_cli.ghi_mcp_settings`). Because that file is shared, a per-brain config
      is added when the CLI accepts one, so two brains running at once keep their own
      headers (the Codex counterpart is `mcp_hub.codex_vault_override`).
    """
    root = vault_root or getattr(cli, "cwd", None)
    if not root:
        return cli
    entry = None
    if _hub_enabled():
        entry = antigravity_cli.hub_entry(mcp_hub.hub_url(),
                                          _hub_headers(mode, root, "antigravity"))
    antigravity_cli.ghi_mcp_settings(root, entry)
    # `agy acp` receives the entry on the session itself rather than from the shared HOME file.
    cli.hub_entry = entry
    try:
        cli.mcp_config = mcp_hub.antigravity_config_path(mode, root) if entry else None
    except Exception as exc:
        print(f"[antigravity hub] config riêng: {exc}", file=sys.stderr)
    return cli


def _apply_codex_hub(cli, vault_root=None):
    """Attach the MCP profile and the current brain to this Codex process only."""
    cli.profile = _write_codex_profile()
    # Images Codex draws land in this brain, even for a Coding session working in a repo.
    cli.vault_root = vault_root
    hub_on = _hub_enabled()
    if hub_on:
        # Replace the previous brain override rather than appending: a Telegram engine keeps
        # one CodexCLI across turns, and stacked overrides would let the last one win.
        mcp_hub.dat_codex_vault(cli.extra_config, vault_root)
    # Only a hub profile needs the per-turn key added to each query.
    cli.hub_turn = hub_on
    return cli


def _strict_mcp_setting() -> bool:
    """The owner's "use only Naota's MCP servers" switch."""
    return bool(cfgmod.read_settings().get("mcp", {}).get("strict"))


def _apply_mcp(cli, mode="full", brain=None):
    """Attach Naota-managed MCP servers to a Claude engine.

    Hub on: one config entry pointing at the hub with X-Naota-Mode, so deny lists,
    permissions and auditing are enforced at the hub. Hub off: the per-server config plus
    --disallowedTools. An empty registry changes nothing and the machine's own MCP is used.
    """
    try:
        # The SDK engine enforces plugin min_mode in process with this.
        cli.naota_mode = mode
        # The working brain is set explicitly for plugin context rather than guessed from
        # the cwd, so it is right wherever an engine is built.
        cli.naota_vault = _brain_root(brain) if brain else None
        if not _hub_enabled():
            cli.mcp_config = mcp_store.config_path()
            cli.mcp_strict = _strict_mcp_setting() and cli.mcp_config is not None
            cli.disallowed_tools = mcp_store.disallowed_tools() or None
            return cli
        # The run's own brain travels as X-Naota-Vault; otherwise the hub's file tools of
        # a scheduled job would act in whichever brain the owner chatted in last.
        cli.mcp_config = mcp_hub.claude_config_path(mode, vault_root=cli.naota_vault)
        # Strict is ignored at full on purpose: the Claude account's own connectors (Gmail,
        # Drive, Calendar) are reachable only as native tools, and a job the owner gave full
        # access must really have it. Strict tightens the lower levels only.
        cli.mcp_strict = (mode != "full" and _strict_mcp_setting()
                          and cli.mcp_config is not None)
    except Exception as exc:
        print(f"[mcp apply] {exc}", file=sys.stderr)
    return cli


# ------------------------------------------------------------
# Settings: providers and model sign-ins (secrets are masked when read)
# ------------------------------------------------------------
# Models page, Connections page MCP block and the first startup hooks: routes/model_signin.py.
# Its register call must stay exactly here (route order and startup order are pinned). What
# stays below is what tests replace on main and the module calls back through its deps.
import routes.model_signin as model_signin_routes  # noqa: E402


async def _cap_nhat_claude(ly_do: str, target: str = "") -> dict:
    """Run `claude update` off the event loop and report which models the new build adds.

    Listing models scans the whole binary (about 200 MB) after each update, which froze the
    server for seconds when done on the loop, so both steps run in worker threads.
    """
    known = set(await asyncio.to_thread(claude_cli.list_models) or [])
    outcome = await asyncio.to_thread(claude_update.cap_nhat, ly_do, target)
    if outcome.get("doi"):
        _PROV_MODELS_CACHE.pop("anthropic-cli", None)
        try:
            listing = await provider_models_index("anthropic-cli", refresh=True)
            current = listing.get("models") or []
        except Exception:
            current = await asyncio.to_thread(claude_cli.list_models) or []
        added = [name for name in current if name.startswith("claude-") and name not in known]
        outcome["model_moi"] = added
        print(f"[claude update] {outcome.get('truoc')} -> {outcome.get('sau')} ({ly_do}); "
              f"model mới: {', '.join(added) or 'không có'}", file=sys.stderr)
    elif not (outcome.get("ok") or outcome.get("docker")):
        print(f"[claude update] không cập nhật được ({ly_do}): {outcome.get('error')}",
              file=sys.stderr)
    return outcome


async def _tu_cap_nhat_claude():
    """Startup hook: the hourly pass that updates Claude Code, Codex and the SDK when due.

    The pass lives in routes/model_signin.py; the hook keeps this name, which the startup order
    and the tests use.
    """
    model_signin_routes.start_hourly_cli_updates()


async def _tu_cap_nhat_agy():
    """Startup hook: the hourly `agy update` pass (routes/model_signin.py)."""
    model_signin_routes.start_hourly_agy_update()


def _claude_account_tokens_soon() -> None:
    """The same daily reminder for each extra Claude account whose token ends within the week."""
    model_cfg = cfgmod.read_settings().get("model") or {}
    for position, account in enumerate(plan_accounts.accounts(model_cfg, "anthropic-cli"), start=1):
        if account["id"] == plan_accounts.MAIN:
            continue
        folder = plan_accounts.home("anthropic-cli", account["id"], create=False)
        token = plan_accounts.claude_token_info(folder)
        expires_at = token.get("token_expires_at")
        if not expires_at or token.get("token_expired"):
            continue
        if int(token.get("token_days_left", 999)) > connect_health.TOKEN_REMIND_DAYS:
            continue
        name = account.get("label") or localefmt.chu(f"tài khoản {position}", f"account {position}")
        day = model_signin_routes.day_month_year(expires_at)
        model_signin_routes.important_notice(localefmt.chu(
            f"Token của tài khoản Claude {name} hết hạn ngày {day}. Vào trang Models, thẻ Claude "
            "Code, mở tài khoản đó và bấm Đăng nhập lại (đăng nhập claude.ai một lần) để tài "
            "khoản không bị dừng.",
            f"The token of Claude account {name} expires on {day}. On the Models page, Claude "
            "Code card, open that account and click Sign in again (one claude.ai sign-in) so it "
            "does not stop."),
            f"claude-token-soon:{account['id']}:{time.strftime('%Y-%m-%d')}")


def _claude_backup_soon() -> None:
    """Remind once per sign-in when Claude Code runs on a login with no backup token.

    Connect Claude signs in first and adds the token second; an owner who stopped after the
    first step has nothing to fall back on. Called from the engine probe. Settings are only
    written when the state changes (first seen missing, notice sent).
    """
    settings = cfgmod.read_settings()
    model_cfg = settings.get("model") or {}
    if not claude_auth.login_then_token():
        return
    if not claude_auth.backup_missing(settings) or model_cfg.get(claude_auth.BACKUP_REMINDED):
        return
    if not model_cfg.get(claude_auth.BACKUP_SINCE):
        # A login older than this check, or made in a terminal: start counting now.
        settings.setdefault("model", {})[claude_auth.BACKUP_SINCE] = int(time.time())
        cfgmod.write_settings(settings)
        return
    reminder_key = claude_auth.backup_remind_key(settings)
    if not reminder_key:
        return
    settings.setdefault("model", {})[claude_auth.BACKUP_REMINDED] = True
    cfgmod.write_settings(settings)
    model_signin_routes.important_notice(localefmt.chu(
        "Claude Code đang chạy bằng phiên đăng nhập claude.ai mà chưa có token dự phòng. Phiên "
        "này hết hạn là bot và việc nền dừng lại. Vào trang Models, thẻ Claude Code, bấm Lấy "
        "token dự phòng (claude.ai đã đăng nhập sẵn, chỉ cần bấm Authorize).",
        "Claude Code runs on its claude.ai sign-in with no backup token. When that sign-in runs "
        "out, bots and background work stop. On the Models page, Claude Code card, click Get "
        "the backup token (claude.ai is already signed in, just click Authorize)."),
        reminder_key)


def _after_mcp_registry_change(profile: bool = True) -> None:
    """After an MCP registry change: drop the hub cache and, usually, rewrite the Codex profile."""
    mcp_hub.invalidate_cache()
    if profile:
        _write_codex_profile()


model_signin_routes.register(app, model_signin_routes.ModelSigninDeps(
    providers_view=lambda cfg: _providers_view(cfg),
    plan_main_signed_in=lambda provider: _plan_main_signed_in(provider),
    effective_main=lambda cfg: _effective_main(cfg),
    sync_legacy_engine=lambda model_cfg: _sync_legacy_engine(model_cfg),
    set_main_model=lambda *a, **k: _set_main_model(*a, **k),
    routing_main_fix=lambda *a, **k: _routing_main_fix(*a, **k),
    routing_migrate=lambda cfg: _routing_migrate(cfg),
    provider_def=lambda provider: _provider_def(provider),
    clear_pin_limit=lambda *a, **k: _clear_pin_limit(*a, **k),
    pin_limited=lambda: _PIN_LIMITED,
    models_cache=lambda: _PROV_MODELS_CACHE,
    provider_models_index=lambda *a, **k: provider_models_index(*a, **k),
    health_cli=lambda: _HEALTH_CLI,
    migrate_reply_lang=lambda: migrate_reply_lang_to_profile(),
    default_brain_dir=lambda: _default_brain_dir(),
    usage_refresh_once=lambda: _usage_refresh_once(),
    brain_root=lambda brain: _brain_root(brain),
    apply_antigravity_hub=lambda *a, **k: _apply_antigravity_hub(*a, **k),
    apply_grok_hub=lambda *a, **k: _apply_grok_hub(*a, **k),
    hub_enabled=lambda: _hub_enabled(),
    strict_mcp=lambda: _strict_mcp_setting(),
    after_mcp_change=lambda *a, **k: _after_mcp_registry_change(*a, **k),
    direct_local_request=lambda request: _direct_local_request(request),
    run_claude_update=lambda *a, **k: _cap_nhat_claude(*a, **k),
    probe_checks=lambda: (_claude_account_tokens_soon, _claude_backup_soon),
    auth_status=lambda *a, **k: claude_auth_status(*a, **k),
    login_ui_start=lambda *a, **k: auth_login_ui_start(*a, **k),
    login_ui_code=lambda code: auth_login_ui_code(code),
    auth_logout=lambda: claude_auth_logout(),
    find_claude_cli=lambda: find_claude_cli(),
    claude_update_hook=_tu_cap_nhat_claude,
    agy_update_hook=_tu_cap_nhat_agy,
))
# Read as main.<name> by tests and by the connect_health hooks further down.
from routes.model_signin import (  # noqa: E402,F401
    _PLAN_LOGIN,
    _claude_main_signed_in,
    _claude_probe_checks,
    _claude_token_forget,
    _claude_token_save,
    _claude_token_soon,
    _plan_login_fresh,
    claude_login_code,
    claude_login_start,
    claude_logout,
    claude_status,
    claude_token_code,
    claude_token_remove,
    claude_token_start,
    grok_login_poll,
    grok_login_start,
    oauth_openai_browser_finish,
    oauth_openai_poll,
)

_cap_nhat_agy = model_signin_routes._update_agy


def _has_browser_session(request) -> bool:
    """True when the request carries a real signed-in browser session."""
    return cfgmod.valid_session(request.cookies.get("naota_session", ""))


def _refresh_hub_and_codex():
    """Drop the hub cache and rewrite the Codex profile after packs or tools change."""
    return mcp_hub.invalidate_cache(), _write_codex_profile()


# Packs page (view, install from .zip, toggle, remove) lives in server/routes/packs.py. The
# register call must stay exactly here: route_table.json pins the route order.
import routes.packs as packs_routes   # noqa: E402

packs_routes.register(app, packs_routes.PacksDeps(
    # A real session is required even on a local install without a password, because
    # installing a pack runs foreign code in the server. API tokens are refused on purpose:
    # automated pack installation should not exist as a path.
    co_phien=_has_browser_session,
    lam_moi_hub=_refresh_hub_and_codex,
    # Wrapped in lambdas: these helpers are defined further down in main.py, and the name is
    # only looked up when the route actually calls it.
    brain_root=lambda b: _brain_root(b),
    agents_changed=lambda root: _pack_agents_changed(root),
))

# Optional tools (a browser Naota can use to test its own pages) register right after the
# packs page: both bring new things onto the machine, so they share one authentication rule.
import routes.tools as tools_routes   # noqa: E402

tools_routes.register(app, tools_routes.ToolsDeps(
    co_phien=_has_browser_session,
    lam_moi_hub=_refresh_hub_and_codex,
))

# Plugin HTTP routes. The core only forwards the request; plugins_host decides who may open a
# route, which routes are public and which run without cookies. Built for Naota Gate, and
# equally used by outside services' webhooks.
# The plugin pass-through and every /connect/* route of the Connections page live in
# server/routes/connect.py; GET and POST /settings in server/routes/settings_page.py. Both
# register calls stay exactly here, so the routes keep their place in the table.
import routes.connect as connect_routes  # noqa: E402
import routes.settings_page as settings_routes  # noqa: E402

connect_routes.register(app, connect_routes.ConnectDeps(
    has_browser_session=lambda request: _has_browser_session(request),
    runs_in_docker=lambda: _deploy_mode() == "docker",
    after_mcp_registry_change=lambda: _after_mcp_registry_change(),
    track_shadow_task=lambda coro: _track_shadow_task(coro),
    write_codex_profile=lambda: _write_codex_profile(),
    notify_owner=lambda *args, **kwargs: _notify_owner(*args, **kwargs),
))
settings_routes.register(app, settings_routes.SettingsDeps(
    dashboard_dir=lambda: DASHBOARD_PATH,
    provider_key_fields=lambda: _PROVIDER_KEY_FIELDS,
    routing_key_fields=lambda: _routing_key_fields(),
    single_key_providers=lambda: _ROUTING_SINGLE_KEY,
    plan_providers=lambda: _ROUTING_PLAN_PROVIDERS,
    provider_def=lambda pid: _provider_def(pid),
    providers_view=lambda cfg: _providers_view(cfg),
    effective_main=lambda cfg: _effective_main(cfg),
    route_ready=lambda mcfg, pid: _route_ready(mcfg, pid),
    pin_limited_until=lambda pid: _pin_limited_until(pid),
    clear_pin_limit=lambda provider: _clear_pin_limit(provider),
    set_main_model=lambda cfg, provider, model: _set_main_model(cfg, provider, model),
    owner_chose_main=lambda mcfg, provider: _routing_owner_chose_main(mcfg, provider),
    sync_legacy_engine=lambda mcfg: _sync_legacy_engine(mcfg),
    key_saved=lambda mcfg, key_field, label: _routing_key_saved(mcfg, key_field, label),
    codex_safe_model=lambda model: _codex_safe_model(model),
    forget_provider_models=lambda provider: _PROV_MODELS_CACHE.pop(provider, None),
    reseed_language=lambda code: _doi_ngon_ngu_hat_giong(code),
    fix_main_route=lambda: _routing_main_fix(),
    restart_telegram=lambda: restart_telegram(),
    restart_zalo_bot=lambda: restart_zalo_bot(),
))
# Read as main.<name> by tests and by the rest of main.py.
from routes.connect import (  # noqa: E402,F401
    _API_MAP_REFRESHING, _local_browser_blocker, connect_add, connect_oauth_callback,
    connect_oauth_start, connect_update,
)
from routes.settings_page import (  # noqa: E402,F401
    _default_model_name, _routing_view, settings_get, settings_set,
)


# ---- Two-way sync of the brains folder with one GitHub repo ----
# Several machines (a laptop and a VPS) can share one repo and meet through it. The page lives on Self-learning
# (console.js renderLearn); the token is kept in settings.json, which git ignores.
import routes.backup as backup_routes   # noqa: E402

backup_routes.register(app, backup_routes.BackupDeps(
    brains_dir=lambda: BRAINS_DIR,
    default_brain_folder=lambda: _default_brain_dir(),
))
from routes.backup import _do_backup   # noqa: E402,F401  (called below in main and by backup_alert)


# ---- Model lists read live from each provider (routes/provider_models.py) ----
# The readers live in the module. The cache and the two entry points tests replace on main stay here.
import routes.provider_models as provider_models_routes   # noqa: E402

provider_models_routes.register(app, provider_models_routes.ProviderModelsDeps(
    provider_def=lambda provider: _provider_def(provider),
    card_label=lambda card: _card_label(card),
    merge_unique=lambda *lists: _gop_giu_thu_tu(*lists),
    models_index=lambda provider, refresh=False: provider_models_index(provider, refresh=refresh),
    find_codex_cli=lambda: find_codex_cli(),
))
# Old names that tests and the rest of main.py read as main.<name>.
from routes.provider_models import (   # noqa: E402,F401
    LIVE_READERS as _LIVE_MODEL_READERS,
    MODEL_LIST_TTL_S as _MODEL_LIST_TTL_S,
    GEMINI_NON_CHAT_WORDS as _GEMINI_KHONG_CHAT,
    OPENAI_NON_CHAT_WORDS as _OPENAI_KHONG_CHAT,
    NoModelListError as _NoModelList,
    antigravity_models as _agy_models,
    chat_capable as _loc_model_chat,
    gateway_base as _gateway_base,
    is_web_page as _is_web_page,
    model_ids as _model_ids,
    openai_list_models as _openai_list_models,
    openai_list_urls as _openai_list_urls,
    read_muse_models as _models_muse,
    remember_catalog as _remember_catalog,
    why_no_models as _why_no_models,
)


# Model lists are read live from each provider, so a provider adding a model needs no change here.
_PROV_MODELS_CACHE = {}  # provider -> {"ids": [...], "ts": float}


async def _fetch_provider_models(provider, m):
    """The provider's model ids read live from its API, or None so the caller falls back to the catalog."""
    if provider == muse.PROVIDER:
        return await _models_muse(m)
    reader = _LIVE_MODEL_READERS.get(provider)
    if reader is None:
        return None
    return await reader(m)


def _gop_giu_thu_tu(*ds):
    """Concatenate lists, dropping empty items and repeats, in order of first appearance."""
    merged = []
    for chunk in ds:
        merged.extend(item for item in chunk or [] if item)
    return list(dict.fromkeys(merged))


async def provider_models_index(provider: str, refresh: bool = False) -> dict:
    """The body of GET /provider/models, also behind Telegram's model menu."""
    cfg = cfgmod.read_settings()
    mcfg = cfg.get("model", {})
    card_def = _provider_def(provider) or {}
    catalogs = mcfg.get("catalog", {}) or {}
    # The fallback is the UNION of the shipped defaults and the remembered catalog. `_remember_catalog` writes the
    # live list to settings.json and config._deep_merge replaces lists instead of joining them, so letting the
    # remembered list win meant a model added to config.py never reached that owner again ("upgraded Naota, still
    # no new model"). A retired model left in the list costs a wrong pick at worst; a new one that never shows up
    # cannot be fixed without editing settings.json by hand.
    fallback = _gop_giu_thu_tu(
        card_def.get("default_models", []), catalogs.get(card_def.get("catalog_key", "")) or []
    )
    now = time.time()
    # The ChatGPT and Antigravity lists belong to one plan account each; a list read while another account ran is
    # not reused after the owner switches or an account rests out of quota. Other providers keep "" here.
    account = plan_accounts.current(mcfg, provider) if provider in ("openai-oauth", "antigravity-cli") else ""
    cached = _PROV_MODELS_CACHE.get(provider)
    if (
        not refresh
        and cached
        and now - cached["ts"] < _MODEL_LIST_TTL_S
        and cached.get("ids")
        and cached.get("account", "") == account
    ):
        return {"models": cached["ids"], "live": True, "cached": True}

    is_gateway = provider in adv_keys.PROVIDERS
    asked_base = _gateway_base(mcfg, provider) if is_gateway else ""
    ids, failure, cause = None, None, ""
    try:
        ids = await _fetch_provider_models(provider, mcfg)
    except _NoModelList as exc:
        cause = str(exc)
    except Exception as exc:
        failure = f"{type(exc).__name__}: {exc}"
        status = getattr(getattr(exc, "response", None), "status_code", 0)
        cause = f"HTTP {status}" if status else type(exc).__name__

    def keep(listed):
        _PROV_MODELS_CACHE[provider] = {"ids": listed, "ts": now, "account": account}
        _remember_catalog(cfg, card_def, listed)

    if not is_gateway:
        if ids:
            keep(ids)
            return {"models": ids, "live": True}
        return {"models": fallback, "live": False, "error": failure or _why_no_models(provider, mcfg)}

    # A gateway card always explains itself in a sentence that says what to do (a raw exception tells the person
    # picking a model nothing). The card may also have switched gateways while this one was asked (key added,
    # removed or rotated); then the list must not be stored under the new gateway's name.
    latest = cfgmod.read_settings().get("model", {})
    same_gateway = _gateway_base(latest, provider) in (asked_base, *[b for _, b in _openai_list_urls(asked_base)])
    if ids and same_gateway:
        keep(ids)
    if ids:
        return {"models": ids, "live": True}
    return {"models": fallback, "live": False, "error": _why_no_models(provider, latest, cause)}


# ---- Memories, the shared profile and the Learn button (routes/memory_page.py) ----
import routes.memory_page as memory_page_routes   # noqa: E402

memory_page_routes.register(app, memory_page_routes.MemoryPageDeps(
    brain_memory_dir=lambda brain: _brain_memory_dir(brain),
    brain_root=lambda brain: _brain_root(brain),
    find_claude_cli=lambda: find_claude_cli(),
    learn_feature=lambda: learn_feature,
))


# Docker's health check and uptime probes all call GET /health. Each call used to find the `claude` binary by
# walking PATH on disk from the event loop, so a stalled disk made the liveness probe itself time out and the
# container was pulled from service while Naota was fine (2026-11-13). The path is now remembered (kept.py).
_HEALTH_CLI = kept.Value(lambda: find_claude_cli(), name="claude cli path")


@app.get("/health")
async def health(request: Request):
    cli_path = _HEALTH_CLI.get()
    report = {"status": "ok", "claude_cli_available": cli_path is not None}
    # The probe is public (watchdog, uptime checks, the CLI). The absolute paths reveal the OS user and install
    # folder, so only a signed-in session or this machine itself gets them (2026-11-10).
    trusted = (
        not cfgmod.gate_active()
        or _direct_local_request(request)
        or cfgmod.valid_session(request.cookies.get("naota_session", ""))
    )
    if trusted:
        report["claude_cli"] = cli_path or "NOT FOUND"
        report["cwd"] = CLAUDE_CWD
    return report


# The note graph (GET /graph, WS /ws/graph) lives in routes/graph.py. It is registered HERE on purpose: Starlette
# matches routes in registration order and tests/python/route_table.json pins that order. _default_brain_dir is
# handed over as a lambda because it is defined further down.
import routes.graph as graph_routes  # noqa: E402

graph_routes.register(
    app,
    graph_routes.GraphDeps(default_brain_dir=lambda: _default_brain_dir(), vault_path=lambda: OBSIDIAN_VAULT_PATH),
)


# Brain folders, notes with frontmatter, assistant files and the File Manager's path rules live in
# brain_paths.py; the routes that move files in and out of a brain live in routes/file_manager.py.
# Both read main.py's names through the lookup handed over here, and every function comes back
# under the name it has always had (tests and other modules read main.<name>).
import brain_paths  # noqa: E402

brain_paths.wire(lambda name: globals()[name])
from brain_paths import (  # noqa: E402,F401
    _AGENT_META_LOCK, _BRAIN_IS_DIR, _DEFAULT_BRAIN_DIR, IMG_EXTS, STAGING, AgentGoneError,
    _brain_paths_changed, agents_index, load_workflow_graph,
)
from urllib.parse import urlparse as parse_url  # noqa: E402  (host of a webhook address, _tailnet_only_warning)

_sanitize_filename = brain_paths.clean_file_name
_unique_path = brain_paths.free_path
_default_brain_dir = brain_paths.default_brain_folder
_brain_key = brain_paths.canonical_brain_key
_brain_keys = brain_paths.brain_key_spellings
_cung_brain = brain_paths.same_brain
_brain_ui_value = brain_paths.picker_value
_resolve_subfolder = brain_paths.find_or_make_subfolder
_managed_brain_dir = brain_paths.managed_brain_folder
_brain_error = brain_paths.brain_refusal
_save_upload_stream = brain_paths.stream_upload_to_disk
_inherited_repos = brain_paths.inherited_repo_names
_seed_chat_repos = brain_paths.attach_inherited_repos
_muc_quyen_luot_chat = brain_paths.turn_permission
_slugify = brain_paths.slug_keeping_accents
_ascii_slug = brain_paths.ascii_slug
_read_md = brain_paths.read_note
_write_md = brain_paths.write_note
_today = brain_paths.today_iso
NHOM_MAC_DINH = brain_paths.DEFAULT_GROUP
_nhom_cua = brain_paths.group_of
_agent_tag_fields = brain_paths.agent_tag_view
_sua_meta_file = brain_paths.edit_note_meta
_sua_meta_agent = brain_paths.edit_agent_meta
_TAG_ERRORS = brain_paths.TAG_ERROR_TEXT
_loi_tag = brain_paths.tag_refusal
_agent_memory = brain_paths.agent_memory_text
_agent_md_path = brain_paths.agent_file_path
_agent_recall_block = brain_paths.recalled_memory_block
_boc_bai_hoc = brain_paths.split_lessons
_rules_without_owner = brain_paths.rules_as_lessons
_log_agent_run = brain_paths.append_agent_run
_form_flag_on = brain_paths.form_flag
_app_version = brain_paths.app_version
_TEXT_EXTS = brain_paths.TEXT_SUFFIXES
_kept_files = brain_paths.attached_file_paths
_path_within = brain_paths.inside_folder
_outside_error = brain_paths.outside_area_error
_safe_path = brain_paths.confined_path
_files_rel = brain_paths.ceiling_rel
_scan_note_md = brain_paths.scan_note

# Imports at the top of main.py that only the code split out of this part still used. Named here so
# pyflakes keeps quiet until the top of the file is tidied when the split is merged.
_SPLIT_OUT_IMPORTS = (agent_runtime, brain_export, fastyaml, FileResponse, lesson_format, md_repair,
                      vault_tree_prefs, verify_rubric, workflow_runtime, yaml)


# The trial dashboard (improvement_trial_dashboard._VERIFIED_HOST_FUNCTIONS) proves that these names are
# plain functions compiled from main.py itself, so they stay small defs here instead of aliases.
def _brain_root(brain: str) -> str:
    """Folder of a brain (brain_paths.brain_folder)."""
    return brain_paths.brain_folder(brain)


def _brain_sub(root, new_name: str, old_rel: str) -> Path:
    """A brain subfolder in the flat layout, or its legacy place (brain_paths.brain_subfolder)."""
    return brain_paths.brain_subfolder(root, new_name, old_rel)


def _agents_dir(brain):
    return brain_paths.agents_folder(brain)


def _workflows_dir(brain):
    return brain_paths.workflows_folder(brain)


def _skills_dir(brain):
    return brain_paths.skills_folder(brain)


def _files_ceiling(brain: str) -> Path:
    """Highest folder the File Manager may reach (brain_paths.browse_ceiling)."""
    return brain_paths.browse_ceiling(brain)


def _files_root(brain: str) -> Path:
    """Current browse ceiling, kept as an alias for old call sites."""
    return _files_ceiling(brain)


def _safe_serve_path(brain: str, rel: str) -> Path:
    """`rel` resolved for reading or serving, confined to the ceiling (brain_paths.readable_path)."""
    return brain_paths.readable_path(brain, rel)


def skills_index(brain) -> list:
    """Skill catalogue of a brain with the system flag and usage numbers (GET /skills, Telegram).
    Kept in main.py: test_skill_usage reads this function's own code.

    Read through skill_router, the reader the engine uses, so the list is what really runs:
    <brain>/skills/<slug>/SKILL.md, then the legacy .claude/skills mirror and the old .agents
    folder. A disabled skill sits in <base>/.disabled/<slug>."""
    root = _brain_root(brain)
    shipped = system_sync.system_skill_slugs()  # skills that come with the app version
    counters = skill_usage.read_usage(root)  # positive signal only
    checked_at = time.time()
    catalogue = []
    # Names and descriptions follow the interface language, falling back to the original.
    for skill in skill_router.list_skills(root, localefmt.ngon_ngu_giao_dien()):
        record = counters.get(skill['slug'])
        record = record if isinstance(record, dict) else {}  # a damaged sidecar entry
        catalogue.append({
            **skill,
            'system': skill['slug'] in shipped,
            'use_count': brain_paths.use_count(record),
            'last_used_at': record.get('last_used_at'),
            'pinned': bool(record.get('pinned', False)),
            # 'stale' means never used and old enough. Display only: skills Claude Code loads
            # natively skip the counter, so zero uses does not mean useless and nothing is
            # switched off for it.
            'stale': skill_usage.is_stale(record, brain_paths.mtime_or_none(skill['path']), checked_at),
        })
    return catalogue


brain_ident.set_default_dir(_default_brain_dir)
naota_core.AGENTS_DIR = _agents_dir  # Naota Core keeps its own agent file wherever the brain keeps its agents


def _cwd_luot_chat(row, brain: str) -> str:
    """Folder the engine works in for one chat turn: the brain, except for a Coding page session
    (channel `coding:<repo id>`), which runs in its repo or worktree so the model edits the source
    tree. coding_store answers "" once that repo left the list or the worktree was deleted by hand,
    and the turn then falls back to the brain instead of failing on a missing folder."""
    folder = ""
    with contextlib.suppress(Exception):
        sid = (row or {}).get("id") or ""
        folder = coding_store.cwd_cua_phien(sid) if sid else ""
    if folder:
        return folder
    return _brain_root(brain)


def _khoi_coding(row, brain=""):
    """Prompt block of a chat tied to code (brain_paths.coding_prompt_block)."""
    return brain_paths.coding_prompt_block(row, brain)


# POST /upload. The file routes are registered at four spots, each where its block used to be, so the
# route table keeps its order (routes/__init__.py, rule 2).
import routes.file_manager as file_manager_routes  # noqa: E402

file_manager_routes.register_upload(app)

_BRAINS_MD_CAP = 5000  # the most .md files counted per brain for the brain picker


# The other staging routes, the vault layout, the brain list and its saved orders live in routes/brains.py.
# Registered HERE, right after /upload, so the routes keep their place in the table.
import routes.brains as brains_routes  # noqa: E402

brains_routes.register(app, brains_routes.BrainsDeps(
    staging_dir=lambda: STAGING,
    brains_dir=lambda: BRAINS_DIR,
    legacy_brain_path=lambda: BRAIN_PATH,
    project_root=lambda: PROJECT_ROOT,
    default_brain_dir=lambda: _default_brain_dir(),
    brain_root=lambda brain: _brain_root(brain),
    managed_brain_dir=lambda brain: _managed_brain_dir(brain),
    resolve_subfolder=lambda root, regex, default: _resolve_subfolder(root, regex, default),
    sanitize_filename=lambda name: _sanitize_filename(name),
    csp_guard=lambda resp, media_type: _csp_neu_chay_script(resp, media_type),
    ingest_engine=lambda: _aux_swap(claude_engine(system_prompt=SYSTEM_PROMPT, cwd=CLAUDE_CWD),
                                    mode="auto", tag="ingest"),
    brain_memory_dir=lambda brain: _brain_memory_dir(brain),
    rebuild_index=lambda brain: rebuild_naota_index(brain),
    paths_changed=lambda: _brain_paths_changed(),
    count_md=lambda path, cap: _count_md(path, cap),
    note_cap=lambda: _BRAINS_MD_CAP,
    brain_error=lambda vi, en, status: _brain_error(vi, en, status),
    store=lambda: get_store(),
    loops=lambda: loop_feature,
    reminders=lambda: reminders_feature,
    run_backup=lambda: _do_backup(),
))
# Old names that tests and the rest of main.py still use (main._duong_staging(name), main.list_brains()...).
from routes.brains import (  # noqa: E402,F401
    DASHBOARD_SEED, NAOTA_README, SCHEMA_SEED, STANDARD_STRUCTURE, TASKINBOX_SEED,
    brain_set_default, brain_ties, delete_brain, list_brains, new_brain, vault_check, vault_init,
)
_BRAIN_NOTE_COUNT_TTL_S = brains_routes.NOTE_COUNT_TTL_S
_brain_note_counts = brains_routes.note_counts
_check_structure = brains_routes.structure_report
_doi_ngon_ngu_hat_giong = brains_routes.reseed_language
_duong_staging = brains_routes.staged_file
_ensure_brain_scaffold = brains_routes.scaffold_brain
_ensure_default_brain = brains_routes.scaffold_default_brain
_list_brains_sync = brains_routes.brain_listing
_migrate_legacy_brain = brains_routes.migrate_legacy_brain
_safe_brain_name = brains_routes.clean_brain_name
_sync_system_all_brains = brains_routes.sync_system_everywhere


# Export a whole brain as one .zip and import it back (server/brain_export.py).
file_manager_routes.register_brain_transfer(app)


# ---- Agent recall ----
# A big assistant memory is not preloaded whole any more: its rules and a map go into the system prompt, passages
# matching a message travel at the top of that message, and `naota_recall` searches the rest. A memory shorter than
# agent_recall.min_chars() is still loaded whole, and any failure here falls back to the whole memory.
_AGENT_RECALL = None


def _agent_recall_engine():
    """The shared AgentRecall, made the first time it is needed (kept here: it rebinds a global)."""
    global _AGENT_RECALL
    if _AGENT_RECALL is None:
        _AGENT_RECALL = agent_recall.AgentRecall(cfgmod.STATE_DIR)
    return _AGENT_RECALL


# Partners page, Naota Core card, an assistant's documents and links, skills (routes/studio.py).
import routes.studio as studio_routes  # noqa: E402

studio_routes.register(app, studio_routes.StudioDeps(
    brain_root=lambda brain: _brain_root(brain),
    brain_key=lambda brain: _brain_key(brain),
    brain_keys=lambda brain: _brain_keys(brain),
    brain_memory_dir=lambda brain: _brain_memory_dir(brain),
    default_brain_dir=lambda: _default_brain_dir(),
    read_md=lambda path: _read_md(path),
    write_md=lambda path, meta, body: _write_md(path, meta, body),
    atomic_write_text=lambda path, text: _atomic_write_text(path, text),
    today=lambda: _today(),
    ascii_slug=lambda text: _ascii_slug(text),
    agents_dir=lambda brain: _agents_dir(brain),
    skills_dir=lambda brain: _skills_dir(brain),
    agent_md_path=lambda brain, slug: _agent_md_path(brain, slug),
    agent_memory=lambda brain, slug: _agent_memory(brain, slug),
    agent_tag_fields=lambda meta: _agent_tag_fields(meta),
    agent_reasoning=lambda meta: _agent_reasoning(meta),
    # model_provider of a saved agent: "" for a vendor Naota does not know.
    stored_provider=lambda provider_id: provider_id if provider_id in AGENT_PROVIDERS else "",
    meta_lock=lambda: _AGENT_META_LOCK,
    tag_refusal=lambda code, status: _loi_tag(code, status),
    form_flag_on=lambda value: _form_flag_on(value),
    same_brain=lambda a, b: _cung_brain(a, b),
    agents_index=lambda brain, with_prompt: agents_index(brain, kem_prompt=with_prompt),
    skills_index=lambda brain: skills_index(brain),
    recall_engine=lambda: _agent_recall_engine(),
    recall_block=lambda brain, slug, query: _agent_recall_block(brain, slug, query),
    readable_suffixes=lambda: PROJECT_GHIM_DUOI,
    safe_serve_path=lambda brain, rel: _safe_serve_path(brain, rel),
    text_call=lambda system, prompt, tag, spec=None: _improvement_text_call(system, prompt, tag, spec=spec),
    get_store=lambda: get_store(),
    resonance_store=lambda: _resonance_store(),
    resonance_store_loaded=lambda: _RESONANCE_STORE is not None,
    team_api=lambda: _TEAM_API,
    core_pin=lambda mcfg: _core_pin(mcfg),
    core_reasoning=lambda mcfg: _core_reasoning(mcfg),
    core_model_view=lambda mcfg: _core_model_view(mcfg),
    set_core_pin=lambda provider, model: _set_core_pin(provider, model),
    provider_def=lambda pid: _provider_def(pid),
    auto_agent_model=lambda profile, prompt: _auto_agent_model(profile, prompt),
    clear_agent_chat_pins=lambda brain, slug: _clear_agent_chat_pins(brain, slug),
    asset_target=lambda brain, rel: _asset_target(brain, rel),
    asset_missing=lambda: _asset_missing(),
    project_text_refused=lambda text: _project_text_refused(text),
    suspend_skill=lambda brain, slug: _improvement_suspend_skill(brain, slug),
))
# Old names that the rest of main.py, other modules and tests still use (main.<name>).
_AGENT_RECALL_NOTE = studio_routes.RECALL_NOTE
_agent_recall_prepare = studio_routes.recall_prepare
_agent_recall_query = studio_routes.recall_query
_agent_recall_status = studio_routes.recall_status
_agent_recall_enrich_soon = studio_routes.recall_enrich_soon
_BAI_HOC_HEADER = studio_routes.LESSONS_HEADER
_BAI_HOC_TRAN = studio_routes.LESSONS_CAP
_BAI_HOC_RE = studio_routes.LESSON_LINE_RE
_ghi_bai_hoc = studio_routes.store_lessons
_ghi_luat_chu = studio_routes.store_owner_rules
_agent_run_task_text = studio_routes.run_task_text
_core_auto_on = studio_routes.core_auto_on
_core_refusal = studio_routes.core_refusal
_agent_file = studio_routes.agent_file
_agent_assets_sua = studio_routes.edit_agent_assets
_agent_add_doc = studio_routes.add_agent_document
_repo_names_form = studio_routes.repo_names_from_form
_repos_prepare = studio_routes.prepare_repos
from routes.studio import agent_get, list_agents, list_skills, save_agent  # noqa: E402,F401  (tests read main.<name>)


# File Manager: listing, Vault tree preferences and search (routes/file_manager.py). How high it may
# browse is brain_paths.browse_ceiling; the helpers below are read by tests and routes/notes_share.py.
file_manager_routes.register_browse(app)
from routes.file_manager import files_list, files_search, files_tree_prefs, files_tree_prefs_save  # noqa: E402,F401
_AN_THU_MUC = file_manager_routes.HIDDEN_FOLDER_NAMES
_co_thu_muc_con = file_manager_routes.has_visible_subfolder
_fold_accents = file_manager_routes.fold_accents
_walk_brain = file_manager_routes.walk_brain
_MD_HONG_MAX_HIT = file_manager_routes.DAMAGED_MAX_HITS
_quet_md_hong = file_manager_routes.damaged_notes
# Folder zips: tests replace the file cap and the chunked copy on main, and routes/notes_share.py
# reads both through its deps.
_ZIP_MAX_FILES = file_manager_routes.ZIP_FILE_CAP
_zip_add = file_manager_routes.add_to_zip
_RESET_SCRIPTS = file_manager_routes.RESET_SCRIPT_NAMES
_reset_kind = file_manager_routes.install_kind
_reset_script = file_manager_routes.reset_script_for


# Note repair, file reads and writes, folder zips, open-with-app, password reset help, public share
# links (/s/), the dataview index and tasks, workflows, capability edits, export/import and /usage
# live in routes/notes_share.py. Registered HERE so the routes keep their place in the table.
import routes.notes_share as notes_share_routes  # noqa: E402

notes_share_routes.register(app, notes_share_routes.NotesShareDeps(
    brain_root=lambda *a: _brain_root(*a),
    brain_key=lambda *a: _brain_key(*a),
    brains_dir=lambda: BRAINS_DIR,
    files_root=lambda *a: _files_root(*a),
    files_rel=lambda *a: _files_rel(*a),
    safe_path=lambda *a: _safe_path(*a),
    safe_serve_path=lambda *a: _safe_serve_path(*a),
    path_within=lambda *a: _path_within(*a),
    outside_error=lambda: _outside_error(),
    resolve_subfolder=lambda *a: _resolve_subfolder(*a),
    sanitize_filename=lambda *a: _sanitize_filename(*a),
    unique_path=lambda *a: _unique_path(*a),
    save_upload_stream=lambda *a: _save_upload_stream(*a),
    atomic_write_text=lambda *a: _atomic_write_text(*a),
    text_exts=lambda: _TEXT_EXTS,
    safe_brain_name=lambda *a: _safe_brain_name(*a),
    direct_local_request=lambda *a: _direct_local_request(*a),
    damaged_notes=lambda *a: _quet_md_hong(*a),
    damaged_note_cap=lambda: _MD_HONG_MAX_HIT,
    zip_add=lambda *a: _zip_add(*a),
    zip_max_files=lambda: _ZIP_MAX_FILES,
    reset_kind=lambda: _reset_kind(),
    reset_script=lambda *a: _reset_script(*a),
    reset_scripts=lambda: _RESET_SCRIPTS,
    get_store=lambda: get_store(),
    scan_note=lambda *a: _scan_note_md(*a),
    taskinbox_seed=lambda: TASKINBOX_SEED,
    today=lambda: _today(),
    read_md=lambda *a: _read_md(*a),
    write_md=lambda *a: _write_md(*a),
    edit_file_meta=lambda *a: _sua_meta_file(*a),
    edit_agent_meta=lambda path, edit, chi_ghi_khi=None: _sua_meta_agent(path, edit, chi_ghi_khi),
    agent_gone=AgentGoneError,
    # Taken once, as the old module-level table did: tests that swap _agents_dir later do not
    # redirect pin and tag edits.
    meta_folders={"agent": _agents_dir, "workflow": _workflows_dir},
    agents_dir=lambda *a: _agents_dir(*a),
    workflows_dir=lambda *a: _workflows_dir(*a),
    skills_dir=lambda *a: _skills_dir(*a),
    agents_index=lambda *a, **kw: agents_index(*a, **kw),
    group_of=lambda *a: _nhom_cua(*a),
    agent_tag_fields=lambda *a: _agent_tag_fields(*a),
    tag_refusal=lambda *a: _loi_tag(*a),
    core_refusal=lambda: _core_refusal(),
    ascii_slug=lambda *a: _ascii_slug(*a),
    load_workflow_graph=lambda *a: load_workflow_graph(*a),
    context_runtime=lambda: _CONTEXT_RUNTIME,
    app_version=lambda: _app_version(),
    rebuild_index=lambda *a: rebuild_naota_index(*a),
))
# Old names that tests, other modules and the rest of this file still use.
from routes.notes_share import (  # noqa: E402,F401
    agent_tag_delete, agent_tag_rename, brain_file_compat, capability_meta, files_delete, files_download,
    files_mdindex, files_rename, files_taskadd, files_taskcheck, files_write, files_zip, raw_file_response,
    save_workflow, toggle_workflow, workflow_manifests, workflows_index,
)
files_md_hong = notes_share_routes.files_md_damaged
files_md_hong_sua = notes_share_routes.files_md_repair
_md_hong_da_sach = notes_share_routes.brain_marked_clean
_THU_MUC_LOGIC = notes_share_routes.LOGICAL_FOLDERS
_ZIP_DONE = notes_share_routes.ZIP_PROGRESS
_csp_neu_chay_script = notes_share_routes.sandbox_if_scriptable
_ung_vien_tai_nguyen = notes_share_routes.asset_candidates
_share_sibling = notes_share_routes.sibling_of_page
_share_ten = notes_share_routes.share_display_name
_MD_TASK_RE = notes_share_routes.TASK_LINE
_MD_TAG_RE = notes_share_routes.INLINE_TAG
_md_task_fields = notes_share_routes.task_fields
_json_safe_fm = notes_share_routes.json_safe_value
_frontmatter_tags = notes_share_routes.frontmatter_tags
_get_workflow_canary = notes_share_routes.workflow_canary
_openrouter_credits = notes_share_routes.openrouter_credits


# Token dashboard: /usage/summary, /usage/insights, /usage/refresh (routes/file_manager.py).
file_manager_routes.register_usage(app)
_USAGE_REFRESH_LOCK = file_manager_routes._USAGE_REFRESH_LOCK
_usage_refresh_once = file_manager_routes.refresh_usage_once
_tool_result_insight = file_manager_routes.tool_output_insight


# ---- Usage page header: "what am I spending, and is it worth it" ----------------------
# The fixed per-turn cost of each saving preset is measured from the real prompt (about 20 ms
# plus a pass over the tool catalogue). Cheap for a page load, too much for a background loop
# that asks every 10 minutes, so the result is kept per brain for 10 minutes.
# That cache, the three routes and the budget check live in routes/usage_page.py.
import routes.usage_page as usage_page_routes  # noqa: E402

usage_page_routes.register(app, usage_page_routes.UsagePageDeps(
    refresh=lambda: _usage_refresh_once(),
    estimate_savings=lambda brain: _uoc_tinh_tiet_kiem(brain),
    openrouter_credits=lambda model_cfg: _openrouter_credits(model_cfg),
    current_preset=lambda runtime_cfg: current_preset(runtime_cfg),
    presets=lambda: RUNTIME_PRESETS,
    input_price=lambda model, model_cfg: _gia_input_1m(model, model_cfg),
    main_model_name=lambda model_cfg: _ten_model_chinh(model_cfg),
    engine_view=lambda runtime_cfg: _engine_runtime_view(runtime_cfg),
    channel_gap=lambda: _kenh_con_thieu(),
    notify_owner=lambda *args, **kwargs: _notify_owner(*args, **kwargs),
))
# Old names, read by the background loop below and by tests as main.<name>.
_PHI_MUC_CACHE = usage_page_routes.turn_cost_cache
_NGAN_SACH_LAST = usage_page_routes.last_budget_check
_bao_cao_tuan_neu_toi_gio = usage_page_routes.weekly_report_if_due
usage_tong_quan = usage_page_routes.usage_overview
usage_bao_cao = usage_page_routes.token_report


async def _kiem_ngan_sach(nhac: bool = True) -> dict:
    """The budget check under its old name and keyword (usage_page.check_budget)."""
    return await usage_page_routes.check_budget(remind=nhac)


async def usage_ngan_sach(gia_goi_thang_usd="", ngan_sach_thang_usd="", tran_5h="", tu_phanh="",
                          bao_cao_tuan=""):
    """The budget form called with the field names the page posts (tests do this)."""
    return await usage_page_routes.apply_budget_form(
        gia_goi_thang_usd, ngan_sach_thang_usd, tran_5h, tu_phanh, bao_cao_tuan)


# ============================================================
# WORKFLOW RUNNER: steps, verdicts, assistant prompts, run history, /workflows/* (workflow_runner.py)
# ============================================================
# The runners and the engine builder moved there too; tests swap them as main.<name>, and the module
# reads main.py's globals by name at call time, so such a swap still reaches every caller.
import workflow_runner  # noqa: E402

workflow_runner.register(app, workflow_runner.WorkflowRunnerDeps(main_global=lambda name: globals()[name]))
from workflow_runner import (  # noqa: E402,F401  (used below, and read by tests as main.<name>)
    _GRAPH_TRACE_STATUS,
    _LESSON_RULE,
    _TOOLKIT_RULES,
    _WORKFLOW_UNATTENDED_SOURCES,
    _agent_builder_block,
    _agent_chat_prompt,
    _agent_overlay,
    _agent_procedure_block,
    _agent_project_block,
    _agent_review_proposals,
    _background_agent_prompt,
    _collect_verifier,
    _dm_agent_key,
    _dm_feedback_prompt,
    _dm_lessons_prompt,
    _dm_session_pin,
    _dm_session_started,
    _execute_workflow_resume_raw,
    _finish_background_agent_run,
    _graph_node_runner,
    _graph_owner_stop,
    _graph_run_events,
    _improvement_agent_key,
    _improvement_read_agent,
    _owner_rule_note,
    _plan_extra_steps,
    _prepare_vault_skills,
    _route_step_model,
    _run_capability_node,
    _run_workflow_step,
    _stage_learned_procedure,
    _step_grant,
    _strip_dm_react,
    _verify_failed_message,
    _workflow_verdict,
    close_cut_workflow_runs,
    workflow_capability_guard,
)
_ghi_lich_su = workflow_runner._record_run_history
_ket_luot_agent = workflow_runner._finish_agent_turn
from workflow_runner import (  # noqa: E402,F401  (the runners, swapped by tests as main.<name>)
    _agent_turn_system_prompt,
    _execute_workflow_raw,
    _improvement_agents,
    _workflow_agent_helpers,
    execute_workflow_graph,
    execute_workflow_resume,
)


# Kept here: tests/python/test_owner_notice_no_fixed_pronoun.py allows its wording in main.py only.
def _agent_identity_block(name) -> str:
    """Who the assistant is when talking to its owner: a partner inside Naota, not a bare model.

    The prompt opened with name and role but never said where the assistant lives, so on Codex it
    answered "who are you" with ChatGPT, and an API engine's "you run on model X" pulled the same
    way. Naming the engine is still right when the owner asks which MODEL is running."""
    lines = (
        '',
        '# Bạn là ai',
        f'- Bạn là {name}, một cộng sự (trợ lý chuyên trách) trong NAOTA, hệ trợ lý AI cá nhân của'
        ' chủ. Naota là hệ thống bạn chạy bên trong: cùng brain, cùng kết nối và công cụ, nhưng vai,'
        ' giọng và bộ nhớ là của bạn.',
        f'- Hỏi bạn là ai thì trả lời bạn là {name}, cộng sự trong Naota của chủ, kèm vai của mình.'
        ' KHÔNG tự nhận là ChatGPT, Claude, Gemini, Grok hay một trợ lý AI chung chung. Chỉ khi chủ'
        ' hỏi rõ đang chạy model hay engine nào mới nói đúng tên model đó.',
    )
    return '\n'.join(lines) + '\n'


async def execute_workflow(
    brain, slug, input="", tools=None, session_id="", source="other", input_luu=None, mode=None
):
    """Run a workflow AND record its history; every caller (Partners, Kanban, reminders) comes here.
    `source` (web | kanban | reminder | loop | other) only filters the history later. `input_luu` is the
    text to record when it differs from what the engine receives (workflow_runner.run_and_record)."""
    async for ev in workflow_runner.run_and_record(brain, slug, input, tools, session_id, source,
                                                   input_luu, mode):
        yield ev


# ============================================================
# SELF-IMPROVING LOOPS (Beta): their scheduling, self-learning and the background schedulers
# ============================================================
# The helpers background work uses to reach the owner (inbox, bell, the asking web chat, Telegram,
# Zalo, security notices) and the file tools a loop may use now live in improvement_loops.py. main
# keeps the session store, the chat runtime and the bots and lends them as lambdas, so a test that
# swaps main.<name> (`_gui_qua_kenh`, `_notify_owner`, `get_store`...) still reaches the moved code.
import improvement_loops  # noqa: E402

improvement_loops.configure(improvement_loops.NoticeDeps(
    session_store=lambda: get_store(),
    chat_runtime=lambda: _CHAT_RUNTIME,
    partner_muted=lambda row: _partner_muted(row),
    hub_enabled=lambda: _hub_enabled(),
    push_chat_answer=lambda sid, text: _push_chat_answer(sid, text),
    live_sessions=lambda: _phien_con_hieu_luc(),
    brain_key=lambda brain: _brain_key(brain),
    same_brain=lambda one, other: _cung_brain(one, other),
    agents_index=lambda *a, **k: agents_index(*a, **k),
    workflows_index=lambda brain: workflows_index(brain),
    push_to_chat=lambda *a, **k: push_to_chat(*a, **k),
    web_chat_post=lambda *a, **k: _send_to_web_chat(*a, **k),
    notify_owner=lambda *a, **k: _notify_owner(*a, **k),
    file_inbox=lambda *a, **k: _bo_vao_hom_thu(*a, **k),
    deliver=lambda *a, **k: _gui_qua_kenh(*a, **k),
    zalo_send=lambda *a, **k: _zalo_send_to(*a, **k),
))
# Old names, read as main.<name> by tests and by the chat, Telegram and team code below.
from improvement_loops import (  # noqa: E402,F401
    READONLY_TOOLS, SAFE_FILE_TOOLS, WEB_CHAT_PREFIX, _owner_zalo_target,
    ORIGIN_REPORT_CAP as TRAN_BAO_KHUNG_GOC, PENDING_PUSHES as _PUSH_TASKS,
    action_level as _act_level, alert_owner_telegram as _alert_owner_telegram,
    fit_telegram as _cat_cho_tg, goal_card_parts as _resonance_card,
    is_receipt_block as _is_receipt_block, loop_mcp_patterns as _loop_mcp_allow,
    loop_notice as _loop_notify,
    owner_telegram_id as _owner_telegram_id,
    report_route as _report_route, security_alert_text as _security_alert_text,
    telegram_send_to as _tg_send_to, zalo_send_to as _zalo_send_to,
)


def _with_job_card(options: dict) -> dict:
    """Keyword arguments of an old main entry point, its `viec` (the job card) renamed for the module."""
    options["job_card"] = options.pop("viec")
    return options


# The three doors keep their old names and their `viec` keyword: Kanban, reminders, webhooks and tests
# pass viec=..., and callers read these signatures to learn which keywords a sender accepts.
async def _bo_vao_hom_thu(owner_chat, text, *, kind="answer", label="", source="", quiet=False, brain="",
                          dedup="", routing="", level="", group="", decision=None, viec=None,
                          push_if_away=False, title="", summary="", push_body=None, channel=""):
    return await improvement_loops.file_inbox_entry(**_with_job_card(dict(locals())))


async def _notify_owner(owner_chat, text, *, kind="answer", label="", source="", quiet=False, ngan="",
                        viec=None, web="", card="", brain="", dedup="", level="", group="", title="",
                        summary="", in_chat=True, buttons=None) -> tuple:
    return await improvement_loops.notify_owner(**_with_job_card(dict(locals())))


async def _gui_qua_kenh(owner_chat, text, *, ngan="", viec=None, web="", card="", buttons=None) -> tuple:
    return await improvement_loops.deliver_to_channel(**_with_job_card(dict(locals())))


async def _bao_ve_khung_goc(origin_sid: str, brain, kind: str, slug: str, conv_sid: str, text: str) -> bool:
    """Old name of improvement_loops.report_back_to_origin, used by the /agent and /workflow runs below."""
    return await improvement_loops.report_back_to_origin(origin_sid, brain, kind, slug, conv_sid, text)


async def _send_to_web_chat(sid, text, *, viec=None, web="", card="") -> tuple:
    # With a job card the chat gets its own `web` version: the card already shows the status and a
    # button to the Tasks page. A Resonance goal card travels on its own.
    if card:
        posted = await push_to_chat(sid, text, card=card)
    else:
        posted = await push_to_chat(sid, (web or text) if viec else text, viec=viec)
    return (True, "") if posted else (False, "Không tìm thấy phiên chat web để báo")


def khoi_viec(viec) -> str:
    """The hidden <!-- NAOTA_VIEC: {...} --> block that dashboard/chat-viec.js draws as a job CARD.

    Kept inside the message, so a reload or a reopened chat draws the same card, and removed by
    `strip_control_blocks` for Telegram, Zalo and the inbox like any NAOTA_* block. An
    `acceptance_check` of "unverified" turns the green "done" into a warning; `at` (when the result
    came) is shown on a folded reminder card."""
    if not isinstance(viec, dict):
        return ""
    kept = {key: str(viec.get(key))[:200]
            for key in ("kind", "status", "title", "id", "call", "acceptance_check", "at")
            if viec.get(key)}
    if not kept:
        return ""
    payload = json.dumps(kept, ensure_ascii=False).replace("-->", "- ->")
    return f"<!-- NAOTA_VIEC: {payload} -->"


async def push_to_chat(session_id, text, viec=None, card="", nho="") -> bool:
    """Post ONE Naota message into a web chat session outside the normal question and answer.

    Background work (Kanban, loops, reminders) ends after the chat turn closed, so there is no
    reply to write into, and a dashboard user once got no status and no answer. The message is
    saved first (a closed tab or a reload still shows it), then broadcast to whoever has it open.
    """
    target = str(session_id or "").strip()
    body = channel_context.strip_control_blocks(text or "").strip()
    if not target or not body:
        return False
    # Cards are added after stripping: `viec` job card, `nho` memory/change receipt, `card` goal.
    if isinstance(viec, dict) and not viec.get("at"):
        viec = {**viec, "at": int(time.time())}
    job_card = khoi_viec(viec)
    if job_card:
        body = f"{job_card}\n{body}"
    if nho and _is_receipt_block(nho):
        body = f"{body}\n{nho}"
    goal_card, receipt = _resonance_card(card)
    if goal_card:
        body = f"{body}\n{goal_card}"
    message_id = None
    try:
        extra = {"report": receipt} if receipt else {}
        message_id = get_store().append_message(target, "assistant", body, **extra)
    except Exception as e:
        print(f"[push_to_chat] lưu phiên lỗi: {type(e).__name__}: {e}", file=sys.stderr)
    try:
        # With the id and content hash the pushed bubble gets its reaction row without a reload.
        event = {"type": "push", "content": body, "session_id": target}
        if message_id is not None:
            event.update(message_id=int(message_id), content_sha=sessions.content_sha(body))
        await _CHAT_RUNTIME.publish(event)
    except Exception as e:
        print(f"[push_to_chat] bắn WebSocket lỗi: {type(e).__name__}: {e}", file=sys.stderr)
    return True


# Jobs handed off by the voice brain ("talking apart from doing"), grouped PER SESSION so exactly
# one chat's jobs can be cancelled. asyncio holds a pending task only weakly, so without this
# registry a job could be collected mid-run and die without a word.
_VOICE_BG_TASKS: dict = {}
VOICE_BG_TIMEOUT = 600.0   # seconds; past it the user hears a real sentence, not endless silence


def _nho_viec_nen_giong(conv_sid: str, task) -> None:
    key = str(conv_sid)
    _VOICE_BG_TASKS.setdefault(key, set()).add(task)

    def forget(finished):
        live = _VOICE_BG_TASKS.get(key)
        if live is not None:
            live.discard(finished)
            if not live:
                _VOICE_BG_TASKS.pop(key, None)

    task.add_done_callback(forget)


def huy_viec_nen_giong(conv_sid: str) -> int:
    """Cancel every unfinished background job of one voice session; returns how many.

    `_voice_bg_task`'s cancel path does the rest (unregister, close the card as BLOCKED with a
    reason, post a line). Live handoffs still running after their call ended sit here too, and
    `voice_live_ws._ask_brain` posts "stopped" for them."""
    pending = [task for task in list(_VOICE_BG_TASKS.get(str(conv_sid)) or []) if not task.done()]
    cancelled = 0
    for task in pending:
        task.cancel()
        cancelled += 1
    return cancelled


# The loops themselves live in self_improve.py: any number of loops, one file each under
# <vault>/Naota/loops/<slug>.md, state in <vault>/Naota/loop-state.json, one run at a time under a
# single lock. Its router serves /loops/* and the legacy /loop/*.
import self_improve  # noqa: E402

loop_feature = self_improve.register(app, self_improve.LoopDeps(
    # prompt language: the Settings pin or the task's own language (not always vi since 2026-11-15)
    build_system_prompt=_background_system_prompt, brain_root=_brain_root,
    aux_model=_aux_model, aux_swap=_aux_swap, aux_swap_spec=_aux_swap_spec,
    atomic_write_text=_atomic_write_text, project_root=PROJECT_ROOT, state_dir=cfgmod.STATE_DIR,
    safe_tools=SAFE_FILE_TOOLS, readonly_tools=READONLY_TOOLS, notify=_loop_notify,
    # each round reports to whoever asked for the loop (empty: Naota Core of the loop's brain)
    report=_notify_owner,
    # loops READ real data through the MCP servers Naota manages
    apply_mcp=_apply_mcp, mcp_allow_patterns=_loop_mcp_allow,
    # A loop made in a partner chat runs as that assistant on its own model and effort; the check
    # run stays on the background model. `_agent_job_spec` is defined further down, so a lambda.
    build_agent_prompt=_background_agent_prompt, finish_agent_run=_finish_background_agent_run,
    agent_job_spec=lambda brain, slug: _agent_job_spec(brain, slug, tag="loop")))
_LOOP_LOCK = loop_feature.lock   # old name, still read by the scheduler code further down


def _read_loop_config():
    return loop_feature.read_config()


def _write_loop_config(cfg):
    loop_feature.write_config(cfg)


async def run_loop_cycle(reason="manual"):
    """Old entry point: run the loop that is most overdue."""
    return await loop_feature.run_due(reason)


# ---- SELF-LEARNING (learn.py): rewiring after turns, auto-Wiki, skills, curator ----
# A READ-ONLY fork returns a JSON manifest that trusted Python writes, failing closed through git.
# Off by default (enabled=False, mode=dry-run), so switching it on is safe.
import learn as learn_mod  # noqa: E402

learn_feature = learn_mod.register(app, learn_mod.LearnDeps(
    build_system_prompt=_background_system_prompt, brain_root=_brain_root,
    brain_memory_dir=_brain_memory_dir, resolve_subfolder=_resolve_subfolder,
    aux_model=lambda: _aux_model("learn"), aux_swap=_aux_swap,
    atomic_write_text=_atomic_write_text, sessions_store=get_store(), state_dir=cfgmod.STATE_DIR,
    readonly_tools=READONLY_TOOLS,
    stage_agent_procedure=lambda brain, slug, text: _stage_learned_procedure(brain, slug, text),
    pick_agent_model=lambda meta, body: _auto_agent_model(meta, body),
    side_work_paused=lambda: _side_work_paused(), learning_lessons=lambda brain: _learning_lessons_block(brain)))

# Naota Core's first knob that is not a model choice: how many learnable turns queue up before an
# automatic batch, moved by plain code from how many recent batches learned nothing.
_LEARN_LIMITS = learn_mod.LearnFeature
core_loop.register(core_loop.Knob(
    id="learn.min_turns",
    title_vi="Số lượt tối thiểu trước một mẻ tự học", title_en="Turns needed before a learning batch",
    lo=_LEARN_LIMITS.MIN_TURNS_LO, hi=_LEARN_LIMITS.MIN_TURNS_HI, default=_LEARN_LIMITS.MIN_TURNS_DEFAULT,
    read=learn_feature.min_turns, write=learn_feature.set_min_turns, rule=learn_feature.min_turns_rule))


# ---- The schedulers: Kanban (tasks.py), reminders (reminders.py), the Mine tab, scouts, webhooks ----
# Page watches and the incident desk too. The small callables they are built with live in
# scheduler_glue.py, which reaches main's objects through lambdas resolved at call time.
import tasks as tasks_mod  # noqa: E402
import scheduler_glue  # noqa: E402

scheduler_glue.configure(scheduler_glue.SchedulerDeps(
    brains_dir=lambda: BRAINS_DIR,
    telegram_bot=lambda: _TG_BOT,
    zalo_bot=lambda: _ZALO_BOT,
    context_runtime=lambda: _CONTEXT_RUNTIME,
    loop_feature=lambda: loop_feature,
    tasks_feature=lambda: tasks_feature,
    reminders_feature=lambda: reminders_feature,
    incident_desk=lambda: incident_desk,
    keepwarm=lambda: _KEEPWARM,
    brain_root=lambda brain: _brain_root(brain),
    default_brain_dir=lambda: _default_brain_dir(),
    agents_index=lambda *a, **k: agents_index(*a, **k),
    list_brains=lambda: _list_brains_sync(),
    claude_engine=lambda **options: claude_engine(**options),
    apply_mcp=lambda *a, **k: _apply_mcp(*a, **k),
    aux_swap=lambda *a, **k: _aux_swap(*a, **k),
    sandbox_engine=lambda *a, **k: _reply_policy_sandbox_engine(*a, **k),
    execute_workflow=lambda *a, **k: execute_workflow(*a, **k),
    notify_owner=lambda *a, **k: _notify_owner(*a, **k),
    loop_mcp_allow=lambda: _loop_mcp_allow(),
))
from scheduler_glue import (  # noqa: E402,F401  (old names, read as main.<name>)
    _customer_profile_ask, schedules_run_here,
    background_brains as _background_brains, cold_cache_decision as _cold_cache_decision,
    cold_cache_note as _cold_cache_note, cold_cache_rotate as _cold_cache_rotate,
    incident_post as _incident_post, missing_phone_channel as _kenh_con_thieu,
    notify_ready as _notify_ready, order_draft_ask as _order_draft_ask,
    order_pos_call as _order_pos_call, order_pos_specs as _order_pos_specs,
    read_machine_switch as schedules_this_machine_get,
    save_machine_switch as schedules_this_machine_set, scout_run as _scout_run,
    tasks_overview as viec_all, webhook_call_tool as _webhook_call_tool,
    webhook_list_tools as _webhook_list_tools, webhook_run_workflow as _webhook_run_workflow,
)


async def _webhook_send(chat_id, text, viec=None, web="", brain="", dedup=""):
    return await scheduler_glue.webhook_send(chat_id, text, job_card=viec, web=web, brain=brain, dedup=dedup)


async def _watch_send(chat_id, text, viec=None, web="", brain="", dedup=""):
    return await scheduler_glue.watch_send(chat_id, text, job_card=viec, web=web, brain=brain, dedup=dedup)

# Kanban: SQLite holds the lifecycle and a dedicated dispatcher sweeps every brain, apart from the
# reminder scheduler. Background Claude, Codex and API models share aux_engine and one permission
# policy. Orchestration is off by default and switched on per brain.
tasks_feature = tasks_mod.register(app, tasks_mod.TasksDeps(
    brain_root=_brain_root, workflows_dir=_workflows_dir, atomic_write_text=_atomic_write_text,
    # running a workflow, and resuming one once an approval is answered on the Tasks page
    execute_workflow=execute_workflow, execute_workflow_resume=execute_workflow_resume,
    # background prompt: the Settings language pin or the task's own language
    build_system_prompt=_background_system_prompt, aux_model=_aux_model, aux_swap=_aux_swap,
    apply_mcp=_apply_mcp, mcp_allow_patterns=_loop_mcp_allow, safe_tools=SAFE_FILE_TOOLS,
    state_dir=cfgmod.STATE_DIR, scheduler_brains=_background_brains,
    # Finished tasks report to whoever asked; nobody recorded means the brain's Naota Core chat
    report=_notify_owner))

# Self-learning and the Kanban board feed each other:
#  - learn -> Kanban: work the learning engine proposes lands in the backlog; learn.py decides
#    whether it may (the "task" capability is off by default) and tasks.enqueue drops duplicates.
#  - Kanban -> learn: a job that finishes or gets stuck is queued for learning, so lessons come
#    from what Naota did, not only from what was said in chat.
learn_feature.deps.enqueue_task, tasks_feature.deps.learn_hook = tasks_feature.enqueue, learn_feature.enqueue_job

# Reminders set from chat (reminders.py: "in 30 minutes remind me...", "8:30 tomorrow"). Naota books
# them through POST /reminders on localhost and the background scheduler wakes on time: notify mode
# sends the text back, task mode runs an engine first.
import reminders as reminders_mod  # noqa: E402
import webhook_lazy  # noqa: E402  (route table only; the webhook platform itself loads at startup)
import incident_desk as incident_desk_mod  # noqa: E402
import change_receipt  # noqa: E402
import team_bundle  # noqa: E402
import chat_recall  # noqa: E402
import cache_keepwarm  # noqa: E402


async def _bao_nhac_hen(chat_id, text, viec=None, web="", brain="", dedup="", notice=None, in_chat=True,
                        buttons=None) -> tuple:
    """How a reminder reports: (chat_id, text) -> (ok, err), through `_notify_owner`, so it gets
    the inbox, the web chat for "web:<sid>" and the push like every report. A scheduled job's run
    is a "report"; reminders._bell_notice picks the bell wording that arrives in `notice`."""
    bell = notice if isinstance(notice, dict) else {}
    return await _notify_owner(
        chat_id, text, kind="report", source="reminder",
        viec=viec, web=web, brain=brain, dedup=dedup,
        **{key: str(bell.get(key) or "") for key in ("level", "group", "title", "summary")},
        in_chat=in_chat, buttons=buttons,
    )


async def _send_voice_file(chat_id, path, brain) -> tuple:
    """Hand the spoken note over as a file where the channel needs the file itself: "zalo:<id>" to
    the Zalo bot, Telegram to the asking chat or else the owner's own (as `_report_route` does).
    The web chat plays the link already."""
    target = str(chat_id or "").strip()
    if target.startswith("zalo:"):
        return await _zalo_send_file_to(target[len("zalo:"):], path)
    if _TG_BOT is None or target.startswith("web:"):
        return False, "no file channel"
    chat = target or _owner_telegram_id()
    return await _TG_BOT.send_file(path, chat=chat) if chat else (False, "no Telegram chat")


async def _zalo_send_file_to(chat_id, path) -> tuple:
    """One image (a scheduled report drawn as a picture) to one chat of the owner's Zalo bot, under
    `_zalo_send_to`'s rules: bot on, chat allow-listed. Zalo Bot sends photos only, and
    ZaloBot.send_file answers (False, reason) for anything else."""
    zcfg = cfgmod.read_settings().get("zalo_bot", {})
    target = str(chat_id or "").strip()
    if not zcfg.get("enabled") or not zcfg.get("token"):
        return False, localefmt.chu("Bot Zalo chưa bật", "The Zalo bot is off")
    allowed = tg_parse_ids(zcfg.get("chat_id"))
    if not target or (allowed and target not in allowed):
        return False, localefmt.chu("Chat Zalo này không nằm trong danh sách được phép",
                                    "This Zalo chat is not on the allow-list")
    return await (_ZALO_BOT or zalo_bot.ZaloBot(zcfg["token"], "", None)).send_file(path, chat=target)


import my_tasks as my_tasks_mod  # noqa: E402
import gcal_read  # noqa: E402

# "Mine" tab of the Tasks page: the owner's own tasks and habits, one JSON store per brain.
my_tasks_feature = my_tasks_mod.register(app, my_tasks_mod.MyTasksDeps(
    brain_root=_brain_root, atomic_write_text=_atomic_write_text,
    scheduler_brains=_background_brains, notify=scheduler_glue.my_task_notice,
    tz=reminders_mod.VN_TZ, ask=scheduler_glue.habit_coach_ask,
    calendar=gcal_read.events,  # Google Calendar events, read only
    brain_ui=_brain_ui_value,  # the header countdown names the brain as the brain picker does
))

import scout as _scout_mod  # noqa: E402 - naota_scout shows up in the hub only after a runner is set
_scout_mod.configure(_scout_run)

reminders_feature = reminders_mod.register(app, reminders_mod.RemindersDeps(
    brain_root=_brain_root, atomic_write_text=_atomic_write_text,
    register_brain=scheduler_glue.register_outside_brain, scheduler_brains=_background_brains,
    send_telegram=_bao_nhac_hen, notify_ready=_notify_ready,
    # the Settings language pin, or the reminder's own language
    build_system_prompt=_background_system_prompt, aux_model=_aux_model, aux_swap=_aux_swap,
    aux_swap_spec=_aux_swap_spec, safe_tools=SAFE_FILE_TOOLS, readonly_tools=READONLY_TOOLS,
    # task-mode reminders read real data through the MCP hub
    apply_mcp=_apply_mcp, mcp_allow_patterns=_loop_mcp_allow,
    make_voice=lambda brain, text: scheduler_glue.voice_note_path(brain, text),
    send_file=lambda chat_id, path, brain: _send_voice_file(chat_id, path, brain),
    # A reminder made in a partner chat runs as that assistant, with its own model and effort
    # (a lambda: _agent_job_spec is defined later in this file).
    build_agent_prompt=_background_agent_prompt, finish_agent_run=_finish_background_agent_run,
    agent_job_spec=lambda brain, slug: _agent_job_spec(brain, slug, tag="reminder")))

webhook_feature = webhook_lazy.register(app, {
    "state_dir": lambda: cfgmod.STATE_DIR,
    "atomic_write_text": _atomic_write_text,
    "run_task": scheduler_glue.webhook_task,
    "run_workflow": _webhook_run_workflow,
    "workflow_exists": lambda brain, slug: (_workflows_dir(brain) / f"{slug}.md").is_file(),
    "send": _webhook_send,
    "base_url": scheduler_glue.webhook_base_url,
    "plugin_handler": scheduler_glue.webhook_plugin_handler,
    "call_tool": _webhook_call_tool,
    "list_tools": _webhook_list_tools,
    "brain_exists": scheduler_glue._webhook_brain_visible,
})

# Page watches (web_watch.py) cost no tokens: each check downloads the page and compares its text.
# The owner hears only about real changes, and a model runs only when the watch has the AI summary.
import web_watch  # noqa: E402

watch_feature = web_watch.register(app, web_watch.WebWatchDeps(
    state_dir=lambda: cfgmod.STATE_DIR, brain_root=lambda name: str(Path(_brain_root(name)).resolve()),
    summarize=scheduler_glue.watch_summarize, send=_watch_send, channels=_kenh_con_thieu))

# Numbers for both tabs of the Tasks page (task_stats.py), and which chatbot created a job
# (bot_jobs.py) so the page and its numbers group that job under its bot.
import task_stats  # noqa: E402
import bot_jobs  # noqa: E402

bot_jobs_feature = bot_jobs.register(app, bot_jobs.BotJobsDeps(
    brain_root=_brain_root, list_bots=chatbot_store.list_bots, turns=chatbot_log._nap,
    loops=loop_feature.list_loops, task_store=lambda: tasks_feature.store,
), tz=reminders_mod.VN_TZ)
task_stats_feature = task_stats.register(app, task_stats.TaskStatsDeps(
    brain_root=_brain_root, task_store=lambda: tasks_feature.store,
    my_tasks=lambda: my_tasks_feature, agent_names=scheduler_glue.stats_agent_names,
    bot_jobs=bot_jobs_feature.map, tz=reminders_mod.VN_TZ,
))

# Login vault (login_vault.py): the owner's sign-in cookies, encrypted, reused by naota_login and
# by page watches. Its routes demand a real dashboard session, so an API token can neither read nor
# add a sign-in. A sign-in may also be loaded into the Playwright browser (browser_login.py), and
# disabling or deleting it removes it from that browser as well.
import browser_login  # noqa: E402
import login_vault  # noqa: E402

login_vault.register(app, login_vault.LoginVaultDeps(
    state_dir=lambda: cfgmod.STATE_DIR, has_session=scheduler_glue.vault_has_session,
    forget_browser=browser_login.forget, fetch=web_watch.fetch,
))

# Incidents: a background run that breaks is handed to Naota Core (incident_desk.py); next to it a
# read-only health scan of every store (sentinel.py). After the team incidents and Sentinel ideas
# of OpenMausBot.
incident_desk = incident_desk_mod.IncidentDesk(incident_desk_mod.IncidentDeps(
    state_dir=lambda: cfgmod.STATE_DIR, atomic_write_text=_atomic_write_text,
    enabled=scheduler_glue.incidents_enabled, ask=scheduler_glue.incident_ask, post=_incident_post,
    retry={"reminder": scheduler_glue.incident_retry_reminder,
           "kanban": scheduler_glue.incident_retry_kanban},
))
for _feature_with_incidents in (tasks_feature, loop_feature, reminders_feature, webhook_feature):
    _feature_with_incidents.deps.incident_hook = incident_desk.report

# Keep a Claude Code chat's prompt cache warm through a short pause; off until switched on.
_KEEPWARM = cache_keepwarm.KeepWarm(
    enabled=lambda: bool(scheduler_glue.keepwarm_settings().get("enabled", False)),
    window_min=scheduler_glue.keepwarm_window,
    busy=lambda sid: luot_dang_chay.has_turn(WEB_CHAT_PREFIX + sid),
)

# /incidents, /sentinel/scan, /cache-keepwarm, /schedules/this-machine and /viec/all, at their old
# place in the route table.
scheduler_glue.register(app)


# ============================================================
# Background work around a chat turn lives in server/chat_background.py: the chat's status strip
# (GET /background), commands an engine leaves running, the push for a finished answer, the line
# about an unbacked promise, and file links in an answer. What it needs from here goes in as deps.
# ============================================================
import chat_background  # noqa: E402

chat_background.register(app, chat_background.ChatBackgroundDeps(
    brain_root=lambda brain: _brain_root(brain),
    notify_owner=lambda *a, **k: _notify_owner(*a, **k),
    get_store=lambda: get_store(),
    context_runtime=lambda: _CONTEXT_RUNTIME,
    loop_feature=lambda: loop_feature,
    tasks_feature=lambda: tasks_feature,
    reminders_feature=lambda: reminders_feature,
    live_sessions=lambda: _phien_con_hieu_luc(),
    web_chat_prefix=WEB_CHAT_PREFIX,
    push_tasks=_PUSH_TASKS,
))
# Old names: tests and the chat code below still use them as main.<name>.
from chat_background import FOLLOWUP_DEPTH as _DO_SAU_NOI_TIEP  # noqa: E402,F401
from chat_background import LINE_SUFFIX_RE as _LINE_SUFFIX_RE  # noqa: E402,F401
from chat_background import WEB_FOLLOWUPS as _NOI_TIEP_WEB  # noqa: E402,F401
from chat_background import background_active  # noqa: E402,F401
from chat_background import background_view as _viec_nen_view  # noqa: E402,F401
from chat_background import better_link_target as _link_muc_tieu_moi  # noqa: E402,F401
from chat_background import brain_file_link as _link_file_trong_brain  # noqa: E402,F401
from chat_background import drop_slash_before_drive as _bo_gach_truoc_o_dia  # noqa: E402,F401
from chat_background import files_written_in_turn as _files_vua_ghi  # noqa: E402,F401
from chat_background import missing_file_links as _missing_file_links  # noqa: E402,F401
from chat_background import missing_file_links_note as _missing_file_links_note  # noqa: E402,F401
from chat_background import normalize_file_links as _chuan_hoa_link_file  # noqa: E402,F401
from chat_background import on_job_finished as _khi_tien_trinh_xong  # noqa: E402,F401
from chat_background import push_chat_answer as _push_chat_answer  # noqa: E402,F401
from chat_background import strip_file_uri as _go_file_uri  # noqa: E402,F401
from chat_background import unbacked_promise_note as _canh_bao_hua_suong  # noqa: E402,F401
# These head-of-file imports now serve only the modules split out of this block. They stay
# until the merge step tidies the head of main.py, which every split shares.
_HEAD_IMPORTS_IN_USE_ELSEWHERE = (background_status, image_gen, ops_index_watch, urllib.parse, winproc)


async def _nhan_nuoi_tien_trinh(tag: str, brain: str, owner_chat: str, final_text: str,
                                do_sau: int = 0, tu_lam_tiep: bool = True) -> str:
    """End of a turn: adopt what the engine left running (chat_background.adopt_leftover_jobs).
    Kept here under the old keywords, which the web and Telegram turns pass."""
    return await chat_background.adopt_leftover_jobs(tag, brain, owner_chat, final_text,
                                                     depth=do_sau, may_continue=tu_lam_tiep)


tien_trinh_nen.dat_khi_xong(_khi_tien_trinh_xong)


@app.on_event("startup")
async def _khoi_dong_tien_trinh_nen():
    """An engine runs its background commands in a session of their own, so they outlive a
    server restart: watch them again."""
    try:
        tien_trinh_nen.khoi_dong()
    except Exception as err:
        print(f"[tien trinh nen] khởi động lỗi: {type(err).__name__}: {err}", file=sys.stderr)


async def _bao_luot_dai_xong(conv_sid: str, brain, turn_tag: str, user_message: str, final_text,
                             elapsed: float) -> bool:
    """A long dashboard turn, or the follow-up of a background job, is over: file its answer in
    the bell, which rings the phone too. The chat already shows the answer, the bell only says it
    is there (turn_done_notice.py). True when a notice went in."""
    answer = str(final_text or "")
    if not turn_done_notice.should_notify(elapsed, user_message, answer):
        # A short turn gets a push at most, and only under "notify every answer".
        return _bao_luot_xong_ngan(conv_sid, answer)
    # The owner has this chat open somewhere and sees the answer: a bell copy would be noise.
    if push_presence.watching(conv_sid):
        return False
    import chat_bridge

    # Work an outside AI sent: chat_bridge rings once by itself if that AI did not read it.
    if chat_bridge.co_viec(conv_sid):
        return False
    gist = turn_done_notice.notice_text(channel_context.strip_control_blocks(answer))
    if not gist:
        return False
    return bool(await _bo_vao_hom_thu(
        WEB_CHAT_PREFIX + conv_sid, gist, kind="answer", source="job",
        label=turn_done_notice.label(elapsed, user_message), brain=_brain_key(brain),
        dedup=f"turn:{turn_tag}", push_if_away=True))


def _bao_luot_xong_ngan(conv_sid: str, final_text: str) -> bool:
    """A short dashboard turn under "notify every answer" (push.turn_done = "all"): a push and
    never a bell entry. True when one was scheduled; a missed push never fails the turn."""
    try:
        if not conv_sid or not turn_done_notice.every_turn(cfgmod.read_settings()):
            return False
        import chat_bridge

        return False if chat_bridge.co_viec(conv_sid) else _push_chat_answer(conv_sid, final_text)
    except Exception as err:  # noqa: BLE001
        print(f"[turn push] {type(err).__name__}: {err}", file=sys.stderr)
        return False


# ============================================================
# The Tasks page reads exactly two sources: loops (lasting work on a cycle, GET /loops) and
# reminders (one-off work, GET /reminders). No hand-kept registry, no merged endpoint. The old
# Schedule tab went with its five /automations* routes, which nothing ever ran.
# ============================================================


# ============================================================
# Naota/index.md (the operations index), GET /lint and GET /naota/index:
# server/capabilities_index.py. Gathering a brain's capabilities and the system prompt lines
# built from it stay here, because improvement_trial_dashboard proves these functions are the
# code on disk of main.py.
# ============================================================
def _gather_capabilities(brain: str, skills=None) -> dict:
    """Everything the brain can do, by kind. `skills` is a list_skills() result the caller
    already holds, so one walk of the tree can be shared; None walks it here.

    It stays in main.py: improvement_trial_dashboard checks that this very function is the code
    on disk, and a test compiles it alone in a namespace with only Path, plugins_host and the
    three path helpers, so anything else sits on a branch that test does not take or inside a
    try block."""
    root = Path(_brain_root(brain))
    caps: dict = {kind: [] for kind in ("agents", "skills", "workflows", "loops", "plugins")}
    folder = _agents_dir(brain)
    if folder.is_dir():
        for md in sorted(folder.glob("*.md")):
            meta, _ = _read_md(md)
            caps["agents"].append({
                "slug": md.stem, "name": meta.get("name", md.stem), "role": meta.get("role", ""),
                "model": meta.get("model", ""), "tags": agent_tags.tags_of(meta),
                "skills": meta.get("skills", []) or []})
    folder = _workflows_dir(brain)
    if folder.is_dir():
        for md in sorted(folder.glob("*.md")):
            meta, _ = _read_md(md)
            chain = meta.get("steps", []) or []
            caps["workflows"].append({
                "slug": md.stem, "name": meta.get("name", md.stem),
                "status": workflow_graph.workflow_status(meta), "description": meta.get("description", ""),
                "group": _nhom_cua(meta),
                "agents": [step.get("agent") for step in chain if isinstance(step, dict)],
                "n_steps": len(chain)})
    # <root>/skills plus the .claude/skills and .agents fallbacks, de-duplicated by skill_router.
    listed = skill_router.list_skills(root) if skills is None else skills
    caps["skills"] = [{field: entry[field] for field in ("slug", "name", "description", "group", "enabled")}
                      for entry in listed]
    try:
        loop_states = loop_feature.read_state(brain)
        for loop in loop_feature.list_loops(brain):
            caps["loops"].append({
                "slug": loop["slug"], "name": loop["name"], "enabled": loop["enabled"],
                "mode": loop["mode"], "interval_min": loop["interval_min"], "goal": loop["goal"],
                "paused": bool(loop_states.get(loop["slug"], {}).get("auto_paused_reason"))})
    except Exception:  # noqa: BLE001 - no loop feature yet: the index simply lists none
        pass
    # Only tools this brain can really see. describe() reads manifests and knows nothing of a
    # tool's visible_fn (naota_goal, for one, shows only where Resonance is on); listing a hidden
    # tool would invite a call to nothing.
    try:
        seen = {tool["fn"] for tool in plugins_host.plugin_tools("full", str(root))[0]}
    except Exception:  # noqa: BLE001 - then describe() alone decides what is listed
        seen = None
    try:
        for plugin in plugins_host.describe(str(root)):
            tools = plugin["tools"]
            if seen is not None and plugin["loaded"] and tools:
                tools = [name for name in tools if name in seen]
                if not tools:
                    continue  # every tool of it is hidden here
            row = {field: plugin[field] for field in ("slug", "name", "source", "description",
                                                       "enabled", "loaded", "gated", "min_mode")}
            row.update(tools=tools, hooks=plugin["hooks"], error=plugin["error"])
            caps["plugins"].append(row)
    except Exception:  # noqa: BLE001 - an unreadable plugin folder leaves the rest listed
        pass
    return caps


import capabilities_index  # noqa: E402

capabilities_index.register(app, capabilities_index.CapabilityDeps(
    brain_root=lambda brain: _brain_root(brain),
    agents_dir=lambda brain: _agents_dir(brain),
    workflows_dir=lambda brain: _workflows_dir(brain),
    default_group=NHOM_MAC_DINH,
    loop_feature=lambda: loop_feature,
    brains_dir=lambda: BRAINS_DIR,
    atomic_write_text=lambda path, text: _atomic_write_text(path, text),
    claude_engine=lambda *a, **k: claude_engine(*a, **k),
    empty_mcp_file=lambda: _empty_mcp_file(),
    system_prompt=lambda: SYSTEM_PROMPT,
    readonly_tools=READONLY_TOOLS,
    gather_capabilities=lambda *a, **k: _gather_capabilities(*a, **k),
))
from capabilities_index import OPS_INDEX_WATCH as _OPS_INDEX_WATCH  # noqa: E402,F401
from capabilities_index import _naota_index_path  # noqa: E402,F401
from capabilities_index import _ops_index_brains  # noqa: E402,F401
from capabilities_index import _ops_index_signature  # noqa: E402,F401
from capabilities_index import _render_naota_index  # noqa: E402,F401
from capabilities_index import lint, naota_index, rebuild_naota_index  # noqa: E402,F401
from capabilities_index import ops_index_sweep as _ops_index_sweep  # noqa: E402,F401


def _dong_lan_chay_gan_nhat(brain) -> str:
    """System prompt line about the brain's latest workflow run, "" when it never ran one, so
    "how did the last workflow go" gets the right tool at once."""
    try:
        import workflow_runs  # on first use: it binds STATE_DIR when imported

        runs = workflow_runs.get_store().gan_nhat(_brain_key(brain), limit=1)
    except Exception:
        return ""
    if not runs:
        return ""
    last = runs[0]
    try:
        # Docker runs on UTC: the owner's own time zone (localefmt) is applied on purpose, a
        # naive fromtimestamp would be off by the server's offset.
        from datetime import datetime

        began = datetime.fromtimestamp(float(last["started_at"]), tz=localefmt.now().tzinfo)
        when = began.strftime("%H:%M %d/%m")
    except Exception:
        when = "?"
    return (f"Lần chạy quy trình gần nhất: {last['name']} lúc {when} ({last['nhan']}). "
            "Chi tiết hay các lần khác: tool naota_workflow (op=runs, op=show).")


def _naota_capability_summary(brain: str, skills=None, with_last_run: bool = True) -> str:
    """The short capability summary of the system prompt, "" for an empty brain or on error.

    with_last_run=False is the stable-prompt variant, where `_turn_facts_header` carries the
    latest workflow run instead."""
    try:
        caps = _gather_capabilities(brain, skills)
    except Exception:
        return ""
    if not any(caps.values()):
        return ""
    run_line = _dong_lan_chay_gan_nhat(brain) if with_last_run else ""
    return main_prompt_rendering.render_capability_summary(caps, run_line)


def _skill_router_block(brain: str, root: str, skills=None) -> str:
    """The skill router of every engine's system prompt: each enabled skill by slug and group,
    and the two ways to load one (tool naota_use_skill, or SKILL.md by absolute path, since the
    Claude or Codex cwd may be /app). This is what makes skills work on any engine.

    Only names, in a fixed order (main_prompt_rendering.render_skill_router); descriptions reach
    the model through the turn's suggestions and skill search, so nothing is cut and no skill
    falls off for lack of room. `skills` is a tree already scanned by list_skills and filtered
    here; None scans again."""
    if skills is not None:
        enabled = [entry for entry in skills if entry.get("enabled")]
    else:
        enabled = skill_router.list_enabled_meta(root)
    if not enabled:
        return ""
    folder = skill_router.skills_base(root, canonical=True)
    return main_prompt_rendering.render_skill_router(enabled, skills_dir=folder,
                                                     char_budget=skill_router.SKILL_LIST_CHAR_BUDGET)


# ============================================================
# Image generation, plugins, the folder picker and GET /config: server/routes/media_plugins.py.
# The picker's time budgets stay here because a test shortens them on main.
# ============================================================
_BROWSE_DIR_BUDGET_S = 0.5  # one subfolder
_BROWSE_HERE_BUDGET_S = 1.0  # the folder on screen (here_md)
_BROWSE_TOTAL_BUDGET_S = 4.0  # every subfolder of one listing together

import routes.media_plugins as media_plugins_routes  # noqa: E402

media_plugins_routes.register(app, media_plugins_routes.MediaPluginsDeps(
    brain_root=lambda brain: _brain_root(brain),
    brains_dir=lambda: BRAINS_DIR,
    rebuild_index=lambda brain: rebuild_naota_index(brain),
    browse_sync=lambda *a, **k: _browse_sync(*a, **k),
    count_md=lambda *a, **k: _count_md(*a, **k),
    budgets=lambda: (_BROWSE_DIR_BUDGET_S, _BROWSE_HERE_BUDGET_S, _BROWSE_TOTAL_BUDGET_S),
))
from routes.media_plugins import BROWSE_HERE_CAP as _BROWSE_HERE_CAP  # noqa: E402,F401
from routes.media_plugins import BROWSE_MD_CAP as _BROWSE_MD_CAP  # noqa: E402,F401
from routes.media_plugins import _browse_sync, _count_md, _la_repo  # noqa: E402,F401
from routes.media_plugins import browse, browse_starts, config, path_exists  # noqa: E402,F401
from routes.media_plugins import image_generate, plugins_list, plugins_remove, plugins_toggle  # noqa: E402,F401

# Time of the last media clean-up, in a one-item list so the tick can move it without `global`;
# 0.0 makes the first tick after startup run it.
_MEDIA_GC_LAST = [0.0]


def _boot_step(label: str, action, show_type: bool = True) -> None:
    """One startup step. A failure is logged as "[label] ..." and startup carries on."""
    try:
        action()
    except Exception as err:
        print(f"[{label}] " + (f"{type(err).__name__}: {err}" if show_type else str(err)), file=sys.stderr)


async def _scheduler_step(label: str, step) -> None:
    """One part of a scheduler tick. A failure is logged and the tick moves to the next part."""
    try:
        await step()
    except Exception as err:
        print(f"[{label}] {type(err).__name__}: {err}", file=sys.stderr)


def _drop_legacy_zalo_listener() -> None:
    """The old Zalo listener is gone for good. It switched the Zalo MCP connector off to keep the
    socket to itself, so after an upgrade the connector is switched back on (if it was on before)
    and the listener settings are dropped; a connected account would hide the zalo_* tools else."""
    settings = cfgmod.read_settings()
    listener = settings.pop("zalo_listener", None)
    if not isinstance(listener, dict):
        return
    connector_id = str(listener.get("conn_id") or "")
    if connector_id and listener.get("conn_was_enabled"):
        mcp_store.update_connection(connector_id, {"enabled": True})
    cfgmod.write_settings(settings)
    mcp_hub.invalidate_cache()


def _engine_down_notice(text):
    # Without an AI engine nothing works: urgent.
    return _loop_notify(text, source="engine", level="urgent")


def _connections_down_notice(text):
    # Connections broken after a restart matter, but they are not urgent.
    return _loop_notify(text, source="connections", level="important")


def _chat_route_now():
    return _chat_provider(cfgmod.read_settings().get("model") or {})[0]


def _start_connect_health() -> None:
    """Health lights of the brain and the connections; each outage reaches the bell and Telegram
    once. The light follows the card a chat turn really runs on, and every round asks Claude Code
    whether it is signed in, so a MAIN that is not steps aside, and comes back, by itself."""
    connect_health.on_engine_down = _engine_down_notice
    connect_health.on_connections_down = _connections_down_notice
    connect_health.on_claude_token_soon = _claude_token_soon
    connect_health.on_probe = _claude_probe_checks
    connect_health.chat_route = _chat_route_now
    connect_health.on_round = lambda: _routing_main_fix(ask_claude=True)
    connect_health.start()


def _bootstrap_admin_from_env() -> None:
    """Accounts from environment variables on a public deploy: admin password, 2FA reset."""
    admin_user = os.getenv("NAOTA_ADMIN_USER", "admin")
    done = cfgmod.provision_admin_from_env()
    if done == "created":
        print("[auth] Đã tạo tài khoản admin từ NAOTA_ADMIN_PASSWORD (env).", file=sys.stderr)
        security_log.record("env_account_created", user=admin_user, source="env")
    elif done == "reset":
        print("[auth] NAOTA_ADMIN_PASSWORD/NAOTA_ADMIN_USER đổi so với lần trước: đã đặt lại "
              "tài khoản admin theo env (giữ 2FA, huỷ các phiên cũ).", file=sys.stderr)
        security_log.record("env_account_reset", user=admin_user, source="env",
                            detail="2FA kept, all sessions ended")
    if cfgmod.reset_2fa_from_env() == "reset":
        print("[auth] NAOTA_RESET_2FA: đã TẮT xác thực 2 lớp và huỷ mọi phiên. Đăng nhập lại, bật 2FA mới, "
              "rồi xoá biến NAOTA_RESET_2FA.", file=sys.stderr)
        security_log.record("env_2fa_reset", source="env", detail="2FA turned off, all sessions ended")
    if str(os.getenv("NAOTA_ADMIN_PASSWORD", "") or "").strip():
        print("[auth] Nhắc: NAOTA_ADMIN_PASSWORD vẫn nằm trong biến môi trường dạng chữ thường. Tài khoản đã "
              "được đặt, có thể xoá biến này rồi khởi động lại (tài khoản không bị ảnh hưởng).", file=sys.stderr)
    # The setup code is gone: a leftover .setup_token would be an unused key in the state folder.
    cfgmod.clear_setup_token()


async def _security_alert_watch() -> None:
    """Every 10 s, check the account block again (an outside edit is caught with no dashboard
    open) and pass alert-level security events (security_log.EVENTS) to the bell, web push and
    Telegram."""
    while True:
        try:
            await asyncio.sleep(10)
            await asyncio.to_thread(cfgmod.auth_guard_check)
            for event in security_log.drain_alerts():
                await _loop_notify(_security_alert_text(event), source="security", level="urgent")
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001
            print(f"[security alert] {type(err).__name__}: {err}", file=sys.stderr)


async def _tick_loops() -> None:
    # One due loop per tick at most (the most overdue), one at a time under the global lock.
    if schedules_run_here():
        await loop_feature.tick()


async def _tick_reminders() -> None:
    if schedules_run_here():
        await reminders_feature.tick()
    await my_tasks_feature.tick()  # habit reminders of the Mine tab
    asyncio.create_task(_KEEPWARM.tick())  # prompt-cache keep-warm, off until switched on


async def _tick_budget() -> None:
    """Token budget and weekly report every 10 minutes, not every tick: each check is a
    month-wide sqlite query, and every 30 s the money meter would be the server's heaviest job."""
    if time.time() - _NGAN_SACH_LAST[0] < 600:
        return
    _NGAN_SACH_LAST[0] = time.time()
    # Naota Core's improvement rules read their counters once, in a worker thread; each moves its
    # knob at most once a day.
    _MAIN_LOOP[0] = asyncio.get_running_loop()
    await asyncio.to_thread(_improve_tick)
    await _kiem_ngan_sach(nhac=True)
    await _bao_cao_tuan_neu_toi_gio()


async def _tick_backup() -> None:
    """Two-way GitHub sync of the whole brains folder, once its interval has passed."""
    plan = cfgmod.read_settings().get("backup", {}) or {}
    if plan.get("enabled") and backup_github.ready(plan) and git_brain.has_git():
        due_after = max(1, int(plan.get("interval_hours", 6))) * 3600
        if time.time() - float(plan.get("last_backup", 0)) >= due_after:
            await asyncio.to_thread(_do_backup)


async def _tick_ops_index() -> None:
    # Only brains whose agents, skills, workflows, loops or plugins changed on disk (a stat-only
    # signature, see ops_index_watch), a few per tick.
    await asyncio.to_thread(_ops_index_sweep)


def _whole_mb(size: int) -> int:
    return size // (1024 * 1024)


async def _sweep_media(settings: dict) -> None:
    """Expired files of attachments/ and inbox/ in every brain, then the shared staging folder."""
    media = settings.get("media", {}) or {}
    if not media.get("enabled", True):
        return
    days, cap_mb = int(media.get("max_age_days", 30)), int(media.get("max_mb", 300))
    # With image sync on, attachments are something to KEEP (a delete would spread to every
    # machine), so only inbox/ is cleared; inbox never syncs.
    images_too = not (settings.get("backup", {}) or {}).get("sync_images")
    for brain_dir in loop_feature.scheduler_brains():
        # Documents of a project or a conversation are meant to last and never age out (their
        # rows would point at nothing); relative paths are tried from both the browse ceiling and
        # the brain root. The Browser page's downloads (attachments/browser/) are the owner's to
        # delete there: never swept, never counted against the cap.
        keep = _kept_files(brain_dir) | set(browser_downloads.kept_dirs(brain_dir))
        gone = await asyncio.to_thread(media_gc.sweep, brain_dir, days, cap_mb, None, images_too, keep)
        if gone.get("files"):
            print(f"[media gc] {brain_dir}: dọn {gone['files']} tệp, {_whole_mb(gone['bytes'])}MB")
    # Staging is one folder in STATE_DIR shared by every brain: swept once.
    gone = await asyncio.to_thread(media_gc.sweep_staging, str(STAGING), int(media.get("staging_days", 3)))
    if gone.get("files"):
        print(f"[media gc] staging: dọn {gone['files']} tệp, {_whole_mb(gone['bytes'])}MB")


async def _tick_media_gc() -> None:
    """Every 6 hours, clear expired media: attachments/ and inbox/ are a cache, not knowledge.

    It walks the disk, so the work runs in a worker thread (on the event loop it once kept the
    container unhealthy until Traefik dropped the route). The time mark moves before the work,
    so a failure waits for the next window instead of retrying in a hot loop."""
    if time.time() - _MEDIA_GC_LAST[0] < 6 * 3600:
        return
    _MEDIA_GC_LAST[0] = time.time()
    settings = cfgmod.read_settings()
    await _sweep_media(settings)
    # The Browser page's "Auto clean files older than 30 days" switch, off by default.
    days = int(((settings.get("browser") or {}).get("auto_clean_days")) or 0)
    if days > 0:
        for brain_dir in loop_feature.scheduler_brains():
            result = await asyncio.to_thread(browser_downloads.cleanup, brain_dir, days,
                                             _kept_files(brain_dir), False)
            if result.get("deleted"):
                print(f"[browser downloads] {brain_dir}: auto clean removed {result['deleted']} files")


async def _tick_purge_trash() -> None:
    # Trash of deleted connections rides with the media window instead of a loop of its own: each
    # extra background loop is one more thing to drift while debugging.
    folders = await asyncio.to_thread(purge.gc_trash)
    if folders:
        print(f"[purge gc] dọn {folders} thư mục quá {purge.TRASH_DAYS} ngày")


def _spawn_background_ticks() -> None:
    """Ticks with their own busy flag, started as separate tasks so they never hold the loop."""
    # Resonance (M3) reads due schedules in code and runs model steps in the background, returning
    # at once when no brain has it on. The layer-3 pulse (T3) projects the feedback outbox (T2)
    # and claims due schedules by CAS. Learning from chat judges in a worker thread, with its
    # daily caps in auto_learning.
    for busy, start in ((_RESONANCE_TICK_BUSY, _resonance_tick), (_PULSE_TICK_BUSY, _pulse_tick),
                        (_AUTO_LEARNING_BUSY, _auto_learning_tick)):
        if not busy[0]:
            asyncio.create_task(start())
    # The automatic background model for MAIN's provider, redone when its model list changes
    # (mostly a settings read per tick), and the same picks for new assistants chosen by hand.
    if not _AUTO_BG_BUSY[0] and os.environ.get("NAOTA_AUTO_BACKGROUND_PAUSED") != "1":
        asyncio.create_task(_auto_background_tick())
        asyncio.create_task(_agent_picks_tick())


async def _scheduler_loop() -> None:
    """The 30-second heartbeat. It never starts a learning batch (only an owner chat turn does,
    through learn.enqueue), so no model runs while nobody chats; the Kanban part only wakes its
    own dispatcher and never waits for a model."""
    while True:
        try:
            await asyncio.sleep(30)
            # Read anew on every round, so a step replaced while the server runs is the one used.
            for label, step in (("loop tick", _tick_loops), ("learn tick", learn_feature.curator_tick),
                                ("kanban tick", tasks_feature.tick), ("reminders tick", _tick_reminders),
                                ("reply_policy review tick", chatbot_reply_policy_review.tick)):
                await _scheduler_step(label, step)
            _spawn_background_ticks()
            for label, step in (("ngan sach tick", _tick_budget), ("backup tick", _tick_backup),
                                ("naota index tick", _tick_ops_index), ("media gc", _tick_media_gc),
                                ("purge gc", _tick_purge_trash),
                                ("compliance tick", compliance_routes.tick)):  # routes/compliance.py
                await _scheduler_step(label, step)
        except Exception as err:
            print(f"[scheduler] {type(err).__name__}: {err}", file=sys.stderr)


def _disable_incompatible_packs() -> None:
    # A pack may declare `compat.app`, and `git pull` / `git reset --hard` never rerun the
    # installer, so without this scan at startup the range would count only at first install.
    import pack_install

    for pack in pack_install.quet_tuong_thich():
        print(f"[packs] đã tắt gói '{pack['id']}': {pack['reason']}")


def _start_owner_channel(channel) -> None:
    channel.wire(answer=_tg_answer, command=_tg_command, stt=_stt_nghe,
                 brain_root_for=lambda key: _brain_root(_tg_brain(key)),
                 read_settings=cfgmod.read_settings, update_settings=cfgmod.update_settings)
    channel.restart()  # the Slack / WhatsApp control channel, when it is set up


def _fill_account_brains() -> None:
    """Migration: channel accounts older than the `brain` field take it from the bot that serves
    them, or stay empty (shown in every brain) rather than get a guess. It runs here because only
    main sees both stores (channel_accounts cannot import chatbot_store: cycle)."""

    def brain_of(account_id):
        bots = chatbot_store.bots_using_account(account_id)
        return (bots[0].get("brain") or "") if bots else ""

    filled = channel_accounts.dien_brain_con_thieu(brain_of)
    if filled:
        print(f"[channel_accounts] điền brain cho {filled} tài khoản cũ")


def _trim_old_group_chats() -> None:
    """A one-time migration (marked in the store): group chats keep their latest 100 messages in
    the inbox, backed up to a file first. On a thread, since the VACUUM after it can take seconds
    on a big store."""
    for label, outcome, flag in (("cắt nhóm cũ", conversations.cat_nhom_cu, ("da_xoa", "loi")),
                                 # Ciphertext of end-to-end encrypted Zalo chats becomes a sentence.
                                 ("zalo e2ee", conversations.relabel_e2ee, ("messages",))):
        report = outcome()
        if any(report.get(key) for key in flag):
            print(f"[conversations] {label}: " + json.dumps(report, ensure_ascii=False))


def _start_group_trim() -> None:
    import threading  # main.py does not import it at the top

    threading.Thread(target=_trim_old_group_chats, daemon=True, name="cat-nhom-cu").start()


def _chatbot_bell(text, channel=""):
    # A bot turn failed and the customer got nothing, so the owner hears it, urgently: a customer
    # is waiting for a person or got no answer. `channel` is "chatbot-chat:<id>", so the bell
    # opens that customer chat.
    return _bo_vao_hom_thu("", text, kind="system", source="chatbot", label=localefmt.chu("Chatbot", "Chatbot"),
                           channel=channel, level="urgent")


def _draft_order_bell(text, cid):
    return _bo_vao_hom_thu("", text, kind="system", source="chatbot",
                           label=localefmt.chu("Đơn nháp", "Draft order"), dedup=f"order-draft-{cid}")


def _morning_report_notice(text, day):
    return _notify_owner("", text, kind="system", source="reminder",
                         label=localefmt.chu("Báo cáo sáng", "Morning report"))


def _start_chatbots() -> None:
    """Wire and start the dedicated chatbots and their helpers. The wiring is done from here, not
    by each module importing main: an import cycle passes byte-compiling and only breaks at
    startup (see the "Import thật main" CI step)."""
    chatbot_runtime.wire(
        answer=_tg_answer,
        brain_root=_brain_root,
        read_agent=lambda b, slug: _read_md(_agents_dir(b) / f"{slug}.md"),
        read_agent_memory=_agent_memory,
        session_probe=_manual_session_probe,
        session_undo=_manual_session_undo,
        transcribe=_stt_nghe,  # speech in a customer's video, with the Groq key of voice messages
        # A photo staff send from the Zalo OA app or the Page inbox is read by a brain that can
        # see, so the bot can talk about the quote in it.
        describe=lambda paths, caption, chat_id="": _bot_xem_ho(paths, caption, "", "", chat_id),
        admin_tokens=_admin_bot_tokens,  # never poll the token of a running admin bot
        agent_add_doc=_agent_add_doc,  # replies the owner confirmed join the Agent's Documents
        notify=_chatbot_bell,
    )
    chatbot_reply_policy.wire(ask=_reply_policy_ask)
    chatbot_reply_policy_review.wire(ask=_reply_policy_review_ask, notify=_reply_policy_notify,
                                     write_feedback=_reply_policy_write_feedback, get_bot=chatbot_store.get_bot)
    # Once a private chat goes quiet, the background model notes what the bot should remember about
    # that customer (the Info panel note), which the bot reads on later turns.
    customer_profile.wire(ask=_customer_profile_ask, get_bot=chatbot_store.get_bot,
                          is_notice=chatbot_runtime.engine_notice)
    customer_profile.start()
    # Bots with "auto draft order" ticked fill a draft once a customer settles in a private chat
    # (order_draft.py part C) and leave one note in the bell.
    import order_draft

    order_draft.auto_wire(ask=_order_draft_ask, list_bots=chatbot_store.list_bots, notify=_draft_order_bell)
    order_draft.auto_start()
    # The one-tap morning report (morning_report.py): yesterday's inbox numbers at the owner's
    # hour, to the bell and Telegram, off until ticked on the Stats tab. "With POS sales" reads
    # yesterday's sales through the main brain's order tool at the hub's read-only level (writing
    # tools are not even listed); "also send to Zalo" copies it through the owner's Zalo bot when
    # its allow list names exactly one person.
    import morning_report

    morning_report.wire(
        notify=_morning_report_notice,
        pos_specs=lambda: _webhook_list_tools("", "suggest"),
        pos_call=lambda name, args: _webhook_call_tool("", "suggest", name, args),
        zalo_target=_owner_zalo_target,
        zalo_send=_zalo_send_to,
    )
    morning_report.start()
    # A brain that can see looks once at a customer's profile picture; the inbox's "View profile"
    # finds the picture of a chat whose channel did not give one.
    customer_avatar.wire(look=_customer_avatar_look, profile=_customer_avatar_profile,
                         can_look=lambda: bool(_mat_muon_ung_vien("", "")))
    started = chatbot_runtime.sync_all()
    if started.get("errors"):
        print(f"[chatbot] bật lỗi: {started['errors']}", file=sys.stderr)


def _start_personal_zalo() -> None:
    """The Personal Zalo reader of the conversation inbox. Cheap while no account is on (it reads
    settings each round), so turning one on in Conversations works at once. Group join requests
    and a bot's failed private reply to a commenter reach the owner the background-work way:
    inbox plus Telegram."""
    zalo_personal_channel.NOTIFY_OWNER = _notify_owner
    messenger_bot.NOTIFY_OWNER = _notify_owner
    zalo_personal_channel.start()


def _record_running_version() -> None:
    _record_boot_version(_read_version())  # keeps last_good/previous for rolling back


@app.on_event("startup")
async def _start_scheduler():
    """Server startup: brains and migrations, account bootstrap for a public deploy (an admin
    from env, so knowing the URL is not enough to claim the account), background loops,
    channels and bots."""
    _migrate_legacy_brain()  # old brain data moves to <BRAINS_DIR>/Brain Default, nothing lost
    _ensure_default_brain()  # the default brain gets the standard layout (writable on a /brains mount)
    _sync_system_all_brains()  # system capabilities to every brain, following the app version
    _boot_step("zalo mcp migrate", _drop_legacy_zalo_listener, show_type=False)
    try:
        _record_running_version()
    except Exception:
        pass
    cfgmod.apply_tool_env()  # secrets from Settings (the ElevenLabs key...) go to env for outside tools
    _boot_step("loops migrate", loop_feature.ensure_migrated, show_type=False)  # old loop_config.json, once
    # The Kanban dispatcher has a loop of its own, so a long worker never holds cron or reminders.
    _boot_step("kanban start", tasks_feature.start, show_type=False)
    _boot_step("web watch start", watch_feature.start, show_type=False)  # page watches, no model calls
    _boot_step("connect health start", _start_connect_health, show_type=False)
    # An account block edited while Naota was stopped is caught here, before the env reset below
    # stamps the file again.
    _boot_step("auth guard", lambda: cfgmod.auth_guard_check(grace=0), show_type=False)
    _boot_step("auth bootstrap", _bootstrap_admin_from_env, show_type=False)
    asyncio.create_task(_security_alert_watch())
    asyncio.create_task(_scheduler_loop())
    _boot_step("packs compat", _disable_incompatible_packs)
    _boot_step("telegram start", restart_telegram, show_type=False)  # when set up
    _boot_step("zalo start", restart_zalo_bot, show_type=False)  # when set up
    for channel in owner_channels.ALL:
        _boot_step(f"{channel.key} start", lambda: _start_owner_channel(channel))
    _boot_step("channel_accounts brain", _fill_account_brains)
    _boot_step("conversations cắt nhóm", _start_group_trim)
    # zalo_get_history hears voice messages with the same ears (zalo_voice_history).
    import zalo_voice_history

    zalo_voice_history.HEAR = _stt_nghe
    _boot_step("chatbot start", _start_chatbots)
    _boot_step("zalo-personal start", _start_personal_zalo)


# ============================================================
# App version and in-app updates: server/routes/app_update.py. The git half of an update stays
# below as _update_git_checkout.
# ============================================================
import routes.app_update as app_update_routes  # noqa: E402

app_update_routes.register(app, app_update_routes.AppUpdateDeps(
    project_root=PROJECT_ROOT,
    read_state=lambda: _read_update_state(),
    write_state=lambda record: _write_update_state(record),
    is_newer=lambda a, b: _ver_newer(a, b),
    version_key=lambda version: _ver_tuple(version),
    remote_releases=lambda **k: _cl_remote_releases(**k),
    remote_log=lambda: _CL_REMOTE,
    read_version=lambda: _read_version(),
    deploy_mode=lambda: _deploy_mode(),
    watchtower_problem=lambda: _watchtower_ly_do(),
    watchtower_reachable=lambda: _watchtower_reachable(),
    watchtower_post=lambda token: _watchtower_post(token),
    watchtower_update=lambda token, started_at: _watchtower_update(token, started_at),
    latest_remote_version=lambda *a, **k: _latest_remote_version(*a, **k),
    docker_image_published=lambda version: _docker_image_published(version),
    update_core=lambda: _update_core(),
    update_git_checkout=lambda mode, current, newest: _update_git_checkout(mode, current, newest),
))
from routes.app_update import GITHUB_REPO  # noqa: E402,F401
from routes.app_update import UPDATE_ACTIVE as _UPDATE_ACTIVE  # noqa: E402,F401
from routes.app_update import UPDATE_TASKS as _UPDATE_TASKS  # noqa: E402,F401
from routes.app_update import _git_head, _now_iso, _release_update_claim  # noqa: E402,F401
from routes.app_update import _update_core, _update_recent  # noqa: E402,F401
from routes.app_update import deploy_mode as _deploy_mode  # noqa: E402,F401
from routes.app_update import do_update, update_status, version_info  # noqa: E402,F401
from routes.app_update import docker_image_published as _docker_image_published  # noqa: E402,F401
from routes.app_update import host_platform as _host_platform  # noqa: E402,F401
from routes.app_update import is_git_checkout as _is_git_checkout  # noqa: E402,F401
from routes.app_update import latest_remote_version as _latest_remote_version  # noqa: E402,F401
from routes.app_update import read_version as _read_version  # noqa: E402,F401
from routes.app_update import self_upgrade_start as _self_upgrade_start  # noqa: E402,F401
from routes.app_update import self_upgrade_versions as _self_upgrade_versions  # noqa: E402,F401
from routes.app_update import watchtower_no_update_reason as _watchtower_no_update_reason  # noqa: E402,F401
from routes.app_update import watchtower_post as _watchtower_post  # noqa: E402,F401
from routes.app_update import watchtower_problem as _watchtower_ly_do  # noqa: E402,F401
from routes.app_update import watchtower_reachable as _watchtower_reachable  # noqa: E402,F401
from routes.app_update import watchtower_update as _watchtower_update  # noqa: E402,F401


def _update_git_checkout(mode, current, newest):
    """The git half of an update (windows/native): start a DETACHED updater.py that stops this
    server, pulls, installs, starts the new code, checks its health and rolls back on failure.
    It stays in main.py because test_windows_no_console names it as the one place allowed to
    open a window (the updater must outlive the process that starts it)."""
    import subprocess

    root = str(PROJECT_ROOT)
    if not _is_git_checkout(root):
        _release_update_claim()
        why = localefmt.chu(
            "Thư mục cài đặt không phải git checkout → không tự cập nhật được. Cài lại bằng 'git clone' hoặc cập nhật thủ công.",
            "The install folder is not a git checkout, so it cannot update itself. Reinstall with "
            "'git clone' or update manually.",
        )
        return JSONResponse({"ok": False, "error": why, "manual": "./update.sh"}, status_code=400)
    sha = _git_head(root)
    _write_update_state({"phase": "preparing", "started_at": _now_iso(), "finished_at": None,
                         "old_version": current, "old_sha": sha, "target_version": newest,
                         "result": None, "error": None, "stashed": False})
    updater = [sys.executable, str(PROJECT_ROOT / "server" / "updater.py"),
               "--old-sha", sha,
               "--old-version", current,
               "--target", newest or "",
               "--port", str(os.getenv("NAOTA_PORT", "7777")),
               "--server-pid", str(os.getpid())]
    try:
        if mode == "windows":
            detached, own_group = 0x00000008, 0x00000200
            subprocess.Popen(updater, cwd=root, creationflags=detached | own_group)
        else:
            subprocess.Popen(updater, cwd=root, start_new_session=True)
    except Exception as err:
        _write_update_state({"phase": "error", "result": "error", "error": str(err), "finished_at": _now_iso()})
        return JSONResponse({"ok": False, "error": str(err), "manual": "./update.sh"}, status_code=500)
    return {"ok": True, "mode": mode,
            "message": localefmt.chu("Đang cập nhật + khởi động lại (theo dõi ở thanh tiến trình).",
                                     "Updating and restarting (follow the progress bar).")}


self_upgrade.wire(
    start=_self_upgrade_start,
    versions=_self_upgrade_versions,
    turn_busy=luot_dang_chay.has_turn,
)


# ============================================================
# Start with Windows (autostart): an HKCU Run entry that runs start-naota.vbs through wscript
# (which stops an older copy and runs Naota hidden). Per user, no admin rights needed. The
# registry is the only source of truth; nothing is mirrored into settings.json.
# ============================================================
import routes.autostart as autostart_routes  # noqa: E402

autostart_routes.register(app, autostart_routes.AutostartDeps(project_root=PROJECT_ROOT))
# Old names of the autostart helpers, read by tests as main.<name>.
_autostart_command = autostart_routes.launch_command
_autostart_legacy_command = autostart_routes.legacy_command
_autostart_bi_chan = autostart_routes.switched_off_in_windows
_autostart_thieu_gi = autostart_routes.missing_parts
_autostart_ly_do = autostart_routes.failure_reason


# ---- Changelog --------------------------------------------------------------
# The update log, News, the bell, push and the branding files live in routes/changelog.py. Tests
# replace some of its functions as main.<name>, so they are imported back under their old names
# below and the module reaches each one through a ChangelogDeps lambda over that name.
import routes.changelog as changelog_routes  # noqa: E402

changelog_routes.register(app, changelog_routes.ChangelogDeps(
    project_root=PROJECT_ROOT,
    dashboard_path=DASHBOARD_PATH,
    github_repo=GITHUB_REPO,
    web_chat_prefix=WEB_CHAT_PREFIX,
    push_tasks=_PUSH_TASKS,
    installed_version=lambda: _read_version(),
    version_key=lambda version: _ver_tuple(version),
    is_newer=lambda a, b: _ver_newer(a, b),
    local_releases=lambda: _cl_local_releases(),
    remote_translation=lambda code, refresh=False: _cl_dich_remote(code, refresh),
    changelog_index=lambda **query: changelog_index(**query),
    news_feed=lambda: _notifications_data(),
    community_notices=lambda: _load_community_announcements(),
    brain_root=lambda brain: _brain_root(brain),
    brain_key=lambda brain: _brain_key(brain),
    brain_ui_value=lambda brain: _brain_ui_value(brain),
    same_brain=lambda a, b: _cung_brain(a, b),
    get_store=lambda: get_store(),
    send_to_channel=lambda owner_chat, text: _gui_qua_kenh(owner_chat, text),
    session_hash=lambda token: _phien_bam(token),
    live_session_hashes=lambda: _phien_con_hieu_luc(),
    custom_logo=lambda: _current_logo_file(),
    default_logo=lambda: _DEFAULT_LOGO,
))
# Names that tests and the rest of main.py use under their old spelling.
changelog_full = changelog_routes.changelog_full
notifications_info = changelog_routes.notifications_info
brand_theme_css = changelog_routes.brand_theme_css
pet_icon = changelog_routes.pet_icon
favicon_ico = changelog_routes.favicon_ico
avatar_upload_post = changelog_routes.avatar_upload_post
avatar_full_get = changelog_routes.avatar_full_get
avatar_get = changelog_routes.avatar_get
from routes.changelog import notifications_read_get  # noqa: E402,F401
from routes.changelog import inbox_list  # noqa: E402,F401
_parse_changelog = changelog_routes.parse_changelog
_parse_announcements = changelog_routes.parse_announcements
_file_signature = changelog_routes.file_signature
_release_notice = changelog_routes.release_notice
_cl_remote_releases = changelog_routes.remote_releases
_cl_theo_ngon_ngu = changelog_routes.localize_releases
_cite_text = changelog_routes.cite_text
_core_say = changelog_routes.core_say
_inject_brand_theme = changelog_routes.inject_brand_theme
_logo_stamp = changelog_routes.logo_stamp
_pet_icon_file = changelog_routes.pet_icon_file
_CL_LOCAL = changelog_routes.LOCAL_LOG
_CL_REMOTE = changelog_routes.REMOTE_LOG
_CL_MERGED = changelog_routes.MERGED_LOG
_CL_REMOTE_TTL = changelog_routes.REMOTE_TTL
_CL_DICH_REMOTE = changelog_routes.TRANSLATED_REMOTE
_NOTIFICATION_CACHE = changelog_routes.NEWS_CACHE
_BRAND_THEME_MAX_BYTES = changelog_routes.BRAND_THEME_MAX_BYTES
# Tests swap these as main.<name>; the module calls them through the lambdas above.
from routes.changelog import community_announcements as _load_community_announcements  # noqa: E402,F401
from routes.changelog import local_releases as _cl_local_releases  # noqa: E402,F401
from routes.changelog import translated_remote as _cl_dich_remote  # noqa: E402,F401
from routes.changelog import changelog_page as changelog_index  # noqa: E402,F401
from routes.changelog import news_feed as _notifications_data  # noqa: E402,F401
from routes.changelog import custom_logo_file as _current_logo_file  # noqa: E402,F401


# Login hashes for push subscriptions; the rest of main.py uses them too.
_PUSH_SESSION_HASH_LEN = 24


def _phien_bam(token: str) -> str:
    """Short SHA-256 prefix of a login token. A push subscription stores this, never the token."""
    if not token:
        return ""
    import hashlib

    digest = hashlib.sha256(str(token).encode()).hexdigest()
    return digest[:_PUSH_SESSION_HASH_LEN]


def _phien_con_hieu_luc():
    """Hash prefixes of the logins still valid, or None when no login is required (local use)."""
    try:
        if not cfgmod.gate_active():
            return None
        # config.live_session_keys holds the full SHA-256 of each token; _phien_bam is its prefix.
        return {key[:_PUSH_SESSION_HASH_LEN] for key in cfgmod.live_session_keys()}
    except Exception:
        return None


# Branding: logo and avatars changed from the UI live in STATE_DIR/branding so they survive updates
# (the code tree is read-only in Docker, so dashboard/logo.png is never overwritten).
_DEFAULT_LOGO = DASHBOARD_PATH / "logo.png"


# Custom domain + HTTPS (Caddy on-demand TLS) live in routes/domain.py. Where register() is called
# decides the route order; see routes/__init__.py.
import routes.domain as domain_routes  # noqa: E402

domain_routes.register(app, domain_routes.DomainDeps(deploy_mode=lambda: _deploy_mode()))


# Edge TTS often drops a single request. Before any audio arrives the same voice is tried again after
# these pauses; a request that took _TTS_EDGE_RETRY_FAST_S or longer to fail is not retried, so a dead
# Edge does not multiply the wait.
_TTS_EDGE_RETRY_DELAYS = (0.3, 0.8)
_TTS_EDGE_RETRY_FAST_S = 5.0


# ---- Voice: TTS, STT, chat suggest and the Live call --------------------------------------------
# The routes live in routes/voice.py. Helpers it needs from main.py come through VoiceDeps lambdas,
# so a test that swaps main.<name> (_tg_answer, get_store, _brain_root, the TTS retry pauses...)
# still reaches the code there.
import routes.voice as voice_routes  # noqa: E402

voice_routes.register(app, voice_routes.VoiceDeps(
    get_store=lambda: get_store(),
    brain_root=lambda brain: _brain_root(brain),
    brain_key=lambda brain: _brain_key(brain),
    brain_memory_dir=lambda brain: _brain_memory_dir(brain),
    fit_memory_index=lambda *args, **kwargs: _fit_memory_index(*args, **kwargs),
    agents_dir=lambda brain: _agents_dir(brain),
    agent_md_path=lambda root, slug: _agent_md_path(root, slug),
    agent_memory=lambda brain, slug: _agent_memory(brain, slug),
    read_md=lambda path: _read_md(path),
    effective_main=lambda cfg: _effective_main(cfg),
    ear_brain_provider=lambda *args, **kwargs: _ear_brain_provider(*args, **kwargs),
    note_pin_limit=lambda *args, **kwargs: _note_pin_limit(*args, **kwargs),
    tg_answer=lambda *args, **kwargs: _tg_answer(*args, **kwargs),
    tg_session=lambda key: _tg_session(key),
    tg_sessions=lambda: _TG_SESS,
    agent_session_key=lambda chat_id, agent: _agent_sess_key(chat_id, agent),
    notify_owner=lambda *args, **kwargs: _notify_owner(*args, **kwargs),
    keep_voice_job=lambda conv_sid, task: _nho_viec_nen_giong(conv_sid, task),
    edge_retry_delays=lambda: _TTS_EDGE_RETRY_DELAYS,
    edge_retry_fast_s=lambda: _TTS_EDGE_RETRY_FAST_S,
    voice_bg_timeout=VOICE_BG_TIMEOUT,
    web_chat_prefix=WEB_CHAT_PREFIX,
))
# Old names, still used by the rest of main.py and by tests as main.<name>.
from routes.voice import _tts_edge  # noqa: E402,F401
from routes.voice import tts_voices  # noqa: E402,F401
from routes.voice import voice_options  # noqa: E402,F401
from routes.voice import voice_live_ws  # noqa: E402,F401
from routes.voice import _voice_brain_models  # noqa: E402,F401
from routes.voice import call_reply_language as _ngon_ngu_cuoc_goi  # noqa: E402,F401
from routes.voice import _voice_agent  # noqa: E402,F401
from routes.voice import _voice_persona  # noqa: E402,F401
from routes.voice import _voice_partner_settings  # noqa: E402,F401
from routes.voice import _voice_brain_conf  # noqa: E402,F401
from routes.voice import _voice_ask_naota  # noqa: E402,F401
from routes.voice import _VOICE_SHARED_RUNS  # noqa: E402,F401
# Imported at the top of main.py and now used only by routes/voice.py and routes/changelog.py.
# Named once here so the split keeps the pyflakes count flat; the merge step drops these imports
# together with this line.
_MOVED_OUT_IMPORTS = (codex_realtime, node_security, phien_am, voice_call, voice_live, voice_persona)


def _khoi_quy_trinh_mo(brain, slug):
    """(workflow name, "[QUY TRÌNH ĐANG MỞ...]" block) for an ANSWER turn in a workflow chat.

    The name and steps come from the workflow file. If it cannot be read (missing file, broken
    frontmatter) the block still names the slug and path: the brain can open the file itself, but
    without the block it would not know which workflow the person means. The name is returned too,
    so the "answering, not running" line reads the file only once."""
    path = _workflows_dir(brain) / f"{slug}.md"
    title, steps = slug, []
    try:
        meta = _read_md(path)[0] or {}
        title = str(meta.get("name") or slug)
        steps = list(meta.get("steps") or [])
    except Exception as exc:
        print(f"[open workflow block] {type(exc).__name__}: {exc}", file=sys.stderr)
    return title, workflow_chat.khoi_quy_trinh_dang_mo(title, slug, str(path), len(steps), steps)


def _workflow_reply_text(outcome: dict, runs_store, conv_sid, seconds: int) -> str:
    """The chat message that closes a workflow run: finished, waiting for approval, or failed."""
    state = outcome["trang_thai"]
    if state == "done":
        run_number = runs_store.dem_theo_phien(conv_sid) or 1
        return workflow_chat.tin_xong(run_number, outcome["so_buoc"], seconds, outcome["ket_qua"])
    if state == "waiting":
        pause = outcome["wait"] or {}
        return workflow_chat.tin_cho_duyet(str(pause.get("node") or ""), str(pause.get("prompt") or ""))
    failure = outcome["loi"] or {}
    return workflow_chat.tin_loi(failure.get("i"), failure.get("agent", ""), failure.get("content", ""))


async def _luot_quy_trinh(store, conv_sid, user_message, brain, slug, emit, resume=None) -> str:
    """One turn of a workflow:<slug> chat: run the workflow, stream its frames, store the reply.

    Returns the stored text. Registers no job and sends no turn_done (the websocket closure does),
    so tests can call it with a fake runner. `resume` = {"task_id", "node", "code"} when the person
    approved a waiting step. The runners are looked up in globals() at call time so tests can swap them."""
    import workflow_runs

    runs_store = workflow_runs.get_store()
    started = time.time()
    if not resume:
        latest = runs_store.gan_nhat(_brain_key(brain), slug=slug, session_id=conv_sid, status="done", limit=1)
        previous_output = (runs_store.lay(latest[0]["id"]) or {}).get("output", "") if latest else ""
        # The session block is appended last and kept out of the stored `input`: the history column
        # shows the first 60 characters of it, which should be the person's request.
        workflow_input = workflow_chat.ghep_dau_vao(user_message, previous_output)
        runner = globals()["execute_workflow"]
        events = runner(
            brain,
            slug,
            workflow_input + _session_block(conv_sid),
            session_id=conv_sid,
            source="web",
            input_luu=workflow_input,
        )
    else:
        runner = globals()["execute_workflow_resume"]
        events = runner(
            brain, slug, resume["task_id"], resume["node"], resume["code"], session_id=conv_sid, source="web"
        )
    outcome = await workflow_chat.chay(events, emit)
    reply = _workflow_reply_text(outcome, runs_store, conv_sid, int(time.time() - started))
    await emit({"type": "stream", "content": reply})
    await _persist_turn(store, conv_sid, brain, user_message, reply, turn_started=started)
    return reply


# Storing one finished chat turn: the single path shared by every channel (dashboard, Telegram...).
async def _after_turn_side_jobs(store, conv_sid, brain, user_message, clean, answer_id, turn_started):
    """The follow-ups of a stored turn that must never break storing it."""
    # A memory written by the model this turn without a source gets one: this chat, today (spec 12.3).
    try:
        source = f"chat {time.strftime('%Y-%m-%d')} ({str(conv_sid)[:8]})"
        since = turn_started or time.time() - 1800
        memory_control.stamp_new_facts(_brain_memory_dir(brain), since=since, source=source)
    except Exception as exc:  # noqa: BLE001
        print(f"[memory stamp] {type(exc).__name__}: {exc}", file=sys.stderr)
    # Self-learning queue. `enqueue` only reads config and bumps a counter under a lock (a batch runs in
    # its own task), so it is awaited directly; a detached task would swallow its errors.
    try:
        await learn_feature.enqueue(brain, conv_sid, user_message, clean)
    except Exception as exc:
        print(f"[learn enqueue hook] {exc}", file=sys.stderr)
    # GitHub in chat (gate, push/PR/CI) runs in the background, so a test suite never delays the reply.
    try:
        import github_work

        follow_up = asyncio.create_task(github_work.after_turn(str(conv_sid), brain, user_message))
        _PUSH_TASKS.add(follow_up)
        follow_up.add_done_callback(_PUSH_TASKS.discard)
    except Exception as exc:  # noqa: BLE001
        print(f"[github after turn] {type(exc).__name__}: {exc}", file=sys.stderr)
    # Automatic learning records the turn now and judges it later, off the reply path.
    try:
        row = await asyncio.to_thread(store.get_session, conv_sid) or {}
        await asyncio.to_thread(
            _auto_learner().observe_turn,
            _brain_key(brain),
            conv_sid,
            row.get("channel") or "",
            user_message,
            clean,
            answer_id,
            turn_started,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[auto-learning observe] {type(exc).__name__}: {exc}", file=sys.stderr)


async def _persist_turn(store, conv_sid, brain, user_message, final_text, turn_started: float = 0):
    """Store a finished turn: session store, title, Memory conversation log, self-learning queue.

    Control blocks (`<!-- NAOTA_ASK ... -->`) are stripped first: the dashboard draws buttons from the
    live WebSocket events, and the stored copy feeds self-learning, which should not learn markup.
    Every channel goes through here, so Telegram turns appear in /sessions, the log and learning too.

    Returns the stored answer's message id, or None when there is nothing to store (a failed or
    cancelled turn). Right after storing, a `turn_saved` frame {session_id, message_id, content_sha}
    goes to every tab so the bubble gets its `data-mid` (reaction buttons wait for it)."""
    clean = channel_context.strip_control_blocks(final_text or "")
    if not clean:
        return None
    answer_id = await asyncio.to_thread(store.append_message, conv_sid, "assistant", clean)
    if voice_turn_protocol.response_id.get():
        voice_turn_protocol.note_answer(store, answer_id, final_text)
    saved_frame = {
        "type": "turn_saved",
        "session_id": conv_sid,
        "message_id": int(answer_id),
        "content_sha": sessions.content_sha(clean),
    }
    try:
        await _CHAT_RUNTIME.publish(saved_frame)
    except Exception as exc:  # noqa: BLE001 - a display frame must not undo the save
        print(f"[turn_saved] {type(exc).__name__}: {exc}", file=sys.stderr)
    user_message = chat_recall.strip_block(user_message)
    await asyncio.to_thread(store.auto_title, conv_sid, user_message)
    # In a "Bàn với Agent" turn only the owner's own words count for the log and learning, not the
    # customer messages quoted in its block (inbox_agent_chat.owner_words).
    user_message = inbox_agent_chat.owner_words(user_message)
    log_conversation(brain, user_message, clean)
    await _after_turn_side_jobs(store, conv_sid, brain, user_message, clean, answer_id, turn_started)
    return answer_id


def _persist_limit_notice(store, conv_sid, user_message, notice):
    """Store the error line of a turn that produced no answer (a plan limit on the dashboard, or a
    Telegram/CLI turn whose core returned an error, see `_tg_answer`), so reopening the chat shows
    what happened instead of an unanswered question.

    Deliberately not `_persist_turn`: an error line does not belong in the Memory log or the learning
    queue. It only goes into the session store and names a new session; a rerun removes it again
    (`_start_resumed_turn`, pop_last_message)."""
    try:
        store.append_message(conv_sid, "assistant", notice)
        store.auto_title(conv_sid, user_message)
    except Exception as exc:
        print(f"[limit notice] {type(exc).__name__}: {exc}", file=sys.stderr)


# Mic messages that skip the fast voice lane are logged ONCE per (mode, voice brain). Skipping it in
# "standard" mode is by design, so the chat shows nothing, but when someone reports "the mic goes
# straight to the main brain" the log tells which settings the server saw.
_LAN_NHANH_DA_BAO: set = set()


def _bao_lan_nhanh_bo_qua(vconf) -> bool:
    """True when this mic message does NOT take the fast lane (logging the first time per setting)."""
    settings = vconf or {}
    mode = str(settings.get("mode") or "")
    provider = str(settings.get("provider") or "")
    if vconf and provider and mode == "fast":
        return False
    seen_key = (mode, provider)
    if seen_key in _LAN_NHANH_DA_BAO:
        return True
    _LAN_NHANH_DA_BAO.add(seen_key)
    if not vconf:
        reason = "không đọc được cài đặt giọng nói"
    elif mode == "fast":
        reason = (
            "chế độ Làn nhanh nhưng chưa chọn bộ não giọng và không có bộ não nào sẵn trên gói "
            "(Antigravity, ChatGPT, Claude Code, Grok Build)"
        )
    else:
        reason = f"chế độ giọng nói = {mode or 'standard'!r}"
    print(
        f"[voice lane] tin từ mic đi bộ não chính: {reason}. Đăng nhập một gói ở trang Models để có làn nhanh.",
        file=sys.stderr,
    )
    return True


# The chat WebSocket.
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    if cfgmod.gate_active() and not cfgmod.valid_session(ws.cookies.get("naota_session", "")):
        await ws.close(code=1008)
        return
    await ws.accept()
    # HTTP middleware never runs for a WebSocket, so set the page's interface language (cookie
    # `naota_lang`) here, as `_ngon_ngu_thiet_bi` does for HTTP; otherwise every line this socket writes
    # would follow the machine's language. Turns started here copy this context and keep it.
    language_token = localefmt.dat_ngon_ngu_yeu_cau(ws.cookies.get("naota_lang", ""))
    try:
        await _chat_socket(ws)
    finally:
        localefmt.bo_ngon_ngu_yeu_cau(language_token)


class _TurnFrames:
    """Stands in for the socket inside one chat turn. Every frame a lane writes gets the turn's session id and trace
    fields, then goes out through the chat runtime to every page that is open. It also remembers whether the turn
    has shown anything yet, which decides whether a quota error may hand the turn to the next route."""

    def __init__(self, sid, runtime_trace=None):
        self._sid = sid
        self._trace = runtime_trace
        self.acted = False      # a tool ran (Naota's own housekeeping steps do not count)
        self.said = ""          # the first 2000 characters streamed so far
        self.can_hold = False   # set by the turn while another route could still take it over
        self._held = None       # frames kept back after an early error, while nothing was shown yet

    def untouched(self) -> bool:
        """True while the owner has nothing to lose: no tool ran and no word of an answer went out. A streamed
        out-of-quota sentence or a "Not logged in" line is not an answer (2026-11-12)."""
        if self.acted:
            return False
        return (not self.said.strip() or _het_luot_ap_dao(self.said)
                or signin_loss.is_signin_error(self.said, answer=True))

    async def flush(self):
        pending, self._held = self._held, None
        for frame in pending or ():
            await _CHAT_RUNTIME.publish(voice_turn_protocol.frame(frame))

    def drop(self):
        self._held = None

    async def send_text(self, txt):
        try:
            frame = json.loads(txt)
            frame["session_id"] = self._sid
            frame.update(context_runtime.event_fields(self._trace))
            if frame.get("type") == "error":
                _CONTEXT_RUNTIME.note_error(self._trace, "engine_error_event")
        except Exception:
            return
        kind = frame.get("type")
        visible = ((kind == "tool_call" and frame.get("tool") not in _REROUTE_QUIET_TOOLS)
                   or (kind == "stream" and str(frame.get("content") or "").strip()))
        if kind == "tool_call" and visible:
            self.acted = True
        elif kind == "stream":
            self.said = (self.said + str(frame.get("content") or ""))[:2000]
        if self._held is not None:
            if not visible and kind in ("error", "response", "status", "system"):
                self._held.append(frame)
                return
            await self.flush()      # the lane carried on after all: release what was kept, in order
        elif self.can_hold and kind == "error" and self.untouched():
            self._held = [frame]
            return
        await _CHAT_RUNTIME.publish(voice_turn_protocol.frame(frame))


_THREAD_LONG_NOTICE = ("⚙ Mạch hội thoại đã dài, Naota mở mạch mới.",
                       "⚙ The conversation thread got long, Naota started a new one.")


class _ChatTurn:
    """What one owner turn of the web chat carries between its phases: the route it runs on, the prompts it builds,
    the counters the lanes fill in and the answer. Each engine lane below is a plain function of this object."""

    def __init__(self, frames, store, sid, brain, message, tag, trace, *, has_files=False, resume_attempt=0,
                 user_mid=0, user_text=None, task_skills=None, turn_token=None, route=None, tried=(),
                 hops_left=0, effort="", start_resumed=None):
        self.ws = frames
        self.store = store
        self.sid = sid
        self.brain = brain
        self.message = message
        self.tag = tag
        self.trace = trace
        self.has_files = has_files
        self.resume_attempt = resume_attempt
        self.user_mid = user_mid
        self.user_text = user_text
        self.task_skills = task_skills
        self.turn_token = turn_token
        self.route = route
        self.tried = tried
        self.hops_left = hops_left
        self.effort = effort
        self.start_resumed = start_resumed
        self.clock0 = time.monotonic()
        self.timing = {}        # first-output numbers: ms, warm, opened_ahead, cold, rotated, lost
        self.limit = {}         # notice/limit/quota/signin, filled by limit_frame
        self.accounts = {}      # provider -> plan account this turn runs on (the one that rests on a quota error)
        self.tokens_in = 0      # input tokens of the turn, shown under the answer
        self.tokens_cached = 0  # the part of tokens_in read back from cache (Claude Code, Codex)
        self.answer = ""
        self.shortcut = False   # answered without the full engine (fast path, gateway, write path)
        self.mem_before = None
        self.caps_before = None
        self.settings = {}
        self.mcfg = {}
        self.wall0 = 0.0
        self.lang = None
        self.row = {}
        self.persona = None
        self.prov = self.kind = self.api_key = self.api_model = None
        self.reasoning = ""
        self.cli = None
        self._prompts = {}
        self._skill_heads = {}

    # ---- small shared pieces -------------------------------------------------------------------------------------
    @property
    def agent_chat(self):
        return bool(self.persona) and self.persona[0] == "agent"

    async def send(self, frame):
        await self.ws.send_text(json.dumps(frame))

    def usage_fields(self):
        return _ctx_frame(self.trace, self.tokens_in, self.tokens_cached)

    async def respond(self, engine_name, model, **extra):
        await self.send({"type": "response", "content": self.answer, "engine": engine_name, "model": model,
                         "session_id": self.sid, **extra, **self.usage_fields()})

    def default_model(self):
        return self.api_model or self.mcfg.get("claude_model") or "mặc định"

    def shortcut_model(self):
        return _codex_safe_model(self.api_model) if self.kind == "oauth" else self.default_model()

    def thread_full(self, used):
        return compaction.nen_mach_thue_bao(used, msg_count=self.row.get("msg_count"),
                                            rotated_at=self.row.get("thread_rotated_msg"))

    def link_files(self, text, fresh=None):
        if fresh is None:
            return _chuan_hoa_link_file(_brain_root(self.brain), text)
        return _chuan_hoa_link_file(_brain_root(self.brain), text, fresh)

    async def saved_history(self):
        """The chat so far as user/assistant pairs, without the message this turn answers."""
        stored = await asyncio.to_thread(self.store.get_messages, self.sid)
        return [{"role": m["role"], "content": m["content"]} for m in stored[:-1]
                if m["role"] in ("user", "assistant") and m.get("content")]

    async def thread_rotated(self, engine_name, used, basis=None, notice=_THREAD_LONG_NOTICE):
        """The engine's own thread grew past the limit: mark it, log it and tell the page in one step line."""
        await asyncio.to_thread(self.store.mark_thread_rotated, self.sid)
        details = {"engine": engine_name, "last_input_tokens": used}
        if basis:
            details["basis"] = basis
        details["threshold"] = compaction.SUBSCRIPTION_THREAD_MAX_TOKENS
        _CONTEXT_RUNTIME.record_runtime_event(self.trace, "thread.rotated", details)
        await self.send({"type": "tool_call", "tool": "naota_nen_mach", "content": localefmt.chu(*notice)})

    async def tool_step(self, ev, label=None):
        name = ev.get("name", "")
        await self.send({"type": "tool_call", "tool": name, "detail": tool_label.chi_tiet(ev), **turn_plan.fields(ev),
                         "content": label if label is not None
                         else localefmt.chu(f"⚙ Đang gọi: {name}", f"⚙ Calling: {name}")})

    # ---- first output timing -------------------------------------------------------------------------------------
    def note_warm(self, ev):
        """What the engine reported once the message went out: a warm process served it, or a cold one and why."""
        timing = self.timing
        timing["warm"] = bool(ev.get("warm"))
        timing["opened_ahead"] = bool(ev.get("opened_ahead"))
        for stale in ("cold", "cold_parts"):
            timing.pop(stale, None)
        if timing["warm"]:
            return
        timing["cold"] = _cold_reason(ev.get("cold"), rotated=timing.get("rotated"), lost=timing.get("lost"))
        if ev.get("cold_parts"):
            timing["cold_parts"] = list(ev["cold_parts"])

    def note_first_output(self, engine_name, warm=None):
        """How long the owner waited for the first sign of life (text, tool or error) and whether a warm process
        gave it. Logged once per turn; a cold turn also carries the reason, so speed work aims at the real cause."""
        timing = self.timing
        if "ms" in timing:
            if warm is not None:
                timing["warm"] = warm
            return
        timing["ms"] = int((time.monotonic() - self.clock0) * 1000)
        timing.setdefault("warm", bool(warm))
        event = {"engine": engine_name, "ms": timing["ms"], "warm": timing["warm"]}
        if timing["warm"]:
            if timing.get("opened_ahead"):
                event["opened_ahead"] = True     # a new thread, served by the process opened ahead for it
        elif timing.get("cold"):
            event["cold"] = timing["cold"]
            if timing.get("cold_parts"):
                event["cold_parts"] = timing["cold_parts"]
        try:
            _CONTEXT_RUNTIME.record_runtime_event(self.trace, "engine.first_output", event)
        except Exception:  # noqa: BLE001 - a timing note must never break a turn
            pass
        cold_note = f" cold={event['cold']}" if event.get("cold") else ""
        print(f"[turn timing] {self.sid[:12]} engine={engine_name} first_output_ms={timing['ms']} "
              f"warm={timing['warm']}{cold_note}", file=sys.stderr)

    # ---- engine errors -------------------------------------------------------------------------------------------
    def limit_frame(self, raw, engine_hint, model=""):
        """The `error` frame (JSON text) for an engine error. A plan that ran out is told in words the owner reads,
        with the reset time so the chat can draw the waiting card; a lost sign-in gets its own sentence."""
        notice, lim = _subscription_limit_event(raw or "", engine_hint)
        frame = {"type": "error", "content": notice or raw or ""}
        if notice:
            _CONTEXT_RUNTIME.record_runtime_event(self.trace, "subscription.limit_reached",
                                                  {"engine": engine_hint, "model": model or ""})
            self.limit.update(notice=notice, limit=lim, quota=True)
            # a chat pinned to this plan runs on the main model until the plan resets
            limited = lim.engine or engine_hint
            _note_pin_limit(limited, float(lim.reset_epoch or 0),
                            account=self.accounts.get(_LIMIT_ENGINE_PROVIDER.get(limited, "")))
            frame["limit"] = {"engine": lim.engine, "scope": lim.scope, "reset_epoch": float(lim.reset_epoch or 0)}
        # The plan usage ring turns red. Grok and Antigravity print no fixed sentence for it, so for those two
        # engines plain quota words in the error count as well.
        try:
            import plan_limits
            if notice:
                plan_limits.ghi_het(engine_hint, float(lim.reset_epoch or 0), model=model or "")
            elif engine_hint in ("grok-cli", "antigravity-cli") and plan_limits.la_het_han_muc(raw):
                plan_limits.ghi_het(engine_hint, model=model or "")
                self.limit["quota"] = True   # the next route may take over
                if engine_hint == "grok-cli":
                    _note_pin_limit("grok-cli", account=self.accounts.get("grok-cli"))   # that account rests
        except Exception:  # noqa: BLE001 - a meter must never break a turn
            pass
        # 2026-11-12: the plan refused because its sign-in is gone. The card is marked, so this turn may run again
        # on the next route (as for quota) and later turns skip the card.
        provider = _LIMIT_ENGINE_PROVIDER.get(str(engine_hint or ""), "")
        if not notice and not self.limit.get("quota") and _signin_lost_text(provider, raw):
            self.limit["signin"] = True
            _note_signin_lost(provider, account=self.accounts.get(provider), text=raw)
            _CONTEXT_RUNTIME.record_runtime_event(self.trace, "subscription.signed_out",
                                                  {"engine": engine_hint, "model": model or ""})
            frame["content"] = _signin_lost_message(provider, raw)
        return json.dumps(frame)

    # ---- prompts ------------------------------------------------------------------------------------------------
    def _owner_prompt(self, stable, **include):
        """Naota's full prompt for an owner chat: CLAUDE.md and the brain, the dashboard channel block, the coding
        folder and what Naota learnt about the project."""
        project = self.row.get("project_id") or ""
        return (build_system_prompt(self.brain, **include, lang=self.lang, project_id=project,
                                    session_id=self.sid or "", stable=stable)
                + channel_context.build_channel_block(
                    "dashboard", {"session_id": self.sid}, telegram_running=bool(_TG_BOT), port=_naota_port(),
                    brain_root=_brain_root(self.brain), session_in_turn=stable)
                + _khoi_coding(self.row, self.brain) + _project_learned_block(project))

    def legacy_prompt(self, skill_served=False, stable=False):
        """The prompt built without the context planner, once per variant. `skill_served`: the in-process API lane
        serves skills itself; `stable`: Claude Code lane only, the per-turn facts travel in _turn_facts_header."""
        key = (skill_served, stable)
        if key not in self._prompts:
            if self.agent_chat:
                # same assembly as _agent_turn_system_prompt: the assistant's prompt, session, feedback, lessons
                slug = self.persona[1]
                self._prompts[key] = (
                    _agent_chat_prompt(self.brain, slug, conv_sid=self.sid, skill_served=skill_served)
                    + _agent_project_block(slug, self.sid)
                    + _session_block(self.sid)
                    + _dm_feedback_prompt(self.brain, slug, self.sid)
                    + _dm_lessons_prompt(self.brain, slug, self.sid))
            else:
                self._prompts[key] = self._owner_prompt(stable)
        return self._prompts[key]

    async def subscription_prompt(self, route_provider, route_model, route_kind, stable=False):
        """(prompt, plan) for an engine that runs on a plan (Claude Code, Codex, Grok, Antigravity).

        Unlike the API engines the base keeps CLAUDE.md: a plan is not billed per token and that file is Naota's
        rules of behaviour, so dropping it would trade behaviour for nothing. The planner only picks the extra
        reading (memory and skills). plan is None when the planner could not run this turn."""
        if self.persona:
            return self.legacy_prompt(), None

        def base(include_memory: bool, include_skills: bool) -> str:
            return self._owner_prompt(stable, include_memory=include_memory, include_skills=include_skills)

        try:
            plan = await asyncio.to_thread(
                _get_adaptive_context().prepare,
                self.trace, self.message, _brain_root(self.brain), self.sid,
                self.store.get_messages(self.sid), "dashboard", route_provider,
                route_model, route_kind, base,
                stable_system=stable,   # #1329: the compiled prompt stays the same between new chats too
                lang="" if self.lang.theo_nguoi_dung else self.lang.lang,   # a pin only, so the cache holds
            )
        except Exception as exc:   # noqa: BLE001 - the chat turn goes on with the plain prompt
            _CONTEXT_RUNTIME.record_runtime_event(
                self.trace, "context_sources.subscription_error",
                {"error_type": type(exc).__name__, "provider_kind": route_kind})
            return self.legacy_prompt(stable=stable), None
        # No "reject" reaches here: for a plan the planner turns an over-budget case into legacy, since that budget
        # is our own estimate, not a limit the provider stated.
        if plan.action == "use" and plan.system_prompt:
            return plan.system_prompt, plan
        return self.legacy_prompt(stable=stable), plan

    async def skills_head(self, plan=None, overlays=False) -> str:
        """The skills that fit this turn, put at the head of the message every engine gets; built once per turn.
        Empty in an assistant's chat: an assistant keeps to its own skills."""
        if self.persona:
            return ""
        key = (_plan_loaded_skill(plan), bool(overlays))
        if key not in self._skill_heads:
            history = await asyncio.to_thread(self.store.get_messages, self.sid)
            self._skill_heads[key] = await asyncio.to_thread(
                _skill_turn_head, self.brain, self.sid or "", self.message, history,
                exclude=key[0], overlays=key[1])
        return self._skill_heads[key]


def _with_skills(head, prompt, sep="\n\n"):
    """`prompt` with the skill suggestions in front, when there are any and the prompt is plain text."""
    return head + sep + prompt if head and isinstance(prompt, str) else prompt


async def _turn_take_snapshots(t):
    """Memory, schedules and the rest as they were before the turn, for the "Đã nhớ / Đã tạo · Hoàn tác" lines.
    Read in a thread: a brain on a synced drive (Google Drive, OneDrive) can take seconds per folder, and on the event
    loop that froze every socket ("Mất kết nối tới máy chủ")."""
    try:
        t.mem_before = await asyncio.to_thread(memory_receipt.snapshot, _brain_memory_dir(t.brain))
    except Exception:  # noqa: BLE001 - no snapshot only means no receipt this turn
        t.mem_before = None
    try:
        t.caps_before = await asyncio.to_thread(change_receipt.snapshot, _brain_root(t.brain))
    except Exception:  # noqa: BLE001
        t.caps_before = None


async def _turn_pick_route(t):
    """Language, session row, assistant and route of the turn. False when the turn cannot run (its assistant left)."""
    # The language is settled ONCE for the whole turn, here, so the answer, the voice and the gates never read it
    # differently. With no pin, `resolve` says theo_nguoi_dung and the model follows the language the person wrote.
    locale = t.settings.get("locale") or {}
    t.lang = lang_mod.resolve(
        turn_text=_lang_turn_text(t.message),   # the person's own words, not Naota's blocks (2026-11-15)
        ui_lang=locale.get("ui_lang") or "",    # no reply_pref since 2026-11-15: the setting is the interface's
    )
    try:
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "lang.resolved", t.lang.as_trace())
    except Exception:
        pass
    # The session row comes before the provider: the chat may have pinned its own model.
    t.row = await asyncio.to_thread(t.store.get_session, t.sid) or {}
    # A Partners-page chat (channel agent:<slug>) speaks with that assistant's prompt; read once, asked everywhere.
    t.persona = workflow_chat.persona_cua_phien(t.row)
    if t.agent_chat and not (_agents_dir(t.brain) / f"{t.persona[1]}.md").exists():
        slug = t.persona[1]
        await t.send({"type": "error", "content": localefmt.chu(
            f"Trợ lý '{slug}' không còn trong brain này. Mở trang Cộng sự để chọn trợ lý khác.",
            f"Assistant '{slug}' is no longer in this brain. Open the Partners page to pick another one.")})
        return False
    # 2026-11-15: the GitHub repos of the chat's project or assistant join the chat before an engine reads its
    # folder (_cwd_luot_chat, _khoi_coding). A rerun on another route finds them there already.
    if not t.route:
        await _seed_chat_repos(t.ws, t.row, t.brain, t.persona)
    t.prov, t.kind, t.api_key, t.api_model = t.route or _chat_provider_for_session(t.mcfg, t.row)
    # The composer chip shows the model that really answers, not the chosen one with a green dot while a fallback
    # card does the work. `rerouted`: run_turn already wrote the line.
    try:
        await t.send({"type": "route", "rerouted": bool(t.route),
                      **_route_view(t.mcfg, t.row, (t.prov, t.kind, t.api_key, t.api_model))})
    except Exception as exc:  # noqa: BLE001 - a missing chip update never stops a turn
        print(f"[route frame] {type(exc).__name__}: {exc}", file=sys.stderr)
    # the chat window's effort, the assistant's or the card's; a fallback card keeps its own
    with_brain = {**(t.row or {}), "brain": (t.row or {}).get("brain") or t.brain}
    t.reasoning = _session_reasoning(t.mcfg, with_brain, t.prov)
    if t.effort in engine.REASONING_LEVELS:
        t.reasoning = t.effort      # this turn only, nothing saved changes
    fast_mode.use(t.mcfg.get("fast") is True)
    trace_engine = "codex" if t.prov == "openai-oauth" else t.prov
    _CONTEXT_RUNTIME.set_route(t.trace, trace_engine, t.default_model())
    if t.kind in ("cli", "oauth"):
        _schedule_registry_discovery_shadow(
            t.trace, t.brain, t.message, "codex" if t.prov == "openai-oauth" else "cli",
            t.default_model(), t.kind)
    return True


async def _turn_subscription_fast_plan(t):
    """The one-call shortcut plan for a plan engine, or None. Not for an assistant's chat (it needs its own prompt,
    not the capsule) nor for a project with rules (the capsule has no project block)."""
    if t.kind not in ("oauth", "cli") or t.persona or _project_has_rules(t.row.get("project_id") or ""):
        return None
    try:
        plan = await asyncio.to_thread(
            _FAST_PATH.prepare, t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov,
            t.shortcut_model(), t.kind, bool(t.has_files), t.lang.lang_cau_hoi, t.lang.capsule_lang,
        )
    except Exception as exc:
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "fast_path.prepare_error",
                                              {"error_type": type(exc).__name__, "engine": "codex"})
        return None
    # Only "execute" counts. The shortcut's "reject" rests on our own estimate of the plan's ceiling, not on a limit
    # the provider stated, so it may not block the turn.
    return plan if plan and plan.action == "execute" else None


async def _turn_schedule_reply(t, action):
    """A message that cancels or changes a schedule is handled by Naota itself, no engine."""
    for call in action.get("calls") or []:
        what = call.split(":")[-1]
        await t.send({"type": "tool_call", "tool": "naota_schedule",
                      "content": localefmt.chu(f"⚙ Lịch: {what}", f"⚙ Schedule: {what}")})
    t.answer = _schedule_cancel_reply(action)
    await t.respond("naota_schedule", "gateway")


async def _turn_subscription_shortcut(t, plan):
    """A question that needs no lookup goes straight to the model in one call instead of a whole CLI loop (measured:
    one Codex turn read 100k to 412k tokens to write a few hundred). _execute_fast_path sends the response frame."""
    steer_inbox.INBOX.set_live(t.sid, False)   # one model call, no step to read a message at
    text, _model = await _execute_fast_path(
        plan, t.prov, "", t.shortcut_model(), t.reasoning, t.ws, t.sid, t.trace, t.message, im_lang_khi_loi=True)
    t.answer = text
    if text:
        t.shortcut = True
        # The engine's own thread never saw this turn. Resuming it next time would answer from a transcript missing
        # this question and answer, so every native thread link is cleared and the next turn rebuilds from the
        # saved history, where this turn already is.
        await asyncio.to_thread(t.store.clear_native_threads, t.sid)
        return
    # Empty-handed (a Claude Code token may be refused on this road): the full engine answers in the same turn.
    _CONTEXT_RUNTIME.record_runtime_event(t.trace, "fast_path.fallback_engine",
                                          {"engine": "codex" if t.kind == "oauth" else "claude-code"})
    # The shortcut pinned the turn as "fast"; a turn the full engine ran must not wear that label.
    _CONTEXT_RUNTIME.nha_ghim_duong(t.trace, "fast")


async def _turn_lane_grok(t):
    """SuperGrok / X Premium+ through the Grok Build CLI: native tools plus the MCP hub. `grok` makes its own thread
    id and prints it in its events, so Naota only reads it back and resumes it on the next turn."""
    steer_inbox.INBOX.set_live(t.sid, False)   # one-shot CLI, messages wait for the end
    model = t.api_model or None
    instructions, plan = await t.subscription_prompt("grok-cli", model or "", t.kind)
    grok = grok_cli.GrokCLI(cwd=_cwd_luot_chat(t.row, t.brain), model=model, tag=t.tag, instructions=instructions)
    grok.mode = _muc_quyen_luot_chat(t.row, t.message)
    # The hub points at the BRAIN even when cwd is a repo: MCP, cron and reminders belong to the owner's brain.
    _apply_grok_hub(grok, _brain_root(t.brain))
    t.accounts["grok-cli"] = _plan_account_apply(grok, "grok-cli", t.mcfg)   # the Grok account to run
    if not grok.is_available():
        t.answer = ("⚠ Chưa cài Grok Build CLI trên máy này. Cài một lần:\n\n"
                    f"`{grok_cli.lenh_cai()}`\n\n"
                    "Rồi bấm \"Đăng nhập\" ở thẻ Grok trên trang Models (chạy "
                    "trên VPS cũng được, nó in ra một link và một mã).")
        await t.respond("grok-cli", model or "")
        return
    thread = (t.row.get("grok_session_id") or "").strip()
    if thread and t.thread_full(t.row.get("last_input_tokens")):
        thread = ""
        await asyncio.to_thread(t.store.clear_grok_session_id, t.sid)
        await t.thread_rotated("grok-cli", int(t.row.get("last_input_tokens") or 0))
    grok.session_id = thread or None
    # A new thread starts from the saved transcript, as Codex does; otherwise it would know nothing of the chat.
    current = _cli_do_sau_khac(grok, grok_cli, t.reasoning, t.message)
    current = _with_skills(await t.skills_head(plan), current)
    history = await t.saved_history()
    prompt = current if thread else compaction.bootstrap_prompt(
        history, current, summary=t.row.get("compact_summary") or "")
    _CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions}, {"role": "user", "content": prompt}],
        provider="grok-cli", model=model or "")
    failed = False
    async for ev in grok.query(prompt):
        kind = ev.get("type")
        if kind == "tool_call":
            await t.tool_step(ev)
        elif kind == "delta":
            # preview text, shown piece by piece; `final` carries the answer
            if ev.get("content"):
                await t.send({"type": "stream", "content": ev["content"], "tts": False})
        elif kind == "final":
            t.answer = ev.get("content") or ""
        elif kind == "usage":
            # The only sign of how big the CLI's own thread has grown.
            await asyncio.to_thread(t.store.set_last_input_tokens, t.sid, int(ev.get("input_tokens") or 0))
        elif kind == "error":
            failed = True
            await t.ws.send_text(t.limit_frame(ev.get("content") or "", "grok-cli", model or ""))
    if thread and failed and not t.answer:
        # `--resume <id>` failed without a word: that thread is gone from the machine. Forget it so the next turn
        # rebuilds from the saved history instead of failing on the same dead id forever.
        await asyncio.to_thread(t.store.clear_grok_session_id, t.sid)
        grok.session_id = None
    elif grok.session_id:
        await asyncio.to_thread(t.store.set_grok_session_id, t.sid, grok.session_id)
    t.answer = t.link_files(t.answer)
    await t.respond("grok-cli", model or "")


async def _turn_lane_antigravity(t):
    """A Google plan through the Antigravity CLI (`agy`): native tools plus the MCP hub.

    agy 1.5.15, measured: the chat resumes agy's own conversation on a process kept warm between turns (`agy acp`,
    which also streams the thinking, agy_acp.py; else stream-json, agy_warm.py; both in warm_pool). Instructions and
    transcript go only into a thread's first message; later messages carry the per-turn facts and the new text. agy
    opens a new conversation silently for an id it does not know, so agy_warm checks the id in `init` and falls back
    to the whole context. NAOTA_AGY_RESUME=0 brings back one process per turn."""
    steer_inbox.INBOX.set_live(t.sid, False)   # one-shot CLI, messages wait for the end
    model = t.api_model or None
    # Plain chats get the stable prompt, as on the Claude Code lane: a continued thread keeps its first prompt, so the
    # clock and the session line ride in the per-turn header.
    stable = not t.persona
    instructions, plan = await t.subscription_prompt("antigravity-cli", model or "", t.kind, stable=stable)
    agy = antigravity_cli.AntigravityCLI(cwd=_cwd_luot_chat(t.row, t.brain), model=model, tag=t.tag,
                                         instructions=instructions)
    agy.mode = _muc_quyen_luot_chat(t.row, t.message)
    _apply_antigravity_hub(agy, _brain_root(t.brain))   # the brain, even when cwd is a repo (see the Grok lane)
    # The Google account to run (extra accounts: Linux only, plan_accounts). After the hub, so an extra account's
    # HOME gets the hub config just written.
    t.accounts["antigravity-cli"] = _plan_account_apply(agy, "antigravity-cli", t.mcfg)
    if not agy.is_available():
        t.answer = ("⚠ Chưa cài Antigravity CLI trên máy này. Cài một lần:\n\n"
                    f"`{antigravity_cli.lenh_cai()}`\n\n"
                    "Rồi gõ `agy` một lần để đăng nhập Google (qua SSH thì nó in "
                    "ra một link để mở trên máy bạn).")
        await t.respond("antigravity-cli", model or "")
        return
    thread = (t.row.get(sessions.AGY_THREAD_COLUMN) or "").strip() if agy_warm.enabled() else ""
    if thread and t.thread_full(t.row.get("last_input_tokens")):
        thread = ""
        await asyncio.to_thread(t.store.clear_agy_conversation_id, t.sid)
        t.timing["rotated"] = True
        await t.thread_rotated("antigravity-cli", int(t.row.get("last_input_tokens") or 0))
    agy.session_id = thread or None
    agy.stream_turns = True
    agy.warm_key = t.sid     # the process stays for the next turn (warm_pool)
    current = _cli_do_sau_khac(agy, antigravity_cli, t.reasoning, t.message)
    current = _with_skills(await t.skills_head(plan), current)
    # agy has its own budget (compaction.AGY_BOOTSTRAP_MAX_CHARS): a new thread and the one-shot fallback carry this
    # whole package, and on Windows the one-shot path turns it into a context file the model reads itself.
    prompt = compaction.bootstrap_prompt(await t.saved_history(), current,
                                         max_chars=compaction.AGY_BOOTSTRAP_MAX_CHARS,
                                         summary=t.row.get("compact_summary") or "")
    if stable:
        # a thread's first message: every per-turn fact plus the planner's turn context
        opening = "\n".join(part for part in (
            _turn_facts_header(t.brain, t.sid or "", t.lang.lang, first=True),
            getattr(plan, "turn_context", "") or "") if part)
        if opening:
            prompt = opening + "\n" + prompt
        later = _turn_facts_header(t.brain, t.sid or "", t.lang.lang, first=False)
        agy.resume_prompt = later + "\n" + current if later else current
    else:
        # an assistant's chat keeps its own prompt and clock; a continued thread only needs the send time
        agy.resume_prompt = _gio_luot_noi_mach(agy, current, t.lang.lang)
    _CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions},
                  {"role": "user", "content": agy.resume_prompt if thread else prompt}],
        provider="antigravity-cli", model=model or "")
    async for ev in agy.query(prompt):
        kind = ev.get("type")
        if kind == "session":
            # the stream path says whether a warm process served the turn and, if not, why
            t.note_warm({"warm": ev.get("warm"), "cold": ev.get("cold")})
            continue
        if "warm" not in t.timing:
            t.note_warm({"warm": False, "cold": "one_shot_process"})
        t.note_first_output("antigravity-cli", t.timing.get("warm"))
        if kind == "tool_call":
            await t.tool_step(ev)
        elif kind == "tool_result":
            # closes the step; without it every step kept spinning until the turn ended
            await t.send({"type": "tool_result", "content": str(ev.get("content") or "")[:200]})
        elif kind == "thinking":
            # a summary of the model's thinking (agy acp), shown in the steps block, never read aloud or saved
            if ev.get("content"):
                await t.send({"type": "thinking", "content": ev["content"]})
        elif kind == "delta":
            if ev.get("content"):
                await t.send({"type": "stream", "content": ev["content"], "tts": False})
        elif kind == "final":
            t.answer = ev.get("content") or ""
        elif kind == "usage":
            # the thread's size at the last model call (input + cached), read by the rotation check next turn
            size = int(ev.get("context_tokens") or 0) or int(ev.get("input_tokens") or 0) + int(ev.get("cached") or 0)
            await asyncio.to_thread(t.store.set_last_input_tokens, t.sid, size)
        elif kind == "error":
            await t.ws.send_text(t.limit_frame(ev.get("content") or "", "antigravity-cli", model or ""))
    # The thread is kept only when the stream path answered; a one-shot or failed turn leaves the next one a fresh
    # thread with the whole context.
    if getattr(agy, "resumable", False) and agy.session_id:
        await asyncio.to_thread(t.store.set_agy_conversation_id, t.sid, agy.session_id)
    elif thread:
        await asyncio.to_thread(t.store.clear_agy_conversation_id, t.sid)
    t.answer = t.link_files(t.answer)
    await t.respond("antigravity-cli", model or "")


async def _codex_heal_model(t, model):
    """The stored model does not run through Codex: save the one that does (settles after one turn)."""
    try:
        if ((t.row.get("pinned_provider") or "").strip() == "openai-oauth"
                and (t.row.get("pinned_model") or "").strip()):
            # The stale model came from this chat's pin (an agent chat pins its agent's model), so only the pin is
            # fixed; rewriting the owner's main model here used to change every other chat. ChatGPT pins only: a
            # pin to a card that rests stays the owner's choice.
            await asyncio.to_thread(t.store.set_pinned_model, t.sid, "openai-oauth", model)
            await asyncio.to_thread(_heal_agent_chat_pin, t.row, t.mcfg, t.brain, model)
        else:
            settings = cfgmod.read_settings()
            if _effective_main(settings)["provider"] == "openai-oauth":
                _set_main_model(settings, "openai-oauth", model)
            else:   # ChatGPT only stands in for a resting card: fix that card, never make it the main one
                model_routing.set_profile(settings.setdefault("model", {}), "openai-oauth", model=model)
            cfgmod.write_settings(settings)
        await t.send({"type": "system", "content": localefmt.chu(
            f"⚠ Model '{t.api_model}' không chạy được qua Codex (tài khoản ChatGPT) - đã tự đổi sang '{model}'. Đổi model khác ở trang Models nếu muốn.",
            f"⚠ Model '{t.api_model}' does not run through Codex (ChatGPT account) - switched to "
            f"'{model}' automatically. Pick another model on the Models page if you like.")})
    except Exception as exc:
        print(f"[codex model self-heal] {exc}", file=sys.stderr)


async def _codex_open_thread(t, codex):
    """The Codex thread to resume, or "" when there is none or it has to start over."""
    thread = (t.row.get("codex_thread_id") or "").strip()
    # Thread size = input of the LAST request of the previous turn, measured by app-server. A turn total sums every
    # request of a tool loop, so a turn that searched the web for a while looked like a huge thread. Without a
    # measurement (exec fallback, older rows) the turn total is used.
    measured = t.row.get("last_context_provider") == "codex"
    used = int((t.row.get("last_context_input_tokens") if measured else t.row.get("last_input_tokens")) or 0)
    # The cold-cache rule, as on the Claude Code lane: OpenAI's prompt cache does not outlive an idle hour either.
    # Measured sizes only.
    if (thread and measured and not t.thread_full(used)
            and await _cold_cache_rotate(t.ws, t.store, t.sid, t.trace, "codex", used, t.row)):
        thread = ""
        t.timing["rotated"] = True
        await asyncio.to_thread(t.store.clear_codex_thread_id, t.sid)
    # Past the limit the thread is not resumed: a new one starts from the saved transcript. Every further turn would
    # cost more than the last for nothing, the largest part of the token bill.
    if thread and t.thread_full(used):
        thread = ""
        t.timing["rotated"] = True
        await asyncio.to_thread(t.store.clear_codex_thread_id, t.sid)
        await t.thread_rotated(
            "codex", used, basis="last_request" if measured else "turn_total",
            notice=("⚙ Mạch hội thoại đã dài "
                    f"({used:,} token mỗi lượt), "
                    "Naota mở mạch mới và mang theo tóm tắt.",
                    "⚙ The conversation thread got long "
                    f"({used:,} tokens per turn), "
                    "Naota started a new one and carried a summary over."))
    codex.session_id = thread or None
    return thread


async def _codex_run_once(t, codex, instructions, model, prompt, errors, quiet_resume=False):
    """One Codex call, its events turned into frames. True when the stored thread could not be resumed."""
    lost = False
    # measured per real call: the thread recovery below may call a second time
    _CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions}, {"role": "user", "content": prompt}],
        provider="codex", model=model)
    open_steps = set()   # ids of steps Codex said it started and has not finished
    async for ev in codex.query(prompt):
        kind = ev["type"]
        if kind == "session":
            t.note_warm({"warm": ev.get("warm"), "cold": ev.get("cold")})
            if ev.get("session_id"):
                await asyncio.to_thread(t.store.set_codex_thread_id, t.sid, ev["session_id"])
            continue
        t.note_first_output("codex", t.timing.get("warm"))
        if kind == "progress":
            # a step STARTS: shown at once as running, as on Claude, so a long command does not look stuck
            if ev.get("id"):
                open_steps.add(ev["id"])
            await t.tool_step(ev, f"⚙ {ev.get('name', '')}")
        elif kind == "tool_call" and ev.get("id") and ev["id"] in open_steps:
            # already shown when it started: only mark it done, no second step
            open_steps.discard(ev["id"])
            output = str((ev.get("item") or {}).get("aggregated_output") or "")
            await t.send({"type": "tool_result", "content": output[:200]})
        elif kind == "tool_call":
            await t.tool_step(ev, f"⚙ {ev.get('name', '')}")
        elif kind == "text":
            t.answer += ev["content"]
            await t.send({"type": "stream", "content": ev["content"], "tts": False})
        elif kind == "final":
            await _codex_final(t, ev, model)
        elif kind == "retry":
            # Codex retries by itself: a passing status line, not an error bubble
            await t.send({"type": "status", "content": claude_cli.cau_ket_noi_lai(ev.get("content"))})
        elif kind == "error":
            if ev.get("resume_failed"):
                lost = True
                if quiet_resume:
                    continue
            errors.append(ev)
            await t.ws.send_text(t.limit_frame(ev.get("content") or "", "codex", model))
    return lost


async def _codex_final(t, ev, model):
    t.answer = ev.get("content") or t.answer
    if ev.get("session_id"):
        await asyncio.to_thread(t.store.set_codex_thread_id, t.sid, ev["session_id"])
    telemetry = ev.get("usage_telemetry") or {}
    if telemetry:
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "subscription.usage",
                                              {**telemetry, "requests": ev.get("request_usage") or []})
    # Only a real per-request number is kept; without one the old number goes, so it cannot describe another thread.
    if int(telemetry.get("last_request_input") or 0) > 0:
        await asyncio.to_thread(t.store.set_last_context_input_tokens, t.sid, telemetry["last_request_input"])
    else:
        await asyncio.to_thread(t.store.clear_last_context_input_tokens, t.sid)
    t.tokens_in += int(ev.get("tokens_in", 0) or 0)
    t.tokens_cached += int(ev.get("tokens_cache_read", 0) or 0)
    usage_store.record("codex", model, ev.get("tokens_in", 0), ev.get("tokens_out", 0))
    _CONTEXT_RUNTIME.record_usage(t.trace, ev.get("tokens_in", 0), ev.get("tokens_out", 0))


async def _turn_lane_codex(t):
    """A ChatGPT plan through the Codex CLI, with native MCP and tools (the machine's own codex)."""
    if not codex_steer.enabled():
        # `codex exec` is one-shot, so messages wait for the end. The chat engine runs on app-server and takes them
        # mid-way (codex_steer.py); this switch turns that off.
        steer_inbox.INBOX.set_live(t.sid, False)
    model = _codex_safe_model(t.api_model)   # gpt-5-mini, gpt-4o... become a model Codex accepts
    instructions, plan = await t.subscription_prompt("codex", model, t.kind)
    if t.api_model and model != t.api_model:
        await _codex_heal_model(t, model)
    openai_oauth.write_codex_auth()   # the token linked on the Models page, copied to ~/.codex/auth.json
    # cwd = the brain (Codex reads Naota/skills and the .claude/skills mirror with its own file tools) and the
    # instructions carry the skill router, so Codex uses skills. Each dashboard chat keeps its codex_thread_id.
    codex = CodexCLI(cwd=_cwd_luot_chat(t.row, t.brain), model=model, tag=t.tag, instructions=instructions)
    codex.steer = True        # the chat engine takes messages mid-way (codex_steer.py)
    codex.warm_key = t.sid    # app-server and the thread stay for the next turn (warm_pool)
    # MCP, cron and reminders belong to the owner's brain, not to the source tree open as cwd.
    _apply_codex_hub(codex, _brain_root(t.brain))
    t.accounts["openai-oauth"] = _plan_account_apply(codex, "openai-oauth", t.mcfg)   # after the hub profile
    thread = await _codex_open_thread(t, codex)
    if not codex.is_available():
        await t.send({"type": "error", "content": localefmt.chu(
            "Chưa cài Codex CLI trong container. ChatGPT subscription là THỬ NGHIỆM - dùng Claude Code hoặc OpenRouter cho ổn định (đổi ở Models).",
            "Codex CLI is not installed in the container. The ChatGPT subscription is EXPERIMENTAL - "
            "use Claude Code or OpenRouter for stability (change it on the Models page).")})
        return
    # Skills that fit go at the head of the turn, not into the instructions: those live on the Codex thread from its
    # first turn, so a suggestion there would outlive the turn it was for.
    current = _codex_do_sau(codex, t.reasoning, t.message)
    current = _with_skills(await t.skills_head(plan), current)
    _codex_fast(codex)
    history = await t.saved_history()
    summary = t.row.get("compact_summary") or ""
    # no thread yet (or it started over): this turn carries the transcript, later turns resume natively
    prompt = current if thread else compaction.bootstrap_prompt(history, current, summary=summary)
    errors = []   # errors shown this turn, so an empty answer is never silent
    lost = await _codex_run_once(t, codex, instructions, model, prompt, errors, quiet_resume=bool(thread))
    if thread and lost and not t.answer:
        # The local rollout can vanish after an upgrade. Keep the context: a new thread from the saved transcript,
        # whose id is stored and resumed from the next turn on.
        await t.send({"type": "system", "content": localefmt.chu(
            "Phiên Codex cũ không còn trên máy - Naota đang khôi phục ngữ cảnh từ lịch sử đã lưu.",
            "The old Codex session is no longer on this machine - Naota is restoring "
            "the context from saved history.")})
        codex.session_id = None
        t.timing["lost"] = True
        await _codex_run_once(t, codex, instructions, model,
                              compaction.bootstrap_prompt(history, current, summary=summary), errors)
    silent = not t.answer and not errors and not t.ws.said.strip()
    if silent and codex.session_id:
        # (field report: GPT-6 astra after Claude ran out) Codex closed the turn cleanly without a word. Ask once
        # more in the same thread, as the Claude lane does.
        print(f"[codex] {t.sid}: turn ended with no text, asking once more", file=sys.stderr)
        await _codex_run_once(t, codex, instructions, model, EMPTY_ANSWER_NUDGE, errors)
    if not t.answer and not errors and not t.ws.said.strip():
        shown = model or "Codex"
        await t.send({"type": "error", "content": localefmt.chu(
            f"ChatGPT ({shown}) kết thúc lượt mà không viết chữ nào, kể cả khi được "
            "hỏi lại. Thử gửi lại, hoặc chọn model ChatGPT khác ở thanh model: model này có thể chưa "
            "dùng được với gói đang đăng nhập.",
            f"ChatGPT ({shown}) ended the turn without writing anything, even when "
            "asked again. Send again, or pick another ChatGPT model in the model bar: this one may not "
            "be available on the plan signed in.")})
    # Same net as the Claude lane: Codex prints the out-of-quota sentence as an ordinary message, not turn.failed.
    if t.answer and _het_luot_ap_dao(t.answer) and _subscription_limit_event(t.answer, "codex")[0]:
        await t.ws.send_text(t.limit_frame(t.answer, "codex", model or ""))
        t.answer = ""
    t.answer = t.link_files(t.answer)
    await t.respond("codex", model)


async def _gateway_refusal(t, text, event, details, with_task=False):
    """A turn the gateway declines before any model call: the refusal is the answer."""
    t.shortcut = True
    t.answer = text
    _CONTEXT_RUNTIME.record_runtime_event(t.trace, event, details)
    extra = {"task_id": t.trace.task_id} if with_task else {}
    await t.respond("naota-gateway", t.api_model or "?", **extra)


async def _api_write_gate(t):
    """Phase 9 comes first: the message may confirm a write proposed last turn, or ask for a new write. True when
    one of those answered the turn."""
    try:
        confirm = _get_write_path().pending_for(t.sid, t.message)
    except Exception as exc:
        confirm = None
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "write.confirm_lookup_error",
                                              {"error_type": type(exc).__name__})
    if confirm is not None and confirm.action == "execute":
        t.shortcut = True
        t.answer = await _execute_write_confirmation(confirm, t.ws, t.sid, t.trace, t.brain, t.prov,
                                                     t.api_model or "?")
        return True
    try:
        write = await _get_write_path().prepare(
            t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov, t.api_model or "?", t.kind,
            actor_id=t.sid, has_attachments=bool(t.has_files))
    except Exception as exc:
        write = None
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "write.prepare_error", {"error_type": type(exc).__name__})
    if write is None:
        return False
    if write.action == "propose":
        t.shortcut = True
        t.answer, _model = await _execute_write_proposal(write, t.prov, t.api_key, t.api_model, t.reasoning, t.ws,
                                                         t.sid, t.trace)
        return True
    if write.action == "reject":
        await _gateway_refusal(t, write.rejection_message, "write_path.rejected", {
            "reason": write.reason, "model_rounds": 0, "estimated_input_tokens": write.estimated_input_tokens})
        return True
    return False


async def _api_read_plans(t):
    """The read-only canaries in order (orchestrator, read path, fast path); each prepares only when the one before
    does not apply. Any failure falls through to the next, finally to the full turn (spec 23)."""
    orchestrator = readonly = fast = None
    try:
        orchestrator = await _get_readonly_orchestrator().prepare(
            t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov, t.api_model or "?", t.kind,
            actor_id=t.sid, has_attachments=bool(t.has_files))
    except Exception as exc:
        orchestrator = None
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "orchestrator.prepare_error",
                                              {"error_type": type(exc).__name__})
    if orchestrator is not None and orchestrator.action != "not_applicable":
        return orchestrator, None, None
    try:
        readonly = await _get_readonly_path().prepare(
            t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov, t.api_model or "?", t.kind,
            actor_id=t.sid, has_attachments=bool(t.has_files))
    except Exception as exc:
        readonly = None
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "readonly.prepare_error", {"error_type": type(exc).__name__})
    # the fast path capsule has no project block, so a project with rules skips it
    if ((readonly is None or readonly.action == "not_applicable")
            and not _project_has_rules(t.row.get("project_id") or "")):
        try:
            fast = await asyncio.to_thread(
                _FAST_PATH.prepare, t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov,
                t.api_model or "?", t.kind, bool(t.has_files), t.lang.lang_cau_hoi, t.lang.capsule_lang)
        except Exception as exc:
            fast = None
            _CONTEXT_RUNTIME.record_runtime_event(t.trace, "fast_path.prepare_error",
                                                  {"error_type": type(exc).__name__})
    return orchestrator, readonly, fast


async def _api_read_gate(t, orchestrator, readonly, fast):
    """Run whichever read-only canary took the turn. True when one answered it."""
    common = (t.prov, t.api_key, t.api_model, t.reasoning, t.ws, t.sid, t.trace)
    if orchestrator and orchestrator.action == "execute":
        t.shortcut = True
        t.answer, _model = await _execute_readonly_orchestrator(orchestrator, *common)
        return True
    if orchestrator and orchestrator.action == "reject":
        await _gateway_refusal(t, orchestrator.rejection_message, "orchestrator.rejected", {
            "reason": orchestrator.reason, "model_rounds": 0,
            "estimated_input_tokens": orchestrator.estimated_input_tokens,
            "reserved_output_tokens": orchestrator.reserved_output_tokens,
            "estimated_cost_usd": orchestrator.estimated_cost_usd,
        }, with_task=True)
        return True
    if readonly and readonly.action == "execute":
        t.shortcut = True
        t.answer, _model = await _execute_readonly_path(readonly, *common, t.message, t.sid)
        return True
    if readonly and readonly.action == "reject":
        await _gateway_refusal(t, readonly.rejection_message, "readonly_path.rejected", {
            "reason": readonly.reason, "model_rounds": 0,
            "estimated_input_tokens": readonly.estimated_input_tokens,
            "reserved_input_tokens": readonly.reserved_input_tokens,
        })
        return True
    if fast and fast.action == "execute":
        t.shortcut = True
        t.answer, _model = await _execute_fast_path(fast, *common, t.message)
        return True
    if fast and fast.action == "reject":
        await _gateway_refusal(t, fast.rejection_message, "fast_path.rejected", {
            "reason": fast.reason, "model_rounds": 0,
            "estimated_input_tokens": fast.estimated_input_tokens,
            "reserved_input_tokens": fast.reserved_input_tokens,
        })
        return True
    return False


async def _api_context_plan(t):
    """Phase 8: the context planner's plan for an API turn (a small capsule in place of CLAUDE.md)."""
    if t.persona:
        # an assistant's chat always speaks with _agent_chat_prompt: no capsule to build and throw away
        return adaptive_context_runtime.AdaptiveContextPlan("legacy", "persona_agent_chat")
    project = t.row.get("project_id") or ""

    def base(include_memory: bool, include_skills: bool) -> str:
        # The project's INSTRUCTIONS ride along, as on Telegram and the CLI (_nen_goc): they are a behaviour
        # contract, its file list is not. What Naota learnt about the project too: a few distilled lines, exactly
        # what a tight budget should keep (2026-11-13).
        return (build_adaptive_source_prompt(t.brain, include_memory=include_memory, include_skills=include_skills,
                                             routing_overlays=t.kind == "api")
                + (_project_block(project, chi_huong_dan=True) if project else "")
                + _naota_core_block(t.sid or "")
                + channel_context.build_channel_block("dashboard", {"session_id": t.sid},
                                                      telegram_running=bool(_TG_BOT), port=_naota_port(),
                                                      brain_root=_brain_root(t.brain))
                + _khoi_coding(t.row, t.brain)   # the pinned folder and GitHub repos reach API brains too
                + _project_learned_block(project))

    try:
        return await asyncio.to_thread(
            _get_adaptive_context().prepare,
            t.trace, t.message, _brain_root(t.brain), t.sid,
            t.store.get_messages(t.sid), "dashboard", t.prov, t.api_model or "?", t.kind, base,
            # 2026-11-15: the small base has no language block; the capsule carries the pin
            lang="" if t.lang.theo_nguoi_dung else t.lang.lang,
        )
    except Exception as exc:
        return adaptive_context_runtime.AdaptiveContextPlan("legacy", f"prepare_error:{type(exc).__name__}")


async def _api_show_error(t, content):
    """An engine error shown in the chat. A key out of quota rests, so the turn may run on the next one."""
    await t.send({"type": "error", "content": content})
    if not t.answer and aux_engine.cooldown_for(content) == aux_engine.COOLDOWN_QUOTA_S:
        t.limit["quota"] = True
        _note_api_limit(t.mcfg, t.prov, t.api_key, content)


async def _api_full_turn(t):
    """The API/OAuth turn proper: Phase 8 prompt, the turn's images, then the model with the MCP hub. It heals itself
    once when the provider says the request is too big, and retries without an image a model refuses."""
    if t.task_skills is not None:
        await t.task_skills.start(
            t.settings, provider_kind=t.kind, tool_provider=t.prov in _API_TOOL_PROVIDERS,
            hub_enabled=_hub_enabled(), api_key=t.api_key, root=_brain_root(t.brain),
            turn_token=t.turn_token, runtime=_CONTEXT_RUNTIME, trace=t.trace,
            assets_factory=_improvement_write_store,
        )
    plan = await _api_context_plan(t)
    if plan.action == "reject":
        # Falling back to the legacy prompt here would go the wrong way: it sends all of CLAUDE.md and MEMORY.md,
        # bigger still than what was just refused for size, and the provider would answer with a quota error.
        await _gateway_refusal(t, plan.rejection_message, "quota.rejected",
                               {"reason": plan.reason, "path": "context_sources"})
        return
    system = (plan.system_prompt if plan.action == "use" and not t.persona
              else t.legacy_prompt(skill_served=True))
    model = t.api_model or "?"
    identity = (
        f"\n\n[Sự thật hệ thống - TUÂN THỦ tuyệt đối: Bạn đang chạy qua {_api_label(t.prov)}, "
        f"model thực tế là '{model}'. Khi được hỏi bạn là AI/model nào, "
        f"trả lời ĐÚNG tên model này. KHÔNG được tự nhận là model khác.]"
    )
    head = [{"role": "system", "content": system + identity}]
    if plan.action == "use" and plan.state_applied:
        messages = list(head)    # the context compiler already budgeted state and recent turns
    else:
        messages = await compaction.prepare_history(head, t.store, t.sid, await t.saved_history(), t.prov,
                                                    t.api_key, t.api_model, _api_stream)
    # The skills that fit open the message (API engines also score the owner's routing overlays, as their router did).
    skills = await t.skills_head(plan if not t.persona else None, overlays=t.kind == "api")
    messages.append({"role": "user", "content": _with_skills(skills, t.message)})
    # An image the owner dropped or pasted rides along as image input, so the model looks at it as a customer bot's
    # does (naota_describe_image was ChatGPT-only and saw only the brain, while uploads land outside it).
    with_images = False
    if vision_input.supported(t.prov):
        messages, with_images = vision_input.attach_upload_images(messages, mcp_hub._own_upload)
    model, hit = await _api_attempts(t, messages, plan, model, with_images)
    if hit and not t.answer and str(hit.get("remedy") or "") != "shrink":
        # out of quota (not a request too big): that key rests, the next route may take over
        t.limit["quota"] = True
        _note_api_limit(t.mcfg, t.prov, t.api_key, str(hit.get("raw") or ""),
                        3600 if hit.get("remedy") == "wait_long" else 0)
    if hit:
        t.answer = t.answer or _limit_autoshrink_message(t.prov, model, hit)
        await t.send({"type": "error", "content": t.answer})
    t.answer = t.link_files(t.answer)
    await t.respond(t.prov, model)


async def _api_attempts(t, messages, plan, model, with_images):
    """Up to three sends of one API turn. Returns (model that answered, the limit event of the last send or None).

    A second send shrinks the context after a too-large error (once: twice over means size is not the problem). An
    image too BIG for the provider (413, "image too large") gets one smaller copy first, to the same model; only when
    that fails too does the turn go on without it, and only on the first send with no tool run, so nothing is done
    twice."""
    shrunk = False
    hit = None
    for attempt in (1, 2, 3):
        t.answer = ""
        hit = None
        held, tool_ran = [], False
        hold_image_errors = with_images and (attempt == 1 or (attempt == 2 and shrunk))
        stream = await _api_stream_mcp(
            t.prov, t.api_key, t.api_model, messages, t.reasoning, brain=t.brain,
            force_lazy=(plan.action == "use" or attempt > 1),
            # every owner chat gets its work folder and terminal; the chip of the chat sets the level, /plan
            # lowers the turn to suggest
            mode=_muc_quyen_luot_chat(t.row, t.message),
            coding_row=t.row, owner_sid=t.sid,
        )
        async for ev in stream:
            kind = ev["type"]
            if kind == "meta":
                model = ev.get("model") or model
                _CONTEXT_RUNTIME.set_route(t.trace, t.prov, model)
            elif kind == "usage":
                t.tokens_in += int(ev.get("input", 0) or 0)
                usage_store.record(t.prov, model, ev.get("input", 0), ev.get("output", 0))
                _CONTEXT_RUNTIME.record_usage(t.trace, ev.get("input", 0), ev.get("output", 0))
            elif kind == "limit_exceeded":
                hit = ev
            elif kind == "tool_call":
                tool_ran = True
                await t.tool_step(ev, f"⚙ MCP: {ev.get('name', '')}")
            elif kind == "delta":
                # tool-round preview text, shown piece by piece; the answer itself comes in the round's `text`
                if ev.get("content"):
                    await t.send({"type": "stream", "content": ev["content"], "tts": False})
            elif kind == "text":
                t.answer += ev["content"]
                if not ev.get("streamed"):   # already shown through `delta`
                    await t.send({"type": "stream", "content": ev["content"], "tts": False})
            elif kind == "error":
                if hold_image_errors and not t.answer and not tool_ran:
                    held.append(ev)          # maybe the model refused the image: decided below
                elif not hit:
                    await _api_show_error(t, ev["content"])
        # out of quota or the provider down says nothing about the image: no retry for those
        if (held and not t.answer and not tool_ran and not hit
                and aux_engine.cooldown_for(held[0].get("content")) not in (
                    aux_engine.COOLDOWN_QUOTA_S, aux_engine.COOLDOWN_DOWN_S)):
            problem = str(held[0].get('content') or '')
            if not shrunk and vision_input.is_size_error(problem):
                messages, shrunk = vision_input.shrink_images(messages, problem)
                if shrunk:
                    print(f"[chat {t.prov}/{model}] image too large, retrying it smaller: "
                          f"{problem[:200]}", file=sys.stderr)
                    continue
            print(f"[chat {t.prov}/{model}] turn with image failed, retrying without it: "
                  f"{problem[:200]}", file=sys.stderr)
            messages = vision_input.drop_upload_images(messages)
            with_images = False
            continue
        for ev in held:   # not about the image after all: shown as any error is
            if not hit:
                await _api_show_error(t, ev["content"])
        if not hit or attempt >= 2:
            break
        # A retry only helps when the fix is to SHRINK. A daily quota, or a rate limit of unknown direction, would
        # eat the same error again and pretend Naota is working on it.
        if str(hit.get("remedy") or "") not in ("shrink", "wait"):
            break
        # No limit in this error: use the one learnt from the provider's last refusal. A zero target used to drop
        # only the history and leave the system prompt, where the bulk is.
        target = int(hit.get("shrink_to") or 0)
        if target <= 0:
            learnt = limit_learner.learned_token_limit(t.prov, model)
            target = limit_learner.shrink_target(learnt) if learnt else 0
        if target <= 0:
            break
        _CONTEXT_RUNTIME.record_runtime_event(t.trace, "limit.autoshrink", {
            "provider": t.prov, "limit": hit.get("limit", 0), "requested": hit.get("requested", 0),
            "kind": hit.get("kind", ""), "remedy": hit.get("remedy", ""), "shrink_to": target,
        })
        unit = hit.get("kind") or ""
        await t.send({"type": "tool_call", "tool": "naota_autoshrink", "content": localefmt.chu(
            f"⚙ Vượt hạn mức {hit.get('limit', 0):,} "
            f"{_LIMIT_KIND_LABEL.get(unit, 'token')}, "
            f"đang rút gọn ngữ cảnh xuống {target:,} token rồi thử lại...",
            f"⚙ Over the {hit.get('limit', 0):,} "
            f"{_LIMIT_KIND_LABEL_EN.get(unit, 'token')} limit, "
            f"shrinking the context to {target:,} tokens and retrying...")})
        messages = _shrink_messages(messages, target)
    return model, hit


async def _turn_lane_api(t):
    """An API key or an OAuth provider. An assistant's chat (agent:<slug>) skips every canary: they answer with
    their own prompts, which would drop the assistant's character, so it goes straight to the full turn."""
    canaries = t.kind == "api" and t.api_key and not t.persona
    if canaries and await _api_write_gate(t):
        return
    if canaries and await _api_read_gate(t, *await _api_read_plans(t)):
        return
    await _api_full_turn(t)


class _ClaudeRun:
    """What the calls of one Claude Code turn add up to."""

    def __init__(self, model):
        self.model = model
        self.streamed = ""       # streamed text, the answer when the stream breaks before `final`
        self.thread_id = None
        self.cost = None
        self.failed = False      # the engine reported an error (already shown)
        self.touched = []        # paths picked out of tool arguments (Write/Edit/Bash...)
        self.started = time.time()


async def _consume_claude(t, run, prompt, quiet_resume=False):
    """One `claude` call, its events turned into frames. True when the old thread is gone (resume failed)."""
    cli = t.cli
    lost = False
    request_input = 0
    await asyncio.to_thread(t.store.clear_last_context_input_tokens, t.sid, "claude-code")
    async for event in claude_warm.query(cli, prompt, t.sid):
        etype = event["type"]
        if etype == "request_context":
            request_input = event.get("input_tokens", 0)
            continue
        if etype == "warm":
            t.note_warm(event)
            continue
        t.note_first_output("claude-code", t.timing.get("warm"))
        if etype in ("tool_call", "tool_result"):
            _resonance_note_write(t.sid, t.user_mid, t.brain, event)
            if etype == "tool_call":
                await asyncio.to_thread(_auto_learning_note_tool, t.brain, t.sid, event)
        elif etype in ("final", "error"):
            _engine_outcome_note(t.sid, event)
        if etype == "tool_call":
            await t.tool_step(event)
            # anything that looks like a path in the tool's arguments; "exists and just changed" is checked later
            try:
                run.touched.extend(channel_context.candidate_paths_from_tool(event.get("input") or {}))
            except Exception:
                pass
        elif etype == "tool_result":
            await t.send({"type": "tool_result", "content": event["content"][:200]})
        elif etype == "text":
            run.streamed += event["content"]
            await t.send({"type": "stream", "content": event["content"]})
        elif etype == "final":
            await _claude_final(t, run, event, request_input)
        elif etype == "error":
            if event.get("thread_full"):
                # the stored id is the full thread's; a turn not rerun below must not leave it for the next message
                # to resume (claude_thread_full.after_tools)
                await asyncio.to_thread(t.store.clear_cli_session_id, t.sid)
            if event.get("resume_failed"):
                lost = True
                if quiet_resume:
                    continue      # rebuilt right below, no error sentence
            run.failed = True
            # Claude Code prints its out-of-plan sentence raw (sometimes as "...reached|<epoch>"): turned into words
            # first; the end of the turn saves it and schedules the rerun (t.limit).
            await t.ws.send_text(t.limit_frame(event.get("content") or "", "claude-code", run.model))
    return lost


async def _claude_final(t, run, event, request_input):
    cli = t.cli
    t.answer = event.get("content") or t.answer
    run.thread_id = event.get("session_id")
    run.cost = event.get("cost_usd")
    if run.thread_id:
        t.store.set_cli_session_id(t.sid, run.thread_id)
        if request_input > 0 and not event.get("is_error") and not event.get("resume_failed"):
            await asyncio.to_thread(t.store.set_last_context_input_tokens, t.sid, request_input, "claude-code")
        # this chat may stay warm across a short break (off by default)
        try:
            if claude_auth.on_plan():
                cli.session_id = run.thread_id
                _KEEPWARM.note_turn(t.sid, cli, int(event.get("tokens_in", 0) or 0))
        except Exception:
            pass
    t.tokens_in += int(event.get("tokens_in", 0) or 0)
    t.tokens_cached += int(event.get("tokens_cache_read", 0) or 0)
    usage_store.record("cli", run.model, event.get("tokens_in", 0), event.get("tokens_out", 0),
                       event.get("cost_usd") or 0)
    _CONTEXT_RUNTIME.record_usage(t.trace, event.get("tokens_in", 0), event.get("tokens_out", 0))


async def _claude_check_thread(t):
    """Stop resuming a Claude Code thread that grew too big, or whose cache went cold."""
    cli = t.cli
    used = compaction.subscription_context_tokens(t.row, "claude-code")
    measured = t.row.get("last_context_provider") == "claude-code"
    too_long = bool(cli.session_id) and t.thread_full(used)
    # the cold-cache rule (compaction.cold_cache_rotates), on a MEASURED thread size only
    if (cli.session_id and not too_long and measured
            and await _cold_cache_rotate(t.ws, t.store, t.sid, t.trace, "claude-code", used, t.row, True)):
        cli.session_id = None
        t.timing["rotated"] = True
    if too_long:
        cli.session_id = None
        t.timing["rotated"] = True
        await t.thread_rotated(
            "claude-code", used, basis="last_request" if measured else "turn_total",
            notice=("⚙ Mạch hội thoại đã dài "
                    f"({used:,} token), "
                    "Naota mở mạch mới.",
                    "⚙ The conversation thread got long "
                    f"({used:,} tokens), "
                    "Naota started a new one."))


async def _turn_lane_claude(t):
    """PROVIDER anthropic-cli - the last stop of every route: Claude Code with the full MCP hub, skills and session.

    Only a Claude Code model may reach the `claude` binary. An API provider that cannot run (no key, no Ollama
    address) lands here carrying its own model name, and `claude --model qwen3:4b-instruct` fails; falling back to
    the default brain is on purpose, so the model falls back with it."""
    cli = t.cli
    cli.model = (t.api_model if t.prov == "anthropic-cli" else "") or t.mcfg.get("claude_model") or None
    # the Claude account that should run now (only here: other engines never touch it)
    t.accounts["anthropic-cli"] = _plan_account_apply(cli, "anthropic-cli", t.mcfg)
    # Same rule as Codex: past the limit the thread is not resumed. Claude Code keeps its own transcript, so the last
    # turn's input is the only sign Naota has.
    await _claude_check_thread(t)
    # The stable prompt is for plain chats; an agent DM keeps its own prompt with its own clock and session lines.
    stable = not t.persona
    instructions, plan = await t.subscription_prompt(
        "cli", cli.model or t.mcfg.get("claude_model") or "mặc định", t.kind, stable=stable)
    cli.system_prompt = instructions
    # `full` for every chat as always; a coding chat follows the level chip of its page, where it is chosen
    _apply_mcp(cli, mode=_muc_quyen_luot_chat(t.row, t.message), brain=t.brain)   # MCP that Naota manages
    run = _ClaudeRun(cli.model or t.mcfg.get("claude_model") or "mặc định")
    if stable:
        prompt = _cli_do_sau(cli, t.reasoning, t.message)
        facts = _turn_facts_header(t.brain, t.sid or "", t.lang.lang, first=not cli.session_id)
        prompt, instructions = _with_turn_context(cli, plan, prompt, instructions)   # #1329
        prompt = _with_skills(await t.skills_head(plan), prompt)   # every turn of a thread
        prompt = _with_skills(facts, prompt, "\n")
    else:
        prompt = _gio_luot_noi_mach(cli, _cli_do_sau(cli, t.reasoning, t.message), t.lang.lang)
    _cli_fast(cli)
    _cli_chrome(cli)
    if not cli.session_id:
        # No thread means the engine knows nothing of the chat, so it starts from the saved transcript (as Codex
        # does). That covers more than a rotation: the shortcut cleared the link, the last turn broke before `final`,
        # or an update lost the rollout. Without it Naota forgot the chat mid-way ("so sánh gì?"). A really new chat
        # has no history, and bootstrap_prompt then returns the prompt unchanged.
        prompt = compaction.bootstrap_prompt(await t.saved_history(), prompt,
                                             summary=t.row.get("compact_summary") or "")
    _CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions}, {"role": "user", "content": prompt}],
        provider="cli", model=run.model)
    run.started = time.time()
    had_thread = bool(cli.session_id)
    lost = await _consume_claude(t, run, prompt, quiet_resume=had_thread)
    if had_thread and lost and not (t.answer or run.streamed):
        # The old thread is gone (work folder changed, or an update cleared the transcript). Keep the context:
        # rebuild from the saved chat and run again; the next turn resumes the new thread.
        await t.send({"type": "system", "content": localefmt.chu(
            "Phiên Claude cũ không dùng tiếp được (mất hoặc đã đầy) - Naota đang khôi phục ngữ cảnh "
            "từ lịch sử đã lưu.",
            "The old Claude session cannot go on (lost or full) - Naota is restoring "
            "the context from saved history.")})
        cli.session_id = None
        t.timing["lost"] = True
        await _consume_claude(t, run, compaction.bootstrap_prompt(
            await t.saved_history(), prompt, summary=t.row.get("compact_summary") or ""))
    if not (t.answer or run.streamed) and run.thread_id and not run.failed and not t.limit.get("notice"):
        # Claude Code closed the turn cleanly without one word (seen: a plain question answered with "(không có nội
        # dung trả về)"); the model sometimes stops after thinking. Ask once more in the same thread, which holds
        # the question and whatever this turn did, rather than leave an empty bubble.
        print(f"[claude] {t.sid}: turn ended with no text, asking once more", file=sys.stderr)
        cli.session_id = run.thread_id
        await _consume_claude(t, run, EMPTY_ANSWER_NUDGE)
    # The response frame goes out AFTER the stream: a stream that broke before `final` still answers with what came.
    t.answer = t.answer or run.streamed
    plain_model = cli.model or t.mcfg.get("claude_model") or ""
    if t.answer and _het_luot_ap_dao(t.answer) and _subscription_limit_event(t.answer, "claude-code")[0]:
        # The out-of-plan sentence often comes as the ANSWER ("Claude AI usage limit reached|<epoch>", "You've hit
        # your session limit · resets 12pm"). It is turned into the limit card, the end of the turn saves the notice
        # and the rerun, and it is never stored as an answer. The detector wants it to fill the whole output, so an
        # article quoting it is safe.
        await t.ws.send_text(t.limit_frame(t.answer, "claude-code", plain_model))
        t.answer = ""
    elif t.answer and not t.ws.acted and _signin_lost_text("anthropic-cli", t.answer, answer=True):
        # 2026-11-12: "Not logged in · Please run /login" comes as the ANSWER too. The card is marked signed out and
        # the turn may run on the next route. `_ModelText`: an answer never says the provider locked the account.
        await t.ws.send_text(t.limit_frame(_ModelText(t.answer), "claude-code", plain_model))
        t.answer = ""
    # file links in a form the chat opens, preferring files written this turn
    try:
        root = _brain_root(t.brain)
        t.answer = t.link_files(t.answer, _files_vua_ghi(root, run.touched, run.started))
    except Exception as exc:
        print(f"[link file] {type(exc).__name__}: {exc}", file=sys.stderr)
    await t.send({"type": "response", "content": t.answer, "session_id": t.sid, "cli_session_id": run.thread_id,
                  "cost_usd": run.cost, "engine": "cli", "model": run.model, **t.usage_fields()})


async def _turn_run_engine(t):
    """The schedule shortcut, the plan shortcut, else the lane of the route's engine."""
    action = await _schedule_cancel_action(t.message, t.brain)
    # The plan shortcut replaces a lane rather than running inside one, so it is decided before the lanes.
    fast_plan = None if action else await _turn_subscription_fast_plan(t)
    if action:
        await _turn_schedule_reply(t, action)
        return
    if fast_plan is not None:
        await _turn_subscription_shortcut(t, fast_plan)
        if t.shortcut:
            return
    if t.prov == "grok-cli":
        await _turn_lane_grok(t)
    elif t.prov == "antigravity-cli":
        await _turn_lane_antigravity(t)
    elif t.prov == "openai-oauth":
        await _turn_lane_codex(t)
    elif (t.kind == "api" and t.api_key) or t.kind == "oauth":
        await _turn_lane_api(t)
    else:
        await _turn_lane_claude(t)


def _turn_reroute(t):
    """(spec 6.4) Out of quota, or signed out (2026-11-12), before a single word or tool: the same turn runs again at
    once on the next route (next account of the card, then the next card). Nothing of this run is kept or shown."""
    if not (t.limit.get("quota") or t.limit.get("signin")) or t.hops_left <= 0 or not t.ws.untouched():
        return None
    if t.answer and not (t.kind == "api" and not t.ws.said.strip()):
        return None
    nxt = _chat_next_route(t.mcfg, t.prov, t.api_key if t.kind == "api" else "", t.tried,
                           failed_account=t.accounts.get(t.prov),
                           reason="quota" if t.limit.get("quota") else "signin")
    if not nxt:
        return None
    t.ws.drop()
    _CONTEXT_RUNTIME.record_runtime_event(t.trace, "routing.reroute", {"from": t.prov, "to": nxt["route"][0]})
    rerun = _RerouteText("")
    rerun.reroute = nxt
    return rerun


async def _turn_park_for_reset(t):
    """Out of plan with no answer at all: the notice is stored in the chat (straight into the store, not through
    _persist_turn: an error line does not belong in the Memory log or the learning queue) and the same turn is
    scheduled to run again when the plan resets. A partial answer stays as an ordinary turn."""
    if not t.limit.get("notice") or t.answer:
        return
    notice, lim = t.limit["notice"], t.limit["limit"]
    _persist_limit_notice(t.store, t.sid, t.message, notice)
    auto = bool((t.settings.get("dashboard") or {}).get("auto_resume", True))
    item = limit_resume.REGISTRY.schedule(
        t.sid, float(getattr(lim, "reset_epoch", 0) or 0),
        lambda attempt, _n=notice: t.start_resumed(t.sid, t.message, t.brain, attempt, _n,
                                                   user_mid=t.user_mid, user_text=t.user_text),
        engine=getattr(lim, "engine", ""), notice=notice,
        scope=getattr(lim, "scope", ""), attempt=int(t.resume_attempt or 0),
        auto_default=auto)
    await t.send({"type": "resume", "state": "scheduled" if item.auto else "off", **item.payload()})


async def _turn_agent_epilogue(t, reaction):
    """An assistant's chat: NAOTA_LESSON lines go to the ASSISTANT's memory and its run log, before the turn is saved
    as any chat turn. When that changed the text, the lanes had already sent the raw answer, so one more response
    frame replaces it (`replace`; `tts: false` so the voice does not start over)."""
    raw = t.answer
    t.answer = _ket_luot_agent(t.brain, t.persona[1], t.message, t.answer, conv_sid=t.sid, react_out=reaction)
    if t.answer == raw:
        return
    # An empty `replace` (an emoji with no words) removes the bubble instead of falling back to the raw text.
    await t.send({"type": "response", "content": t.answer, "session_id": t.sid, "tts": False, "replace": True,
                  **t.usage_fields()})


async def _turn_receipts(t):
    """The lines pushed under a saved answer: what memory changed, what got created, project match, background work
    taken over, empty promises and dead file links. Each one may fail on its own."""
    try:
        diff = await asyncio.to_thread(memory_receipt.facts_diff, t.mem_before, _brain_memory_dir(t.brain), t.sid)
        if diff:
            await push_to_chat(t.sid, memory_receipt.receipt_text(diff),
                               nho=memory_receipt.receipt_block(diff, _brain_key(t.brain)))
        elif (memory_receipt.detect_claim(t.answer)
              and not await asyncio.to_thread(memory_receipt.changed, t.mem_before, _brain_memory_dir(t.brain))):
            # it said it remembered, but nothing changed: one line of fact
            await push_to_chat(t.sid, memory_receipt.claim_note())
    except Exception as exc:  # noqa: BLE001
        print(f"[memory receipt] {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        # only what THIS chat made; a loop or order flow running meanwhile is not its own
        made = await asyncio.to_thread(change_receipt.diff, t.caps_before, _brain_root(t.brain),
                                       f"{WEB_CHAT_PREFIX}{t.sid}")
        # An assistant made this turn without a model gets one that fits; the receipt line names it.
        for entry in made or []:
            if entry.get("kind") != "agent" or entry.get("act") != "new":
                continue
            picked = await asyncio.to_thread(_apply_auto_agent_model,
                                             _brain_root(t.brain) / "agents" / f"{entry['id']}.md")
            if picked.get("model"):
                entry["title"] = f"{entry.get('title') or entry['id']} · {picked['model']}"
        # No line in a partner's own chat: nobody undoes from there, and the work that made a schedule reports it
        # in its own chat. The model pick above still runs.
        if made and not t.agent_chat:
            await push_to_chat(t.sid, change_receipt.receipt_text(made),
                               nho=change_receipt.receipt_block(made, _brain_key(t.brain)))
    except Exception as exc:  # noqa: BLE001
        print(f"[change receipt] {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        # "Tự xếp chat vào dự án": a chat in no project goes into the one it clearly belongs to (Undo), or gets one
        # "may belong to" line with a button
        import project_match
        matched = await asyncio.to_thread(project_match.after_turn, t.store, _project_brain_root(t.brain),
                                          _same_project_brain, t.sid)
        if matched:
            await push_to_chat(t.sid, project_match.receipt_text(matched),
                               nho=project_match.receipt_block(matched, _brain_key(t.brain)))
    except Exception as exc:  # noqa: BLE001
        print(f"[project match] {type(exc).__name__}: {exc}", file=sys.stderr)
    # A background command the engine left (render, build...) is taken over and announced. This runs before the
    # empty-promise check: with real work behind it, "xong em gửi" is no longer an empty promise.
    try:
        adopted = await _nhan_nuoi_tien_trinh(t.tag, t.brain, WEB_CHAT_PREFIX + t.sid, t.answer,
                                              do_sau=_DO_SAU_NOI_TIEP.pop(t.sid, 0))
        if adopted:
            await push_to_chat(t.sid, adopted)
    except Exception as exc:
        print(f"[tien trinh nen] {type(exc).__name__}: {exc}", file=sys.stderr)
    # "xong em báo" with nothing running behind it: said right under the answer as its own bubble (the model's words
    # stay; push_to_chat stores it first, so F5 keeps it)
    try:
        warning = await _canh_bao_hua_suong(t.brain, WEB_CHAT_PREFIX + t.sid, t.answer, t.trace)
        if warning:
            await push_to_chat(t.sid, warning)
    except Exception as exc:
        print(f"[hua suong] {type(exc).__name__}: {exc}", file=sys.stderr)
    # a file link that points nowhere gets a line of its own, the same way
    try:
        missing = _missing_file_links(_brain_root(t.brain), t.answer)
        if missing:
            await push_to_chat(t.sid, _missing_file_links_note(missing))
    except Exception as exc:
        print(f"[link file] {type(exc).__name__}: {exc}", file=sys.stderr)


async def _turn_after_answer(t, reaction):
    """The answer is saved (store, title, Memory log, learning queue: the same path as Telegram, _persist_turn),
    then everything that hangs off a saved answer."""
    answer_mid = await _persist_turn(t.store, t.sid, t.brain, t.message, t.answer,
                                     turn_started=(t.mem_before or {}).get("t0") or 0)
    if reaction and t.agent_chat:
        await _dm_agent_react(t.store, t.sid, t.brain, t.persona[1], t.user_mid, answer_mid, reaction[0])
    # Two weeks of real turns showed 38% of Claude turns cold because Naota had just rotated the thread, so the
    # process kept for the old one never matched. The answer is saved, so the next turn's rule can be read now: when
    # it will rotate, the idle process is swapped for one opened ahead on a new thread (same slot, no extra RAM).
    try:
        row = await asyncio.to_thread(t.store.get_session, t.sid) or {}
        if t.prov == "anthropic-cli" and compaction.next_turn_rotates(
                compaction.subscription_context_tokens(row, "claude-code"), row.get("msg_count"),
                row.get("thread_rotated_msg")):
            await claude_warm.prepare_new_thread(t.sid)
    except Exception as exc:  # noqa: BLE001 - a missed head start only costs the seconds it would save
        print(f"[warm new thread] {type(exc).__name__}: {exc}", file=sys.stderr)
    if not t.limit.get("quota"):
        # The plan just answered, so an older "ran out" mark on the ring goes (or stays on another model only, when
        # it was that model's refusal). Claude Code reports its meter only when the limit state changes.
        try:
            import plan_limits
            answered = t.api_model or (t.mcfg.get("claude_model") if t.prov == "anthropic-cli" else "")
            await asyncio.to_thread(plan_limits.lift_het, t.prov, str(answered or ""), t.wall0)
        except Exception as exc:  # noqa: BLE001 - a meter must never break a turn
            print(f"[plan limits] lift: {type(exc).__name__}: {exc}", file=sys.stderr)
    if t.limit.get("quota") and not t.ws.untouched():
        # Out of quota half-way (words written or tools run): the turn stops where it is and never reruns by itself
        # (a tool may have sent or posted something). A "Run again" card reruns the question on a route with quota
        # now, replacing this half answer.
        try:
            last = (await asyncio.to_thread(t.store.get_messages, t.sid) or [{}])[-1]
            half = (last.get("content") or "") if last.get("role") == "assistant" else ""
            item = limit_resume.REGISTRY.schedule(
                t.sid, 0,
                lambda attempt, _n=half: t.start_resumed(t.sid, t.message, t.brain, attempt, _n,
                                                          user_mid=t.user_mid, user_text=t.user_text),
                engine=_NHA_SANG_ENGINE.get(t.prov, t.prov),
                attempt=int(t.resume_attempt or 0), auto_default=False, partial=True)
            await t.send({"type": "resume", "state": "off", **item.payload()})
        except Exception as exc:  # noqa: BLE001
            print(f"[limit resume] half answer: {type(exc).__name__}: {exc}", file=sys.stderr)
    await _turn_receipts(t)
    # Older history about to leave the window is summarized in the background (API engines only: a CLI keeps its
    # own context). A failure here never touches the turn; the next turn still trims as a fallback.
    if (not t.shortcut and t.kind == "api" and t.api_key
            and t.prov in ("openrouter", "openai", "anthropic-api", "gemini", "groq", "deepseek")):
        try:
            asyncio.create_task(fast_mode.normal(compaction.maybe_compact(
                t.store, t.sid, t.prov, t.api_key, t.api_model, _api_stream)))
        except Exception as exc:
            print(f"[compact hook] {exc}", file=sys.stderr)


async def _turn_wrap_up(t):
    """Everything after the engine: token count, reroute, limit card, the assistant epilogue, saving."""
    # The turn's input tokens: for a plan engine the only sign of how big its own thread has grown, read by the next
    # turn to decide on a new thread. Written only when measured: a failed turn's 0 would look like a fresh thread.
    if t.tokens_in > 0:
        try:
            await asyncio.to_thread(t.store.set_last_input_tokens, t.sid, t.tokens_in)
        except Exception as exc:
            print(f"[last_input_tokens] {type(exc).__name__}: {exc}", file=sys.stderr)
    rerun = _turn_reroute(t)
    if rerun is not None:
        return rerun
    await t.ws.flush()
    await _turn_park_for_reset(t)
    reaction = []   # the emoji the assistant puts on the owner's message (NAOTA_REACT)
    if t.agent_chat:
        await _turn_agent_epilogue(t, reaction)
    if t.answer:
        await _turn_after_answer(t, reaction)
    elif reaction and t.agent_chat:
        # only the emoji, no words (a person may just react to a message): put it, nothing to save
        await _dm_agent_react(t.store, t.sid, t.brain, t.persona[1], t.user_mid, 0, reaction[0])
    return t.answer


async def _run_chat_turn(t):
    """One owner turn of the web chat, from the first snapshot to the saved answer. Returns the answer, "" when the
    turn could not run, or a _RerouteText when it must run again on the next route."""
    await _turn_take_snapshots(t)
    t.settings = cfgmod.read_settings()
    t.mcfg = t.settings.get("model", {})
    t.wall0 = time.time()   # a refusal older than this goes once the turn answers
    if not await _turn_pick_route(t):
        return ""
    # cwd = the BRAIN (except a Coding-page chat: its repo or worktree, see _cwd_luot_chat), as every other engine
    # and every workflow already did. A model writing "bai-viet/x.md" under the app folder lost it at the next
    # rebuild and its chat links pointed nowhere. Claude Code keeps transcripts per cwd, so each repo has its own
    # thread; a thread that misses after a cwd change is rebuilt from the session store (`resume_failed`).
    t.cli = claude_engine(system_prompt=SYSTEM_PROMPT, cwd=_cwd_luot_chat(t.row, t.brain), tag=t.tag)
    t.cli.session_id = t.row.get("cli_session_id") or None    # --resume this chat's own thread
    t.ws.can_hold = t.hops_left > 0      # hold a quota error back while another route may take over
    await t.send({"type": "status", "content": localefmt.chu("Naota đang suy nghĩ...", "Naota is thinking...")})
    if t.agent_chat:
        # T3 J (7.4): a new owner message in the private chat clears this assistant's "waiting for the owner"
        _judge_dm_owner_message(t.brain, t.persona[1], t.sid)
    await _turn_run_engine(t)
    return await _turn_wrap_up(t)


def _chat_greeting(conn_tag):
    """First frame a chat page gets on connect: its stop tag, what the server speaks, which turns are running now,
    and which turns wait for a plan to reopen (so a reloaded page can redraw the "runs again by itself" card)."""
    return {
        "type": "hello",
        "stop_tag": conn_tag,
        "capabilities": ["adaptive_voice_v1"],
        "running": _CHAT_RUNTIME.snapshot(),
        "resumes": limit_resume.REGISTRY.snapshot(),
    }


async def _chat_report_failure(send_client, payload, exc):
    """A frame from a chat page raised inside the receive loop. The stack goes to the server log; the page hears
    back so it does not hang: a typed message is acked as rejected (no resend), and a message that never started
    a turn ends with the reason on screen."""
    import traceback
    action = str(payload.get("action") or "chat")[:30]
    print(f"[chat socket] action={action!r} failed: "
          f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}", file=sys.stderr, flush=True)
    sid = str(payload.get("session_id") or "")
    client_mid = str(payload.get("client_msg_id") or "").strip()[:64]
    if sid and client_mid:
        await send_client({"type": "chat_ack", "session_id": sid, "client_msg_id": client_mid,
                           "dup": False, "rejected": True})
    if not (sid and payload.get("message")) or _CHAT_RUNTIME.get_job(sid):
        return
    kind = type(exc).__name__
    await send_client({"type": "error", "session_id": sid, "content": localefmt.chu(
        f"Máy chủ gặp lỗi khi nhận tin này ({kind}), Naota chưa chạy nó. Gửi lại sau ít phút, "
        "nếu vẫn lỗi thì báo nhà phát triển kèm nhật ký máy chủ.",
        f"The server hit an error taking this message ({kind}), Naota did not run it. Send it "
        "again in a few minutes, and report it with the server log if it keeps failing.")})
    await send_client({"type": "turn_done", "session_id": sid})


async def _chat_socket(ws):
    """The receive loop of the chat box, for one connection.

    It lives outside `websocket_endpoint` so the server can call it too: Naota Gate (`chat_bridge`)
    feeds a message from ChatGPT or Claude through a virtual connection on this same path, and that
    turn then behaves like one the owner typed (text streams to every tab, Stop works, the turn is
    stored and logged for learning). Sign-in is checked by the endpoint, so only code inside this
    process can reach this function directly."""
    # A connection only listens. The job of a turn belongs to _CHAT_RUNTIME, so closing or reloading
    # the tab leaves it running, and the next connection gets a snapshot to watch or stop it.
    conn_tag = f"chat:{uuid.uuid4().hex[:8]}"
    client_id = uuid.uuid4().hex
    _real_ws = ws  # the socket itself; turns write through frames that carry their session_id
    store = get_store()

    # Chats run side by side: every turn is a background task with an engine of its own, so the
    # receive loop is never blocked and two chats can answer at once. Each frame names its
    # session_id so the page files it under the right chat, and opening a new chat leaves the
    # running turn alone (it finishes and stores itself).
    send_lock = asyncio.Lock()  # several turns share this socket: one writer at a time

    async def send_client(obj):
        async with send_lock:
            try:
                await _real_ws.send_text(json.dumps(obj))
            except Exception:
                pass

    def _drop_client():
        # Sends to this page stayed stuck for chat_runtime.STUCK_S and the runtime let it go.
        # Closing the socket makes the page connect again and catch up from `hello`.
        asyncio.ensure_future(_real_ws.close(code=1011))

    _CHAT_RUNTIME.add_client(client_id, send_client, _drop_client)
    await send_client(_chat_greeting(conn_tag))

    async def send_raw(obj):
        await _CHAT_RUNTIME.publish(voice_turn_protocol.frame(obj))

    async def _message_failed(payload, exc):
        await _chat_report_failure(send_client, payload, exc)

    try:

        async def _do_turn(
            conv_sid,
            user_message,
            brain,
            turn_tag,
            runtime_trace=None,
            has_attachments=False,
            resume_attempt=0,
            user_mid=0,
            user_text=None,
            _task_skills=None,
            _turn_token=None,
            _route=None,
            _tried=(),
            _hops_left=0,
            effort="",
        ):
            """One engine run of a turn (_run_chat_turn). `effort` is a level for this turn only,
            over the card's own (Naota Gate asked for it). `_route`, `_tried` and `_hops_left` come
            from run_turn running the turn again on the next route after an early quota error
            (_chat_next_route); 0 hops left means no more handing over."""
            turn = _ChatTurn(
                _TurnFrames(conv_sid, runtime_trace),
                store,
                conv_sid,
                brain,
                user_message,
                turn_tag,
                runtime_trace,
                has_files=has_attachments,
                resume_attempt=resume_attempt,
                user_mid=user_mid,
                user_text=user_text,
                task_skills=_task_skills,
                turn_token=_turn_token,
                route=_route,
                tried=_tried,
                hops_left=_hops_left,
                effort=effort,
                start_resumed=_start_resumed_turn,
            )
            return await _run_chat_turn(turn)

        async def run_turn(
            conv_sid,
            user_message,
            brain,
            turn_tag,
            runtime_trace=None,
            has_attachments=False,
            resume_attempt=0,
            goc_chat="",
            user_mid=0,
            user_text=None,
            effort="",
        ):
            """One chat turn of the dashboard, from the first frame to `turn_done`.

            Order of work: bind the trace and who is speaking, put recalled context in front of the
            engine's message, run the engine (again on the next route, at most 3 times, when a route
            ran out of quota before writing anything), then close the turn the same way on every
            exit: success, Stop or error. Tests exec this body alone with stub globals, so it only
            reaches names they provide; anything else is imported locally or sits behind a try."""

            def log_failure(tag, exc):
                import sys as _sys

                print(f"[{tag}] {type(exc).__name__}: {exc}", file=_sys.stderr)

            def turn_frame(kind, **body):
                # every frame of this turn names its chat and carries the trace fields
                return {
                    "type": kind,
                    **body,
                    "session_id": conv_sid,
                    **context_runtime.event_fields(runtime_trace),
                }

            trace_binding = context_runtime.bind_trace(runtime_trace)
            # Identity of the turn for the tools it calls: the owner, on the dashboard, in this
            # chat, about this message (A1). The chat's assistant is resolved by the host, and its
            # authority order is captured right here, so a grant made after this point never reaches
            # this turn, not even on its first goal (A4). A read error yields -1, which closes.
            agent_card = _resonance_turn_agent(conv_sid, brain, store.get_session)
            card_meta = agent_card or {}
            identity = turn_context.make(
                "dashboard",
                chat_id=conv_sid,
                la_chu=True,
                session_id=conv_sid,
                message_id=user_mid,
                agent=agent_card,
                authority_seq=card_meta.get("authority_seq"),
                provider=card_meta.get("provider") or "",
            )
            # Partners-page assistant of this chat ("" elsewhere), for naota_schedule. Added as an
            # extra key, the way chatbot turns add `bot_id`, because turn_context.py itself is
            # pinned by the native profile evidence.
            identity["assistant"] = _session_assistant(conv_sid, brain, store.get_session)
            identity_binding = turn_context.bind(identity)
            # What the person actually wrote: the prompt may carry host notes (a heard-speech note,
            # a workflow block) and the UI context block, and grounding must never quote those as
            # the person's words.
            if user_text is None:
                user_text = nghe_sua.split_ui_context(user_message)[1]
            # Context added in front of the ENGINE's message only; the stored message, the title and
            # the log keep the person's own words. First lines from the owner's other chats that
            # look related (chat_recall.py)...
            try:
                recall_on = (cfgmod.read_settings().get("recall") or {}).get("enabled", True)
                if recall_on:
                    chat_row = await asyncio.to_thread(store.get_session, conv_sid) or {}
                    if chat_recall.allowed_channel(chat_row.get("channel")):
                        related = await asyncio.to_thread(
                            chat_recall.recall,
                            store,
                            user_text,
                            brain=_brain_keys(brain),
                            current_sid=conv_sid,
                        )
                        if related:
                            user_message = chat_recall.block(related) + user_message
            except Exception as exc:  # noqa: BLE001 - recall only helps; it never fails a turn
                log_failure("recall", exc)
            # ...then, in a chat with an assistant, the passages of that assistant's memory matching
            # this message (agent_recall.py), imported here because the exec'd copies of this body
            # have no such global.
            try:
                import agent_recall as _assistant_memory

                memory_block = await _assistant_memory.turn_block(store, conv_sid, brain, user_text)
                if memory_block:
                    user_message = memory_block + user_message
            except Exception as exc:  # noqa: BLE001
                log_failure("agent recall", exc)
            started_at = time.time()
            # The register of running turns (luot_dang_chay.py): work this turn hands out without a
            # chat_id still reports back to this chat, and naota_goal learns which message (id 0
            # makes it refuse a goal).
            running_entry = luot_dang_chay.bat_dau(f"{WEB_CHAT_PREFIX}{conv_sid}",
                                                   _brain_root(brain),
                                                   user_text=user_text, msg_id=user_mid)
            # Messages the owner sends from now on are delivered to this turn (steer_inbox.py).
            inbox_ticket = steer_inbox.INBOX.open(conv_sid, turn_tag)
            _engine_outcome_reset(conv_sid)
            from improvement_task_skill_turn import TaskSkillTurn as _TaskSkillScope

            skill_scope = _TaskSkillScope()

            async def engine_pass(route=None, tried=(), hops_left=3):
                return await _do_turn(
                    conv_sid,
                    user_message,
                    brain,
                    turn_tag,
                    runtime_trace,
                    has_attachments,
                    resume_attempt=resume_attempt,
                    user_mid=user_mid,
                    user_text=user_text,
                    _task_skills=skill_scope,
                    _turn_token=identity_binding,
                    _route=route,
                    _tried=tried,
                    _hops_left=hops_left,
                    effort=effort,
                )

            try:
                answer = await engine_pass()
                # Quota ran out on this route before a word or a tool came out: the same turn goes
                # to the next route, after one line saying why (spec 6.4). The engine hands over no
                # more once 3 hops are used.
                hops_used = 0
                while True:
                    detour = getattr(answer, "reroute", None)
                    if not detour:
                        break
                    hops_used += 1
                    _engine_outcome_reset(conv_sid)
                    skill_scope.close()  # each engine run owns one task-skill scope
                    skill_scope = _TaskSkillScope()
                    await send_raw(turn_frame("reroute", content=detour["status"]))
                    answer = await engine_pass(detour["route"], detour["tried"], 3 - hops_used)
                _resonance_after_turn(conv_sid, brain, user_mid, started_at, runtime_trace)
                # A turn that ran long (it waited on a render, or followed up a background job)
                # rings the bell.
                try:
                    await _bao_luot_dai_xong(conv_sid, brain, turn_tag, user_message,
                                             answer if isinstance(answer, str) else "",
                                             time.time() - started_at)
                except Exception as exc:  # noqa: BLE001 - a missed bell is never a failed turn
                    log_failure("long turn notice", exc)
                # An assistant chat opened by a "/" command in the main chat: the answer goes back
                # to that chat, with a link to reopen this conversation (the workflow rule).
                if goc_chat:
                    persona = workflow_chat.persona_cua_phien(
                        await asyncio.to_thread(store.get_session, conv_sid) or {}
                    )
                    if persona:
                        try:
                            await _bao_ve_khung_goc(
                                goc_chat, brain, persona[0], persona[1], conv_sid, answer or ""
                            )
                        except Exception as exc:
                            log_failure("bao khung goc", exc)
                _record_quality_shadow(runtime_trace, user_message, answer or "", "dashboard")
                had_error = bool(runtime_trace and runtime_trace.had_error)
                _CONTEXT_RUNTIME.finish(
                    runtime_trace, "COMPLETED_WITH_ERROR" if had_error else "COMPLETED"
                )
            except asyncio.CancelledError:
                _engine_outcome_turn(conv_sid, "cancelled")
                _CONTEXT_RUNTIME.finish(runtime_trace, "CANCELLED", "cancelled")
                await send_raw(
                    turn_frame(
                        "system", content=localefmt.chu("Đã dừng lượt này.", "Stopped this turn.")
                    )
                )
            except Exception as failure:
                kind = type(failure).__name__
                _engine_outcome_exception(conv_sid, failure)
                _CONTEXT_RUNTIME.note_error(runtime_trace, kind)
                _CONTEXT_RUNTIME.finish(runtime_trace, "FAILED", kind)
                await send_raw(
                    turn_frame(
                        "error",
                        content=localefmt.chu(
                            f"Lỗi xử lý: {kind}: {failure}", f"Processing error: {kind}: {failure}"
                        ),
                    )
                )
            finally:
                skill_scope.close()
                luot_dang_chay.ket_thuc(running_entry)
                unread = steer_inbox.INBOX.close(conv_sid, turn_tag, inbox_ticket)
                if unread:
                    # Typed while this turn ran but never read by it: they become the next turn of
                    # this chat, right after this one, unless Stop ended this one (`after` is this
                    # turn's job, see _start_steer_turn).
                    asyncio.create_task(_start_steer_turn(conv_sid, [m["text"] for m in unread],
                                                          brain, [m["id"] for m in unread],
                                                          after=_CHAT_RUNTIME.get_job(conv_sid)))
                tien_trinh_nen.bo_tag(turn_tag)  # a stopped or failed turn never reaches adoption
                turn_context.reset(identity_binding)
                context_runtime.reset_trace(trace_binding)
                await send_raw({**turn_frame("turn_done"), **_engine_outcome_pop(conv_sid)})
                _CHAT_RUNTIME.finish_job(conv_sid, asyncio.current_task())
                # Naota Gate: ChatGPT or Claude may have handed this chat a job and stopped waiting.
                # It cannot wake itself up, so the bridge rings the owner's phone when the answer
                # stays unread.
                try:
                    import chat_bridge as _gate_bridge

                    _gate_bridge.luot_xong(conv_sid)
                except Exception as exc:  # noqa: BLE001 - a missed notice is never a failed turn
                    log_failure("gate notice", exc)

        async def run_workflow_turn(
            conv_sid, user_message, brain, turn_tag, runtime_trace, slug, resume=None, goc_chat=""
        ):
            """A turn in a workflow:<slug> chat. It shares run_turn's frame (trace binding, Stop,
            `turn_done`) but its body is _luot_quy_trinh. A run that blows up still ends as a
            message in the chat: on the Partners page a workflow never finishes without saying
            something."""
            frames = _TurnFrames(conv_sid, runtime_trace)
            trace_binding = context_runtime.bind_trace(runtime_trace)
            identity_binding = turn_context.bind(
                turn_context.make("dashboard", chat_id=conv_sid, la_chu=True)
            )

            def stamped(kind, **body):
                # a frame of this chat, with the trace fields the page uses to match it to its turn
                return {
                    "type": kind,
                    **body,
                    "session_id": conv_sid,
                    **context_runtime.event_fields(runtime_trace),
                }

            async def quietly(coro):
                # side notices of a closing run: their failure must not hide the run's own outcome
                try:
                    await coro
                except Exception:
                    pass

            async def emit(frame):
                await frames.send_text(json.dumps(frame, ensure_ascii=False))

            try:
                outcome = await _luot_quy_trinh(
                    store, conv_sid, user_message, brain, slug, emit, resume=resume
                )
                _CONTEXT_RUNTIME.finish(runtime_trace, "COMPLETED")
                # Started from the main chat with a "/" command: the result goes back to that chat.
                try:
                    await _bao_ve_khung_goc(goc_chat, brain, "workflow", slug, conv_sid, outcome)
                except Exception as exc:
                    print(f"[bao khung goc] {type(exc).__name__}: {exc}", file=sys.stderr)
            except asyncio.CancelledError:
                _CONTEXT_RUNTIME.finish(runtime_trace, "CANCELLED", "cancelled")
                notice = "Đã dừng lần chạy này theo yêu cầu."
                # The right column (and the spinner on the left) follow the `wf_event` stream, not
                # the chat messages. Without this frame a run the owner just stopped would show
                # "running, step 1/3" forever.
                await quietly(
                    send_raw(
                        {"type": "wf_event", "session_id": conv_sid, "event": {"type": "stopped"}}
                    )
                )
                await quietly(_persist_turn(store, conv_sid, brain, user_message, notice))
                await send_raw(stamped("system", content=notice))
            except Exception as failure:
                kind = type(failure).__name__
                _CONTEXT_RUNTIME.note_error(runtime_trace, kind)
                _CONTEXT_RUNTIME.finish(runtime_trace, "FAILED", kind)
                notice = workflow_chat.tin_loi(None, "", f"{kind}: {failure}")
                await quietly(_persist_turn(store, conv_sid, brain, user_message, notice))
                # A failure reports back to the calling chat too: whoever started it would otherwise
                # wait for a result that never comes.
                await quietly(
                    _bao_ve_khung_goc(goc_chat, brain, "workflow", slug, conv_sid, notice)
                )
                await send_raw(stamped("error", content=notice))
            finally:
                turn_context.reset(identity_binding)
                context_runtime.reset_trace(trace_binding)
                await send_raw(stamped("turn_done"))
                _CHAT_RUNTIME.finish_job(conv_sid, asyncio.current_task())

        async def run_voice_turn(
            conv_sid,
            user_message,
            brain,
            turn_tag,
            runtime_trace,
            conf,
            voice_turn_id="",
            giu_ban_chep=False,
            user_mid=0,
        ):
            """The FAST voice lane (Voice V2, voice-call-spec appendix A3).

            Words from the mic go to the small voice brain (voice_brain) instead of the main one, so
            the reply starts within a second or two. When the request needs data, a tool or an
            action, the voice brain writes a `NAOTA_ASK_MAIN:` line: its holding sentence is spoken,
            and the request then runs in the background as a job of the SAME chat, so the session
            history stays one thread.

            If the voice brain fails (agy missing, no key, timeout) the turn falls back to run_turn
            instead of going silent. Only finished lines are streamed, so a marker line never
            reaches the speaker.
            """

            def voice_frame(kind, content):
                return {"type": kind, "content": content, "session_id": conv_sid, "lane": "voice"}

            async def close_turn(answer, engine, model, **extra):
                # the voice lane answered on its own: send the reply, then end the turn here
                await send_raw(
                    {**voice_frame("response", answer), "engine": engine, "model": model, **extra}
                )
                await send_raw({"type": "turn_done", "session_id": conv_sid})
                _CHAT_RUNTIME.finish_job(conv_sid, asyncio.current_task())

            async def save_reply(answer):
                try:
                    await _persist_turn(store, conv_sid, brain, user_message, answer)
                except Exception:
                    pass

            def stop_background_reply(stopped):
                # what to say once the chat's background jobs were cancelled (`stopped` of them)
                if stopped:
                    return f"Rồi, em dừng {stopped} việc nền đang chạy."
                return "Hiện không có việc nền nào đang chạy đâu."

            # "Stop the background work" is a COMMAND and is handled right here, without asking a
            # model. Left to the model it once answered "ok" and queued ANOTHER background job whose
            # task was "stop the running job", one more per repeat: its rule says an action goes to
            # the main brain, and stopping sounds like an action. Recognising the command and
            # cancelling at once is both correct and instant.
            if voice_brain.la_lenh_dung_viec(user_message):
                answer = stop_background_reply(huy_viec_nen_giong(conv_sid))
                await send_raw(voice_frame("stream", answer))
                await save_reply(answer)
                await close_turn(answer, "voice:local", "lenh")
                return

            history = []
            try:
                said = [
                    m
                    for m in store.get_messages(conv_sid)
                    if m.get("role") in ("user", "assistant")
                ]
                history = said[-(voice_brain.HISTORY_N + 1) : -1]
                # hidden blocks (the NAOTA_VIEC of a background card...) are removed so the voice
                # model never repeats them
                history = [
                    dict(m, content=channel_context.strip_control_blocks(m.get("content") or ""))
                    for m in history
                ]
            except Exception:
                pass
            reply, spoken_upto, voice_engine = "", 0, None
            first_line_checked = (
                False  # whether this turn's first line (NAOTA_NGHE) has been looked at
            )
            transcript_ok = False
            as_heard = user_message
            # the person's own words for naota_goal: the heard sentence without the UI context block
            # (Resonance M2)
            spoken_words = nghe_sua.split_ui_context(as_heard)[1]

            async def fall_back_to_heard_words():
                await send_raw(
                    {
                        "type": "status",
                        "session_id": conv_sid,
                        "content": localefmt.chu(
                            "Naota đang kiểm tra lại câu vừa nghe...",
                            "Naota is double-checking what it just heard...",
                        ),
                    }
                )
                # The history and the bubble keep the heard sentence. Only the main brain's copy
                # carries the note that lets it read past a misheard word quietly
                # (voice_brain.GHI_CHU_CAU_NGHE).
                await run_turn(
                    conv_sid,
                    as_heard + "\n\n" + voice_brain.GHI_CHU_CAU_NGHE,
                    brain,
                    turn_tag,
                    runtime_trace,
                    user_mid=user_mid,
                    user_text=spoken_words,
                )

            async def accept_rewrite(rewritten):
                """Take the sentence as the voice brain UNDERSTOOD it, but only when it is a
                sound-based repair of a misheard word (voice_brain.safe_transcript_rewrite): no
                added or dropped meaning, numbers, negations or commands untouched, and a short word
                like "vâng" never becomes the name "Vân". Anything beyond that returns False, and
                the main brain gets the words as heard.

                This layer was once switched off entirely, which cost Naota its sense of context;
                now it is open behind that guard and never silent: the repaired sentence replaces
                the bubble with the raw words below it. A turn with a receipt (giu_ban_chep) keeps
                the stored copy, because the utterance_id already fixed its content; the repaired
                sentence is still what gets answered."""
                nonlocal user_message
                rewritten = (rewritten or "").strip()
                proposed = nghe_sua.split_ui_context(rewritten)[1]
                if not proposed:
                    return False
                guarded = voice_brain.safe_transcript_rewrite(as_heard, rewritten)
                guarded_words = nghe_sua.split_ui_context(guarded)[1]
                if guarded_words.strip() != proposed.strip():
                    return False
                if guarded == user_message:
                    return True
                if not giu_ban_chep:
                    try:
                        replaced = store.replace_last_message(
                            conv_sid, "user", guarded, expected_content=user_message
                        )
                    except Exception:
                        replaced = False
                    if not replaced:
                        return False
                    await send_raw(
                        {
                            "type": "user_text",
                            "session_id": conv_sid,
                            "text": guarded_words,
                            "raw": nghe_sua.split_ui_context(user_message)[1],
                            "voice_turn_id": voice_turn_id,
                        }
                    )
                user_message = guarded
                return True

            # Only what can be read aloud goes out: finished sentences or lines
            # (voice_brain.split_speakable). The browser makes one TTS request per frame, so pushing
            # every few-word delta sounds choppy; marker lines are never spoken.
            async def speak_ready(final=False):
                nonlocal spoken_upto
                pieces, spoken_upto = voice_brain.split_speakable(reply, spoken_upto, final)
                for piece in pieces:
                    await send_raw(voice_frame("stream", piece))

            try:
                # In a partner's chat the call uses that partner's prompt. Failures are logged by
                # the helper, and any other error leaves the Naota voice in place so the fast lane
                # goes on.
                conf = _voice_brain_conf(conf, conv_sid, brain)
            except Exception:  # noqa: BLE001
                pass
            try:
                voice_engine = await voice_brain.get_brain(conv_sid, conf)
                await send_raw(
                    {
                        "type": "status",
                        "content": localefmt.chu(
                            "Naota đang trả lời nhanh...", "Naota is answering quickly..."
                        ),
                        "session_id": conv_sid,
                    }
                )
                # With background work running, the voice brain is told so (V3): results show up by
                # themselves, nothing is to be made up or queued again.
                notes = [
                    note
                    for note in (voice_brain.pending_note(conv_sid), voice_brain.GHI_CHU_TAT_LOC)
                    if note
                ]
                prompt = "\n\n".join([user_message] + notes)
                async for delta in voice_engine.stream(prompt, history):
                    reply += delta
                    # The first line is NAOTA_NGHE (the understood sentence). It is taken off as
                    # soon as it closes, before anything is spoken, so the bubble changes before the
                    # speaker starts and spoken_upto never counts past it.
                    if not first_line_checked and "\n" in reply:
                        first_line_checked = True
                        reply, rewritten = voice_brain.tach_nghe_dau(reply)
                        if rewritten:
                            transcript_ok = await accept_rewrite(rewritten)
                            if not transcript_ok:
                                await fall_back_to_heard_words()
                                return
                    # nothing is spoken or done until the transcript marker has been checked
                    if transcript_ok:
                        await speak_ready()
            except asyncio.CancelledError:
                await send_raw(
                    {
                        "type": "system",
                        "content": localefmt.chu("Đã dừng lượt này.", "Stopped this turn."),
                        "session_id": conv_sid,
                    }
                )
                await send_raw({"type": "turn_done", "session_id": conv_sid})
                _CHAT_RUNTIME.finish_job(conv_sid, asyncio.current_task())
                return
            except Exception as exc:
                # Falling back to the main brain must SHOW in the chat, not only on stderr. A plain
                # `status` used to be covered within milliseconds by run_turn's "thinking" line, so
                # the owner spoke and then waited tens of seconds with nothing saying why. A
                # `system` bubble stays (like "Stopped this turn."), and the error is remembered for
                # the Voice card on the Settings page (see /voice/options).
                provider = conf.get("provider")
                print(
                    f"[voice lane] {provider}: {type(exc).__name__}: {exc} - rơi về bộ não chính",
                    file=sys.stderr,
                )
                voice_brain.ghi_loi_lan_nhanh(provider, exc)
                await send_raw(
                    {
                        "type": "system",
                        "session_id": conv_sid,
                        "content": voice_brain.cau_roi_ve_bo_nao_chinh(provider, exc),
                    }
                )
                await send_raw(
                    {
                        "type": "status",
                        "content": localefmt.chu(
                            f"Bộ não giọng nói lỗi ({exc}), dùng bộ não chính...",
                            f"Voice brain error ({exc}), using the main brain...",
                        ),
                        "session_id": conv_sid,
                    }
                )
                await run_turn(
                    conv_sid, user_message, brain, turn_tag, runtime_trace, user_mid=user_mid
                )
                return
            # the voice brain just answered fine: an earlier error no longer holds, Settings stops
            # showing it
            voice_brain.xoa_loi_lan_nhanh()
            # A text-only noise guess may not delete accepted speech: a legacy BO_QUA with no valid
            # transcript marker falls back to the heard words below. Second net for the marker: it
            # was not on the first line, or the whole reply was one unterminated line
            # (split_speakable kept it back). Take it off now, and pull spoken_upto back by its
            # length when it sat before that point, so the final flush repeats nothing.
            if voice_brain.NGHE_MARKER in reply:
                marker_at = reply.find(voice_brain.NGHE_MARKER)
                rest, rewritten = voice_brain.parse_nghe(reply)
                if marker_at < spoken_upto:
                    spoken_upto = max(0, spoken_upto - (len(reply) - len(rest)))
                reply = rest
                if rewritten:
                    transcript_ok = await accept_rewrite(rewritten)
            if not transcript_ok:
                await fall_back_to_heard_words()
                return
            engine_label, engine_model = f"voice:{voice_engine.provider}", voice_engine.model
            # UI SHORTCUT (open a tab, expand a group, scroll). It needs no data, so the main brain
            # stays asleep: its turn carries the whole conversation, sometimes over 200 thousand
            # tokens, and "open the Models page" would take tens of seconds. The dashboard is called
            # straight from here.
            spoken, ui_action = voice_brain.parse_ui(reply)
            if ui_action is not None:
                action, target = ui_action
                # The voice brain is a SMALL model and tends to write the label the person said
                # ("công cụ", "kỹ năng") instead of a page id. The dashboard takes only real ids, so
                # aliases are looked up here in the table naota_ui uses; an unknown one is said
                # plainly instead of sending odd text across.
                known = ui_targets.normalize_target(action, target)
                if action in ("open_page", "open_group") and not known:
                    noun = "trang" if action == "open_page" else "nhóm"
                    result = {"ok": False, "detail": f"không có {noun} '{target}'"}
                else:
                    try:
                        result = await ui_bridge.request(
                            action, known or target, session_id=conv_sid
                        )
                    except Exception as exc:
                        result = {"ok": False, "detail": f"{type(exc).__name__}: {exc}"}
                if result.get("ok"):
                    reply = spoken or "Xong."
                else:
                    why = result.get("detail") or "dashboard không trả lời"
                    reply = (spoken + " " if spoken else "") + f"(chưa làm được: {why})"
                spoken_upto = 0
                await speak_ready(final=True)
                answer = reply.strip()
                await save_reply(answer)
                await close_turn(answer, engine_label, engine_model)
                return
            filler, ask = voice_brain.parse_marker(reply)
            if ask is None:
                await speak_ready(final=True)
                answer = reply.strip()
                await save_reply(answer)
                await close_turn(answer, engine_label, engine_model)
                return
            # The main brain is needed. V3 SEPARATES TALKING FROM DOING (spec section 14): awaiting
            # run_turn here used to lock the chat for the main brain's tens of seconds, and anything
            # said meanwhile met "the chat is answering". Now the voice turn ENDS right after its
            # holding sentence and the request runs as its own background job (several can run side
            # by side); push_to_chat brings the result into the chat and the speaker reads it when
            # free. SECOND NET: the model may still queue a job whose task is to STOP another job,
            # which breeds exactly what the person wants gone, so it is blocked here rather than
            # trusted to the prompt.
            if voice_brain.la_lenh_dung_viec(ask):
                answer = stop_background_reply(huy_viec_nen_giong(conv_sid))
                spoken_upto = 0
                await speak_ready(final=True)
                await send_raw(voice_frame("stream", answer))
                await save_reply(answer)
                await close_turn(answer, engine_label, engine_model)
                return
            # THIRD NET: the same job is already running, or the chat holds its fill of background
            # work, so nothing more is queued. A prompt note alone did not hold: hearing a request
            # repeated or a progress question, the voice model queued an identical job each time,
            # one more card on the Tasks page.
            duplicate = voice_brain.viec_trung(conv_sid, ask)
            if duplicate or voice_brain.day_viec_nen(conv_sid):
                if duplicate:
                    answer = "Việc này em đang làm rồi, xong là kết quả hiện ngay ở đây."
                else:
                    answer = (
                        f"Em đang chạy {voice_brain.VIEC_NEN_TOI_DA} việc nền rồi, "
                        "đợi xong bớt một việc rồi em nhận tiếp nhé."
                    )
                await send_raw(voice_frame("stream", answer))
                await save_reply(answer)
                await close_turn(answer, engine_label, engine_model)
                return
            if not (filler or "").strip():
                filler = "Ừ, để xem ngay."
                await send_raw(voice_frame("stream", filler))
            await speak_ready(final=True)
            answer = filler.strip()
            try:
                # Stored with the NAOTA_VIEC "giao" block, so a reopened chat still shows the
                # "working in the background: ..." line under the holding sentence instead of losing
                # it with the screen.
                await _persist_turn(
                    store,
                    conv_sid,
                    brain,
                    user_message,
                    answer
                    + "\n\n"
                    + khoi_viec({"kind": "voice", "status": "giao", "title": str(ask)[:160]}),
                )
            except Exception:
                pass
            await close_turn(answer, engine_label, engine_model, background=ask)
            voice_brain.note_task_start(conv_sid, ask)
            # The voice brain rewrites the request itself, so the job is pinned to the language the
            # person spoke. The task is handed to _nho_viec_nen_giong, which keeps a STRONG
            # reference: asyncio holds only a weak one to a pending task, and a loose create_task()
            # could be garbage collected mid-run, dying with no result, no error and no
            # note_task_done (two jobs once hung forever that way).
            call_lang = lang_mod.call_language(user_message)
            _nho_viec_nen_giong(conv_sid, asyncio.create_task(_voice_bg_task(ask, conv_sid, brain, call_lang=call_lang)))

        async def _voice_bg_task(request, conv_sid, brain, call_lang=""):
            """A background job handed out by the voice brain: the main brain works on it, then the
            result is pushed into the chat.

            Each job runs on its OWN engine key (`voice:<sid>:<id>`), so two jobs asked back to back
            really run side by side instead of queueing; the request already stands on its own and
            needs no shared thread. The result goes into the web chat history (push_to_chat), where
            the voice brain sees it next turn.
            """
            # Every way out MUST report to the chat. An earlier version awaited push_to_chat outside
            # try/finally, so a cancelled job (brain switched, chat closed) died silently while the
            # owner waited for a result that never came. There is also a time limit: a hung main
            # brain (a CLI engine that never exits, a stalled network) used to sit there forever,
            # note_task_done never ran and the queue said "running" for good. One honest sentence
            # beats endless silence.
            #
            # Each job is also a REAL card on the Tasks page, so it shows while it runs and leaves a
            # trace once it is done (it used to live only in process memory). The card is created as
            # `running`, which keeps the orchestrator from ever picking it up again: next_candidate
            # takes only triage/ready, and reclaim_stale only touches cards with a claim
            # (claim_expires_at > 0), which this one never had.
            chat_key = f"{WEB_CHAT_PREFIX}{conv_sid}"
            tid = ""
            try:
                root = _brain_root(brain)
                card = {"title": str(request)[:160], "intent": str(request)}
                tid = tasks_feature.store.enqueue(
                    root, **card, status="running", created_by="voice", chat_id=chat_key
                )
            except Exception as exc:
                print(
                    f"[voice bg] không tạo được thẻ Việc: {type(exc).__name__}: {exc}",
                    file=sys.stderr,
                )

            def close_card(outcome: str, failure: str = "") -> None:
                """Close the job's card. A failed job leaves it BLOCKED with the reason, never done:
                a green card for a job that failed would be a lie on screen."""
                if not tid:
                    return
                try:
                    if not failure:
                        tasks_feature.store.complete(tid, "", outcome[:20000])
                        return
                    tasks_feature.store.block(tid, "", "voice_bg", failure[:2000],
                                              result=outcome[:20000])
                except Exception as exc:
                    print(
                        f"[voice bg] không đóng được thẻ Việc: {type(exc).__name__}: {exc}",
                        file=sys.stderr,
                    )

            # A one-off ENGINE key for this job alone, so two jobs never queue on one engine thread.
            # It is not the chat's key: the turn stays pinned to the chat being spoken in through
            # `conv_sid`.
            engine_key = f"voice:{conv_sid}:{uuid.uuid4().hex[:8]}"
            running_entry = luot_dang_chay.bat_dau(chat_key, _brain_root(brain))
            empty_note = "(việc nền xong nhưng không có nội dung)"
            result = ""
            # what the job's card in the chat shows (dashboard/chat-viec.js)
            card_state = {"kind": "voice", "status": "done", "title": str(request)[:160], "id": tid}
            try:
                result = await asyncio.wait_for(
                    _voice_ask_naota(request, conv_sid, brain, key=engine_key, call_lang=call_lang),
                    timeout=VOICE_BG_TIMEOUT,
                )
            except asyncio.TimeoutError:
                minutes = int(VOICE_BG_TIMEOUT // 60)
                result = (
                    f"Chạy quá {minutes} phút mà chưa xong nên em dừng lại. "
                    "Anh thử giao lại, hoặc hỏi thẳng ở khung chat để chạy trực tiếp."
                )
                card_state["status"] = "timeout"
                close_card(result, failure="quá hạn giờ")
            except asyncio.CancelledError:
                voice_brain.note_task_done(conv_sid, request)
                close_card("", failure="bị dừng giữa chừng")
                await push_to_chat(
                    conv_sid,
                    "Đã dừng giữa chừng, chưa có kết quả.",
                    viec=dict(card_state, status="cancelled"),
                )
                raise
            except Exception as exc:
                result = f"Chưa làm được việc này. Lỗi gặp phải: {exc or type(exc).__name__}"
                card_state["status"] = "failed"
                close_card(result, failure=f"{type(exc).__name__}: {exc}")
            else:
                close_card(result or empty_note)
            finally:
                voice_brain.note_task_done(conv_sid, request)
                luot_dang_chay.ket_thuc(running_entry)
                # The one-off key's in-memory session must go with it: `_TG_SESS` is only cleared
                # when the Telegram bot restarts, so an afternoon of talking would leave a hundred
                # dead keys, each holding a CLI engine object.
                _TG_SESS.pop(engine_key, None)
            await push_to_chat(conv_sid, result or empty_note, viec=card_state)

        async def _start_steer_turn(conv_sid, texts, brain, ids, after=None, client_ids=()):
            """Turn what the owner typed while a turn was not listening (a one-shot CLI engine, or
            a turn already writing its final answer) into the next turn of that chat, once the
            current one ends. The history got those messages when they arrived, so only the
            engine sees the wrapped prompt.

            `after` is the chat_runtime.ChatJob of the turn they were typed during. When Stop
            ended it they are dropped, because the owner asked to stop rather than to go on with
            whatever arrived meanwhile (Telegram and Zalo /stop drop theirs too). The page gets
            `steer_dropped` with the steer ids, or with `client_ids` for messages that had none,
            so nothing still says it runs next; the messages remain in the history and can be
            sent again."""
            # Check every half second for up to ten minutes until that turn is gone.
            for _ in range(1200):
                if not _CHAT_RUNTIME.get_job(conv_sid):
                    break
                await asyncio.sleep(0.5)
            else:
                return
            if after is not None and after.stopped:
                dropped = {
                    "type": "steer_dropped",
                    "session_id": conv_sid,
                    "ids": list(ids or []),
                    "client_ids": [cid for cid in client_ids if cid],
                }
                try:
                    await _CHAT_RUNTIME.publish(dropped)
                except Exception:  # noqa: BLE001 - the page may already be gone
                    pass
                return
            turn_tag = f"chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}"
            runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, "dashboard")
            # These are the owner's own words even inside a turn Naota started, so learning
            # counts them. The flag is read as the task is created, hence the tight wrap.
            from turn_origin import SELF_STARTED_TURN as _opened_by_naota

            wrapped = steer_inbox.followup_prompt(texts)
            owner_words = "\n\n".join(texts)
            mark = _opened_by_naota.set(False)
            try:
                task = asyncio.create_task(
                    run_turn(
                        conv_sid,
                        wrapped,
                        brain,
                        turn_tag,
                        runtime_trace,
                        False,
                        user_text=owner_words,
                    )
                )
            finally:
                _opened_by_naota.reset(mark)
            trace_ids = (
                (runtime_trace.task_id, runtime_trace.step_id) if runtime_trace else ("", "")
            )
            _CHAT_RUNTIME.register_job(
                conv_sid, task, turn_tag, runtime_task_id=trace_ids[0], runtime_step_id=trace_ids[1]
            )
            started = {"type": "steer_turn", "session_id": conv_sid, "ids": list(ids or [])}
            try:
                await _CHAT_RUNTIME.publish(started)
            except Exception:  # noqa: BLE001
                pass

        async def _start_followup_turn(conv_sid, text, brain, do_sau):
            """The turn that picks up after a background job finishes (tien_trinh_nen).

            It is a normal server chat job, like limit_resume's automatic rerun: every open tab
            watches it stream, it can be stopped, and its result goes into the session history.
            A turn the owner is in gets to finish first (up to 10 minutes of waiting) and is
            never cut. Its opening message is saved as a clearly marked user message, so a chat
            opened later still shows why Naota spoke up on its own."""
            # One check every 5 seconds, at most 120 of them (10 minutes), then give up.
            for _ in range(120):
                if not _CHAT_RUNTIME.get_job(conv_sid):
                    break
                await asyncio.sleep(5)
            else:
                await push_to_chat(
                    conv_sid,
                    "Việc chạy nền đã xong nhưng hội thoại bận quá lâu nên chưa làm tiếp được. "
                    'Nhắn "làm tiếp" để làm nốt.',
                )
                return
            store.append_message(conv_sid, "user", text)
            turn_tag = f"chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}"
            _DO_SAU_NOI_TIEP[conv_sid] = int(do_sau or 0)
            runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, "dashboard")
            # Naota started this one, not the owner: self-learning queues it but never opens a
            # batch because of it.
            from turn_origin import SELF_STARTED_TURN as _opened_by_naota

            mark = _opened_by_naota.set(True)
            try:
                task = asyncio.create_task(
                    run_turn(conv_sid, text, brain, turn_tag, runtime_trace, False)
                )
            finally:
                _opened_by_naota.reset(mark)
            trace_ids = (
                (runtime_trace.task_id, runtime_trace.step_id) if runtime_trace else ("", "")
            )
            _CHAT_RUNTIME.register_job(
                conv_sid, task, turn_tag, runtime_task_id=trace_ids[0], runtime_step_id=trace_ids[1]
            )

        async def _start_resumed_turn(
            conv_sid, user_message, brain, attempt, notice, user_mid=0, user_text=None
        ):
            """Rerun a turn that ran into the plan's limit (limit_resume calls this at the reset
            time, or when the owner presses "Run again now").

            A normal server chat job: it is registered in _CHAT_RUNTIME, so every open tab
            watches it, Stop works and the result is saved like any other turn. The owner's
            message is already in the history from the first attempt and is NOT added again;
            only the trailing "out of quota" line is removed, so the history does not end on an
            assistant line."""
            if _CHAT_RUNTIME.get_job(conv_sid):
                # Something else is running (a new message just arrived): do not barge in.
                return
            try:
                store.pop_last_message(conv_sid, "assistant", notice)
            except Exception as exc:
                print(f"[limit resume] {type(exc).__name__}: {exc}", file=sys.stderr)
            turn_tag = f"chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}"
            runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, "dashboard")
            rerun_no = int(attempt or 0)
            await send_raw(
                {"type": "resume", "session_id": conv_sid, "state": "running", "attempt": rerun_no}
            )
            # The first message id travels along, so no second goal is set (one goal per
            # message). A rerun at the plan's reset or after a restart is not the owner typing,
            # so it never opens a learning batch either.
            from turn_origin import SELF_STARTED_TURN as _opened_by_naota

            mark = _opened_by_naota.set(True)
            try:
                task = asyncio.create_task(
                    run_turn(
                        conv_sid,
                        user_message,
                        brain,
                        turn_tag,
                        runtime_trace,
                        False,
                        resume_attempt=rerun_no,
                        user_mid=user_mid,
                        user_text=user_text,
                    )
                )
            finally:
                _opened_by_naota.reset(mark)
            trace_ids = (
                (runtime_trace.task_id, runtime_trace.step_id) if runtime_trace else ("", "")
            )
            _CHAT_RUNTIME.register_job(
                conv_sid, task, turn_tag, runtime_task_id=trace_ids[0], runtime_step_id=trace_ids[1]
            )

        async def _resume_cut_turns():
            """Answer once more the chat turns that the last restart interrupted (owner,
            16/11/2026: "việc nào đang dang dở kể cả ở cộng sự, ở chat ... khởi động lại server
            sau khi update cũng phải khởi động lại").

            A chat turn is built from this handler's closures, so this runs when a page
            connects: the first page to come back after a restart (the dashboard reloads by
            itself after an update) takes all the cut turns, once. A turn runs again only while
            its question is still the last message of the chat, and NOT when it had already done
            something outside (sent, posted, ordered) or restarts have cut it
            turn_ledger.MAX_RESUMES times; in those cases the chat gets one saved line with the
            reason."""

            def reason_to_hold(row):
                # "" lets the turn run again; anything else is the line the chat keeps instead.
                if row["acted"]:
                    return localefmt.chu(
                        "Máy chủ khởi động lại khi Naota đang làm dở câu này, và lượt đó đã làm "
                        "một việc ra ngoài (gửi, đăng, tạo...). Naota không tự chạy lại để tránh "
                        'làm trùng. Nhắn "làm tiếp" nếu bạn muốn Naota làm nốt.',
                        "The server restarted while Naota was in the middle of this, and that turn "
                        "had already done something outside (sent, posted, created...). Naota did "
                        'not run it again so nothing happens twice. Say "continue" if you want '
                        "Naota to finish.",
                    )
                if int(row["resumes"] or 0) < turn_ledger.MAX_RESUMES:
                    return ""
                return localefmt.chu(
                    "Máy chủ đã khởi động lại nhiều lần khi đang trả lời câu này nên Naota dừng tự "
                    "chạy lại. Gửi lại câu hỏi khi máy chủ đã ổn.",
                    "The server restarted several times while answering this, so Naota stopped "
                    "running it again. Send the question again once the server is steady.",
                )

            async def still_waiting(row):
                # The cut question must still close the chat, and nothing may be running there.
                sid = row["session_id"]
                try:
                    messages = await asyncio.to_thread(store.get_messages, sid) or []
                except Exception:  # noqa: BLE001 - the chat is gone
                    messages = []
                last = messages[-1] if messages else {}
                return bool(
                    turn_ledger.resume_on()
                    and row["user_mid"]
                    and last.get("role") == "user"
                    and int(last.get("id") or 0) == int(row["user_mid"])
                    and not _CHAT_RUNTIME.get_job(sid)
                )

            for row in turn_ledger.take_cut():
                sid = row["session_id"]
                if not await still_waiting(row):
                    turn_ledger.drop(sid)
                    continue
                held_line = reason_to_hold(row)
                if held_line:
                    turn_ledger.drop(sid)
                    _persist_limit_notice(store, sid, row["user_message"], held_line)
                    await send_raw({"type": "system", "session_id": sid, "content": held_line})
                    continue
                restarted = localefmt.chu(
                    "Máy chủ vừa khởi động lại. Naota trả lời lại câu đang dở.",
                    "The server just restarted. Naota is answering the question it was on again.",
                )
                await send_raw({"type": "system", "session_id": sid, "content": restarted})
                # Back on disk until this run is over, so the same question keeps counting its
                # restarts.
                turn_ledger.begin(sid, int(row["user_mid"]), row["user_message"], row["user_text"], row["brain"])
                await _start_resumed_turn(
                    sid,
                    row["user_message"],
                    row["brain"],
                    0,
                    None,
                    user_mid=int(row["user_mid"]),
                    user_text=row["user_text"],
                )

        try:
            await _resume_cut_turns()
        except Exception as exc:  # noqa: BLE001 - a failed resume must never keep a page from connecting
            print(f"[turn resume] {type(exc).__name__}: {exc}", file=sys.stderr)

        while True:
            raw = await _real_ws.receive_text()
            try:
                payload = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(payload, dict):
                continue
            # A single message that fails must not take the socket with it. An error here once ended
            # this handler: the socket closed, the page reconnected, its `hello` resent the
            # unconfirmed message, the same error closed it again every 3 seconds, and the held
            # message outlived F5 and restarts in localStorage, so the page showed "Mất kết nối tới
            # máy chủ" for hours. Now the failure is logged, the page is told the message was not
            # taken, and the socket goes on serving everything else.
            try:
                action = payload.get("action")
                if action == "reset":
                    continue  # the page manages its own chats; reset stops no turn any more
                if action == "typing":
                    # The owner started typing: reopen this chat's engine process if it was closed
                    # for idling, so the message lands on a warm one (warm_pool.prewarm, within the
                    # same budget).
                    warm_pool.POOL.prewarm(str(payload.get("session_id") or ""))
                    continue
                if action == "ping":
                    # The page asks "still alive?" after a quiet spell. A socket that died without
                    # closing sends no pong, so the page drops it and reconnects (_checkSocket in
                    # app.js).
                    await send_client({"type": "pong"})
                    continue
                if action == "stop":
                    chat_sid = payload.get("session_id") or ""
                    job_tag = await _stop_web_chat(chat_sid)
                    if job_tag:
                        cancel_all(job_tag)  # end the engine subprocess of exactly that turn
                    continue
                if action == "ui_result":
                    # The dashboard finished (or refused) a `ui_action` sent by the naota_ui tool.
                    # Resolving the future waiting in ui_bridge lets the tool answer the model
                    # within the same turn.
                    ui_bridge.resolve(
                        str(payload.get("id") or ""),
                        bool(payload.get("ok")),
                        str(payload.get("detail") or ""),
                        skipped=bool(payload.get("skipped")),
                    )
                    continue
                if action == "steer":
                    # Typed while this chat's turn is still running (steer_inbox.py). It is stored
                    # right away as the owner's message; the running turn reads it at its next step,
                    # or it runs once the turn is over.
                    chat_sid = str(payload.get("session_id") or "").strip()
                    steer_text = str(payload.get("message") or "").strip()[: steer_inbox.MAX_CHARS]
                    page_ref = str(payload.get("client_id") or "")[:40]
                    # 2026-11-16: typed while a /goal runs. The goal carries on: its round reads the
                    # message, or the dashboard folds it into the next round. It never becomes a
                    # turn of its own ("goal" mode), which would race that next round.
                    wants_goal = bool(payload.get("goal"))
                    chat_row = store.get_session(chat_sid) if chat_sid else None
                    if not chat_row or not steer_text:
                        continue
                    store.append_message(chat_sid, "user", steer_text)
                    queued = steer_inbox.INBOX.put(chat_sid, steer_text, goal=wants_goal)
                    steer_id = queued["id"] if queued else 0
                    if queued:
                        mode = (
                            "live"
                            if steer_inbox.INBOX.live(chat_sid)
                            else ("goal" if wants_goal else "after")
                        )
                    elif wants_goal:
                        mode = "goal"
                    else:
                        # The turn just ended (or too many are waiting): this message is its own
                        # next turn, unless Stop ends the turn it waits behind (`after`, see
                        # _start_steer_turn).
                        mode = "after"
                        asyncio.create_task(
                            _start_steer_turn(
                                chat_sid,
                                [steer_text],
                                chat_row.get("brain") or "brain",
                                [],
                                after=_CHAT_RUNTIME.get_job(chat_sid),
                                client_ids=[page_ref],
                            )
                        )
                    await send_client(
                        {
                            "type": "steer_ack",
                            "session_id": chat_sid,
                            "client_id": page_ref,
                            "steer_id": steer_id,
                            "mode": mode,
                        }
                    )
                    continue
                if action == "wf_resume":
                    # The Approve button in the right column of the Partners page: the waiting run
                    # goes on, and its result comes back to the same chat.
                    chat_sid = str(payload.get("session_id") or "")
                    chat_row = store.get_session(chat_sid) or {}
                    persona = workflow_chat.persona_cua_phien(chat_row)
                    refusal = None
                    if not (persona and persona[0] == "workflow"):
                        refusal = localefmt.chu(
                            "Phiên này không phải phiên quy trình.",
                            "This session is not a workflow session.",
                        )
                    elif _CHAT_RUNTIME.get_job(chat_sid):
                        refusal = localefmt.chu(
                            "Quy trình đang chạy, đợi xong đã.",
                            "The workflow is running, wait for it to finish.",
                        )
                    if refusal:
                        await send_raw(
                            {"type": "error", "session_id": chat_sid, "content": refusal}
                        )
                        continue
                    node = str(payload.get("node") or "")
                    approval = f'Đã duyệt bước "{node}".'
                    store.append_message(chat_sid, "user", approval)
                    run_brain = chat_row.get("brain") or payload.get("brain") or "brain"
                    job_tag = f"chat:{chat_sid[:12]}:{uuid.uuid4().hex[:8]}"
                    trace = _CONTEXT_RUNTIME.start_turn(chat_sid, run_brain, "dashboard")
                    waiting = {
                        "task_id": str(payload.get("task_id") or ""),
                        "node": node,
                        "code": str(payload.get("code") or ""),
                    }
                    task = asyncio.create_task(
                        run_workflow_turn(
                            chat_sid,
                            approval,
                            run_brain,
                            job_tag,
                            trace,
                            persona[1],
                            resume=waiting,
                        )
                    )
                    _CHAT_RUNTIME.register_job(
                        chat_sid,
                        task,
                        job_tag,
                        runtime_task_id=trace.task_id if trace else "",
                        runtime_step_id=trace.step_id if trace else "",
                    )
                    continue
                if action == "resume_now":
                    # "Run again now" on an out-of-quota card: no waiting for the reset time.
                    chat_sid = payload.get("session_id") or ""
                    if _CHAT_RUNTIME.get_job(chat_sid):
                        await send_raw(
                            {
                                "type": "error",
                                "session_id": chat_sid,
                                "content": localefmt.chu(
                                    "Phiên này đang trả lời - đợi lượt hiện tại xong đã.",
                                    "This session is still answering - wait for the current turn to finish.",
                                ),
                            }
                        )
                    elif not await limit_resume.REGISTRY.run_now(chat_sid):
                        await send_raw({"type": "resume", "session_id": chat_sid, "state": "gone"})
                    continue
                if action == "resume_auto":
                    # The "resume when the limit resets" box: changes the waiting item AND becomes
                    # the default for later ones, like the box of the same name in Claude Code.
                    chat_sid = payload.get("session_id") or ""
                    enabled = bool(payload.get("enabled"))
                    try:
                        settings = cfgmod.read_settings()
                        settings.setdefault("dashboard", {})["auto_resume"] = enabled
                        cfgmod.write_settings(settings)
                    except Exception as exc:
                        print(f"[resume_auto] {type(exc).__name__}: {exc}", file=sys.stderr)
                    item = limit_resume.REGISTRY.set_auto(chat_sid, enabled)
                    if item:
                        await send_raw(
                            {
                                "type": "resume",
                                "state": "scheduled" if item.auto else "off",
                                **item.payload(),
                            }
                        )
                    continue
                answer_receipt = None
                if action == "voice_answer":
                    # the page asks for the answer to an utterance already stored: it runs as that
                    # message
                    chat_sid = str(payload.get("session_id") or "")
                    if _CHAT_RUNTIME.get_job(chat_sid):
                        await send_client({"type": "voice_busy", "session_id": chat_sid})
                        continue
                    answer_receipt = voice_turn_protocol.request_answer(
                        store, chat_sid, payload.get("message_id")
                    )
                    if not answer_receipt:
                        await send_client(
                            {"type": "voice_answer_unavailable", "session_id": chat_sid}
                        )
                        continue
                    payload.update(
                        message=answer_receipt["content"],
                        utterance_id=answer_receipt["utterance_id"],
                        voice=True,
                    )
                user_message = payload.get("message", "").strip()
                if not user_message:
                    continue
                # A message typed on the phone just before the app was swiped away used to vanish
                # from the chat and from History: it went into a socket the phone had already let
                # die. The page now keeps every typed message until `chat_ack` returns and resends
                # it on the next socket; this id makes the resend land only once (the turn never
                # runs twice), here and after a server restart.
                client_msg = str(payload.get("client_msg_id") or "").strip()[:64]
                claimed_sid = str(payload.get("session_id") or "")
                if (
                    client_msg
                    and claimed_sid
                    and store.message_by_client_id(claimed_sid, client_msg)
                ):
                    await send_client(
                        {
                            "type": "chat_ack",
                            "session_id": claimed_sid,
                            "client_msg_id": client_msg,
                            "dup": True,
                            "running": bool(_CHAT_RUNTIME.get_job(claimed_sid)),
                        }
                    )
                    continue
                heard_raw = str(payload.get("voice_text") or user_message).strip()
                brain = payload.get("brain", "brain")
                settings = cfgmod.read_settings()
                mcfg = settings.get("model", {})
                # From the MIC: misheard NAMES ("Nauta", "Nota", "Nau ta" -> "Naota", plus the
                # owner's own words) are fixed BEFORE storing, by nghe_sua's deterministic sound
                # matching, not by an AI or a second STT. Removing this layer together with the
                # block on AI rewrites once made Naota reply "anh nói là Nauta". It never touches
                # negations, numbers or commands (PROTECTED_WORDS) or a third person's name, and the
                # bubble shows the raw words too, so nothing changes silently. It is idempotent, so
                # a resend with the same utterance_id still matches its receipt.
                raw_speech = ""
                if payload.get("voice_input", payload.get("voice")):
                    try:
                        vocabulary = nghe_sua.fix_vocabulary(settings)
                        ui_block, speech = nghe_sua.split_ui_context(user_message)
                        fixed = nghe_sua.sua(speech, vocabulary)
                        if fixed != speech:
                            raw_speech, user_message = speech, ui_block + fixed
                            heard_raw = nghe_sua.sua(heard_raw, vocabulary)
                    except Exception as exc:
                        print(
                            f"[voice nghe_sua] lỗi, giữ nguyên câu: {type(exc).__name__}",
                            file=sys.stderr,
                        )
                # A chat with its own pinned model takes engine_label from its EFFECTIVE provider,
                # not the global default: a wrong label makes clear_native_threads drop the wrong
                # native thread, or none.
                session_row = store.get_session(payload.get("session_id") or "") or {}
                # A chat belongs to ONE brain. A turn in a chat of brain B, sent while brain A is
                # picked on screen (opened from the bell, a link, another tab), runs on B: B's
                # memory, files and tools. The page is told, so it can say so and switch.
                if session_row.get("brain") and not _cung_brain(
                    str(session_row["brain"]), _brain_key(brain)
                ):
                    brain = str(session_row["brain"])
                    try:
                        await send_client(
                            {
                                "type": "brain_follow",
                                "session_id": session_row.get("id") or "",
                                "brain_ui": _brain_ui_value(brain),
                                "brain_name": brain_label.display(_brain_root(brain)),
                            }
                        )
                    except Exception:
                        pass
                prov, kind, api_key, api_model = _chat_provider_for_session(mcfg, session_row)
                if prov == "openai-oauth":
                    engine_label = "codex"
                elif prov in ("grok-cli", "antigravity-cli"):
                    engine_label = prov
                elif (kind == "api" and api_key) or kind == "oauth":
                    engine_label = prov
                else:
                    engine_label = "cli"
                conv_sid = store.get_or_create(
                    payload.get("session_id"),
                    brain=_brain_key(brain),
                    engine=engine_label,
                    model=(api_model or mcfg.get("claude_model")),
                )
                if payload.get("voice") and payload.get("utterance_id") and not answer_receipt:
                    # the same utterance came again: confirm it, or refuse a different transcript
                    # under its id
                    utterance_id = str(payload["utterance_id"])
                    earlier = voice_turn_protocol.lookup(store, conv_sid, utterance_id)
                    if earlier:
                        if earlier["content"] == heard_raw:
                            await send_client(
                                {
                                    "type": "voice_receipt",
                                    **earlier,
                                    "running": bool(_CHAT_RUNTIME.get_job(conv_sid)),
                                }
                            )
                        else:
                            await send_client(
                                {
                                    "type": "voice_commit_error",
                                    "session_id": conv_sid,
                                    "utterance_id": utterance_id,
                                    "content": "Utterance transcript conflict",
                                }
                            )
                        continue
                # STAMP the model from the first message: every turn makes the chat's pin equal the
                # model this turn REALLY runs on. That covers three cases at once: a new or
                # never-pinned chat gets the effective model (a later change of the global default
                # no longer flips a chat in progress); a broken pin (its provider lost its key and
                # fell back to the default) is replaced by the real one, so the model bar stops
                # showing a dead pin; a healthy pin resolves to itself and nothing is written. A
                # turn running on a fallback only because a card RESTS (out of quota, signed out)
                # must not swap the owner's pin for the fallback model; `_pin_to_stamp` keeps the
                # pin then.
                try:
                    pin_stamp = _pin_to_stamp(mcfg, session_row, prov, api_model)
                    if pin_stamp:
                        store.set_pinned_model(conv_sid, *pin_stamp)
                except Exception:
                    pass
                # A brain switch mid-chat makes the native thread of EVERY engine other than this
                # turn's stale at once, because it will not contain the turn about to happen.
                # Resuming it later leaves that engine blind to the part in between, and it answers
                # off topic (seen for real). The session store owns the rule (sessions.py), so an
                # engine that keeps threads is added there, not with one more clear here.
                cleared_threads = store.clear_native_threads(conv_sid, keep=engine_label)
                if cleared_threads:
                    print(
                        f"[chat] đổi engine sang {engine_label!r}, dọn mạch stale: "
                        f"{', '.join(cleared_threads)}",
                        file=sys.stderr,
                    )
                if _CHAT_RUNTIME.get_job(conv_sid):
                    if payload.get("voice") and payload.get("utterance_id"):
                        await send_client(
                            {
                                "type": "voice_busy",
                                "session_id": conv_sid,
                                "utterance_id": str(payload["utterance_id"]),
                            }
                        )
                        continue
                    if client_msg:
                        # answered with the error below, so the page stops holding it for a resend
                        await send_client(
                            {
                                "type": "chat_ack",
                                "session_id": conv_sid,
                                "client_msg_id": client_msg,
                                "dup": False,
                                "rejected": True,
                            }
                        )
                    await send_raw(
                        {
                            "type": "error",
                            "content": localefmt.chu(
                                "Phiên này đang trả lời - đợi lượt hiện tại xong đã.",
                                "This session is still answering - wait for the current turn to finish.",
                            ),
                            "session_id": conv_sid,
                        }
                    )
                    continue
                # A new message replaces a question waiting for its quota: drop the scheduled rerun,
                # or two turns would collide in one chat. To ask the old question again, the owner
                # presses "Gửi lại" on it.
                if limit_resume.REGISTRY.cancel(conv_sid):
                    await send_raw({"type": "resume", "session_id": conv_sid, "state": "cancelled"})
                voice_receipt = None
                # Row id of the owner's message in the session store (Resonance M2): the turn's goal
                # is unique per id.
                stored_mid = 0
                utterance = str(payload.get("utterance_id") or "") if payload.get("voice") else ""
                if not utterance:
                    if client_msg and store.message_by_client_id(conv_sid, client_msg):
                        # The same message arrived on another socket while this one was getting
                        # ready (no await sits between this check and the insert below, so only one
                        # copy gets through).
                        await send_client(
                            {
                                "type": "chat_ack",
                                "session_id": conv_sid,
                                "client_msg_id": client_msg,
                                "dup": True,
                                "running": bool(_CHAT_RUNTIME.get_job(conv_sid)),
                            }
                        )
                        continue
                    stored_mid = store.append_message(conv_sid, "user", user_message, client_msg_id=client_msg or None)
                    if client_msg:
                        await send_client(
                            {
                                "type": "chat_ack",
                                "session_id": conv_sid,
                                "client_msg_id": client_msg,
                                "dup": False,
                            }
                        )
                else:
                    try:
                        receipt = answer_receipt or voice_turn_protocol.commit(
                            store,
                            conv_sid,
                            utterance,
                            heard_raw,
                            str(payload.get("response_policy") or "auto"),
                            payload.get("continuation_of"),
                        )
                    except ValueError as exc:
                        await send_client(
                            {
                                "type": "voice_commit_error",
                                "session_id": conv_sid,
                                "utterance_id": utterance,
                                "content": str(exc),
                            }
                        )
                        continue
                    answer_requested = bool(answer_receipt) or bool(receipt.get("answer_requested"))
                    voice_receipt = {
                        "type": "voice_receipt",
                        **receipt,
                        "utterance_id": utterance,
                        "session_id": conv_sid,
                        "answer_requested": answer_requested,
                    }
                    # a repeat, or speech meant only to be acknowledged: confirm it and run nothing
                    if not answer_receipt and (
                        not receipt["created"] or receipt["response_policy"] == "ack_only"
                    ):
                        await send_client(voice_receipt)
                        continue
                    stored_mid = int(receipt.get("message_id") or 0)
                # The bubble still shows the hearing's raw words: send the sentence with fixed
                # names, so the owner sees what Naota understood, with the raw words small below it.
                if raw_speech:
                    await send_raw(
                        {
                            "type": "user_text",
                            "session_id": conv_sid,
                            "text": nghe_sua.split_ui_context(user_message)[1],
                            "raw": raw_speech,
                            "voice_turn_id": str(payload.get("voice_turn_id") or ""),
                        }
                    )
                turn_tag = f"chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}"
                runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, "dashboard")
                # How to open a follow-up turn in this chat: when background work this turn leaves
                # behind is done, tien_trinh_nen calls it to finish the job (add audio, check, send
                # the file...).
                _NOI_TIEP_WEB[conv_sid] = (
                    lambda _t, _d, _s=conv_sid, _b=brain: _start_followup_turn(_s, _t, _b, _d)
                )
                # The main chat CALLED this partner with a "/" command (the page sends that with
                # every message). It counts only in a partner's chat, and never pointing back at the
                # same chat.
                persona = workflow_chat.persona_cua_phien(store.get_session(conv_sid) or {})
                origin_chat = str(payload.get("origin_chat") or "").strip()
                if origin_chat == conv_sid or not persona:
                    origin_chat = ""
                ticket = {
                    "runtime_task_id": runtime_trace.task_id if runtime_trace else "",
                    "runtime_step_id": runtime_trace.step_id if runtime_trace else "",
                }
                # A workflow:<slug> chat: each message is one run of the workflow, not a question
                # for the main brain. This branch comes BEFORE Voice V2, since the Partners page has
                # no mic.
                if persona and persona[0] == "workflow":
                    # A message ABOUT the workflow itself ("update the workflow...", "merge some
                    # steps") goes to the MAIN brain, which reads and edits the workflow file,
                    # instead of becoming the `{{input}}` of a run. That happened: "review the
                    # 7-step workflow, cut steps" became the brief, the run took 640 seconds and
                    # returned an unrelated article review, on the plan's quota. The Run button in
                    # the right column sends `wf_run`, so it always runs and is never
                    # second-guessed.
                    wf_choice, wf_message = workflow_chat.quyet_dinh_luot(
                        user_message, ep_chay=bool(payload.get("wf_run"))
                    )
                    if wf_choice == "tra_loi":
                        wf_name, wf_block = _khoi_quy_trinh_mo(brain, persona[1])
                        # Say AT ONCE that no run starts: the right column still shows the last
                        # run's progress, and silence would leave the owner waiting for a run that
                        # does not exist.
                        await send_raw(
                            {
                                "type": "system",
                                "session_id": conv_sid,
                                "content": workflow_chat.tin_khong_chay(wf_name),
                            }
                        )
                        task = asyncio.create_task(
                            run_turn(
                                conv_sid, wf_block + "\n\n" + wf_message, brain, turn_tag,
                                runtime_trace,
                                bool(payload.get("attachments") or payload.get("files")),
                                goc_chat=origin_chat,
                                user_mid=stored_mid,
                                user_text=nghe_sua.split_ui_context(user_message)[1],
                            )
                        )
                    else:
                        workflow_args = (brain, turn_tag, runtime_trace, persona[1])
                        task = asyncio.create_task(
                            run_workflow_turn(
                                conv_sid, wf_message, *workflow_args, goc_chat=origin_chat
                            )
                        )
                    _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, **ticket)
                    if voice_receipt:
                        await send_client(voice_receipt)
                    continue
                has_attachments = bool(payload.get("attachments") or payload.get("files"))
                # Voice V2: a message from the MIC (`voice: true`), with the fast lane and its own
                # voice brain set in Settings, goes to run_voice_turn; everything else to run_turn
                # as before.
                voice_conf = None
                if payload.get("voice") and not has_attachments:
                    try:
                        voice_conf = voice_brain.config_from_settings(cfgmod.read_settings())
                    except Exception:
                        voice_conf = None
                    _bao_lan_nhanh_bo_qua(voice_conf)
                ledger_row = None
                if voice_conf and voice_conf.get("mode") == "fast" and voice_conf.get("provider"):
                    turn_coro = run_voice_turn(
                        conv_sid,
                        user_message,
                        brain,
                        turn_tag,
                        runtime_trace,
                        voice_conf,
                        voice_turn_id=str(payload.get("voice_turn_id") or ""),
                        giu_ban_chep=bool(utterance),
                        user_mid=stored_mid,
                    )
                else:
                    # `effort` is a level for this one message and is never saved; _do_turn ignores
                    # anything off the ladder. Naota Gate used to send it per message, it now pins
                    # the chat's effort (_gate_pin_effort).
                    turn_coro = run_turn(
                        conv_sid,
                        user_message,
                        brain,
                        turn_tag,
                        runtime_trace,
                        has_attachments,
                        goc_chat=origin_chat,
                        user_mid=stored_mid,
                        effort=str(payload.get("effort") or ""),
                    )
                    # 16/11/2026: the owner's question is put on disk with its job (`turn=`), so a
                    # restart in the middle answers it again (the ledger of turns in flight,
                    # `_resume_cut_turns`). It goes through the runtime rather than being written
                    # here, because tests run this block and `run_turn` alone with stubs.
                    ledger_row = {
                        "user_mid": stored_mid,
                        "user_message": user_message,
                        "user_text": None,
                        "brain": brain,
                    }
                if utterance:
                    turn_coro = voice_turn_protocol.run(turn_coro, store, conv_sid, utterance)
                task = asyncio.create_task(turn_coro)
                _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, **ticket, turn=ledger_row)
                if voice_receipt:
                    await send_client(voice_receipt)
            except (WebSocketDisconnect, asyncio.CancelledError):
                raise
            except Exception as failure:  # noqa: BLE001 - see the comment above the try
                await _message_failed(payload, failure)
    except WebSocketDisconnect:
        pass
    finally:
        # Only the subscriber goes; the server's jobs keep running and store their own results.
        _CHAT_RUNTIME.remove_client(client_id)


# Naota Gate: AI bên ngoài nhắn vào hội thoại qua đúng vòng chat ở trên. Lambda để test
# thay `_CHAT_RUNTIME` sau khi nạp vẫn trúng.
import chat_bridge  # noqa: E402

async def _gate_luu_luot(sid, brain, owner_text, answer):
    """Naota Gate note: an outside AI hands over what the owner told it together with the answer it already gave.
    The owner's words are stored first, then the answer takes the normal saving path of a chat turn
    (`_persist_turn`: history, conversation log, learning). No engine runs."""
    store = get_store()
    store.append_message(sid, "user", owner_text)
    return await _persist_turn(store, sid, brain, owner_text, answer)


def _gate_models() -> dict:
    """Naota Gate: what an outside AI may choose from, as the chat's model bar shows it (only cards that are
    connected, each with its catalogue), and the main model that an unpinned chat runs on."""
    settings = cfgmod.read_settings()

    def catalogue(card: dict) -> list:
        names = []
        for entry in card.get("models") or []:
            if isinstance(entry, str):
                name = entry
            else:
                spec = entry or {}
                name = str(spec.get("id") or spec.get("name") or "")
            if name:
                names.append(name)
        return names

    cards = [
        {"provider": card["id"], "name": card.get("label") or card["id"], "models": catalogue(card)}
        for card in _providers_view(settings)
        if card.get("configured")
    ]
    main_pick = _effective_main(settings)
    main_provider = main_pick.get("provider") or ""
    return {
        "providers": cards,
        "main": {
            "provider": main_provider,
            "model": main_pick.get("model") or "",
            "name": _route_name(main_provider),
        },
    }


def _gate_chat_model(sid: str) -> dict:
    """Naota Gate: the model and the effort the next turn of one chat will use. Effort is resolved like a real turn
    resolves it: the chat's own pin, then an assistant's level in its chat or Naota Core's level in a Core chat,
    then the card's setting."""
    chat = get_store().get_session(sid) or {}
    model_settings = cfgmod.read_settings().get("model", {})
    view = _route_view(model_settings, chat)
    if naota_core.is_core_channel(chat.get("channel")):
        model_pinned = bool(_core_pin(model_settings))
    else:
        model_pinned = bool(str(chat.get("pinned_provider") or "").strip())
    fallback = None
    if view.get("fallback"):
        fallback = {"provider": view["provider"], "model": view["model"], "name": view["name"]}
    return {
        "provider": view["selected_provider"],
        "model": view["selected_model"],
        "name": view["selected_name"],
        "pinned": model_pinned,
        "effort": view.get("reasoning") or model_routing.DEFAULT_LEVEL,
        "effort_pinned": bool(str(chat.get("pinned_reasoning") or "").strip()),
        "runs_on": fallback,
        "note": view.get("content") or "",
    }


async def _gate_pin_effort(sid: str, level: str) -> dict:
    """Naota Gate: the chat's Effort chip, driven from outside. An empty level returns the chat to its settings.
    Only this chat changes; an assistant's own level and the card settings are left alone."""
    wanted = (level or "").strip()
    if wanted and wanted not in engine.REASONING_LEVELS:
        return {"ok": False, "error": "invalid effort"}
    saved = await asyncio.to_thread(get_store().set_pinned_reasoning, sid, wanted)
    if not saved:
        return {"ok": False, "error": "conversation not found"}
    return {"ok": True, "pinned_reasoning": wanted or None}


async def _gate_bao(sid: str, brain: str, body: str, label: str, dedup: str) -> bool:
    """Naota Gate: a finished task's answer goes into the bell, which also rings the phone, like a long turn."""
    posted = await _bo_vao_hom_thu(
        f"{WEB_CHAT_PREFIX}{sid}",
        body,
        kind="answer",
        label=label,
        source="job",
        brain=_brain_key(brain or "brain"),
        dedup=dedup,
        push_if_away=True,
    )
    return bool(posted) and not posted.get("dropped")


def _gate_base_url() -> str:
    """Naota Gate: the public https address used in the Naota Sync install command, "" when it is not known (the
    tool then asks the outside AI, which knows where it connected). routes/domain.py decides: the domain from
    Settings, then DOMAIN_NAME, then the address the login page discovered."""
    from routes import domain as domain_routes

    return domain_routes.public_base_url()


async def _gate_pin_model(sid: str, provider: str, model: str):
    """Naota Gate: pin a chat's model like the chat's model bar. An outside AI never lifts a plan pause, so
    lift_lock stays off. `_pin_chat_model` sits further down with the /sessions routes and is found at call time."""
    return await _pin_chat_model(sid, provider, model, lift_lock=False)


# The socket and the runtime are handed over as lambdas so a test that swaps `_chat_socket` or `_CHAT_RUNTIME`
# after import is still the one being called.
chat_bridge.gan(
    lambda ws: _chat_socket(ws),
    lambda: _CHAT_RUNTIME,
    _gate_luu_luot,
    models=_gate_models,
    model_cua=_gate_chat_model,
    bao=_gate_bao,
    base_url=_gate_base_url,
    pin_effort=_gate_pin_effort,
    ghim=_gate_pin_model,
)


# ---- Code tab: the real terminal ----------------------------------------------------------------
# The only way in is the WebSocket below, and it asks for the same login cookie as /ws, nothing else. API tokens
# are deliberately refused: a `full` token exists so scripts can call REST, and accepting it here would make every
# leaked token a shell on the server. The pty, the process and the screen buffer live in server/terminal.py.
import routes.terminal_socket as terminal_socket_routes  # noqa: E402

terminal_socket_routes.register(app, terminal_socket_routes.TerminalSocketDeps(
    brain_root=lambda brain: _brain_root(brain),
    fallback_cwd=lambda: CLAUDE_CWD,
))
_terminal_cwd = terminal_socket_routes.start_folder  # test_terminal_cmd_goc reads main._terminal_cwd


# ---- Chats: list, open, search, pins, assets, model and level of a chat (routes/chat_sessions.py) ----
# `_pending_work_texts` stays here because tests replace it on main, and `_pin_chat_model` because Naota
# Gate pins a chat's model through it too; the routes reach both through the lambdas below.
def _pending_work_texts() -> list:
    """Text of every piece of background work that could still need a file sent in a chat: unfinished Kanban tasks
    plus the reminders and loops of every brain. A read error propagates, so the delete keeps all files instead."""
    collected = list(tasks_feature.store.open_task_texts())
    for root in _background_brains():
        naota_dir = Path(root) / "Naota"
        candidates = [naota_dir / "reminders.json"]
        loop_dir = naota_dir / "loops"
        if loop_dir.is_dir():
            candidates += sorted(loop_dir.glob("*.md"))
        collected += [item.read_text(encoding="utf-8", errors="replace") for item in candidates if item.is_file()]
    return collected


async def _pin_chat_model(session_id: str, provider: str, model: str, brain=None, agent_pin: bool = False,
                          lift_lock: bool = True) -> dict:
    """Pin the model of one chat, as its model bar does; an empty provider goes back to following the main model.
    Used by POST /sessions/{id}/model and by Naota Gate, where an outside AI picks the model of the chat it writes in.
    Failures come back as {"ok": False, "status", "error"}.

    In a Naota Core chat the pin is Naota Core's as a whole (`model.core_provider/core_model`, see `_core_pin`). With
    `agent_pin` (the owner's own choice on the chip) in an assistant's chat, the assistant's chat pin follows too, so
    its next chats open on it; an empty provider clears both and the assistant's settings apply again. Background work
    of the assistant always keeps the model in its settings."""
    chosen = (provider or "").strip()
    if chosen:
        if not _provider_def(chosen):
            return {"ok": False, "status": 400, "error": localefmt.chu(f"provider không tồn tại: {chosen}",
                                                                       f"provider does not exist: {chosen}")}
        # Choosing a model means "use this one", so its old quota mark is dropped. A pause set by the provider's lock
        # (plan_ban) is lifted only by the owner: Naota Gate passes lift_lock=False.
        _clear_pin_limit(chosen, lift_lock=lift_lock)
    row = get_store().get_session(session_id)
    if row and naota_core.is_core_channel(row.get("channel")):
        core = await _set_core_pin(chosen, model)
        if (row.get("pinned_provider") or "").strip():
            get_store().set_pinned_model(session_id, "", "")   # an old stamp on this chat must not look like a pin
        return {"ok": True, "pinned_provider": core["provider"] or None, "pinned_model": core["model"] or None,
                "scope": "core"}
    if not get_store().set_pinned_model(session_id, chosen, model, brain=brain, by_owner=bool(chosen)):
        return {"ok": False, "status": 404, "error": localefmt.chu("phiên không tồn tại", "session does not exist")}
    result = {"ok": True, "pinned_provider": chosen or None, "pinned_model": (model or "").strip() or None}
    if not (row and agent_pin):
        return result
    persona = workflow_chat.persona_cua_phien(row)
    if not persona or persona[0] != "agent":
        return result
    agent_brain = row.get("brain") or brain or "brain"
    if chosen:
        await asyncio.to_thread(_set_agent_chat_pin, agent_brain, persona[1], chosen, model)
    else:
        # Following the assistant's settings again restores its model AND its thinking level, here and in every chat
        # with it that made no choice of its own.
        await asyncio.to_thread(_clear_agent_chat_pins, agent_brain, persona[1])
        await asyncio.to_thread(get_store().set_pinned_reasoning, session_id, "")
    result["scope"] = "agent"
    return result


import routes.chat_sessions as chat_sessions_routes  # noqa: E402

chat_sessions_routes.register(app, chat_sessions_routes.ChatSessionsDeps(
    get_store=lambda: get_store(),
    brain_key=lambda *a, **k: _brain_key(*a, **k),
    brain_keys=lambda *a, **k: _brain_keys(*a, **k),
    brain_root=lambda *a, **k: _brain_root(*a, **k),
    brain_ui_value=lambda *a, **k: _brain_ui_value(*a, **k),
    agents_dir=lambda *a, **k: _agents_dir(*a, **k),
    workflows_dir=lambda *a, **k: _workflows_dir(*a, **k),
    agent_md_path=lambda *a, **k: _agent_md_path(*a, **k),
    read_md=lambda *a, **k: _read_md(*a, **k),
    write_md=lambda *a, **k: _write_md(*a, **k),
    files_rel=lambda *a, **k: _files_rel(*a, **k),
    files_root=lambda *a, **k: _files_root(*a, **k),
    safe_serve_path=lambda *a, **k: _safe_serve_path(*a, **k),
    asset_target=lambda *a, **k: _asset_target(*a, **k),
    asset_missing=lambda: _asset_missing(),
    form_flag_on=lambda value: _form_flag_on(value),
    dm_agent_key=lambda *a, **k: _dm_agent_key(*a, **k),
    agent_reasoning=lambda meta: _agent_reasoning(meta),
    agent_chat_level=lambda *a, **k: _agent_chat_level(*a, **k),
    agent_chat_row=lambda *a, **k: _agent_chat_row(*a, **k),
    core_pin=lambda mcfg: _core_pin(mcfg),
    core_reasoning=lambda mcfg: _core_reasoning(mcfg),
    pin_health=lambda *a, **k: _pin_health(*a, **k),
    route_view=lambda *a, **k: _route_view(*a, **k),
    pin_chat_model=lambda *a, **k: _pin_chat_model(*a, **k),
    set_agent_chat_reasoning=lambda *a, **k: _set_agent_chat_reasoning(*a, **k),
    pending_work_texts=lambda: _pending_work_texts(),
    owner_turn_channels=lambda: OWNER_TURN_CHANNELS,
    staging=lambda: STAGING,
    img_exts=lambda: IMG_EXTS,
    chat_runtime=lambda: _CHAT_RUNTIME,
    adaptive_context=lambda: _ADAPTIVE_CONTEXT,
    agent_meta_lock=lambda: _AGENT_META_LOCK,
    agent_reasoning_default=lambda: AGENT_REASONING_DEFAULT,
))
from routes.chat_sessions import (  # noqa: E402,F401  (tests and the rest of main read main.<name>)
    chat_route,
    sessions_get,
    sessions_list,
    sessions_meta,
    sessions_new,
)
_agent_history_channels = chat_sessions_routes.agent_history_channels  # noqa: E402
_unread_skip = chat_sessions_routes.unread_skip  # noqa: E402
_partner_unread = chat_sessions_routes.partner_unread  # noqa: E402
_dm_agent_react = chat_sessions_routes.dm_agent_react  # noqa: E402
_gan_reaction = chat_sessions_routes.attach_reactions  # noqa: E402
_ts_trong_brain = chat_sessions_routes.inside_brain  # noqa: E402
_sessions_meta_sync = chat_sessions_routes.sessions_meta_sync  # noqa: E402
_project_text_refused = chat_sessions_routes.secret_text_refusal  # noqa: E402


# ---- Projects: groups of chats the owner makes (routes/projects.py) ------------------------------
import routes.projects as projects_routes  # noqa: E402

projects_routes.register(app, projects_routes.ProjectsDeps(
    get_store=lambda: get_store(),
    brain_keys=lambda *a, **k: _brain_keys(*a, **k),
    asset_target=lambda *a, **k: _asset_target(*a, **k),
    asset_missing=lambda: _asset_missing(),
    repo_names_form=lambda raw: _repo_names_form(raw),
    repos_prepare=lambda *a, **k: _repos_prepare(*a, **k),
))


# ============================================================
# OLLAMA ON THE OWNER'S OWN MACHINE, AND THE OPENAI COMPATIBLE CARD
# ============================================================
# Both cards are typed in by hand on the Models page; routes/home_ollama.py holds their routes
# and the helpers the two Compatible cards share. Registered here to keep the route order.
import routes.home_ollama as home_ollama_routes  # noqa: E402

home_ollama_routes.register(app, home_ollama_routes.HomeOllamaDeps(
    deploy_mode=lambda: _deploy_mode(),
    host_platform=lambda: _host_platform(),
    models_cache=lambda: _PROV_MODELS_CACHE,
    merge_keep_order=lambda *lists: _gop_giu_thu_tu(*lists),
))
# Old names, read by the runtime page wiring below and by tests.
from routes.home_ollama import (  # noqa: E402,F401
    bad_key as _bad_key_refusal,
    connection as _ollama_local_conn,
    openai_compat_connect,
    read_form as _compat_form,
    refusal as _compat_refusal,
    save_fields as _ollama_local_save,
    store_gateway as _compat_store_gateway,
    try_model as _compat_try_model,
    typed_specs as _ollama_local_saved_specs,
)


def _ollama_local_effective_specs(endpoint: str) -> dict:
    """RAM and GPU figures the model suggestions start from.

    What the owner typed wins, since they may know of a container cap or memory kept free that
    no probe sees. Otherwise the machine is probed, but only when the address is surely this very
    machine (`ollama_local.same_host`): Ollama never reports its host's hardware."""
    typed = _ollama_local_saved_specs()
    if typed.get("source") == "manual" and (typed.get("ram_gb") or 0) > 0:
        return typed
    if ollama_local.same_host(endpoint):
        return ollama_local.detect_specs()
    return {"source": "unknown", "ram_gb": 0, "has_gpu": False, "vram_gb": 0}


# ---- Muse: a Models page card connected by pasting the cookie of a Muse account ----
# Accounts and cookies are held by Muse Gateway (server/muse.py). These routes pass the owner's clicks on to its admin
# API and keep only two things in settings: whether the card is on (`muse_on`) and, when the gateway runs on another
# machine or container, its address and admin key.
#
# Muse, the Anthropic-compatible gateway, Ollama on the owner's machine and the /runtime/* saving controls live in
# routes/runtime_page.py. It is registered HERE because route_table.json pins the route order. Everything goes over
# as a lambda, so names are looked up in main at call time and test patches of main.<name> still reach the module.
import routes.runtime_page as runtime_page_routes  # noqa: E402

runtime_page_routes.register(app, runtime_page_routes.RuntimePageDeps(
    context_runtime=lambda: _CONTEXT_RUNTIME,
    chat_runtime=lambda: _CHAT_RUNTIME,
    capability_registry=lambda: _CAPABILITY_REGISTRY,
    models_cache=lambda: _PROV_MODELS_CACHE,
    provider_defs=lambda: PROVIDER_DEFS,
    limit_engine_provider=lambda: _LIMIT_ENGINE_PROVIDER,
    engine_hint_by_provider=lambda: _NHA_SANG_ENGINE,
    input_price_table=lambda: _GIA_INPUT_1M,
    api_stream=lambda: _api_stream,
    chat_provider=lambda section: _chat_provider(section),
    provider_def=lambda provider: _provider_def(provider),
    effective_main=lambda cfg: _effective_main(cfg),
    set_main_model=lambda *args: _set_main_model(*args),
    connected_cards=lambda cfg: _routing_connected_ids(cfg),
    compat_refusal=lambda *texts: _compat_refusal(*texts),
    compat_form=lambda *args: _compat_form(*args),
    compat_try_model=lambda *args: _compat_try_model(*args),
    compat_store_gateway=lambda *args: _compat_store_gateway(*args),
    bad_key_refusal=lambda status: _bad_key_refusal(status),
    model_ids=lambda body: _model_ids(body),
    merge_keep_order=lambda *lists: _gop_giu_thu_tu(*lists),
    ollama_conn=lambda: _ollama_local_conn(),
    ollama_specs=lambda endpoint: _ollama_local_effective_specs(endpoint),
    ollama_save=lambda changes: _ollama_local_save(changes),
    form_flag_on=lambda value: _form_flag_on(value),
    prompt_breakdown=lambda brain: do_phan_bo_prompt(brain),
    estimate_savings=lambda brain: _uoc_tinh_tiet_kiem(brain),
    shortcut_misses=lambda turns: _vi_sao_chua_di_tat(turns),
    subscription_limit_event=lambda raw, hint: _subscription_limit_event(raw, hint),
    quota_dominates=lambda raw: _het_luot_ap_dao(raw),
    session_store=lambda: get_store(),
    readonly_orchestrator=lambda: _get_readonly_orchestrator(),
))
# Names the chat code, the Usage page code and the tests read as main.<name>.
from routes.runtime_page import (  # noqa: E402,F401
    QUOTA_OWNER_OF,
    RUNTIME_PRESETS,
    _canary_inert_reason,
    _canary_keys,
    _fallback_brain_labels,
    _step_subscription_limit,
    _subscription_limit_message,
    anthropic_compat_connect,
    canary_set_decision,
    current_preset,
    runtime_canary_set,
    runtime_mode_set,
    runtime_preset_set,
    runtime_quota_apply,
)
_saving_level_notes = runtime_page_routes.saving_level_notes
_ten_model_chinh = runtime_page_routes.main_model_name
_gia_input_1m = runtime_page_routes.input_price
_do_duoc_tiet_kiem = runtime_page_routes.measured_savings
_engine_runtime_view = runtime_page_routes.engine_runtime_view
_shrink_messages = runtime_page_routes.shrink_messages
_LIMIT_KIND_LABEL = runtime_page_routes.LIMIT_KIND_LABELS
_LIMIT_KIND_LABEL_EN = runtime_page_routes.LIMIT_KIND_LABELS_EN
_limit_autoshrink_message = runtime_page_routes.limit_autoshrink_message
_loi_het_luot_cua_buoc = runtime_page_routes.step_quota_notice
runtime_muc = runtime_page_routes.runtime_level


# The quota notice check, the ranking of shortcut misses and the context line under an answer
# moved to routes/runtime_page.py as well. The chat code calls them under these names.
from routes.runtime_page import (  # noqa: E402,F401
    _ctx_frame,
    quota_dominates as _het_luot_ap_dao,
    shortcut_misses as _vi_sao_chua_di_tat,
)


def _subscription_limit_event(raw: str, engine_hint: str):
    """(sentence for the owner, the SubscriptionLimit) for an "out of plan quota" error, and
    ("", None) for anything else. The chat uses both halves: the sentence to show, the reset time
    to plan a retry."""
    try:
        reached = limit_learner.parse_subscription_limit(raw, engine_hint=engine_hint)
        if not reached:
            return "", None
        others = _fallback_brain_labels(getattr(reached, "engine", "") or engine_hint)
        return model_limits.subscription_blocked_hint(reached, others), reached
    except Exception:   # noqa: BLE001 - wording an error must never raise one
        return "", None


# Still here: tests read the estimate below and the price table after it as written in the source.
async def _uoc_tinh_tiet_kiem(brain: str = "brain") -> dict:
    """Estimated percentage of tokens per request each saving level saves, measured on the REAL prompt of this brain.

    Three figures:
      - Off: the whole CLAUDE.md, memory index, skill block and tool descriptions.
      - Optimized: the small capsule plus the base the compiler keeps, plus tool descriptions.
      - Max: a simple question goes with the capsule alone; everything else goes as Optimized.

    The base of Optimized (`source_fallback_contract`, always sent by adaptive_context_runtime.prepare) depends on the
    brain: an API engine sends `build_adaptive_source_prompt` (no CLAUDE.md) plus the whole channel block, while a
    subscription engine keeps CLAUDE.md on purpose (`_subscription_system_prompt`) and drops only the memory index and
    skill block. Leaving that base out once claimed 84% savings on Claude Code, where a real turn sent about as much as
    Off, and the running tally (`usage_saving.tiet_kiem`) multiplied the error by every turn. Memory and skills loaded
    per question vary and are not counted.

    The characters-per-token ratio is the runtime's own, so the figures agree with the rest of the app. It stays an
    ESTIMATE (every provider counts tokens its own way, accented Vietnamese costs more), and the page says so."""
    # Called directly (tests), the default is still the Query(...) object rather than a string; without this guard the
    # whole table would silently come back empty.
    if not isinstance(brain, str) or not brain.strip():
        brain = "brain"
    try:
        runtime_cfg = cfgmod.read_settings().get("context_runtime") or {}
        ratio = max(1.0, float(runtime_cfg.get("estimate_chars_per_token") or 3.0))
    except Exception:  # noqa: BLE001 - informational, must not break the page
        ratio = 3.0

    def tokens_of(text) -> int:
        return int(math.ceil(len(str(text or "")) / ratio))

    def channel_block() -> str:
        return channel_context.build_channel_block(
            "dashboard", {"session_id": "uoc-tinh"}, telegram_running=bool(_TG_BOT),
            port=_naota_port(), brain_root=_brain_root(brain))

    try:
        # build_system_prompt walks the skill tree and reads files (about 18 ms), so it runs on a thread.
        full_prompt = await asyncio.to_thread(lambda: build_system_prompt(brain) + channel_block())
    except Exception:  # noqa: BLE001
        return {}
    full = tokens_of(full_prompt)
    # The kind of brain in use decides what base Optimized still sends and whether Max has a shortcut at all. Read
    # from the real settings, never assumed (see fast_hop below).
    try:
        settings = cfgmod.read_settings()
        kind = _chat_provider(settings.get("model", {}) or {})[1]
        canary = (settings.get("context_runtime") or {}).get("canary") or {}
        shortcut_kinds = [str(item) for item in (canary.get("provider_kinds") or ["api"])]
    except Exception:  # noqa: BLE001 - informational, must not break the page
        kind, shortcut_kinds = "api", ["api"]
    try:
        compiler = context_compiler
        builder = compiler.ContextCompiler
        capsule = tokens_of(compiler.CORE_CONTRACT
                            + "Runtime identity: provider=x; model=y. "
                            + builder._channel_contract("dashboard")
                            + builder._profile_section(compiler.owner_profile())   # the capsule carries the profile
                            + compiler.dong_ho()
                            + builder._output_contract_text("dashboard"))
    except Exception:  # noqa: BLE001
        return {}

    def kept_base() -> str:
        """What Optimized still sends besides the capsule, built the way `_phase8_base` (API) and
        `_subscription_system_prompt` (subscription) build it, memory and skills being loaded per question."""
        if kind == "api":
            return build_adaptive_source_prompt(brain) + channel_block()
        return build_system_prompt(brain, include_memory=False, include_skills=False) + channel_block()

    try:
        base = tokens_of(await asyncio.to_thread(kept_base))
    except Exception:  # noqa: BLE001
        return {}
    try:
        # discover_all gives the list after the lazy layer, i.e. what really gets sent; the full catalog would inflate
        # the saving.
        tool_spec, _routes = await mcp_hub.discover_all(mode="full", vault_root=_brain_root(brain))
        tools = tokens_of(json.dumps(tool_spec, ensure_ascii=False))
    except Exception:  # noqa: BLE001 - without tools, count the rest rather than drop the table
        tools = 0

    baseline = max(1, full + tools)

    def percent_saved(per_request: int) -> int:
        return max(0, min(99, round((1 - per_request / baseline) * 100)))

    # The Max shortcut only runs where its provider_kinds allow (API keys by default, later also the ChatGPT plan).
    # This reads that list instead of hard coding "api": a hard coded check once kept labelling a freshly opened level
    # as "not for your brain".
    fast_hop = kind in shortcut_kinds
    optimized = capsule + base + tools
    maximum = capsule if fast_hop else optimized
    saving_note, max_note = _saving_level_notes(kind, fast_hop)
    levels = {
        "off": {"token_moi_request": baseline, "phan_tram": 0, "ap_dung": True,
                "ghi_chu": localefmt.chu("Gửi nguyên bộ luật, bộ nhớ và danh sách skill mỗi lượt.",
                                         "Sends the full rules, memory and skill list every turn.")},
        "saving": {"token_moi_request": optimized, "phan_tram": percent_saved(optimized), "ap_dung": True,
                   "ghi_chu": saving_note},
        "max": {"token_moi_request": maximum, "phan_tram": percent_saved(maximum), "ap_dung": fast_hop,
                "ghi_chu": max_note},
    }
    return {
        "chu_ky_ky_tu_tren_token": ratio,
        "la_uoc_luong": True,
        "kind_bo_nao": kind,
        "chi_tiet": {"claude_md_va_bo_nho": full, "capsule": capsule, "nen_giu_lai": base, "mo_ta_cong_cu": tools},
        # Per-turn cost for the running tally (usage_saving.tiet_kiem). Only simple questions take the Max shortcut and
        # how many do is unknown here, so Max is counted at the Optimized price; pricing every turn at the shortcut
        # overstated the tally. The measured section shows what the shortcut really saved.
        "phi_tinh_cong_don": {"off": baseline, "saving": optimized, "max": optimized},
        "muc": levels,
    }


# REFERENCE price in USD for one million INPUT tokens, only to turn saved tokens into money ("about 40k a month" says
# more than "38% less"). Prices change every few months, so the page calls it an estimate and the owner can set their
# own figure in settings.model.gia_input_1m.
#
# Keys match as SUBSTRINGS of the model name, longest first, so "claude-opus-5" takes "opus-5" rather than the bare
# "opus" or the fallback. Claude is priced per generation: Opus dropped from $15 to $5 from 4.5 on, Fable costs more
# ($10), and one shared "opus" row would be off threefold either way. The bare "opus" row covers 4.1 and earlier.
_GIA_INPUT_1M = {
    # Anthropic
    "fable": 10.0,
    "mythos": 10.0,
    "opus-5": 5.0,
    "opus-4-8": 5.0,
    "opus-4-7": 5.0,
    "opus-4-6": 5.0,
    "opus-4-5": 5.0,
    "opus": 15.0,
    "sonnet-5": 2.0,
    "sonnet": 3.0,
    "haiku": 1.0,
    # OpenAI
    "gpt-6.3-astra": 8.0,
    "gpt-6.2-astra": 8.0,
    "gpt-5-mini": 0.25,
    "gpt-5": 1.25,
    "gpt-4o-mini": 0.15,
    "gpt-4o": 2.5,
    "o3": 2.0,
    # Google, the same figures as the "_gemini" note of usage_pricing.json. Without the 3 and 4 rows those models fell
    # to the bare "gemini" price and looked 5 to 13 times cheaper than they are.
    "gemini-2.5-pro": 1.25,
    "gemini-2.5-flash": 0.30,
    "gemini": 0.30,
    "gemini-3": 2.0,
    "gemini-3.5-flash-lite": 0.30,
    "gemini-4": 4.0,
    "gemini-4-hydrogen": 1.5,
    # Others
    "deepseek": 0.30,
    "llama": 0.10,
    "qwen": 0.20,
    "mistral": 0.20,
    "grok": 2.0,
}


# Agent provider (AGENT_PROVIDERS) to the engine name limit_learner understands. Plain API key providers have none:
# plan quotas only concern the subscription engines, and a guessed name would tell the owner to renew the wrong plan.
# The table lives in limit_learner so the Kanban queue (tasks.py) shares it; this name serves callers in this file.
_NHA_SANG_ENGINE = limit_learner.ENGINE_HINT_BY_PROVIDER


# ============================================================
# Telegram bot: talk to Naota from Telegram (engine from Settings; the CLI engines bring their MCP)
# ============================================================
_TG_BOT = None


# Sessions per chat key, the two maps that outlive a restart and the small judgements of a channel
# turn live in telegram_core.py. The shell of a turn, the brain switch and conversation rotation
# stay below, where tests read their text.
import telegram_core  # noqa: E402

telegram_core.wire(telegram_core.TelegramCoreDeps(
    telegram_bot=lambda: _TG_BOT,
    thread_engines=lambda: _TG_ENGINE_MACH,
    brains_dir=lambda: BRAINS_DIR,
    loop_config=lambda: _read_loop_config(),
    atomic_write=lambda *a, **k: _atomic_write_text(*a, **k),
    api_stream=lambda *a, **k: _api_stream(*a, **k),
    note_api_limit=lambda *a, **k: _note_api_limit(*a, **k),
    note_pin_limit=lambda *a, **k: _note_pin_limit(*a, **k),
    signin_lost_text=lambda *a, **k: _signin_lost_text(*a, **k),
    model_text=lambda text: _ModelText(text),
    subscription_limit_event=lambda raw, hint: _subscription_limit_event(raw, hint),
))
# Old names used across main.py, other modules (through wiring) and tests.
from telegram_core import (  # noqa: E402,F401
    BRAIN_MAP as _TG_BRAIN_MAP,
    BRAIN_MAP_PATH as _TG_BRAIN_PATH,
    OWNER_TURN_CHANNELS,
    SESSIONS as _TG_SESS,
    SID_MAP as _TG_SID_MAP,
    SID_MAP_PATH as _TG_SID_PATH,
    agent_session_key as _agent_sess_key,
    channel_engine_label as _channel_engine_label,
    chat_brain as _tg_brain,
    chat_busy as _tg_chat_busy,
    chat_session as _tg_session,
    compact_in_background as _tg_compact_bg,
    detach_threads as _tg_ngat_mach,
    forget_sid as _tg_quen_sid,
    is_turn_question as _is_turn_question,
    load_brain_map as _tg_load_brain_map,
    load_sid_map as _tg_load_sid_map,
    manual_session_probe as _manual_session_probe,
    manual_session_undo as _manual_session_undo,
    overload_failure as _tg_busy_out,
    quota_failure as _tg_quota_out,
    remember_sid as _tg_remember_sid,
    save_brain_map as _tg_save_brain_map,
    save_sid_map as _tg_save_sid_map,
    signin_card as _tg_signin_card,
    stamp_bot_turn as _stamp_bot_turn,
    store_channel as _owner_store_channel,
    stored_history as _tg_lich_su_kho,
    tool_trace_on,
    turn_account as _tg_turn_account,
    unmask_signin_answer as _tg_signin_answer,
    without_delivered as _without_delivered,
)
import bot_gateway  # noqa: E402 - every owner chat channel reads the tool trail switch through it
bot_gateway.set_trace_source(tool_trace_on)


def _naota_port() -> int:
    # A plain function of main.py on purpose: the improvement trial dashboard checks that it is
    # compiled from this file (improvement_trial_dashboard._VERIFIED_HOST_FUNCTIONS).
    try:
        return int(os.getenv("NAOTA_PORT", "7777"))
    except ValueError:
        return 7777


# The engines that keep their own conversation thread in an object stored on `sess`, as (engine label, session key).
# One shared table, because lists written out by hand at each place kept missing one: `cli` was once missing from the
# provider switch and `antigravity` from all three places.
_TG_ENGINE_MACH = (("cli", "cli"), ("codex", "codex"), ("grok-cli", "grok"),
                   ("antigravity-cli", "antigravity"))


def _tg_set_brain(chat_id, brain_path):
    """Move one Telegram chat to another brain and reset its context, since another brain means other memory and
    skills and an old thread would mix two vaults. Both the live session and the durable map are updated."""
    sess = _tg_session(chat_id)
    sess["brain"] = str(brain_path)
    try:
        _TG_BRAIN_MAP[str(chat_id or "default")] = Path(str(brain_path)).name
        _tg_save_brain_map()
    except Exception:
        pass
    _tg_ngat_mach(sess)    # every engine's thread, not only Claude Code and Codex
    sess.update({"or": None, "last": None, "sid": None})   # another brain is another conversation
    _tg_quen_sid(sess)     # and the durable link too, or a restart would reconnect to the old brain's chat


# ---- Rotating Telegram conversations: a long pause or a long conversation starts a new one ----
# On the dashboard people press "+ New conversation", but almost nobody types /reset on Telegram, so one chat id stayed
# in one conversation for as long as the server ran. Opening it pulled in thousands of messages: openStoredSession
# (dashboard/app.js) draws every message and the "Show more" button only pages the LIST of conversations. Rotation
# turns one endless conversation into many finite ones, which that button already handles.
#
# Only the STORED record rotates. The engine context (Claude CLI's sess['cli'], the Codex thread, sess['or'] of the API
# path with its own compact_mem) is untouched, so on Telegram nothing is forgotten; only the dashboard sees chunks.
_TG_CONV_IDLE_S = 12 * 3600      # a pause longer than this opens a new conversation on the next turn
_TG_CONV_MAX_MSGS = 200          # about 100 exchanges: a new conversation even while chatting non-stop
_TG_CONV_ARCHIVE_DAYS = 30       # conversations idle this long are archived


def _tg_conv_sid(store, sess, brain, engine_label, model, channel="telegram"):
    """The stored conversation for this turn, rotated by the two limits above.

    `channel` is the turn's REAL channel: the `_tg_answer` shell serves Telegram, Zalo, the CLI and dedicated bots, and
    a hard coded "telegram" once labelled them all "TG" in History so channel filters and `bot:<slug>` labels never
    matched.

    `sess['sid']` lives in RAM only, so after a restart the durable `_TG_SID_MAP` (see `_TG_SID_PATH`) reconnects the
    chat to its old record. A reconnected id still goes through the rotation limits: idle over 12 hours or longer than
    200 messages still starts a new chunk. A brain change and /reset call `_tg_quen_sid`, which drops the link too."""
    where = channel or "telegram"
    sid = sess.get("sid") or _TG_SID_MAP.get(str(sess.get("key") or ""))
    reason = "chưa có phiên nào cho chat này"
    # A rotated-out conversation hands its project to the next chunk (it is the same conversation). A missing record
    # or a brain change never carries it.
    carry_project = ""
    row = store.get_session(sid) if sid else None
    if sid and not row:
        reason = f"bản ghi {sid[:8]} không còn trong kho (đã xoá trên dashboard?)"   # deleted on the dashboard
    elif row and (row.get("brain") or "") and row["brain"] not in _brain_keys(brain):
        # The brain changed while the server was down (Settings, or a renamed brain). Continuing would let
        # `get_or_create` quietly rewrite the record's brain and mix two brains' conversations, so start a new chunk.
        # `_brain_keys`, not `_brain_key`: channels once wrote different spellings of the same brain, and a strict
        # comparison opened a new conversation on EVERY turn. An empty column means unknown, not different.
        reason = (f"brain của bản ghi {sid[:8]} là {row.get('brain')!r}, "
                  f"lượt này là {_brain_key(brain)!r}")
        row = None
    elif row:
        # Rotate only on EVIDENCE of age or length; missing figures keep the conversation, or an unexpectedly empty
        # column would open one conversation per turn.
        idle = time.time() - float(row.get("updated_at") or time.time())
        count = int(row.get("msg_count") or 0)
        if idle >= _TG_CONV_IDLE_S or count >= _TG_CONV_MAX_MSGS:
            reason = f"phiên cũ nghỉ {idle / 3600:.1f} tiếng, dài {count} tin"
            carry_project = str(row.get("project_id") or "")
            row = None
    if row:
        # An agent chat opened before it carried its agent (`telegram` instead of `telegram@<slug>`) moves to the agent's
        # label now, so it shows in that agent's history without waiting for a rotation.
        plain = str(channel or "").split("@", 1)[0]
        if channel and plain and plain != channel and str(row.get("channel") or "") == plain:
            try:
                store.relabel_channel(sid, plain, channel)
            except Exception as exc:  # noqa: BLE001 - a label must never cost the turn
                print(f"[{channel} relabel] {type(exc).__name__}: {exc}", file=sys.stderr)
        # Still in use: refresh engine and model, which /model may just have changed.
        sess["sid"] = store.get_or_create(sid, brain=_brain_key(brain), engine=engine_label, model=model)
        _tg_remember_sid(sess, sess["sid"])
        return sess["sid"]
    # `_brain_key`: Telegram holds a brain PATH while the dashboard sends the short name, and storing either as is made
    # the sidebar miss Telegram conversations.
    sess["sid"] = store.create_session(brain=_brain_key(brain), engine=engine_label, model=model, channel=where)
    _tg_remember_sid(sess, sess["sid"])
    if carry_project:
        try:
            if store.get_project(carry_project):   # a project deleted in the meantime is not brought back
                store.set_project(sess["sid"], carry_project)
        except Exception as exc:  # noqa: BLE001 - losing the label must not lose the turn
            print(f"[{where} project carry] {type(exc).__name__}: {exc}", file=sys.stderr)
    # Log WHY a new conversation started: History only shows a run of short conversations, with no hint whether the
    # 12 hour rule, a brain mismatch or a failed durable link cut them.
    print(f"[{where}] mở phiên mới {sess['sid'][:8]} cho chat {sess.get('key')}: {reason}", file=sys.stderr)
    # Archive on rotation (rare, every few days), never on each turn, and only the channel that rotated.
    try:
        archived = store.archive_stale(where, time.time() - _TG_CONV_ARCHIVE_DAYS * 86400)
        if archived:
            print(f"[{where}] cất {archived} phiên nguội quá {_TG_CONV_ARCHIVE_DAYS} ngày vào kho lưu",
                  file=sys.stderr)
    except Exception as exc:
        print(f"[{where} archive] {type(exc).__name__}: {exc}", file=sys.stderr)
    return sess["sid"]


# Read by the stored history rebuild of the channel turns (and by tests); kept after
# `_tg_conv_sid` on purpose, see telegram_core.REPLAY_MAX_MESSAGES.
from telegram_core import REPLAY_MAX_MESSAGES as _TG_MOI_LAI_MAX  # noqa: E402,F401


def _tg_signin_out(out: str, prov: str, account: str = None) -> bool:
    """True when a channel turn failed because the plan card lost its sign-in; the card is then marked signed out
    (`_note_signin_lost`) so the next hop and later turns skip it."""
    lost = _signin_lost_text(prov, out)
    if lost:
        _note_signin_lost(prov, account=account, text=out)
    return bool(lost)


async def _tg_answer(text, meta=None, progress=None, channel="telegram", bot=None,
                     phien_kho="", ghi_kho=True, agent=None, project_id=""):
    """Shell of one turn that does not come over the dashboard websocket: find the stored session,
    run the engine, store the turn.

    Every non-web surface goes through here (Telegram, Zalo, dedicated bots, the CLI via `channel`,
    voice jobs). It is deliberately one shell with parameters, because it alone knows how to match
    sessions, write conversation memory, attach the runtime trace and score quality; a second copy
    would leave its turns out of /sessions and out of self-learning, which is exactly the gap
    Telegram once had.

    Core contract: a dict is a real answer and gets stored; a string is an error message and does
    not.

    `phien_kho` / `ghi_kho` let a caller borrow the shell without its own session matching. By
    default `chat_id` maps to a stored session (opened on demand), right for Telegram, Zalo and the
    CLI where a chat id is a lasting conversation. Voice background jobs use a one-off chat id each
    (so two jobs never queue on one engine thread) and would otherwise spawn a stack of one-message
    conversations: they pass the live chat as `phien_kho` and `ghi_kho=False` because they store
    results themselves (`push_to_chat`), so history is only read.

    `agent` = {"brain", "slug"}, already validated (`_cli_agent`): an owner turn run with one
    agent's prompt, skills and model. Unlike `bot`, the asker is still the owner, so permissions and
    storage stay those of a normal turn; only prompt, model and end of turn (lessons, rules, run
    log) are the agent's.

    `project_id`: an already validated project (`_cli_project`) the conversation joins before the
    prompt is built, like the dashboard's project panel; it sticks, so later turns stay in that
    project."""
    # Hidden characters (tag block, bidi overrides, zero-width) are removed at this shared entrance:
    # strangers hide instructions in them that the model reads and the owner cannot see. Done before
    # storing, since self-learning reads the store back.
    text = chatbot_reply_policy.strip_hidden(text) if isinstance(text, str) else text
    turn_started_at = (
        time.time()
    )  # deliveries made by tools from here on are not repeated (delivery_ledger)
    # The turn context is built before `channel` turns into bot:<slug>, because hooks need the real
    # channel and the real sender. Dedicated bots are never the owner; every other caller of this
    # shell is an owner surface.
    turn_info = turn_context.from_meta(channel, meta, la_chu=not bot)
    if bot:
        _stamp_bot_turn(turn_info, bot, meta)
    chat_id = str((meta or {}).get("chat_id") or "default")  # one context per chat
    # A dedicated bot works in its own brain. The session key carries the bot id so two bots talking
    # to one customer never share a thread, and the owner's sessions are never touched; the
    # "bot:<slug>" label keeps customer chats apart in /sessions. An agent turn has its own memory
    # session and stored chat (`<chat>@<slug>`, `_agent_sess_key`) while `chat_id` stays the real
    # chat, so /stop, background results and the channel block point where the owner types. It runs
    # in exactly the brain the agent was validated in (a second lookup could split prompt and files
    # across brains); otherwise the chat's /brain choice, Settings by default.
    sess = _tg_session(f"bot:{bot['id']}:{chat_id}" if bot else _agent_sess_key(chat_id, agent))
    if bot:
        brain, channel = bot["brain"], f"bot:{bot.get('slug') or bot['id']}"
    else:
        brain = agent["brain"] if agent else _tg_brain(chat_id)
    mcfg = cfgmod.read_settings().get("model", {})
    # The owner follows the channel pin; a dedicated bot ignores it and uses its own Agent's model.
    if bot:
        prov, kind, api_key, api_model = _chat_provider_bot(mcfg, bot)
    else:
        prov, kind, api_key, api_model = _owner_turn_route(mcfg, channel, chat_id, agent)
    engine_label = _channel_engine_label(prov, kind, api_key)
    # Counterpart of the dashboard's `store.clear_native_threads`: when another engine just took a
    # turn, every other engine's native thread lacks it, so the links are dropped (objects kept) and
    # the next turn rebuilds from the store.
    _tg_ngat_mach(sess, tru=engine_label)

    store = get_store()
    conv_sid = str(phien_kho or "")
    try:
        if ghi_kho and not conv_sid:
            # A session is opened only when this shell also writes; otherwise an empty conversation
            # would be left behind in History.
            stored_channel = channel if bot else _owner_store_channel(channel, agent)
            model_name = api_model or mcfg.get("claude_model")
            conv_sid = _tg_conv_sid(
                store, sess, brain, engine_label, model_name, channel=stored_channel
            )
        if conv_sid:
            if project_id:
                store.set_project(conv_sid, project_id)
            if ghi_kho:
                store.append_message(conv_sid, "user", text)

                def _store_steer(texts, _sid=conv_sid):
                    # Messages the owner sends while the turn runs (bot_gateway._steer) land between
                    # question and answer.
                    return [store.append_message(_sid, "user", piece) for piece in texts]

                steer_inbox.INBOX.set_sink(steer_inbox.current_sid(), _store_steer)
                # A bot's group session is named after the group, not after whoever wrote first.
                if bot and chatbot_runtime._rp_is_group(meta):
                    group_title = (meta or {}).get("chat_title")
                    store.name_group_session(conv_sid, group_title)
    except Exception as exc:
        print(f"[{channel} session] {exc}", file=sys.stderr)

    trace_key = conv_sid or f"{channel}:{chat_id}"
    runtime_trace = _CONTEXT_RUNTIME.start_turn(trace_key, brain, channel)

    def note_route(label):
        _CONTEXT_RUNTIME.set_route(
            runtime_trace, label, api_model or mcfg.get("claude_model") or "mặc định"
        )

    note_route(engine_label)
    trace_token = context_runtime.bind_trace(runtime_trace)
    turn_token = turn_context.bind(turn_info)
    tool_ran = False

    async def _watch_progress(line):
        # A "⚙" line means a tool was called; after that a failure never reruns the turn on another
        # route.
        nonlocal tool_ran
        tool_ran = tool_ran or str(line or "").startswith("⚙")
        if progress:
            await progress(line)

    async def _run_route():
        result = await _tg_answer_engine(
            text,
            meta,
            _watch_progress,
            chat_id=chat_id,
            sess=sess,
            brain=brain,
            mcfg=mcfg,
            prov=prov,
            kind=kind,
            api_key=api_key,
            api_model=api_model,
            store=store,
            conv_sid=conv_sid,
            channel=channel,
            bot=bot,
            agent=agent,
        )
        return _tg_signin_answer(
            result, _tg_signin_card(prov, kind, api_key), bot=bot, acted=tool_ran
        )

    try:
        out = await _run_route()
        # Rerouting (spec 6.4): a turn that failed before any tool ran is sent again on the next
        # route, with one progress line saying why. Reasons: quota, lost sign-in (2026-11-12),
        # provider overload after retries. A customer bot hops on quota/overload only when the owner
        # enabled `quota_fallback` for it (same bot record, so its Agent and access level follow); a
        # lost sign-in always hops, because the bot's model cannot answer anyone until the owner
        # signs in again. Customers never see the routing line.
        tried = []
        while isinstance(out, str) and not tool_ran and len(tried) < REROUTE_MAX_HOPS:
            failed_account = _tg_turn_account(sess, prov)
            bot_may_hop = not bot or chatbot_store.quota_fallback_on(bot)
            if bot_may_hop and _tg_quota_out(
                out, prov, kind, api_key, mcfg, account=failed_account
            ):
                reason = "quota"
            elif _tg_signin_out(out, _tg_signin_card(prov, kind, api_key), account=failed_account):
                reason = "signin"
            elif bot_may_hop and _tg_busy_out(out):
                reason = "overload"
            else:
                reason = ""  # not a failure another route can fix
            hop = reason and _chat_next_route(
                mcfg,
                prov,
                api_key if kind == "api" else "",
                tried,
                failed_account=failed_account,
                reason=reason,
            )
            if not hop:
                break
            tried = hop["tried"]
            prov, kind, api_key, api_model = hop["route"]
            _tg_ngat_mach(sess, tru=_channel_engine_label(prov, kind, api_key))
            note_route(prov)
            if progress and not bot:
                with contextlib.suppress(Exception):
                    await progress("↻ " + hop["status"])
            out = await _run_route()
        failed_card = _tg_signin_card(prov, kind, api_key)
        if not bot and isinstance(out, str) and _signin_lost_text(failed_card, out):
            # Nothing could take the turn: tell the owner what happened and what to do, as the web
            # chat does, instead of the CLI's own advice to run `claude auth login`.
            out = _signin_lost_message(failed_card, out.lstrip("⚠ ").strip())

        answered = isinstance(out, dict)
        if agent and answered:
            # Agent turns end like a dashboard agent chat: owner rules and lessons recorded, run
            # logged, and the NAOTA_LESSON / NAOTA_RULE lines stripped before storing or returning.
            # In the inbox discussion customer messages sit next to the owner's words, so a rule
            # there becomes a card the owner keeps or drops rather than a stored owner rule.
            reply = out.get("text") or ""
            reply = inbox_agent_chat.rules_as_cards(reply) if channel == "inbox" else reply
            out["text"] = _ket_luot_agent(brain, agent["slug"], text, reply, conv_sid=conv_sid)

        # Dedicated bots skip the footnotes: they talk to strangers and cannot hand out background
        # work.
        if not bot and isinstance(out, dict):
            await _owner_turn_notes(out, brain, chat_id, channel, runtime_trace)
        answer_text = (out.get("text") or "") if answered else str(out or "")
        keeps_record = bool(conv_sid and ghi_kho)
        if answered and keeps_record:
            try:
                await _persist_turn(store, conv_sid, brain, text, answer_text)
            except Exception as exc:
                print(f"[{channel} persist] {exc}", file=sys.stderr)
        if isinstance(out, str):
            # A failed turn is stored as an assistant message (like `_persist_limit_notice` does for
            # limits), so the conversation does not sit in History as one unanswered message. It
            # bypasses `_persist_turn` on purpose: an error belongs neither in the Memory log nor in
            # self-learning. With ghi_kho=False the caller stores, and the error is returned to it
            # anyway.
            if keeps_record:
                _persist_limit_notice(store, conv_sid, text, str(out))
            _CONTEXT_RUNTIME.note_error(runtime_trace, f"{channel}_error_response")
        _record_quality_shadow(runtime_trace, text, answer_text, channel)
        had_error = bool(runtime_trace and runtime_trace.had_error)
        _CONTEXT_RUNTIME.finish(runtime_trace, "COMPLETED_WITH_ERROR" if had_error else "COMPLETED")
        # Whatever a tool already delivered to this chat during the turn is not sent twice. Done
        # after storing so the stored answer stays whole; dedicated bots do the same in
        # chatbot_runtime.
        return _without_delivered(out, chat_id, turn_started_at) if answered and not bot else out
    except asyncio.CancelledError:
        _CONTEXT_RUNTIME.finish(runtime_trace, "CANCELLED", "cancelled")
        raise
    except Exception as exc:
        failure = type(exc).__name__
        _CONTEXT_RUNTIME.note_error(runtime_trace, failure)
        _CONTEXT_RUNTIME.finish(runtime_trace, "FAILED", failure)
        raise
    finally:
        turn_context.reset(turn_token)
        context_runtime.reset_trace(trace_token)


def _owner_turn_route(mcfg, channel, chat_id, agent):
    """Route of an owner (non-bot) channel turn: an inbox discussion's own pick, then the agent's model, then the
    channel pin. Each falls back to the main model when its card cannot run."""
    pick = _agent_turn_pick(agent)
    if pick.get("provider"):
        pinned = {"pinned_provider": pick["provider"], "pinned_model": pick.get("model") or ""}
        return _chat_provider_for_session(mcfg, pinned)
    if agent:
        return _chat_provider_bot(mcfg, {"agent": agent})
    return _chat_provider_kenh(mcfg, channel, str(chat_id))


def _append_note(out, note):
    """Glue one more paragraph under the reply text."""
    if note:
        out["text"] = (out.get("text") or "") + "\n\n" + note


async def _owner_turn_notes(out, brain, chat_id, channel, runtime_trace):
    """Footnotes an owner channel reply gets before it is sent, as on the dashboard."""
    reply = out.get("text") or ""
    if channel == "telegram":
        # A background command the engine left running gets watched and reported to the same person. Only the web
        # chat continues by itself; here the note invites the owner to say "continue".
        try:
            _append_note(out, await _nhan_nuoi_tien_trinh(
                f"telegram:{chat_id}", brain, str(chat_id or ""), reply, tu_lam_tiep=False))
        except Exception as exc:
            print(f"[telegram background process] {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        # "I'll report back" with no background job behind it is called out at the end of the message.
        _append_note(out, await _canh_bao_hua_suong(brain, str(chat_id or ""), out.get("text") or "", runtime_trace))
    except Exception as exc:
        print(f"[telegram empty promise] {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        dangling = _missing_file_links(_brain_root(brain), out.get("text") or "")
        if dangling:
            _append_note(out, _missing_file_links_note(dangling))
    except Exception as exc:
        print(f"[telegram file links] {type(exc).__name__}: {exc}", file=sys.stderr)


def _tg_ket(clean_out, files, canh_bao="", loi=(), khach=False):
    """Package a channel reply: the system warning goes first and a mid-turn error last.

    A mid-turn error does not cancel the answer (the dashboard treats it as non-fatal too), but it is not hidden
    either, or the owner would think a broken tool ran cleanly.

    `khach=True` (full-access dedicated bot): the reader is a customer. Warning and error then go into `canh_bao`,
    shown to the owner in the bot log, instead of into the reply; and no files ride along, because a bot chat only
    gets the images its Agent embeds (chosen later by `chatbot_runtime`)."""
    if not khach:
        body = (canh_bao or "") + (clean_out or "")
        if loi:
            body += "\n\n⚠ Có lỗi giữa lượt: " + str(loi[0])
        return {"text": body, "files": files or []}
    reply = {"text": clean_out or "", "files": []}
    notes = [str(canh_bao or "").strip()]
    if loi:
        notes.append("Có lỗi giữa lượt: " + str(loi[0]))
    present = [note for note in notes if note]
    if present:
        reply["canh_bao"] = " · ".join(present)[:500]
    return reply


# ---- Pieces shared by every bot turn ----
# They live in bot_turn_parts.py. The turn bodies (`_bot_tra_loi` here, `_bot_tra_loi_co_tool`
# further down) stay in main.py, where tests read them.
import bot_turn_parts  # noqa: E402

bot_turn_parts.wire(bot_turn_parts.BotTurnDeps(
    context_runtime=lambda: _CONTEXT_RUNTIME,
    need_human=lambda reply, raw: _bot_need_human(reply, raw),
    clean_answer=lambda *a, **k: _clean_bot_answer(*a, **k),
    describe_photos=lambda *a, **k: _bot_xem_ho(*a, **k),
    vision_helpers=lambda *a, **k: _mat_muon_ung_vien(*a, **k),
    vision_stream=lambda *a, **k: _mat_muon_stream(*a, **k),
))
from bot_turn_parts import (  # noqa: E402,F401
    BOT_HISTORY_MAX_CHARS,
    BOT_HISTORY_MAX_MESSAGES,
    NO_TOOL_ALLOWLIST as BOT_KHONG_TOOL,
    attach_buttons as _tg_buttons,
    attach_photos as _bot_gan_anh,
    avatar_look as _customer_avatar_look,
    avatar_profile as _customer_avatar_profile,
    borrow_eyes as _bot_anh_mat_muon,
    bot_history as _bot_history,
    describe_photos as _bot_xem_ho,
    describe_refused_photos as _bot_describe_refused_photos,
    drop_photos as _bot_bo_anh,
    finish_bot_reply as _bot_ket,
    history_line as _bot_lich_su_chu,
    pin_bot_path as _bot_ghim_duong,
    read_bot_stream as _bot_doc_stream,
    shrunk_photo_retry as _bot_shrunk_images,
    trim_bot_history as _trim_bot_history,
    turn_failure as _bot_turn_failure,
    turn_messages as _bot_turn_messages,
    turn_setup as _bot_turn_setup,
    unseen_photo_warning as _anh_khong_gui_duoc,
    with_clock as _bot_with_clock,
)


def _bot_need_human(reply, raw):
    """Carry the model's `<!-- NAOTA_NEED_HUMAN: ... -->` note from the RAW answer into
    `reply["need_human"]`. The shown text loses every NAOTA_* block
    (`channel_context.strip_control_blocks`), so only the raw answer still has it."""
    if not isinstance(reply, dict):
        return reply
    note = bot_need_human.pick(raw)[1]
    if note is not None:
        reply["need_human"] = note
    return reply


def _clean_bot_answer(answer, errors, prov, model):
    """A finished bot answer with whatever must never reach a customer taken out."""
    junk = glitch_tokens.found(answer)
    if junk:
        # A Zalo group bot once closed a reply with a gambling app name that happens to be one
        # GPT-4o token (glitch_tokens.py). Cut before the history keeps it; an answer of nothing
        # else becomes the turn's error.
        print(f"[bot {prov} {model}] removed glitch token(s) from the answer: {junk}", file=sys.stderr)
        answer = glitch_tokens.strip(answer)
        if not answer:
            shown = " ".join(junk)[:80]
            errors.insert(0, f"The model ({model}) answered only with junk tokens: {shown}")
    if signin_loss.is_signin_answer(answer):
        # Claude Code prints a lost sign-in as if it were its answer, and a bot once sent that to
        # a customer group. It becomes the turn's error: never shown, never kept in history.
        errors.insert(0, answer.strip())
        answer = ""
    return answer


async def _mat_muon_stream(prov, model, messages):
    """The stream of one borrowed look at a customer photo (borrowed_eyes): no tools, no reasoning.

    For the ChatGPT candidate `image_vision.VISION_MODEL` is used as is: `_codex_safe_model` may
    replace a name it does not know with the first catalog entry, maybe the very model that just
    refused the photo. A Claude Code that is not signed in answers "Not logged in" as plain text;
    that becomes an error so it is never taken for a description."""
    if prov == "openai-oauth" and model == image_vision.VISION_MODEL:
        creds = openai_oauth.valid_creds() or {}
        source = engine.openai_responses_stream(
            creds.get("access_token", ""), creds.get("account_id", ""), model, messages, "off")
    else:
        source = _api_stream(prov, aux_engine.api_key_for(prov), model, messages, "off")
    chunks = []
    model_used = model or "?"
    async for event in source:
        kind = event.get("type")
        if kind == "error":
            yield event
        elif kind == "text":
            chunks.append(str(event.get("content") or ""))
        elif kind == "meta":
            model_used = event.get("model") or model_used
        elif kind == "usage":
            usage_store.record(prov, model_used, event.get("input", 0), event.get("output", 0))
    description = "".join(chunks)
    if aux_engine.final_loi_dang_nhap(description):
        yield {"type": "error", "content": description.strip()}
    elif description:
        yield {"type": "text", "content": description}


def _main_brain_ready(route: dict, settings: dict) -> bool:
    try:
        ready = bool(aux_engine.availability(route, settings)[0])
        if route["provider"] == "anthropic-cli":
            ready = ready and bool(find_claude_cli())
    except Exception:  # noqa: BLE001 - a broken setting just means one helper fewer
        ready = False
    return ready


def _mat_muon_ung_vien(prov, api_model):
    """The brains the owner connected that may describe a photo for this bot, in the order
    borrowed_eyes tries them."""
    settings = cfgmod.read_settings()
    route = _effective_main(settings)
    ready = _main_brain_ready(route, settings)
    try:
        claude_ready = bool(find_claude_cli())
    except Exception:  # noqa: BLE001
        claude_ready = False
    return borrowed_eyes.candidates(
        prov, api_model,
        main_prov=route["provider"], main_model=route.get("model") or "", main_ok=ready,
        chatgpt_ok=image_vision.connected(), chatgpt_model=image_vision.VISION_MODEL,
        claude_ok=claude_ready)


async def _bot_prepare_photos(messages, history, plain, words, images, prov, api_model, chat_id, clock):
    """Attach this turn's photos. Returns (messages to send, real images attached, warning for the bot card).

    A brain with no image path gets another connected brain to describe the photos instead."""
    outgoing, attached = _bot_gan_anh(messages, prov, words, images)
    if attached or not images:
        return outgoing, attached, ""
    outgoing, warning = await _bot_anh_mat_muon(messages, history, plain, images, prov, api_model, chat_id,
                                                _anh_khong_gui_duoc(prov), clock=clock)
    return outgoing, False, warning


async def _bot_tra_loi(text, *, sess, sysprompt, prov, api_key, api_model, reasoning,
                       progress, runtime_trace, brain=None, chat_id="", images=None, clock=""):
    """One turn of a dedicated bot at the default Read-only level: the same single path for every brain.

    It deliberately avoids the owner chat's per-engine branches:

    1. Swapping the brain must not change what customers get, which is Naota's core promise. Per-engine branches would
       give one bot three behaviours (shell on one engine, its own tool store on another, a tool-round cap on the
       API engines). Here every engine receives the same system prompt, documents and history, and none gets tools,
       so the only difference left is the model itself.

    2. Brain isolation is structural, not a fence. With no tools the bot has no way to touch the disk at all: no
       approval gate, sandbox or working-folder trick is needed, and the old patches (locking allowed_tools on Claude
       Code, refusing to run on Codex) disappeared.

    The documents were already looked up in Python by `chatbot_grounding` and sit in `sysprompt`, so the bot loses the
    ability to wander the brain, not the ability to read it.

    `_api_stream` serves the API providers plus the ChatGPT plan; the Claude Code plan goes through the `claude`
    binary, one process start slower but never borrowing anyone's sign-in token (forbidden, see claude_auth.py).

    The Write / Full levels take `_bot_tra_loi_co_tool`. The split is intentional, so this body can be checked by eye
    for the absence of tools (test_chatbot_cach_ly.py, part B2).
    """
    history, messages, words = _bot_turn_setup(sess, sysprompt, text, images, clock)
    _bot_ghim_duong(runtime_trace, prov, api_model, messages)
    outgoing, has_photos, photo_warning = await _bot_prepare_photos(
        messages, history, text, words, images, prov, api_model, chat_id, clock)

    async def _ask(batch):
        return await _bot_doc_stream(
            _api_stream(prov, api_key, api_model, batch, reasoning),
            progress=progress, runtime_trace=runtime_trace, prov=prov, api_model=api_model)

    answer, errors = await _ask(outgoing)
    reduced = _bot_shrunk_images(outgoing, has_photos, answer, errors, prov, chat_id)
    if reduced is not None:
        answer, errors = await _ask(reduced)
    if has_photos and not answer:
        outgoing, photo_warning = await _bot_describe_refused_photos(
            messages, history, text, images, prov, api_model, chat_id, errors, clock)
        answer, errors = await _ask(outgoing)

    if not answer:
        return _bot_turn_failure(sess, history, prov, errors)
    # No files go along: this level cannot create any, and scanning the brain for "new" files would leak documents.
    reply = _bot_ket(answer, history)
    if photo_warning:
        reply["canh_bao"] = photo_warning
    return reply


# ---- Bots at the Write / Full levels: tools allowed ----
# What a dedicated bot does at its tool levels and the engine core of every channel turn are in
# bot_tool_turns.py; the owner bot's commands, model and brain menus, agent talk and voice notes
# are in telegram_menus.py. Both read this module's names at call time through the namespace
# handed over here, so a test that patches main.<name> still reaches them.
import bot_tool_turns  # noqa: E402
import telegram_menus  # noqa: E402

bot_tool_turns.configure(globals())
telegram_menus.configure(globals())
# Old names, read as main.<name> by tests, by other parts of main and by the bot restarts below.
from bot_tool_turns import (  # noqa: E402,F401
    _BOT_API_TOOL_LOOPS,
    BOT_FULL_HEAD,
    agent_turn_pick as _agent_turn_pick,
    answer_engine as _tg_answer_engine,
    answer_with_tools as _bot_tra_loi_co_tool,
    bot_tool_stream as _bot_stream_co_tool,
    bot_turn_reasoning as _bot_turn_reasoning,
)
from telegram_menus import (  # noqa: E402,F401
    AGENT_MAP as _TG_AGENT_MAP,
    MODEL_LISTS as _TG_MODEL_LISTS,
    find_agents as _tg_agent_find,
    handle_callback as _tg_callback,
    help_text as _tg_help_text,
    inbox_dir as _tg_inbox_dir,
    is_owner_chat as _tg_owner_chat,
    load_agent_map as _tg_load_agent_map,
    menu_providers as _tg_providers,
    model_header as _model_header,
    models_for as _tg_models_for,
    owner_answer as _tg_owner_answer,
    owner_command as _tg_owner_command,
    owner_precheck as _tg_owner_precheck,
    provider_for_model as _tg_provider_cho_model,
    provider_keyboard as _model_provider_kb,
    provider_label as _tg_prov_label,
    provider_ready as _tg_prov_ready,
    read_mention as _tg_agent_mention,
    route_message as _tg_agent_route,
    agent_rows as _tg_agent_rows,
    run_command as _tg_command,
)


# ============================================================
# The owner's Zalo Bot channel (official API), see zalo-bot-spec
# ============================================================
_ZALO_BOT = None
ZALO_CHAT_PREFIX = "zalo:"     # owner_chat of work handed out from Zalo: "zalo:<chat_id>"

# Its routes are split over routes/owner_chat_channels.py (the owner's Zalo bot and pairing queue,
# Slack and WhatsApp control channels, the Telegram status and test) and routes/bot_webhooks.py
# (customer-bot webhooks, their setup, /chatbots). Only the two bots main swaps with `global` stay.
import routes.owner_chat_channels as owner_chat_channels   # noqa: E402
import routes.bot_webhooks as bot_webhooks   # noqa: E402
from routes.owner_chat_channels import (  # noqa: E402,F401
    messenger_secrets as _ms_account_secrets,
    settings_token as _settings_token,
    setup_error as _setup_error,
)


async def _stt_nghe(data, ten="", agent=None):
    """A channel voice message as text. Keys are read when the message arrives, not when the bot
    starts: a key pasted on the Models page then works for the very next voice note instead of
    lying unused until a restart, with nothing on screen saying so.

    `agent` {brain, slug}: the agent the voice is meant for (a dedicated bot), whose own model's
    vendor listens first. Kept here with `stt`, which main imports at the top.
    """
    settings = cfgmod.read_settings()
    model_cfg = settings.get("model") or {}
    prefs = settings.get("locale") or {}
    # The hint is the pinned reply language, then the interface language, else nothing so that
    # Whisper detects it. A reply_lang of "auto" must not force "vi" (an English speaker would
    # get a wrong Vietnamese sentence), yet ui_lang matters in between: reply_lang is "auto" by
    # default, and short Vietnamese clips without the hint get heard as another language and
    # turned into a sentence nobody said.
    hint = lang_registry.chuan_hoa(prefs.get("reply_lang") or "") or lang_registry.chuan_hoa(
        prefs.get("ui_lang") or "")
    # The dashboard mic's vocabulary and mishearing fixes (nghe_sua): "Nauta" arrives as "Naota".
    vocabulary = nghe_sua.fix_vocabulary(settings)
    # Each ear the owner has gets a turn (Groq, OpenAI, Gemini, the ChatGPT plan, then offline
    # Whisper from the Tools page), the main brain's vendor first, in the mic's order
    # (voice_ear.order); a missing or failing one hands over to the next (`stt.listen_any`).
    import local_stt
    picked = voice_ear.setting(settings)
    order = voice_ear.order(settings, _ear_brain_provider(settings, agent=agent),
                            "auto" if picked == "off" else picked)
    keys = {
        "groq": model_cfg.get("groq_api_key") or "",
        "openai": model_cfg.get("openai_api_key") or "",
        "gemini": model_cfg.get("gemini_api_key") or "",
        "chatgpt": await voice_ear.chatgpt_creds() if "chatgpt" in order else {},
    }
    offline = local_stt.transcribe if local_stt.installed() else None
    spoken = lang_registry.get(hint).stt if hint else ""
    heard = await stt.listen_any(data, ten, keys, ngon_ngu=spoken,
                                 hotwords=nghe_sua.goi_y_whisper(vocabulary), local=offline,
                                 order=order)
    if heard.get("ok") and heard.get("text"):
        heard["text"] = nghe_sua.sua(heard["text"], vocabulary)
    return heard


def _tailnet_only_warning(url: str) -> str:
    """A warning when the webhook host is a *.ts.net name (kept here with `parse_url`).

    `tailscale serve` answers only devices in the owner's tailnet, so Zalo and Meta time out
    (Zalo shows HTTP 408) while a probe from the server itself works and hides the reason."""
    if not (parse_url(url).hostname or "").lower().endswith(".ts.net"):
        return ""
    return localefmt.chu(
        "Địa chỉ .ts.net của Tailscale chỉ máy trong tailnet của bạn mở được, máy chủ Zalo hay "
        "Facebook ở ngoài Internet không gọi tới được (Zalo báo lỗi 408). Dùng tên miền riêng "
        "trỏ vào Naota (Cài đặt, Tên miền) hoặc Cloudflare Tunnel, mở Naota bằng địa chỉ đó rồi "
        "mở lại form này.",
        "A Tailscale .ts.net address only opens for devices in your tailnet, so Zalo's or "
        "Facebook's servers on the Internet cannot reach it (Zalo reports HTTP 408). Point your "
        "own domain at Naota (Settings, Domain) or use a Cloudflare Tunnel, open Naota through "
        "that address, then reopen this form.",
    )


def restart_zalo_bot():
    """Stop the running Zalo bot, then start it again from settings.zalo_bot when it is on."""
    global _ZALO_BOT
    wanted = cfgmod.read_settings().get("zalo_bot", {})
    running = _ZALO_BOT
    if running:
        running.stop()
        _ZALO_BOT = None
    token = wanted.get("token")
    if not (wanted.get("enabled") and token):
        return False
    # No allow list for the transport: `_zalo_precheck` checks it and also hands out the pairing
    # code, and checking twice would send a stranger two refusals for one message. Messages go to
    # the answer handler, slash commands to the command handler.
    handlers = (_zalo_answer, _zalo_command)
    _ZALO_BOT = zalo_bot.ZaloBot(token, "", *handlers, download_dir=_zalo_inbox_dir,
                                 precheck_fn=_zalo_precheck, stt_fn=_stt_nghe,
                                 download_ok_fn=_zalo_download_ok)
    _ZALO_BOT.start()
    try:
        # A dedicated bot still polling the same token gives it up.
        chatbot_runtime.release_admin_token("zalo")
    except Exception as exc:  # noqa: BLE001 - the admin bot runs either way
        print(f"[zalo release] {type(exc).__name__}: {exc}", file=sys.stderr)
    return True


def restart_telegram():
    """Stop the owner's Telegram bot if it runs, then start it again from settings.telegram."""
    global _TG_BOT
    wanted = cfgmod.read_settings().get("telegram", {})
    if _TG_BOT:
        _TG_BOT.stop()
        _TG_BOT = None
    _TG_SESS.clear()  # every conversation starts afresh after a restart
    if not (wanted.get("enabled") and wanted.get("token")):
        return False
    # The owner hooks carry the shared owner turn, the slash commands and `@<agent>` / /agent.
    _TG_BOT = TelegramBot(wanted["token"], wanted.get("chat_id", ""), _tg_owner_answer,
                          _tg_owner_command, _tg_callback, download_dir=_tg_inbox_dir,
                          stt_fn=_stt_nghe, precheck_fn=_tg_owner_precheck)
    _TG_BOT.start()
    try:
        # As for Zalo: any customer bot holding the admin token hands it back.
        chatbot_runtime.release_admin_token("telegram")
    except Exception as exc:  # noqa: BLE001 - the admin bot keeps running regardless
        print(f"[telegram release] {type(exc).__name__}: {exc}", file=sys.stderr)
    return True


owner_chat_channels.register(app, owner_chat_channels.OwnerChannelsDeps(
    chat_prefix=ZALO_CHAT_PREFIX,
    zalo_bot=lambda: _ZALO_BOT,
    telegram_bot=lambda: _TG_BOT,
    restart_zalo=lambda: restart_zalo_bot(),
    restart_telegram=lambda: restart_telegram(),
    brain_root=lambda name: _brain_root(name),
    session_brain=lambda chat: _tg_brain(chat),
    shared_answer=lambda *a, **k: _tg_answer(*a, **k),
    owner_answer=lambda *a, **k: _tg_owner_answer(*a, **k),
    owner_command=lambda *a, **k: _tg_owner_command(*a, **k),
    owner_precheck=lambda *a, **k: _tg_owner_precheck(*a, **k),
    local_request=lambda req: _direct_local_request(req),
))
bot_webhooks.register(app, bot_webhooks.BotWebhooksDeps(
    setup_error=lambda message, status=400: _setup_error(message, status),
    tailnet_warning=lambda url: _tailnet_only_warning(url),
    messenger_secrets=lambda: _ms_account_secrets(),
    read_md=lambda path: _read_md(path),
    agents_dir=lambda name: _agents_dir(name),
    agent_model=lambda brain, slug: _model_cua_agent(brain, slug),
))
# Route table order: the Telegram status routes come between the webhooks and /chatbots.
owner_chat_channels.register_telegram(app)
bot_webhooks.register_chatbots(app)

# Old names still read as main.<name> by tests, restart_zalo_bot and _start_chatbots.
from routes.owner_chat_channels import ZALO_PUSH_MAX_BODY, zalo_push_wake  # noqa: E402,F401
from routes.owner_chat_channels import (  # noqa: E402,F401
    PAIRING_MAX as _ZALO_CHO_MAX,
    PAIRING_QUEUE as _ZALO_CHO,
    PAIRING_TTL as _ZALO_CHO_TTL,
    admin_bot_tokens as _admin_bot_tokens,
    prune_pairing_queue as _zalo_don_cho,
    zalo_answer as _zalo_answer,
    zalo_command as _zalo_command,
    zalo_download_ok as _zalo_download_ok,
    zalo_inbox_dir as _zalo_inbox_dir,
    zalo_precheck as _zalo_precheck,
)
from routes.bot_webhooks import WEBHOOK_BODY_MAX, chatbot_api_turn, chatbots_list  # noqa: E402,F401
from routes.bot_webhooks import chatbots_groups, chatbots_people, _chatbots_set_listed, _no_such_bot  # noqa: E402,F401
from routes.bot_webhooks import (  # noqa: E402,F401
    form_switch_on as _form_switch_on,
    read_capped_body as _read_capped_body,
    save_threads_login as _th_save,
)


# The customer inbox (Chatbot V2): the `conversations` store gathers what the dedicated bots and
# the personal Zalo accounts receive. Mounted right after the chatbot routes, as the read-back
# side of the same bots.
import routes.channels as channels_routes   # noqa: E402
import routes.conversations as conversations_routes   # noqa: E402

# One channel and account API for every channel, driven by the `channels` registry.
channels_routes.register(app, channels_routes.ChannelsDeps(
    bot_status=chatbot_runtime.status,
    main_bot_token=lambda: _settings_token("telegram"),
    main_zalo_token=lambda: _settings_token("zalo_bot"),
))
# A token change reloads the poller, and removing a bot's last account really stops it, or it
# would keep calling the platform with a deleted token until a server restart.
channels_routes._DEPS.restart_bot = chatbot_runtime.start_bot
channels_routes._DEPS.stop_bot = chatbot_runtime.stop_bot
conversations_routes.register(app, conversations_routes.ConversationsDeps(
    bot_status=chatbot_runtime.status,
    manual_answer=chatbot_runtime.manual_answer,
    manual_done=chatbot_runtime.manual_done,
    brain_root=_brain_root,
    pending=chatbot_runtime.nhom_cho,
    drop_pending=chatbot_runtime.bo_nhom_cho,
    manual_meta=chatbot_runtime.manual_meta,
    learn_owner=chatbot_runtime.learn_from_owner,
    order_draft_ask=_order_draft_ask,
    pos_specs=_order_pos_specs,
    pos_call=_order_pos_call,
))
# Startup: open inbox pages hear about every customer chat change (server/inbox_live.py).
owner_chat_channels.register_inbox_live(app, lambda: _CHAT_RUNTIME)


# Coding page: repo registry, session bindings, worktrees and checkpoints. `coding_store` needs
# nothing from main; the chat path asks `coding_store.cwd_cua_phien` for the engine's folder.
import routes.coding as coding_routes   # noqa: E402
coding_routes.register(app, coding_routes.CodingDeps(
    brain_keys=_brain_keys,
    resolve_path=lambda b, rel: str(_safe_serve_path(b, rel)),
    brain_root=lambda b: str(_brain_root(b))))

# GitHub in chat (github-trong-chat-spec): the built-in connection, per-brain repo clones kept
# outside the brain tree, and the repos hung on each conversation. What github_work needs from
# the app (news delivery, fix rounds, PR details, cross reviewers) is in github_watch.py.
import routes.github as github_routes   # noqa: E402
github_routes.register(app, github_routes.GitHubDeps(brain_root=lambda b: str(_brain_root(b))))
import github_work   # noqa: E402
import github_watch   # noqa: E402

github_watch.configure(globals())
from github_watch import (  # noqa: E402,F401
    notify as _github_notify,
    reviewer_label as _github_reviewer_label,
    reviewer_spec as _github_reviewer_spec,
    reviewers as _github_reviewers,
    start_turn as _github_start_turn,
    team_of as _github_team,
)

# Gate results, and later PR and CI news, go to the chat that owns the repo and to the inbox.
github_work.configure(notify=_github_notify)
github_work.configure(start_turn=_github_start_turn, session_info=github_watch.session_info,
                      review=github_watch.review_ask, reviewers=_github_reviewers,
                      reviewer_label=_github_reviewer_label, brain_root=lambda b: str(_brain_root(b)))
github_routes._DEPS.busy_jobs = github_work.busy_jobs
github_watch.register(app)   # startup: follow each pushed commit's CI and PR
owner_chat_channels.register_telegram_test(app)   # POST /telegram/test


# ------------------------------------------------------------------
# CLI channel: chat over plain HTTP (cli-spec)
#
# Without it the only ways in were the cookie-bound dashboard WebSocket and Telegram polling, so a
# question could not be curl'ed in from cron, a Unix pipe or a CLI.
#
# These endpoints add no new core: they call `_tg_answer(..., channel="cli")`, the same wrapper
# Telegram uses daily, which alone matches stored sessions, writes conversation memory, attaches the
# runtime trace and scores quality. A second copy would keep CLI turns out of /sessions and learning.
# ------------------------------------------------------------------

def _cli_sess_key(session: str) -> str:
    """In-memory session key for one terminal. The `cli:` prefix keeps it apart from Telegram keys in the
    shared `_TG_SESS` map and makes the origin obvious in logs."""
    # Dots are not allowed, so ".." can never reach the key or the logs.
    allowed = [c for c in str(session or "").strip() if c.isalnum() or c in "-_"]
    cleaned = "".join(allowed)[:64]
    return "cli:" + (cleaned or "default")


def _cli_bad_brain(name: str, field: str) -> str:
    """Error text when `name` is neither empty, "brain", nor an existing folder; "" when it is fine."""
    if not name or name == "brain" or os.path.isdir(name):
        return ""
    return localefmt.chu(
        f"Không có brain '{name}': với {field}, brain phải là đường dẫn tới một thư mục brain trên máy chủ.",
        f"Brain '{name}' not found: with {field}, brain must be the path of a brain folder on the server.",
    )


def _cli_agent(brain: str, session: str, agent: str):
    """Resolve the agent a CLI turn names: ({"brain", "slug"}, "") if valid, (None, error) if not,
    (None, "") if none was named.

    Looked up in the RESOLVED brain, and an unknown brain is an error rather than the default brain
    (unlike a plain `_cli_turn`), so a same-slug agent elsewhere can never answer in its place."""
    slug = str(agent or "").strip()
    if not slug:
        return None, ""
    name = str(brain or "").strip()
    problem = _cli_bad_brain(name, "agent")
    if problem:
        return None, problem
    # With no brain given, use the session's brain: that is where the turn will run.
    root = _brain_root(name or _tg_brain(_cli_sess_key(session)))
    found = _agent_md_path(root, slug)
    if found is None:
        return None, localefmt.chu(f"Brain này không có agent '{slug}'", f"This brain has no agent '{slug}'")
    # Return the on-disk stem: `_agent_md_path` also matches the other Unicode normal form (NFC/NFD),
    # while later readers build `<slug>.md` directly.
    return {"brain": root, "slug": found.stem}, ""


def _cli_project(brain: str, session: str, project: str, agent=None):
    """Resolve the project a CLI turn attaches: (id, "") if valid, ("", error) if not, ("", "") if none.

    `project` is an id or an exact (case-insensitive) name in the RESOLVED brain, validated like `agent`.
    It cannot be combined with `agent`: the CLI never files an agent chat into a project (on the
    dashboard that happens via the history column, and the project block then follows on every channel)."""
    wanted = str(project or "").strip()
    if not wanted:
        return "", ""
    if agent:
        return "", localefmt.chu(
            "Không dùng được project cùng với agent: lượt agent chạy bằng prompt riêng của agent.",
            "project cannot be combined with agent: an agent turn runs with the agent's own prompt.",
        )
    name = str(brain or "").strip()
    problem = _cli_bad_brain(name, "project")
    if problem:
        return "", problem
    brain_key = _brain_key(name or _tg_brain(_cli_sess_key(session)))
    store = get_store()

    def _belongs(item) -> bool:
        return bool(item) and _brain_key(item.get("brain") or "brain") == brain_key

    direct = store.get_project(wanted)
    if _belongs(direct):
        return direct["id"], ""
    folded = wanted.casefold()
    named = [
        item for item in store.list_projects()
        if _belongs(item) and str(item.get("name") or "").strip().casefold() == folded
    ]
    if len(named) > 1:
        return "", localefmt.chu(f"Brain này có nhiều project tên '{wanted}': gửi id của project.",
                                 f"This brain has several projects named '{wanted}': send the project id.")
    if named:
        return named[0]["id"], ""
    return "", localefmt.chu(f"Brain này không có project '{wanted}'", f"This brain has no project '{wanted}'")


def _cli_agent_prompt(brain, slug, conv_sid="", channel="cli") -> str:
    """System prompt of an agent turn on the CLI: exactly the dashboard agent-chat prompt
    (`_agent_turn_system_prompt`), with the closing channel line naming the CLI. No CLAUDE.md or owner
    memory, as on the dashboard; the engine appends the CLI channel block. `_tg_owner_answer` reuses it
    with `channel="telegram"`."""
    return _agent_turn_system_prompt(brain, slug, conv_sid, channel=channel)


async def _cli_turn(message: str, brain: str, session: str, host: str, progress=None, agent=None,
                    project_id: str = ""):
    """Run one CLI chat turn. Returns (out, key): `out` is a dict for a real answer or a str for an error.

    `agent` must already be validated by `_cli_agent` (callers answer 400 first). Agent turns use their
    own session `<session key>@<slug>`, i.e. their own RAM session, `_TG_SID_MAP` entry and stored
    conversation, because a shared session kept whichever system prompt the first turn built. `@` cannot
    survive `_cli_sess_key`, so plain and agent sessions never collide; the reply names the plain key.

    `project_id` (from `_cli_project`) is attached to the conversation before the turn."""
    key = _cli_sess_key(session)
    ram = _tg_session(key)
    if brain:
        # Record the client's brain on the RAM session like Telegram's /brain, or every CLI turn
        # would land in the default brain.
        try:
            root = _brain_root(brain)
            if os.path.isdir(root):
                ram["brain"] = root
        except Exception:  # noqa: BLE001 - a bad name just keeps the default brain
            pass
    chat_key = f"{key}@{agent['slug']}" if agent else key
    out = await _tg_answer(
        message,
        meta={"chat_id": chat_key, "host": (host or "")[:64]},
        progress=progress,
        channel="cli",
        agent=agent,
        project_id=project_id,
    )
    return out, key


def _cli_payload(out, key: str) -> dict:
    """Client envelope. A failed turn (a string) is still HTTP 200 with ok=false: an agent error is
    normal chat business, not a protocol failure."""
    if not isinstance(out, dict):
        return {"ok": False, "text": str(out or ""), "session": key, "files": [], "ctx_path": ""}
    return {
        "ok": True,
        "text": out.get("text") or "",
        "session": key,
        "files": list(out.get("files") or []),
        "ctx_path": out.get("ctx_path") or "legacy",
    }


def _cli_checks(message: str, brain: str, session: str, agent: str, project: str):
    """Validation shared by /chat, /chat/stream and /chat/jobs before any turn starts.

    Returns (agent, project_id, None) to proceed or (None, "", 400 response)."""
    if str(message or "").strip() == "":
        return None, "", _setup_error(localefmt.chu("message rỗng", "message is empty"))
    resolved_agent, problem = _cli_agent(brain, session, agent)
    if problem:
        return None, "", _setup_error(problem)
    project_id, problem = _cli_project(brain, session, project, agent=resolved_agent)
    if problem:
        return None, "", _setup_error(problem)
    return resolved_agent, project_id, None


@app.post("/chat")
async def chat_once(message: str = Form(...), brain: str = Form(""),
                    session: str = Form(""), host: str = Form(""), agent: str = Form(""),
                    project: str = Form("")):
    """One synchronous turn; returns the final answer.

    There is deliberately no server-side timeout: an agentic turn may take minutes and cutting it wastes
    the work. Clients choose their own wait, or use /chat/stream to watch progress.

    `agent` (optional): slug of an agent in the chosen brain; the turn uses its prompt, skills and model
    in a dedicated session. `project` (optional): id or name of a project in that brain, attached to the
    conversation before the turn. Unknown agent/project/brain, or both together, answer 400."""
    resolved_agent, project_id, rejection = _cli_checks(message, brain, session, agent, project)
    if rejection is not None:
        return rejection
    out, key = await _cli_turn(message, brain, session, host, agent=resolved_agent, project_id=project_id)
    return _cli_payload(out, key)


@app.post("/chat/stream")
async def chat_stream(message: str = Form(...), brain: str = Form(""),
                      session: str = Form(""), host: str = Form(""), agent: str = Form(""),
                      project: str = Form("")):
    """The same turn as Server-Sent Events, pushing progress as it happens.

    Packets follow the dashboard WebSocket convention (`{"type": ...}`): `status` updates (progress, tool
    names) then the final `response`. This is not token streaming, which stays on the WebSocket path.
    Clients must silently ignore unknown types, since new ones may appear.

    `agent` and `project` behave as on /chat and are validated before the stream opens (after that the
    status is already 200)."""
    resolved_agent, project_id, rejection = _cli_checks(message, brain, session, agent, project)
    if rejection is not None:
        return rejection

    outbox: asyncio.Queue = asyncio.Queue()
    finished = object()

    async def _report(note):
        await outbox.put({"type": "status", "content": str(note or "")})

    async def _work():
        try:
            try:
                out, key = await _cli_turn(
                    message, brain, session, host, progress=_report, agent=resolved_agent, project_id=project_id
                )
                packet = {"type": "response", **_cli_payload(out, key)}
            except Exception as exc:  # noqa: BLE001 - the client must see the failure
                packet = {"type": "error", "content": f"{type(exc).__name__}: {exc}"}
            await outbox.put(packet)
        finally:
            await outbox.put(finished)

    async def _events():
        worker = asyncio.create_task(_work())
        try:
            while (packet := await outbox.get()) is not finished:
                yield f"data: {json.dumps(packet, ensure_ascii=False)}\n\n"
        finally:
            if not worker.done():
                worker.cancel()

    return StreamingResponse(_events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


_CHAT_JOBS = chat_jobs.ChatJobs(cfgmod.STATE_DIR / "chat_jobs.json")


def _chat_job_owner(request: Request) -> str:
    """Job owner: the calling API token, otherwise the signed-in owner (cookie, or no login gate).
    Jobs are partitioned by owner so one token can never read another token's answers."""
    token_id = str(getattr(request.state, "api_token_id", "") or "")
    bearer = _bearer(request)
    if not token_id and bearer:
        # Without a login gate the middleware skipped the token; resolve it here to keep tokens apart.
        entry = cfgmod.verify_api_token(bearer, duong_dan_router(request))
        token_id = str((entry or {}).get("id") or "")
    if token_id:
        return "token:" + token_id
    return "owner"


@app.post("/chat/jobs")
async def chat_job_start(request: Request, message: str = Form(...), brain: str = Form(""),
                         session: str = Form(""), host: str = Form(""), agent: str = Form(""),
                         project: str = Form("")):
    """Queue a /chat turn in the background and reply immediately with `{"ok": true, "job_id"}`.

    Accepts the /chat fields with the same 400 checks. Poll `GET /chat/jobs/{job_id}` for the result.
    429 when the caller already runs too many jobs, 409 when this conversation (session + agent) has one."""
    resolved_agent, project_id, rejection = _cli_checks(message, brain, session, agent, project)
    if rejection is not None:
        return rejection
    lane = _cli_sess_key(session)
    if resolved_agent:
        lane += f"@{resolved_agent['slug']}"

    async def _job():
        out, key = await _cli_turn(message, brain, session, host, agent=resolved_agent, project_id=project_id)
        return _cli_payload(out, key)

    job_id, refusal = _CHAT_JOBS.start(_chat_job_owner(request), lane, _job)
    if refusal == "busy_owner":
        cap = chat_jobs.MAX_RUNNING_PER_OWNER
        return _setup_error(localefmt.chu(
            f"Đang có {cap} job chạy, chờ một job xong rồi gửi tiếp",
            f"{cap} jobs are already running, wait for one to finish",
        ), 429)
    if refusal == "busy_lane":
        return _setup_error(localefmt.chu(
            "Phiên này đang có một job chạy, chờ nó xong rồi gửi tiếp",
            "This session already has a running job, wait for it to finish",
        ), 409)
    return {"ok": True, "job_id": job_id}


@app.get("/chat/jobs/{job_id}")
async def chat_job_status(job_id: str, request: Request):
    """Job state `{"ok", "job_id", "status": running|done|error, "created_at", "finished_at"}`, with the
    /chat payload once done or `error` on failure. Unknown, expired or foreign ids answer 404."""
    snapshot = _CHAT_JOBS.get(_chat_job_owner(request), job_id)
    if snapshot is None:
        return _setup_error(localefmt.chu("Không có job này", "No such job"), 404)
    return {"ok": True, **snapshot}


@app.post("/chat/external")
async def chat_external(payload: dict = Body(...)):
    """Import finished turns from the owner's own Claude Code or Codex session (owner request, 20/11/2026).

    Sent by `tools/naota-sync/naota_sync.py` (Claude Code Stop hook / Codex `notify`) with an API token
    (scope `chat`). Body: {"source": "claude-code"|"codex", "session", "project", "turns": [{"id", "user",
    "assistant"}]}, or {"check": true} to verify URL and token only. No Naota turn runs
    (`chat_bridge.log_transcript`). 409 while the owner is chatting in that conversation; the hook retries."""
    if payload.get("check"):
        return {"ok": True, "sources": sorted(chat_bridge.TRANSCRIPT_SOURCES)}
    logged = await chat_bridge.log_transcript(
        payload.get("source") or "",
        payload.get("session") or "",
        payload.get("turns"),
        str(payload.get("project") or ""),
    )
    if logged.get("ok"):
        return logged
    return JSONResponse(logged, status_code=409 if logged.get("busy") else 400)


def _tg_bot_alive() -> bool:
    bot = _TG_BOT
    return bool(bot and bot._task and not bot._task.done())


@app.post("/telegram/send-file")
async def telegram_send_file(payload: dict = Body(...)):
    """Send one file over Telegram to a whitelisted chat. Agents call it with curl from localhost
    (exempt from login via _AUTH_LOCAL_EXACT; outside callers stay blocked).
    Body: {"path": "<absolute path>", "caption": "<short note>", "chat_id": "<asker id>"}.
    A whitelisted chat_id gets the file and the dedupe of its own session; without one the file goes to
    the bot owner (first whitelisted id). Files made during a turn are auto-attached anyway
    (collect_turn_files), so chats rarely need this."""
    body = payload or {}
    path = str(body.get("path", "")).strip().strip('"')
    caption = str(body.get("caption", "")).strip()
    chat_id = str(body.get("chat_id", "")).strip()
    if not _tg_bot_alive():
        return {"ok": False, "error": "Bot Telegram chưa chạy (bật ở Settings → Telegram)."}
    if not path:
        return {"ok": False, "error": "Thiếu path"}
    whitelist = _TG_BOT.chat_ids or []
    # Unknown ids never receive anything: they fall back to the bot owner.
    recipient = chat_id if chat_id and chat_id in whitelist else None
    sent, problem = await _TG_BOT.send_file(path, caption, chat=recipient)
    if not sent:
        return {"ok": sent, "error": problem}
    # Mark the file as sent on that session so the end-of-turn auto-attach skips it.
    try:
        ram = _TG_SESS.get(chat_id) if chat_id else None
        if ram is not None:
            ram["sent"].add(os.path.normcase(os.path.normpath(os.path.abspath(path))))
    except Exception:
        pass
    # Shared delivery record every send path writes; any channel's turn end reads it.
    delivery_ledger.note(recipient or (_TG_BOT.chat_ids or [""])[0], files=[path])
    return {"ok": sent, "error": problem}


# ------------------------------------------------------------------
# Web chat system commands: /compact /status /memory /plan /goal.
# The core shared with Telegram lives in lenh_he_thong.py; these are thin HTTP wrappers.
# They sit after the last route on purpose: tests/python/route_table.json records registration
# order, and a route added mid-file renumbers everything after it and collides with other PRs.
# ------------------------------------------------------------------

def _chat_session_busy_or_missing(store, session_id: str):
    """404 for an unknown session, 409 while it is answering, else None."""
    if not store.get_session(session_id):
        return JSONResponse({"error": localefmt.chu("phiên không tồn tại", "session does not exist")},
                            status_code=404)
    if _CHAT_RUNTIME.get_job(session_id):
        return JSONResponse({"error": localefmt.chu("phiên đang trả lời", "session is still answering"),
                             "ly_do": "dang_chay"}, status_code=409)
    return None


@app.post("/sessions/{session_id}/compact")
async def sessions_compact(session_id: str):
    """`/compact` from the chat box: compress the conversation now instead of at the automatic threshold.

    How depends on the session's engine (API engines fold into a summary, subscription engines rotate
    their native thread), see `lenh_he_thong.nen_phien`. Refused while a turn is reading the history."""
    chat_db = get_store()
    blocked = _chat_session_busy_or_missing(chat_db, session_id)
    if blocked is not None:
        return blocked
    session = chat_db.get_session(session_id)
    models = cfgmod.read_settings().get("model", {})
    provider, kind, api_key, api_model = _chat_provider_for_session(models, session)
    result = await lenh_he_thong.nen_phien(
        chat_db, session_id, kind=kind, prov=provider, api_key=api_key, model=api_model, api_stream=_api_stream
    )
    result["provider"] = provider
    result["model"] = api_model or ""
    return result


_DONG_TEP_CUOI = re.compile(r"(?:\s*\n\U0001F4CE [^\n]*)+\s*$")


def _fold_whitespace(value) -> str:
    return " ".join(str(value or "").split())


def _tim_tin_tua_lai(msgs, text: str, nth: int = 0):
    """Locate the stored user message a Rewind button refers to: scanning from the end, the (nth+1)-th user
    message whose typed text equals `text` after folding whitespace.

    Stored content can carry the dashboard's leading context blocks (`share_render.chu_nguoi_go`, mirrored by
    the bubble's chuNguoiGo) and trailing attachment lines, so both are stripped first. Matching is exact,
    never "contains", because the dashboard counts `nth` by equality ("ok" must not hit "ok làm đi")."""
    target = _fold_whitespace(text)
    if not target:
        return None
    remaining = nth
    for message in reversed(msgs):
        if message.get("role") != "user":
            continue
        typed = share_render.chu_nguoi_go(message.get("content") or "")
        if _fold_whitespace(_DONG_TEP_CUOI.sub("", typed)) != target:
            continue
        if remaining <= 0:
            return message
        remaining -= 1
    return None


@app.post("/sessions/{session_id}/rewind")
async def sessions_rewind(session_id: str, text: str = Form(...), nth: int = Form(0)):
    """Rewind under a chat question: remove it and every later message so the chat resumes just before it;
    the dashboard then refills the composer with that question.

    Native engine threads still contain the removed turns, so they are dropped as `/compact` does and the
    next turn reseeds from what remains; a compaction summary covering removed turns goes too. Refused
    while the chat is answering."""
    chat_db = get_store()
    blocked = _chat_session_busy_or_missing(chat_db, session_id)
    if blocked is not None:
        return blocked
    anchor = _tim_tin_tua_lai(chat_db.get_messages(session_id), text, max(0, int(nth or 0)))
    if not anchor:
        return JSONResponse({"error": localefmt.chu("không tìm thấy câu này trong hội thoại đã lưu",
                                                    "this message is not in the saved conversation"),
                             "ly_do": "khong_thay"}, status_code=404)
    removed = chat_db.rewind_from(session_id, int(anchor["id"]))
    kept = sum(
        1 for m in chat_db.get_messages(session_id)
        if m.get("role") in ("user", "assistant") and (m.get("content") or "").strip()
    )
    summary_span = int((chat_db.get_session(session_id) or {}).get("compact_count") or 0)
    if summary_span > kept:
        chat_db.set_compact(session_id, "", 0)
    dropped_threads = chat_db.clear_native_threads(session_id)
    chat_db.mark_thread_rotated(session_id)
    chat_db.set_last_input_tokens(session_id, 0)
    # A queued quota rerun would otherwise answer the question that was just removed.
    limit_resume.REGISTRY.cancel(session_id)
    return {
        "ok": True,
        "deleted": removed,
        "remaining": chat_db.count_messages(session_id),
        "threads": dropped_threads,
    }


@app.get("/slash/status")
async def slash_status(session_id: str = Query(""), brain: str = Query("brain")):
    """`/status` from the chat box: the session's real engine and model, brain, and whether it is running.

    Served as one endpoint because only here does `_chat_provider_for_session` apply the exact rule the
    next turn will run with (a broken pin falls back to the default); assembling it client-side drifted."""
    models = cfgmod.read_settings().get("model", {})
    session = (get_store().get_session(session_id) if session_id else None) or {}
    provider, kind, _key, model = _chat_provider_for_session(models, session)
    definition = _provider_def(provider) or {}

    def _count(field: str) -> int:
        return int(session.get(field) or 0)

    return {
        "provider": provider,
        "provider_label": definition.get("label") or provider,
        "kind": kind,
        "model": model or "",
        "pinned": bool(session.get("pinned_provider")),
        "brain": brain_label.display(_brain_root(brain)),
        "session_id": session_id or "",
        "msg_count": _count("msg_count"),
        "last_input_tokens": _count("last_input_tokens"),
        "compact_count": _count("compact_count"),
        "running": bool(session_id and _CHAT_RUNTIME.get_job(session_id)),
        "version": _app_version(),
    }


def _doc_muc_luc_bo_nho(brain: str, toi_da: int = 20000) -> dict:
    """The brain's long-term memory index (`memory/MEMORY.md`) plus how many detail files sit in `facts/`.

    The folder is lowercase on purpose: on Linux `Memory/` is a different folder Naota never reads."""
    root = Path(_brain_root(brain))
    memory_dir = root / "memory"
    index_file = memory_dir / "MEMORY.md"
    try:
        content = index_file.read_text(encoding="utf-8", errors="replace") if index_file.is_file() else ""
    except OSError:
        content = ""
    try:
        fact_count = len(list((memory_dir / "facts").glob("*.md")))
    except OSError:
        fact_count = 0
    return {
        "text": content[:toi_da],
        "cat_bot": len(content) > toi_da,
        "facts": fact_count,
        "path": "memory/MEMORY.md",
        "brain": brain_label.display(root),
    }


@app.get("/slash/memory")
async def slash_memory(brain: str = Query("brain")):
    """`/memory` from the chat box: the long-term memory index of the selected brain."""
    return await asyncio.to_thread(_doc_muc_luc_bo_nho, brain)


def _typed_during_goal(raw: str) -> list:
    """`them` decoded: a JSON list of what the owner typed while the goal ran; anything else is []."""
    if not (raw or "").strip():
        return []
    try:
        decoded = json.loads(raw)
    except ValueError:
        return []
    return [str(item) for item in decoded] if isinstance(decoded, list) else []


@app.post("/slash/block")
async def slash_block(kind: str = Form(...), dk: str = Form(""), vong: int = Form(1),
                      toi_da: int = Form(lenh_he_thong.GOAL_MAX_ROUNDS), left: str = Form(""),
                      them: str = Form("")):
    """Instruction block for `/plan` and `/goal` in the web chat.

    The server is the only author of this text (Telegram shares `lenh_he_thong`); the browser fetches it
    instead of keeping a JS copy that could silently drift."""
    if kind == "plan":
        return {"block": lenh_he_thong.khoi_ke_hoach()}
    if kind != "goal":
        return JSONResponse({"error": localefmt.chu("kind phải là plan hoặc goal", "kind must be plan or goal")},
                            status_code=400)
    if not (dk or "").strip():
        return JSONResponse({"error": localefmt.chu("thiếu điều kiện của mục tiêu", "missing the goal condition")},
                            status_code=400)
    ceiling = min(max(int(toi_da), 1), 20)
    round_no = min(max(int(vong), 1), ceiling)
    return {"block": lenh_he_thong.khoi_muc_tieu(dk, round_no, ceiling, left, _typed_during_goal(them))}


# ------------------------------------------------------------------
# Group-chat reply judge. Kept after the file's last route so `route_table.json` only grows at
# the end instead of renumbering, which keeps parallel PRs from colliding.
# ------------------------------------------------------------------
def _rp_bot(bot_id: str):
    found = chatbot_store.get_bot(bot_id)
    if found:
        return found, None
    return None, JSONResponse({"ok": False, "error": chatbot_store.LOI_KHONG_CO_BOT}, status_code=404)


_RP_CASE_FIELDS = ("id", "chat_id", "ts", "text", "correct_verdict", "reason", "source", "weight")


@app.get("/chatbots/{bot_id}/reply-policy")
async def reply_policy_state(bot_id: str, limit: int = Query(100), only_silent: bool = Query(False),
                             chat_id: str = Query("")):
    """A bot's judge state: config, recent decisions (silent ones included), learned cases, lessons and
    per-chat threshold offsets. A bot that never used it leaves the store untouched (no empty file)."""
    bot, missing = _rp_bot(bot_id)
    if missing:
        return missing
    state = {
        "ok": True,
        "config": chatbot_reply_policy.normalize_config(bot.get("reply_policy")),
        "stats": dict.fromkeys(("decisions", "silent", "labeled", "cases", "cases_bootstrap", "lessons"), 0),
        "decisions": [],
        "cases": [],
        "lessons": [],
        "offsets": [],
        "role_profile": "",
    }
    rp_db = chatbot_reply_policy_store
    if not rp_db.db_path().exists():
        return state
    state["stats"] = rp_db.stats(bot_id)
    state["decisions"] = rp_db.recent_decisions(bot_id, limit=limit, chat_id=chat_id, only_silent=only_silent)
    state["cases"] = [
        {field: case[field] for field in _RP_CASE_FIELDS} for case in rp_db.list_cases(bot_id, limit=100)
    ]
    state["lessons"] = rp_db.list_lessons(bot_id)
    state["offsets"] = rp_db.list_offsets(bot_id)
    state["role_profile"] = (rp_db.get_role_profile(bot_id) or {}).get("generated_text", "")
    return state


@app.post("/chatbots/{bot_id}/reply-policy/label")
async def reply_policy_label(bot_id: str, decision_id: int = Form(...), thumb: str = Form(...)):
    """Owner's thumbs up (up) or down (down) on one decision; the strongest label there is."""
    bot, missing = _rp_bot(bot_id)
    if missing:
        return missing
    profile = chatbot_runtime._rp_profile(bot, with_role=False)
    applied = chatbot_reply_policy.owner_label(chatbot_reply_policy_store, profile, decision_id, thumb)
    if applied:
        return {"ok": True, "label": applied}
    return _setup_error(localefmt.chu(
        "Không gắn được nhãn (quyết định không thuộc bot này, hoặc nút lạ)",
        "Could not apply the label (the decision does not belong to this bot, or the button is unknown)",
    ))


@app.post("/chatbots/{bot_id}/reply-policy/cases/{case_id}/delete")
async def reply_policy_case_delete(bot_id: str, case_id: int):
    _bot, missing = _rp_bot(bot_id)
    if missing:
        return missing
    deleted = False
    if chatbot_reply_policy_store.db_path().exists():
        deleted = chatbot_reply_policy_store.delete_case(bot_id, case_id)
    return {"ok": True, "deleted": deleted}


@app.post("/chatbots/{bot_id}/reply-policy/forget")
async def reply_policy_forget(bot_id: str, chat_id: str = Form("")):
    """"Forget everything": wipe the bot's learned cases, offsets and lessons (or those of one chat)."""
    _bot, missing = _rp_bot(bot_id)
    if missing:
        return missing
    if not chatbot_reply_policy_store.db_path().exists():
        return {"ok": True, "cases": 0, "lessons": 0}
    wiped = chatbot_reply_policy_store.forget(bot_id, chat_id)
    try:
        # Forgotten chat text has to leave the brain folder now rather than at the next mirror pass.
        await asyncio.to_thread(learned_mirror.sync_bot, bot_id, True)
    except Exception as e:  # noqa: BLE001
        print(f"[learned mirror] forget {bot_id}: {type(e).__name__}: {e}", file=sys.stderr)
    return {"ok": True, **wiped}


@app.get("/voice/brain-models")
async def voice_brain_models_route(provider: str = ""):
    """Model list for ONE fast-reply voice brain, so Settings never waits on `agy models` unless
    Antigravity is the one chosen. Placed after the last route so the route table only grows."""
    provider_id = str(provider or "").strip().lower()
    entry = voice_brain.BRAIN_PROVIDERS.get(provider_id)
    if not (provider_id and entry):
        return {"ok": False, "error": "unknown provider"}
    conf = cfgmod.read_settings()
    listed = await asyncio.to_thread(_voice_brain_models, provider_id, conf)
    return {
        "ok": True,
        "provider": provider_id,
        "models": listed,
        "default_model": entry["default_model"],
        "current": voice_brain.brain_model_for(conf.get("voice", {}) or {}, provider_id),
    }


@app.post("/share/rename")
async def share_rename(body: dict = Body(...)):
    """Rename a link on the Share page (an empty name returns to the file-title default), and/or change
    its custom address. Placed after the last route so the route table only grows."""
    token = body.get("token") or ""
    wants_slug = "slug" in body
    if wants_slug:
        # The address is applied first so a taken one leaves everything unchanged.
        try:
            if share_store.set_slug(token, body.get("slug") or "") is None:
                token = ""
        except ValueError as e:
            return {"ok": False, "error": str(e), "field": "slug"}
    if "nhan" in body or not wants_slug:
        link = share_store.rename(token, body.get("nhan") or "")
    else:
        link = share_store.get(token)
    if not link:
        return {"ok": False, "error": localefmt.chu("Link không tồn tại hoặc đã bị thu hồi.",
                                                    "The link does not exist or has been revoked.")}
    return {
        "ok": True,
        "token": link["token"],
        "nhan": link.get("nhan") or "",
        "slug": link.get("slug") or "",
        "url": share_store.public_path(link),
        "ten": await asyncio.to_thread(_share_ten, link),
    }


@app.post("/chatbots/{bot_id}/try")
async def chatbot_try(bot_id: str, text: str = Form(""), chat_type: str = Form("private"),
                      mentioned: str = Form(""), user_name: str = Form("")):
    """"Try bot" button: a fake message walks the real pipeline but nothing is sent out and no trace is
    kept (`chatbot_runtime.try_message`). Placed after the last route so the route table only grows."""
    outcome = await chatbot_runtime.try_message(
        bot_id, text, chat_type=chat_type, mentioned=_env_like_true(mentioned), user_name=user_name
    )
    if outcome.get("code") == "no_bot":
        return JSONResponse(outcome, status_code=404)
    return outcome


def _env_like_true(v) -> bool:
    return str(v or "").strip().lower() in {"1", "true", "yes", "on"}


@app.on_event("startup")
async def _ve_si_claude_creds():
    """Every 5 minutes, guard ~/.claude/.credentials.json: back up a healthy copy, restore and shout when it
    is broken or gone. Addresses Claude Code "randomly signing out" when the watchdog kills `claude` mid-write
    and leaves a truncated token file. Codex is immune since Naota itself holds the ChatGPT token."""
    async def _guard_forever():
        while True:
            try:
                import claude_cli as _ccli

                await asyncio.to_thread(_ccli.giu_credentials)
            except Exception:
                pass
            await asyncio.sleep(300)

    asyncio.create_task(_guard_forever())


@app.on_event("startup")
async def _soat_secret_hong():
    """At boot, loudly list encrypted secrets that no longer decrypt (lost or replaced .secret_key).
    Previously only a vague secrets_store line got buried in the log while 2FA silently failed open."""
    try:
        broken = cfgmod.secret_paths_hong()
        if not broken:
            return
        rule = "=" * 68
        lines = [
            rule,
            f"[secrets] {len(broken)} secret MÃ HOÁ KHÔNG GIẢI MÃ ĐƯỢC "
            f"(file .secret_key trong {cfgmod.STATE_DIR} bị mất/đổi?):",
            *(f"  - {p}" for p in broken),
            "Các giá trị này cần nhập lại (2FA: đăng nhập bằng mã khôi phục rồi bật lại).",
            rule,
        ]
        print("\n".join(lines), file=sys.stderr)
    except Exception:
        pass


def _block_orphan_voice_cards() -> int:
    """Block voice background Task cards still marked running; returns how many were blocked."""
    try:
        board = tasks_feature.store
    except Exception:
        return 0
    blocked = 0
    for root in board.board_roots() or []:
        for card in board.list_tasks(root, limit=500):
            if str(card.get("created_by")) != "voice" or str(card.get("status")) != "running":
                continue
            try:
                board.block(str(card["id"]), "", "voice_bg", "server khởi động lại nên việc nền không còn chạy")
            except Exception:
                continue
            blocked += 1
    return blocked


@app.on_event("startup")
async def _don_the_viec_giong_mo_coi():
    """Voice background work is an in-process asyncio task with no worker to pick it up again, so a restart
    leaves its Task card "running" forever. Mark such cards blocked with the real reason so the owner can
    hand the job out again."""
    try:
        count = await asyncio.to_thread(_block_orphan_voice_cards)
    except Exception as e:
        print(f"[voice bg] dọn thẻ mồ côi lỗi: {type(e).__name__}: {e}", file=sys.stderr)
        return
    if count:
        print(f"[voice bg] dọn {count} thẻ Việc mồ côi sau khi khởi động lại", file=sys.stderr)


async def _boot_housekeeping() -> None:
    """Cleanup that must finish before the first chat turn after a restart."""
    await asyncio.to_thread(_EVIDENCE_STORE.cleanup)
    # Stored tool results expire on their own clock; drop those that lapsed while the server was down
    # (during normal running the store sweeps itself on write).
    import tool_result_store

    await asyncio.to_thread(tool_result_store.sweep)
    # Phase 9 reconciliation: writes still RUNNING when the process died are never replayed; they become
    # UNKNOWN and keep their resource lock until resolved.
    unresolved = await asyncio.to_thread(_CONTEXT_RUNTIME.sweep_stale_writes)
    if unresolved:
        print(f"[write ledger] {len(unresolved)} write chuyển UNKNOWN sau restart", file=sys.stderr)


@app.on_event("startup")
async def _warm_mcp_hub():
    """Warm the MCP hub after boot so the first message or tool call does not wait for sessions to open
    (a first stdio npx start has to download its package).

    Simply calling `discover_all("full")` used to lose sources right after updates (notably Pancake POS):
    that path applies the chat turn's 20-second per-source limit, meant for a waiting user. After an update
    the pool is empty (and on Docker the npm/uv caches are gone), so slow sources missed the cut, the short
    tool list got cached, and CLI engines, which read the list once per session, kept it for the whole chat.

    Now the pool is warmed first with a generous limit (`mcp_client.warm_pool`) and only then cached; sources
    still cold are retried twice more and the cache refreshed, instead of keeping the short list."""
    async def _warm():
        try:
            await _boot_housekeeping()
            await asyncio.sleep(3)
            if not _hub_enabled():
                return
            targets = await asyncio.to_thread(mcp_store.resolved, True)
            _, cold = await mcp_client.warm_pool(targets)
            await mcp_hub.discover_all("full", force_refresh=True)
            # Cold usually means npx/uvx still downloading or a flaky remote: rewarm just those (warm ones cost
            # one round trip) and refresh the cache so they reappear without anyone asking again.
            for pause in (20, 60):
                if not cold:
                    return
                await asyncio.sleep(pause)
                cold_ids = set(cold)
                retry = [conn for conn in await asyncio.to_thread(mcp_store.resolved, True) if conn["id"] in cold_ids]
                if not retry:
                    return
                _, cold = await mcp_client.warm_pool(retry)
                await mcp_hub.discover_all("full", force_refresh=True)
            if cold:
                print(f"[hub warmup] {len(cold)} nguồn MCP vẫn chưa nóng sau 3 lượt - "
                      "vòng kiểm sức khoẻ sẽ thử tiếp", file=sys.stderr)
        except Exception as e:
            print(f"[hub warmup] {e}", file=sys.stderr)

    asyncio.create_task(_warm())


def _shutdown_step(action) -> None:
    """Run a shutdown step, ignoring any failure so the remaining steps still run."""
    try:
        action()
    except Exception:
        pass


@app.on_event("shutdown")
async def _shutdown_mcp_pool():
    """On shutdown, close the long-lived MCP sessions and the other background workers.

    MCP sessions here means stdio subprocesses and httpx clients.
    """
    # Since 16/11/2026 a chat turn cancelled from this point was cut off by the stop, not finished:
    # its ledger row is kept so the next process answers it again (turn_ledger.py).
    turn_ledger.closing = True
    # Improvement workers stop first, in this order; each says so on its own line if it cannot.
    for stop_workers, note in (
        (_shutdown_improvement_candidates, "candidate_shutdown_incomplete"),
        # Trial workers are drained already when the service reports storage it could not settle.
        (_shutdown_improvement_trials, "trial_shutdown_incomplete"),
    ):
        try:
            await stop_workers()
        except Exception:
            print(f"[improvement shutdown] {note}", file=sys.stderr)
    try:
        await tasks_feature.shutdown()
    except Exception as exc:
        print(f"[kanban shutdown] {exc}", file=sys.stderr)
    _shutdown_step(lambda: zalo_personal_channel.stop())
    for owner_channel in owner_channels.ALL:
        _shutdown_step(lambda channel=owner_channel: channel.stop())
    with contextlib.suppress(Exception):
        await mcp_client.pool.close_all()
    # Shells of the Code tab live in their own process group (setsid) and outlive the server unless
    # closed here, leaving orphans that keep ports and files open.
    _shutdown_step(lambda: terminal.KHO.dong_het())


# Assistant-level Resonance routes (A1), registered after the last route so the old table keeps its order.
resonance_api.register_agents(app, _RESONANCE_API_DEPS)
# Learning from feedback (A3): reactions on reports and the assistant's lessons, registered last like A1.
resonance_api.register_learning(app, _RESONANCE_API_DEPS)
# A4: preview of drafts waiting for the brain owner's approval (appended at the end of the table).
resonance_api.register_a4(app, _RESONANCE_API_DEPS)
# A5: choosing a reviewer for an assistant's work (appended at the end of the table).
resonance_api.register_a5(app, _RESONANCE_API_DEPS)


# -- Team chat groups (T1, spec team-chat) --
import team_api  # noqa: E402
import team_runner  # noqa: E402
import team_engine  # noqa: E402
import team_gate  # noqa: E402
import team_host  # noqa: E402

# Team machinery that no test patches lives in team_host.py. It looks up the names of this module
# when it runs (through the namespace handed over here), so patching main.<name> still reaches it.
team_host.register(app, team_host.TeamHostDeps(namespace=globals()))
# The old names, for the code kept below and for tests and tools that read main.<name>.
from team_host import (  # noqa: E402,F401
    _agent_judge_engine_label,
    _judge_dm_owner_message,
    _learned_mirror_loop,
    add_judge_view_part as _register_judge_view_part,
    after_team_job as _team_job_done,
    aim_at_plan_account as _step_plan_account,
    apply_member_effort as _team_reasoning,
    asset_notes as _team_asset_notes,
    assistant_meta as _agent_judge_meta,
    attach_files as _team_attach,
    auto_is_on as _agent_judge_resonance_on,
    build_judge as _agent_judge_build,
    clarify_sentence as _judge_clarify_template,
    clear_team_notice as _team_notice_done,
    CODEX_SERVER_NAME as _CODEX_SERVER_NAME_RE,
    context_history as _agent_judge_history,
    describe_pictures as _team_describe,
    DM_RELEASE_TASKS as _JUDGE_DM_TASKS,
    doc_adder as _team_doc_adder,
    docs_block as _team_docs_block,
    EFFORT_SETTING_CARDS as _EFFORT_SETTING_PROVIDERS,
    fallback_main_model as _team_main,
    gate_alternatives as _team_gate_choices,
    gate_refusal as _gate_refusal,
    gate_support as _team_gate_support,
    HOLD_BACK_CHARS as PLAN_ROTATION_HOLD_CHARS,
    hook_judge_into_pulse as _wire_judge_with_pulse,
    ignore_policy_change as _judge_policy_change_noop,
    judge_contexts as _judge_contexts,
    JUDGE_SLOT as _AGENT_JUDGE,
    judge_store as _agent_judge_store,
    JUDGE_STORE_SLOT as _AGENT_JUDGE_STORE,
    judge_view as _judge_view_for,
    JUDGE_VIEW_ADDED as _JUDGE_VIEW_REGISTERED,
    LEARNING_SLOT as _TEAM_LEARNING,
    MandateSources as _MandateDeps,
    member_recall_block as _team_recall_block,
    member_turn_level as _team_turn_level,
    mirror_judge_store as _learned_judge,
    mirror_resonance_store as _learned_resonance,
    MIRROR_TASKS as _LEARNED_MIRROR_TASKS,
    notify_team_owner as _team_notify,
    own_model_available as _agent_spec_available,
    OWNER_WAIT_PATTERN as _TEAM_ASKS_OWNER,
    pinned_folder as _team_pinned_cwd,
    plan_limit_hit as _step_limit_hit,
    PlanRotation as _PlanRotation,
    private_chat_history as _judge_private_history,
    record_member_usage as _team_record_usage,
    release_dm_waits as _judge_dm_release_sync,
    release_dm_waits_later as _judge_dm_release_bg,
    rest_after_member_failure as _team_quota_next,
    rest_and_pick_next_account as _step_quota_next,
    resumed_at_of as _agent_judge_resumed_at,
    send_for_judge as _judge_send,
    shared_judge as _agent_judge,
    skill_block as _team_skill_block,
    SKILL_HEADER as _TEAM_SKILL_HEADER,
    skill_section as _team_skill_section,
    SKILL_TEXT_LIMIT as TEAM_SKILL_MAX_CHARS,
    stream_step as _step_run,
    team_files_folder as _team_files_dest,
    team_history as _judge_team_history,
    team_learning as _team_learning,
    TeamAdmin as _TeamAdmin,
    UNDECIDED_STEP_EVENTS as _STEP_RUN_QUIET,
)


def _team_agent_info(root, agent_key, surface=None):
    """Resolve a team member by its stable key: current slug, name, system prompt (role, memory, owner rules,
    lessons) and own model. None when the key is retired, the file is gone or no identity registry exists
    yet; the runner then treats the member as having left."""
    try:
        registry_file = Path(cfgmod.STATE_DIR) / "resonance.sqlite3"
        if _RESONANCE_STORE is None and not registry_file.is_file():
            return None
        member = _resonance_store().agent_by_key(root, agent_key)
    except Exception:  # noqa: BLE001
        return None
    if not member or member.get("status") != "active":
        return None
    slug = member["slug"]
    if not _agent_md_path(root, slug):
        return None
    # Only the team runner passes surface="team"; pulse scans and self-review reuse the persona but are not
    # a surface the owner can target with a procedure overlay (M5).
    persona_of = _workflow_agent_helpers(root, None)[1]
    name, system, model, provider = persona_of(slug, surface, agent_key)
    role = ""
    reasoning = AGENT_REASONING_DEFAULT
    try:
        meta, _body = _read_md(_agent_md_path(root, slug))
        role = str((meta or {}).get("role") or "")
        reasoning = _agent_reasoning(meta)
    except Exception:  # noqa: BLE001
        pass
    return {
        "slug": slug,
        "name": name,
        "system": system,
        "model": model or "",
        "model_provider": provider or "",
        "role": role,
        "reasoning": reasoning,
    }


_TEAM_ENGINE_BUILD_REAL = team_engine.build
_TEAM_ENGINE_BUILD_TOOLS_REAL = team_engine.build_tools
# Permission level of a team Work/Help turn: `full`, as in a private chat with that member (_muc_quyen_luot_chat).
TEAM_WORK_MODE = "full"


def _codex_config_toml():
    """Parsed ~/.codex/config.toml of the user, or {} when it is absent or unreadable."""
    try:
        import tomllib

        config_path = claude_cli._codex_home() / "config.toml"
        if not config_path.is_file():
            return {}
        return tomllib.loads(config_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _servers_except_naota(table) -> list:
    return sorted(name for name in (table or {}).keys() if name != "naota")


def _codex_user_mcp_servers():
    """Top-level MCP servers of the user's Codex config other than Naota's hub, which Codex would call
    without the gate. Only top-level ones: a restricted Codex run disables each with
    `-c mcp_servers.<name>.enabled=false`, which merges into the existing table, whereas servers living only
    under some other `[profiles.X]` are never loaded by Naota (it has its own profile)."""
    return _servers_except_naota(_codex_config_toml().get("mcp_servers"))


def _codex_profile_mcp_servers():
    """MCP servers declared in the Codex profile Naota runs with; no override can switch those off safely."""
    try:
        profiles = _codex_config_toml().get("profiles") or {}
        ours = profiles.get(mcp_hub.codex_profile_name()) or {}
    except Exception:  # noqa: BLE001
        return []
    return _servers_except_naota(ours.get("mcp_servers"))


def _step_engine(eng, provider: str):
    """Point a workflow step's plan engine at the account due to run now. A card with extra accounts comes back
    wrapped in `_PlanRotation`; a single-account card (or Claude Code on an API key) returns the engine itself."""
    _step_plan_account(eng, provider)
    try:
        model_settings = cfgmod.read_settings().get("model") or {}
        if plan_accounts.in_use(provider) and plan_accounts.has_extra(model_settings, provider):
            return _PlanRotation(eng, provider)
    except Exception as exc:  # noqa: BLE001 - account rotation must never cost the step
        print(f"[plan accounts] rotation for step engine {provider} skipped: {type(exc).__name__}: {exc}",
              file=sys.stderr)
    return eng


def _report_failure(where, exc):
    """One stderr line for a failure that is logged and then ignored: `[where] ExcType: message`."""
    print(f"[{where}] {type(exc).__name__}: {exc}", file=sys.stderr)


@contextlib.contextmanager
def _failure_logged(where):
    """Run the block and swallow any Exception it raises, reported through `_report_failure(where, ...)`."""
    try:
        yield
    except Exception as exc:  # noqa: BLE001
        _report_failure(where, exc)


def _team_engine_for(team, agent_key, role):
    """Engine factory for the turns of one team member; returns (provider, model, run).

    A text turn runs in the reply-policy sandbox: empty folder, no MCP, every tool refused. A
    Work/Help turn (`tool_turn`) runs like a private chat with the member, behind the team's tool
    gate when one is set. The model is the member's own, or the main model when it has none or
    cannot run it (`team_engine.choose_spec`); the background model is never used here.

    The engine is fully built and checked before `req["engine_started"]` is awaited, so a failed
    build raises `EngineUnavailable` early and the turn is refunded. Outcomes follow the text-only
    contract (`team_runner.TextOnlyOutcome`): errors, sign-in failures, tool calls, a missing or
    empty final are failed turns. NAOTA_LESSON / NAOTA_RULE lines are only parsed here; `commit`
    writes them once the runner accepted the output, after checking that the durable key still names
    the same slug."""
    brain_id = team["brain_id"]
    info = _team_agent_info(brain_id, agent_key) or {}
    cfg = cfgmod.read_settings() or {}

    def pick(tools=False):
        return team_engine.choose_spec(
            info.get("model") or "",
            info.get("model_provider") or "",
            _team_main(cfg, tools=tools),
            _agent_model_provider,
            lambda spec: _agent_spec_available(spec, cfg),
            tools=tools,
        )

    text_spec = pick()
    tool_spec = pick(tools=True)

    def assembled(make):
        """Run one `team_engine` builder, its refusal turned into the runner's."""
        try:
            return make()
        except team_engine.TeamEngineUnavailable as refusal:
            raise team_runner.EngineUnavailable(refusal.reason)

    def confirmed(built, card):
        alive = getattr(built, "is_available", None)
        if callable(alive) and not alive():
            raise team_runner.EngineUnavailable(
                f"engine {card} chưa sẵn sàng (kiểm tra trang Models)"
            )
        return built

    def no_real_engine(current, real):
        # Test guard: with NAOTA_NO_REAL_TEAM_ENGINE=1 a test that forgot to fake the engine stops
        # here instead of starting a real CLI (team, scan and learning turns all share this
        # factory). A faked builder passes.
        if current is real and os.environ.get("NAOTA_NO_REAL_TEAM_ENGINE") == "1":
            raise team_runner.EngineUnavailable(
                "NAOTA_NO_REAL_TEAM_ENGINE: không dựng engine nhóm thật"
            )

    def pinned_folder():
        sid = team.get("session_id") or ""
        with contextlib.suppress(Exception):  # a broken folder binding means the brain itself
            return coding_store.cwd_cua_phien(sid) if sid else ""
        return ""

    def tool_engine(system, tag, gate_id=""):
        # A Work/Help step works in the team's pinned folder (or the brain), the hub at private-chat
        # level, brain files through `naota_vault`. Behind a gate (`work_mode`, team_gate.py) the
        # hub runs `gated`, native tools run at `auto` (Codex sandbox, Grok deny) and Claude gets a
        # PreToolUse hook; a provider that cannot stop its own tools beforehand is refused here,
        # with the reason, before anything starts.
        no_real_engine(team_engine.build_tools, _TEAM_ENGINE_BUILD_TOOLS_REAL)
        card = str(tool_spec.get("provider") or aux_engine.CLAUDE)
        is_codex = card == aux_engine.CODEX
        verdict = _team_gate_support(card) if gate_id else {"ok": True}
        if not verdict["ok"]:
            choices = tuple(_team_gate_choices(card, cfg))
            refusal = team_gate.unsupported_text(
                verdict["reason"], assistant=info.get("name") or "", choices=choices
            )
            raise team_runner.EngineUnavailable(refusal)
        brain_dir = str(_brain_root(brain_id))
        here = pinned_folder()
        if gate_id and is_codex and not here:
            # Codex's own file tools write anywhere under their folder with no hook in between, so
            # an unpinned gated step works in the team's folder inside the brain, away from the root
            # that holds plugins/ and settings. Other brain files stay reachable through the hub's
            # gated file tool.
            team_dir = Path(brain_dir) / "teams" / str(team["team_id"])
            team_dir.mkdir(parents=True, exist_ok=True)
            here = str(team_dir)
        here = here or brain_dir
        hub_mode = team_gate.HUB_MODE if gate_id else TEAM_WORK_MODE
        shell = claude_engine(system_prompt=system, cwd=here, tag=tag)
        _apply_mcp(shell, mode=hub_mode, brain=brain_id)
        if gate_id:
            shell.team_gate = gate_id
            team_gate.set_roots(gate_id, [here, brain_dir])
            native_mode = "auto" if card in (aux_engine.CODEX, aux_engine.GROK_CLI) else hub_mode
        else:
            native_mode = TEAM_WORK_MODE
        engine = assembled(
            lambda: team_engine.build_tools(
                tool_spec, shell, tag, cfg, mode=native_mode, codex_profile=_write_codex_profile
            )
        )
        if gate_id and is_codex:
            # Natives keep Codex's offline `auto` sandbox; hub tools get the gated level and the
            # turn key, so only an approved outside action gets through. ChatGPT apps outside the
            # hub and shell network stay off.
            mcp_hub.dat_codex_team_gated(engine.extra_config, tat_server=_codex_user_mcp_servers())
            engine.hub_turn = True
        if is_codex:
            with contextlib.suppress(Exception):  # Codex reports a sign-in problem on its own
                openai_oauth.write_codex_auth()
        _step_plan_account(engine, card)  # the same account choice (rotation) as a chat turn
        if card == aux_engine.CLAUDE and steer_inbox.INBOX.has_tag(tag):
            # The owner's messages to this member reach the step after each tool call. ClaudeSDK
            # only turns its steer hook on for chat tags, so this one engine gets it here and
            # claude_sdk_engine.py keeps the exact bytes its qualification pinned (test_plan_limits
            # CANARY). The hook finds the step by tag.
            engine._steer_on = lambda _t=tag: steer_inbox.INBOX.has_tag(_t)
        return confirmed(engine, tool_spec["provider"])

    def text_engine(system, tag):
        no_real_engine(team_engine.build, _TEAM_ENGINE_BUILD_REAL)
        # bare=False: member turns keep the preset their sessions and gate hooks were qualified
        # with.
        sandbox = _reply_policy_sandbox_engine(system, tag, cwd_name="team_cwd", bare=False)
        built = assembled(lambda: team_engine.build(text_spec, sandbox, tag, cfg))
        _step_plan_account(built, str(text_spec.get("provider") or aux_engine.CLAUDE))
        return confirmed(built, text_spec["provider"])

    def calls_made(tracker):
        return int(getattr(tracker, "tool_calls", 0) or 0)

    async def one_pass(req, tag, with_tools, spec, card):
        """Build the engine and stream a single attempt; returns (engine, tracker, result or None, error or None)."""
        if with_tools:
            built = await asyncio.to_thread(
                tool_engine, req["system"], tag, str(req.get("team_gate") or "")
            )
        else:
            built = await asyncio.to_thread(text_engine, req["system"], tag)
        level = _team_turn_level(info, spec, cfg)
        prompt = _team_reasoning(built, level, req["prompt"], card)
        # the tool spec may differ from the text one (Grok Build, Antigravity): report the engine
        # really used
        await req["engine_started"](*((spec["provider"], spec["model"]) if with_tools else ()))
        tracker = team_runner.ToolTurnOutcome() if with_tools else team_runner.TextOnlyOutcome()
        exec_meta = dict((turn_context.current() or {}).get("execution") or {})
        had_session = bool(getattr(built, "session_id", None))
        stream = built.query(prompt)
        outcome, failure, state = None, None, "error"
        try:
            async for event in stream:
                tracker.note(event)
            outcome = tracker.result()
            # Claude Code can print its out-of-quota sentence as the answer instead of an error;
            # posted as a reply it would keep every other account from ever getting the turn.
            answer = outcome["text"]
            if _het_luot_ap_dao(answer) and _step_limit_hit(card, answer)[0]:
                raise team_runner.EngineOutcomeError("final_error", answer.strip()[:200])
            state = "completed"
        except asyncio.CancelledError:
            state = "cancelled"
            try:
                await asyncio.to_thread(claude_cli.cancel_all, tag)
            finally:
                with contextlib.suppress(BaseException):  # the generator is being cancelled
                    await stream.aclose()
            raise
        except Exception as exc:
            # The runner learns how many tools a failed turn called (team_retry): only zero lets a
            # Work/Help step be retried automatically; a text-only turn never has any.
            with contextlib.suppress(Exception):  # some exception types refuse new attributes
                exc.team_tool_calls = calls_made(tracker)
            failure = exc
        finally:
            exec_meta["cli_session_id"] = getattr(built, "session_id", None)
            exec_meta["cli_session_new"] = not had_session
            # usage is written on every exit and never changes how the turn runs
            used_model = getattr(built, "model", None) or spec.get("model") or ""
            _team_record_usage(
                spec["provider"],
                used_model,
                tracker,
                execution=exec_meta,
                status=state,
                expected_requests=getattr(built, "usage_request_count", None),
            )
        return built, tracker, outcome, failure

    def lessons_of(req, answer):
        # A NAOTA_RULE from a team turn counts as the owner's rule only when the turn answers the
        # owner's own message (team_runner.REPLY_ROLES); other turns keep it only through the
        # evidence check, like workflow steps (_rules_without_owner). Kept rules are stored as
        # team-scoped lessons.
        found_rules, remainder = agent_rules.extract_rules(answer)
        found_lessons, cleaned = _boc_bai_hoc(remainder)
        answers_owner = req.get("role") in team_runner.REPLY_ROLES
        if not answers_owner:
            found_rules = _rules_without_owner(found_rules, f"team {info.get('slug') or ''}")
        return [*found_lessons, *found_rules], cleaned

    async def answer(req):
        # Every turn has its own tag: a cancelled or timed-out turn (team_runner.TURN_TIMEOUT_S)
        # kills exactly its own engine process before the busy lock is released, so a retry never
        # overlaps a process still alive.
        turn_tail = str(req.get("turn_id") or "")[-10:]
        tag = "team-" + str(req["team_id"])[-8:] + "-" + turn_tail
        with_tools = bool(req.get("tool_turn"))
        spec = tool_spec if with_tools else text_spec
        card = str(spec.get("provider") or aux_engine.CLAUDE)
        steer_sid = req.get("steer_sid")
        if with_tools and steer_sid:
            # owner messages to this member reach the step at its next tool call (Claude Code hook
            # by tag, the API engines read the turn's inbox from context)
            steer_inbox.INBOX.attach_tag(str(steer_sid), tag)
        # An account out of quota rests and the turn moves to the card's next account, like a chat turn (spec
        # 6.4); `moved_note` is the line the message carries when that happened.
        hops, moved_note = 0, ""
        built, tracker, outcome, failure = await one_pass(req, tag, with_tools, spec, card)
        while failure is not None:
            # The tired account rests whatever happens; the turn only runs again when it called no
            # tool (a refusal comes before any work, and repeating real work could send or post
            # twice).
            spare = await asyncio.to_thread(_team_quota_next, card, built, failure)
            if not spare or hops >= REROUTE_MAX_HOPS or calls_made(tracker):
                raise failure
            hops, moved_note = hops + 1, spare["status"]
            retry_line = f"[plan accounts] team {tag}: {card} account has no quota left, retrying on {spare['id']}"
            print(retry_line, file=sys.stderr)
            built, tracker, outcome, failure = await one_pass(req, tag, with_tools, spec, card)

        own_slug = info.get("slug") or ""
        learned, cleaned = lessons_of(req, outcome["text"])

        def write_lessons():
            current_slug = (_team_agent_info(brain_id, agent_key) or {}).get("slug")
            if not own_slug or current_slug != own_slug:
                raise RuntimeError("agent đã đổi danh tính, không ghi bài học")
            if learned and team.get("session_id"):
                # A team turn's lessons go to this team's own lesson scope (self source, tagged with
                # turn, job and step), never MEMORY.md, so nothing leaks into other teams or private
                # chats.
                sources = ["turn:" + str(req.get("turn_id") or "")]
                sources += [
                    f"{label}:{req[key]}"
                    for label, key in (("task", "task_id"), ("step", "step_id"))
                    if req.get(key)
                ]
                agent_lessons.record_self_lessons(
                    _resonance_store(),
                    agent_key=agent_key,
                    context_ref=f"team:{team['team_id']}",
                    lessons_=learned,
                    source_refs=sources,
                )
            _log_agent_run(brain_id, own_slug, "", cleaned)

        notes = [part for part in (spec.get("note") or "", moved_note) if part]
        return {
            "text": cleaned,
            "tokens_in": outcome["tokens_in"],
            "tokens_out": outcome["tokens_out"],
            "cost_usd": outcome.get("cost_usd"),
            "lessons": learned,
            "commit": write_lessons,
            "engine_note": " ".join(notes),
        }

    async def member_turn(req):
        # The turn context is bound before any asyncio.to_thread, so engine constructors and CLI
        # correlation see it.
        bound = turn_context.current() or turn_context.make("team", chat_id=req.get("team_id"))
        once = req.get("once_key")
        if once:
            # A tool step logs its outside actions once per step chain (once_ledger.py, keyed on
            # `job`), so after a restart it can run again without sending or posting a second time.
            bound["job"] = str(once)
        meta = {
            key: req.get(key)
            for key in ("team_id", "task_id", "step_id", "turn_id", "attempt", "job_revision")
        }
        meta.update(role=role, purpose=req.get("purpose") or role, execution_id=uuid.uuid4().hex)
        bound["execution"] = turn_context.execution_metadata(meta)
        handle = turn_context.bind(bound)
        try:
            reply = await answer(req)
        finally:
            turn_context.reset(handle)
        return reply

    member_turn.marks_engine = True
    return text_spec["provider"], text_spec["model"], member_turn


_FEEDBACK_PROJECTOR = [None]


def _feedback_projector():
    """The shared feedback projector (T2): private chats (session store), teams (team store once it exists) and the
    reason log in resonance. Built once."""
    cached = _FEEDBACK_PROJECTOR[0]
    if cached is not None:
        return cached

    def teams_or_none():
        return _TEAM_API.teams() if _TEAM_API.exists() else None

    def message_view(team_id, session_id, message_id):
        if _TEAM_API.exists():
            return _TEAM_API.runner().team_message_view(team_id, session_id, message_id)
        return None

    def label_with_judge(*args, **kwargs):
        return _agent_judge().label(*args, **kwargs)

    made = feedback_projector.FeedbackProjector(resonance=lambda: _resonance_store(), sessions=lambda: get_store(),
                                                teams=teams_or_none, team_view=message_view,
                                                judge_label=label_with_judge)
    _FEEDBACK_PROJECTOR[0] = made
    return made


# -- Per-agent judge (T3 part J, team-chat-t3-judge) --
import agent_judge  # noqa: E402
import agent_judge_store  # noqa: E402


def _resonance_db_present():
    if _RESONANCE_STORE is not None:
        return True
    return Path(cfgmod.STATE_DIR).joinpath("resonance.sqlite3").is_file()


# -- Learned-knowledge mirror: what bots and assistants learned is also written into the brain folder
#    (`Naota/learned/`), so a copied, moved or GitHub-restored brain keeps it (server/learned_mirror.py). --
import learned_mirror  # noqa: E402


learned_mirror.configure(resonance=_learned_resonance, judge=_learned_judge)


_JUDGE_SANDBOX_PROMPT = ("Bạn là bộ phán xử nói/chờ/im của một nhóm trợ lý. Chỉ trả về đúng khuôn "
                         "JSON được yêu cầu, không thêm lời dẫn.")


async def _agent_judge_ask(prompt: str, purpose: str = "", started=None) -> str:
    """One judge call on the background model chosen on the Models page, text only: empty folder, no MCP, every
    tool refused (the prompt carries chat text). The model is never picked here. An engine that is not ready
    raises `EngineUnavailable` before any model call (the turn is refunded); `started()` marks the moment right
    before the call."""
    if os.environ.get("NAOTA_NO_REAL_JUDGE_ENGINE") == "1":
        # Test guard (tests/run.py, tests/python/_paths.py): a real model is never built; the turn is refunded and
        # the candidate stays silent with a reason. The same `== "1"` test as agent_judge.real_engine_blocked and
        # `_learn_engine_for`.
        raise agent_judge.EngineUnavailable("NAOTA_NO_REAL_JUDGE_ENGINE: không dựng engine phán xử thật")
    box = _reply_policy_sandbox_engine(_JUDGE_SANDBOX_PROMPT, "agent-judge", cwd_name="agent_judge_cwd")
    judge_engine = aux_engine.strip_tools(_aux_swap(box, mode="suggest", tag="agent-judge"), box)
    if not judge_engine.is_available():
        raise agent_judge.EngineUnavailable("engine việc nền chưa sẵn sàng (kiểm tra trang Models)")
    if callable(started):
        started()
    reply = ""
    async for item in judge_engine.query(prompt):
        what = item.get("type")
        if what == "final":
            reply = item.get("content", "") or ""
        elif what == "error":
            raise RuntimeError(str(item.get("content") or "lỗi engine")[:200])
    return reply


def _team_ceiling():
    """Shared turn ledger for team turns (T2, design 3.1, 9.1): each team turn books its slot in resonance.sqlite3
    before the engine runs."""
    return agent_ledger.TeamCeiling(_resonance_store())


# A team pushes once the whole JOB is done, not after each member's turn: several members may share one worktree
# and half-finished edits must not be committed. The prompt text stays in Vietnamese.
TEAM_GITHUB_NOTE = ("Trong nhóm: Naota kiểm tra, commit và đẩy lên GitHub khi CẢ VIỆC NHÓM xong (không phải sau từng "
                    "lượt), nên mỗi thành viên để lại worktree ở trạng thái chạy được khi kết thúc phần của mình.")


_TEAM_API = team_api.register(app, team_api.TeamApiDeps(
    brain_key=lambda b: _brain_key(b),
    session_store=lambda: get_store(),
    task_store=lambda: tasks_feature.store,
    resonance_store=lambda: _resonance_store(),
    agents_meta=_resonance_agents_meta,
    agent_info=lambda root, key: _team_agent_info(root, key, "team"),
    engine_for=_team_engine_for,
    broadcast=lambda ev: _CHAT_RUNTIME.publish(ev),
    notify=_team_notify,
    notice_done=_team_notice_done,
    admin=_TeamAdmin(),
    owner_name=lambda: ((cfgmod.read_settings().get("auth") or {}).get("username") or ""),
    ceiling=_team_ceiling,
    projector=_feedback_projector,
    judge=lambda: _agent_judge(),
    learning=_team_learning,
    contrib_reader=lambda ref: _team_contrib_reader(ref),
    attach=_team_attach,
    docs_block=_team_docs_block,
    recall_block=lambda brain_id, agent_key, query: _team_recall_block(brain_id, agent_key, query),
    describe=_team_describe,
    mandate_deps=lambda: _MandateDeps(),
    check_command=lambda cmd, cwd: _MandateDeps().run_test(cmd, cwd),
    brain_root=lambda team: Path(_brain_root(team["brain_id"])),
    work_dir=_team_pinned_cwd,
    report=_notify_owner,
    job_done=_team_job_done,
    skill_block=_team_skill_block))


# ============================================================
# Share a whole team as one file (team_bundle.py); the idea comes from OpenMausBot's "Share team".
# ============================================================
TEAM_SHARE_PINS = 20


def _team_op_failed(ex):
    message = localefmt.chu(ex.vi, ex.en)
    return JSONResponse({"ok": False, "error": message}, status_code=ex.code)


def _team_ops_unavailable():
    message = localefmt.chu("Team chưa sẵn sàng", "Teams are not ready")
    return JSONResponse({"ok": False, "error": message}, status_code=503)


@app.get("/teams/{team_id}/export")
async def teams_export(team_id: str, brain: str = "brain"):
    """A single `.naota.zip`: the members' partner files (model fields and Auto dropped, secrets scrubbed), their
    skills, and `naota-team.json` (name, description, tags, leader, members, pinned team messages as
    instructions)."""
    ops = team_api.current()
    if ops is None:
        return _team_ops_unavailable()

    def build_zip():
        row = ops.team(ops.root(brain), team_id)
        joined = [m for m in _TEAM_API.teams().members(team_id) if m.get("slug_at_join")]
        member_slugs = [m["slug_at_join"] for m in joined]
        lead_key = row.get("leader_key")
        lead_slug = next((m["slug_at_join"] for m in joined if m["agent_key"] == lead_key), "")
        pins = _TEAM_API.deps.session_store().team_decisions(row["session_id"], TEAM_SHARE_PINS)
        instructions = [str(p.get("content") or "") for p in pins]
        zipped, _ = share_bundle.build_bundle(
            "agent", member_slugs, agents_dir=_agents_dir(brain), workflows_dir=_workflows_dir(brain),
            skills_root=_skills_dir(brain), include_deps=True, system_slugs=system_sync.system_skill_slugs(),
            app_version=_app_version())
        if not zipped:
            raise team_api.OpError(400, "Team chưa có cộng sự nào để chia sẻ", "The team has no partners to share")
        manifest = team_bundle.team_manifest(row, member_slugs, lead_slug, instructions)
        stem = share_bundle._safe_name(row.get("name") or "team")
        return team_bundle.add_team_entry(zipped, manifest), stem + ".team.naota.zip"

    try:
        payload, name = await asyncio.to_thread(build_zip)
    except team_api.OpError as ex:
        return _team_op_failed(ex)
    disposition = f'attachment; filename="{name}"'
    return Response(content=payload, media_type="application/zip", headers={"Content-Disposition": disposition})


_TEAM_FILE_MAX_BYTES = 25 * 1024 * 1024


def _team_import_description(manifest):
    """The new team's description: the file's own text followed by its pinned instructions as a bullet list."""
    text = manifest.get("description") or ""
    notes = manifest.get("instructions")
    if not notes:
        return text
    listed = "\n".join("- " + line for line in notes)
    return text + "\n\n" + listed if text else listed


@app.post("/teams/import")
async def teams_import(file: UploadFile = File(...), brain: str = Form("brain"), preview: str = Form("0")):
    """Bring a team file into this brain. `preview=1` only reports what the file holds (the review step). Partners
    already here under the same slug stay untouched and the new team uses them."""
    data = await file.read()
    if not data or len(data) > _TEAM_FILE_MAX_BYTES:
        message = localefmt.chu("File rỗng hoặc quá lớn", "Empty or too large file")
        return JSONResponse({"ok": False, "error": message}, status_code=400)
    found = team_bundle.preview(data)
    if not found.get("ok"):
        message = localefmt.chu("Đây không phải file team của Naota", "This is not a Naota team file")
        return JSONResponse({"ok": False, "error": message}, status_code=400)
    if preview in ("1", "true"):
        return found
    ops = team_api.current()
    if ops is None:
        return _team_ops_unavailable()
    manifest = team_bundle.read_team_entry(data)

    def bring_in():
        root = ops.root(brain)
        outcome = share_bundle.import_bundle(data, file.filename, agents_dir=_agents_dir(brain),
                                             workflows_dir=_workflows_dir(brain), skills_root=_skills_dir(brain),
                                             overwrite=False)
        added = outcome.get("imported", [])
        skipped = outcome.get("skipped", [])
        if any(str(entry).startswith("skill:") for entry in added):
            with contextlib.suppress(Exception):
                system_sync.mirror_skills(_brain_root(brain))
        members, missing = team_bundle.resolve_members(manifest, added, skipped, ops.slugs(root))
        if not members:
            raise team_api.OpError(400, "Không cộng sự nào của team nhập được",
                                   "None of the team's partners could be added")
        wanted_lead = manifest.get("leader")
        lead = wanted_lead if wanted_lead in members else ""
        about = _team_import_description(manifest)[:2000]
        made = ops.create(brain, root, manifest["name"], members, lead, about, "")
        with contextlib.suppress(Exception):
            rebuild_naota_index(_brain_root(brain))
        return {"ok": True, "team": _TEAM_API.view(made["team"]), "imported": added, "kept": skipped,
                "missing": missing, "errors": outcome.get("errors", [])}

    try:
        return await asyncio.to_thread(bring_in)
    except team_api.OpError as ex:
        return _team_op_failed(ex)


_TEAM_CONTRIB_SQL = ("SELECT agent_key, share, role FROM pulse_contrib WHERE result_ref=? AND status='live' "
                     "ORDER BY share DESC, id LIMIT 8")


def _team_contrib_reader(result_ref):
    """Long team history (T4): the live credit shares of one `step:<id>` synthesis, from `pulse_contrib` (T3 pulse).
    Without a resonance store nothing is created just to read. One indexed query (`pulse_contrib_result`, created
    once per process), at most 8 rows."""
    pulse_db = _pulse_store()
    if pulse_db is None:
        return []
    with contextlib.closing(pulse_db._conn()) as conn:
        if not _TEAM_CONTRIB_INDEXED[0]:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pulse_contrib'").fetchone()
            if not exists:
                return []
            conn.execute("CREATE INDEX IF NOT EXISTS pulse_contrib_result ON pulse_contrib(result_ref, status)")
            conn.commit()
            _TEAM_CONTRIB_INDEXED[0] = True
        found = conn.execute(_TEAM_CONTRIB_SQL, (str(result_ref),)).fetchall()
    return list(map(dict, found))


_TEAM_CONTRIB_INDEXED = [False]
# T3 part J: add the "judge" part to part P's pulse view at import time (no-op without part P).
_register_judge_view_part()


# -- Reactions in private chats (T2; team-chat-t2-contract section 4) --
def _dm_reaction_author(sess: dict) -> tuple:
    """(agent_key, config_version) of whoever wrote the replies in `sess`. A session on channel `agent:<slug>`
    belongs to that assistant: the key comes from the session pin, or the assistant gets a durable key (Auto stays
    off) and the session is pinned to it, the way a team hands keys to its members. Naota's main chat, a missing
    assistant file or a session of an old key all give ("", 0)."""
    who = workflow_chat.persona_cua_phien(sess or {})
    if not who or who[0] != "agent":
        return "", 0
    slug = who[1]
    owner_brain = _brain_key(sess.get("brain"))
    sid = str(sess.get("id") or "")
    res = _resonance_store()
    pinned = res.session_pin(sid)
    if pinned:
        key = pinned["agent_key"]
        return key, int((res.agent_any(key) or {}).get("config_version") or 0)
    has_file = (_agents_dir(sess.get("brain")) / f"{slug}.md").is_file()
    if not has_file:
        current = res.agent(owner_brain, slug)
        return (current["agent_key"], int(current["config_version"])) if current else ("", 0)
    try:
        res.agent_register(resonance_store.Principal("owner", "owner", owner_brain), slug)
    except Exception as exc:   # noqa: BLE001
        print(f"[dm reaction register] {slug}: {type(exc).__name__}: {exc}", file=sys.stderr)
    started = float(sess.get("created_at") or 0)
    bound = res.session_agent(owner_brain, sid, slug, started, pin=True)
    return (bound["agent_key"], int(bound["config_version"])) if bound else ("", 0)


@app.post("/sessions/{session_id}/messages/{message_id}/reaction")
async def sessions_message_reaction(session_id: str, message_id: int, request: Request, brain: str = Query("")):
    """Set, change or clear the reaction on one private-chat reply (main chat page and Partners page). It only
    writes the store and projects the effect (feedback projector): no turn, no model, no job or goal change. The
    same `nonce` again returns the current state; a nonce used on another message, or a message that is not a
    reply, gets 409."""
    try:
        sent = await request.json()
    except Exception:   # noqa: BLE001
        sent = None
    if not isinstance(sent, dict):
        message = localefmt.chu("Thân yêu cầu không hợp lệ", "Invalid request body")
        return JSONResponse({"ok": False, "error": message}, status_code=400)
    mid = int(message_id)

    def save():
        # Every store read and write happens here, off the event loop (GOAL 10). The body, the message and a
        # replayed nonce are checked BEFORE the author lookup (review T2 P3), so a refused or repeated request
        # never hands out an assistant key, pins a session or creates the resonance store.
        chats = get_store()
        sess = chats.get_session(session_id)
        if not sess:
            raise sessions.DmReactionError(404, "Không có phiên này", "No such session")
        try:
            value = reaction_values.normalize(sent.get("value"), sent.get("reasons"), sent.get("axis"),
                                              sent.get("comment"), sent.get("nonce"))
        except reaction_values.ReactionInputError as bad:
            raise sessions.DmReactionError(400, bad.vi, bad.en)
        row = chats.message_row(session_id, mid)
        if row is None:
            raise sessions.DmReactionError(404, "không có tin này trong phiên", "no such message in this session")
        if row.get("role") != "assistant":
            raise sessions.DmReactionError(409, "chỉ câu trả lời mới nhận reaction", "only replies take reactions")
        used_by = chats.dm_nonce_owner(value["nonce"])
        if used_by is not None and used_by != (session_id, mid, "owner"):
            raise sessions.DmReactionError(409, "nonce đã dùng cho một tin khác",
                                           "this nonce was used for another message")
        if used_by is not None:
            return {"replayed": True}, chats.dm_reaction_of(session_id, mid)
        later = {}
        try:
            author, version = _dm_reaction_author(sess)
        except Exception as exc:   # noqa: BLE001 - a resonance store failure must not lose the reaction
            _report_failure("dm reaction author", exc)
            author, version = "", 0
            later = {"effect_state": "pending_author", "status": "received",
                     "status_reason": localefmt.chu("Đã lưu, sẽ chuyển cho trợ lý sau",
                                                    "Saved; it reaches the assistant shortly")}
        goal = (chats.report_receipt_by_message(session_id, mid) or {}).get("goal_id") or ""
        stored = chats.set_dm_reaction(session_id, mid, value=value["value"], reasons=value["reasons"],
                                       axis=value["axis"], comment=value["comment"], nonce=value["nonce"],
                                       seen_sha=sent.get("seen_sha") or None, agent_key=author,
                                       agent_config_version=version, goal_id=str(goal), **later)
        if not stored["replayed"]:
            if not later:
                _feedback_projector().project("dm", stored["log_id"])
            if naota_core.is_core_channel(sess.get("channel")):
                # A bell notice opened in Naota Core is a chat message, so an emoji on it there is feedback on that
                # notice (`notify_policy.react`); the marker in the message names the bell item.
                cite = _CITE_INBOX_RE.search(str(row.get("content") or ""))
                if cite:
                    stored = {**stored, "notice": cite.group(1), "notice_value": value["value"] or "",
                              "notice_axis": value["axis"] or ""}
        return stored, chats.dm_reaction_of(session_id, mid)

    try:
        stored, current = await asyncio.to_thread(save)
    except sessions.DmReactionError as ex:
        return JSONResponse({"ok": False, "error": localefmt.chu(ex.vi, ex.en)}, status_code=ex.code)
    shown = reaction_values.public(current)
    if stored.get("notice"):
        await _notice_feedback_from_chat(stored["notice"], stored.get("notice_value") or "",
                                         stored.get("notice_axis") or "")
    if stored["replayed"]:
        return {"ok": True, "reaction": shown}
    event = {"type": "chat_reaction", "session_id": session_id, "message_id": mid, "reaction": shown}
    with _failure_logged("chat_reaction"):
        await _CHAT_RUNTIME.publish(event)
    return {"ok": True, "reaction": shown}


_FEEDBACK_PULSE_BUSY = [False]
_CITE_INBOX_RE = re.compile(r"<!-- naota-cite:inbox:([0-9a-f]{6,32}) -->")
# On a notice, the chat's speak/silent axis reads as "should have rung" / "should have stayed quiet".
_NOTICE_AXIS = {"should_speak": "needed", "should_silent": "not_needed"}


async def _notice_feedback_from_chat(item_id: str, value: str, axis: str) -> None:
    """Pass an emoji (and speak/silent axis) the owner put on a notice inside Naota Core's chat to Naota Core's
    judge, exactly like the bell's buttons. Removing a reaction changes nothing. Never raises."""
    rung = _NOTICE_AXIS.get(axis, "")
    if not (value or rung):
        return
    try:
        notice = inbox.lay(item_id)
        moved = notify_policy.react(notice, value, rung) if notice else None
        if moved:
            lines = [notify_policy.describe(step) for step in moved]
            await _core_say(notice.get("brain") or "", "\n".join(lines))
    except Exception as exc:  # noqa: BLE001 - feedback must never cost the reaction
        print(f"[notify policy] chat feedback: {type(exc).__name__}: {exc}", file=sys.stderr)


def _dm_resolve_pending_authors(limit: int = 200) -> int:
    """Private-chat reactions saved while the resonance store was failing (`pending_author`): look the author up
    again and send the row back to the projection queue. Rows whose lookup still fails wait for the next tick.
    Returns how many rows got an author."""
    chats = get_store()
    fixed = 0
    streak = 0
    for log in chats.pending_author_dm_logs(limit):
        sess = chats.get_session(log["session_id"])
        if not sess:
            continue
        try:
            author, version = _dm_reaction_author(sess)
        except Exception as exc:   # noqa: BLE001
            # One row that always fails must not hold up the rest (review T2 round 2): skip it, and give up on
            # this tick only after three failures in a row, when the store itself is probably down.
            _report_failure("dm reaction author retry", exc)
            streak += 1
            if streak == 3:
                break
            continue
        streak = 0
        chats.set_dm_reaction_author(log["id"], author, version)
        fixed += 1
    return fixed


async def _feedback_pulse_tick():
    """Feedback projector tick (T2, design 3.5): project every reaction log row still `pending` (a write that failed,
    a process that died between the two stores), write the display state back and push a WS event per change. Runs
    at startup and on each scheduler tick; code only, no model."""
    if _FEEDBACK_PULSE_BUSY[0]:
        return
    _FEEDBACK_PULSE_BUSY[0] = True
    try:
        await asyncio.to_thread(_dm_resolve_pending_authors)
        pending = await asyncio.to_thread(_feedback_projector().project_pending)
        for update in pending or ():
            with contextlib.suppress(Exception):
                await _CHAT_RUNTIME.publish(update)
    except Exception as exc:   # noqa: BLE001
        _report_failure("feedback pulse", exc)
    finally:
        _FEEDBACK_PULSE_BUSY[0] = False


@app.on_event("startup")
async def _feedback_pulse_startup():
    asyncio.create_task(_feedback_pulse_tick())



# -- Jobs tab of an assistant: work gathered by agent_key from teams, private chats and Auto --
import agent_jobs  # noqa: E402
import job_marks  # noqa: E402
job_marks.configure(Path(cfgmod.STATE_DIR) / "job_marks.sqlite3")


async def _json_dict_or_empty(request):
    """The request body as a dict; {} when it is missing, not JSON, or not an object."""
    try:
        parsed = await request.json()
    except Exception:  # noqa: BLE001
        return {}
    return parsed if isinstance(parsed, dict) else {}


@app.post("/jobs/marks")
async def jobs_marks(request: Request):
    """Done (archive), delete from the archive, and back to the list, for finished jobs on the Jobs tabs (an
    assistant's and a team's). Body: {brain, ids, state: "archived" | "deleted" | ""}."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    picked = body.get("ids")
    picked = picked if isinstance(picked, list) else []
    wanted = str(body.get("state") or "")
    allowed = {"", *job_marks.STATES}
    if not picked or wanted not in allowed:
        message = localefmt.chu("Yêu cầu không hợp lệ", "Invalid request")
        return JSONResponse({"ok": False, "error": message}, status_code=400)
    owner = _brain_key(str(body.get("brain") or "brain"))
    count = await asyncio.to_thread(job_marks.set_state, owner, picked, wanted)
    return {"ok": True, "changed": count}


def _agent_key_still_on(root, slug, agent_key):
    """True when the durable key is still the active assistant on `slug` (a store problem reads as no)."""
    try:
        if not _resonance_db_present():
            return False
        row = _resonance_store().agent_by_key(root, agent_key)
    except Exception:  # noqa: BLE001
        return False
    return bool(row) and row.get("slug") == slug and row.get("status") == "active"


def _agent_persona(root, slug, agent_key=None):
    """Role prompt for a Kanban job handed out with the Assign button: the same prompt the assistant uses in a
    workflow (role, file body, skills, own memory). Engine, permissions and limits stay Kanban's.

    With `agent_key` (read from the job's key) the slug must still belong to that exact key. When the slug was
    reused for a new assistant (deleted and created again), the old assistant's job does not borrow the new role:
    the result is empty and the job runs as a plain Kanban job."""
    if not _agent_md_path(root, slug):
        return ""
    if agent_key is not None and not _agent_key_still_on(root, slug, agent_key):
        return ""
    role_of = _workflow_agent_helpers(root, None)[1]
    shown, prompt_text, _model, _provider = role_of(slug, "kanban", agent_key)
    lead = (f"# VAI CỦA VIỆC NÀY\nViệc này được giao cho trợ lý \"{shown}\". Làm đúng vai dưới đây, báo kết quả "
            "bằng giọng của trợ lý đó.\n\n")
    return lead + str(prompt_text)


tasks_feature.deps.agent_persona = _agent_persona


def _agent_job_spec(root, slug, agent_key=None, tag="kanban"):
    """{provider, model, reasoning} for a Kanban job given to an assistant, matching how the assistant works on its
    own: its own model at its level (default high); left on the "Default" model it keeps the background model, at
    its own level when it set one. None means the job runs as plain Kanban (no such assistant, the slug now
    belongs to someone else, or nothing to override).

    Reminders and loops created in an assistant's chat use this too, passing their own `tag` for the background
    model they would otherwise use."""
    if not _agent_persona(root, slug, agent_key):
        return None
    try:
        front = _read_md(_agent_md_path(root, slug))[0] or {}
    except Exception:  # noqa: BLE001
        return None
    chosen = str(front.get("model") or "").strip()
    if chosen:
        card = _agent_model_provider(chosen, str(front.get("model_provider") or "").strip())
        return {"provider": card, "model": chosen, "reasoning": _agent_reasoning(front)}
    effort = _agent_own_reasoning(front)
    if effort:
        aux = aux_engine.read_spec(tag=tag)
        return {"provider": aux.get("provider") or aux_engine.CLAUDE, "model": aux.get("model") or "",
                "reasoning": effort}
    return None


tasks_feature.deps.agent_job_spec = _agent_job_spec
tasks_feature.deps.aux_swap_spec = _aux_swap_spec


def _agent_roster(root):
    """The brain's assistants the Kanban specifier can route a job to (slug, name, role, durable key)."""
    known = _agent_jobs_keys(root)
    return [{"slug": row["slug"], "name": row.get("name") or row["slug"], "role": row.get("role") or "",
            "key": known.get(row["slug"], "")} for row in agents_index(root, kem_prompt=False)]


tasks_feature.deps.agent_roster = _agent_roster


def _agent_jobs_key(root, slug, register=False):
    """Durable key of the assistant currently on `slug`. With `register` one is issued when missing (Auto stays
    off)."""
    if register:
        issued = _TEAM_API.register_agent(root, slug)
        return issued["agent_key"]
    row = _resonance_store().agent(root, slug) if _resonance_db_present() else None
    return row["agent_key"] if row and row.get("status") == "active" else None


def _agent_jobs_keys(root):
    """{slug: agent_key or ""} for every assistant of the brain, from one read of the identity table (no new keys)."""
    by_slug = {}
    if _resonance_db_present():
        for row in _resonance_store().agents(root):
            if row.get("status") == "active":
                by_slug[row["slug"]] = row["agent_key"]
    return {row["slug"]: by_slug.get(row["slug"], "") for row in agents_index(root, kem_prompt=False)}


def _workflow_runs_store():
    """Workflow run history (workflow_runs.sqlite3), or None when it will not open: the Jobs tab then simply has no
    Workflow source instead of failing."""
    try:
        import workflow_runs
        return workflow_runs.get_store()
    except Exception as exc:  # noqa: BLE001
        print(f"[agents] workflow runs: {type(exc).__name__}: {exc}", file=sys.stderr)
    return None


def _workflow_steps_of(root):
    """A lookup slug -> number of steps of that workflow in this brain (the "2/4 steps" line of a run card), reading
    each file at most once."""
    seen = {}

    def steps(wf_slug):
        if wf_slug not in seen:
            found = None
            with contextlib.suppress(Exception):
                wf_file = _workflows_dir(root) / f"{wf_slug}.md"
                if wf_file.is_file():
                    found = len(_read_md(wf_file)[0].get("steps") or []) or None
            seen[wf_slug] = found
        return seen[wf_slug]

    return steps


def _agent_jobs_teams(key, root):
    """Active teams of this brain where the assistant is an active member: places that can receive an assigned
    job's result."""
    if not key or not _TEAM_API.exists():
        return []
    registry = _TEAM_API.teams()
    current = registry.active_team_ids(key)      # one read instead of one per team ever joined
    return [{"team_id": row["team_id"], "name": row.get("name") or ""} for row in registry.teams_of_agent(key)
            if row.get("brain_id") == root and row.get("status") == "active" and row["team_id"] in current]


def _agent_jobs_sources(root, key):
    if not key:
        return None, None, resonance_store.Principal("owner", "owner", root)
    goals = _resonance_store()
    registry = _TEAM_API.teams() if _TEAM_API.exists() else None
    return goals, registry, resonance_store.Principal("owner", "owner", root)


def _agent_jobs_context(root, brain, key):
    """Keyword arguments every agent_jobs reader takes: where the work lives and who is asking."""
    goals, registry, asker = _agent_jobs_sources(root, key)
    return dict(brain_keys=_brain_keys(brain), teams=registry, tasks=tasks_feature.store, sessions=get_store(),
                goals=goals, principal=asker)


# Unread counts and mute for private partner chats (server/agent_notify.py).
_AGENT_NOTIFY = agent_notify.AgentNotify(lambda: cfgmod.STATE_DIR)


@app.get("/agents/unread")
async def agents_unread(brain: str = "brain", skip: str = ""):
    """For each partner of this brain that has a chat: {n, chats, last_at, muted_until}, i.e. the unread replies on
    its row, how many of its chats show a red dot, its newest message time (the list sorts on it, so a partner
    just written to moves up) and its mute. `workflows`: {slug: {n, chats}} for the workflow list.

    Counts come from each chat's own read mark, the one behind the history column's dots (_partner_unread); the
    older per-partner mark (agent_notify.py) cleared everything as soon as any one chat was opened. `skip`: chats
    running or open on screen."""
    root = _brain_key(brain)

    def tally():
        chats = get_store()
        keys = _brain_keys(brain)
        channels = chats.moc_cap_nhat_theo_kenh(keys, "agent:")
        partners = [ch.split(":", 1)[1] for ch in channels]
        muted = _AGENT_NOTIFY.records(root, partners)
        recent = chats.agent_activity(keys, dict.fromkeys(partners, 0), count=False)
        dots = _partner_unread(brain, _unread_skip(skip))
        rows = {}
        for partner in partners:
            own = dots["agents"].get(partner) or {}
            rows[partner] = {"n": int(own.get("n") or 0), "chats": int(own.get("chats") or 0),
                             "last_at": recent.get(partner, {}).get("last_at", 0),
                             "muted_until": muted[partner]["muted_until"]}
        return {"ok": True, "agents": rows, "workflows": dots["workflows"]}

    return await asyncio.to_thread(tally)


def _partner_slug_valid(slug):
    return "|" not in slug if slug else False


async def _announce_agent_read(slug, brain):
    event = {"type": "agent_read", "slug": slug, "brain": _brain_key(brain)}
    try:
        await _CHAT_RUNTIME.publish(event)
    except Exception as exc:
        print(f"[agents] agent_read WebSocket: {type(exc).__name__}: {exc}", file=sys.stderr)


@app.post("/agents/opened")
async def agents_opened(brain: str = Form("brain"), slug: str = Form(...)):
    """Still called by dashboards when a partner's chat opens. It no longer drives the unread count (each chat's own
    read mark does, see agents_unread); other open tabs just read again."""
    partner = str(slug or "").strip()
    if not _partner_slug_valid(partner):
        return {"ok": False, "error": "slug"}
    marked = await asyncio.to_thread(_AGENT_NOTIFY.mark_read, _brain_key(brain), partner)
    await _announce_agent_read(partner, brain)
    return {"ok": True, "read_at": marked}


@app.post("/agents/mute")
async def agents_mute(brain: str = Form("brain"), slug: str = Form(...), choice: str = Form(...)):
    """Mute one partner's notifications for 1h, 4h, until 8am (the next 08:00 in the owner's time zone), forever,
    or turn the mute off."""
    partner = str(slug or "").strip()
    if not _partner_slug_valid(partner):
        return {"ok": False, "error": "slug"}
    try:
        quiet_until = agent_notify.mute_until(choice, localefmt.now())
    except ValueError as bad:
        return {"ok": False, "error": str(bad)}
    await asyncio.to_thread(_AGENT_NOTIFY.set_mute, _brain_key(brain), partner, quiet_until)
    await _announce_agent_read(partner, brain)
    return {"ok": True, "muted_until": quiet_until}


def _partner_muted(session_row) -> bool:
    """A report headed for a muted partner's chat is filed as read and not pushed."""
    try:
        info = session_row or {}
        where = str(info.get("channel") or "")
        if where.startswith("agent:"):
            partner = where.split(":", 1)[1]
            return _AGENT_NOTIFY.muted(_brain_key(info.get("brain") or "brain"), partner)
    except Exception:
        pass
    return False


def _agent_schedules(root: str) -> dict:
    """Reminders and loops of one brain for the assistants' Jobs tab (agent_jobs._schedule_jobs), as the Tasks page
    lists them, so both agree on which assistant runs what and whether it is running."""
    states = loop_feature.read_state(root)
    views = [loop_feature.loop_view(root, entry, states) for entry in loop_feature.list_loops(root)]
    return {"reminders": reminders_feature.live_views(root), "loops": views}


def _jobs_tab_no_assistant():
    return _agent_jobs_err(404, "Không tìm thấy trợ lý", "Assistant not found")


@app.get("/agents/jobs/counts")
async def agent_jobs_counts(brain: str = "brain"):
    """Badges and status dots on the assistant cards (Partners page): {slug: {running, needs_you, waiting, done,
    failed}}, done and failed over the last 24 hours, only for assistants with work. A light read: no history,
    the Kanban board read once for the whole brain. Independent of Auto: with Auto off a job may still be running."""
    root = _brain_key(brain)

    def tally():
        keys = _agent_jobs_keys(root)
        ctx = _agent_jobs_context(root, brain, any(keys.values()))
        badges = agent_jobs.active_counts(keys, root, marks=job_marks.marks(root), runs=_workflow_runs_store(),
                                          schedules=lambda: _agent_schedules(root), **ctx)
        return {"ok": True, "counts": badges}

    return await asyncio.to_thread(tally)


@app.get("/agents/{slug}/jobs/verify-targets")
async def agent_jobs_verify_targets(slug: str, brain: str = "brain"):
    """Recent work of the OTHER assistants of the brain, to pick what a Verify job given to `slug` should check.
    Read only."""
    root = _brain_key(brain)
    if not _agent_md_path(root, slug):
        return _jobs_tab_no_assistant()

    def pick():
        known = _agent_jobs_keys(root)
        labels = {}
        for row in agents_index(root, kem_prompt=False):
            labels[row["slug"]] = row.get("name") or row["slug"]
        ctx = _agent_jobs_context(root, brain, any(known.values()))
        return {"ok": True, "items": agent_jobs.verify_targets(known, slug, root, names=labels, **ctx)}

    return await asyncio.to_thread(pick)


@app.get("/agents/{slug}/jobs")
async def agent_jobs_list(slug: str, brain: str = "brain", source: str = "all", bucket: str = "",
                          cursor: str = "", limit: int = agent_jobs.PAGE):
    """One assistant's work, read straight from the source records (no copies): team jobs (sub-steps and help
    included), jobs from its private chat, Auto goals. Filter by source and bucket, page with `cursor`. Read only,
    creates nothing."""
    root = _brain_key(brain)
    # Naota Core has its own file and Auto now, so its Jobs tab lists work like any other assistant's.
    if not _agent_md_path(root, slug):
        return _jobs_tab_no_assistant()

    def read_page():
        own_key = _agent_jobs_key(root, slug)
        ctx = _agent_jobs_context(root, brain, own_key)
        result = agent_jobs.collect(own_key or "", slug, root, source=source, bucket=bucket, cursor=cursor,
                                    limit=limit, marks=job_marks.marks(root), runs=_workflow_runs_store(),
                                    steps_of=_workflow_steps_of(root), schedules=lambda: _agent_schedules(root),
                                    **ctx)
        result.update(board=tasks_feature.store.board_mode(root), max_workers=tasks_feature.max_workers,
                      teams=_agent_jobs_teams(own_key, root))
        return {**result, "ok": True, "agent_key": own_key}

    return await asyncio.to_thread(read_page)


def _agent_jobs_err(status, vi, en):
    message = localefmt.chu(vi, en)
    return JSONResponse({"ok": False, "error": message}, status_code=status)


def _assign_problem(body):
    """The first thing wrong with an Assign request, as the error response; None when it can go ahead."""
    def value(name, fallback=""):
        return str(body.get(name) or fallback).strip()

    is_check = body.get("kind") == "verify"
    if not value("text"):
        return _agent_jobs_err(400, "Chưa nhập việc cần làm", "Describe the job first")
    if not agent_jobs.clean_nonce(value("nonce")):
        # checked after cleaning: a nonce made only of odd characters would otherwise collapse into one shared
        # key for every assignment (review #8)
        return _agent_jobs_err(400, "Thiếu mã chống gửi trùng, tải lại trang rồi giao lại",
                               "Missing the duplicate-guard code; reload the page and assign again")
    if is_check and not value("criteria")[:2000]:
        return _agent_jobs_err(400, "Việc kiểm chứng cần tiêu chí xong", "A verification job needs done criteria")
    raw_link = value("link")
    if raw_link and is_check and not agent_jobs.clean_link(raw_link):
        return _agent_jobs_err(400, "Mục cần kiểm chứng không hợp lệ", "Invalid item to verify")
    where = value("target", "chat") or "chat"
    if where != "chat" and not where.startswith("team:"):
        return _agent_jobs_err(400, "Nơi nhận kết quả không hợp lệ", "Invalid result destination")
    return None


@app.post("/agents/{slug}/jobs")
async def agent_jobs_assign(slug: str, request: Request, brain: str = "brain"):
    """The Assign button.

    - `target` = "chat" (default): a Kanban job carrying the assistant's key, run in the assistant's role, reporting
      back to its private chat (opened if missing). The queue is honest: with "AI tự vận hành" off for the brain
      the job only waits, and the reply says so.
    - `target` = "team:<team_id>": a TEAM job for the assistant through the team's own machinery (a job message
      @-mentioning the assistant, `client_msg_id` derived from the nonce so a resend never doubles). The team must
      be active, in this brain, with the assistant as an active member.
    - `kind` = "verify": a verification job, criteria required; the optional `link` points at another assistant's
      item (`goal:<id>`, `team:<id>`, `kanban:<id>`). Kind and linked item are part of the durable idempotency key.
    `nonce` guards against double sends; the done criteria go into the job text."""
    root = _brain_key(brain)
    body = await _json_dict_or_empty(request)
    if (refused := _assign_problem(body)) is not None:
        return refused

    def field(name: str) -> str:
        return str(body.get(name) or "").strip()

    task_text = field("text")
    done_when = field("criteria")[:2000]
    nonce = field("nonce")
    kind = "verify" if body.get("kind") == "verify" else "task"
    destination = field("target") or "chat"
    asked_link = field("link")
    # Only a verification job points at another item; a plain job ignores any link sent along.
    link = agent_jobs.clean_link(asked_link) if kind == "verify" and asked_link else ""
    md_file = _agent_md_path(root, slug)
    if not md_file:
        return _agent_jobs_err(404, "Không tìm thấy trợ lý", "Assistant not found")

    def checked_item_for(key):
        """(item, None) or (None, error response) for the item a verification job checks."""
        goals, _registry, asker = _agent_jobs_sources(root, key)
        item = agent_jobs.resolve_link(link, root, tasks=tasks_feature.store, goals=goals, principal=asker)
        if item is None:
            return None, _agent_jobs_err(404, "Không tìm thấy mục cần kiểm chứng trong brain này",
                                         "The item to verify was not found in this brain")
        # An assistant never signs off on its own work.
        if item.get("owner_key") and item.get("owner_key") == key:
            return None, _agent_jobs_err(400, "Hãy chọn trợ lý khác để kiểm chứng việc của chính nó",
                                         "Pick a different assistant to verify its own work")
        return item, None

    def prepare():
        """(job facts, None) or (None, error response): the assistant's key and name and the job text."""
        key = _agent_jobs_key(root, slug, register=True)
        shown = str((_read_md(md_file)[0] or {}).get("name") or slug)
        item, problem = checked_item_for(key) if link else (None, None)
        if problem is not None:
            return None, problem
        return {"key": key, "name": shown, "content": agent_jobs.brief(task_text, done_when, kind, item)}, None

    if destination.startswith("team:"):
        team_id = destination.partition(":")[2]
        missing_team = ("Không có nhóm này", "Team not found")

        def team_refusal(key):
            """The error response when the team cannot take the job, else None."""
            if not _TEAM_API.exists():
                return _agent_jobs_err(404, *missing_team)
            registry = _TEAM_API.teams()
            row = registry.get(team_id)
            if not row or row.get("brain_id") != root:
                return _agent_jobs_err(404, *missing_team)
            if row.get("status") != "active":
                return _agent_jobs_err(409, "Nhóm đang không hoạt động", "The team is not active")
            if not registry.is_active_member(team_id, key):
                return _agent_jobs_err(409, "Trợ lý không còn trong nhóm này", "The assistant is not in this team")
            return None

        def give_to_team():
            facts, problem = prepare()
            if problem:
                return problem
            blocked = team_refusal(facts["key"])
            if blocked is not None:
                return blocked
            # Exactly the path of a job message in the team (with an @-mention): team job, team queue,
            # idempotent on client_msg_id. No new permission path.
            msg_id = "aj-" + agent_jobs.clean_nonce(nonce)
            try:
                posted = _TEAM_API.runner().submit(team_id, facts["content"], mentions=[facts["key"]],
                                                   as_job=True, client_msg_id=msg_id)
            except Exception as ex:  # noqa: BLE001 - TeamError carries a message the owner can read
                return JSONResponse({"ok": False, "error": str(ex)}, status_code=400)
            created = bool(posted.get("created"))
            task_id = posted.get("task_id")
            if created and task_id:
                _TEAM_API.kick()
            return {"ok": True, "task_id": task_id, "team_id": team_id, "kind": kind,
                    "created": created, "board": tasks_feature.store.board_mode(root)}

        return await _TEAM_API.io(give_to_team)

    def give_to_chat():
        facts, problem = prepare()
        if problem:
            return problem
        chats = get_store()
        # The report goes to a private chat of THIS key: a session pinned to an older assistant on the same slug
        # (deleted and created again) never gets the new one's reports. Unarchived sessions with messages come
        # first; with no valid session a new one is opened.
        sid = (agent_jobs.report_session(facts["key"], slug, _brain_keys(brain), chats, _resonance_store())
               or chats.create_session(brain=brain, channel=f"agent:{slug}", title=facts["name"][:120]))
        guard = agent_jobs.assign_key(facts["key"], slug, nonce, kind, link)
        task_id = tasks_feature.enqueue(brain, agent_jobs.assign_title(facts["name"], task_text), facts["content"],
                                        chat_id=f"web:{sid}", idempotency_key=guard, dedupe_title=False)
        return {"ok": True, "task_id": task_id, "session_id": sid, "kind": kind,
                "board": tasks_feature.store.board_mode(root)}

    return await asyncio.to_thread(give_to_chat)


# -- Layer-3 adaptive pulse (T3; design sections 5, 6, 10; team-chat-t3-contract) --
import agent_pulse_host  # noqa: E402
import pulse_glue  # noqa: E402

# The pulse's host side lives in pulse_glue.py. It reads this module's names through the namespace
# handed over here, so a test that replaces main.<name> still reaches it.
pulse_glue.wire(globals())
# The old names, for the code kept below and for tests and modules that read main.<name>.
from pulse_glue import (  # noqa: E402,F401
    HOST_SLOT as _PULSE_HOST,
    TICK_BUSY as _PULSE_TICK_BUSY,
    WEEKDAY_NAMES as _PULSE_WEEKDAYS,
    agents as _pulse_agents,
    brain_of as _pulse_brain_of,
    busy as _pulse_busy,
    busy_snapshot as _pulse_busy_snapshot,
    can_enqueue as _pulse_can_enqueue,
    contexts as _pulse_contexts,
    dm_session as _pulse_dm_session,
    engine_for as _pulse_engine_for,
    enqueue as _pulse_enqueue,
    interacted as _pulse_interacted,
    live_team as _pulse_team_live,
    notify as _pulse_notify,
    on_loop as _pulse_on_loop,
    opportunities as _pulse_opportunities,
    persona as _pulse_persona,
    post as _pulse_post,
    propose as _pulse_propose,
    proposal_action as _pulse_proposal_action,
    pulse_host as _pulse_host,
    registration as _pulse_registration,
    release_busy as _pulse_release_busy,
    scan_context as _pulse_scan_context,
    seen_resolve as _pulse_seen_resolve,
    send as _pulse_send,
    store as _pulse_store,
    team_of as _pulse_team,
    tick as _pulse_tick,
    tool_scan as _pulse_tool_scan,
    try_busy as _pulse_try_busy,
    wake_dm as _pulse_wake_dm,
    wake_dm_now as _pulse_wake_dm_sync,
)

# Pulse routes are registered AFTER the last route so the existing route table keeps its order.
agent_pulse_host.register(app, agent_pulse_host.PulseRouteDeps(
    brain_key=lambda b: _brain_key(b),
    agent_exists=lambda root, slug: _agent_md_path(root, slug) is not None,
    agent_key=lambda root, slug: _agent_jobs_key(root, slug),
    store=_pulse_store,
    seen_resolve=_pulse_seen_resolve,
    proposal_action=lambda prop, decision: _pulse_proposal_action(prop, decision),
    contexts=lambda key: _pulse_contexts(key),
))
# The judge part of an assistant card: its decision history and the correction buttons (T3 part J).
pulse_glue.register_judge_routes(app, agent_judge_store.LABELS)

# Learning inside the team (T3 part L; design 4.4, 6.4, 8, 9; team-chat-t3-learn): the hooks the
# wires below call live in learned_tab.py, which reads this module's names the same way.
import learned_tab  # noqa: E402

learned_tab.wire(globals())
from learned_tab import (  # noqa: E402,F401
    agent_file_present as _agent_file_present,
    assistant_memory_file as _assistant_memory_file,
    bound_turn_team_chat as _bound_turn_team_chat,
    bound_turn_value as _bound_turn_value,
    engine_for as _learn_engine_for,
    inbox_agent_file as _inbox_agent_file,
    inbox_agent_mode as _inbox_agent_mode,
    inbox_answer as _inbox_agent_answer,
    inbox_staged_file as _inbox_staged_file,
    inbox_turn_session as _inbox_turn_session,
    judge_payload as _learn_judge_payload,
    judge_team_payload as _judge_team_payload,
    legacy as _learn_legacy,
    memory_chat_agents as _memory_chat_agents,
    register_sender as _learn_register_sender,
    send as _learn_send,
    tick as _learn_tick,
)

agent_budget.wire(_pulse_store)
agent_review.wire(agent_review.ReviewHost(agent_review.ReviewDeps(
    store=_pulse_store,
    reactions=_feedback_projector(),
    engine_for=lambda k, c, p: _learn_engine_for(k, c, p),
    persona=_pulse_persona,
    try_busy=_pulse_try_busy,
    release_busy=_pulse_release_busy,
    send=_learn_send,
    publish=lambda ev: _CHAT_RUNTIME.publish(ev),
    judge_payload=_learn_judge_payload,
    contexts=_pulse_contexts,
    legacy=_learn_legacy,
)))
agent_review.register_with_pulse()
memory_chat.wire(memory_chat.Deps(
    memory_dir=lambda root: _brain_memory_dir(root),
    agents=_memory_chat_agents,
    agent_key=lambda root, slug, reg: _agent_jobs_key(_brain_key(root), slug, register=reg),
    lesson_store=lambda: _pulse_store() or _resonance_store(),
    agent_memory_file=_assistant_memory_file,
))
project_context.wire(project_context.Deps(
    store=lambda: get_store(),
    brain_root=_project_brain_root,
    attach_target=_project_attach_target,
    turn_session=lambda: str(_bound_turn_value("session_id") or ""),
    note_change=lambda root: memory_control.note_change(_brain_memory_dir(root)),
    agent_find=_project_agent_find,
    agent_docs=_project_agent_docs,
    agent_edit=_project_agent_edit,
    # the assistant of a private chat on the Partners page, set by the host for a dashboard turn
    turn_agent=lambda: str(_bound_turn_value("assistant") or ""),
    team_find=_project_team_find,
    team_attach=_project_team_attach,
    turn_team=_bound_turn_team_chat,
))

# Learning routes are registered AFTER the last route so the existing route table keeps its order.
agent_review.register_routes(app, agent_review.LearnRouteDeps(
    brain_key=lambda b: _brain_key(b),
    agent_exists=_agent_file_present,
    agent_key=lambda root, slug: _agent_jobs_key(root, slug),
    store=_pulse_store,
))
# The Learned tab of an assistant (Partners page): what it learned, from the same store its prompt reads.
agent_learned.register_routes(app, agent_learned.Deps(
    brain_key=lambda b: _brain_key(b),
    agent_exists=_agent_file_present,
    agent_key=lambda root, slug, reg: _agent_jobs_key(root, slug, register=reg),
    store=lambda create: _pulse_store() or (_resonance_store() if create else None),
    legacy_file=_assistant_memory_file,
    refuse=lambda text: project_context.blocked_reason(text),
    memory_status=lambda root, slug: _agent_recall_status(root, slug),
))

# "Bàn với Agent" in the inbox (inbox_agent_chat.py): the owner discusses one customer with a bot's agent. A turn is
# an owner turn with that agent (`_tg_answer`, channel "inbox"), kept as one conversation per customer chat.
import inbox_agent_chat   # noqa: E402

inbox_agent_chat.register_routes(app, inbox_agent_chat.Deps(
    answer=_inbox_agent_answer,
    brain_root=lambda b: _brain_key(b),
    agent_file=_inbox_agent_file,
    agent_key=lambda root, slug, reg: _agent_jobs_key(root, slug, register=reg) or "",
    lesson_store=lambda create: _pulse_store() or (_resonance_store() if create else None),
    sessions=get_store,
    turn_session=_inbox_turn_session,
    refuse=lambda text: project_context.blocked_reason(text),
    # A reply card's Send: the inbox's own Send path, marked as the agent's words (`via`), and the bot
    # stays on duty: the owner approved one message, they did not take the chat over.
    send=lambda conv_id, text: conversations_routes.owner_reply(
        conv_id, text, via=inbox_agent_chat.SENT_VIA, take_over=False),
    staged_file=_inbox_staged_file,
    # Stop kills the turn's engine processes by the tag Telegram's /stop uses (`telegram:<chat_id>`).
    cancel=lambda chat_key: cancel_all(f"telegram:{chat_key}"),
    # The panel's model and effort chips: the agent's default and the cards it may choose.
    agent_mode=_inbox_agent_mode,
    provider_ok=lambda pid: pid in AGENT_PROVIDERS and _provider_def(pid) is not None,
))
chatbot_runtime.wire_customer_rules(inbox_agent_chat.customer_rules_for_bot)

# The routes appended at the end of the table (the Office page and the status routes before it) live in
# routes/office_page.py, one register call per group at the spot of its old block.
import routes.office_page as office_page_routes  # noqa: E402

office_page_routes.wire(globals())
from routes.office_page import (  # noqa: E402,F401
    _claude_plan_name_now,
    _office_alert,
    _office_build,
)

# Fast mode states and the UI error black box, registered AFTER the last route so the table keeps its order.
office_page_routes.register_fast_state_and_errors(app)


if __name__ == "__main__":
    import uvicorn
    # Default bind is 127.0.0.1 so only this machine can reach the server: anyone else on the LAN would otherwise
    # drive Claude with full rights over this machine and its vault. NAOTA_HOST overrides it.
    uvicorn.run("main:app", host=os.getenv("NAOTA_HOST", "127.0.0.1"), port=int(os.getenv("NAOTA_PORT", "7777")),
                reload=False, ws_per_message_deflate=ws_compat.wanted())


# Sharing a conversation and its QR code, the dashboard warm-up at startup, the event-loop watchdog
# ("Mất kết nối tới máy chủ" showing up more and more), /health/loop and /diag/ws-drops.
office_page_routes.register_share_and_health(app)

# Remote access over the built-in Cloudflare Tunnel (routes/remote_access.py, remote_tunnel.py), registered at the end
# of the file so the route table only grows at its end.
import routes.remote_access as remote_access_routes  # noqa: E402

remote_access_routes.register(app, remote_access_routes.RemoteAccessDeps(browser_session_error=_doi_phien_that))

# The ElevenLabs voices of the Voice settings; one more row at the end of the route table.
office_page_routes.register_voice_list(app)


# Improvement M0 only handles metadata: importing it or reading status never starts a trial. The hooks
# every improvement route group shares, and learning from chat, live in improvement_wiring.py.
import improvement_api  # noqa: E402
import improvement_wiring  # noqa: E402
from improvement_blobs import RevisionBlobs  # noqa: E402,F401
from improvement_store import ImprovementStore, read_existing as _read_improvement_existing  # noqa: E402,F401

improvement_wiring.wire(globals())
from improvement_wiring import (  # noqa: E402,F401
    AUTO_LEARNING_BUSY as _AUTO_LEARNING_BUSY,
    activation_agent as _improvement_activation_agent,
    activations as _improvement_activations,
    after_report as _improvement_after_report,
    auto_learner as _auto_learner,
    bundles as _improvement_bundles,
    canaries as _improvement_canaries,
    drain_close as _improvement_drain_close,
    export as _improvement_export,
    governance as _improvement_governance,
    imports as _improvement_imports,
    learning_tick as _auto_learning_tick,
    loop_runs as _improvement_loop_runs,
    note_tool as _auto_learning_note_tool,
    read_store as _improvement_read_store,
    recipe_transfers as _improvement_recipe_transfers,
    revision_blobs as _improvement_revision_blobs,
    routing as _improvement_routing,
    strict_brain as _improvement_strict_brain,
    suspend_skill as _improvement_suspend_skill,
    team_member as _improvement_team_member,
    team_trials as _improvement_team_trials,
    text_call as _improvement_text_call,
    write_store as _improvement_write_store,
)


def _improvement_run_tag(prefix):
    """A fresh engine tag for one improvement or learning call (claude_cli.cancel_all stops it by tag)."""
    return prefix + secrets.token_hex(4)


improvement_api.register(app, improvement_api.ImprovementApiDeps(
    read_store=_improvement_read_store,
    write_store=_improvement_write_store,
    resolve_brain=_improvement_strict_brain,
    agent_key=lambda root, slug: _agent_jobs_key(root, slug, register=True),
))

# M2E manual activation: the owner applies an authorized candidate to one assistant chat. Reads resolve the pointer
# for in-process engines only; nothing here writes a canonical skill file.
import improvement_activation  # noqa: E402
import improvement_activation_api  # noqa: E402

improvement_activation.configure(Path(cfgmod.STATE_DIR) / "resonance.sqlite3", _improvement_revision_blobs())
improvement_activation_api.register(app, improvement_activation_api.ActivationApiDeps(
    activations=_improvement_activations,
    read_store=_improvement_read_store,
    owner_session=_doi_phien_that,
    canaries=_improvement_canaries,
    routing=_improvement_routing,
    agents=_improvement_agents,
    bundles=_improvement_bundles,
    team_trials=_improvement_team_trials,
    recipe_transfers=_improvement_recipe_transfers,
    governance=_improvement_governance,
    imports=_improvement_imports,
    loop_runs=_improvement_loop_runs,
    auto_learning=_auto_learner,
    export=_improvement_export,
    review_proposals=_agent_review_proposals,
    resolve_brain=_improvement_strict_brain,
))


# Owner trials are explicit and lazy: importing the routes neither starts nor recovers any work. The services
# are module globals rebound under _LAZY_LOCK, so they and the functions that set them stay in this file.
import improvement_trial_api  # noqa: E402
import improvement_trial_service  # noqa: E402

_IMPROVEMENT_TRIAL_SERVICE = None
_IMPROVEMENT_EXPERIMENT_SERVICE = None
_IMPROVEMENT_TRIAL_SHUTTING_DOWN = False


def _improvement_trial_host(source_selections=None):
    with _LAZY_LOCK:
        if _IMPROVEMENT_TRIAL_SHUTTING_DOWN:
            raise RuntimeError("trial_service_closed")
        # the dashboard host reads its stores and sessions off this very module
        return improvement_trial_service.dashboard_host(
            __import__(__name__), _improvement_write_store(), source_selections=source_selections)


def _improvement_trial_service():
    global _IMPROVEMENT_TRIAL_SERVICE
    with _LAZY_LOCK:
        if _IMPROVEMENT_TRIAL_SHUTTING_DOWN:
            raise RuntimeError("trial_service_closed")
        if _IMPROVEMENT_TRIAL_SERVICE is None:
            _IMPROVEMENT_TRIAL_SERVICE = improvement_trial_service.OwnerTrialService(_improvement_trial_host())
        return _IMPROVEMENT_TRIAL_SERVICE


def _improvement_trial_active_service():
    """The owner trial service if one was built, without building it."""
    with _LAZY_LOCK:
        return _IMPROVEMENT_TRIAL_SERVICE


def _improvement_experiment_service():
    global _IMPROVEMENT_EXPERIMENT_SERVICE
    with _LAZY_LOCK:
        if _IMPROVEMENT_TRIAL_SHUTTING_DOWN:
            raise RuntimeError("experiment_service_closed")
        if _IMPROVEMENT_EXPERIMENT_SERVICE is None:
            from improvement_comparison_plans import ExperimentPlans
            from improvement_experiment_service import ExperimentService
            from improvement_skill_candidates import SkillCandidates
            trials = _improvement_trial_service()
            candidates = SkillCandidates(trials.assets, pack_state_dir=Path(cfgmod.STATE_DIR) / "packs-state")
            _IMPROVEMENT_EXPERIMENT_SERVICE = ExperimentService(ExperimentPlans(trials.host, candidates), trials)
        return _IMPROVEMENT_EXPERIMENT_SERVICE


async def _shutdown_improvement_trials():
    def close_the_door():
        global _IMPROVEMENT_TRIAL_SHUTTING_DOWN
        # A worker may still hold the lock while it builds dependencies; that wait happens on a worker
        # thread, never on the server loop.
        with _LAZY_LOCK:
            _IMPROVEMENT_TRIAL_SHUTTING_DOWN = True
            return _IMPROVEMENT_EXPERIMENT_SERVICE, _IMPROVEMENT_TRIAL_SERVICE

    async def close_services():
        experiments, trials = await asyncio.to_thread(close_the_door)
        try:
            if experiments is not None:
                await experiments.close()
        finally:
            if trials is not None:
                await trials.close()

    await _improvement_drain_close(close_services)


# The four owner-guarded store hooks every improvement trial, candidate and experiment route shares.
_IMPROVEMENT_ROUTE_BASE = {
    "read_store": _improvement_read_store,
    "write_store": _improvement_write_store,
    "resolve_brain": _improvement_strict_brain,
    "owner_session": _doi_phien_that,
}

improvement_trial_api.register(app, improvement_trial_api.TrialApiDeps(
    **_IMPROVEMENT_ROUTE_BASE,
    capture_host=_improvement_trial_host,
    service=_improvement_trial_service,
    active_service=_improvement_trial_active_service,
))


# Writing candidates is lazy, with no engine dependency and nothing to recover at startup.
import improvement_candidate_api  # noqa: E402

_IMPROVEMENT_CANDIDATE_OPERATIONS = None
_IMPROVEMENT_CANDIDATE_SHUTTING_DOWN = False


def _improvement_candidate_operations():
    global _IMPROVEMENT_CANDIDATE_OPERATIONS
    with _LAZY_LOCK:
        if _IMPROVEMENT_CANDIDATE_SHUTTING_DOWN:
            raise RuntimeError("candidate_operations_closed")
        if _IMPROVEMENT_CANDIDATE_OPERATIONS is None:
            _IMPROVEMENT_CANDIDATE_OPERATIONS = improvement_candidate_api.CandidateOperations()
        return _IMPROVEMENT_CANDIDATE_OPERATIONS


async def _shutdown_improvement_candidates():
    def close_the_door():
        global _IMPROVEMENT_CANDIDATE_SHUTTING_DOWN
        with _LAZY_LOCK:
            _IMPROVEMENT_CANDIDATE_SHUTTING_DOWN = True
            return _IMPROVEMENT_CANDIDATE_OPERATIONS

    async def close_operations():
        operations = await asyncio.to_thread(close_the_door)
        if operations is not None:
            await operations.close()

    await _improvement_drain_close(close_operations)


improvement_candidate_api.register(app, improvement_candidate_api.CandidateApiDeps(
    **_IMPROVEMENT_ROUTE_BASE,
    operations=_improvement_candidate_operations,
    pack_state_dir=lambda: Path(cfgmod.STATE_DIR) / "packs-state",
))


# Appended to the established route order. Reading history captures no sources and builds no services; explicit
# writes go through the single real trial dispatcher.
import improvement_experiment_api  # noqa: E402

improvement_experiment_api.register(app, improvement_experiment_api.ExperimentApiDeps(
    **_IMPROVEMENT_ROUTE_BASE,
    service=_improvement_experiment_service,
    after_report=_improvement_after_report,
))


# "Install from .zip" on the Plugins page. Same auth rule as the pack routes since it brings foreign code onto the
# machine (server/routes/plugin_zip.py). Registered LAST so route_table.json only grows at its end.
import routes.plugin_zip as plugin_zip_routes   # noqa: E402


def _after_plugin_install(brain: str) -> None:
    """Same refresh as /plugins/toggle: the hub's route cache first, then the operations index."""
    mcp_hub.invalidate_cache()
    try:
        rebuild_naota_index(brain)
    except Exception as exc:      # noqa: BLE001
        print(f"[plugin-zip] index rebuild: {type(exc).__name__}: {exc}", file=sys.stderr)


def _request_has_owner_session(request):
    """Whether the request carries a valid owner session cookie."""
    return cfgmod.valid_session(request.cookies.get("naota_session", ""))


plugin_zip_routes.register(app, plugin_zip_routes.PluginZipDeps(
    co_phien=_request_has_owner_session,
    brain_root=lambda b: _brain_root(b),
    after_install=_after_plugin_install,
))


# Invitation to star Naota on GitHub (server/star_nudge.py), registered LAST so route_table.json only grows at its end.
import routes.star_nudge as star_nudge_routes   # noqa: E402

star_nudge_routes.register(app, star_nudge_routes.StarNudgeDeps(
    read_settings=cfgmod.read_settings,
    update_settings=cfgmod.update_settings,
    read_sql=lambda sql, params=(): get_store()._read(sql, params),
    state_dir=Path(cfgmod.STATE_DIR),
    version=_app_version,
))


# Usage page, hourly view: the last 24 hours, the 5-hour window over time and the busy hours of the last 7 days.
# Registered LAST so route_table.json only grows at its end.
@app.get("/usage/theo-gio")
async def usage_theo_gio():
    """The three hourly views of the Usage page (usage_index.theo_gio) plus the yardstick for the 5-hour window: the
    cap the owner entered, otherwise the highest level reached in 60 days (as in /usage/tong-quan)."""
    view = await asyncio.to_thread(usage_index.theo_gio, 5.0)
    model_cfg = cfgmod.read_settings().get("model", {}) or {}
    ceiling = int(model_cfg.get("tran_5h") or 0)
    if ceiling:
        view["moc"] = {"tokens": ceiling, "loai": "tran", "luc": ""}
    else:
        try:
            highest = await asyncio.to_thread(usage_index.dinh_cua_so, 5.0)
        except Exception:  # noqa: BLE001
            highest = {}
        view["moc"] = {"tokens": int(highest.get("tokens") or 0), "loai": "dinh", "luc": highest.get("hour") or ""}
    return view


@app.get("/plan-limits")
async def plan_limits_get(goi: int = 0):
    """The composer ring: 5-hour and weekly meters of every brain that runs on a plan (Claude Code on its signed-in
    session, ChatGPT through Codex), as the CLIs last reported them. Grok Build and Antigravity report no meter, so
    theirs only turns red after a refused turn. With `goi=1` (the popover opening) each plan is also named: Claude
    by Anthropic's current name for it (the profile copy Claude Code keeps in `.claude.json`, else
    `claude auth status`), ChatGPT from the sign-in Naota holds, Grok from its own auth file; Antigravity keeps no
    plan name."""
    import plan_limits
    await asyncio.to_thread(plan_limits.quet_codex)
    meters = await asyncio.to_thread(plan_limits.doc)
    grok_auth = await asyncio.to_thread(grok_cli.auth_status)
    # a brain on an API key pays per token: no plan, hence no ring
    plans = {"anthropic-cli": claude_auth.on_plan(), "openai-oauth": True,
             "grok-cli": grok_auth.get("method") != "xai-api-key", "antigravity-cli": True}
    labels = {}
    if goi:
        oauth = (cfgmod.read_settings().get("model", {}) or {}).get("openai_oauth") or {}
        codex_plan = (meters.get("codex") or {}).get("goi") or oauth.get("plan") or ""
        labels["claude"] = await asyncio.to_thread(_claude_plan_name_now)
        labels["codex"] = plan_limits.ten_goi(codex_plan, "codex")
        labels["grok"] = plan_limits.ten_goi(grok_auth.get("plan") or "", "grok")
        labels["agy"] = ""
    body = {card: meters.get(card) for card in ("claude", "codex", "grok", "agy")}
    body["plan"] = plans
    body["ten_goi"] = labels
    body["nguong"] = {"canh_bao": plan_limits.CANH_BAO, "sat": plan_limits.SAT}
    return body


# The Office page: each department's digital staff, what runs, what broke, what waits for the owner, and what
# runs right now (routes/office_page.py).
office_page_routes.register_office(app)

# The Browser page: a real Chromium on this machine streamed live to the dashboard, for signing in to sites and
# saving the session into the Cookies vault (routes/browser.py, browser_panel.py, cdp_client.py,
# browser_downloads.py). Kept right before /batch, which stays the last route.
import routes.browser as browser_routes  # noqa: E402

browser_routes.register(app, browser_routes.BrowserDeps(
    has_session=_request_has_owner_session,
    brain_root=_brain_root,
    kept_files=_kept_files,
    state_dir=lambda: cfgmod.STATE_DIR,
    naota_port=lambda: int(os.getenv("NAOTA_PORT", "7777") or 7777),
))


# Customer data rights and advertising limits under Vietnamese law (routes/compliance.py).
import routes.compliance as compliance_routes  # noqa: E402

compliance_routes.register(app)


# Batched reads (performance stage 2): many dashboard GETs in one round trip, each streamed back as it finishes
# (read_batch.py). Registered at the end so the route table only grows at its end.
@app.post("/batch")
async def batch_reads(request: Request):
    import read_batch
    return await read_batch.handle(app, request)
