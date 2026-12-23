"""GET /tasks/bots with bot_jobs.py joined to the real board, a real reminders file and the stats.

    python tests/python/test_bot_job_sources.py
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import json
import logging
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import bot_job_sources
import my_tasks
import task_stats
import work_log
from task_store import TaskStore

logging.disable(logging.CRITICAL)
ZONE = timezone(timedelta(hours=7))
TURN_END = time.time() - 5000  # long enough ago for every finding to be final

# Written by the release this module replaces (1.175.0), for a reminder and a loop it had matched.
MEMORY_OF_1_175 = '{"jobs": {"r:r_chat": "bot_shop", "l:cham-khach": "bot_shop"}}'


class Joined(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        self.shop = Path(room.name, 'shop')
        self.logs = Path(room.name, 'logs')
        (self.shop / 'Naota').mkdir(parents=True)
        self.logs.mkdir()
        self.root = str(self.shop.resolve())
        self.board = TaskStore(Path(room.name, 'board.sqlite3'))
        self.addCleanup(self.board.close)
        self.bots = [
            {'id': 'bot_vu', 'name': 'An', 'icon': 'headset', 'brain': 'shop', 'agent': {'slug': 'vu'}},
            {'id': 'bot_shop', 'name': 'Shop', 'brain': 'shop', 'agent': {'slug': 'ghost'}},
        ]
        self.loops = []
        app = FastAPI()
        self.jobs = bot_job_sources.connect(
            app,
            brain_folder=lambda brain: self.root,
            list_bots=lambda: self.bots,
            log_file=lambda bot: self.logs / f'{bot}.jsonl',
            read_log=self.read_log,
            board=lambda: self.board,
            loops=lambda folder: self.loops,
            owner_tz=lambda: ZONE,
        )
        self.web = TestClient(app)

    def read_log(self, bot):
        lines = (self.logs / f'{bot}.jsonl').read_text(encoding='utf-8').splitlines()
        return [json.loads(line) for line in lines]

    def log(self, bot, *turns):
        text = '\n'.join(json.dumps(turn) for turn in turns)
        (self.logs / f'{bot}.jsonl').write_text(text, encoding='utf-8')

    def remind(self, *rows):
        text = json.dumps({'reminders': list(rows), 'updated': 1.0})
        (self.shop / 'Naota' / 'reminders.json').write_text(text, encoding='utf-8')

    def answer(self, query='?brain=shop'):
        reply = self.web.get('/tasks/bots' + query)
        self.assertEqual(reply.status_code, 200)
        return reply.json()

    def test_the_page_gets_the_bots_and_the_jobs_they_recorded(self):
        self.remind({'id': 'r1', 'bot_id': 'bot_vu', 'created_by': 'naota_schedule', 'created_at': 5.0})
        by_bot = self.board.enqueue(self.root, 'Gom don', 'x', created_by='bot:bot_shop')
        by_owner = self.board.enqueue(self.root, 'Viec chu giao', 'x', created_by='user')
        self.loops = [{'slug': 'soi-don', 'bot_id': 'bot_vu', 'owner_chat': '', 'updated': ''}]
        got = self.answer()
        self.assertIs(got['ok'], True)
        self.assertEqual(
            got['bots'],
            [
                {'id': 'bot_vu', 'name': 'An', 'icon': 'headset', 'agent': 'vu'},
                {'id': 'bot_shop', 'name': 'Shop', 'icon': '', 'agent': 'ghost'},
            ],
        )
        self.assertEqual(
            got['jobs'], {'r:r1': 'bot_vu', 'k:' + by_bot: 'bot_shop', 'l:soi-don': 'bot_vu'}
        )
        self.assertNotIn('k:' + by_owner, got['jobs'])

    def test_a_board_that_did_not_change_is_not_read_again(self):
        reads = []
        read_board = self.board.mirror_tasks

        def counted(*args, **kwargs):
            reads.append(args)
            return read_board(*args, **kwargs)

        self.board.mirror_tasks = counted
        first = self.board.enqueue(self.root, 'Gom don', 'x', created_by='bot:bot_shop')
        self.assertEqual(self.answer()['jobs'], {'k:' + first: 'bot_shop'})
        self.assertEqual(self.answer()['jobs'], {'k:' + first: 'bot_shop'})
        self.assertEqual(len(reads), 1)
        # A new job shows on the very next refresh, with no waiting time.
        second = self.board.enqueue(self.root, 'Soan hang', 'x', created_by='bot:bot_vu')
        self.assertEqual(self.answer()['jobs'], {'k:' + first: 'bot_shop', 'k:' + second: 'bot_vu'})
        self.assertEqual(len(reads), 2)
        self.board.clear_board(self.root)
        self.assertEqual(self.answer()['jobs'], {})
        self.assertEqual(len(reads), 3)

    def test_the_board_reader_keeps_only_what_the_matcher_reads_and_raises_when_it_cannot_read(self):
        made = self.board.enqueue(self.root, 'Gom don', 'noi dung dai', created_by='chat', chat_id='zalo:c1')
        memory = bot_job_sources.BoardMemory()
        rows = memory.jobs(self.board, self.root)
        self.assertEqual([sorted(row) for row in rows], [['chat_id', 'created_at', 'created_by', 'id']])
        self.assertEqual((rows[0]['id'], rows[0]['created_by'], rows[0]['chat_id']), (made, 'chat', 'zalo:c1'))
        rows[0]['id'] = 'changed by the caller'
        self.assertEqual(memory.jobs(self.board, self.root)[0]['id'], made)

        class Unreadable:
            def board_rev(self, root):
                raise OSError('disk gone')

        with self.assertRaises(OSError):
            memory.jobs(Unreadable(), self.root)

    def test_the_address_works_without_a_brain_name(self):
        self.assertEqual([bot['id'] for bot in self.answer('')['bots']], ['bot_vu', 'bot_shop'])

    def test_a_bot_that_names_no_brain_is_not_listed(self):
        self.bots.append({'id': 'bot_lost', 'name': 'Lost', 'brain': '', 'agent': {}})
        self.bots.append({'id': 'bot_none', 'name': 'None'})
        self.assertEqual([bot['id'] for bot in self.answer()['bots']], ['bot_vu', 'bot_shop'])

    def test_an_unmarked_job_goes_to_the_bot_that_was_answering_in_its_chat(self):
        self.log('bot_vu', {'ts': TURN_END, 'chat_id': 'c1', 'dap': 'ok'})
        self.log('bot_shop', {'ts': TURN_END, 'chat_id': 's7', 'dap': 'ok'})
        self.remind(
            {'id': 'r_chat', 'created_by': 'naota_schedule', 'chat_id': 'zalo:s7', 'created_at': TURN_END - 60},
            {'id': 'r_both', 'created_by': 'naota_schedule', 'chat_id': '', 'created_at': TURN_END - 60},
            {'id': 'r_dash', 'created_by': 'dashboard', 'chat_id': 'c1', 'created_at': TURN_END - 60},
        )
        from_chat = self.board.enqueue(self.root, 'Dong bo kho', 'x', created_by='chat', chat_id='zalo:c1')
        with self.board._locked() as db:
            db.execute('UPDATE tasks SET created_at=? WHERE id=?', (TURN_END - 30, from_chat))
            db.commit()
        jobs = self.answer()['jobs']
        self.assertEqual(jobs, {'r:r_chat': 'bot_shop', 'k:' + from_chat: 'bot_vu'})
        saved = json.loads((self.shop / 'Naota' / 'bot-jobs.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['jobs'], jobs)

    def test_what_the_previous_release_remembered_is_still_shown(self):
        (self.shop / 'Naota' / 'bot-jobs.json').write_text(MEMORY_OF_1_175, encoding='utf-8')
        # The logs that proved it have been trimmed since.
        self.remind({'id': 'r_chat', 'created_by': 'naota_schedule', 'chat_id': 'zalo:s7', 'created_at': TURN_END})
        self.loops = [{'slug': 'cham-khach', 'bot_id': '', 'owner_chat': 'zalo:s7', 'updated': '2026-12-10'}]
        self.assertEqual(self.answer()['jobs'], {'r:r_chat': 'bot_shop', 'l:cham-khach': 'bot_shop'})

    def test_a_memory_of_5000_jobs_is_shown_whole_and_still_takes_new_ones(self):
        held = {f'r:old{n}': 'bot_shop' for n in range(5000)}  # release 1.176.0 kept this many
        (self.shop / 'Naota' / 'bot-jobs.json').write_text(json.dumps({'jobs': held}), encoding='utf-8')
        self.log('bot_shop', {'ts': TURN_END, 'chat_id': 's7', 'dap': 'ok'})
        self.remind({'id': 'r_new', 'created_by': 'naota_schedule', 'chat_id': 'zalo:s7', 'created_at': TURN_END - 60})
        wanted = held | {'r:r_new': 'bot_shop'}
        self.assertEqual(self.answer()['jobs'], wanted)
        saved = json.loads((self.shop / 'Naota' / 'bot-jobs.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['jobs'], wanted)  # none of the 5000 pushed out, the new one kept

    def test_a_broken_reminders_file_costs_only_the_reminders(self):
        (self.shop / 'Naota' / 'reminders.json').write_text('{"reminders": [', encoding='utf-8')
        by_bot = self.board.enqueue(self.root, 'Gom don', 'x', created_by='bot:bot_vu')
        got = self.answer()
        self.assertIs(got['ok'], True)
        self.assertEqual(got['jobs'], {'k:' + by_bot: 'bot_vu'})

    def test_readers_raise_instead_of_calling_a_failure_empty(self):
        self.assertEqual(bot_job_sources.saved_reminders(self.shop), [])
        (self.shop / 'Naota' / 'reminders.json').write_text('[1]', encoding='utf-8')
        with self.assertRaises(ValueError):
            bot_job_sources.saved_reminders(self.shop)

        def locked(bot):
            raise PermissionError(bot)

        with self.assertRaises(PermissionError):
            bot_job_sources.reply_turns(locked, self.read_log, 'bot_vu')
        self.assertEqual(
            bot_job_sources.reply_turns(lambda bot: self.logs / 'none.jsonl', self.read_log, 'bot_vu'), []
        )

    def test_the_stats_count_a_bot_job_for_its_assistant_or_for_the_bot(self):
        self.remind(
            {'id': 'r_vu', 'bot_id': 'bot_vu', 'created_by': 'naota_schedule', 'created_at': 5.0},
            {'id': 'r_shop', 'bot_id': 'bot_shop', 'created_by': 'naota_schedule', 'created_at': 5.0},
            {'id': 'r_dash', 'created_by': 'dashboard', 'created_at': 5.0},
        )
        now = time.time()
        for ident, title, ago in (('r_vu', 'Bao cao', 60), ('r_shop', 'Cham khach', 50), ('r_dash', 'Nhac chu', 40)):
            work_log.append(self.root, 'reminder', ident, title, 'ok', mode='task', ts=now - ago)
        own = my_tasks.MyTasks(
            my_tasks.MyTasksDeps(
                brain_root=lambda brain: self.root,
                tz=lambda: ZONE,
                atomic_write_text=lambda path, text: Path(path).write_text(text, encoding='utf-8'),
            )
        )
        stats = task_stats.TaskStats(
            task_stats.TaskStatsDeps(
                brain_root=lambda brain: self.root,
                my_tasks=lambda: own,
                task_store=lambda: self.board,
                tz=lambda: ZONE,
                agent_names=lambda brain: {'vu': 'Tro ly Vu'},
                bot_jobs=self.jobs.report,
            )
        )
        today = datetime.now(ZONE).date().isoformat()
        rows = {row['key']: row for row in stats.compute('shop', today, today)['ai']['agents']}
        self.assertEqual((rows['vu']['n'], rows['vu']['name']), (1, 'Tro ly Vu'))
        self.assertEqual(rows['bot:bot_shop']['name'], 'Shop')
        self.assertEqual(rows['core']['n'], 1)


if __name__ == '__main__':
    unittest.main()
