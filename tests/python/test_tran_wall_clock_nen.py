"""The wall-clock limit on background forks must be large enough for REAL background jobs, and
it must be adjustable without a code change.

Run it with: python tests/run.py tran_wall_clock

What went wrong: the 07:05 schedule went through 11 Meta Ads sections, filled a Google Sheet
and was about to post a summary to Telegram when it was killed at second 300 with "Fork vượt
trần 300s - đã dừng (cap wall-clock nền)". Nothing came back, the Sheet was left half done and
Telegram stayed silent. Three call sites had each hardcoded a limit (reminders 300, workflow
steps 300, Kanban jobs 600), while honest background work may take 30 to 60 minutes.

This limit only exists to catch a fork that never stops; it is not about cost, and a hung fork is
already caught earlier by its idle timeout. So it has to leave room for the longest legitimate
job. The three call sites now ask aux_engine.bg_max_wall_s(), which returns 0 (unlimited) unless
the env var NAOTA_BG_MAX_WALL_S says otherwise.
"""

from _paths import SERVER, main_family_source  # noqa: E402
import os
import re
import sys

ENV_NAME = 'NAOTA_BG_MAX_WALL_S'
CALLERS = {
    'reminders.py': 'reminders and cron',
    'tasks.py': 'Kanban jobs',
    'main.py': 'workflow steps',
}
FIXED_LIMIT = re.compile(r'max_wall_s\s*=\s*\d+')

problems = []


def check(name, cond, detail=''):
    if cond:
        print('ok   ' + name)
    else:
        print('FAIL ' + name + (f'  [{detail}]' if detail else ''))
        problems.append(name)


def with_limit(value, read):
    """Call `read` while the env override holds `value` (None = unset), then clear it again."""
    if value is None:
        os.environ.pop(ENV_NAME, None)
    else:
        os.environ[ENV_NAME] = value
    try:
        return read()
    finally:
        os.environ.pop(ENV_NAME, None)


def check_helper():
    import aux_engine  # noqa: E402

    limit = aux_engine.bg_max_wall_s
    check('with nothing set the limit is 0, meaning unlimited', with_limit(None, limit) == 0)
    check(f'setting {ENV_NAME} moves the limit', with_limit('7200', limit) == 7200)
    for bad in ('abc', '-5', '0', ''):
        check(
            f'the unusable value {bad!r} drops back to the default (unlimited)',
            with_limit(bad, limit) == 0,
        )


def check_kanban_worker():
    # The Kanban worker copies the engine limit: unlimited stays unlimited, and a real limit
    # becomes that limit plus 60 s (with a floor of 900).
    import tasks  # noqa: E402

    worker_limit = tasks.TasksFeature._tran_giay_viec
    check(
        'unlimited engine: the Kanban worker waits with no timeout',
        with_limit(None, worker_limit) is None,
    )
    check(
        'a set limit: the worker waits that limit plus 60',
        with_limit('3600', worker_limit) == 3660.0,
    )


def check_callers_share_helper():
    for file_name, job_kind in CALLERS.items():
        if file_name == 'main.py':
            text = main_family_source()
        else:
            text = (SERVER / file_name).read_text(encoding='utf-8')
        check(
            f'{file_name} ({job_kind}) reads its limit from aux_engine.bg_max_wall_s()',
            'aux_engine.bg_max_wall_s()' in text,
        )
        # Keep the hardcoded numbers from returning. Only a `max_wall_s = <number>` assignment
        # counts; learn.py and the tests have numbers of their own, but they live elsewhere.
        hardcoded = FIXED_LIMIT.findall(text)
        check(
            f'{file_name} has no hardcoded number for max_wall_s (found: {hardcoded})',
            not hardcoded,
        )


check_helper()
check_kanban_worker()
check_callers_share_helper()

print()
if problems:
    print(f'{len(problems)} test HỎNG: ' + ', '.join(problems))
    sys.exit(1)
print('Tất cả test tran_wall_clock_nen đã qua.')
