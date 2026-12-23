"""chat_sorter inside the real app: the naota_project tool, the routes, a finished web turn, and
the data a customer's machine already holds. The sorter's own rules are in test_chat_sorter.py.

    python tests/run.py chat_sorting_wiring      (no model, no network)
"""

from _paths import ROOT  # noqa: F401
import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

STATE = Path(tempfile.mkdtemp(prefix='naota-sorting-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
LOG = STATE / 'project_assign_log.jsonl'
TOLD = STATE / 'project_match_seen.json'

# What an older release left behind, on disk before the app starts.
OLD_LOG_LINE = {
    'at': 1764500000,
    'session_id': 'old-chat',
    'from': '',
    'to': 'old-project',
    'by': 'auto',
    'reason': 'banh, mi',
}
LOG.write_text(json.dumps(OLD_LOG_LINE) + '\n', encoding='utf-8')

import main  # noqa: E402
import project_context  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from routes import web_chat  # noqa: E402

BAKERY = str(Path(tempfile.mkdtemp(prefix='bakery-')).resolve())
GARAGE = str(Path(tempfile.mkdtemp(prefix='garage-')).resolve())
store = main.get_store()
http = TestClient(main.app, base_url='http://127.0.0.1:8080')

bread = store.create_project('Bánh Mì Cô Tư', brain=BAKERY)
store.update_project(bread, instructions='Lò bánh mì, giao sỉ cho quán ăn sáng.')
store.add_project_note(bread, 'men tự nhiên', kind='term', source='owner')
courses = store.create_project('Lớp Đàn Tranh', brain=BAKERY)
cars = store.create_project('Rửa Xe Hải Âu', brain=GARAGE)

CLEAR = ('Công thức bánh mì Cô Tư', 'Bánh mì Cô Tư ủ men tự nhiên mấy tiếng thì vừa?')
HALF = ('Nướng bánh', 'Lò bánh mì nguội giữa chừng thì làm sao?')


def chat(title, *typed, brain=BAKERY, sid=None):
    sid = store.create_session(brain=brain, engine='cli', model='x', session_id=sid)
    store.rename(sid, title)
    for text in typed:
        store.append_message(sid, 'user', text)
        store.append_message(sid, 'assistant', 'Vâng.')
    return sid


def home(sid):
    return store.get_session(sid)['project_id'] or ''


def tool(op, **args):
    return project_context.run({'op': op, **args}, BAKERY)


def switch(value):
    reply = http.post(
        '/settings', data={'section': 'chat', 'data': json.dumps({'auto_project': value})}
    )
    assert reply.status_code == 200, reply.text


def finish_turn(sid, brain=BAKERY):
    """The lines a finished web turn pushes under its answer that carry a project block."""
    before = len(store.get_messages(sid))
    turn = SimpleNamespace(
        sid=sid, brain=brain, store=store, answer='Vâng.', trace=[], agent_chat=False,
        mem_before={}, caps_before={}, tag='test',
    )
    asyncio.run(web_chat._turn_receipts(turn))
    pushed = [m['content'] for m in store.get_messages(sid)[before:]]
    return [text for text in pushed if '"chat_project"' in text]


class ToolTest(unittest.TestCase):
    def setUp(self):
        for row in store.list_sessions(limit=100):
            store.delete(row['id'])

    def test_suggestions(self):
        clear, half = chat(*CLEAR), chat(*HALF)
        other = [chat(*CLEAR, brain=GARAGE), chat('Thời tiết', 'Mai Đà Lạt có mưa không?')]
        filed = chat(*CLEAR)
        store.set_project(filed, bread)
        said = tool('suggest_chats')
        self.assertLess(said.index(clear), said.index(half))
        self.assertIn('[sure]', said)
        self.assertIn('[maybe]', said)
        self.assertIn('Bánh Mì Cô Tư', said)
        for sid in (*other, filed):
            self.assertNotIn(sid, said)
        self.assertEqual(home(clear), '')
        self.assertIn(clear, tool('suggest_chats', project='bánh mì cô tư'))
        self.assertNotIn(clear, tool('suggest_chats', project=courses))
        self.assertEqual(len(re.findall(r'^- \[', tool('suggest_chats', limit=1), re.M)), 1)
        self.assertEqual(len(re.findall(r'^- \[', tool('suggest_chats', limit='many'), re.M)), 2)

    def test_a_hundred_rows_are_given_and_a_long_answer_ends_on_a_whole_row(self):
        for number in range(130):
            chat(f'Công thức bánh mì Cô Tư số {number}', CLEAR[1])
        self.addCleanup(self.setUp)  # setUp clears 100 chats a time: twice empties the store
        self.addCleanup(self.setUp)

        def rows(said):
            return re.findall(r'^- \[.*$', said, re.M)

        self.assertEqual(len(rows(tool('suggest_chats'))), 20)
        self.assertEqual(len(rows(tool('suggest_chats', limit=30))), 30)
        from chat_sorting import sorter

        self.assertEqual(len(sorter.suggest(BAKERY, limit=100)), 100)
        self.assertEqual(len(sorter.suggest(BAKERY, limit=500)), 100)
        said = tool('suggest_chats', limit=100)
        shown = rows(said)
        self.assertLessEqual(len(said), project_context.OUT_MAX)
        self.assertNotIn('cắt bớt', said)
        self.assertTrue(all(row.endswith(')') for row in shown), shown[-1])
        self.assertTrue(said.endswith('naota_project op=assign_chat session_id=... project=...'))
        left = re.search(r'^Còn (\d+) dòng hợp chưa hiện', said, re.M)
        self.assertIsNotNone(left, said[-400:])
        self.assertEqual(len(shown) + int(left.group(1)), 100)
        self.assertNotIn('chưa hiện', tool('suggest_chats', limit=30))

    def test_nothing_to_suggest(self):
        chat('Thời tiết', 'Mai Đà Lạt có mưa không?')
        self.assertTrue(tool('suggest_chats').startswith('Không có'))

    def undo(self, reply):
        """Run the undo call the reply spells out, the way an engine would."""
        spelled = re.search(r'session_id=(\S+) project=(\w+)( force=true)?', reply)
        self.assertIsNotNone(spelled, reply)
        sid, project, force = spelled.groups()
        return tool('assign_chat', session_id=sid, project=project, force=bool(force))

    def test_file_move_unfile_and_undo(self):
        sid = chat(*CLEAR)
        reply = tool('assign_chat', session_id=sid, project='Lớp Đàn Tranh')
        self.assertEqual(home(sid), courses)
        self.undo(reply)
        self.assertEqual(home(sid), '')

        tool('assign_chat', session_id=sid, project=courses)
        reply = tool('assign_chat', session_id=sid, project=bread)
        self.assertTrue(reply.startswith('ERROR'))
        self.assertIn('force=true', reply)
        self.assertEqual(home(sid), courses)
        reply = tool('assign_chat', session_id=sid, project=bread, force=True)
        self.assertEqual(home(sid), bread)
        self.undo(reply)
        self.assertEqual(home(sid), courses)

        reply = tool('assign_chat', session_id=sid, project='none')
        self.assertEqual(home(sid), '')
        self.undo(reply)
        self.assertEqual(home(sid), courses)
        last = json.loads(LOG.read_text('utf-8').splitlines()[-1])
        self.assertEqual((last['session_id'], last['from'], last['to'], last['by']),
                         (sid, '', courses, 'assistant'))

    def test_refusals(self):
        mine, foreign = chat(*CLEAR), chat(*CLEAR, brain=GARAGE)
        for args in ({'session_id': mine}, {'session_id': foreign, 'project': bread},
                     {'session_id': mine, 'project': cars}, {'session_id': 'ghost', 'project': bread},
                     {'project': bread}):
            with self.subTest(args):
                reply = tool('assign_chat', **args)
                self.assertTrue(reply.startswith('ERROR'), reply)
                self.assertNotIn('Hải Âu', reply)
        self.assertEqual((home(mine), home(foreign)), ('', ''))
        self.assertIsNone(store.get_session('ghost'))


class TurnTest(unittest.TestCase):
    def setUp(self):
        switch(True)

    def tearDown(self):
        switch(False)

    def test_switch_reaches_the_menu(self):
        self.assertIs(http.get('/projects', params={'brain': BAKERY}).json()['auto_project'], True)
        switch(False)
        self.assertIs(http.get('/projects', params={'brain': BAKERY}).json()['auto_project'], False)
        sid = chat(*CLEAR)
        self.assertEqual(finish_turn(sid), [])
        self.assertEqual(home(sid), '')

    def test_sure_chat_is_filed_and_undo_holds(self):
        sid = chat(*CLEAR)
        lines = finish_turn(sid)
        self.assertEqual(len(lines), 1)
        self.assertIn('"moved"', lines[0])
        self.assertIn('Bánh Mì Cô Tư', lines[0])
        self.assertEqual(home(sid), bread)
        http.post(f'/sessions/{sid}/project', data={'project_id': '', 'brain': BAKERY})
        self.assertEqual(finish_turn(sid), [])
        self.assertEqual(home(sid), '')

    def test_likely_chat_gets_one_question(self):
        sid = chat(*HALF)
        lines = finish_turn(sid)
        self.assertEqual(len(lines), 1)
        self.assertIn('"suggest"', lines[0])
        self.assertEqual((home(sid), finish_turn(sid)), ('', []))

    def test_the_line_comes_after_what_the_turn_created(self):
        sid = chat(*CLEAR)
        made = [{'kind': 'reminder', 'id': 'r1', 'title': 'Giao bánh', 'act': 'new'}]
        with mock.patch.object(web_chat.turn_changes, 'changes', return_value=made):
            finish_turn(sid)
        blocks = [m['content'] for m in store.get_messages(sid) if 'NAOTA_DOI' in m['content']]
        self.assertEqual(['"chat_project"' in text for text in blocks], [False, True])

    def test_chat_the_owner_dragged_out_stays_out(self):
        sid = chat(*CLEAR)
        store.set_project(sid, bread)
        reply = http.post(f'/sessions/{sid}/project', data={'project_id': '', 'brain': BAKERY})
        self.assertEqual(reply.json(), {'ok': True})
        self.assertEqual((finish_turn(sid), home(sid)), ([], ''))

    def test_data_of_an_older_release(self):
        told = chat(*CLEAR, sid='told-before-update')
        # The whole book as an older release wrote it: chat id to a time in seconds.
        TOLD.write_text(json.dumps({told: 1764500000}), encoding='utf-8')
        self.assertEqual((finish_turn(told), home(told)), ([], ''))
        sid = chat(*CLEAR)
        store._changed("UPDATE sessions SET project_id = '' WHERE id = ?", (sid,))
        self.assertEqual(len(finish_turn(sid)), 1)
        lines = [json.loads(line) for line in LOG.read_text('utf-8').splitlines()]
        self.assertEqual(lines[0], OLD_LOG_LINE)
        self.assertEqual(set(lines[-1]), set(OLD_LOG_LINE))
        self.assertIn('told-before-update', json.loads(TOLD.read_text('utf-8')))

    def test_default_brain_under_both_spellings(self):
        root = main._project_brain_root('brain')
        fish = store.create_project('Nước Mắm Chính Gốc', brain='brain')
        for spelling in ('brain', root):
            sid = chat('', 'Nước mắm chính gốc còn mấy thùng?', brain=spelling)
            self.assertEqual(len(finish_turn(sid, brain='brain')), 1, spelling)
            self.assertEqual(home(sid), fish, spelling)

    def test_blocks_the_app_adds_are_not_the_owners_words(self):
        store.create_project('Trình Sửa Naota', brain=BAKERY)
        sid = chat('', '[FILE ĐANG MỞ trong trình sửa của Naota: ghi-chu/a.md] Mai mưa không?')
        self.assertEqual(finish_turn(sid), [])
        self.assertNotIn(sid, tool('suggest_chats'))


class StoreTest(unittest.TestCase):
    def test_a_long_chat_is_read_by_its_first_messages(self):
        sid = chat('Hỏi chút', CLEAR[1], *['ừ'] * 60)
        with mock.patch.object(store, 'get_messages', side_effect=AssertionError('whole chat read')):
            rows = store.first_typed_messages(sid, 3)
        self.assertEqual([r['content'] for r in rows], [CLEAR[1], 'ừ', 'ừ'])
        self.assertEqual({r['role'] for r in rows}, {'user'})
        self.assertEqual(store.first_typed_messages('nobody', 3), [])
        switch(True)
        self.addCleanup(switch, False)
        self.assertEqual(len(finish_turn(sid)), 1)
        self.assertEqual(home(sid), bread)

    def test_file_if_unfiled(self):
        sid = chat('x')
        self.assertTrue(store.file_if_unfiled(sid, bread))
        self.assertFalse(store.file_if_unfiled(sid, courses))
        self.assertEqual(home(sid), bread)
        self.assertFalse(store.file_if_unfiled('nobody', bread))
        self.assertIsNone(store.get_session('nobody'))

    def test_typed_text(self):
        from sessions import typed_text

        self.assertEqual(typed_text('[gấp] giao bánh'), '[gấp] giao bánh')
        self.assertEqual(typed_text('[File đính kèm để ĐỌC (đường dẫn):\n- a.pdf]\nxem giúp'), 'xem giúp')
        self.assertEqual(typed_text('[FILE ĐANG MỞ trong trình sửa của Naota: ghi-chu/dai'), '')
        self.assertEqual(typed_text(None), '')


if __name__ == '__main__':
    unittest.main(warnings='ignore')
