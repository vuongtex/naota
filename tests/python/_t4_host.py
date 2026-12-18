"""A real host for the T4 tests: `main.app` through TestClient with a temporary state and brain, and
FAKE engines for every call that could reach a model.

The guards against real engines are shared with tools/team_adaptive_bench.py (`install_guards`).
The Resonance engine, the judge engine (`_agent_judge_ask`, guarded by `NAOTA_NO_REAL_JUDGE_ENGINE`
in `Judge`, fakes are marked with `agent_judge.mark_test_fake`), the sweep engine of the tick, the
team-turn engine (`NAOTA_NO_REAL_REVIEW_ENGINE`) and the text-only engine sandbox all raise at
once if something calls them for real.

Not a test file (the name starts with `_`)."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-t4-host-')
os.environ['NAOTA_NO_REAL_JUDGE_ENGINE'] = '1'
os.environ['NAOTA_NO_REAL_REVIEW_ENGINE'] = '1'
os.environ['NAOTA_NO_REAL_TEAM_ENGINE'] = '1'
os.environ['NAOTA_PULSE_TICK_PAUSED'] = '1'
os.environ['NAOTA_RESONANCE_TICK_PAUSED'] = '1'
os.environ.pop('NAOTA_RESONANCE_CALL_CEILING', None)
BRAIN_DIR = Path(tempfile.mkdtemp(prefix='naota-t4-host-brain-'))
(BRAIN_DIR / 'agents').mkdir()
SLUGS = ('lan', 'minh', 'hoa', 'tuan')
for _agent_slug in SLUGS:
    (BRAIN_DIR / 'agents' / f'{_agent_slug}.md').write_text(
        f'---\nname: {_agent_slug.capitalize()}\nrole: Thành viên phụ trách {_agent_slug}\n---\nBạn là {_agent_slug.capitalize()}.\n',
        encoding='utf-8',
        newline='\n',
    )

sys.path.insert(0, str(Path(ROOT) / 'tools'))
import main  # noqa: E402
import team_adaptive_bench as bench_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

fakes = bench_mod.install_guards(main)
team_api = main._TEAM_API
sent_msgs, spawned_jobs = [], []


async def _publish(ev):
    sent_msgs.append(ev)


main._CHAT_RUNTIME.publish = _publish
team_api.deps.spawn = spawned_jobs.append
team_api.deps.notify = lambda session_id, text: None
client = TestClient(main.app, base_url='http://127.0.0.1:8080')
BRAIN_QUERY = f'?brain={BRAIN_DIR}'
fails: list = []


def check(label, passed, extra=''):
    print(
        ('ok   ' if passed else 'FAIL ')
        + label
        + (f'  {str(extra)[:500]}' if extra and not passed else '')
    )
    if not passed:
        fails.append(label)


def drain_jobs(tolerate=False):
    collected_errors = []

    async def go():
        team_api.runner()._bind_loop()
        for _ in range(50):
            while spawned_jobs:
                queued_job = spawned_jobs.pop(0)
                if asyncio.iscoroutine(queued_job):
                    try:
                        await queued_job
                    except Exception as ex:  # noqa: BLE001
                        if not tolerate:
                            raise
                        collected_errors.append(ex)
            await team_api.runner().wait_jobs()
            if not spawned_jobs:
                break

    asyncio.run(go())
    return collected_errors


def dispatch():
    asyncio.run(team_api.runner().dispatch_once(wait=True))
    drain_jobs()


def new_team(label, members=('lan', 'minh', 'hoa'), leader='lan'):
    resp = client.post(
        f'/teams{BRAIN_QUERY}',
        json={'name': label, 'members': list(members), 'leader_slug': leader},
    )
    assert resp.status_code == 200, resp.text
    team = resp.json()['team']
    client.post(f"/teams/{team['team_id']}/caps{BRAIN_QUERY}", json={'caps': {'daily_turns': 1000}})
    return team, {member['slug']: member['agent_key'] for member in team['members']}


def discard_spawned():
    while spawned_jobs:
        queued_job = spawned_jobs.pop(0)
        if asyncio.iscoroutine(queued_job):
            queued_job.close()


def send(team_id, text, mentions=(), as_job=False, cm=None, run=True):
    resp = client.post(
        f'/teams/{team_id}/messages{BRAIN_QUERY}',
        json={
            'text': text,
            'mentions': list(mentions),
            'as_job': as_job,
            'client_msg_id': cm or f'cm-{len(sent_msgs)}-{text[:10]}',
        },
    )
    assert resp.status_code == 200, resp.text
    if run:
        drain_jobs()
    else:
        discard_spawned()
    return resp.json()


def toggle_auto(slug, on):
    resp = client.post(
        f'/resonance/agents/toggle{BRAIN_QUERY}', json={'slug': slug, 'enabled': bool(on)}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def guards_ok():
    return not bench_mod.guards_hold(main) and not bench_mod.REAL_ATTEMPTS


def finish():
    check(
        'không engine thật nào được dựng hay gọi (chốt còn nguyên)',
        guards_ok(),
        (bench_mod.guards_hold(main), len(bench_mod.REAL_ATTEMPTS)),
    )
    if fails:
        print(f'\n{len(fails)} FAIL')
        raise SystemExit(1)
    print('\nOK')
    raise SystemExit(0)
