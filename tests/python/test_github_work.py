"""github_work.after_turn: what happens right after a chat turn ends.

Run with: python tests/run.py github_work
(offline: a local fake GitHub and bare repos; git and bash must be installed)

Phase G2 contract: a turn that changed an attached repo triggers the quality gate and the verdict
lands in that chat; a turn that changed nothing triggers nothing; a red check is reported red; a
chat without attached repos pays no cost whatsoever.
"""

import _paths  # noqa: F401
import asyncio
import os
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-ghw-')
with suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

from _fake_github import FakeGitHub, GOOD_TOKEN  # noqa: E402

github_double = FakeGitHub()
os.environ['NAOTA_GITHUB_API'] = github_double.url

import github_repos  # noqa: E402
import github_work  # noqa: E402

failed_checks = []

REPO = 'acme/app'
CHECK_COMMAND = 'bash check.sh'
# The check script passes only once src/a.py says a = 2.
REPO_FILES = {
    'README.md': 'app\n',
    'src/a.py': 'a = 1\n',
    'check.sh': "grep -q 'a = 2' src/a.py\n",
}
posted = []  # one (session id, text, passed) tuple per verdict sent to a chat


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failed_checks.append(label)


async def capture_verdict(session_id, text, passed):
    posted.append((session_id, text, passed))


def run_after_turn(session='chat'):
    return asyncio.run(github_work.after_turn(session, brain_dir))


def set_a(value):
    (worktree / 'src/a.py').write_text(f'a = {value}\n', encoding='utf-8')


def custom_checks_on():
    return github_repos.get_checks(brain_dir, REPO)['custom']


def chat_prompt():
    return github_repos.prompt_block('chat', brain_dir)


github_work.configure(notify=capture_verdict)
brain_dir = tempfile.mkdtemp(prefix='brain-')
github_double.add_repo(REPO, files=REPO_FILES)
github_repos.connect(GOOD_TOKEN)
worktree = Path(github_repos.attach('chat', brain_dir, brain_dir, [REPO])['repos'][0]['worktree'])
github_repos.set_checks(brain_dir, REPO, [{'run': CHECK_COMMAND}])

check('no gate runs after a turn that changed nothing', run_after_turn() == [] and posted == [])

set_a(3)
gated = run_after_turn()
check(
    'the changed repo is gated when the turn ends',
    len(gated) == 1 and gated[0]['full_name'] == REPO,
)
check(
    'criterion 5: a failing check comes back as a failure',
    gated[0]['ok'] is False and posted[-1][2] is False,
)
target_chat, verdict_text, _ = posted[-1]
check(
    'the chat message names both the repo and the failing command',
    target_chat == 'chat' and REPO in verdict_text and CHECK_COMMAND in verdict_text,
)
posted_so_far = len(posted)
check(
    'an unchanged state is never gated a second time',
    run_after_turn() == [] and len(posted) == posted_so_far,
)

# A restart wipes the record of what was already gated, so this red state is gated once more.
# A fix was already asked for, so no new turn starts, and the row must not stay "running" (that
# kept the chat icon pulsing orange with no end).
github_work._last_gate.clear()
run_after_turn()
check(
    'a red state gated again after its fix was requested is not left running',
    github_work.st().get('chat', REPO)['exec'] == 'stuck',
)

set_a(2)
gated = run_after_turn()
check(
    'once fixed, the gate passes',
    gated and gated[0]['ok'] is True and posted[-1][2] is True,
)
check('a chat with no repos attached does nothing', run_after_turn('other-chat') == [])
check('saved checks win over suggested ones', custom_checks_on() is True)
github_repos.set_checks(brain_dir, REPO, None)
check('clearing the checks returns to the suggestions', custom_checks_on() is False)

before_agents_file = chat_prompt()
check(
    'the prompt demands a reproducing test and bans skipping tests',
    'TÁI HIỆN' in before_agents_file and 'KHÔNG bỏ qua' in before_agents_file,
)
(worktree / 'AGENTS.md').write_text('Always run make lint.\n', encoding='utf-8')
check(
    "spec 7.1: the repo's AGENTS.md is part of every engine's prompt",
    'Always run make lint.' in chat_prompt(),
)

github_double.close()
if failed_checks:
    print(f'\nFAIL {len(failed_checks)} test: ' + ', '.join(failed_checks))
    sys.exit(1)
print('\nTẤT CẢ PASS')
