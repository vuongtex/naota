"""skill_hints: the skill picker wired to real skill folders and to every place that asks it.

    python tests/python/test_skill_hints.py

How well sentences are matched, and the picker's own rules, are test_skill_picker.py. Here: the
quality bar on the synthetic 44-skill brain, files edited or switched off on disk, the ledger that
released versions wrote, trials with frozen skills, and the callers (turn head, preload, tools).
"""

from _paths import ROOT, main_family_source  # noqa: F401  - puts server/ on sys.path
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-skillhints-'))
sys.path.insert(0, str(ROOT / 'tools'))

import skill_hints  # noqa: E402
import skill_router  # noqa: E402
import skill_routing_bench as bench  # noqa: E402

FIXTURE = json.loads(bench.FIXTURE.read_text(encoding='utf-8'))
EMAIL = 'thu-tay-email-sequence'
SUMMARISE = 'tóm tắt video youtube này giúp anh'
SHOOT = 'dựng khoảnh khắc nổi bật phố cổ Hội An'


def brain_with(skills):
    return bench.write_brain(skills, Path(tempfile.mkdtemp(prefix='naota-skillhints-brain-')))


def described(text, body=''):
    return {'name': '', 'group': 'Chung', 'description': text, 'body': body}


def slugs(rows):
    return [row['slug'] for row in rows]


BRAIN = brain_with(FIXTURE['skills'])


class QualityTests(unittest.TestCase):
    def test_the_synthetic_brain_keeps_its_bar(self):
        got = bench.evaluate(BRAIN, FIXTURE['cases'])
        print(bench.report(got))
        self.assertEqual((got['positive'], got['negative']), (54, 8))
        self.assertGreaterEqual(got['new_shown'], 51)
        self.assertGreaterEqual(got['new_top'], 50)
        self.assertGreaterEqual(got['new_load'], 40)
        self.assertLessEqual(got['wrong_load'], 1)
        self.assertLessEqual(got['false'], 2)
        self.assertEqual(got['false_load'], 0)
        self.assertGreater(got['new_shown'], got['old_list'] + 15)


class FilesOnDiskTests(unittest.TestCase):
    def setUp(self):
        self.brain = brain_with(
            {'a': described('Write wedding speeches.'), 'b': described('Plan garden layouts.')}
        )

    def found(self, query):
        return slugs(skill_hints.find(self.brain, query))

    def test_an_edit_counts_at_once(self):
        self.assertEqual(self.found('wedding speech')[:1], ['a'])
        file = self.brain / 'skills' / 'b' / 'SKILL.md'
        text = file.read_text(encoding='utf-8')
        file.write_text(text.replace('Plan garden layouts.', 'Best man toasts.'), encoding='utf-8')
        self.assertEqual(self.found('best man toast')[:1], ['b'])

    def test_a_disabled_skill_is_never_found(self):
        parked = self.brain / 'skills' / '.disabled'
        parked.mkdir()
        (self.brain / 'skills' / 'a').rename(parked / 'a')
        self.assertNotIn('a', self.found('wedding speech'))

    def test_a_broken_file_does_not_hide_the_others(self):
        broken = self.brain / 'skills' / 'broken'
        broken.mkdir()
        (broken / 'SKILL.md').write_bytes(b'---\ndescription: [unclosed\n---\n\xff\xfe')
        self.assertIn('a', self.found('wedding speech'))

    def test_no_brain_is_no_hint(self):
        for nowhere in (None, '', Path('/nonexistent/brain/x')):
            self.assertEqual(skill_hints.suggest(nowhere, 'wedding speech'), '')
            self.assertEqual(skill_hints.find(nowhere, 'wedding speech'), [])
            self.assertEqual(skill_hints.decide(nowhere, 'wedding speech')['action'], 'none')

    def test_the_words_of_the_body_count_too(self):
        brain = brain_with(
            {
                'x': described('Office helper.', '## When to use\n- reconcile supplier invoices\n'),
                'y': described('Garden helper.'),
            }
        )
        self.assertEqual(slugs(skill_hints.find(brain, 'reconcile supplier invoices'))[:1], ['x'])


class LedgerTests(unittest.TestCase):
    def setUp(self):
        picked = ('video-script', 'content-calendar', 'proofread-vietnamese')
        self.brain = brain_with({slug: FIXTURE['skills'][slug] for slug in picked})
        self.file = self.brain / 'Naota' / 'skill-routing.json'

    def test_a_missed_skill_learns_the_request(self):
        self.assertEqual(skill_hints.suggest(self.brain, SHOOT, session='s1'), '')
        skill_hints.loaded(self.brain, 'video-script', 's1')
        saved = json.loads(self.file.read_text(encoding='utf-8'))
        self.assertEqual(saved['skills']['video-script']['learned'][0]['text'], SHOOT)
        later = skill_hints.decide(self.brain, 'khoảnh khắc nổi bật phố cổ')
        self.assertEqual(later['suggested'][:1], ['video-script'])

    def test_the_ledger_of_released_versions_is_read_and_kept(self):
        rows = {
            'video-script': {
                'learned': [{'text': SHOOT, 'n': 2, 'at': 1798335984.9694614}],
                'shown': 3,
                'used': 1,
            },
            'proofread-vietnamese': {'learned': [], 'shown': 7, 'used': 5},
        }
        self.file.parent.mkdir(parents=True, exist_ok=True)
        old = json.dumps({'version': 1, 'skills': rows}, ensure_ascii=False, indent=1)
        self.file.write_text(old, encoding='utf-8')
        choice = skill_hints.decide(self.brain, 'khoảnh khắc nổi bật phố cổ')
        self.assertEqual(choice['suggested'][:1], ['video-script'])
        text = 'chụp hoàng hôn trên đồi chè Mộc Châu'
        skill_hints.suggest(self.brain, text, session='s2')
        skill_hints.loaded(self.brain, 'content-calendar', 's2')
        saved = json.loads(self.file.read_text(encoding='utf-8'))['skills']
        self.assertEqual(saved['video-script']['learned'][0], rows['video-script']['learned'][0])
        self.assertEqual(saved['proofread-vietnamese']['used'], 5)
        self.assertEqual(saved['content-calendar']['learned'][0]['text'], text)


class TrialTests(unittest.TestCase):
    def test_a_bound_task_chooses_among_its_frozen_skills(self):
        frozen = [
            {'slug': 'frozen', 'name': 'frozen', 'group': 'Chung', 'description': 'Write wedding speeches.'}
        ]
        brain = brain_with({'live': described('Write wedding speeches.')})
        with patch.object(skill_router, '_task_metadata', lambda root, lang: frozen):
            choice = skill_hints.decide(brain, 'write a wedding speech')
        self.assertEqual(choice['suggested'], ['frozen'])
        self.assertEqual(
            skill_hints.decide(brain, 'write a wedding speech')['suggested'], ['live']
        )


class TurnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import main

        cls.head = staticmethod(main._skill_turn_head)

    def test_the_head_lists_skills_with_whole_descriptions(self):
        text = 'viết email chăm sóc khách sau khi mua'
        head = self.head(str(BRAIN), 'one', text)
        whole = FIXTURE['skills'][EMAIL]['description']
        self.assertGreater(len(whole), 150)
        self.assertIn(whole, head)
        self.assertIn('naota_use_skill', head)
        self.assertEqual(skill_hints.strip_block(f'{head}\n\n{text}'), text)

    def test_nothing_to_say_is_an_empty_head(self):
        for message in ([{'type': 'image'}], '', None, 'chào em, khoẻ không'):
            self.assertEqual(self.head(str(BRAIN), 's', message), '')

    def test_a_skill_already_loaded_this_turn_is_left_out(self):
        self.assertIn('youtube-summary', self.head(str(BRAIN), 's', SUMMARISE))
        without = self.head(str(BRAIN), 's', SUMMARISE, exclude=('youtube-summary',))
        self.assertNotIn('youtube-summary', without)

    def test_a_follow_up_leans_on_the_history(self):
        history = [
            {'role': 'user', 'content': 'viết kịch bản video tiktok 30 giây'},
            {'role': 'assistant', 'content': '...'},
            {'role': 'user', 'content': 'ok làm tiếp đi'},
        ]
        self.assertIn('video-script', self.head(str(BRAIN), 'new', 'ok làm tiếp đi', history))

    def test_the_api_loop_notes_the_request_without_the_block(self):
        import engine
        import section_select

        head = self.head(str(BRAIN), 's', SUMMARISE)
        engine._note_question([{'role': 'user', 'content': f'{head}\n\n{SUMMARISE}'}])
        self.assertEqual(section_select.QUESTION.get(), SUMMARISE)

    def test_the_words_of_the_block_never_force_a_tool(self):
        import engine

        tools = [{'fn': 'naota_use_skill'}, {'fn': 'naota_schedule'}]

        def forced(text, image=False):
            head = self.head(str(BRAIN), 's', SUMMARISE)
            self.assertTrue(head)
            whole = f'{head}\n\n{text}'
            content = [{'type': 'text', 'text': whole}] if image else whole
            return engine._tool_requirement([{'role': 'user', 'content': content}], tools)

        for image in (False, True):
            self.assertIsNone(forced('Viết lại trang chủ.', image))
            self.assertEqual(forced('xem doanh thu hôm nay', image), 'required')
            self.assertEqual(forced('huỷ hết lịch nhắc uống thuốc', image), 'naota_schedule')

    def test_the_system_prompt_names_the_block(self):
        import main_prompt_rendering
        import skill_picker

        listed = main_prompt_rendering.render_skill_router(
            [{'slug': 'a', 'name': 'A', 'group': 'Chung', 'description': 'x'}], skills_dir='skills'
        )
        self.assertIn(skill_picker.OPEN, listed)
        self.assertTrue(self.head(str(BRAIN), 's', SUMMARISE).startswith(skill_picker.OPEN))

    def test_every_lane_opens_the_turn_with_the_head(self):
        source = main_family_source()

        def lane(name):
            start = source.index(f'async def {name}(')
            return source[start : source.index('\nasync def ', start + 10)]

        for name in ('grok', 'antigravity', 'codex', 'claude'):
            self.assertIn('_with_skills(await t.skills_head(plan), ', lane(f'_turn_lane_{name}'), name)
        self.assertIn('await t.skills_head(', lane('_api_full_turn'))
        self.assertIn('engine_prompt = skill_head + "\\n\\n" + text', source)


class PreloadTests(unittest.TestCase):
    def test_a_clear_request_loads_its_skill_and_a_stray_one_loads_none(self):
        from capability_registry import CapabilityRegistry
        from lazy_skill_runtime import LazySkillSource

        source = LazySkillSource(CapabilityRegistry(Path(tempfile.mkdtemp())))
        menu = source.resolve(BRAIN, 'lên thực đơn bữa cơm gia đình cả tuần, kèm danh sách đi chợ')
        self.assertEqual((menu.action, menu.slug), ('load', 'meal-planner'))
        self.assertEqual(source.resolve(BRAIN, 'doanh thu hôm nay bao nhiêu').action, 'none')


class ToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mcp_hub

        specs, cls.routes = mcp_hub._builtin_tools('full', BRAIN)
        cls.use = [spec for spec in specs if spec['fn'] == 'naota_use_skill']
        cls.lazy = mcp_hub._lazy_tools_and_route([], {}, cls.use, cls.routes, 8, scope=str(BRAIN))[1]

    def call(self, **args):
        return asyncio.run(self.routes['naota_use_skill']['call'](args))

    def test_the_tool_names_skills_without_describing_them(self):
        text, whole = self.use[0]['description'], FIXTURE['skills'][EMAIL]['description']
        self.assertIn(EMAIL, text)
        self.assertNotIn(whole[:60], text)
        self.assertIn('find', self.use[0]['schema']['properties'])

    def test_find_and_a_wrong_name_answer_with_the_closest(self):
        found = self.call(find='chuỗi email chăm sóc khách hàng')
        self.assertIn(FIXTURE['skills'][EMAIL]['description'], found)
        wrong = self.call(name='email-sequence')
        self.assertTrue(wrong.startswith('ERROR'))
        self.assertIn(EMAIL, wrong)
        self.assertTrue(self.call().startswith('ERROR'))

    def test_the_tool_search_lists_skills_that_fit(self):
        search = self.lazy['naota_search_tools']['call']
        answer = json.loads(asyncio.run(search({'query': 'soát lỗi chính tả tiếng Việt'})))
        self.assertIn('proofread-vietnamese', [row['name'] for row in answer['skills']])
        self.assertIn('naota_use_skill', answer['skills_note'])

    def test_find_skills_inside_naota_code(self):
        import code_mode

        ask = {'query': 'dự báo dòng tiền'}
        ran, output = asyncio.run(code_mode._dispatch({}, code_mode.SKILL_SEARCH, ask, str(BRAIN)))
        self.assertTrue(ran)
        self.assertEqual(json.loads(output)[0]['slug'], 'cashflow-forecast')
        self.assertIn('find_skills(', code_mode.DESCRIPTION)
        self.assertIn('def find_skills(', code_mode.CHILD)


if __name__ == '__main__':
    unittest.main()
