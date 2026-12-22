"""Learning settings survive a round and a damaged file.

A round reads the settings when it starts and wrote its whole copy back when it ended, minutes later:
a switch the owner flipped meanwhile went back by itself. And a settings file that could not be read
was replaced by the defaults on the spot, with learning switched on again.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import asyncio
import json
import tempfile
from pathlib import Path
from unittest import mock

import learn
from test_learn_failed_batch_kept import Chats, GOOD, batch, make, owner_says


def test_switches_flipped_during_a_round_stay(folder):
    folder = Path(folder)
    for reply in (GOOD, '__ERROR__ quota', 'không phải JSON'):
        chats = Chats()
        learner = make(folder, chats, [])
        config = learner.read_config()
        config.update(enabled=True, mode='auto', brains=['brain'])
        learner.write_config(config)
        asyncio.run(owner_says(learner, chats, 1))

        async def owner_changes_settings(brain, prompt, conf, tag='learn', reply=reply):
            now = learner.read_config()
            now.update(enabled=False, mode='suggest', brains=['brain', 'khac'])
            now['capabilities']['wiki'] = False
            learner.write_config(now)
            learn._roll_day(conf)['token_est'] = 777
            return reply

        learner._spawn_readonly = owner_changes_settings
        batch(learner)
        after = learner.read_config()
        assert (after['enabled'], after['mode']) == (False, 'suggest'), reply
        assert after['brains'] == ['brain', 'khac'] and after['capabilities']['wiki'] is False
        assert after['_state']['token_est'] == 777, 'the tokens of the round still count'
        learner._pending.clear()


def test_switch_flipped_during_the_curator_stays(folder):
    learner = make(Path(folder), Chats(), [])

    def meanwhile(brain, root):
        now = learner.read_config()
        now['enabled'], now['curator']['enabled'] = False, False
        learner.write_config(now)
        return 'ok'

    learner._curator_reindex_memory = meanwhile
    asyncio.run(learner.run_curator('brain'))
    after = learner.read_config()
    assert after['enabled'] is False and after['curator']['enabled'] is False
    assert after['curator']['last_run'] > 0 and 'brain' in after['curator']['state']


def test_damaged_settings_are_set_aside(folder):
    learner = make(Path(folder), Chats(), [])
    config = learner.read_config()
    config.update(enabled=False, brains=['brain', 'shop'])
    learner.write_config(config)
    good = learner.config_path.read_text('utf-8')
    learner.config_path.write_text(good[:-40], encoding='utf-8')
    learner.read_config()
    aside = [p for p in Path(folder).iterdir() if p.name.startswith('learn_config.json.damaged-')]
    assert len(aside) == 1 and aside[0].read_text('utf-8') == good[:-40]
    assert json.loads(learner.config_path.read_text('utf-8'))


def test_locked_settings_are_not_replaced(folder):
    learner = make(Path(folder), Chats(), [])
    config = learner.read_config()
    config['enabled'] = False
    learner.write_config(config)
    before = learner.config_path.read_bytes()
    with mock.patch.object(Path, 'read_text', side_effect=PermissionError('in use')):
        learner.read_config()
    assert learner.config_path.read_bytes() == before


if __name__ == '__main__':
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith('test_') and callable(test):
            with tempfile.TemporaryDirectory() as folder:
                try:
                    test(folder)
                    print(f'ok   {name}')
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    print(f'FAIL {name}: {exc!r}')
    raise SystemExit(1 if failed else 0)
