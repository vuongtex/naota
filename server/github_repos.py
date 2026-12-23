"""The door to everything GitHub for the rest of the server: one hub per process, built on first use.

The hub and its parts are in github_hub.py and its neighbours; what they need from the app is in
github_app.py. Callers outside those files use only the functions below.
"""
import os
import threading
from pathlib import Path

import config
import github_app
from github_account import options_from_env
from github_common import GitHubError, HubError as RepoError, session_key  # noqa: F401  (part of the door)
from github_git import GitRunner, git_dirs

STATE_DIR = Path(config.STATE_DIR)
NO_HOOKS_DIR = STATE_DIR / 'git-no-hooks'
_hub, _building = None, threading.Lock()


def hub():
    global _hub
    if _hub is None:
        with _building:
            if _hub is None:
                from github_hub import GitHubHub

                _hub = GitHubHub(github_app.HostApp(), str(STATE_DIR), github_app.pick, options_from_env(os.environ))
    return _hub


# ---- the account
def token() -> str:
    return hub().account.token()


def client():
    """The API of the connected account."""
    if not token():
        raise RepoError(github_app.pick('Chưa nối GitHub. Vào trang Kết nối để nối.',
                                        'GitHub is not connected. Connect it on the Connections page.'), 'auth')
    return hub().api


def connect(value: str, who=None) -> dict:
    return hub().account.connect(value, who=who)


def disconnect(who=None) -> dict:
    return hub().account.disconnect(who)


def status() -> dict:
    return hub().account.status()


# ---- repositories of a chat. `root` is the brain's folder; the hub finds it by itself.
def session_repos(sid, brain='') -> list:
    return hub().desk.session_repos(sid, brain)


def attach(sid, brain, _root, names) -> list:
    return hub().desk.set_all(brain, sid, names)


def detach(sid, name, brain='', force=False) -> bool:
    return hub().desk.detach(brain, sid, name, force)


def set_base(sid, brain, name, branch) -> list:
    return hub().desk.change_base(brain, sid, name, branch)


def ensure_clone(brain, _root, name) -> dict:
    return hub().desk.download(brain, name)


def find(brain, name):
    return hub().desk.entry(brain, name)


def session_branch(sid) -> str:
    return f'naota/{session_key(sid)}'


def prepare(brain, _root, names) -> list:
    return hub().desk.prepare(brain, names)


def seeded(sid) -> list:
    return hub().desk.seeded(sid)


def seed_session(sid, brain, _root, names) -> dict:
    return hub().desk.seed(brain, sid, names)


def prompt_block(sid, brain='') -> str:
    return hub().brief(sid, brain)


def forget_session(sid) -> list:
    """The chat is gone: jobs and clean worktrees go, a worktree with work in it stays on disk."""
    return hub().chat_deleted('', sid)


# ---- git, as the token guard test drives it
def _runner() -> GitRunner:
    ours = hub()
    return GitRunner(str(STATE_DIR), lambda: token(), github_app.pick, ours.app.clean_env, ours.book.by_git_dir,
                     ours.app.has_git)


def git(args, cwd, auth=False):
    run = _runner()
    return (run.with_token if auth else run.plain)(str(cwd), list(args))


def trusted_origin(folder) -> str:
    """The address the token may go to from here; "" outside a repository Naota downloaded."""
    try:
        entry = hub().book.by_git_dir(git_dirs(str(folder))[1])
    except OSError:
        return ''
    return str((entry or {}).get('clone_url') or '')


def git_env() -> dict:
    """What a plain git command gets: no secret of the server, no token."""
    return _runner()._env([])


def auth_env(folder, _url='') -> dict:
    """What a git command with the token gets in this folder."""
    return _runner().token_env(str(folder))


async def close() -> None:
    """The server is going down: stop following and close files."""
    global _hub
    ours, _hub = _hub, None
    if ours:
        await ours.stop()
