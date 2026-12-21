"""The pre-push gate in chat honours the saved "Check commands" whichever way the brain is named.

Run with: python tests/run.py github_checks_brain_alias      (no network, no git)

What went wrong: the dashboard saved the repo record under the brain folder ("/brains/Brain
Default"), but a chat turn passed the alias "brain" to `github_work.after_turn`. Since
`github_repos.find` compared the two as plain strings it found nothing, and the gate went back to
the commands it read from CI. That same mismatch left the GitHub card on the Connections page
(`local_view` -> `list_local`) empty. On top of that the CI commands ignored `working-directory`,
so a repo keeping its app in a subfolder ran `npm ci` at the root and always failed; saved
commands were how people got around it.

What this file locks in:
  1. find / list_local / local_view, asked with the alias, see a record saved under the folder,
     and the reverse
  2. the alias never matches the folder of a different brain (no merging into the default one)
  3. gate_repo called with the alias runs the SAVED commands
  4. a CI command starts in the step's working-directory, otherwise the job's defaults.run,
     otherwise the workflow's
  5. a working-directory holding an expression stays with CI; on Windows the prefix is `cd /d`
"""

from _paths import ROOT
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-gh-alias-')
brains_dir = Path(tempfile.mkdtemp(prefix='naota-gh-alias-brains-'))
os.environ['BRAINS_DIR'] = str(brains_dir)

import brain_ident  # noqa: E402
import github_gate  # noqa: E402
import github_repos  # noqa: E402
import github_work  # noqa: E402

failures = []

SAVED_CHECKS = [
    {'name': 'install web', 'run': 'cd web && npm ci'},
    {'name': 'test web', 'run': 'cd web && npm test'},
]
FILES_TO_SCAN = (
    'server/github_gate.py',
    'server/github_repos.py',
    'tests/python/test_github_checks_brain_alias.py',
)


def check(label, passed, detail=''):
    suffix = '' if passed or not detail else '  ' + str(detail)[:400]
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failures.append(label)


def save_repo(repo_id, brain, full_name, clone, folder_id, **more):
    github_repos._put(
        {
            'id': repo_id,
            'brain': brain,
            'full_name': full_name,
            'path': str(brains_dir / clone),
            'folder_id': folder_id,
            'default_branch': 'main',
            **more,
        }
    )


def id_found(brain, full_name):
    hit = github_repos.find(brain, full_name) or {}
    return hit.get('id')


def ids_listed(brain):
    return [entry['id'] for entry in github_repos.list_local(brain)]


default_brain = brains_dir / 'Brain Default'
shop_brain = brains_dir / 'Shop'
default_brain.mkdir(parents=True)
shop_brain.mkdir(parents=True)
brain_ident.set_default_dir(lambda: default_brain)

save_repo('r1', str(default_brain), 'owner/app', 'clone', 'f1', checks=SAVED_CHECKS)
save_repo('r2', str(shop_brain), 'owner/shop', 'clone2', 'f2')

# 1. The same brain under two names.
check(
    '1. find by alias sees a record stored under the folder',
    id_found('brain', 'owner/app') == 'r1',
)
check('1. find by folder still works', id_found(str(default_brain), 'owner/app') == 'r1')
check(
    '1. list_local by alias lists it',
    ids_listed('brain') == ['r1'],
    github_repos.list_local('brain'),
)
card_names = [view['full_name'] for view in github_repos.local_view('brain')]
check('1. the GitHub card (local_view) lists it', card_names == ['owner/app'])
save_repo('r3', 'brain', 'owner/lib', 'clone3', 'f3')
check(
    '1. and the reverse: a record stored under the alias is found by folder',
    id_found(str(default_brain), 'owner/lib') == 'r3',
)

# 2. Different brains stay apart.
check(
    "2. another brain's repo is not found by the alias",
    github_repos.find('brain', 'owner/shop') is None,
)
check('2. nor is it listed under the alias', 'r2' not in ids_listed('brain'))
check(
    '2. an unknown folder matches nothing',
    github_repos.find(str(brains_dir / 'gone'), 'owner/app') is None,
)

# 3. The gate is handed the saved commands.
seen_by_gate = {}


def fake_gate(worktree, base, checks=None, **kwargs):
    seen_by_gate['checks'] = checks
    return {'ok': True}


with (
    patch.object(github_work, 'fingerprint', lambda worktree: 'fp-1'),
    patch.object(github_work, '_has_work', lambda repo: True),
    patch.object(github_gate, 'run_gate', fake_gate),
):
    scratch = tempfile.mkdtemp(prefix='naota-gh-alias-wt-')
    github_work.gate_repo(
        'sid-1',
        'brain',
        {'full_name': 'owner/app', 'worktree': scratch, 'repo_id': 'r1'},
        force=True,
    )
check(
    '3. the gate ran the saved commands',
    seen_by_gate.get('checks') == SAVED_CHECKS,
    seen_by_gate.get('checks'),
)


# 4. working-directory resolution. The workflow is written as JSON, which any YAML reader
# accepts, so the layers of defaults are easy to see as plain dicts.
def sample_workflow(runner='ubuntu-latest'):
    web_steps = [
        {'run': 'npm ci'},
        {'name': 'lint docs', 'working-directory': 'docs site', 'run': 'npm run lint'},
        {'name': 'multi', 'run': 'npm test\nnpm run build\n'},
    ]
    api_steps = [
        {'run': 'pytest'},
        {'name': 'root', 'working-directory': '.', 'run': 'make check'},
        {
            'name': 'from CI only',
            'working-directory': '${{ github.workspace }}/x',
            'run': 'echo x',
        },
    ]
    workflow = {
        'on': ['push', 'pull_request'],
        'defaults': {'run': {'working-directory': 'app'}},
        'jobs': {
            'web': {
                'runs-on': runner,
                'defaults': {'run': {'working-directory': 'web'}},
                'steps': web_steps,
            },
            'api': {'runs-on': runner, 'steps': api_steps},
        },
    }
    return json.dumps(workflow, indent=2)


def runs_by_name(text, host):
    return {cmd['name']: cmd['run'] for cmd in github_gate.commands_from_workflow(text, host=host)}


on_linux = runs_by_name(sample_workflow(), 'linux')
linux_expectations = (
    ('4. the job defaults.run.working-directory applies', 'npm ci', 'cd web && npm ci'),
    (
        "4. a step's own working-directory wins, and is quoted",
        'lint docs',
        "cd 'docs site' && npm run lint",
    ),
    (
        '4. a multi-line step begins with its own cd line',
        'multi',
        'cd web\nnpm test\nnpm run build',
    ),
    ('4. the workflow defaults.run applies when the job has none', 'pytest', 'cd app && pytest'),
    ("4. working-directory '.' runs at the root", 'root', 'make check'),
)
for label, step, command in linux_expectations:
    check(label, on_linux.get(step) == command, on_linux)

# 5. Expressions, Windows, and a step with no directory at all.
check(
    '5. an expression in working-directory is left to CI',
    'from CI only' not in on_linux,
    on_linux,
)
on_windows = runs_by_name(sample_workflow('windows-latest'), 'windows')
check('5. Windows uses cd /d', on_windows.get('npm ci') == 'cd /d "web" && npm ci', on_windows)
plain = github_gate.commands_from_workflow(
    'on: [push]\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: make\n',
    host='linux',
)
check(
    '5. without working-directory the command is untouched',
    [cmd['run'] for cmd in plain] == ['make'],
    plain,
)

for rel_path in FILES_TO_SCAN:
    body = (ROOT / rel_path).read_text(encoding='utf-8')
    check(
        f'{rel_path} contains no long dash',
        chr(0x2014) not in body and chr(0x2013) not in body,
    )

if failures:
    raise SystemExit(f'{len(failures)} check(s) failed: {failures}')
print('all ok')
