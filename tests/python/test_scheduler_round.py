"""One real round of the 30-second heartbeat (main._scheduler_round) reaches every part it owns.

    python tests/run.py scheduler_round

A name that no longer exists, or an early return, at the top of the round used to stop loops, reminders and
the Tasks board at once while the server still looked healthy: the failure was one line in the log. Here the
round runs for real, only the work at the far end is replaced by counters. No network, no model.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import asyncio
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOM = Path(tempfile.mkdtemp(prefix='naota-round-')).resolve()
for variable, folder in (('NAOTA_STATE_DIR', 'state'), ('BRAINS_DIR', 'brains')):
    (ROOM / folder).mkdir()
    os.environ[variable] = str(ROOM / folder)

import main  # noqa: E402

# (owner, attribute): the far end of each part. What lies between the round and it runs unchanged.
PARTS = [
    (main.loop_feature, 'tick'),
    (main.learn_feature, 'curator_tick'),
    (main.tasks_feature, 'tick'),
    (main.reminders_feature, 'tick'),
    (main.my_tasks_feature, 'tick'),
    (main._KEEPWARM, 'tick'),
    (main.chatbot_reply_policy_review, 'tick'),
    (main, '_resonance_tick'),
    (main, '_pulse_tick'),
    (main, '_auto_learning_tick'),
    (main, '_auto_background_tick'),
    (main, '_agent_picks_tick'),
    (main.scheduler_glue, 'budget_tick'),
    (main, '_tick_backup'),
    (main, '_tick_media_gc'),
    (main, '_tick_purge_trash'),
    (main.compliance_routes, 'tick'),
]


def run_round(broken=()):
    """Counts per part after one round, and what the round logged. Parts in `broken` raise."""
    counts, log = {}, io.StringIO()

    def counter(name):
        async def part(*_args, **_kwargs):
            counts[name] = counts.get(name, 0) + 1
            if name in broken:
                raise RuntimeError('broken on purpose')

        return part

    async def one_round():
        await main._scheduler_round()
        await asyncio.gather(*(asyncio.all_tasks() - {asyncio.current_task()}))

    def sweep():
        counts['main._ops_index_sweep'] = counts.get('main._ops_index_sweep', 0) + 1

    with contextlib.ExitStack() as stack:
        for owner, attribute in PARTS:
            stack.enter_context(mock.patch.object(owner, attribute, counter(label(owner, attribute))))
        stack.enter_context(mock.patch.object(main, '_ops_index_sweep', sweep))
        stack.enter_context(mock.patch.dict(os.environ))
        os.environ.pop('NAOTA_AUTO_BACKGROUND_PAUSED', None)
        stack.enter_context(contextlib.redirect_stderr(log))
        asyncio.run(one_round())
    return counts, log.getvalue()


def label(owner, attribute):
    return f"{getattr(owner, '__name__', type(owner).__name__)}.{attribute}"


EVERY_PART_ONCE = {**{label(*part): 1 for part in PARTS}, 'main._ops_index_sweep': 1}


class OneRound(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        main.cfgmod.update_settings({'schedules_off_here': False})

    def test_every_part_runs_once_and_nothing_is_logged_as_failed(self):
        counts, log = run_round()
        self.assertEqual(counts, EVERY_PART_ONCE)
        self.assertEqual(log, '')

    def test_one_broken_part_does_not_stop_the_others(self):
        counts, log = run_round(broken=(label(main.loop_feature, 'tick'), label(main.scheduler_glue, 'budget_tick')))
        self.assertEqual(counts, EVERY_PART_ONCE)
        self.assertEqual(log.count('broken on purpose'), 2)

    def test_a_machine_that_keeps_no_schedule_skips_only_loops_and_reminders(self):
        main.cfgmod.update_settings({'schedules_off_here': True})
        counts, log = run_round()
        skipped = {label(main.loop_feature, 'tick'), label(main.reminders_feature, 'tick')}
        self.assertEqual(counts, {name: 1 for name in EVERY_PART_ONCE if name not in skipped})
        self.assertEqual(log, '')

    def test_the_heartbeat_repeats_this_round(self):
        seen = []

        async def repeat(pause_s, _label, one_round):
            seen.append((pause_s, one_round))

        with mock.patch.object(main, '_repeat_forever', repeat):
            asyncio.run(main._scheduler_loop())
        self.assertEqual(seen, [(30, main._scheduler_round)])


if __name__ == '__main__':
    unittest.main()
