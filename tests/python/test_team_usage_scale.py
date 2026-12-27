"""A team's usage block stays cheap no matter how much the team has worked (customer report
2026-11-13: pages lose their connection after heavy Team use).

    python tests/python/test_team_usage_scale.py

1. `turn_summary.summarize_turns` looks at each event once instead of rescanning all of them for
   every attempt: that cost 59 s for a single open of a team with 3,000 turns. Its sums do not
   depend on the order in which the raw logs were read.
2. `team_api._team_usage_cached`: calls arriving while a team is being added up do not redo the
   same work, and figures that were slow to add up are kept for longer.

Self-contained: NAOTA_STATE_DIR points at a temp dir. No network, no model.
"""

from _paths import SERVER  # noqa: E402,F401
import os, random, tempfile, threading, time
from pathlib import Path
from unittest.mock import patch

SCRATCH = Path(tempfile.mkdtemp(prefix='naota-team-usage-scale-'))
os.environ['NAOTA_STATE_DIR'] = str(SCRATCH / 'state')
os.environ['NAOTA_NO_REAL_TEAM_ENGINE'] = '1'
(SCRATCH / 'state').mkdir(parents=True, exist_ok=True)

import team_api, team_usage, turn_summary  # noqa: E402

failures = []


def check(name, cond, extra=''):
    detail = f'  {str(extra)[:300]}' if extra and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + detail)
    if not cond:
        failures.append(name)


# ------------------------------------------------------------------
# Random team histories
# ------------------------------------------------------------------
def _api_turn(rng, index, execution, events):
    """Several requests without a CLI session; ids repeat sometimes (a corrected request)."""
    for k in range(rng.randint(1, 6)):
        request_id = f'rq_{index}_{rng.randint(0, 3)}' if rng.random() < 0.8 else None
        events.append(
            {
                'provider': 'deepseek',
                'event_kind': 'request',
                'event_id': f'ev_{index}_{k}',
                'request_id': request_id,
                'execution': dict(execution),
                'tokens_known': True,
                'in': 100 + k,
                'out': 10,
                'ts': 1000 + index * 10 + k,
                'day': '2026-11-13',
            }
        )
    if rng.random() < 0.7:
        events.append(
            {
                'provider': 'deepseek',
                'event_kind': 'execution',
                'event_id': f'x_{index}',
                'execution': dict(execution),
                'tokens_known': False,
                'expected_requests': rng.randint(0, 6),
                'status': 'completed',
                'ts': 1000 + index * 10 + 9,
            }
        )


def _cli_turn(rng, index, execution, events, details):
    """One summary on a session that is its own, shared with the previous turn, or ambiguous."""
    shares_previous = rng.random() < 0.15 and index > 0
    session_id = f'sess_{index - 1}' if shares_previous else f'sess_{index}'
    execution.update(cli_session_id=session_id, cli_session_new=rng.random() < 0.8)
    events.append(
        {
            'provider': 'anthropic-cli',
            'event_kind': 'cli_fallback',
            'event_id': f's_{index}',
            'execution': execution,
            'tokens_known': rng.random() < 0.9,
            'in': 900,
            'out': 90,
            'status': 'completed',
            'ts': 1000 + index * 10,
        }
    )
    if rng.random() < 0.6:
        for k in range(rng.randint(1, 4)):
            details.append(
                {
                    'session_id': session_id,
                    'request_id': f'cli_{index}_{k}',
                    'input': 300,
                    'output': 30,
                    'cache_read': 5,
                    'cache_create': 1,
                    'ts': 1000 + index * 10 + k,
                }
            )
    if rng.random() < 0.05:
        details.append({'session_id': session_id, 'ambiguous_session': True})


def random_history(rng, turns):
    events = []
    details = []
    for index in range(turns):
        execution = {
            'team_id': 'tm_1',
            'task_id': f't_{index % 7}',
            'turn_id': f'tu_{index}',
            'execution_id': f'ex_{index}',
            'attempt': 1,
            'role': rng.choice(['work', 'plan', 'leader_reply']),
        }
        if rng.random() < 0.5:
            _api_turn(rng, index, execution, events)
        else:
            _cli_turn(rng, index, execution, events, details)
    rng.shuffle(details)
    return events, details


# ------------------------------------------------------------------
# 1. The order in which raw requests are read does not change the sums
# ------------------------------------------------------------------
stable = 0
for seed in range(60):
    rng = random.Random(seed)
    events, details = random_history(rng, rng.randint(1, 60))
    first = turn_summary.summarize_turns(events, details)
    rng.shuffle(details)
    stable += first == turn_summary.summarize_turns(events, iter(details))
check('60 random team histories add up the same in any order', stable == 60, stable)
check(
    'an event whose execution is null does not break the sums',
    turn_summary.summarize_turns([{'event_kind': 'request', 'event_id': 'a', 'execution': None}])
    is not None,
)

# ------------------------------------------------------------------
# 2. The work no longer grows with the square of the history
# ------------------------------------------------------------------
events, details = random_history(random.Random(7), 1500)
key_lookups = {'n': 0}
real_attempt_of = turn_summary.attempt_of


def counted_attempt_of(event):
    key_lookups['n'] += 1
    return real_attempt_of(event)


with patch.object(turn_summary, 'attempt_of', counted_attempt_of):
    turn_summary.summarize_turns(events, details)
check(
    'one identity lookup per event, not one per event per attempt',
    0 < key_lookups['n'] <= 2 * len(events),
    (key_lookups['n'], len(events)),
)

# ------------------------------------------------------------------
# 3. One call adds a team up at a time; the others reuse its figures
# ------------------------------------------------------------------
computed_for = []
release = threading.Event()


def slow_team_usage(team_id):
    computed_for.append(team_id)
    release.wait(5)
    return {'team_id': team_id, 'n': len(computed_for)}


def run_threads(threads):
    for thread in threads:
        thread.start()


team_api._usage_cache.clear()
team_api._usage_flights.clear()
answers = []
with patch.object(team_usage, 'team_usage', slow_team_usage):
    openers = [
        threading.Thread(target=lambda: answers.append(team_api._team_usage_cached('tm_a')))
        for _ in range(8)
    ]
    run_threads(openers)
    time.sleep(0.3)
    started_while_waiting = len(computed_for)
    release.set()
    for thread in openers:
        thread.join(10)
check(
    '8 opens of the same team at once start ONE computation',
    started_while_waiting == 1 and len(computed_for) == 1,
    computed_for,
)
check(
    'and all 8 get its figures',
    len(answers) == 8 and all(a == {'team_id': 'tm_a', 'n': 1} for a in answers),
    answers[:3],
)

# Figures past their time while a refresh is already running: the last ones come back at once.
with team_api._usage_lock:
    stored_at, cached_value, ttl = team_api._usage_cache['tm_a']
    team_api._usage_cache['tm_a'] = (stored_at - ttl - 1, cached_value, ttl)
release.clear()
computed_for.clear()
with patch.object(team_usage, 'team_usage', slow_team_usage):
    refresher = threading.Thread(target=lambda: team_api._team_usage_cached('tm_a'))
    refresher.start()
    time.sleep(0.2)
    began = time.monotonic()
    served_meanwhile = team_api._team_usage_cached('tm_a')
    waited = time.monotonic() - began
    release.set()
    refresher.join(10)
check(
    'a refresh in flight: another call gets the last figures without waiting',
    waited < 0.15 and served_meanwhile == cached_value,
    (round(waited, 3), served_meanwhile),
)
check('and does not start a second refresh', computed_for == ['tm_a'], computed_for)
with patch.object(team_usage, 'team_usage', slow_team_usage):
    after_refresh = team_api._team_usage_cached('tm_a')
check(
    'after the refresh the new figures are served from the cache',
    after_refresh['n'] == 1 and computed_for == ['tm_a'],
    after_refresh,
)

# A computation that raises must not leave the team marked as busy.
team_api._usage_cache.clear()


def failing_team_usage(team_id):
    raise RuntimeError('boom')


try:
    with patch.object(team_usage, 'team_usage', failing_team_usage):
        team_api._team_usage_cached('tm_b')
    raised = False
except RuntimeError:
    raised = True
check(
    'an error while adding up leaves no call marked as running',
    raised and 'tm_b' not in team_api._usage_flights,
    dict(team_api._usage_flights),
)

# ------------------------------------------------------------------
# 4. Figures that were slow to add up are kept longer
# ------------------------------------------------------------------
check(
    'a quick team is refreshed every 15 s as before',
    team_api._usage_ttl(0.02) == team_api._USAGE_TTL_S == 15.0,
)
check(
    'a team that takes 2 s to add up is refreshed every 40 s',
    team_api._usage_ttl(2.0) == 40.0,
    team_api._usage_ttl(2.0),
)
check(
    'never kept longer than 10 minutes',
    team_api._usage_ttl(3600.0) == team_api._USAGE_TTL_MAX_S == 600.0,
)

print()
if failures:
    print(f'{len(failures)} FAILED: {failures}')
    raise SystemExit(1)
print('ALL OK')
