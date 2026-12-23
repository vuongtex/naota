"""The real host the T4 tests talk to: `main.app` behind a TestClient, on a temp state folder and
a temp brain, with FAKE engines in every place a model could be called.

The guards against real engines are the ones from tools/team_adaptive_bench.py
(`install_guards`), and each raises at once when something actually uses it: the Resonance
engine, the judge engine (`_agent_judge_ask`, which `Judge` blocks through
`NAOTA_NO_REAL_JUDGE_ENGINE`; fakes are tagged with `agent_judge.mark_test_fake`), the sweep
engine of the tick, the team-turn engine (`NAOTA_NO_REAL_REVIEW_ENGINE`) and the text-only engine
sandbox.

The underscore in the file name marks a helper module; it is not a test by itself.
"""

from _paths import ROOT  # noqa: F401 - also puts server/ on sys.path and sets the temp folder
import os
import sys
import tempfile
import time
from pathlib import Path

# main reads these when it is imported, so they have to be set first.
os.environ.update(
    {
        'NAOTA_STATE_DIR': tempfile.mkdtemp(prefix='naota-t4-host-'),
        'NAOTA_NO_REAL_JUDGE_ENGINE': '1',
        'NAOTA_NO_REAL_REVIEW_ENGINE': '1',
        'NAOTA_NO_REAL_TEAM_ENGINE': '1',
        'NAOTA_PULSE_TICK_PAUSED': '1',
        'NAOTA_RESONANCE_TICK_PAUSED': '1',
    }
)
os.environ.pop('NAOTA_RESONANCE_CALL_CEILING', None)

BR = Path(tempfile.mkdtemp(prefix='naota-t4-host-brain-'))
SLUGS = ('lan', 'minh', 'hoa', 'tuan')


def _write_agent_profiles(brain: Path) -> None:
    agents_dir = brain / 'agents'
    agents_dir.mkdir()
    for slug in SLUGS:
        title = slug.capitalize()
        text = f'---\nname: {title}\nrole: Thành viên phụ trách {slug}\n---\nBạn là {title}.\n'
        (agents_dir / f'{slug}.md').write_text(text, encoding='utf-8', newline='\n')


_write_agent_profiles(BR)

sys.path.insert(0, str(Path(ROOT) / 'tools'))
import main  # noqa: E402 - only once the environment above is in place
import team_adaptive_bench as bench_mod  # noqa: E402
from _team_harness import LiveHost  # noqa: E402 - after main, like the other imports

fakes = bench_mod.install_guards(main)
api = main._TEAM_API
room = api.room
sent = []
started_jobs = []  # ids of the jobs the scheduler took, in order
_failed = []
_problems = []  # what background work of the team side raised
_held = [False]  # while set, no job is taken and no reply starts


async def _record_broadcast(event):
    sent.append(event)


async def _claim_unless_held(claim=room.jobs.claim_ready):
    if not _held[0]:
        await claim()


def _launch_unless_held(*args, launch=room.replies.launch, **kwargs):
    if not _held[0]:
        launch(*args, **kwargs)


def _start_and_note(task, start=room.jobs.start):
    started_jobs.append(task['id'])
    return start(task)


def _watch(unit, name):
    """Note what background tasks raise, besides the log line the unit writes itself."""
    ended = getattr(unit, name)

    def noted(task):
        ended(task)
        if not task.cancelled() and task.exception():
            _problems.append(task.exception())

    setattr(unit, name, noted)


# What the host broadcasts is kept; the owner's inbox and phone stay out of it.
main._CHAT_RUNTIME.publish = _record_broadcast
api.deps.letter = api.deps.phone = None
room.jobs.claim_ready = _claim_unless_held
room.replies.launch = _launch_unless_held
room.jobs.start = _start_and_note
_watch(api.main, '_finished')
_watch(room.kit, '_ended')
host = LiveHost(main, fakes.team_engine_for)
host.__enter__()
c = host.client
Q = f'?brain={BR}'


def check(name, cond, extra=''):
    if cond:
        print(f'ok   {name}')
        return
    detail = f'  {str(extra)[:500]}' if extra else ''
    print(f'FAIL {name}{detail}')
    _failed.append(name)


def _settle(timeout_s=60):
    """Wait until the team side is still. Jobs held back by `send(run=False)` do not count."""
    end, quiet = time.time() + timeout_s, 0
    while quiet < 4:
        assert time.time() < end, 'team work does not come to an end'
        busy = room.replies._all or room.jobs.runs or api.main._running
        if not busy and not _held[0]:
            assert host.idle(timeout_s), 'team work does not come to an end'
            busy = api.main._running
        quiet = 0 if busy else quiet + 1
        time.sleep(0.02)


def drain(tolerate=False):
    """Wait for everything the last requests started. An error of background work is raised here; with
    `tolerate` (a send on a closed websocket, for instance) the errors are returned instead."""
    _settle()
    problems = _problems[:]
    del _problems[:]
    if problems and not tolerate:
        raise problems[0]
    return problems


def dispatch():
    """Let the scheduler take every waiting job, also those held back, and see the work to its end.
    Returns the ids of the jobs it took."""
    _held[0] = False
    before = len(started_jobs)
    api.kick()
    drain()
    return started_jobs[before:]


def new_team(name, members=('lan', 'minh', 'hoa'), leader='lan'):
    """Make a team through the API and raise its daily turn cap. Returns (team, slug -> key)."""
    resp = c.post(
        f'/teams{Q}', json={'name': name, 'members': list(members), 'leader_slug': leader}
    )
    assert resp.status_code == 200, resp.text
    team = resp.json()['team']
    c.post(f'/teams/{team["team_id"]}/caps{Q}', json={'caps': {'daily_turns': 1000}})
    return team, {member['slug']: member['agent_key'] for member in team['members']}


def send(team_id, text, mentions=(), as_job=False, cm=None, run=True):
    """Post an owner message through the route and wait for what follows. With `run=False` team work is
    left queued, until the next `dispatch()` or `send()`, and no reply is written to this message."""
    _held[0] = not run
    resp = c.post(
        f'/teams/{team_id}/messages{Q}',
        json={
            'text': text,
            'mentions': list(mentions),
            'as_job': as_job,
            'client_msg_id': cm or f'cm-{len(sent)}-{text[:10]}',
        },
    )
    assert resp.status_code == 200, resp.text
    drain()
    return resp.json()


def toggle_auto(slug, on):
    resp = c.post(f'/resonance/agents/toggle{Q}', json={'slug': slug, 'enabled': bool(on)})
    assert resp.status_code == 200, resp.text
    return resp.json()


def guards_ok():
    """True when the guards are intact AND nothing ever tried to build a real engine (each
    attempt is counted)."""
    return not bench_mod.guards_hold(main) and not bench_mod.REAL_ATTEMPTS


def finish():
    host.__exit__(None, None, None)
    check(
        'không engine thật nào được dựng hay gọi (chốt còn nguyên)',
        guards_ok(),
        (bench_mod.guards_hold(main), len(bench_mod.REAL_ATTEMPTS)),
    )
    print(f'\n{len(_failed)} FAIL' if _failed else '\nOK')
    raise SystemExit(1 if _failed else 0)
