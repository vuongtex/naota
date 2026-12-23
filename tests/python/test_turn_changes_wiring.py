"""turn_changes inside the real app: a web turn, the readers of its block, and blocks already stored
in customers' chats. The unit's own rules are in test_turn_changes.py.

    python tests/run.py turn_changes_wiring      (no model, no network)
"""

from _paths import ROOT  # noqa: F401
import asyncio
import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-turn-changes-')

import channel_context  # noqa: E402
import improvement_loops  # noqa: E402
import localefmt  # noqa: E402
import main  # noqa: E402
import memory_control  # noqa: E402
from routes import web_chat  # noqa: E402

OPEN = '<!-- NAOTA_DOI: '
# Written by the release before turn_changes (1.176.0); a customer's stored chats keep such lines for good.
STORED = json.loads((ROOT / 'tests/fixtures/turn_change_blocks.json').read_text(encoding='utf-8'))
store = main.get_store()


class Turn(unittest.TestCase):
    def setUp(self):
        self.brain = Path(tempfile.mkdtemp(prefix='tiệm bánh ')).resolve()
        self.sid = store.create_session(brain=str(self.brain), engine='cli', model='x')
        self.chat = f'web:{self.sid}'
        self.put('agents/lan.md', '---\nname: Lan\n---\nx')
        self.reminders([])

    def put(self, rel, text):
        target = self.brain / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')

    def reminders(self, rows):
        self.put('Naota/reminders.json', json.dumps({'reminders': rows}, ensure_ascii=False))

    def reminder(self, rid, label, chat=''):
        return {'id': rid, 'status': 'pending', 'label': label, 'chat_id': chat, 'created_at': time.time()}

    def turn(self, work, agent_chat=False):
        """Run `work` between the two real halves of a web turn; the stored lines about changes."""
        turn = SimpleNamespace(sid=self.sid, brain=str(self.brain), store=store, answer='Vâng.', trace=[],
                               agent_chat=agent_chat, tag='test', mem_before=None, caps_before=None)
        asyncio.run(web_chat._turn_take_snapshots(turn))
        self.assertTrue(turn.caps_before)
        work()
        before = len(store.get_messages(self.sid))
        asyncio.run(web_chat._turn_receipts(turn))
        return [m['content'] for m in store.get_messages(self.sid)[before:] if OPEN in m['content']]

    def rows(self, line):
        block = line[line.index(OPEN):]
        self.assertTrue(improvement_loops.is_receipt_block(block))
        return json.loads(block[len(OPEN):block.index('-->')])

    def test_a_turn_stores_the_line_and_the_block(self):
        def work():
            self.reminders([self.reminder('r_1', 'Gọi xưởng --> gấp', self.chat)])
            self.put('skills/viet-email/SKILL.md', '---\nname: "Viết email"\n---\n')

        (line,) = self.turn(work)
        found = self.rows(line)
        self.assertEqual([(r['kind'], r['id'], r['title'], r['act']) for r in found['items']],
                         [('reminder', 'r_1', 'Gọi xưởng --> gấp', 'new'), ('skill', 'viet-email', 'Viết email', 'new')])
        self.assertEqual(found['brain'], str(main._brain_key(str(self.brain))))
        words = channel_context.strip_control_blocks(line)
        self.assertIn('Viết email', words)
        self.assertNotIn('NAOTA_DOI', words)
        self.assertNotIn('{', words)

    def test_nothing_changed_stores_nothing(self):
        self.assertEqual(self.turn(lambda: None), [])

    def test_background_work_of_the_brain_is_not_this_turns(self):
        def work():
            with memory_control.background_writer(self.brain, 'full'):
                self.reminders([self.reminder('r_bg', 'Thanh toán'), self.reminder('r_me', 'Của tôi', self.chat)])

        (line,) = self.turn(work)
        self.assertEqual([r['id'] for r in self.rows(line)['items']], ['r_me'])

    def test_a_new_assistant_gets_a_model_and_its_name_in_the_line(self):
        picker = mock.patch.object(web_chat, '_apply_auto_agent_model', return_value={'model': 'mau-x'})
        for own_chat in (False, True):
            with self.subTest(own_chat=own_chat), picker as pick:
                name = f'vy-{int(own_chat)}'
                lines = self.turn(lambda name=name: self.put(f'agents/{name}.md', '---\nname: Vy\n---\nx'), own_chat)
                pick.assert_called_once_with(self.brain / 'agents' / f'{name}.md')
                # In an assistant's own chat the model is still picked, and no line is shown.
                self.assertEqual([self.rows(one)['items'][0]['title'] for one in lines],
                                 [] if own_chat else ['Vy · mau-x'])

    def test_a_failed_snapshot_only_costs_the_line(self):
        with mock.patch.object(web_chat.turn_changes, 'snapshot', side_effect=OSError('drive gone')):
            turn = SimpleNamespace(sid=self.sid, brain=str(self.brain))
            asyncio.run(web_chat._turn_take_snapshots(turn))
        self.assertIsNone(turn.caps_before)

    def test_reminders_store_that_is_full(self):
        """The schedule file keeps 500 records: a new one pushes the oldest finished one out. That is
        housekeeping, so the chat only speaks about the new one."""
        import reminders

        done = [{'id': f'd{n}', 'status': 'done', 'label': f'Cũ {n}', 'chat_id': 'web:khac', 'created_at': float(n)}
                for n in range(reminders._KEEP_MAX)]
        self.reminders(done)

        def work():
            book = {'reminders': [*done, self.reminder('r_new', 'Mới', self.chat)]}
            owner = next(v for v in vars(reminders).values() if isinstance(v, type) and hasattr(v, '_trim'))
            owner._trim(book)
            self.assertEqual(len(book['reminders']), reminders._KEEP_MAX)
            self.reminders(book['reminders'])

        (line,) = self.turn(work)
        self.assertEqual([(r['id'], r['act']) for r in self.rows(line)['items']], [('r_new', 'new')])

    def test_deleting_a_schedule_counts_only_while_it_could_still_run(self):
        import reminders

        rows = [{**self.reminder(f'r_{state}', state), 'status': state}
                for state in (*reminders._LIVE, 'done', 'failed', 'cancelled')]
        self.reminders(rows)
        (line,) = self.turn(lambda: self.reminders([]))
        self.assertEqual({(r['id'], r['act']) for r in self.rows(line)['items']},
                         {(f'r_{state}', 'removed') for state in reminders._LIVE})

    def test_two_schedules_keep_the_order_they_were_made_in(self):
        (line,) = self.turn(lambda: self.reminders(
            [self.reminder('r_z', 'Trước', self.chat), self.reminder('r_a', 'Sau', self.chat)]))
        self.assertEqual([r['id'] for r in self.rows(line)['items']], ['r_z', 'r_a'])
        self.assertEqual(channel_context.strip_control_blocks(line).strip(), localefmt.chu(
            'Đã tạo lịch: Trước · Đã tạo lịch: Sau', 'Created schedule: Trước · Created schedule: Sau'))


class StoredLines(unittest.TestCase):
    def test_lines_of_the_previous_release_are_still_recognised(self):
        for row in STORED:
            self.assertTrue(improvement_loops.is_receipt_block(row['block']))
            body = json.loads(row['block'][len(OPEN):row['block'].index('-->')])
            self.assertEqual(set(body), {'brain', 'items'})
            shown = channel_context.strip_control_blocks(row['text'] + '\n' + row['block']).strip()
            self.assertEqual(shown, row['text'])

    def test_the_words_are_the_ones_customers_already_read(self):
        rows = json.loads((ROOT / 'tests/fixtures/turn_change_words.json').read_text(encoding='utf-8'))
        self.assertEqual(len({(r['items'][0]['kind'], r['items'][0]['act']) for r in rows if len(r['items']) == 1}), 15)
        for row in rows:
            for index, lang in enumerate(('vi', 'en')):
                said = web_chat.turn_changes.plain(row['items'], lambda *pair, index=index: pair[index])
                self.assertEqual(said, row[lang])

    def test_undo_addresses_exist(self):
        paths = {getattr(route, 'path', '') for route in _all_routes()}
        page = (ROOT / 'dashboard/chat-doi.js').read_text(encoding='utf-8')
        undo = re.findall(r"'(/\w+/(?:cancel|delete))'", page)
        self.assertEqual(len(undo), 5)
        self.assertEqual([path for path in undo if path not in paths], [])


def _all_routes():
    from _paths import moi_route

    return moi_route(main.app)


if __name__ == '__main__':
    unittest.main()
