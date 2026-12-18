"""A chatbot below Full access cannot leave AI-run work for later (security,
2026-11-10).

    python tests/run.py chatbot_queue_guard

What was wrong: a dedicated bot at the "can write" level sees naota_schedule,
naota_task and naota_job. The 2026-11-05 fix capped the LEVEL of the work they
queue, but that work then ran as one of the owner's background jobs: outside the
bot's brain, with the tools a bot never gets. A customer's message was enough to
leave the bot's sandbox.

Pinned here: on a chatbot turn below Full access the three tools only list, and
naota_schedule only creates a reminder that says its text (`notify_only`). The
owner's turns and a bot at Full access are unchanged."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-botq-')

import plugins_host  # noqa: E402
import turn_context  # noqa: E402

_breaks = []


def verify(label, predicate, additional=None) -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + ('' if predicate or additional is None else f'  [{additional}]')
    )
    if not predicate:
        _breaks.append(label)


ceiling_cap = plugins_host._cap_job_level


def as_robot(callable_obj):
    round = turn_context.make('telegram', sender_id='u1', chat_id='c1', la_chu=False)
    round['bot_id'] = 'bot_abc'
    cred = turn_context.bind(round)
    try:
        return callable_obj()
    finally:
        turn_context.reset(cred)


def as_owner_fn(callable_obj):
    cred = turn_context.bind(turn_context.make('dashboard', la_chu=True, session_id='s1'))
    try:
        return callable_obj()
    finally:
        turn_context.reset(cred)


CREATE = {
    'op': 'create',
    'name': 'n',
    'prompt': 'write plugins/x/plugin.py',
    'schedule': '1 phút nữa',
}

for level in ('auto', 'suggest'):
    _first, why = as_robot(lambda: ceiling_cap('naota_schedule', dict(CREATE), level))
    verify(f'bot at {level}: an AI-run scheduled job is refused', why.startswith('ERROR'), why)
    _first, why = as_robot(
        lambda: ceiling_cap('naota_schedule', {**CREATE, 'muc_quyen': 'suggest'}, level)
    )
    verify(
        f'bot at {level}: asking for a lighter level does not help', why.startswith('ERROR'), why
    )
    _first, why = as_robot(
        lambda: ceiling_cap(
            'naota_schedule', {'name': 'n', 'prompt': 'p', 'schedule': 'mỗi 5 phút'}, level
        )
    )
    verify(
        f'bot at {level}: op defaults to create, a loop is refused', why.startswith('ERROR'), why
    )
    first, why = as_robot(
        lambda: ceiling_cap('naota_schedule', {**CREATE, 'notify_only': True}, level)
    )
    verify(f'bot at {level}: a reminder that only says its text is allowed', not why, why)
    _first, why = as_robot(
        lambda: ceiling_cap('naota_schedule', {**CREATE, 'notify_only': 'false'}, level)
    )
    verify(
        f"bot at {level}: notify_only as the string 'false' is not a yes",
        why.startswith('ERROR'),
        why,
    )
    for op in ('update', 'cancel'):
        _first, why = as_robot(lambda: ceiling_cap('naota_schedule', {'op': op, 'id': 'r1'}, level))
        verify(f'bot at {level}: naota_schedule {op} is refused', why.startswith('ERROR'), why)
    _first, why = as_robot(lambda: ceiling_cap('naota_schedule', {'op': 'list'}, level))
    verify(f'bot at {level}: naota_schedule list still works', not why, why)
    for op in ('add', 'answer', 'accept', 'fix', 'cancel'):
        _first, why = as_robot(
            lambda: ceiling_cap('naota_task', {'op': op, 'title': 't', 'id': 'k1'}, level)
        )
        verify(f'bot at {level}: naota_task {op} is refused', why.startswith('ERROR'), why)
    _first, why = as_robot(lambda: ceiling_cap('naota_task', {'op': 'list'}, level))
    verify(f'bot at {level}: naota_task list still works', not why, why)
    for op in ('then', 'cancel'):
        _first, why = as_robot(lambda: ceiling_cap('naota_job', {'op': op, 'then': 'do x'}, level))
        verify(f'bot at {level}: naota_job {op} is refused', why.startswith('ERROR'), why)
    first, why = as_robot(lambda: ceiling_cap('naota_web_search', {'q': 'x'}, level))
    verify(
        f'bot at {level}: other tools are untouched', first == {'q': 'x'} and not why, (first, why)
    )

first, why = as_robot(lambda: ceiling_cap('naota_schedule', dict(CREATE), 'full'))
verify(
    'bot at Full access: queueing is unchanged', not why and 'muc_quyen' not in first, (first, why)
)
first, why = as_robot(lambda: ceiling_cap('naota_schedule', dict(CREATE), 'gated'))
verify('a gated Team step keeps its own approval path', not why, why)

first, why = as_owner_fn(lambda: ceiling_cap('naota_schedule', dict(CREATE), 'auto'))
verify(
    'owner turn at auto: still allowed, level capped at auto',
    not why and first.get('muc_quyen') == 'auto',
    (first, why),
)
first, why = as_owner_fn(lambda: ceiling_cap('naota_task', {'op': 'add', 'title': 't'}, 'auto'))
verify(
    'owner turn at auto: naota_task add still allowed',
    not why and first.get('mode') == 'auto',
    (first, why),
)
first, why = ceiling_cap('naota_schedule', dict(CREATE), 'auto')
verify(
    'no turn bound (background loop): old rule only',
    not why and first.get('muc_quyen') == 'auto',
    (first, why),
)

if _breaks:
    print(f'\nFAIL - {len(_breaks)}: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('\nOK - test_chatbot_queue_guard')
