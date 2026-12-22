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
import asyncio
import inspect
import os
import sys
import tempfile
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
from fastapi.testclient import TestClient  # noqa: E402 - after main, like the other imports

fakes = bench_mod.install_guards(main)
api = main._TEAM_API
sent = []
spawned_jobs = []
_failed = []


async def _record_broadcast(event):
    sent.append(event)


def _ignore_notice(session_id, text):
    return None


# Keep whatever the host would broadcast or schedule, so each test chooses when background work
# actually runs.
main._CHAT_RUNTIME.publish = _record_broadcast
api.deps.spawn = spawned_jobs.append
api.deps.notify = _ignore_notice
c = TestClient(main.app, base_url='http://127.0.0.1:8080')
Q = f'?brain={BR}'


def check(name, cond, extra=''):
    if cond:
        print(f'ok   {name}')
        return
    detail = f'  {str(extra)[:500]}' if extra else ''
    print(f'FAIL {name}{detail}')
    _failed.append(name)


def _take_jobs():
    """Empty the capture list, oldest first. Anything that is not a coroutine is dropped."""
    taken = [job for job in spawned_jobs if inspect.iscoroutine(job)]
    del spawned_jobs[:]
    return taken


async def _await_captured(tolerate, swallowed):
    """Await captured jobs until none are left. Jobs spawned while one runs join the end of the
    list, so they run after the jobs that were already waiting, as in the real event loop."""
    while batch := _take_jobs():
        for position, job in enumerate(batch):
            try:
                await job
            except Exception as error:  # noqa: BLE001
                if not tolerate:
                    # Put back what had not run yet, ahead of anything this job spawned.
                    spawned_jobs[:0] = batch[position + 1 :]
                    raise
                swallowed.append(error)


def drain(tolerate=False):
    """Run each captured background job, plus the jobs they spawn in turn, and then wait for the
    runner's own jobs (at most 50 rounds). With `tolerate`, a job that raises (a send on a
    closed websocket, for instance) is swallowed the way an event loop handles a failed background
    task; the swallowed errors are returned."""
    swallowed = []

    async def settle():
        api.runner()._bind_loop()
        rounds = 0
        while rounds < 50:
            rounds += 1
            await _await_captured(tolerate, swallowed)
            await api.runner().wait_jobs()
            if not spawned_jobs:
                break

    asyncio.run(settle())
    return swallowed


def dispatch():
    """One scheduler pass on the runner, waited for, then everything it queued."""
    runner = api.runner()
    asyncio.run(runner.dispatch_once(wait=True))
    drain()


def new_team(name, members=('lan', 'minh', 'hoa'), leader='lan'):
    """Make a team through the API and raise its daily turn cap. Returns (team, slug -> key)."""
    resp = c.post(
        f'/teams{Q}', json={'name': name, 'members': list(members), 'leader_slug': leader}
    )
    assert resp.status_code == 200, resp.text
    team = resp.json()['team']
    c.post(f'/teams/{team["team_id"]}/caps{Q}', json={'caps': {'daily_turns': 1000}})
    return team, {member['slug']: member['agent_key'] for member in team['members']}


def _drop_spawned():
    """Throw the captured jobs away without running them, for tests that need a job (a scheduler
    wake-up, for example) to stay queued. Closing each coroutine avoids a never-awaited warning."""
    for job in _take_jobs():
        job.close()


def send(team_id, text, mentions=(), as_job=False, cm=None, run=True):
    """Post an owner message through the route. `run=False` drops the background work instead of
    running it, so team work is left queued and no reply has happened yet."""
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
    if run:
        drain()
    else:
        _drop_spawned()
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
    check(
        'không engine thật nào được dựng hay gọi (chốt còn nguyên)',
        guards_ok(),
        (bench_mod.guards_hold(main), len(bench_mod.REAL_ATTEMPTS)),
    )
    print(f'\n{len(_failed)} FAIL' if _failed else '\nOK')
    raise SystemExit(1 if _failed else 0)
