"""The door to what happens after a chat turn: check, commit, push, pull request, CI, merge."""
import re

import github_repos
from github_common import MARK as FIX_MARKER  # noqa: F401  (part of the door)
from github_words import push_failure


async def after_turn(sid, brain, user_message='') -> None:
    """After every saved turn of a chat and every finished job of a team. Never raises."""
    await github_repos.hub().jobs.turn_saved(sid, brain, user_message)


# ---- the same steps one at a time, for the token guard test
def commit_all(worktree, message) -> str:
    jobs = github_repos.hub().jobs
    return jobs._commit(worktree, [path for _code, path in jobs._changed_paths(worktree)], message)


def push(repo, branch) -> str:
    """Push what is committed in a chat's worktree to `branch`, exactly as the job runner does."""
    jobs = github_repos.hub().jobs
    head = github_repos.git(['rev-parse', 'HEAD'], repo['worktree']).out.strip()
    return jobs._push({'branch': branch, 'pushed_at': 1, 'gate': {}, 'title': '', 'sid': ''}, repo, head)


class _SignInWords:
    @staticmethod
    def search(text):
        return push_failure(text) == 'auth' and re.match('', text)


_AUTH_RE = _SignInWords()
