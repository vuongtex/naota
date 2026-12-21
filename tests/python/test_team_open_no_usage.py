"""Opening a team does not add up its model usage any more (owner, 18/11/2026: the team chat
stayed on "Loading the team's messages..." for a long while).

Run with: python tests/run.py team_open_no_usage -v

The chat draws no message until GET /teams/{id} has answered, and that route used to total every
model call the team had ever made (`quality_usage`). The cost grew with the age of the team, and
the dashboard had already stopped showing those numbers on 17/11/2026. The promises now:

1. GET /teams/{id} answers without calling `team_usage.team_usage` and has no `quality_usage`.
2. GET /teams/{id}/usage still gives the numbers, through the shared cache (many readers, one sum).
3. No dashboard script takes `quality_usage` from the team record.

Everything runs on a fake usage function and a throwaway state folder and brain: no network, no
model.
"""

from _paths import ROOT
import os
import tempfile
from pathlib import Path
from unittest import mock

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-team-open-')
BRAIN = Path(tempfile.mkdtemp(prefix='naota-team-open-brain-'))
(BRAIN / 'agents').mkdir()
for slug in ('lan', 'minh'):
    (BRAIN / 'agents' / f'{slug}.md').write_text(
        f'---\nname: {slug}\nrole: Helper\n---\nStay in scope.\n', encoding='utf-8', newline='\n'
    )

import main  # noqa: E402
import team_api  # noqa: E402
import team_usage  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

failures = []


def check(name, passed, detail=''):
    line = ('ok   ' if passed else 'FAIL ') + name
    if not passed:
        failures.append(name)
        if detail:
            line += f'  {str(detail)[:300]}'
    print(line)


def close_without_running(coro):
    return coro.close() if hasattr(coro, 'close') else None


def drop_notification(*args):
    return None


# No background work and no notifications during the test.
main._TEAM_API.deps.spawn = close_without_running
main._TEAM_API.deps.notify = drop_notification
client = TestClient(main.app, base_url='http://127.0.0.1:8080')
in_brain = f'?brain={BRAIN}'

created = client.post(
    f'/teams{in_brain}',
    json={'name': 'Shop', 'members': ['lan', 'minh'], 'leader_slug': 'lan'},
)
check('a team is created', created.status_code == 200, created.text)
team_id = created.json()['team']['team_id']
team_url = f'/teams/{team_id}{in_brain}'
usage_url = f'/teams/{team_id}/usage{in_brain}'

summed_for = []


def counting_team_usage(asked_team_id):
    """Stand-in for the expensive sum: remembers each call and numbers it."""
    summed_for.append(asked_team_id)
    return {
        'team_id': asked_team_id,
        'attempts': len(summed_for),
        'cost_behavior': 'observe_only',
    }


def reset_usage_cache():
    team_api._usage_cache.clear()
    team_api._usage_flights.clear()


def check_team_open():
    opened = client.get(team_url)
    check('GET /teams/{id} answers', opened.status_code == 200, opened.text)
    check('and adds nothing up: the usage function is never called', summed_for == [], summed_for)
    body = opened.json()
    team = body.get('team', {})
    check('and carries no usage block', 'quality_usage' not in team, list(team)[:40])
    check(
        'the rest of the record is still there (members, queue counts, pinned, typing)',
        body['team'].get('members')
        and 'counts' in body['team']
        and 'pinned' in body
        and 'typing' in body,
        opened.text[:300],
    )
    for repeat in range(3):
        client.get(team_url)
    check('opening it again and again still adds nothing up', summed_for == [], summed_for)


def check_usage_route():
    first = client.get(usage_url)
    check(
        'GET /teams/{id}/usage gives the figures',
        first.status_code == 200 and first.json()['usage']['attempts'] == 1,
        first.text,
    )
    again = client.get(usage_url)
    check(
        "a second read within the cache's time reuses them (added up once)",
        again.status_code == 200
        and again.json()['usage']['attempts'] == 1
        and summed_for == [team_id],
        (again.text, summed_for),
    )


reset_usage_cache()
with mock.patch.object(team_usage, 'team_usage', counting_team_usage):
    check_team_open()
    check_usage_route()

# Source checks: the team route and the dashboard no longer deal in quality_usage.
team_api_code = (Path(ROOT) / 'server' / 'team_api.py').read_text(encoding='utf-8')
check(
    'source: GET /teams/{id} builds its answer without the usage block',
    'view["quality_usage"]' not in team_api_code
    and "'team': team_view, 'typing': typing, 'pinned': pinned" in team_api_code
    and 'team_view = api.view(team)' in team_api_code
    and 'typing = api.teams().active_turns(team_id)' in team_api_code,
)
dashboard_scripts = sorted((Path(ROOT) / 'dashboard').glob('*.js'))
dashboard_js = ''.join(script.read_text(encoding='utf-8') for script in dashboard_scripts)
check(
    'dashboard: no page reads quality_usage from the team record',
    'quality_usage' not in dashboard_js,
)

if failures:
    print(f'\n{len(failures)} FAILED: {failures}')
    raise SystemExit(1)
print('\nALL OK')
