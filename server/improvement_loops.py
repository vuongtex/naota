"""How background work reaches the owner: the bell, the asking chat and the outside channels.

Loops (self_improve.py), Kanban jobs (tasks.py), reminders, webhooks, page watches and incidents
all finish long after the chat turn that started them, so none of them can simply answer. They
hand their text to `notify_owner`, which

1. strips the run's NAOTA_NOTIFY block and asks Naota Core whether the notice rings
   (`core_verdict`, built on notify_policy and push_policy),
2. works out WHERE it goes (`report_route`: the web chat that asked, an outside channel, the
   source brain's Naota Core chat, the owner's own Telegram),
3. always files an inbox entry first (`file_inbox_entry`), because channels are doorbells that
   can miss while the inbox is the lasting record,
4. then delivers through exactly the channel that asked (`deliver_to_channel`).

The tool lists a loop may use (`SAFE_FILE_TOOLS`, `READONLY_TOOLS`) and the MCP patterns added
to them (`loop_mcp_patterns`) live here too, next to the security notices the login code sends.

main.py keeps the objects these helpers lean on (the session store, the chat runtime, the bots)
and lends them through `NoticeDeps`. Each field is a callable resolved in main at call time, so
a test that swaps `main._gui_qua_kenh` or `main.get_store` still reaches the code below. For the
same reason the helpers here call one another through the deps whenever main exports the callee
under its old name: replacing `main._notify_owner` must reroute every caller, as it did when all
of this lived in main.py.
"""

import asyncio
import sys
import time
from typing import Any, Callable, NamedTuple

import channel_context
import config as cfgmod
import inbox
import localefmt
import mcp_hub
import mcp_store
import naota_core
import notice_text
import notify_policy
import owner_channels
import private_keys
import push_policy
import push_presence
import resonance
import telegram_reply_buttons
import turn_done_notice
import webpush
from telegram_bot import parse_chat_ids as tg_parse_ids

# File tools a loop may use. Nothing here can reach an MCP that places an order or spends money.
SAFE_FILE_TOOLS = ['Read', 'Write', 'Edit', 'Glob', 'Grep', 'LS']
READONLY_TOOLS = ['Read', 'Glob', 'Grep', 'LS']

# owner_chat of work handed over from the dashboard: "web:<chat session id>".
WEB_CHAT_PREFIX = 'web:'
ZALO_PREFIX = 'zalo:'

# A partner's result posted back to the chat that sent the work is shortened to this many
# characters; the whole text stays in the partner's own conversation, linked above it.
ORIGIN_REPORT_CAP = 2000

# Telegram refuses a message over 4096 characters (HTTP 400, nothing arrives); keep a margin.
TELEGRAM_TEXT_CAP = 3900
# The Zalo bot API refuses a message over 2000 characters.
ZALO_TEXT_CAP = 1900

# Sources the owner scheduled on purpose: their reports always reach the chosen chat or channel.
OWNER_SCHEDULED_SOURCES = frozenset({'reminder', 'mytask', 'habit'})

# Browser pushes in flight. asyncio only keeps a weak reference to a task, so without this set a
# push could be collected halfway through.
PENDING_PUSHES = set()


class NoticeDeps(NamedTuple):
    """Callables main.py lends this module, each looked up in main when called."""

    session_store: Callable[[], Any]
    chat_runtime: Callable[[], Any]
    partner_muted: Callable[[dict], bool]
    hub_enabled: Callable[[], bool]
    push_chat_answer: Callable[[str, str], Any]
    live_sessions: Callable[[], Any]
    brain_key: Callable[[Any], str]
    same_brain: Callable[[str, str], bool]
    agents_index: Callable[..., list]
    workflows_index: Callable[[Any], list]
    push_to_chat: Callable[..., Any]
    # main's _send_to_web_chat: one result into the web chat, with its job card when it has one
    web_chat_post: Callable[..., Any]
    # helpers of this module that main exports under their old names
    notify_owner: Callable[..., Any]
    file_inbox: Callable[..., Any]
    deliver: Callable[..., Any]
    zalo_send: Callable[..., Any]


_deps: NoticeDeps = None


def configure(deps: NoticeDeps) -> None:
    """Called once by main.py, before any loop, job or reminder can run."""
    global _deps
    _deps = deps


def get_store():
    """The live session store, as main.get_store() returns it (tests swap that name)."""
    return _deps.session_store()


def _partner_muted(session) -> bool:
    return _deps.partner_muted(session)


# ---- security notices ------------------------------------------------------------------------

# event code -> (Vietnamese, English) headline of the owner's notice, from the login code (account
# created, password changed, 2FA switched...) and from the GitHub connection. Naota sends the one
# matching the user's language.
SECURITY_EVENT_TEXT = {
    "login_new_network": ('Đăng nhập Naota từ một mạng mới', 'Naota sign-in from a new network'),
    "login_recovery_code": (
        'Có người đăng nhập Naota bằng MÃ KHÔI PHỤC 2FA',
        'Someone signed in to Naota with a 2FA RECOVERY CODE',
    ),
    "setup": ('Tài khoản quản trị Naota vừa được tạo', 'The Naota admin account was just created'),
    "username_changed": ('Tên đăng nhập Naota vừa bị đổi', 'The Naota username was just changed'),
    "password_changed": ('Mật khẩu Naota vừa bị đổi', 'The Naota password was just changed'),
    "2fa_enabled": ('Xác thực 2 lớp vừa được BẬT', 'Two-factor authentication was just turned ON'),
    "2fa_disabled": ('Xác thực 2 lớp vừa bị TẮT', 'Two-factor authentication was just turned OFF'),
    "2fa_recovery_regenerated": (
        'Bộ mã khôi phục 2FA vừa được tạo lại',
        'The 2FA recovery codes were just regenerated',
    ),
    "token_created": ('Một token API mới vừa được tạo', 'A new API token was just created'),
    "login_disabled": (
        'Yêu cầu đăng nhập vừa bị tắt',
        'The login requirement was just turned off',
    ),
    "env_account_created": (
        'Tài khoản admin được tạo từ biến môi trường',
        'Admin account created from the environment',
    ),
    "env_account_reset": (
        'Tài khoản admin được đặt lại từ biến môi trường (Redeploy)',
        'Admin account reset from the environment (redeploy)',
    ),
    "env_2fa_reset": ('2FA được gỡ bằng NAOTA_RESET_2FA', '2FA removed with NAOTA_RESET_2FA'),
    "auth_changed_outside": (
        'CẢNH BÁO: file cài đặt bị sửa tài khoản từ BÊN NGOÀI Naota. Mọi phiên đã bị đăng xuất.',
        'WARNING: the account in the settings file was changed OUTSIDE Naota. '
        'Every session was signed out.',
    ),
    "setup_blocked": (
        'CẢNH BÁO: có người thử tạo tài khoản mới khi mật khẩu của chủ đang bị mất. '
        'Naota đã chặn.',
        "WARNING: someone tried to create a new account while the owner's password was "
        'missing. Naota refused.',
    ),
    "account_clear_blocked": (
        'CẢNH BÁO: một lần lưu cài đặt định xoá mật khẩu của chủ. Naota đã giữ lại mật khẩu.',
        "WARNING: a settings save tried to erase the owner's password. Naota kept the password.",
    ),
    "github_connected": ('GitHub vừa được kết nối vào Naota', 'GitHub was just connected to Naota'),
    "github_changed": (
        'Tài khoản GitHub của Naota vừa bị đổi sang tài khoản khác',
        'The GitHub account of Naota was just switched to another account',
    ),
    "github_disconnected": (
        'GitHub vừa bị ngắt khỏi Naota',
        'GitHub was just disconnected from Naota',
    ),
}

# (marker, label) pairs tried in order. Browser markers compare against the lowercased agent.
_BROWSER_MARKS = (
    ('edg/', 'Edge'), ('opr/', 'Opera'), ('zalo', 'Zalo'), ('chrome/', 'Chrome'),
    ('firefox/', 'Firefox'), ('safari/', 'Safari'), ('curl/', 'curl'), ('python', 'Python'),
)
_SYSTEM_MARKS = (
    ('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Windows', 'Windows'),
    ('Mac OS', 'macOS'), ('Linux', 'Linux'),
)


def device_label(ua: str) -> str:
    """Short device name for a notice ("Chrome · Windows"); the log keeps the whole agent."""
    agent = str(ua or '')
    if not agent:
        return ''
    low = agent.lower()
    found = [
        next((label for mark, label in _BROWSER_MARKS if mark in low), ''),
        next((label for mark, label in _SYSTEM_MARKS if mark in agent), ''),
    ]
    joined = ' · '.join(word for word in found if word)
    return joined if joined else agent[:40]


def security_alert_text(ev: dict) -> str:
    """Notice for one security event: what happened, when and from where, what to do next."""
    event = ev.get('event', '')
    vi, en = SECURITY_EVENT_TEXT.get(event, (event, event))
    heading = localefmt.chu('Bảo mật', 'Security')
    when = localefmt.format_ts(ev.get('ts') or time.time(), '%d/%m %H:%M')
    where = ' · '.join(
        bit for bit in (when, ev.get('ip', ''), device_label(ev.get('ua', '')), ev.get('detail', ''))
        if bit
    )
    out = [f'[{heading}] {localefmt.chu(vi, en)}.']
    if where:
        out.append(where)
    out.append(localefmt.chu(
        'Không phải anh/chị? Mở Tài khoản > Bảo mật để đăng xuất thiết bị lạ và đổi mật khẩu.',
        'Not you? Open Account > Security to sign out unknown devices and change the password.',
    ))
    return '\n'.join(out)


async def loop_notice(text: str, source: str = 'loop', level: str = 'important') -> None:
    """System notice for the owner alone (a loop paused itself, the engine is down).

    It concerns the owner, not every user of the bot: it goes to the bell as kind "system" and to
    the owner's own Telegram when that is known, never to every allowed id. `source` and `level` feed Naota Core's rules."""
    try:
        await _deps.notify_owner('', text, kind='system', source=source, level=level)
    except Exception as e:
        print(f'[loop notify] {e}', file=sys.stderr)


# ---- one message to one outside chat -----------------------------------------------------------

def _single_target(chat_id, allowed) -> tuple:
    """(chat, why_not). Only one listed chat is ever written to; empty or unlisted ids refuse."""
    chat = str(chat_id or '').strip()
    if not chat:
        return '', 'Chưa có chat_id đích'
    if allowed and chat not in allowed:
        return '', 'Chat này không nằm trong danh sách được phép'
    return chat, ''


async def _post_to_bot(url, body, *, cap: int, verbose: bool) -> tuple:
    """POST one message to a bot API that answers {"ok": ...}; (ok, error).

    `cap` bounds the API's own description, `verbose` keeps the exception text of a failed send."""
    import httpx

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            try:
                resp = await client.post(url, json=body)
                data = resp.json() if resp.content else {}
            except Exception as e:
                why = f'{type(e).__name__}: {e}' if verbose else type(e).__name__
                return False, why[:200]
            if data.get('ok'):
                return True, ''
            return False, str(data.get('description') or f'HTTP {resp.status_code}')[:cap][:200]
    except Exception as e:
        return False, f'{type(e).__name__}: {e}'


async def telegram_send_to(chat_id, text) -> tuple:
    """Deliver one reminder message to EXACTLY this chat; (ok, error).

    The name reminders.py knows for its single door. A `zalo:` id set from Zalo goes to the Zalo
    bot and other prefixed ids to their owner channel; an empty or unlisted Telegram id sends
    nothing (it used to fan out to every allowed id)."""
    raw = str(chat_id or '').strip()
    if raw.startswith(ZALO_PREFIX):
        return await _deps.zalo_send(raw[len(ZALO_PREFIX):], text)
    channel, inner_id = owner_channels.by_prefix(raw)
    if channel:
        return await channel.send_to(inner_id, text)
    tg = cfgmod.read_settings().get('telegram', {})
    token = tg.get('token')
    ids = tg_parse_ids(tg.get('chat_id'))
    if not (tg.get('enabled') and token):
        return False, 'Bot Telegram chưa bật'
    chat, why_not = _single_target(chat_id, ids)
    if not chat:
        return False, why_not
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    return await _post_to_bot(url, {'chat_id': chat, 'text': text}, cap=80, verbose=False)


async def zalo_send_to(chat_id, text) -> tuple:
    """Zalo twin of `telegram_send_to`: one message to exactly this chat of the owner's bot."""
    bot = cfgmod.read_settings().get('zalo_bot', {})
    token = bot.get('token')
    ids = tg_parse_ids(bot.get('chat_id'))
    if not (bot.get('enabled') and token):
        return False, 'Bot Zalo chưa bật'
    chat, why_not = _single_target(chat_id, ids)
    if not chat:
        return False, why_not
    url = f'https://bot-api.zaloplatforms.com/bot{token}/sendMessage'
    return await _post_to_bot(url, {'chat_id': chat, 'text': _fit(text, ZALO_TEXT_CAP)}, cap=120, verbose=True)


# ---- blocks a pushed chat message may carry ----------------------------------------------------

def goal_card_parts(card) -> tuple:
    """(goal block, report receipt or None) for push_to_chat.

    Only the exact NAOTA_RESONANCE block shape is accepted, so the session store never gets an
    arbitrary string. A block that names a report also yields {"key", "goal_id"}: the receipt is
    then saved in the same transaction as the message, and outbox reconciliation trusts that
    receipt rather than a key merely mentioned in the text."""
    block = str(card or '').strip()
    if not (block and resonance.GOAL_BLOCK_RE.fullmatch(block)):
        return '', None
    parsed = resonance.parse_goal_blocks(block) or [{}]
    head = parsed[0]
    if head.get('report') and head.get('goal_id'):
        return block, {'key': str(head['report']), 'goal_id': str(head['goal_id'])}
    return block, None


def is_receipt_block(value) -> bool:
    """True only for a memory receipt (<!-- NAOTA_NHO: ... -->) or a change receipt
    (<!-- NAOTA_DOI: ... -->)."""
    text = str(value)
    if not text.endswith(' -->'):
        return False
    return text.startswith('<!-- NAOTA_NHO: ') or text.startswith('<!-- NAOTA_DOI: ')


# ---- a partner's result back in the chat that sent it --------------------------------------------

def _partner_name(brain, kind: str, slug: str) -> str:
    """Display name of an assistant or workflow, falling back to the slug."""
    try:
        if kind == 'agent':
            # the light index: only names are needed, not every assistant's prompt
            listing = _deps.agents_index(brain, kem_prompt=False)
        else:
            listing = _deps.workflows_index(brain)
        for entry in listing:
            if entry.get('slug') == slug:
                return str(entry.get('name') or slug)
    except Exception:
        pass
    return slug


async def report_back_to_origin(origin_sid: str, brain, kind: str, slug: str, conv_sid: str,
                                text: str) -> bool:
    """Post a partner's finished result into the Chat panel chat where "/agent" or "/workflow"
    was typed, with a link that reopens the partner conversation where the work ran.

    Without it that chat looked untouched: no word that work was sent off, no result.
    chat-render.js turns the "#cs=..." link into a button for the right partner and session."""
    origin = str(origin_sid or '').strip()
    result = str(text or '').strip()
    if not (origin and result) or origin == conv_sid:
        return False
    if len(result) > ORIGIN_REPORT_CAP:
        result = (result[:ORIGIN_REPORT_CAP].rstrip()
                  + localefmt.chu('\n\n... (còn nữa, mở hội thoại bên trên để đọc đủ)',
                                  '\n\n... (there is more, open the conversation above to read it all)'))
    who = localefmt.chu('Trợ lý', 'Assistant') if kind == 'agent' else localefmt.chu('Quy trình', 'Workflow')
    link = f'[{localefmt.chu("Mở hội thoại", "Open the conversation")}](#cs={kind}:{slug}:{conv_sid})'
    done = localefmt.chu('vừa chạy xong việc bạn giao từ đây.', 'just finished the work you sent from here.')
    intro = f'**{who} {_partner_name(brain, kind, slug)}** {done} {link}'
    return await _deps.push_to_chat(origin, intro + '\n\n' + result)


# ---- Naota Core's verdict --------------------------------------------------------------------

def action_level(meta: dict, level: str, source: str = '', label: str = '', title: str = '') -> str:
    """Level earned by a run's NAOTA_NOTIFY block (notice_text.split_block). An explicit `level`
    always wins and no block leaves it as it is. A block with `act` becomes urgent only when
    push_policy.act_check accepts its `why` and the job does not cry wolf on most runs; a refused
    `act` still lifts it to important."""
    if level or not meta or 'act' not in meta:
        return level
    asked = bool(meta.get('act'))
    try:
        heading = label or title or meta.get('title') or ''
        key = f'{source}|{notify_policy.signature(heading)}'
        granted = push_policy.act_check(key, asked, meta.get('why') or '')
    except Exception as e:  # noqa: BLE001 - a broken store must not lose the notice
        print(f'[push policy] act check: {type(e).__name__}: {e}', file=sys.stderr)
        granted = asked
    if granted:
        return 'urgent'
    return 'important' if asked else level


def core_verdict(text, *, kind='answer', source='', quiet=False, level='', group='', job_card=None,
                 dedup='', title='') -> dict:
    """notify_policy.decide for one notice, capped by today's buzz budget. Never raises: with a
    broken rule store the notice rings."""
    try:
        group_name = notify_policy.group_of(source=source, kind=kind, viec=job_card, dedup=dedup,
                                            group=group)
        rank = notify_policy.level_of(level=level, quiet=quiet, group=group_name)
        verdict = notify_policy.decide(group_name, rank, title or inbox._title_from_text(text))
        if verdict.get('verdict') != 'loud':
            return verdict
        if push_policy.over_budget(verdict.get('level') or rank, cfgmod.read_settings()):
            # the day's buzzes are used up: everything but urgent waits for the digest
            return dict(verdict, verdict="quiet", why="budget")
        return verdict
    except Exception as e:  # noqa: BLE001
        print(f'[notify policy] decide failed: {type(e).__name__}: {e}', file=sys.stderr)
        return {
            'group': group or 'other',
            'level': level or ('info' if quiet else 'important'),
            'sig': '',
            'verdict': 'quiet' if quiet else 'loud',
            'why': '',
        }


# ---- the inbox ---------------------------------------------------------------------------------

# Channels whose chats carry their own unread dot on the dashboard (sessions.UNREAD_SQL covers
# chats and partner chats, the team list covers teams). A notice about such a chat shows as that
# dot instead of a bell entry.
_OWN_DOT_CHANNELS = ('agent:', 'workflow:', 'coding:', 'team:')


_FAILED_STATUSES = ('failed', 'blocked')
_FAULT_GROUPS = ('incident', 'connection')


def same_fault(text, *, verdict, source='', label='', title='', brain='', place='', job_card=None) -> str:
    """What makes this notice the same error as an earlier one (`inbox.add(fault=...)`), '' when it
    is no error. A question and a customer waiting for a person are never folded."""
    group = verdict.get('group') or ''
    card = job_card if isinstance(job_card, dict) else {}
    failed = str(card.get('status') or '') in _FAILED_STATUSES
    if group in ('question', 'chatbot') or not (failed or group in _FAULT_GROUPS):
        return ''
    job = str(card.get('id') or '')
    parts = (source, group, verdict.get('level') or '', label, brain, place, card.get('kind') or '',
             job, card.get('status') or '', inbox.fault_text(title, bool(job)),
             inbox.fault_text(text, bool(job)))
    return '\n'.join(str(part) for part in parts)


def _has_unread_dot(sid: str, channel: str) -> bool:
    name = str(channel or '')
    if name.startswith(_OWN_DOT_CHANNELS):
        return True
    if name not in ('web', 'dashboard', ''):
        return False
    try:
        return bool(get_store().get_session(sid))
    except Exception:  # noqa: BLE001 - when in doubt the notice stays in the bell
        return False


def _ring_push(item, verdict, sid, push_body, push_if_away) -> None:
    """Start the browser push for a filed entry and return at once.

    A dead subscription can hang for 15 seconds and finished work must never wait on a doorbell:
    the entry is already saved. The task sits in PENDING_PUSHES until it ends."""
    # Two lines: the result, then the next step (the summary, or nothing rather than a cut
    # report). With previews hidden only "something arrived" is shown; the text is read inside
    # Naota, where the login is checked again.
    heading = item['title']
    line = (item.get('summary') or '') if push_body is None else push_body
    line = line[:160]
    if (cfgmod.read_settings().get('push') or {}).get('preview') == 'hidden':
        heading = 'Naota'
        line = localefmt.chu('Bạn có tin mới trong Naota.', 'You have a new message in Naota.')
    push_id = ''
    if webpush.so_sub() and not (push_if_away and push_presence.watching(sid)):
        group_sig = f"{verdict.get('group') or 'other'}|{verdict.get('sig') or ''}"
        push_id = push_policy.record_push(group_sig, 'bell', label=item['title'],
                                          level=verdict.get('level') or '')
    extra = {'quiet_if_visible': True, 'session_id': sid} if push_if_away else {}
    # tapping the push opens the asking chat, else the inbox
    task = asyncio.create_task(webpush.gui_het(
        heading, line, f"/?mo_thu={item['id']}", tag=f"naota-{item['id']}",
        phien_hop_le=_deps.live_sessions(), nid=push_id, **extra,
    ))
    PENDING_PUSHES.add(task)
    task.add_done_callback(PENDING_PUSHES.discard)


async def file_inbox_entry(owner_chat, text, *, kind='answer', label='', source='', quiet=False,
                           brain='', dedup='', routing='', level='', group='', decision=None,
                           job_card=None, push_if_away=False, title='', summary='', push_body=None,
                           channel='', fault=''):
    """Write the one inbox entry every background result gets, then ring when it should.

    It sits behind `notify_owner`, the single door of loops, Kanban jobs and reminders, so every
    producer (and any later one) gets an inbox without hooking each. The entry is written whatever
    channel carries the message, and every failure is swallowed: a broken inbox may lose one entry,
    it must never break the report itself.

    The verdict (`decision` from notify_owner, else `core_verdict`) is loud (rings), quiet (kept
    under "Filtered") or drop (the owner switched the group off: nothing is kept)."""
    try:
        # A NAOTA_NOTIFY block in the run's output gives the headline and is cut before the bell.
        body, block = notice_text.split_block(text)
        headline = title or block.get('title') or ''
        one_line = summary or block.get('line') or ''
        if block and push_body is None:
            push_body = block.get('line') or ''
        level = action_level(block, level, source=source, label=label, title=headline)
        verdict = decision or core_verdict(body, kind=kind, source=source, quiet=quiet,
                                           level=level, group=group, job_card=job_card, dedup=dedup,
                                           title=headline)
        if verdict.get('verdict') == 'drop':
            return {'dropped': True, 'id': '', 'session_id': ''}
        loud = verdict.get('verdict') == 'loud'
        filtered = not loud
        quiet = filtered
        target = str(owner_chat or '').strip()
        sid = target[len(WEB_CHAT_PREFIX):] if target.startswith(WEB_CHAT_PREFIX) else ''
        # The chat's channel tells the dashboard which page opens the entry (Partners for agent
        # and workflow chats, Chat for the rest). An entry with no chat of its own may bring a
        # `channel` ("chatbot-chat:<id>" opens that customer chat); a session's channel wins.
        # A failed lookup only costs that convenience.
        session_channel = "" if sid else str(channel or "")
        muted = False

        def read_session_channel():
            # runs in a worker thread: the session store is SQLite and a slow disk must not
            # stall the event loop; it only fills the locals below and swallows its own errors
            nonlocal session_channel, quiet, muted
            try:
                session = get_store().get_session(sid) or {}
                session_channel = str(session.get("channel") or "")
                # a muted partner's report still reaches its chat and the bell, silently
                if session_channel.startswith('agent:') and _partner_muted(session):
                    quiet = True
                    muted = True
            except Exception as exc:
                print(f'[inbox] không đọc được kênh của phiên {sid[:8]}: '
                      f'{type(exc).__name__}: {exc}', file=sys.stderr)

        if sid:
            await asyncio.to_thread(read_session_channel)
        # Chats with their own unread dot (Chat, Partners, Team) need no bell entry: the dots say
        # it. The bell keeps what needs the owner, urgent and ringing.
        hidden = bool(sid and _has_unread_dot(sid, session_channel)
                      and not (loud and verdict.get('level') == 'urgent'))
        if hidden:
            quiet = True
        fault = fault or same_fault(body, verdict=verdict, source=source, label=label, title=headline,
                                    brain=brain, place=sid or channel, job_card=job_card)
        item = inbox.add(
            body, kind=kind, session_id=sid, source=source, label=label, title=headline,
            summary=one_line or notice_text.summary(body, headline or inbox._title_from_text(body)),
            read=bool(quiet), channel=session_channel, brain=brain, dedup=dedup, routing=routing,
            group=verdict.get('group') or '', level=verdict.get('level') or '',
            sig=verdict.get('sig') or '', filtered=filtered, why=verdict.get('why') or '',
            hidden=hidden, fault=fault,
        )
    except Exception as exc:
        print(f'[inbox] bỏ thư lỗi: {type(exc).__name__}: {exc}', file=sys.stderr)
        return None
    if item.get('duplicate'):
        return item  # filed before: neither a second bell nor a second push
    await _after_filing(item, verdict, sid, body, filtered=filtered, hidden=hidden, muted=muted,
                        loud=loud, quiet=quiet, push_body=push_body, push_if_away=push_if_away)
    return item


async def _after_filing(item, verdict, sid, body, *, filtered, hidden, muted, loud, quiet,
                        push_body, push_if_away) -> None:
    """Digest queue, dot refresh, bell dot and push for an entry that was just filed."""
    group_name = verdict.get('group')
    worth_digest = (verdict.get('level') == 'important'
                    and verdict.get('why') in ('mode', 'repeat', 'budget')
                    and group_name != 'answer')
    if filtered and worth_digest and not (hidden or muted):
        # worth reading, not worth a buzz: counted into the next digest push (push_policy.py)
        try:
            push_policy.queue_digest(item.get('id') or '', group_name or 'other',
                                     item.get('title') or '')
        except Exception as exc:  # noqa: BLE001
            print(f'[push policy] digest queue: {type(exc).__name__}: {exc}', file=sys.stderr)
    runtime = _deps.chat_runtime()
    if hidden:
        try:
            await runtime.publish({'type': 'chat_unread', 'session_id': sid})
        except Exception as exc:  # noqa: BLE001 - the rail dot catches up on its next refresh
            print(f'[inbox] chat_unread WebSocket: {type(exc).__name__}: {exc}', file=sys.stderr)
        # No bell entry used to mean no push either, so a long answer never reached a phone in a
        # pocket. A chat turn's answer still rings when it would have been loud or the owner
        # wants every answer announced; a muted partner stays silent.
        if push_if_away and not muted:
            if loud or turn_done_notice.every_turn(cfgmod.read_settings()):
                _deps.push_chat_answer(sid, body)
        return
    try:
        # whoever has the dashboard open sees the bell's red dot at once
        await runtime.publish({'type': 'inbox', 'session_id': item['session_id']})
    except Exception as exc:
        print(f'[inbox] bắn WebSocket lỗi: {type(exc).__name__}: {exc}', file=sys.stderr)
    if quiet:
        # filed as read: the content already reached the chat that asked, so no dot, no push
        return
    try:
        _ring_push(item, verdict, sid, push_body, push_if_away)
    except Exception as exc:
        print(f'[webpush] đẩy lỗi: {type(exc).__name__}: {exc}', file=sys.stderr)


# ---- who the owner is on each channel -----------------------------------------------------------

def owner_telegram_id() -> str:
    """The owner's own Telegram chat, the only place a report with no target may go.

    `telegram.owner_chat_id` from the settings card wins while it is still allow-listed; else a
    lone allowed id is surely the owner's. Several ids and no link give nobody, since "the first
    id" may belong to a colleague sharing the bot."""
    tg = cfgmod.read_settings().get('telegram', {}) or {}
    ids = tg_parse_ids(tg.get('chat_id'))
    pinned = str(tg.get('owner_chat_id') or '').strip()
    if pinned and pinned in ids:
        return pinned
    return ids[0] if len(ids) == 1 else ''


def _owner_zalo_target() -> tuple:
    """(chat_id, reason) of the owner's chat on the owner's Zalo bot, for owner-only notices such
    as the Zalo copy of the morning report. The Telegram rule without the explicit link (Zalo has
    no card for it): bot on, a token, exactly one allowed id. Otherwise no id plus "off", "none"
    or "several"; a first id is never guessed."""
    bot = cfgmod.read_settings().get('zalo_bot', {}) or {}
    if not (bot.get('enabled') and bot.get('token')):
        return '', 'off'
    ids = tg_parse_ids(bot.get('chat_id'))
    if len(ids) == 1:
        return ids[0], ''
    return '', ('several' if ids else 'none')


async def alert_owner_telegram(text: str, *, source: str, level: str = 'urgent', group: str = '') -> tuple:
    """Extra copy of a "needs you" notice on the owner's Telegram, for notices whose route never
    goes there (a web chat started the job, a Team notice kept in the bell), so a failure reaches
    the phone with no dashboard open. Naota Core's filter still applies. (sent, reason)."""
    owner = owner_telegram_id()
    if not owner:
        return False, 'no_owner_telegram'
    try:
        group_name = notify_policy.group_of(source=source, kind='report', group=group)
        rank = notify_policy.level_of(level=level, group=group_name)
        verdict = notify_policy.decide(group_name, rank, inbox._title_from_text(text), record=False)
        if verdict.get('verdict') != 'loud':
            return False, 'filtered'
    except Exception as e:  # noqa: BLE001 - a broken rule store rings, as in core_verdict
        print(f'[alert telegram] policy check failed: {type(e).__name__}: {e}', file=sys.stderr)
    return await _deps.deliver(owner, text)


# ---- where a report goes -------------------------------------------------------------------------

def report_route(owner_chat, brain, kind, quiet=False, filtered=False) -> dict:
    """Pure routing decision for one report (Naota Core spec, section 6); sends nothing.

    - "web:<sid>" of a live chat: that chat only.
    - "web:<sid>" of a deleted chat: the source brain's Naota Core, or a routing error when the
      brain is unknown.
    - an outside channel (Telegram id, "zalo:", "slack:"...): that channel, plus the brain's Naota
      Core copy when the channel is the owner's own and the run was not quiet.
    - nothing: the brain's Naota Core and the owner's Telegram. A system notice has no brain and
      goes to the bell and the owner's Telegram; with neither target nor brain it stays in the
      bell as `no_target`.
    `brain` is the brain the WORK belongs to, never the one on screen. A filtered notice with no
    chat of its own stays in the bell; a chat or channel that asked still gets it."""
    target = str(owner_chat or '').strip()
    key = ''
    if brain:
        try:
            key = _deps.brain_key(brain)
        except Exception:
            key = ''

    def core_chat() -> str:
        if not key:
            return ''
        return naota_core.default_session(get_store(), key, same_brain=_deps.same_brain)

    if target.startswith(WEB_CHAT_PREFIX):
        return _web_route(target[len(WEB_CHAT_PREFIX):], key, core_chat)
    owner = owner_telegram_id()
    if target:
        # Naota Core is a workplace, not a log: copy in only the owner's own channel, and only
        # runs worth discussing.
        copy_in = bool(owner) and target == owner and not quiet
        return {'chat': core_chat() if copy_in else '', 'external': target, 'brain': key}
    if filtered:
        return {'chat': '', 'external': '', 'brain': key}
    if kind == 'system':
        return {'chat': '', 'external': owner, 'brain': key}
    if not key:
        return {'chat': '', 'external': '', 'brain': '', 'routing': 'no_target'}
    return {'chat': '' if quiet else core_chat(), 'external': owner, 'brain': key}


def _web_route(sid: str, key: str, core_chat) -> dict:
    try:
        row = get_store().get_session(sid) if sid else None
    except Exception:
        row = None
    if row:
        return {'chat': sid, 'external': '', 'brain': key or str(row.get('brain') or '')}
    if key:
        return {'chat': core_chat(), 'external': '', 'brain': key, 'lost_origin': True}
    return {'chat': '', 'external': '', 'brain': '', 'routing': 'lost_origin'}


def _without_notify_block(value):
    if not value:
        return value
    return notice_text.split_block(value)[0]


def _core_citation(item, chat) -> str:
    """Hidden link from a notice copied into Naota Core's chat to its bell entry, so an emoji on
    the chat copy counts as feedback on the notice (`_notice_feedback_from_chat`)."""
    try:
        if not (item and item.get('id')):
            return ''
        row = get_store().get_session(chat) or {}
        if naota_core.is_core_channel(row.get('channel')):
            return f"\n<!-- naota-cite:inbox:{item['id']} -->"
    except Exception:  # noqa: BLE001
        pass
    return ''


async def notify_owner(owner_chat, text, *, kind='answer', label='', source='', quiet=False,
                       ngan='', job_card=None, web='', card='', brain='', dedup='', level='', group='',
                       title='', summary='', in_chat=True, buttons=None, fault='') -> tuple:
    """Report a loop's or job's result to WHOEVER ASKED for it, Naota's default.

    "web:<sid>" goes straight into the web chat that handed the work over (the user's turn has
    long closed when the work ends), "zalo:<id>" through the Zalo bot, an allow-listed Telegram id
    to that person, and nothing to the source brain's Naota Core plus the owner's own Telegram
    (`report_route`). Work comes from one channel, so the single chat_id carried from enqueue to
    report is enough.

    An inbox entry is filed first every time, so a result does not hang on the right chat being
    open or a bot being wired, and the user can read it from any device running Naota.
    quiet=True still delivers and only skips what wakes the user.
    `ngan` is the short version for Telegram and Zalo; the web chat and the inbox get the whole
    text. `in_chat=False` keeps it to the bell, push and outside channels. `buttons` are tap
    buttons for a channel that can draw them.

    (ok, error): ok means the user was REACHED, and the server inbox counts, so a reminder on a
    machine with no Telegram is not marked failed while its text waits in the inbox."""
    # A NAOTA_NOTIFY block is the run's own bell headline; no channel may show it.
    text, ngan, web, title, summary = private_keys.hide((text, ngan, web, title, summary))
    text, block = notice_text.split_block(text)
    ngan = _without_notify_block(ngan)
    web = _without_notify_block(web)
    title = title or block.get('title') or ''
    summary = summary or block.get('line') or ''
    # second push line: the run's next step, empty when its block has none
    push_body = (block.get('line') or '') if block else None
    level = action_level(block, level, source=source, label=label, title=title)
    # Decided first, so a filtered notice is neither copied to Naota Core nor sent to Telegram.
    verdict = core_verdict(text, kind=kind, source=source, quiet=quiet, level=level, group=group,
                           job_card=job_card, dedup=dedup, title=title)
    filtered = verdict.get('verdict') != 'loud'
    if source in OWNER_SCHEDULED_SOURCES:
        # What the owner scheduled is delivered where it was set to go; the verdict only decides
        # whether the bell rings (an hourly job once rang 24 times a day).
        route = report_route(owner_chat, brain, kind, quiet=quiet, filtered=False)
    else:
        route = report_route(owner_chat, brain, kind, quiet=quiet or filtered, filtered=filtered)
    chat = route.get('chat') or ''
    external = route.get('external') or ''
    fault = fault or same_fault(text, verdict=verdict, source=source, label=label, title=title,
                                brain=route.get('brain') or '', place=chat, job_card=job_card)
    filed = await _deps.file_inbox(
        f'{WEB_CHAT_PREFIX}{chat}' if chat else '', text, kind=kind, label=label, source=source,
        quiet=quiet, brain=route.get('brain') or '', dedup=dedup, routing=route.get('routing') or '',
        decision=verdict, title=title, summary=summary, push_body=push_body, fault=fault,
    )
    if filed and filed.get('duplicate'):
        return True, ''  # filed before: a retry must not post or ring again
    if filed and filed.get('dropped') and not (chat or external):
        return True, ''  # the owner switched this group off; delivering nothing is no failure
    if route.get('routing'):
        print(f"[notify] không rõ nơi nhận ({route['routing']}), chỉ giữ trong hòm thư: "
              f'{str(text)[:80]!r}', file=sys.stderr)
        return bool(filed), ('' if filed else 'no_target')
    reached, problem = False, ''
    if chat and in_chat:
        cite = _core_citation(filed, chat)
        reached, problem = await _deps.deliver(f'{WEB_CHAT_PREFIX}{chat}', text + cite, ngan=ngan,
                                               viec=job_card, web=web + cite if web else web, card=card)
    if external:
        # each channel on its own: one failing must not break the other or lose the report
        sent, why = await _deps.deliver(external, text, ngan=ngan, viec=job_card, web=web, card=card,
                                        buttons=buttons)
        if not sent:
            problem = why or problem
        reached = reached or sent
    if reached or not filed:
        return reached, '' if reached else problem
    # The inbox holds it, which is success for the user; the channel's reason is only logged
    # (the Tasks page reports a missing Telegram or Zalo through `_kenh_con_thieu`).
    if problem:
        print(f'[notify] hòm thư đã giữ tin, nhưng kênh ngoài hỏng: {problem}', file=sys.stderr)
    return True, ''


# ---- delivery through one channel -------------------------------------------------------------

def fit_telegram(text: str) -> str:
    return _fit(text, TELEGRAM_TEXT_CAP)


def _fit(text: str, cap: int) -> str:
    """Shorten for a phone channel and SAY so, or the reader thinks it was all; the tail points to
    the inbox, which keeps the whole result."""
    full = str(text or '')
    if len(full) > cap:
        return full[:cap].rstrip() + localefmt.chu(
            '\n\n… (còn nữa - xem đầy đủ trong hòm thư của Naota)',
            '\n\n… (there is more - read it all in your Naota inbox)')
    return full


async def deliver_to_channel(owner_chat, text, *, ngan='', job_card=None, web='', card='',
                             buttons=None) -> tuple:
    """Send through EXACTLY the channel that handed the work over; (ok, error).

    The one place that knows what each channel tolerates: the web chat has no limit and the user
    sits there, so it gets everything; Telegram and Zalo are a glance on a phone with a real cap,
    so they get the short `ngan` version. notify_owner stays free of vendor details."""
    target = str(owner_chat or '').strip()
    if target.startswith(WEB_CHAT_PREFIX):
        return await _deps.web_chat_post(target[len(WEB_CHAT_PREFIX):], text, viec=job_card, web=web,
                                         card=card)
    text = str(ngan or text or '')
    # Work from Zalo, Slack or WhatsApp reports back there, not to the owner's Telegram.
    if target.startswith(ZALO_PREFIX):
        return await _deps.zalo_send(target[len(ZALO_PREFIX):], text)
    channel, inner_id = owner_channels.by_prefix(target)
    if channel:
        return await channel.send_to(inner_id, text)
    return await _telegram_report(target, text, buttons)


async def _telegram_report(target: str, text: str, buttons) -> tuple:
    tg = cfgmod.read_settings().get('telegram', {})
    token = tg.get('token')
    ids = tg_parse_ids(tg.get('chat_id'))
    if not (tg.get('enabled') and token and ids):
        return False, 'Bot Telegram chưa bật hoặc chưa có chat_id'
    # Never redirected to "the first id" (maybe someone sharing the bot): report_route already
    # put the owner's own id here when it is known.
    if not target:
        return False, 'Không rõ người nhận Telegram'
    if target not in ids:
        return False, 'Chat Telegram này không nằm trong danh sách được phép'
    message = {'chat_id': target, 'text': fit_telegram(text)}
    keyboard = telegram_reply_buttons.keyboard(target, buttons) if buttons else None
    if keyboard:
        # a draft to approve gets tap buttons in place of its numbered list
        message['text'] = fit_telegram(channel_context.drop_button_list(text, buttons))
        message['reply_markup'] = keyboard
    import httpx

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f'https://api.telegram.org/bot{token}/sendMessage',
                                     json=message)
            data = resp.json() if resp.content else {}
            if data.get('ok'):
                return True, ''
            return False, str(data.get('description') or f'HTTP {resp.status_code}')[:200]
    except Exception as e:
        return False, f'{type(e).__name__}: {e}'


def loop_mcp_patterns():
    """MCP allowlist entries for a loop. With the hub on, every tool sits under the "naota" server
    and the hub enforces read or write from X-Naota-Mode, so its patterns cover all; with it off,
    one "mcp__<namespace>" per server that is not OAuth. No enabled connection: none at all."""
    try:
        if not any(conn.get('enabled') for conn in mcp_store.list_connections()):
            return []
        if _deps.hub_enabled():
            return mcp_hub.allow_patterns()
        found = []
        for entry in mcp_store.resolved():
            if entry.get('namespace') and entry.get('auth') != 'oauth':
                found.append(f"mcp__{entry['namespace']}")
        return found
    except Exception:
        return []

