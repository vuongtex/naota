"""schedule_overview.py joined to the real app: loop files, reminder files, settings, the bots.

    python tests/run.py schedule_overview_glue

The machine starts with what release 1.175.0 left on disk: the switch turned off in
settings.json, an outside brain remembered in loop_config.json, a reminder in that brain.
No network.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import asyncio
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOM = Path(tempfile.mkdtemp(prefix='naota-sched-overview-')).resolve()
STATE, BRAINS, OUTSIDE = ROOM / 'state', ROOM / 'brains', ROOM / 'elsewhere' / 'kho-ngoai'

# Written by release 1.175.0 itself: the switch after "do not run here", the loop scheduler's
# list after a reminder was made in a brain outside the shared folder, and that reminder.
SETTINGS_OF_1_175 = '{"schedules_off_here": true}'
LOOP_CONFIG_OF_1_175 = (
    '{"enabled": false, "brain": "brain", "mode": "full", "goal": "business", "custom_goal": "",'
    ' "interval_min": 60, "last_run": 0.0, "last_summary": "", "last_status": "", "brains": ["<OUTSIDE>"]}'
)
REMINDERS_OF_1_175 = (
    '{"reminders": [{"id": "r_eab140fe0a", "text": "pay the rent", "mode": "notify",'
    ' "due_at": 1798063935.1170003, "chat_id": "", "repeat_min": 0, "cron": "", "script": "", "label": "",'
    ' "status": "pending", "muc_quyen": "full", "remember_last": false, "speak": false, "call": false,'
    ' "created_by": "user", "created_at": 1797977535.1170003, "fired_at": 0.0, "result": "", "error": ""}],'
    ' "updated": 1797977535.1170003}'
)
LOOP_FILE = ('---\ntype: loop\nname: Count stock\nslug: count-stock\nenabled: false\ngoal: custom\n'
             'mode: suggest\ninterval_min: 120\n---\n\ncount what is left on the shelf\n')


def put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


put(STATE / 'settings.json', SETTINGS_OF_1_175)
put(STATE / 'loop_config.json', LOOP_CONFIG_OF_1_175.replace('<OUTSIDE>', json.dumps(str(OUTSIDE))[1:-1]))
put(OUTSIDE / 'Naota' / 'reminders.json', REMINDERS_OF_1_175)
put(BRAINS / 'Shop' / 'Naota' / 'loops' / 'count-stock.md', LOOP_FILE)
(BRAINS / 'Quiet' / 'Naota').mkdir(parents=True)
(BRAINS / '.trash').mkdir()
os.environ['NAOTA_STATE_DIR'], os.environ['BRAINS_DIR'] = str(STATE), str(BRAINS)

import main  # noqa: E402
import localefmt  # noqa: E402
import schedule_overview  # noqa: E402
import schedule_overview_glue as glue  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(main.app, base_url='http://127.0.0.1:8080')
main._brain_root('brain')  # the app makes the default brain's folder the first time it is asked for


def same(path) -> str:
    return os.path.normcase(os.path.realpath(path))


def overview(language=''):
    return client.get('/viec/all', cookies={'naota_lang': language} if language else None).json()


def brains_by_folder(page) -> dict:
    return {same(brain['path']): brain for brain in page['brains']}


class Ticks:
    """Stand in for the three schedulers and count which ones a round reaches."""

    def __enter__(self):
        self.seen, self.kept = [], {}
        for name in ('loop_feature', 'reminders_feature', 'my_tasks_feature'):
            feature = getattr(main, name)
            self.kept[name] = feature.tick
            feature.tick = self._recorder(name)
        return self

    def _recorder(self, name):
        async def tick():
            self.seen.append(name)
        return tick

    def __exit__(self, *_):
        for name, tick in self.kept.items():
            getattr(main, name).tick = tick

    def round(self) -> list:
        async def both():
            await main._tick_loops()
            await main._tick_reminders()
            await asyncio.sleep(0)
        self.seen.clear()
        asyncio.run(both())
        return sorted(self.seen)


class Wired(unittest.TestCase):
    def test_1_switch_left_off_by_the_previous_release_still_holds(self):
        self.assertEqual(client.get('/schedules/this-machine').json(), {'ok': True, 'runs': False})
        with Ticks() as ticks:
            self.assertEqual(ticks.round(), ['my_tasks_feature'])  # H5: the owner's own tasks still ring
            self.assertEqual(client.post('/schedules/this-machine', data={'runs': '1'}).json(),
                             {'ok': True, 'runs': True})
            self.assertIs(main.cfgmod.read_settings().get('schedules_off_here'), False)
            self.assertEqual(ticks.round(), ['loop_feature', 'my_tasks_feature', 'reminders_feature'])
            self.assertEqual(client.post('/schedules/this-machine', data={'runs': 'no'}).json(),
                             {'ok': True, 'runs': False})
            self.assertEqual(ticks.round(), ['my_tasks_feature'])
            client.post('/schedules/this-machine', data={'runs': 'on'})

    def test_2_a_request_without_the_field_changes_nothing(self):
        before = client.get('/schedules/this-machine').json()
        self.assertEqual(client.post('/schedules/this-machine', data={}).status_code, 400)
        self.assertEqual(client.get('/schedules/this-machine').json(), before)

    def test_3_every_brain_with_its_own_rows(self):
        page = overview()
        self.assertEqual(sorted(page), ['brains', 'notify', 'running', 'running_slug'])
        self.assertEqual((page['running'], page['running_slug']), (False, ''))
        self.assertEqual(sorted(page['notify']), ['error', 'kenh_ngoai', 'ok', 'thieu_kenh_ngoai', 'warn'])
        self.assertIs(page['notify']['ok'], True)
        brains = brains_by_folder(page)
        shop, quiet = brains[same(BRAINS / 'Shop')], brains[same(BRAINS / 'Quiet')]
        self.assertEqual([loop['slug'] for loop in shop['loops']], ['count-stock'])
        self.assertEqual((shop['loops'][0]['brain_name'], shop['loops'][0]['brain_path']), ('Shop', shop['path']))
        self.assertEqual((quiet['loops'], quiet['reminders']), ([], []))
        self.assertNotIn('.trash', [brain['name'] for brain in page['brains']])
        self.assertEqual(sum(brain['is_default'] for brain in page['brains']), 1)
        default = next(brain for brain in page['brains'] if brain['is_default'])
        self.assertEqual(same(default['path']), same(main._brain_root('brain')))

    def test_4_outside_brain_known_to_the_previous_release_is_shown_and_swept(self):
        far = brains_by_folder(overview())[same(OUTSIDE)]
        self.assertEqual([(row['id'], row['text'], row['status']) for row in far['reminders']],
                         [('r_eab140fe0a', 'pay the rent', 'pending')])
        self.assertEqual(far['reminders'][0]['brain_path'], far['path'])
        self.assertIs(far['is_default'], False)
        swept = [same(folder) for folder in main._background_brains()]
        for folder in (OUTSIDE, BRAINS / 'Shop', BRAINS / 'Quiet', main._brain_root('brain')):
            self.assertEqual(swept.count(same(folder)), 1, folder)
        self.assertNotIn(same(BRAINS / '.trash'), swept)
        kept = [same(folder) for folder in main.cfgmod.read_settings().get('outside_brains') or []]
        self.assertIn(same(OUTSIDE), kept)  # H4: now also remembered by the new code, on this machine

    def test_5_work_created_in_a_new_outside_brain_keeps_it_on_the_list(self):
        fresh = ROOM / 'elsewhere' / 'moi-tinh'
        (fresh / 'Naota').mkdir(parents=True)
        reminders = main.reminders_feature
        reminders._create(str(fresh), 'call the supplier', due_at=main.time.time() + 3600, allow_no_channel=True)
        reminders._create(str(BRAINS / 'Quiet'), 'water the plants', due_at=main.time.time() + 3600,
                          allow_no_channel=True)
        self.assertIn(same(fresh), [same(folder) for folder in main._background_brains()])
        kept = [same(folder) for folder in main.cfgmod.read_settings().get('outside_brains') or []]
        self.assertIn(same(fresh), kept)
        self.assertNotIn(same(BRAINS / 'Quiet'), kept)
        known_to_loops = [same(main._brain_root(name)) for name in main.loop_feature.scheduler_brains()]
        self.assertIn(same(fresh), known_to_loops)  # an older release started later still sweeps it
        brains = brains_by_folder(overview())
        self.assertEqual([row['text'] for row in brains[same(fresh)]['reminders']], ['call the supplier'])
        self.assertEqual([row['text'] for row in brains[same(BRAINS / 'Quiet')]['reminders']], ['water the plants'])
        self.assertEqual(len(brains), len(overview()['brains']))  # one folder, one entry

    def test_6_missing_phone_channels_are_named_in_the_language_of_the_device(self):
        works, gap = main._kenh_con_thieu()
        self.assertFalse(works)
        self.assertIn('Telegram', gap)
        self.assertIn('Zalo', gap)
        vietnamese, english = overview('vi')['notify'], overview('en')['notify']
        self.assertIs(vietnamese['kenh_ngoai'], False)
        self.assertIn('chưa bật', vietnamese['thieu_kenh_ngoai'])
        self.assertIn('not turned on', english['thieu_kenh_ngoai'])
        self.assertEqual((vietnamese['warn'], english['warn']), ('', ''))
        self.assertIs(main._notify_ready()[0], True)  # H6: shown only, nothing is blocked

    def test_7_one_working_channel_is_enough_and_a_failing_bot_is_named(self):
        main.cfgmod.update_settings({'zalo_bot': {'enabled': True, 'token': 't', 'chat_id': 'abc123'}})
        kept = main._ZALO_BOT
        try:
            self.assertEqual(main._kenh_con_thieu(), (True, ''))
            calm = overview('en')['notify']
            self.assertEqual((calm['kenh_ngoai'], calm['thieu_kenh_ngoai'], calm['warn']), (True, '', ''))
            main._ZALO_BOT = SimpleNamespace(status='error', last_error='the service did not answer')
            warned = overview('en')['notify']
            self.assertIn('Zalo', warned['warn'])
            self.assertIn('the service did not answer', warned['warn'])
            self.assertIs(warned['kenh_ngoai'], True)
        finally:
            main._ZALO_BOT = kept
            main.cfgmod.update_settings({'zalo_bot': {'enabled': False, 'token': '', 'chat_id': ''}})

    def test_8_bot_states_as_the_service_expects_them(self):
        bot = SimpleNamespace
        self.assertEqual(glue._bot_error(None), '')
        self.assertEqual(glue._bot_error(bot(status='polling', last_error='')), '')
        self.assertEqual(glue._bot_error(bot(status='conflict', last_error='Conflict: other getUpdates')), 'conflict')
        self.assertEqual(glue._bot_error(bot(status='error', last_error='Unauthorized')), 'revoked')
        self.assertEqual(glue._bot_error(bot(status='error', last_error='Bad Gateway')), 'Bad Gateway')

    def test_9a_a_long_channel_fault_keeps_its_first_160_characters(self):
        said = ' '.join(f'word{n:02d}' for n in range(40))  # 279 characters, no run long enough to be masked
        main.cfgmod.update_settings({'zalo_bot': {'enabled': True, 'token': 't', 'chat_id': 'abc123'}})
        kept = main._ZALO_BOT
        try:
            main._ZALO_BOT = SimpleNamespace(status='error', last_error=said)
            warn = overview('en')['notify']['warn']
            self.assertIn(said[:160], warn)  # what release 1.176.0 showed
            self.assertNotIn(said[:161], warn)
        finally:
            main._ZALO_BOT = kept
            main.cfgmod.update_settings({'zalo_bot': {'enabled': False, 'token': '', 'chat_id': ''}})

    def test_9b_the_savings_page_and_the_page_watcher_ask_the_public_entry(self):
        self.assertFalse(hasattr(glue, 'channel_state'))  # no reach into the inside of the service
        asked, real = [], glue.service.outside_channel
        glue.service.outside_channel = lambda: asked.append(1) or real()
        try:
            for language, words in (('en', 'not turned on'), ('vi', 'chưa bật')):
                marker = localefmt.dat_ngon_ngu_yeu_cau(language)
                try:
                    works, gap = main._kenh_con_thieu()
                finally:
                    localefmt.bo_ngon_ngu_yeu_cau(marker)
                self.assertIs(works, False)
                self.assertIn(words, gap)
                page = overview(language)['notify']  # one rule for both
                self.assertEqual((works, gap), (page['kenh_ngoai'], page['thieu_kenh_ngoai']))
        finally:
            glue.service.outside_channel = real
        self.assertEqual(len(asked), 2)

    def test_9c_a_language_with_no_wording_of_its_own_reads_english(self):
        kept = localefmt.ngon_ngu_giao_dien
        localefmt.ngon_ngu_giao_dien = lambda: 'ja'
        try:
            self.assertEqual(glue._wording({'vi': 'chưa bật', 'en': 'not turned on'}), 'not turned on')
        finally:
            localefmt.ngon_ngu_giao_dien = kept

    def test_9d_a_drive_that_stopped_answering_holds_no_sweep(self):
        far = ROOM / 'elsewhere' / 'o-treo'
        (far / 'Naota').mkdir(parents=True)
        glue.register_outside_brain(str(far))
        self.assertIn(same(far), [same(folder) for folder in main._background_brains()])
        gate, real = threading.Event(), schedule_overview._ident
        schedule_overview._ident = lambda path: (gate.wait() and real(path)) if Path(path) == far else real(path)
        try:
            for _ in range(3):
                started = time.monotonic()
                swept = [same(folder) for folder in main._background_brains()]
                self.assertLess(time.monotonic() - started, 1.0)  # the service would wait 3.2 seconds
                self.assertIn(same(far), swept)  # counted by what was last known of it
                self.assertIn(same(BRAINS / 'Shop'), swept)
        finally:
            schedule_overview._ident = real
            gate.set()

    def test_9e_the_chat_file_check_sees_a_brain_the_moment_it_is_registered(self):
        fresh = ROOM / 'elsewhere' / 'vua-ghi'
        put(fresh / 'Naota' / 'reminders.json', '{"reminders": [], "note": "send bao-gia.pdf"}')
        main._background_brains()  # the service has answered before; no ask waits for the disk any more
        glue.register_outside_brain(str(fresh))
        self.assertTrue(any('bao-gia.pdf' in text for text in main._pending_work_texts()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
