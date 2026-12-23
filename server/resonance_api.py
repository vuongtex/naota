"""HTTP routes of Resonance (Cộng hưởng) for the dashboard.

What lives here: the "Naota đang hướng tới" goal card, the owner's feedback and commands on a goal, the
per-assistant Auto switch, reactions and lessons, draft previews and the retired fixed-reviewer routes.

Who may call: only the dashboard owner. `_auth_guard` and `_csrf_guard` in main.py run before any of
these handlers, so every request that gets here is the owner's. The principal is therefore built here
from the resolved brain, never from an id or a path sent in the body.

Status codes the card relies on:
- 404 the goal (or brain, session, assistant) is not in this brain;
- 409 the revision or the product moved on; the current state is sent back so the card can redraw;
- 400 the payload breaks a rule;
- 403 the goal's assistant has Auto off. That only blocks feedback and new goals. Looking at a card and
  pause, cancel, resume or dropping an instruction always work, so the owner can step in at any time.

The Auto switch is per assistant and lives in the store's agent registry (routes `/resonance/agents*`).
The old brain-wide switch (`/resonance/settings`, `Naota/resonance.json`) can still be read and written
but no longer grants anything.
"""

from __future__ import annotations

import asyncio, hashlib, re  # noqa: E401
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from fastapi import Request
from fastapi.responses import JSONResponse

import goal_host, localefmt, packs, resonance as R, resonance_grants, resonance_store as RS  # noqa: E401
from agent_roster import CORE
from goal_text import markers
from goal_words import say
from routes.goals import build_router as goal_router
from routes.resonance_agents import AgentPage, build_router as agent_router


@dataclass
class ResonanceApiDeps:
    """What main.py hands the routes. Everything is a callable so the store opens lazily."""

    store: Callable[[], Any]  # opens the GoalStore
    brain_key: Callable[[str], str]  # dashboard brain name -> resolved brain folder
    engine_factory: Callable[..., tuple]  # text-only engine used by Resonance
    session_store: Callable[[], Any]  # chat SessionStore, to read the message a goal comes from
    # Assistants of a brain as [{slug, name, provider}], and the path of one assistant's file
    # (None when the slug is not valid or the file is not there).
    agents_meta: Callable[[str], list] = lambda root: []
    agent_file: Callable[[str, str], Any] = lambda root, slug: None
    # Pushes one event to every open tab (ChatRuntime.publish) so they reload the Auto state.
    broadcast: Optional[Callable[[dict], Any]] = None
    # The goal units over `store`, made once by `_units_of`.
    units: Any = None


def _units_of(deps: ResonanceApiDeps):
    if deps.units is None:
        deps.units = goal_host.Units(
            deps.store, _store_exists, engine_factory=lambda *given: deps.engine_factory(*given)
        )
    return deps.units


_MESSAGE_REF = re.compile(r'msg:([^:]+):([0-9]+)')


def _split_message_ref(ref) -> Optional[tuple]:
    """(session, message id) of a stored message reference, or None."""
    found = _MESSAGE_REF.fullmatch(str(ref or ''))
    return (found[1], int(found[2])) if found else None


class _PageApp:
    """What the Auto page's addresses ask of the app (see routes/resonance_agents.py)."""

    pick = staticmethod(say)

    def __init__(self, deps: ResonanceApiDeps):
        self.deps = deps

    def find_brain(self, raw):
        return _brain_scope(self.deps, raw or 'brain')[0] or ''

    def _listed(self, brain):
        # The model named here is the provider the assistant really runs on; the page shows only that.
        rows = self.deps.agents_meta(brain) or []
        return [dict(row, model=row.get('provider') or '-') for row in rows]

    def read_agents(self, brain):
        return [row for row in self._listed(brain) if row['slug'] != CORE]

    def read_core(self, brain):
        return next(row for row in self._listed(brain) if row['slug'] == CORE)

    @staticmethod
    def main_model():
        return '', ''

    @staticmethod
    def provider_of(model, _row):
        return '' if model == '-' else model

    @staticmethod
    def provider_label(provider):
        return provider

    @staticmethod
    def tool_support(provider):
        return resonance_grants.engine_caps(provider)

    @staticmethod
    def packs_of(brain):
        import pack_content_glue

        return pack_content_glue.content().placed_agents(brain)

    @staticmethod
    def pack_names(pack_id):
        """The pack's name in both languages, read from its manifest: a pack that is switched off has no
        name in the list of installed ones, yet its assistants may be waiting for an answer."""
        folder = packs.PACKS_DIR / pack_id
        if folder.resolve().parent != packs.PACKS_DIR.resolve():
            return pack_id, pack_id
        manifest = next((p for p in (folder / name for name in packs.MANIFEST_TEN) if p.is_file()), None)
        if manifest is None:
            return pack_id, pack_id
        names = packs._ngon_ngu((packs._doc_file(manifest) or {}).get('name'), pack_id)
        shown = packs._chon(names, 'vi') or pack_id
        return shown, names.get('en') or shown

    def load_session(self, session_id):
        row = self.deps.session_store().get_session(session_id)
        if not row:
            return None
        channel = str(row.get('channel') or '')
        return {
            'id': session_id,
            'brain': self.deps.brain_key(row.get('brain') or ''),
            'slug': channel[len('agent:') :] if channel.startswith('agent:') else '',
            'opened_at': row.get('created_at') or 0,
        }

    def goal_card(self, goal_id, brain):
        return _units_of(self.deps).service.cards.get(brain, goal_id)

    def broadcast(self, packet):
        return self.deps.broadcast(packet) if self.deps.broadcast else None


def _agent_routes(deps: ResonanceApiDeps):
    units = _units_of(deps)
    return agent_router(AgentPage(units.registry, units.sessions, _PageApp(deps)))


def _add(app, router, *paths) -> None:
    """Put the named addresses of a router at the end of the app's table, in the router's own order."""
    app.router.routes.extend(route for route in router.routes if route.path in paths)


async def packs_changed(brain: str, agents_meta: Callable[[str], list]) -> tuple:
    """(lost, returned) after a Store pack changed the assistant files of `brain`."""
    units = goal_host.server_units()
    page = AgentPage(units.registry, units.sessions, _PageApp(ResonanceApiDeps(
        store=units.db, brain_key=str, engine_factory=lambda *given: (None, {}),
        session_store=lambda: None, agents_meta=agents_meta)))
    return await agent_router(page).packs_changed(brain)


def register(app, deps: ResonanceApiDeps):
    """The old brain switch, then the goal card: open goals, one goal, feedback, commands, goal requests."""
    _add(app, _agent_routes(deps), '/resonance/settings')
    # main.py's guards let only the owner reach these addresses.
    app.router.routes.extend(
        goal_router(
            _units_of(deps).service,
            lambda raw: _brain_scope(deps, raw or 'brain')[0],
            lambda request: 'owner:owner',
        ).routes
    )


def register_agents(app, deps: ResonanceApiDeps):
    """The assistants of the Auto page. main.py calls this after its last route, so the older routes in
    tests/python/route_table.json keep their order."""
    _add(app, _agent_routes(deps), '/resonance/agents', '/resonance/agents/toggle',
         '/resonance/agents/confirm', '/goals/{goal_id}/assign')


_TRUE_WORDS = frozenset({'1', 'true', 'on', 'yes'})

_BRAIN_MISSING = ('Không tìm thấy brain', 'Brain not found')
_GOAL_MISSING = ('Không có mục tiêu này trong brain', 'No such goal in this brain')
_ASSISTANT_MISSING = ('Không có trợ lý này trong brain', 'No such assistant in this brain')
_NONE_REGISTERED = ('Chưa có trợ lý nào đăng ký', 'No registered assistant')
_SESSION_MISSING = ('Không có phiên này trong brain', 'No such session in this brain')
_BAD_MESSAGE_REF = (
    'message_ref phải có dạng msg:<phiên>:<id>',
    'message_ref must be msg:<session>:<id>',
)


def _err(code: int, vi: str, en: str, **extra) -> JSONResponse:
    payload = {'ok': False, 'error': localefmt.chu(vi, en)}
    payload.update(extra)
    return JSONResponse(payload, status_code=code)


def _truthy(value) -> bool:
    return str(value).strip().lower() in _TRUE_WORDS


def _owner_of(root: str):
    return RS.Principal('owner', 'owner', root)


def _brain_scope(deps: ResonanceApiDeps, brain: str):
    """(brain folder, owner principal) for a dashboard brain name, or (None, None) if it is not a folder."""
    folder = deps.brain_key(brain or '')
    if folder and Path(folder).is_dir():
        return folder, _owner_of(folder)
    return None, None


async def _announce_agents(deps: ResonanceApiDeps) -> None:
    """Tell every tab that an assistant's Auto state changed. Best effort: a failed push must not
    turn the owner's command into an error."""
    if deps.broadcast is None:
        return
    try:
        await deps.broadcast({'type': 'resonance_agents'})
    except Exception:  # noqa: BLE001
        pass


async def _body(request: Request) -> dict:
    """JSON body, or the form fields; {} when the body cannot be read or is not an object."""
    try:
        if 'application/json' not in request.headers.get('content-type', ''):
            form = await request.form()
            return {name: form.get(name) for name in form.keys()}
        parsed = await request.json()
    except Exception:  # noqa: BLE001
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _store_exists() -> bool:
    """Read routes must not create the database just to answer "nothing yet"."""
    from config import STATE_DIR

    return Path(STATE_DIR, 'resonance.sqlite3').is_file()


async def _view(store, principal, goal_id, root):
    """The card of one goal, built off the event loop.

    goal_view queries SQLite and hashes files synchronously; run inline, twenty parallel GETs held a
    5 ms timer back by about 0.7 s. to_thread copies the request context, so the language still applies."""
    return await asyncio.to_thread(store.units.service.cards.get, root, goal_id)


def _auto_off(reason: str) -> JSONResponse:
    return _err(
        403,
        f'Trợ lý chưa bật Auto ({reason})',
        f'The assistant has Auto turned off ({reason})',
        reason=reason,
    )


def _digest(text) -> str:
    return hashlib.sha256(str(text or '').encode('utf-8')).hexdigest()


def register_learning(app, deps: ResonanceApiDeps):
    """Learning routes: the owner's reaction on a notice the host wrote, and an assistant's lessons.

    Registered after main.py's last route, like register_agents. Owner only, through the dashboard's
    auth and CSRF layer; no tool reaches them. A reaction never calls `advance`, never moves the
    schedule and never calls a model."""
    import resonance_learning as L

    def receipt_checker(sessions):
        """A reaction counts only while the notice it points at still reads the same."""

        def still_there(session_id: str, message_id: int, content_sha: str) -> bool:
            receipt = sessions.report_receipt_by_message(session_id, int(message_id))
            return receipt is not None and _digest(receipt.get('content')) == content_sha

        return still_there

    def not_a_notice() -> JSONResponse:
        return _err(
            400,
            'Chỉ phản hồi được trên tin báo của trợ lý',
            'Feedback is only for assistant notices',
        )

    def message_ref_from(args: dict) -> str:
        """The `message_ref` (msg:<session>:<id>) if sent; otherwise it is looked up from what the
        card block of the notice carries: open session, report key and goal, via the host's receipt
        (no receipt, no notice). The chat page may send an empty session; then the report key and the
        goal are enough."""
        given = str(args.get('message_ref') or '')
        if given:
            return given
        session_id = str(args.get('session_id') or '')
        report_key = str(args.get('report') or '')
        goal_id = str(args.get('goal_id') or '')
        if not report_key or not goal_id:
            return ''
        sessions = deps.session_store()
        if session_id:
            receipt = sessions.report_receipt(session_id, report_key, goal_id)
            return f'msg:{session_id}:{receipt["id"] if receipt else 0}'
        # The page drawing the notice (the Partners page above all) may not know the open session.
        # A report key belongs to one message only, so a single receipt for key and goal is used;
        # brain, role and card block are still checked afterwards.
        matches = sessions.report_receipts_for(report_key, goal_id)
        if len(matches) != 1:
            return ''
        return f'msg:{matches[0]["session_id"]}:{matches[0]["message_id"]}'

    def reaction_source(store, root: str, ref: str):
        """Build what a reaction points at from the host's report receipt.
        Returns (source, None) or (None, error response)."""
        parsed = _split_message_ref(ref)
        if parsed is None:
            return None, _err(400, *_BAD_MESSAGE_REF)
        session_id, message_id = parsed
        sessions = deps.session_store()
        session = sessions.get_session(session_id) or {}
        if not session or deps.brain_key(session.get('brain') or '') != root:
            return None, _err(404, *_SESSION_MISSING)
        receipt = sessions.report_receipt_by_message(session_id, message_id)
        report_key = str((receipt or {}).get('report_key') or '')
        outbox_tag, _, outbox_num = report_key.partition(':')
        if (
            receipt is None
            or receipt.get('role') != 'assistant'
            or outbox_tag != 'outbox'
            or not outbox_num.isdigit()
        ):
            return None, not_a_notice()
        cited = any(
            block.get('report') == report_key and block.get('goal_id') == receipt.get('goal_id')
            for block in markers(receipt.get('content') or '')
        )
        if not cited:
            return None, not_a_notice()
        outbox = store.outbox_row(int(outbox_num))
        if outbox is None or outbox['goal_id'] != receipt.get('goal_id'):
            return None, not_a_notice()
        if outbox['brain_id'] != root:
            return None, _err(404, 'Không có tin này trong brain', 'No such message in this brain')
        sent = outbox.get('payload') or {}
        shown = (sent.get('presentation') or {}).get('detail') or 'full'
        return {
            'session_id': session_id,
            'message_id': message_id,
            'report_key': report_key,
            'goal_id': outbox['goal_id'],
            'revision': int(sent.get('revision') or 0),
            'notice_kind': outbox['kind'],
            'presentation': str(shown),
            'content_sha': _digest(receipt.get('content')),
        }, None

    @app.get('/resonance/reactions')
    async def resonance_reaction_get(
        brain: str = 'brain',
        message_ref: str = '',
        session_id: str = '',
        report: str = '',
        goal_id: str = '',
    ):
        """The owner's current reaction on one notice, so the buttons show the right state."""
        root, owner = _brain_scope(deps, brain)
        if root is None:
            return _err(404, *_BRAIN_MISSING)
        lookup = {
            'message_ref': message_ref,
            'session_id': session_id,
            'report': report,
            'goal_id': goal_id,
        }

        def read():
            if not _store_exists():
                return {'ok': True, 'reaction': None}
            store = deps.store()
            source, problem = reaction_source(store, root, message_ref_from(lookup))
            if problem:
                return problem
            current = store.reaction_of(owner, source['session_id'], source['message_id'])
            return {'ok': True, 'reaction': current, 'notice_kind': source['notice_kind']}

        return await asyncio.to_thread(read)

    @app.post('/resonance/reactions')
    async def resonance_reaction(request: Request, brain: str = 'brain'):
        """The owner likes or dislikes (with a reason) ONE notice the host wrote. The value is set
        to what the request says; `nonce` stops a resend from writing twice."""
        root, owner = _brain_scope(deps, brain)
        if root is None:
            return _err(404, *_BRAIN_MISSING)
        if not _store_exists():
            return _err(404, *_NONE_REGISTERED)
        payload = await _body(request)

        def write():
            store = deps.store()
            source, problem = reaction_source(store, root, message_ref_from(payload))
            if problem:
                return problem
            try:
                saved = store.record_reaction(
                    owner,
                    source,
                    str(payload.get('value') or ''),
                    str(payload.get('reason') or ''),
                    str(payload.get('nonce') or ''),
                    alive=receipt_checker(deps.session_store()),
                )
            except RS.ScopeError:
                return _err(404, *_GOAL_MISSING)
            except RS.AgentStateError as exc:
                return _err(
                    409,
                    f'Trợ lý của tin này không còn: {exc}',
                    f'The assistant of this notice is gone: {exc}',
                )
            except R.GoalRejected as exc:
                return _err(400, f'Chưa ghi được: {exc}', f'Not recorded: {exc}')
            except PermissionError as exc:
                return _err(403, str(exc), str(exc))
            return {'ok': True, **saved}

        return await asyncio.to_thread(write)

    def lesson_preview(store, owner, lesson: dict) -> Optional[dict]:
        """For a presentation-lane proposal: the old and new wording of the SAME notice, rendered
        from fixed templates (no model call)."""
        if lesson.get('lane') != 'presentation':
            return None
        if lesson.get('key') != 'notice_detail':
            return {'kind': 'ping', 'from': lesson.get('from_value'), 'to': lesson.get('to_value')}
        evidence = (lesson.get('evidence') or {}).get('reactions') or []
        for ref in evidence:
            try:
                reaction_id = int(str(ref).split(':', 1)[1].split('@', 1)[0])
            except (IndexError, ValueError):
                continue
            reaction = store.reaction_row(owner, reaction_id)
            if not reaction:
                continue
            outbox = store.outbox_row(int(str(reaction['report_key']).split(':', 1)[1]))
            goal = store.get(owner, reaction['goal_id'])
            if outbox is None or goal is None:
                continue
            kind, sent = outbox['kind'], outbox['payload']
            say_it = _units_of(deps).notices.compose
            return {
                'kind': 'detail',
                'notice_kind': kind,
                'old': say_it(goal.id, kind, sent, lesson.get('from_value') or 'full'),
                'new': say_it(goal.id, kind, sent, lesson.get('to_value') or 'full'),
            }
        return None

    def presentation_of(store, root: str, agent_key: str) -> dict:
        merged = dict(L.default_presentation())
        merged.update(store.presentation(root, agent_key))
        return merged

    @app.get('/resonance/lessons')
    async def resonance_lessons(brain: str = 'brain', agent_key: str = ''):
        """One assistant's lessons: proposals (with a preview), active ones, a short history and the
        last 30 days of feedback."""
        root, owner = _brain_scope(deps, brain)
        if root is None:
            return _err(404, *_BRAIN_MISSING)

        def read():
            if not agent_key or not _store_exists():
                return {
                    'ok': True,
                    'lessons': [],
                    'stats': {},
                    'presentation': L.default_presentation(),
                }
            store = deps.store()
            if store.agent_by_key(root, agent_key) is None:
                return _err(404, *_ASSISTANT_MISSING)
            found = store.agent_lessons(
                owner, agent_key, alive=receipt_checker(deps.session_store())
            )
            for lesson in found['lessons']:
                if lesson['status'] == 'proposed':
                    lesson['preview'] = lesson_preview(store, owner, lesson)
                if lesson['lane'] == 'method':
                    # Translated labels for the method and the goal's understanding, so the
                    # Lessons section never shows a raw code.
                    goal = store.get(owner, lesson['goal_id'])
                    lesson['to_label'] = R._t(*R._method_label(lesson['to_value']))
                    lesson['goal_label'] = (goal.understanding if goal else '') or ''
            return {'ok': True, **found, 'presentation': presentation_of(store, root, agent_key)}

        return await asyncio.to_thread(read)

    @app.post('/resonance/lessons/{lesson_id}/decision')
    async def resonance_lesson_decision(lesson_id: str, request: Request, brain: str = 'brain'):
        """The owner applies (presentation lane), skips or withdraws a lesson. A state clash or a
        changed underlying setting answers 409 with the lesson as it is now, so the page can redraw
        (Skip becomes Withdraw once the trial was applied, for instance)."""
        root, owner = _brain_scope(deps, brain)
        if root is None:
            return _err(404, *_BRAIN_MISSING)
        if not _store_exists():
            return _err(404, 'Không có bài học này', 'No such lesson')
        payload = await _body(request)

        def decide():
            store = deps.store()
            seen_at = payload.get('expected_updated_at')
            try:
                # Applying re-checks the deadline and how many evidence notices are still alive
                # inside the same transaction.
                outcome = store.lesson_decide(
                    owner,
                    lesson_id,
                    str(payload.get('action') or ''),
                    str(payload.get('expected_status') or '') or None,
                    None if seen_at in (None, '') else float(seen_at),
                    alive=receipt_checker(deps.session_store()),
                )
            except RS.ScopeError:
                return _err(404, 'Không có bài học này trong brain', 'No such lesson in this brain')
            except R.GoalRejected as exc:
                return _err(400, str(exc), str(exc))
            except PermissionError as exc:
                return _err(403, str(exc), str(exc))
            except (TypeError, ValueError):
                return _err(400, 'expected_updated_at không hợp lệ', 'Invalid expected_updated_at')
            if not outcome.get('ok'):
                return _err(
                    409,
                    'Bài học đã đổi, xem lại',
                    'The lesson changed, please review',
                    lesson=outcome.get('lesson'),
                    conflict=outcome.get('conflict'),
                )
            lesson = outcome['lesson']
            return {
                'ok': True,
                'lesson': lesson,
                'presentation': presentation_of(store, root, lesson['agent_key']),
            }

        return await asyncio.to_thread(decide)


def register_a4(app, deps: ResonanceApiDeps):
    """Draft preview route. Registered after every older route; the route table only grows at the end."""

    @app.get('/goals/{goal_id}/drafts/{submission_id}')
    async def goal_draft(goal_id: str, submission_id: str, brain: str = 'brain'):
        """Read-only preview of ONE submission of a goal (a draft waiting for the owner's go-ahead).
        The bytes come from the draft file the host wrote inside the goal's work area and must match
        the sha in the ledger; no other file is ever read."""
        root, owner = _brain_scope(deps, brain)
        if root is None:
            return _err(404, *_BRAIN_MISSING)
        store = deps.store()

        def load():
            goal = store.get(owner, goal_id)
            entry = store.submission(owner, submission_id)
            if goal is None or entry is None or entry['goal_id'] != goal_id:
                return None
            draft = Path(str(entry.get('draft_ref') or ''))
            try:
                draft.resolve().relative_to(Path(goal.output_root).resolve())
                raw = draft.read_bytes()
            except Exception:  # noqa: BLE001
                return None
            if R._sha(raw) != entry['sha256']:
                return None
            return {
                'submission_id': entry['id'],
                'sha256': entry['sha256'],
                'status': entry['status'],
                'content': raw.decode('utf-8', errors='replace'),
            }

        preview = await asyncio.to_thread(load)
        if preview is None:
            return _err(404, 'Không có bản nháp này', 'No such draft')
        return {'ok': True, **preview}


def register_a5(app, deps: ResonanceApiDeps):
    """Working-pair and review routes. Registered after every older route (table only grows at the end)."""

    _add(app, _agent_routes(deps), '/resonance/agents/reviewer')

    @app.post('/goals/{goal_id}/reviewer/enable')
    async def goal_reviewer_enable(goal_id: str, request: Request, brain: str = 'brain'):
        """For cards still open from a release with fixed reviewers. No goal has one any more, so this
        always answers 409 with the fresh card and switches nobody on."""
        root, owner = _brain_scope(deps, brain)
        if root is None:
            return _err(404, *_BRAIN_MISSING)
        goal = await _view(deps.store(), owner, goal_id, root) if _store_exists() else None
        if goal is None:
            return _err(404, 'Không có mục tiêu này', 'No such goal')
        return _err(
            409,
            'Người review trên thẻ không còn là người review của mục tiêu',
            "The reviewer on this card is no longer the goal's reviewer",
            goal=goal,
        )
