"""Đo thời gian API của các route nhóm chat team (spec team-chat-design mục 12.5, 17; ca TC38).

    python tools/team_perf_bench.py                  # 50 teams, 5,000 messages, 20 calls per route
    python tools/team_perf_bench.py --out ket-qua.json --teams 50 --messages 5000 --runs 20

Builds a THROWAWAY state (a fresh folder, real data untouched) with a temporary brain holding two assistants, then
calls the real routes of ``main.app`` through TestClient (in process, no network). It times the SERVER SIDE of each
call and prints the median and p95 together with details of the machine. No model is called and no orchestration
loop runs. Numbers from a local machine are NOT VPS numbers (spec 17): conclusions about a VPS need a separate run
there, approved by the project owner.

Rendering the chat in a browser is measured elsewhere (see team-chat-t4); this script covers the API only."""

from __future__ import annotations

import os
import pathlib
import platform
import sys
from argparse import ArgumentParser
from json import dumps
from statistics import median
from tempfile import mkdtemp
from time import perf_counter

REPO = pathlib.Path(__file__).resolve().parents[1]
_ASSISTANTS = {'lan': 'Lan', 'minh': 'Minh'}
_NOTE = 'Thời gian phía server qua TestClient trong tiến trình; KHÔNG phải số đo VPS, KHÔNG gồm thời gian trình duyệt.'
# What each timed route is called in the report, and its path under /teams/<id> plus extra query.
_TEAM_ROUTES = (
    ('GET /teams/{id}', '', ''),
    ('GET /teams/{id}/queue', '/queue', ''),
    ('GET /teams/{id}/messages (trang đầu 30)', '/messages', ''),
    ('GET /teams/{id}/messages (200)', '/messages', '&limit=200'),
    ('GET /teams/{id}/search', '/search', '&q=doanh%20thu%20ke%20hoach'),
    ('GET /teams/{id}/turns', '/turns', ''),
)


def _options(argv):
    cli = ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument('--teams', type=int, default=50)
    cli.add_argument(
        '--messages', type=int, default=5000, help='tổng số tin, chia đều cho các nhóm'
    )
    cli.add_argument('--runs', type=int, default=20)
    cli.add_argument('--out', default='')
    return cli.parse_args(argv)


def _scratch_brain() -> pathlib.Path:
    """A temporary state folder (set as NAOTA_STATE_DIR) and a brain with two assistants; returns the brain."""
    workdir = pathlib.Path(mkdtemp(prefix='naota-team-bench-'))
    state_dir = workdir / 'state'
    os.environ['NAOTA_STATE_DIR'] = str(state_dir)
    state_dir.mkdir()
    brain = workdir / 'brain'
    (brain / 'agents').mkdir(parents=True)
    for slug, name in _ASSISTANTS.items():
        (brain / 'agents' / f'{slug}.md').write_text(
            f'---\nname: {name}\nrole: Thành viên\n---\nBạn là {name}.\n',
            encoding='utf-8',
            newline='\n',
        )
    return brain


def _owner_message(number: int) -> dict:
    return {'author_kind': 'owner', 'author_ref': '', 'client_msg_id': f'b{number}'}


def _seed(client, store, query: str, teams: int, per_team: int):
    """Create the teams and fill each with alternating owner and assistant messages; returns (team, session) ids."""
    assistant_message = {'author_kind': 'agent', 'author_ref': 'x', 'client_msg_id': None}
    created = []
    for index in range(teams):
        payload = {'name': f'Nhóm {index:02d}', 'members': list(_ASSISTANTS), 'leader_slug': 'lan'}
        made = client.post(f'/teams{query}', json=payload).json()['team']
        created.append((made['team_id'], made['session_id']))
    for team_id, session_id in created:
        for number in range(per_team):
            # even numbers are the owner speaking, odd ones an assistant
            owner_turn = not number % 2
            store.append_team_message(
                session_id,
                'user' if owner_turn else 'assistant',
                f'Tin {number} của nhóm {team_id}: doanh thu, kế hoạch, việc cần làm số {number}',
                **(_owner_message(number) if owner_turn else assistant_message),
            )
    return created


def _time_route(client, label: str, url: str, runs: int) -> dict:
    client.get(url)  # warm-up call, not counted
    elapsed_ms = []
    for _ in range(runs):
        before = perf_counter()
        answer = client.get(url)
        elapsed_ms.append((perf_counter() - before) * 1000)
        assert answer.status_code == 200, (label, answer.status_code, answer.text[:200])
    elapsed_ms.sort()
    p95 = elapsed_ms[max(0, int(len(elapsed_ms) * 0.95) - 1)]
    return {'median_ms': round(median(elapsed_ms), 2), 'p95_ms': round(p95, 2), 'runs': runs}


def _machine() -> dict:
    facts = (platform.platform(), platform.python_version(), platform.processor(), os.cpu_count())
    return dict(zip(('platform', 'python', 'processor', 'cpu_count'), facts))


def _load_app():
    """Import the server only now, after NAOTA_STATE_DIR points at the scratch state."""
    sys.path.insert(0, str(REPO / 'server'))
    import main as server  # noqa: E402
    from fastapi.testclient import TestClient  # noqa: E402

    # no background work: a spawned coroutine is closed instead of run
    server._TEAM_API.deps.spawn = lambda coro: coro.close() if hasattr(coro, 'close') else None
    return server, TestClient(server.app, base_url='http://127.0.0.1:8080')


def main(argv=None) -> int:
    options = _options(argv)
    query = f'?brain={_scratch_brain()}'
    server, client = _load_app()

    seed_began = perf_counter()
    per_team = max(1, options.messages // max(1, options.teams))
    created = _seed(client, server.get_store(), query, options.teams, per_team)
    seed_seconds = perf_counter() - seed_began
    middle_team = created[len(created) // 2][0]

    prefix = f'/teams/{middle_team}'
    urls = {'GET /teams': f'/teams{query}'}
    for label, path, extra in _TEAM_ROUTES:
        urls[label] = f'{prefix}{path}{query}{extra}'
    timings = {}
    for label, url in urls.items():
        timings[label] = _time_route(client, label, url, options.runs)
    opening = client.get(f'{prefix}/messages{query}').json()
    dataset = {
        'teams': options.teams,
        'messages_total': per_team * options.teams,
        'messages_per_team': per_team,
    }
    rendered = dumps(
        {
            'kind': 'api_server_side_local',
            'note': _NOTE,
            'machine': _machine(),
            'dataset': dataset,
            'seed_seconds': round(seed_seconds, 2),
            'open_team_loads': {
                'messages': len(opening['messages']),
                'has_more': opening['has_more'],
            },
            'routes': timings,
        },
        ensure_ascii=False,
        indent=2,
    )
    print(rendered)
    if options.out:
        pathlib.Path(options.out).write_text(rendered + '\n', encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
