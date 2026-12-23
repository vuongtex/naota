"""workflow_chat joined to the app: whose chat a session is, run or answer, and the closing message.

    python tests/python/test_workflow_chat_glue.py
"""

from _paths import ROOT, SERVER, main_family_source
import asyncio
import os
import re
import sys
import tempfile
import unittest

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-wfglue-'))

import localefmt  # noqa: E402
import naota_core  # noqa: E402
import workflow_chat_glue as glue  # noqa: E402

# Channels as chat sessions saved them in 1.174.0 and 1.175.0. The unit itself stores nothing.
STORED_CHANNELS = {
    'agent:viet-bai': ('agent', 'viet-bai'),
    'workflow:viet-bai-chuyen-sau': ('workflow', 'viet-bai-chuyen-sau'),
    'web': None,
    'telegram:5550001': None,
    'zalo:84900000000': None,
    'agent:': None,
    'workflow:': None,
    '': None,
}

# What an owner really typed into a workflow chat on 16/09, and what it cost: a seven step run.
REAL_REMARKS = (
    'tôi muốn cập nhật lại workflow là có xuất bài viết ngay cả khi chưa đạt để tôi '
    'sửa lại sau, thêm một ghi chú bổ sung dưới mỗi bài viết xem còn thiếu gì',
    '- Tự đánh giá lại quy trình với 7 bước hiện tại đã đáp ứng đầu ra 1 bài viết tốt '
    'nhất hay chưa. - Giảm số bước xuống nhưng vẫn sở hữu đủ các nội dung yêu cầu của '
    '7 bước. - Tóm tắt các ý chính của quy trình này',
)
REMARKS = (
    'quy trình này có gộp bớt bước nào được không',
    'bỏ bước kiểm chứng đi',
    'thêm bước QC ảnh vào cuối',
    'gộp bước 2 và 3 lại',
    'sửa quy trình hiện tại: cho phép xuất bản khi chưa đạt',
    'giai thich quy trinh nay cho toi',
    'update the workflow to always export the draft',
    'can you simplify this workflow to 3 steps',
    'cập nhật quy trình: luôn xuất bài dù chưa đạt',
    'sửa quy trình đi',
    'rút gọn quy trình còn 4 bước',
    'đánh giá quy trình, có dư bước nào không',
)
BRIEFS = (
    'Viết bài về cách chăm da mùa hanh cho người mới, giọng thân thiện, 1500 từ',
    'Viết bài tóm tắt quy trình làm nước mắm truyền thống của gia đình',
    'Viết hướng dẫn 7 bước đăng ký tài khoản cho người mới',
    'liệt kê các bước làm bánh mì rồi viết thành bài',
    'viết bài theo từng bước một, đừng gộp ý',
    'chủ đề: top 5 mẫu áo khoác 2026, từ khoá chính: áo khoác nữ',
    'Tóm tắt bài viết vừa rồi thành 5 gạch đầu dòng',
    'viết bài cập nhật quy trình nạp tiền mới của nhà cung cấp',
    'Viết bài tóm tắt quy trình, chi tiết từng bước cho người mới',
    'Kiểm tra lại bài viết vừa rồi xem còn lỗi chính tả không',
    '',
)


def in_language(code, call, *args):
    token = localefmt.dat_ngon_ngu_yeu_cau(code)
    try:
        return call(*args)
    finally:
        localefmt.bo_ngon_ngu_yeu_cau(token)


async def replay(events):
    for event in events:
        yield event


def run_through(events, code='vi'):
    frames = []

    async def collect(frame):
        frames.append(frame)

    return in_language(code, lambda: asyncio.run(glue.follow(replay(events), collect))), frames


class WhoseChat(unittest.TestCase):
    def test_channels_saved_by_earlier_releases(self):
        for channel, expected in STORED_CHANNELS.items():
            self.assertEqual(glue.partner_of({'channel': channel}), expected, channel)

    def test_no_row_and_no_channel(self):
        self.assertIsNone(glue.partner_of(None))
        self.assertIsNone(glue.partner_of({}))
        self.assertIsNone(glue.partner_of({'channel': None}))

    def test_naota_core_is_a_general_chat_though_it_reads_like_an_agent(self):
        self.assertTrue(naota_core.CHANNEL.startswith('agent:'))
        self.assertIsNone(glue.partner_of({'channel': naota_core.CHANNEL}))


class RunOrAnswer(unittest.TestCase):
    def test_real_remarks_about_the_workflow_are_answered(self):
        for message in REAL_REMARKS + REMARKS:
            self.assertFalse(glue.route(message).run, message)

    def test_briefs_run(self):
        for message in BRIEFS:
            self.assertTrue(glue.route(message).run, message)

    def test_prefix_forces_a_run_and_stays_out_of_the_brief(self):
        decision = glue.route('chạy: đánh giá lại quy trình 7 bước')
        self.assertTrue(decision.run)
        self.assertEqual(decision.task, 'đánh giá lại quy trình 7 bước')
        self.assertEqual(glue.route('chay: sửa quy trình đi').task, 'sửa quy trình đi')
        self.assertTrue(glue.route('run: update the workflow').run)

    def test_run_button_beats_the_guess(self):
        self.assertTrue(glue.route(REAL_REMARKS[1], run_button=True).run)

    def test_the_open_workflows_own_name_points_at_it(self):
        self.assertFalse(glue.route('sửa quy trình viết bài Facebook', 'Viết bài Facebook').run)

    def test_notice_names_the_open_workflow_and_where_the_run_button_is(self):
        decision = glue.route('sửa quy trình đi', 'Viết bài Facebook')
        vi = in_language('vi', glue.not_run_notice, decision, 'Viết bài Facebook')
        en = in_language('en', glue.not_run_notice, decision, 'Viết bài Facebook')
        self.assertIn('quy trình “Viết bài Facebook”', vi)  # release 1.176.0 named it, in quotes
        self.assertIn('nút Chạy (ở cột bên phải của trang Cộng sự)', vi)  # and said: in the right column
        self.assertIn('workflow “Viết bài Facebook”', en)
        self.assertIn('Run button (in the right column of the Assistants page)', en)
        bare = in_language('vi', glue.not_run_notice, decision)
        self.assertNotIn('“”', bare)
        self.assertIn('nút Chạy (ở cột bên phải', bare)

    def test_notice_says_nothing_ran_and_how_to_force_it_in_both_languages(self):
        decision = glue.route('sửa quy trình đi')
        vi = in_language('vi', glue.not_run_notice, decision)
        en = in_language('en', glue.not_run_notice, decision)
        self.assertIn('Chưa chạy gì', vi)
        self.assertIn('chạy:', vi)
        self.assertIn('nút Chạy', vi)
        self.assertIn('Nothing was run', en)
        self.assertIn('run:', en)
        for text in (vi, en):
            self.assertNotIn('\u2014', text)
            self.assertNotIn('\u2013', text)
            self.assertNotRegex(text, r'(?<!một )\bmình\b')


class OpenWorkflow(unittest.TestCase):
    PATH = '/brains/Shop/workflows/viet-bai.md'
    META = {'name': 'Viết bài chuyên sâu', 'steps': [
        {'agent': 'nguoi-viet', 'task': 'viết bản thảo về {{input}}'},
        {'agent': 'nguoi-sua', 'task': 'sửa {{prev}}\ncho gọn'},
    ]}

    def test_block_names_the_file_the_steps_and_forbids_running(self):
        workflow = glue.open_workflow(self.PATH, 'viet-bai', lambda path: (self.META, 'thân bài'))
        self.assertEqual(workflow.name, 'Viết bài chuyên sâu')
        block = glue.talk_block(workflow)
        for piece in ('Viết bài chuyên sâu', 'viet-bai', self.PATH, 'nguoi-viet', 'nguoi-sua',
                      'viết bản thảo về {{input}}', 'cho gọn', 'Do not run the workflow'):
            self.assertIn(piece, block)

    def test_unreadable_file_still_gives_the_id_and_the_path(self):
        def broken(path):
            raise OSError('no such file')

        stderr, sys.stderr = sys.stderr, open(os.devnull, 'w', encoding='utf-8')
        try:
            workflow = glue.open_workflow(self.PATH, 'viet-bai', broken)
        finally:
            sys.stderr.close()
            sys.stderr = stderr
        self.assertEqual((workflow.id, workflow.name, workflow.path, len(workflow.steps)),
                         ('viet-bai', 'viet-bai', self.PATH, 0))
        self.assertIn(self.PATH, glue.talk_block(workflow))

    def test_steps_in_an_unexpected_shape_do_not_break_the_chat(self):
        meta = {'name': 'Lạ', 'steps': ['chữ trơn', None, {'agent': 'a'}]}
        workflow = glue.open_workflow(self.PATH, 'la', lambda path: (meta, ''))
        self.assertEqual([step.agent for step in workflow.steps], ['', '', 'a'])


class RunToReply(unittest.TestCase):
    def test_first_brief_goes_through_untouched(self):
        self.assertEqual(glue.brief_with_previous('viết về A', ''), 'viết về A')
        self.assertEqual(glue.brief_with_previous('viết về A', None), 'viết về A')

    def test_follow_up_carries_the_last_result_after_the_brief(self):
        text = in_language('vi', glue.brief_with_previous, 'phần cuối viết ngắn lại', 'BÀI 1')
        self.assertTrue(text.startswith('phần cuối viết ngắn lại\n\n'))
        self.assertTrue(text.endswith('BÀI 1'))
        self.assertIn('LẦN CHẠY TRƯỚC', text)

    def test_finished_run(self):
        outcome, frames = run_through([
            {'type': 'start', 'workflow': 'W', 'steps': 2, 'run_id': 'r1'},
            {'type': 'step_start', 'i': 0, 'agent': 'Người viết', 'task': 't'},
            {'type': 'step_text', 'i': 0, 'content': 'abc'},
            {'type': 'step_done', 'i': 0, 'agent': 'Người viết', 'output': 'o0'},
            {'type': 'step_start', 'i': 1, 'agent': 'Người sửa', 'task': 't'},
            {'type': 'step_done', 'i': 1, 'agent': 'Người sửa', 'output': 'BÀI'},
            {'type': 'done', 'result': 'BÀI'},
        ])
        self.assertEqual((outcome.state, outcome.result, outcome.steps, outcome.run_id),
                         ('done', 'BÀI', 2, 'r1'))
        self.assertEqual([f['content'] for f in frames if f['type'] == 'status'],
                         ['Bước 1/2: Người viết đang làm...', 'Bước 2/2: Người sửa đang làm...'])
        forwarded = [f['event']['type'] for f in frames if f['type'] == 'wf_event']
        self.assertEqual(len(forwarded), 6)
        self.assertNotIn('step_text', forwarded)
        text = in_language('vi', glue.reply, outcome, 2, 41.6)
        self.assertTrue(text.endswith('\n\nBÀI'))
        for piece in ('#2', '2 bước', '42 giây'):
            self.assertIn(piece, text.split('\n')[0])
        self.assertIn('Run #2 ·', in_language('en', glue.reply, outcome, 2, 41.6))

    def test_failed_step_is_named_from_one(self):
        outcome, _ = run_through([
            {'type': 'start', 'steps': 3},
            {'type': 'step_start', 'i': 0, 'agent': 'A'},
            {'type': 'step_done', 'i': 0, 'agent': 'A'},
            {'type': 'step_start', 'i': 1, 'agent': 'B'},
            {'type': 'error', 'i': 1, 'agent': 'B', 'content': 'Hết lượt gói.'},
        ])
        text = in_language('vi', glue.reply, outcome, 1, 3)
        self.assertEqual(outcome.state, 'error')
        self.assertIn('bước 2/3 (B)', text)
        self.assertIn('Hết lượt gói.', text)

    def test_run_that_breaks_off_is_an_error_with_the_step_in_progress(self):
        outcome, _ = run_through([{'type': 'start', 'steps': 2},
                                  {'type': 'step_start', 'i': 0, 'agent': 'A'}])
        text = in_language('vi', glue.reply, outcome, 1, 3)
        self.assertEqual(outcome.state, 'error')
        self.assertIn('đứt giữa chừng', text)
        self.assertIn('bước 1/2 (A)', text)

    def test_waiting_for_approval_says_where_to_approve(self):
        outcome, frames = run_through([
            {'type': 'start', 'steps': 2},
            {'type': 'wait_user', 'node': 'dang', 'prompt': 'đăng bài?', 'task_id': 'tk9', 'code': 'ZZ'},
        ])
        self.assertEqual(outcome.state, 'waiting')
        self.assertTrue(any(f['type'] == 'wf_event' and f['event'].get('code') == 'ZZ' for f in frames))
        vi = in_language('vi', glue.reply, outcome, 1, 3)
        for piece in ('dang', 'đăng bài?', 'trang Cộng sự', 'nút Duyệt'):
            self.assertIn(piece, vi)
        self.assertIn('Assistants page', in_language('en', glue.reply, outcome, 1, 3))

    def test_crash_in_the_app_still_gives_a_message(self):
        text = in_language('vi', glue.crash_reply, 'RuntimeError: hỏng', 0)
        self.assertIn('Quy trình dừng vì lỗi', text)
        self.assertIn('RuntimeError: hỏng', text)

    def test_cancel_closes_the_run(self):
        closed = []

        async def slow():
            try:
                yield {'type': 'start', 'steps': 1}
                await asyncio.sleep(10)
            finally:
                closed.append(True)

        async def ignore(frame):
            pass

        async def cancel_midway():
            task = asyncio.ensure_future(glue.follow(slow(), ignore))
            await asyncio.sleep(0.05)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

        asyncio.run(cancel_midway())
        self.assertEqual(closed, [True])


class Callers(unittest.TestCase):
    """The module is only worth its tests if the turn dispatcher really asks it."""

    @classmethod
    def setUpClass(cls):
        cls.source = main_family_source()

    def test_socket_asks_run_or_answer_with_the_run_button_flag(self):
        self.assertTrue('workflow_chat_glue.route(' in self.source)
        self.assertTrue('bool(payload.get("wf_run"))' in self.source)

    def test_answer_turn_says_at_once_that_nothing_ran_and_carries_the_block(self):
        self.assertTrue('workflow_chat_glue.not_run_notice(wf_decision, wf_name)' in self.source)
        self.assertTrue("wf_block + '\\n\\n' + wf_decision.task" in self.source)

    def test_run_turn_gets_the_brief_without_the_prefix(self):
        found = re.search(r'run_workflow_turn\(\n\s+conv_sid, wf_decision\.task,', self.source)
        self.assertIsNotNone(found)

    def test_no_caller_reaches_past_the_glue_for_whose_chat_it_is(self):
        strays = []
        for path in sorted(SERVER.rglob('*.py')):
            if path.name in ('workflow_chat.py', 'workflow_chat_glue.py'):
                continue
            if 'workflow_chat.chat_target(' in path.read_text(encoding='utf-8'):
                strays.append(path.name)
        self.assertEqual(strays, [])

    def test_run_button_still_sends_its_flag(self):
        dashboard = ROOT / 'dashboard'
        self.assertIn('wf_run: !!(options && options.wfRun)',
                      (dashboard / 'app.js').read_text(encoding='utf-8'))
        self.assertIn('{ wfRun: true }', (dashboard / 'workspace.js').read_text(encoding='utf-8'))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main()
