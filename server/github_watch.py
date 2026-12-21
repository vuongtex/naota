"""The host side of GitHub in chat (github-trong-chat-spec): what github_work needs from the app.

github_work runs the repo work itself (gates, pushes, PR and CI news). This module gives it the
pieces only the app has: where a conversation's news goes (its team thread or the inbox), how a
fix round becomes the chat's next turn or a team job, what a PR says about the chat, and which
engines may cross-review a diff. It also follows each pushed commit from a startup hook.

main.py's names are read through ``host`` at call time (a patched ``main.<name>`` is seen here
too); main hands its globals over in ``configure`` and imports these functions back under their
old names."""
import asyncio
import contextlib
import hashlib
import sys

import aux_engine
import chat_recall
import config as cfgmod
import github_work
import model_routing
import resonance


class MainNames:
    """Attribute view of main.py's globals. Nothing is cached: every access reads the dict again."""

    def __init__(self):
        self.names = {}

    def __getattr__(self, attr):
        table = self.__dict__.get('names') or {}
        if attr not in table:
            raise AttributeError(f'main.py has no {attr!r}')
        return table[attr]


host = MainNames()


def configure(namespace: dict) -> None:
    """Called once by main.py with its own globals()."""
    host.names = namespace


def register(app) -> None:
    """Attach the commit follower to startup, at the place the old hook had."""
    @app.on_event("startup")
    async def _github_watcher():
        await follow_pushed_commits()


def _warn(label, error) -> None:
    print(f'{label}: {type(error).__name__}: {error}', file=sys.stderr)


# ================================================================ news and fix rounds

def team_of(sid: str):
    """The team that owns chat `sid` (a repo can hang on a team chat), or None."""
    with contextlib.suppress(Exception):   # no team store, or not a team chat
        teams = host._TEAM_API
        if teams.exists():
            return teams.teams().by_session(sid)
    return None


async def notify(sid: str, text: str, ok: bool):
    """Deliver GitHub news of a conversation. A team chat gets a system line in its thread (a
    normal message would show up with no sender) plus the inbox; any other chat goes through
    _notify_owner."""
    chat_key = f'{host.WEB_CHAT_PREFIX}{sid}'
    team = await asyncio.to_thread(team_of, sid)
    if team is None:
        return await host._notify_owner(chat_key, text, label='GitHub', source='github',
                                        quiet=bool(ok))
    try:
        post = host._TEAM_API.runner()._post
        await asyncio.to_thread(post, team, text, author_kind='system', meta={'kind': 'github'})
    except Exception as error:  # noqa: BLE001 - the inbox copy below still lands
        _warn('[team github notify]', error)
    await host._bo_vao_hom_thu(chat_key, text, kind='report', label='GitHub', source='github',
                               quiet=bool(ok), brain=team.get('brain_id') or '')
    return True, ''


def _keep_running(coro):
    """`coro` as a task held in _PUSH_TASKS until it is done."""
    held = host._PUSH_TASKS
    task = asyncio.create_task(coro)
    held.add(task)
    task.add_done_callback(held.discard)
    return task


async def start_turn(sid: str, text: str) -> bool:
    """A fix round as the chat's next turn (same worktree, same engine), through the follow-up
    opener the WebSocket handler left in `_NOI_TIEP_WEB`, which waits until the chat is idle.
    False when this process has no opener (after a restart, say), so github_work asks the
    person instead."""
    chat_id = str(sid or '')
    team = await asyncio.to_thread(team_of, chat_id)
    if team is not None:
        return await team_fix(team, text)
    opener = host._NOI_TIEP_WEB.get(chat_id)
    if opener is not None:
        _keep_running(opener(text, 0))
    return opener is not None


async def team_fix(team: dict, text: str) -> bool:
    """A team chat's fix round, given to the team as a job as if the owner had assigned it: the
    leader plans, a member fixes in the same worktree, and the finished job pushes again
    (`_team_job_done`). The round text's hash is the client_msg_id, so a repeat never starts a
    second job. False when no job was taken."""
    if team.get('status') == 'archived':
        return False
    message_id = 'github:' + hashlib.sha256(str(text or '').encode('utf-8')).hexdigest()[:24]
    via = {'correlation_id': message_id, 'kenh': 'github'}
    make_runner = host._TEAM_API.runner

    def submit():
        return make_runner().submit(team['team_id'], text, as_job=True, client_msg_id=message_id,
                                    via=via)

    try:
        taken = await asyncio.to_thread(submit)
    except Exception as error:  # noqa: BLE001 - github_work falls back to asking the person
        _warn('[team github fix]', error)
        return False
    accepted = bool(taken.get('task_id'))
    if accepted and taken.get('created'):
        host._TEAM_API.kick()
    return accepted


def latest_request(store, sid: str) -> str:
    """The newest message the person typed in `sid`, past the fix rounds Naota opened itself."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - an unreadable history has no request
        for message in reversed(store.get_messages(sid) or []):
            if message.get('role') == 'user':
                typed = chat_recall.strip_block(str(message.get('content') or '')).strip()
                if typed and not typed.startswith('[Naota GitHub]'):
                    return typed
    return ''


def session_info(sid: str) -> dict:
    """Chat title, the person's latest request and the engine and model in use, for PRs,
    reviews and metrics. `task` comes from the latest message, not the title, since one chat can
    carry several jobs."""
    store = host.get_store()
    session = store.get_session(sid) or {}
    asked = latest_request(store, sid)
    main_pick = (cfgmod.read_settings().get('model') or {}).get('main') or {}
    engine = session.get('pinned_provider') or main_pick.get('provider') or ''
    model = session.get('pinned_model') or main_pick.get('model') or ''
    return {'title': session.get('title') or '', 'task': asked[:2000], 'engine': engine,
            'model': model}


# ================================================================ cross review

def reviewer_spec(provider: str, settings: dict = None) -> dict:
    """Model and effort for a cross review on `provider`: the background model when that card is
    the background one, otherwise what its Models page card holds. An empty model used to fall
    back to the provider's built-in default, which on Groq was a retired model nobody picked
    (404)."""
    conf = cfgmod.read_settings() if settings is None else settings
    cards = conf.get('model', {}) or {}
    background = model_routing.background_spec(cards)
    if background.get('provider') == provider and background.get('model'):
        model, effort = background['model'], background.get('reasoning')
    else:
        card = model_routing.profile(cards, provider)
        model, effort = card.get('model') or '', card.get('reasoning')
    return {'provider': provider, 'model': model,
            'reasoning': model_routing.level_or_default(effort)}


def reviewer_label(provider: str, model: str = '') -> str:
    """Name for the chat line, such as "groq (openai/gpt-oss-120b)", so the owner knows exactly
    who reviewed."""
    try:
        named = model or reviewer_spec(provider).get('model') or ''
    except Exception:  # noqa: BLE001 - a label never breaks the review
        named = ''
    return f'{provider} ({named})' if named else provider


async def review_ask(prompt: str, provider: str, model: str = '') -> str:
    """Cross review (spec 10): one text-only turn on exactly `provider`, with no tools and in an
    empty folder, like the group-chat judge, since the diff is somebody else's code."""
    sandbox = host._reply_policy_sandbox_engine(
        'Bạn là người review code độc lập. Chỉ trả về đúng khuôn JSON được yêu cầu.',
        'gh-review',
        cwd_name='gh_review_cwd',
    )
    spec = reviewer_spec(provider)
    if model:
        spec['model'] = model   # the chat's own engine reviewing its own work keeps the chat's model
    swapped = aux_engine.swap(sandbox, mode='suggest', tag='gh-review', spec=spec,
                              codex_profile=host._write_codex_profile)
    reviewer, info = resonance.pick_text_only_link(
        aux_engine.strip_tools(swapped, sandbox), sandbox, spec, aux_engine._FallbackChain)
    if reviewer is None:
        raise RuntimeError(str((info or {}).get('reason') or 'reviewer not available'))
    verdict = ''
    async for event in reviewer.query(prompt):
        kind = event.get('type')
        if kind == 'error':
            raise RuntimeError(str(event.get('content') or 'engine error')[:200])
        if kind == 'final':
            verdict = event.get('content', '') or ''
    return verdict


def _out_of_quota(provider: str, cards: dict) -> bool:
    """True when a known card has every key, or its plan, out of quota for now."""
    try:
        return bool(host._provider_def(provider)) and not host._route_ready(cards, provider)
    except Exception:  # noqa: BLE001 - the review turn reports the provider's own error
        return False


def _usable_reviewer(provider: str, conf: dict, cards: dict) -> bool:
    """Whether `provider` can run a text-only review now: available, Claude with its binary or
    an API provider, and not resting out of quota. An unknown quota state counts as usable."""
    try:
        available, _why = aux_engine.availability({'provider': provider}, conf)
    except Exception:
        available = False
    if provider == aux_engine.CLAUDE:
        fits = available and aux_engine._co_binary(provider)
    else:
        fits = available and provider in aux_engine.API_PROVIDERS
    return bool(fits) and not _out_of_quota(provider, cards)


def reviewers() -> list:
    """Providers that can review right now, in Models page order.

    Only Claude (sandboxed behind its tool gate) and API providers (`no_tools`) qualify: Codex,
    Grok and Antigravity keep native shell and file tools, which
    `resonance.pick_text_only_link` refuses for a stranger's diff. Cards resting out of quota
    are skipped too."""
    conf = cfgmod.read_settings()
    cards = conf.get('model', {}) or {}
    try:
        # After the chat's own engine, the background model is the one picked for unattended work.
        order = [model_routing.background_spec(cards)['provider']]
        order += [item for item in (model_routing.stored_order(cards) or []) if isinstance(item, str)]
    except Exception:
        order = []
    order += [aux_engine.CLAUDE, aux_engine.CODEX, *aux_engine.API_PROVIDERS]
    able = []
    for provider in order:
        if provider not in able and _usable_reviewer(provider, conf, cards):
            able.append(provider)
    return able


async def follow_pushed_commits():
    """Follow each pushed commit's CI and PR until they settle (github_work.run_watcher)."""
    host._PUSH_TASKS.add(asyncio.create_task(github_work.run_watcher()))
