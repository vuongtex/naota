"""Routes added at the end of the route table: the Office page and the small status routes before it.

main.py registers each group with one call at the spot its routes used to be defined, so the route
table keeps its order (routes/__init__.py, rule 2):

- `register_fast_state_and_errors`: the Fast mode states and the browser error black box;
- `register_share_and_health`: sharing a conversation and its QR code, the dashboard warm-up and
  the event-loop watchdog (their startup and shutdown hooks too), `/health/loop`, `/diag/ws-drops`;
- `register_voice_list`: the ElevenLabs voices of the Voice settings;
- `register_office`: the Office page, each department's digital staff and what runs right now.

The usage-by-hour and plan-limit routes between the last two groups stay in main.py; the plan
names of the second come from `plan_names` here. The deps of the other groups at the end of the
table (plugin .zip install, the GitHub star invitation, the Browser page) are built here too.

main.py hands its namespace over in `wire()` and every main-family name is read through `host`
when it is used, so a test that replaces `main.<name>` (`get_store`, `_TG_BOT`, `_brain_root`,
`claude_auth_status`...) reaches the code here too.
"""
import asyncio
import io
import os
import re
import sys
import time
from pathlib import Path

from fastapi import Body, Query, Request
from fastapi.responses import JSONResponse, Response

import brain_turn
import config as cfgmod
import fast_mode
import kept
import localefmt
import loop_watch
import plan_accounts
import share_render
import share_store
import static_bundle
import store_guard
import tien_trinh_nen
import warm_pool
from team_host import MainNames

host = MainNames()

# Strong references to the warm-up tasks; asyncio itself only keeps weak ones.
_STATIC_WARM: list = []
# The origin a QR page passes in: scheme, host and an optional port, nothing else.
_QR_ORIGIN = re.compile(r'^https?://[A-Za-z0-9.\-]+(?::\d{1,5})?$')
_ELEVEN_VOICE_ERRORS = {
    'no_key': ('Chưa có API key ElevenLabs.', 'No ElevenLabs API key yet.'),
    'bad_key': ('ElevenLabs từ chối API key này.', 'ElevenLabs refused this API key.'),
}
_ELEVEN_VOICE_FALLBACK = ('Không tải được danh sách giọng ElevenLabs.',
                          'Could not load the ElevenLabs voices.')


def wire(namespace):
    """Read main.py's names from `namespace` (its globals()) from now on."""
    host.names = namespace


def _refuse(message, status):
    return JSONResponse({'ok': False, 'error': message}, status_code=status)


# ---- Fast mode and the browser error black box ----

def _black_box():
    import loi_may_khach
    return loi_may_khach


def register_fast_state_and_errors(app):
    @app.get('/model/fast-state', name='model_fast_state')
    async def fast_states():
        """The Fast mode state each brain last reported (on, cooldown, fallback), for the bolt tooltip."""
        return {'states': fast_mode.states()}

    # UI error black box; registered AFTER the last route so the existing route table keeps its order.
    @app.post("/client-errors")
    async def client_errors_post(request: Request, payload: dict = Body(None)):
        """Browser JS errors posted by dashboard/loi-may-khach.js land here (see loi_may_khach)."""
        import loi_may_khach   # loaded on the first report, not at startup
        browser = request.headers.get('user-agent', '')
        saved = await asyncio.to_thread(loi_may_khach.ghi, payload or {}, browser)
        return {'ok': True, 'saved': saved}

    @app.get("/client-errors")
    async def client_errors_get():
        return {'errors': await asyncio.to_thread(_black_box().danh_sach)}

    @app.post("/client-errors/clear")
    async def client_errors_clear():
        await asyncio.to_thread(_black_box().xoa_het)
        return {'ok': True}


# ---- sharing a conversation, the warm-up and the event-loop watchdog ----

def _nothing_to_share():
    return _refuse(localefmt.chu('Hội thoại chưa có tin nào để chia sẻ.',
                                 'This conversation has nothing to share yet.'), 400)


def _qr_picture(address, as_png):
    """The QR code as bytes. border=4 is the standard quiet zone, and the light background keeps
    the code readable on a dark theme too (see totp.qr_svg)."""
    import segno
    out = io.BytesIO()
    if as_png:
        options = {'kind': 'png', 'scale': 12}
    else:
        options = {'kind': 'svg', 'scale': 8}
    segno.make(address, error='m').save(out, border=4, dark='#111', light='#fff', **options)
    return out.getvalue()


def _session_store():
    return host.get_store()


def register_share_and_health(app):
    @app.post('/share/chat', name='share_chat')
    async def share_conversation(body: dict = Body(...)):
        """Share one CONVERSATION. The link is a snapshot up to the last message at the time of the click; sharing the
        same conversation again moves the snapshot to now and keeps the link. Kept at the end of the file so the route
        table only gains rows."""
        session_id = str(body.get('session_id') or '').strip()
        sessions = _session_store()
        session = sessions.get_session(session_id) if session_id else None
        if not session:
            return _nothing_to_share()
        messages = await asyncio.to_thread(sessions.get_messages, session_id)
        if not share_render.tin_cong_khai(messages):
            return _nothing_to_share()
        last = messages[-1]
        until = [float(last.get('ts') or 0), int(last.get('id') or 0)]
        try:
            link = share_store.create_conversation(session_id, session.get('brain') or 'brain', '',
                                                   until)
        except (ValueError, store_guard.StoreLocked) as refusal:
            return _refuse(str(refusal), 400)
        return {'ok': True, 'token': link['token'], 'path': share_store.public_path(link)}

    @app.get('/share/chat/of', name='share_chat_of')
    async def conversation_link(session_id: str = Query(...)):
        """Does this conversation already have a link? Asked by the Share button in the chat frame."""
        link = share_store.for_conversation(session_id)
        if not link:
            return {'ok': True, 'share': None}
        return {'ok': True, 'share': {'token': link['token'], 'path': share_store.public_path(link)}}

    @app.get('/share/qr', name='share_qr')
    async def link_qr_code(token: str = Query(...), origin: str = Query(...), fmt: str = Query("svg"),
                       dl: int = Query(0)):
        """QR code for a share link (Share links page).

        Rendered here with segno (already used for 2FA, pure Python, PNG without Pillow), so the dashboard needs no QR
        library. The page passes its own `origin` (location.origin) because an address built from the Host header must
        not be trusted. The code always holds the link's CURRENT address (its slug if one is set): a new address needs
        a new print, while the random-token link keeps old prints working.
        """
        link = share_store.get(token)
        if not link or link.get('token') != str(token or '').strip():
            return _refuse(localefmt.chu('Link không tồn tại hoặc đã bị thu hồi.',
                                         'The link does not exist or has been revoked.'), 404)
        site = str(origin or '').strip().rstrip('/')
        if not _QR_ORIGIN.match(site):
            return _refuse('bad origin', 400)
        as_png = fmt == 'png'
        try:
            picture = _qr_picture(site + share_store.public_path(link), as_png)
        except Exception as exc:  # noqa: BLE001
            return _refuse(f'{type(exc).__name__}: {exc}', 500)
        reply = Response(picture, media_type='image/png' if as_png else 'image/svg+xml')
        reply.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
        if dl:
            name = share_store.slugify(host._share_ten(link)) or link.get('slug') or 'link'
            extension = 'png' if as_png else 'svg'
            reply.headers['Content-Disposition'] = f'attachment; filename="qr-{name}.{extension}"'
        return reply

    app.on_event('startup')(_warm_static_files)
    app.on_event('startup')(_start_loop_watch)
    app.on_event('shutdown')(_stop_loop_watch)
    app.on_event('shutdown')(_close_warm_engines)

    @app.get("/health/loop")
    async def health_loop():
        """Recent event-loop freezes with the stack the loop was stuck in (loop_watch). Read only.

        `disk`: the disk reads the event loop no longer waits for (kept.py), including the slow ones."""
        report = dict(loop_watch.report())
        report["disk"] = kept.report()
        return report

    @app.post('/diag/ws-drops', name='diag_ws_drops')
    async def socket_drop_report(body: dict = Body(...)):
        """A page that just got its live socket back says how it lost it (browser, close codes, seconds down). The last
        few reports are kept in memory (loop_watch) and shown in GET /health/loop, so a "Mất kết nối" report from one
        browser can be traced instead of guessed."""
        loop_watch.note_client_drops(body)
        return {'ok': True}


async def _warm_static_files():
    """Minify, gzip and bundle the dashboard right after startup, so the first page after a
    restart or an update does not pay for it: that pure-Python work blocked every other request
    while it ran. With the disk cache (tinh_gon) a plain restart only reads files back, and an
    update re-minifies only what changed."""

    async def warm():
        try:
            counts = await asyncio.to_thread(static_bundle.warm, host.DASHBOARD_PATH)
            await asyncio.to_thread(host._warm_bundle)
        except Exception as exc:  # noqa: BLE001 - pages still build everything on demand
            print(f'[static] warm-up skipped: {type(exc).__name__}: {exc}', file=sys.stderr)
            return
        print(f"[static] warmed {counts.get('files')} files, pruned {counts.get('pruned')} stale "
              "cache entries", file=sys.stderr)

    _STATIC_WARM.append(asyncio.create_task(warm()))


# Blocking work on the event loop freezes every socket at once; the watchdog names the culprit.
async def _start_loop_watch():
    loop_watch.start(state_dir=str(cfgmod.STATE_DIR))


async def _stop_loop_watch():
    loop_watch.stop()


async def _close_warm_engines():
    """Shut down the engine processes kept warm between chat turns (warm_pool)."""
    await warm_pool.POOL.close_all()


# ---- the ElevenLabs voices ----

def register_voice_list(app):
    @app.get('/voice/elevenlabs/voices', name='voice_elevenlabs_voices')
    async def eleven_voices():
        """The ElevenLabs account's voices by name for the Voice settings, so nobody pastes a raw Voice ID. Uses the
        saved key, which never leaves the server. Last route, so the route table gains a single row."""
        import tts_eleven   # only when the Voice settings ask
        key = tts_eleven.settings(cfgmod.read_settings())['key']
        found = await tts_eleven.list_voices(key)
        if found.get('ok'):
            return found
        reason = found.get('reason')
        message_vi, message_en = _ELEVEN_VOICE_ERRORS.get(reason, _ELEVEN_VOICE_FALLBACK)
        return {'ok': False, 'reason': reason, 'error': localefmt.chu(message_vi, message_en)}


# ---- the plan name of the usage ring ----

def _claude_plan_name_now() -> str:
    """Plan name the usage ring shows for Claude: that of the account running now. An extra
    account placed first in the card's order is named by its recorded plan, else by the name the
    owner gave it; account 1 by its sign-in (otherwise a Max account in first place with account 1
    off still read "Claude · Pro")."""
    import plan_limits
    card = 'anthropic-cli'
    model_cfg = cfgmod.read_settings().get('model') or {}
    if plan_accounts.in_use(card):
        account = plan_accounts.current(model_cfg, card)
    else:
        account = plan_accounts.MAIN
    if account == plan_accounts.MAIN:
        # account 1 is named by its sign-in (tests look for this exact line)
        status = host.claude_auth_status()
        return status.get("goi_ten") or plan_limits.ten_goi(status.get("goi") or "", "claude")
    recorded = (plan_accounts.identity(card, account) or {}).get('plan')
    if recorded:
        return recorded
    for entry in plan_accounts.accounts(model_cfg, card):
        if entry['id'] == account:
            return str(entry.get('label') or '')
    return ''


# ---- the Office page ----

def _read_or(read, fallback):
    """`read()`, or `fallback` when it fails: one broken source leaves the rest of the page."""
    try:
        return read()
    except Exception:  # noqa: BLE001 - any failure means the fallback
        return fallback


def _office_build(brain: str, day: str) -> dict:
    import office
    import usage_store
    root = Path(host._brain_root(brain))
    page = office.build(root, time.time(), localefmt.tz(), day,
                        lambda wanted: _office_gather(brain, wanted))
    # Money really billed for AI calls that day, server-wide (usage.json keeps 30 days). A plan
    # engine's API-equivalent price is left out because it read like a real charge.
    try:
        import claude_auth
        on_key = claude_auth.che_do() == claude_auth.API_KEY
        page['ai'] = usage_store.billed_day(page.get('day') or '', on_key)
    except Exception:  # noqa: BLE001 - the tile shows nothing rather than a wrong sum
        page['ai'] = None
    page['alert'] = _office_alert()
    return page


def _alert_state():
    telegram = cfgmod.read_settings().get('telegram', {}) or {}
    ready = telegram.get('enabled') and telegram.get('token')
    if not (ready and host.tg_parse_ids(telegram.get('chat_id'))):
        return 'off'
    if not host._owner_telegram_id():
        return 'no_owner'
    bot = host._TG_BOT
    if bot and bot.status in ('error', 'conflict'):
        return 'error'
    return 'ok'


def _office_alert() -> dict:
    """Would a failure reach the owner's phone? {"tg": ok|off|no_owner|error}. Read only; no
    secret leaves."""
    return {'tg': _read_or(_alert_state, 'off')}


def _teams(brain: str) -> list:
    """This brain's teams with their members; [] when no team was ever created."""
    def listed():
        if not host._TEAM_API.exists():
            return []
        teams = host._TEAM_API.teams()
        return [{'team': team, 'members': teams.members(team['team_id'], include_removed=True)}
                for team in teams.list_teams(host._brain_key(brain), limit=200)]

    return _read_or(listed, [])


def _task_titles(task_ids):
    titles = {}
    for task_id in task_ids:
        row = _read_or(lambda: host.tasks_feature.store.get_task(task_id), None)
        if row:
            titles[task_id] = row.get('title') or ''
    return titles


def _office_gather(brain: str, day: str):
    """What office.handoffs() reads for one day: team steps, board cards, workflow runs. Read
    only."""
    import office
    from workflow_runs import get_store as workflow_store
    start = office._ts_of(day, '00:00', localefmt.tz())
    teams = _teams(brain)
    if teams:
        registry = host._TEAM_API.teams()
        for entry in teams:
            steps = registry.steps_between(entry['team']['team_id'], start, start + 86400)
            entry['steps'] = steps
            entry['titles'] = _task_titles({step.get('task_id') for step in steps})
    key = host._brain_key(brain)
    cards = _read_or(lambda: host.tasks_feature.store.list_tasks(key), [])
    runs = _read_or(lambda: workflow_store().gan_nhat(key, limit=200), [])
    return teams, cards, runs


def _office_now(brain: str) -> dict:
    import office
    root = host._brain_root(brain)
    looping = _read_or(lambda: host.loop_feature.running_now(brain), {})
    firing = _read_or(lambda: host.reminders_feature.running_now(brain), {})
    cards = _read_or(lambda: host.tasks_feature.store.list_tasks(host._brain_key(brain)), [])
    shells = _read_or(lambda: tien_trinh_nen.dang_chay(brain_root=root), [])
    steps, turns = [], []
    teams = _teams(brain)
    registry = host._TEAM_API.teams() if teams else None
    for entry in teams:
        team_id = entry['team']['team_id']
        where = {'team': entry['team'], 'members': entry['members']}
        try:
            steps.extend(dict(where, step=step) for step in registry.steps_running(team_id))
            turns.extend(dict(where, turn=turn) for turn in registry.active_turns(team_id))
        except Exception:  # noqa: BLE001 - one team that cannot be read leaves the others
            pass
    view = office.live(Path(root), time.time(), localefmt.tz(), looping, firing, cards, shells,
                       steps)
    view.update(office.talk_view(Path(root), turns))
    return view


def register_office(app):
    # Office page: each department's digital staff, what runs, what broke, what waits for the
    # owner. Read only, built from the brain's own logs by office.py; no secret or path leaves.
    @app.get("/office")
    async def office_get(brain: str = "brain", day: str = ""):
        import office  # noqa: F401
        return await brain_turn.run(brain or 'brain', _office_build, brain, day)

    # What runs RIGHT NOW (the page polls every 5 seconds while open): the loop iteration,
    # reminders firing, task-board cards in progress, shell work Naota watches. Read only, and
    # every read hits the disk, so all of it runs off the event loop.
    @app.get("/office/live")
    async def office_live(brain: str = "brain"):
        return await asyncio.to_thread(_office_now, brain)


# ---- deps of the route groups registered after the Office page's neighbours ----

def owner_cookie_valid(request):
    """True when the request carries a live owner session cookie."""
    return cfgmod.valid_session(request.cookies.get("naota_session", ""))


def _refresh_after_plugin_zip(brain: str) -> None:
    # what /plugins/toggle refreshes too: the hub's cached routes, then the operations index
    host.mcp_hub.invalidate_cache()
    try:
        host.rebuild_naota_index(brain)
    except Exception as exc:  # noqa: BLE001 - a stale index never fails the install
        print(f'[plugin-zip] index rebuild: {type(exc).__name__}: {exc}', file=sys.stderr)


def plugin_zip_deps(deps_type):
    """routes/plugin_zip.py's PluginZipDeps: the owner check, the brain folder, the refresh."""
    return deps_type(co_phien=owner_cookie_valid, brain_root=lambda name: host._brain_root(name),
                     after_install=_refresh_after_plugin_zip)


def _session_rows(sql, params=()):
    return host.get_store()._read(sql, params)


def star_nudge_deps(deps_type):
    """routes/star_nudge.py's StarNudgeDeps: the settings file, chat history rows, the version."""
    return deps_type(read_settings=cfgmod.read_settings, update_settings=cfgmod.update_settings,
                     read_sql=_session_rows, state_dir=Path(cfgmod.STATE_DIR),
                     version=host._app_version)


def fresh_plan_meters():
    """The plan meters as the CLIs last reported them, after a fresh read of Codex's own."""
    import plan_limits
    plan_limits.quet_codex()
    return plan_limits.doc()


def plan_thresholds():
    """Where the ring turns amber (`canh_bao`) and red (`sat`)."""
    import plan_limits
    return {'canh_bao': plan_limits.CANH_BAO, 'sat': plan_limits.SAT}


def plan_names(meters, grok_auth, claude_name):
    """The plan name of each card for the composer ring's popover: Claude's from `claude_name()`
    (the account running now), ChatGPT from the Codex meter or the sign-in Naota holds, Grok from
    its auth file, and none for Antigravity, which keeps no plan name."""
    import plan_limits
    oauth = (cfgmod.read_settings().get('model', {}) or {}).get('openai_oauth') or {}
    codex_plan = (meters.get("codex") or {}).get("goi") or oauth.get("plan") or ""
    names = {'claude': claude_name()}
    names["codex"] = plan_limits.ten_goi(codex_plan, "codex")
    names["grok"] = plan_limits.ten_goi(grok_auth.get("plan") or "", "grok")
    names['agy'] = ''
    return names


def _port_now():
    return int(os.getenv('NAOTA_PORT', '7777') or 7777)


def remote_access_deps(deps_type):
    """routes/remote_access.py's RemoteAccessDeps: only a signed-in browser may reach the tunnel
    settings, never an API token alone."""
    return deps_type(browser_session_error=host._doi_phien_that)


def browser_deps(deps_type):
    """routes/browser_setup.py's BrowserDeps: the owner check, folders and the port Naota listens on."""
    return deps_type(has_session=owner_cookie_valid, brain_root=host._brain_root,
                     kept_files=host._kept_files, state_dir=lambda: cfgmod.STATE_DIR,
                     naota_port=_port_now)
