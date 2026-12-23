"""The notice desk inside the running app: bell, phone, Telegram, digest, web routes, chat tool.

    python tests/python/test_notice_desk_wiring.py

The rules themselves are in test_notice_desk.py. Nothing is sent: pushes and channel messages are
collected here. `FilesFromBefore` starts from the two state files release 1.176.0 wrote.
"""

from _paths import ROOT  # noqa: F401
import asyncio
import json
import os
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-desk-state-')

import chat_background  # noqa: E402
import inbox  # noqa: E402
import localefmt  # noqa: E402
import main  # noqa: E402
import mcp_hub  # noqa: E402
import notice_glue  # noqa: E402
import notice_text  # noqa: E402
import pack_updates  # noqa: E402
import plugins_host  # noqa: E402
import push_presence  # noqa: E402
import reaction_values  # noqa: E402
import turn_done_notice  # noqa: E402
from notice_desk import phone as phone_module, rules as rules_module  # noqa: E402
from routes import changelog  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

HOUR, DAY = 3600, 86400
BRAIN = tempfile.mkdtemp(prefix='naota-desk-brain-')
main.cfgmod.gate_active = lambda: False
WEB = TestClient(main.app, base_url='http://127.0.0.1')

# Written by 1.176.0 at 09:00:05 on 24/11/2026. All eight rings of that day are used up, "A" has
# rung three times, NAOTA switched the teams off, the owner switched the costs off.
WRITTEN_AT = 1795485605.0
OLD_RULES = {
    'version': 1,
    'groups': {
        'job': {'mode': 'all', 'set_by': 'owner', 'since': 1795485600.0},
        'team': {'mode': 'off', 'set_by': 'core', 'since': 1795485600.0},
        'cost': {'mode': 'off', 'set_by': 'owner', 'since': 1795485600.0},
    },
    'signatures': {
        'incident|sync loi': {
            'rule': 'mute', 'set_by': 'owner', 'label': 'Sync lỗi', 'at': 1795485600.0,
        },
        'chatbot|khach #': {
            'rule': 'always', 'set_by': 'core', 'label': 'Khách 5', 'at': 1795485605.0,
        },
    },
    'feedback': [{
        'ts': 1795485605.0, 'group': 'job', 'sig': 't', 'score': 1, 'filtered': False,
        'value': 'love', 'axis': '',
    }],
    'loud': {'job|a': [1795485605.0] * 3, 'job|b': [1795485605.0]},
    'changes': [
        {
            'id': '0ec7aa4331', 'ts': 1795485600.0, 'kind': 'group', 'target': 'job',
            'from': 'urgent', 'to': 'all', 'reason': 'Bạn chọn.', 'set_by': 'owner',
            'label': 'Kết quả việc', 'undone': False,
        },
        {
            'id': '08077d21d9', 'ts': 1795485600.0, 'kind': 'kind', 'target': 'incident|sync loi',
            'from': None, 'to': 'mute', 'reason': '', 'set_by': 'owner', 'label': 'Sync lỗi',
            'undone': False,
        },
    ],
    'dropped': {'cost': 1},
}
OLD_RING = {
    'ts': 1795485605.0, 'key': 'job|a', 'kind': 'bell', 'label': 'A', 'sid': '',
    'level': 'important', 'ev': '',
}
OLD_PHONE = {
    'version': 1,
    'day': {'date': '2026-11-24', 'count': 8},
    'sent': [
        *({'id': f'7bfc292f11d{n}', **OLD_RING} for n in range(6)),
        {'id': 'f664113b3900', **OLD_RING, 'ev': 'open', 'ev_ts': 1795485605.0},
        {
            'id': '40f13979d11c', **OLD_RING, 'key': 'answer|chat answer', 'kind': 'answer',
            'label': 'C', 'sid': 's9', 'level': '',
        },
    ],
    'chat_last': {'s9': 1795485605.0},
    'digest': {
        'queue': [{'id': 'i1', 'group': 'job', 'title': 't', 'ts': 1795485605.0}],
        'last_slot': '',
    },
    'act': {'job|viec': [1, 1, 1, 1, 1, 1]},
    'learned': {'job|cu': 1795485605.0},
}


def later(value, seconds):
    """The same data with every moment in it moved."""
    if isinstance(value, dict):
        return {key: later(part, seconds) for key, part in value.items()}
    if isinstance(value, list):
        return [later(part, seconds) for part in value]
    return value + seconds if isinstance(value, float) else value


class Case(unittest.TestCase):
    def setUp(self):
        self.state = Path(tempfile.mkdtemp(prefix='naota-desk-files-'))
        self.now = time.time()
        self.pushes, self.sent, self.devices = [], [], 1
        settings = main.cfgmod.read_settings()
        settings['push'] = {}
        settings['telegram'] = {'enabled': True, 'token': '123:abc', 'chat_id': '111'}
        main.cfgmod.write_settings(settings)

        async def push(*args, **more):
            self.pushes.append((args, more))
            return 1, 0, []

        async def channel(owner_chat, text, **_more):
            self.sent.append((owner_chat, text))
            return True, ''

        for patch in (
            mock.patch.object(main.webpush, 'gui_het', push),
            mock.patch.object(main.webpush, 'so_sub', lambda: self.devices),
            mock.patch.object(main, '_gui_qua_kenh', channel),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        inbox.STORE.unlink(missing_ok=True)
        self.open()

    def open(self):
        notice_glue.open_desk(self.state)
        self.rules, self.phone = notice_glue.rules, notice_glue.phone
        self.rules._clock = self.phone._clock = lambda: self.now

    def setting(self, **changes):
        settings = main.cfgmod.read_settings()
        settings['push'].update(changes)
        main.cfgmod.write_settings(settings)

    def do(self, work):
        async def run():
            result = await work
            await asyncio.sleep(0.02)  # the push is a task of its own
            return result

        return asyncio.run(run())

    def notice(self, text, *, level='important', source='job', kind='system', **more):
        """Background work with no chat of its own reports; returns its bell entry."""
        self.do(main._notify_owner('', text, kind=kind, source=source, level=level, **more))
        found = next((x for x in inbox.danh_sach(300) if x['title'] == text), None)
        # The inbox leaves out what is empty.
        return found and {'filtered': False, 'why': '', **found}

    def mode(self, group):
        rows = self.rules.view()['groups']
        return next((row['mode'], row['set_by']) for row in rows if row['group'] == group)

    def clock(self, hour, minute, days=0):
        """Move to that time of the owner's day."""
        local = datetime.now(localefmt.tz()) + timedelta(days=days)
        self.now = local.replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


class Delivery(Case):
    def test_a_filtered_notice_disturbs_nobody(self):
        entry = self.notice('Quét giá xong')
        self.assertEqual(
            (entry['filtered'], entry['read'], entry['why'], entry['group']),
            (True, True, 'mode', 'job'),
        )
        self.assertEqual((self.pushes, self.sent), ([], []))

    def test_an_urgent_notice_reaches_bell_phone_and_telegram(self):
        entry = self.notice('Đăng bài hỏng', level='urgent')
        self.assertFalse(entry['filtered'] or entry['read'])
        self.assertEqual(self.sent, [('111', 'Đăng bài hỏng')])
        args, more = self.pushes[0]
        self.assertEqual(args[0], 'Đăng bài hỏng')
        self.assertEqual(self.phone.stats()['today'], 1)
        tapped = WEB.post('/push/engage', json={'nid': more['nid'], 'ev': 'open'})
        self.assertTrue(tapped.json()['ok'])
        self.assertEqual(self.phone.stats()['opened'], 1)

    def test_a_group_the_owner_switched_off_keeps_nothing(self):
        self.rules.set_group('job', 'off')
        self.assertIsNone(self.notice('Quét giá xong', level='urgent'))
        self.assertEqual((self.pushes, self.sent), ([], []))
        self.assertEqual(self.rules.view()['groups'][0]['dropped'], 1)

    def test_a_group_naota_switched_off_is_kept_and_told_in_the_digest(self):
        self.rules.set_group('job', 'off', by='core')
        self.clock(9, 0)
        entry = self.notice('Quét giá xong')
        self.assertEqual((entry['filtered'], entry['why']), (True, 'mode'))
        self.assertFalse(self.notice('Quét giá hỏng', level='urgent')['filtered'])
        self.pushes.clear()
        self.clock(11, 31)
        self.assertTrue(self.do(changelog.push_digest_tick()))
        self.assertIn('1', self.pushes[0][0][0])

    def test_the_fourth_ring_of_a_kind_is_filtered(self):
        self.rules.set_group('job', 'all')
        whys = [self.notice(f'Đồng bộ kho hỏng, lần {n}')['why'] for n in range(1, 6)]
        self.assertEqual(whys, ['', '', '', 'repeat', 'repeat'])
        self.assertEqual((len(self.pushes), len(self.sent)), (3, 3))
        self.now += 6 * HOUR
        self.assertEqual(self.notice('Đồng bộ kho hỏng, lần 9')['why'], '')

    def test_always_ring_follows_the_same_rhythm(self):
        self.rules.set_rule('job|đồng bộ kho hỏng lần #', 'always')
        whys = [self.notice(f'Đồng bộ kho hỏng, lần {n}')['why'] for n in range(1, 5)]
        self.assertEqual(whys, [''] * 3 + ['repeat'])

    def test_out_of_budget_means_no_red_dot_no_push_no_telegram(self):
        self.setting(daily_budget=1)
        self.rules.set_group('job', 'all')
        self.clock(9, 0)
        self.notice('Việc một')
        self.pushes.clear()
        self.sent.clear()
        entry = self.notice('Việc hai')
        self.assertEqual(
            (entry['filtered'], entry['read'], entry['why']), (True, True, 'budget')
        )
        self.assertEqual((self.pushes, self.sent), ([], []))
        self.assertEqual(WEB.get('/push/stats').status_code, 200)
        self.assertEqual(self.phone.stats()['today'], 1)
        self.assertFalse(self.notice('Việc ba', level='urgent')['filtered'])
        self.pushes.clear()
        self.clock(11, 31)
        self.assertTrue(self.do(changelog.push_digest_tick()))  # told, though the day is spent
        self.assertIn('1', self.pushes[0][0][0])

    def test_two_notices_over_the_last_ring_do_not_both_ring(self):
        self.setting(daily_budget=1)
        self.rules.set_group('job', 'all')
        both = [notice_glue.judge_within_budget(f'Việc {n}', group='job') for n in 'ab']
        self.assertEqual([one['verdict'] for one in both], ['loud', 'loud'])
        for text, decision in zip(('Việc a', 'Việc b'), both):
            self.do(main._bo_vao_hom_thu('', text, decision=decision))
        self.assertEqual((len(self.pushes), self.phone.stats()['today']), (1, 1))

    def test_no_device_means_no_ring_is_counted(self):
        self.devices = 0
        self.notice('Đăng bài hỏng', level='urgent')
        stats = self.phone.stats()
        self.assertEqual((stats['today'], stats['sent']), (0, 0))

    def test_a_broken_desk_rings(self):
        broken = mock.patch.object(notice_glue, 'judge', side_effect=RuntimeError('x'))
        with broken, redirect_stderr(StringIO()):
            self.assertFalse(self.notice('Khách chờ')['filtered'])

    def test_where_a_notice_belongs(self):
        unsaid = {'level': '', 'source': ''}
        asks = self.notice('Duyệt giúp', viec={'status': 'hoi'}, **unsaid)
        self.assertEqual((asks['group'], asks['level']), ('question', 'urgent'))
        self.assertEqual(self.notice('Chọn giúp', dedup='ask:1', **unsaid)['group'], 'question')
        habit = self.notice('Thói quen', level='', source='habit', kind='report')
        self.assertEqual(habit['group'], 'job')

    def test_a_store_update_rings_out_of_the_box(self):
        pack = {'id': 'naota.x', 'name': 'X', 'from': '1.0', 'to': '1.1'}
        entry = pack_updates.notify([pack])
        self.assertEqual(
            (entry['group'], entry['level'], entry.get('filtered', False)), ('update', 'info', False)
        )


class UrgentClaims(Case):
    def claim(self, why, title='Quét đơn', act='true'):
        block = f'{{"title": "{title}", "line": "", "act": {act}, "why": "{why}"}}'
        _, meta = notice_text.split_block(f'Xong <!-- NAOTA_NOTIFY: {block} -->')
        return main._act_level(meta, '', source='loop', title=title)

    def test_reason_and_record(self):
        self.assertEqual(self.claim('money'), 'urgent')
        self.assertEqual(self.claim('because'), 'important')
        self.assertEqual(self.claim('', act='false'), '')
        for _ in range(8):
            self.claim('error', 'Việc hay kêu')
        self.assertEqual(self.claim('error', 'Việc hay kêu'), 'important')

    def test_the_two_lists_of_reasons_agree(self):
        self.assertEqual(set(notice_text.URGENT_WHY), set(phone_module.URGENT_REASONS))


class Digest(Case):
    def test_sent_once_with_the_groups_in_it(self):
        self.clock(9, 0)
        for text, source in (('Báo cáo a', 'job'), ('Báo cáo b', 'job'), ('Ý hay', 'cost')):
            self.assertTrue(self.notice(text, source=source)['read'])  # and it still counts
        self.clock(11, 31)
        self.assertTrue(self.do(changelog.push_digest_tick()))
        self.assertFalse(self.do(changelog.push_digest_tick()))
        (title, body, url), more = self.pushes[0]
        self.assertIn('3', title)
        self.assertRegex(body, r'^Kết quả việc\D+2, Chi phí\D+1$')
        self.assertEqual((url, more['tag']), ('/?mo_thu=digest', 'naota-digest'))
        self.assertTrue(more['nid'])
        self.assertEqual(self.phone.stats()['today'], 1)

    def test_hidden_preview_then_no_device(self):
        self.clock(9, 0)
        self.setting(preview='hidden')
        self.notice('Bí mật')
        self.clock(11, 31)
        self.assertTrue(self.do(changelog.push_digest_tick()))
        self.assertEqual(self.pushes[0][0][0], 'Naota')
        self.assertNotIn('Kết quả', self.pushes[0][0][1])
        self.devices = 0
        self.notice('Tin nữa')
        self.clock(17, 31)
        self.assertFalse(self.do(changelog.push_digest_tick()))
        self.assertEqual(self.phone.stats()['today'], 1)


class Learning(Case):
    def rings(self, count, key='job|báo cáo', **more):
        self.setting(daily_budget=0)
        ids = []
        for _ in range(count):
            self.now += HOUR
            ids.append(self.phone.ring(key, 'Báo cáo', **more).nid)
        return ids

    def test_the_fifth_swipe_mutes_at_once_and_says_so(self):
        for nid in self.rings(5):
            self.assertEqual(self.rules.view()['rules'], [])
            WEB.post('/push/engage', json={'nid': nid, 'ev': 'close'})
        (rule,) = self.rules.view()['rules']
        self.assertEqual(
            (rule['key'], rule['rule'], rule['set_by']), ('job|báo cáo', 'mute', 'core')
        )
        chat, text = self.sent[-1]
        self.assertTrue(chat.startswith('web:'))
        self.assertIn('Báo cáo', text)
        self.assertIn('5', text)

    def test_an_owner_rule_is_left_alone(self):
        self.rules.set_rule('job|báo cáo', 'always')
        self.rings(5)
        self.now += 2 * DAY
        self.assertEqual(self.do(changelog.push_learn()), [])
        self.assertEqual(self.sent, [])

    def test_an_answer_read_on_another_device_is_not_ignored(self):
        self.rings(5, '', kind='answer', sid='s1')
        self.addCleanup(push_presence.reset)
        push_presence.report('tab', 's1', True, now=self.now + 60)
        self.now += 2 * DAY
        self.assertEqual(self.do(changelog.push_learn()), [])
        push_presence.reset()
        self.assertEqual(len(self.do(changelog.push_learn())), 1)

    def test_an_unknown_push_or_event(self):
        for body in ({'nid': 'x', 'ev': 'open'}, {'nid': 'x', 'ev': 'eat'}, {}):
            reply = WEB.post('/push/engage', json=body)
            self.assertEqual((reply.status_code, reply.json()), (200, {'ok': False}))


class ChatAnswers(Case):
    def test_once_per_chat_and_only_with_budget(self):
        self.setting(daily_budget=2)

        async def answers():
            push = chat_background.push_chat_answer
            return [push(sid, f'Có {n} đơn mới.') for n, sid in enumerate(('s1', 's1', 's2', 's3'))]

        self.assertEqual(self.do(answers()), [True, False, True, False])
        self.assertEqual(self.phone.stats()['today'], 2)
        self.assertEqual([more['session_id'] for _, more in self.pushes], ['s1', 's2'])
        self.assertTrue(all(more['nid'] for _, more in self.pushes))

    def test_the_line_on_the_phone(self):
        answer = (
            '### Kết quả\nEm kiểm tra lại danh sách.\nDưới đây là tóm tắt:\n'
            '**3 khách** cần gọi lại.'
        )
        self.assertEqual(turn_done_notice.push_line(answer), '3 khách cần gọi lại.')
        self.assertLessEqual(len(turn_done_notice.push_line('x ' * 200)), turn_done_notice.PUSH_LINE)


class Routes(Case):
    def test_what_the_bell_draws(self):
        reply = WEB.get('/notify/policy').json()
        self.assertTrue(reply['ok'])
        self.assertEqual(
            (reply['default'], reply['modes'], reply['rules'], reply['changes']),
            ('urgent', ['all', 'important', 'urgent', 'off'], [], []),
        )
        self.assertEqual(len(reply['groups']), 13)
        self.assertEqual(
            set(reply['groups'][0]), {'group', 'name', 'mode', 'set_by', 'since', 'dropped'}
        )

    def test_group_rule_and_undo(self):
        def post(what, **body):
            return WEB.post(f'/notify/policy/{what}', json=body)

        reply = post('group', group='team', mode='important').json()
        self.assertEqual((reply['ok'], reply['change']['to']), (True, 'important'))
        self.assertEqual(self.mode('team'), ('important', 'owner'))
        self.assertIn('groups', reply)
        self.assertIn(notice_glue.UNDO_HINT[0], reply['change']['text'])
        self.assertNotIn('Lấy lại', reply['changes'][0]['text'])  # its button is right beside it
        reply = post('rule', key='job|x', rule='mute', label='X').json()
        self.assertEqual([(r['key'], r['label']) for r in reply['rules']], [('job|x', 'X')])
        self.assertEqual(post('rule', key='job|x', rule='').json()['rules'], [])
        first = self.rules.view()['changes'][-1]['id']
        reply = post('undo', id=first).json()
        self.assertTrue(reply['ok'] and reply['changes'][-1]['undone'])
        self.assertEqual(self.mode('team')[0], 'urgent')
        self.assertEqual(post('undo', id=first).status_code, 404)

    def test_bad_values(self):
        for path, body in (
            ('group', {'group': 'x', 'mode': 'all'}),
            ('group', {'group': 'job', 'mode': 'x'}),
            ('rule', {'key': 'job|x', 'rule': 'x'}),
            ('rule', {}),
        ):
            reply = WEB.post('/notify/policy/' + path, json=body)
            self.assertEqual((reply.status_code, reply.json()['ok']), (400, False))
            self.assertTrue(reply.json()['error'])

    def test_a_rules_file_held_by_another_program(self):
        held = PermissionError('held')
        entry = self.notice('Tin')
        for name, path, body in (
            ('set_group', '/notify/policy/group', {'group': 'team', 'mode': 'all'}),
            ('set_rule', '/notify/policy/rule', {'key': 'job|x', 'rule': 'mute'}),
            ('undo', '/notify/policy/undo', {'id': 'x'}),
            ('react', '/inbox/react', {'id': entry['id'], 'value': 'like'}),
        ):
            with mock.patch.object(type(self.rules), name, side_effect=held):
                reply = WEB.post(path, json=body)
            self.assertEqual((reply.status_code, reply.json()['ok']), (503, False), name)

    def test_stats(self):
        self.setting(daily_budget=0)
        for name, opened in (('a', 4), ('b', 0), ('c', 2), ('d', 1)):
            for n in range(5):
                nid = self.phone.ring(f'job|{name}', name).nid
                if n < opened:
                    self.phone.engage(nid, 'open')
        reply = WEB.get('/push/stats').json()
        self.assertEqual([row['label'] for row in reply['least_opened']], ['b', 'd', 'c'])
        self.assertEqual(
            (reply['ok'], reply['sent'], reply['budget'], reply['digest_times']),
            (True, 20, 0, ['11:30', '17:30']),
        )

    def test_the_settings_route_feeds_the_desk(self):
        data = '{"daily_budget": 99, "digest": "off"}'
        WEB.post('/settings', data={'section': 'push', 'data': data})
        stats = WEB.get('/push/stats').json()
        self.assertEqual((stats['budget'], stats['digest']), (50, False))


class Reactions(Case):
    def react(self, entry, **body):
        return WEB.post('/inbox/react', json={'id': entry['id'], **body})

    def test_needed_then_not_needed(self):
        entry = self.notice('Ngân sách API đã dùng 80%', source='cost')
        reply = self.react(entry, axis='needed').json()
        self.assertEqual((reply['reaction']['axis'], reply['changes'][0]['to']), ('needed', 'always'))
        self.assertEqual(len(reply['messages']), 1)
        self.assertIn('Ngân sách API', self.sent[-1][1])  # NAOTA says it in its own chat
        self.assertFalse(self.notice('Ngân sách API đã dùng 85%', source='cost')['filtered'])
        self.assertEqual(self.react(entry, axis='not_needed').json()['changes'][0]['to'], 'mute')
        self.assertEqual(self.notice('Ngân sách API đã dùng 90%', source='cost')['why'], 'muted')

    def test_not_needed_on_an_urgent_kind_is_the_owners_rule(self):
        entry = self.notice('Máy chủ hỏng', level='urgent')
        change = self.react(entry, axis='not_needed').json()['changes'][0]
        self.assertEqual((change['to'], change['set_by']), ('mute', 'owner'))
        self.notice('Máy chủ hỏng', level='urgent')
        self.assertEqual(inbox.danh_sach(1)[0]['why'], 'muted')

    def test_refused_taken_back_and_gone(self):
        entry = self.notice('Tin')
        self.assertEqual(self.react(entry, value='fire').status_code, 400)
        self.assertEqual(self.react(entry, axis='maybe').status_code, 400)
        self.assertEqual(self.react({'id': 'gone'}, value='like').status_code, 404)
        self.react(entry, value='like')
        reply = self.react(entry).json()
        self.assertEqual((reply['ok'], reply['reaction'], reply['changes']), (True, None, []))

    def test_every_emoji_of_the_app_is_known(self):
        self.assertEqual(set(reaction_values.REACTION_EMOJI), set(rules_module.FEELINGS))

    def test_an_emoji_in_naota_cores_chat(self):
        entry = self.notice('Sao lưu ảnh xong')
        source = {'source': 'inbox', 'id': entry['id'], 'brain': 'brain'}
        chat = WEB.post('/naota-core/cite', json=source).json()['id']
        message = next(
            m for m in main.get_store().get_messages(chat) if entry['id'] in str(m['content'])
        )
        body = {
            'value': 'angry', 'reasons': [], 'axis': 'should_silent', 'comment': '', 'nonce': 'n1',
        }
        for _ in range(2):  # the second is a replay
            url = f"/sessions/{chat}/messages/{message['id']}/reaction?brain=brain"
            self.assertEqual(WEB.post(url, json=body).status_code, 200)
        view = self.rules.view()
        self.assertEqual(
            [(r['sig'], r['rule']) for r in view['rules']], [('sao lưu ảnh xong', 'mute')]
        )
        self.assertEqual(len(view['changes']), 1)
        self.assertIn('Sao lưu ảnh', self.sent[-1][1])


class ChatTool(Case):
    def setUp(self):
        super().setUp()
        self.tool = plugins_host.plugin_tools('safe', BRAIN)[1]['naota_notify']

    def call(self, **args):
        reply = asyncio.run(self.tool['call'](args))
        return reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)

    def test_loaded_by_the_app_and_connected(self):
        self.notice('Ngân sách API đã dùng 80%', source='cost')
        self.assertIn('Kết nối và đăng nhập', self.call(op='set', group='Kết nối', mode='off'))
        self.assertEqual(self.mode('connection'), ('off', 'owner'))
        self.call(op='mute', text='ngân sách API đã dùng 5%')
        self.assertEqual(self.rules.view()['rules'][0]['key'], 'cost|ngân sách api đã dùng #')
        change = self.rules.view()['changes'][0]['id']
        self.assertIn(change, self.call(op='status'))
        self.call(op='undo', id=change)
        self.assertEqual(self.rules.view()['rules'], [])
        self.assertIn('ERROR', self.call(op='set', group='xyz', mode='all'))

    def test_owner_only(self):
        self.assertIn('naota_notify', mcp_hub.OWNER_ONLY_TOOLS)
        role = (ROOT / 'system/agents/naota-core.md').read_text(encoding='utf-8')
        self.assertIn('naota_notify', role)


class FilesFromBefore(Case):
    def setUp(self):
        super().setUp()
        moved = self.now - WRITTEN_AT - 60
        phone = later(OLD_PHONE, moved)
        phone['day']['date'] = datetime.now(localefmt.tz()).strftime('%Y-%m-%d')
        for name, data in (('notify_policy', later(OLD_RULES, moved)), ('push_policy', phone)):
            text = json.dumps(data, ensure_ascii=False, indent=1)
            (self.state / f'{name}.json').write_text(text, encoding='utf-8')
        self.open()

    def test_rules_history_and_allowance_go_on(self):
        policy = WEB.get('/notify/policy').json()
        self.assertEqual(
            [self.mode(group) for group in ('job', 'team', 'cost', 'agent')],
            [('all', 'owner'), ('off', 'core'), ('off', 'owner'), ('urgent', 'default')],
        )
        self.assertEqual(
            [r['key'] for r in policy['rules']], ['chatbot|khach #', 'incident|sync loi']
        )
        self.assertEqual([c['id'] for c in policy['changes']], ['08077d21d9', '0ec7aa4331'])
        self.assertTrue(all(c['text'] for c in policy['changes']))
        stats = WEB.get('/push/stats').json()
        self.assertEqual((stats['today'], stats['sent'], stats['opened']), (8, 8, 1))
        self.assertEqual(self.notice('A')['why'], 'repeat')  # rang three times before the update
        self.assertEqual(self.notice('Khác')['why'], 'budget')  # the day was spent before it
        muted = self.notice('Sync loi', level='urgent', source='incident')
        self.assertEqual(muted['why'], 'muted')
        self.assertIsNone(self.notice('Tiền', source='cost', level='urgent'))
        self.assertEqual(self.phone.refusal('urgent', 'answer', 's9'), 'repeat')
        self.assertEqual(self.phone.judge_claim('job|viec', True, 'error'), 'important')
        reply = WEB.post('/notify/policy/undo', json={'id': '0ec7aa4331'}).json()
        self.assertEqual((reply['ok'], self.mode('job')[0]), (True, 'urgent'))


class Dashboard(unittest.TestCase):
    def test_words_and_routes_of_the_bell(self):
        script = ''.join(
            (ROOT / 'dashboard' / name).read_text(encoding='utf-8')
            for name in ('notifications.js', 'bell-panel.js')
        )
        keys = set(re.findall(r"""["'](noti\.[a-z_]*[a-z])["']""", script))
        keys |= {f'noti.grp_{group}' for group in rules_module.GROUPS}
        keys |= {f'noti.mode_{mode}' for mode in rules_module.MODES}
        for language in ('vi', 'en'):
            path = ROOT / f'dashboard/i18n/{language}.json'
            words = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(sorted(keys - set(words)), [])
            outside_info = keys - {'noti.filter_info'}
            self.assertEqual([k for k in outside_info if len(words[k]) > 100], [])
        for route in (
            '/notify/policy', '/notify/policy/group', '/notify/policy/rule',
            '/notify/policy/undo', '/push/stats', '/inbox/react',
        ):
            self.assertIn(f"'{route}'", script)

    def test_the_undo_hint_names_the_buttons_of_the_bell(self):
        for language, hint in zip(('vi', 'en'), notice_glue.UNDO_HINT):
            path = ROOT / f'dashboard/i18n/{language}.json'
            words = json.loads(path.read_text(encoding='utf-8'))
            self.assertIn(words['noti.undo'], hint)
            self.assertIn(words['noti.m_settings'], hint)

    def test_the_worker_reports_taps_and_swipes(self):
        worker = (ROOT / 'dashboard/sw.js').read_text(encoding='utf-8')
        self.assertIn('/push/engage', worker)
        self.assertIn('notificationclose', worker)


if __name__ == '__main__':
    unittest.main()
