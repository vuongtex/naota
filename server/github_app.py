"""What the GitHub parts ask of the app: settings, brains, chats, teams, working folders, models.

github_hub.GitHubHub takes one HostApp. main.py hands over its globals with bind(); names are read
from there at call time, so a name patched on main is the one used. Without main (a test that loads
only the GitHub modules) settings and folders still work and chats simply have no way to be told.
"""
import asyncio
import hashlib
import re
import sys
from pathlib import Path

import brain_ident
import chat_recall
import child_env
import coding_store
import config
import git_setup
import localefmt
import luot_dang_chay
import routing_book
import secret_redact
import security_log
from github_common import MARK

WEB = 'web:'
EMPTY_LINK = {'source': '', 'token': '', 'refresh_token': '', 'expires_at': 0, 'login': '', 'user_id': 0,
              'missing': [], 'connected_at': 0}
TASK_CHARS = 2000
REVIEWER_ROLE = 'Bạn là người review code độc lập. Chỉ trả về đúng khuôn JSON được yêu cầu.'
_HARMLESS = ('PWD', 'OLDPWD')
_SECRET_NAME = re.compile(r'(^|_)(PWD|PASS|PAT|DSN|CONNECTION_STRING|DATABASE_URL|REDIS_URL|MONGO\w*_URI)$', re.I)
_URL_PASSWORD = re.compile(r'://[^/\s:@]*:[^/\s@]+@')
_main: dict = {}


def bind(namespace: dict) -> None:
    global _main
    _main = namespace


def pick(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def team_of(sid):
    """The team a chat belongs to, or None."""
    try:
        api = _main['_TEAM_API']
        return api.teams().by_session(str(sid)) if api.exists() else None
    except Exception:  # noqa: BLE001 - no team store here, or not a team chat
        return None


def _keep(coro):
    task = asyncio.create_task(coro)
    _main['_PUSH_TASKS'].add(task)
    task.add_done_callback(_main['_PUSH_TASKS'].discard)


async def open_turn(sid, text) -> bool:
    """The chat's next turn, through the opener its socket left behind; it waits until the chat is idle."""
    opener = _main.get('_NOI_TIEP_WEB', {}).get(str(sid))
    if opener is None:
        return False
    _keep(opener(text, 0))
    return True


def _submit_to_team(team, text, key) -> bool:
    if not team or team.get('status') == 'archived':
        return False
    message = 'github:' + hashlib.sha256(str(key).encode()).hexdigest()[:24]
    api = _main['_TEAM_API']
    taken = api.submit(team['team_id'], text, as_job=True, client_msg_id=message,
                                via={'correlation_id': message, 'kenh': 'github'})
    if taken.get('task_id') and taken.get('created'):
        api.kick()
    return bool(taken.get('task_id'))


async def start_turn(sid, text) -> bool:
    """A fix round for whoever works in this chat: its team, or the chat itself."""
    team = await asyncio.to_thread(team_of, sid)
    if team is None:
        return await open_turn(sid, text)
    return await asyncio.to_thread(_submit_to_team, team, text, text)


async def notify(sid, text, good):
    """News for one chat: a system line in a team's thread plus the inbox, or the owner's usual way."""
    app, team = HostApp(), await asyncio.to_thread(team_of, sid)
    if team is None:
        return await app.tell_owner(sid, text, good)
    await asyncio.to_thread(app.group_line, team['team_id'], text)
    await app.inbox(sid, text, good)
    return True, ''


def can_review(provider: str, settings: dict) -> bool:
    """Only engines proven to run without any tool: Claude behind its gate, and the API engines."""
    import aux_engine

    if provider == aux_engine.CLAUDE:
        return bool(aux_engine.availability({'provider': provider}, settings)[0] and aux_engine._co_binary(provider))
    return provider in aux_engine.API_PROVIDERS and bool(aux_engine.availability({'provider': provider}, settings)[0])


class Folders:
    """The working folders ledger (coding_store) in the words of github_desk."""

    @staticmethod
    def add(brain, path, source, repo):
        return coding_store.them_thu_muc(str(path), brain=brain, ten=str(repo).split('/')[-1], nguon=source,
                                         repo=repo)['id']

    @staticmethod
    def remove(_brain, folder):
        return coding_store.bo_thu_muc(folder)

    @staticmethod
    def of_session(_brain, sid):
        return [{'id': f['id'], 'path': f['duong_dan'], 'source': f.get('nguon') or '', 'repo': f.get('repo') or ''}
                for f in coding_store.thu_muc_cua_phien(str(sid))]

    @staticmethod
    def set_session(_brain, sid, ids):
        coding_store.dat_rang_buoc(str(sid), thu_muc_ids=list(ids))

    @staticmethod
    def get_worktree(_brain, sid, folder):
        return coding_store.worktree_thu_muc(str(sid), folder)

    @staticmethod
    def set_worktree(_brain, sid, folder, path, _branch):
        coding_store.dat_worktree_thu_muc(str(sid), folder, str(path))

    @staticmethod
    def clear_worktree(_brain, sid, folder):
        coding_store.dat_worktree_thu_muc(str(sid), folder, '')

    @staticmethod
    def sessions_of(_brain, folder):
        return coding_store.sessions_using(folder)

    @staticmethod
    def forget_session(sid):
        """A worktree that still holds work stays on the ledger, so the folder can be found again."""
        left = coding_store.rang_buoc(str(sid)).get('worktrees') or {}
        if not any(p and Path(p).is_dir() for p in left.values()):
            coding_store.xoa_rang_buoc(str(sid))

    @staticmethod
    def current_branch(path):
        return coding_store.nhanh_hien_tai(str(path))


class HostApp:
    folders = Folders()

    # ---- settings, language, secrets
    @staticmethod
    def load_settings():
        return config.read_settings().get('github') or {}

    @staticmethod
    def save_settings(block):
        config.update_settings({'github': {**EMPTY_LINK, **block}})

    @staticmethod
    def backup_token():
        return str((config.read_settings().get('backup') or {}).get('token') or '').strip()

    @staticmethod
    def has_git():
        return git_setup.available()

    @staticmethod
    def log_security(event, who, detail):
        security_log.log.record(event, ip=who.get('ip', ''), ua=who.get('device', ''), user=who.get('actor', ''),
                            detail=detail, source=who.get('source', ''))

    @staticmethod
    def clean_env(env):
        """For git and for the checks a repository brings: the server's filter, then what still carries a
        password under a name that filter does not know."""
        return {name: value for name, value in child_env.for_mcp(env).items()
                if name.upper() in _HARMLESS or not (_SECRET_NAME.search(name) or (
                    _URL_PASSWORD.search(str(value)) and not name.upper().endswith('_PROXY')))}

    @staticmethod
    def yaml_load(text):
        import fastyaml

        return fastyaml.safe_load(text)

    @staticmethod
    def mask_secrets(text):
        return secret_redact.redact_secrets(text)

    # ---- brains
    @staticmethod
    def same_brain(one, other):
        return brain_ident.same_brain(one, other)

    @staticmethod
    def brain_path(brain):
        root = _main.get('_brain_root')
        return str(root(brain)) if root else brain_ident.canonical(brain) or str(brain)

    brain_dir = brain_path

    # ---- chats and teams
    @staticmethod
    def session(sid):
        store = _main.get('get_store')
        if not store:
            return {}
        store = store()
        row = store.get_session(str(sid)) or {}
        head = (config.read_settings().get('model') or {}).get('main') or {}
        asked = ''
        for message in reversed(store.get_messages(str(sid)) or []):
            if message.get('role') == 'user':
                words = chat_recall.strip_block(str(message.get('content') or '')).strip()
                if words and not words.startswith(MARK):
                    asked = words[:TASK_CHARS]
                    break
        return {'title': row.get('title') or '', 'task': asked, 'brain': row.get('brain') or '',
                'engine': row.get('pinned_provider') or head.get('provider') or '',
                'model': row.get('pinned_model') or head.get('model') or '',
                'busy': luot_dang_chay.has_turn(WEB + str(sid))}

    @staticmethod
    def group_of(sid):
        team = team_of(sid)
        return {'id': team['team_id'], 'active': team.get('status') != 'archived'} if team else None

    @staticmethod
    def group_line(group, text):
        api = _main['_TEAM_API']
        team = api.teams().get(group)
        if team:
            api.room.post(group, 'system', text, meta={'kind': 'github'})

    @staticmethod
    async def inbox(sid, text, good):
        team = await asyncio.to_thread(team_of, sid) or {}
        await _main['_bo_vao_hom_thu'](WEB + str(sid), text, kind='report', label='GitHub', source='github',
                                       quiet=bool(good), brain=team.get('brain_id') or '')

    @staticmethod
    async def tell_owner(sid, text, good):
        send = _main.get('_notify_owner')
        return await send(WEB + str(sid), text, label='GitHub', source='github', quiet=bool(good)) if send else None

    @staticmethod
    async def open_turn(sid, text):
        return await open_turn(sid, text)

    @staticmethod
    def give_group(group, text, key):
        return _submit_to_team(_main['_TEAM_API'].teams().get(group), text, key)

    @staticmethod
    def running_sessions(brain):
        return sorted({t['chat_id'][len(WEB):] for t in luot_dang_chay._turns_on(HostApp.brain_path(brain))
                       if t['chat_id'].startswith(WEB)})

    # ---- models
    @staticmethod
    def model_cards():
        import aux_engine

        settings = config.read_settings()
        cards = settings.get('model') or {}
        behind = routing_book.background(cards)
        order = [behind.get('provider'), *(c for c in routing_book.saved_cards(cards) or [] if isinstance(c, str)),
                 aux_engine.CLAUDE, *aux_engine.API_PROVIDERS]
        out = []
        for provider in dict.fromkeys(filter(None, order)):
            mine = provider == behind.get('provider') and behind.get('model')
            card = behind if mine else routing_book.card(cards, provider)
            toolless = provider == aux_engine.CLAUDE or provider in aux_engine.API_PROVIDERS
            try:
                usable, why = can_review(provider, settings), aux_engine.availability({'provider': provider}, settings)[1]
            except Exception:  # noqa: BLE001 - a card that cannot be judged is not offered
                usable, why = False, ''
            try:
                limited = bool(_main['_provider_def'](provider)) and not _main['_route_ready'](cards, provider)
            except Exception:  # noqa: BLE001 - unknown quota: the turn itself will say
                limited = False
            out.append({'provider': provider, 'label': provider, 'model': card.get('model') or '',
                        'effort': routing_book.level(card.get('reasoning')), 'usable': usable, 'why': str(why or ''),
                        'limited': limited, 'toolless': toolless, 'background': bool(mine)})
        return out

    @staticmethod
    async def ask_model(prompt, engine, model, effort, _empty_folder):
        """One answer of exactly this engine, without tools; refused when tools cannot be taken away.
        The sandbox engine brings its own empty folder."""
        import aux_engine
        import goal_host

        shut = _main['_reply_policy_sandbox_engine'](REVIEWER_ROLE, 'gh-review', cwd_name='gh_review_cwd')
        wanted = {'provider': engine, 'model': model, 'reasoning': effort}
        built = aux_engine.swap(shut, mode='suggest', tag='gh-review', spec=wanted,
                                codex_profile=_main.get('_write_codex_profile'))
        reader, info = goal_host.pick_text_only_link(aux_engine.strip_tools(built, shut), shut, wanted,
                                                     aux_engine._FallbackChain)
        if reader is None:
            raise RuntimeError(str((info or {}).get('blocked') or 'reviewer not available'))
        answer = ''
        async for event in reader.query(prompt):
            if event.get('type') == 'error':
                raise RuntimeError(str(event.get('content') or 'engine error')[:200])
            if event.get('type') == 'final':
                answer = event.get('content') or ''
        return answer


def report(label, error) -> None:
    print(f'[github] {label}: {type(error).__name__}: {error}', file=sys.stderr)
