"""Where prompt-cache marks go on a Claude request (server/cache_marks.py).

Run with: python tests/run.py cache_marks     (no network)
"""

from _paths import SERVER  # noqa: E402,F401
import copy
import itertools
import json
import random
import unittest

from cache_marks import mark_chat_request, mark_newest_turn, mark_openrouter_system

M5 = {'type': 'ephemeral'}
H1 = {'type': 'ephemeral', 'ttl': '1h'}


def T(text, mark=None):
    b = {'type': 'text', 'text': text}
    return {**b, 'cache_control': dict(mark)} if mark else b


def U(content, role='user'):
    return {'role': role, 'content': content}


def marks(p):
    found = []
    for c in [p.get('tools'), p.get('system')] + [
        m.get('content') for m in p.get('messages') or [] if isinstance(m, dict)
    ]:
        if isinstance(c, list):
            found += [
                b['cache_control'] for b in c if isinstance(b, dict) and b.get('cache_control') is not None
            ]
    return found


def ordered(p):
    ttls = [m.get('ttl', '5m') for m in marks(p)]
    return ttls == sorted(ttls)  # "1h" sorts before "5m"


class Chat(unittest.TestCase):
    def test_plain(self):
        p = {'model': 'm', 'system': 'S', 'messages': [U(c) for c in 'abcd'], 'stream': True}
        before = copy.deepcopy(p)
        for ttl, mark in (('5m', M5), ('1h', H1), ('x', M5), (None, M5)):
            r = mark_chat_request(p, ttl)
            self.assertEqual(
                r, {**p, 'system': [T('S', mark)], 'messages': [U('a')] + [U([T(c, mark)]) for c in 'bcd']}
            )
            self.assertEqual(list(r), list(p))
            self.assertEqual(list(r['system'][0]), ['type', 'text', 'cache_control'])
            self.assertIs(r['messages'][0], p['messages'][0])
            self.assertEqual(p, before)

    def test_spot_moves_back(self):
        img = {'type': 'image', 'source': {'data': 'x'}}
        th = {'type': 'thinking', 'thinking': 't', 'signature': 's'}
        r = mark_chat_request({'messages': [U([img, T('')]), U([T('  '), th, 5], 'assistant')]})
        a, b = (m['content'] for m in r['messages'])
        self.assertEqual(a, [{**img, 'cache_control': M5}, T('')])
        self.assertEqual(b, [T('  ', M5), th, 5])
        self.assertIs(b[1], th)

    def test_window_does_not_slide(self):
        r = mark_chat_request({'messages': [U('a'), U('b'), U(''), U([T('')])]})
        self.assertEqual(r['messages'], [U('a'), U([T('b', M5)]), U(''), U([T('')])])

    def test_priority(self):
        for n, want in ((1, 'dSc'), (2, 'dS'), (3, 'd'), (4, ''), (5, '')):
            p = {
                'tools': [{'name': str(i), 'cache_control': M5} for i in range(n)],
                'system': 'S',
                'messages': [U(c) for c in 'abcd'],
            }
            r = mark_chat_request(p)
            got = {
                b['text']
                for c in [r['system']] + [m['content'] for m in r['messages']]
                if isinstance(c, list)
                for b in c
            }
            self.assertEqual(got, set(want))

    def test_ttl_mix(self):
        tail = [U('a'), U('b'), U('c')]
        r = mark_chat_request(
            {'tools': [{'name': 't', 'cache_control': M5}], 'system': 'S', 'messages': tail}, '1h'
        )
        self.assertEqual(marks(r), [M5] * 4)
        r = mark_chat_request({'system': 'S', 'messages': [U('a'), U([T('b', H1)]), U('c')]})
        self.assertEqual(marks(r), [H1, H1, H1, M5])
        r = mark_chat_request({'system': 'S', 'messages': [U('a'), U([T('b', M5)]), U('c')]}, '1h')
        self.assertEqual(marks(r), [H1, H1, M5, M5])
        r = mark_chat_request({'messages': [U([T('x', H1), T('y')])]})
        self.assertEqual(marks(r), [H1, M5])

    def test_shapes(self):
        for p in (
            {},
            {'messages': None},
            {'messages': []},
            {'system': '', 'messages': []},
            {'system': None, 'messages': [None, 3, {'role': 'user'}, U(7), U(None), U([])]},
            {'messages': 'abc'},
            {'tools': 3, 'system': 4, 'messages': 5},
        ):
            self.assertEqual(mark_chat_request(p), p)
            self.assertIsNot(mark_chat_request(p), p)

    def test_random(self):
        rnd = random.Random(1)
        blocks = [
            T('a'),
            T(''),
            T('a', M5),
            T('a', H1),
            {'type': 'thinking'},
            3,
            None,
            {'type': 'text'},
            {'type': 'tool_result', 'content': [T('n')]},
            {'type': 'odd'},
            {'type': 'image', 'cache_control': None},
        ]
        content = lambda: rnd.choice(
            [
                '',
                ' ',
                'x',
                None,
                1,
                [rnd.choice(blocks) for _ in range(rnd.randrange(4))],
                [rnd.choice(blocks) for _ in range(2)],
            ]
        )
        for _ in range(20000):
            p = {'system': content(), 'messages': [U(content()) for _ in range(rnd.randrange(6))]}
            if rnd.random() < 0.3:
                p['tools'] = [{'name': 't', 'cache_control': rnd.choice([M5, H1])}]
            before, ttl = copy.deepcopy(p), rnd.choice(['5m', '1h'])
            r = mark_chat_request(p, ttl)
            json.dumps(r)
            self.assertEqual(p, before)
            self.assertEqual(r, mark_chat_request(p, ttl))
            self.assertEqual(r, mark_chat_request(r, ttl))
            self.assertLessEqual(len(marks(r)), max(4, len(marks(p))))
            if ordered(p):
                self.assertTrue(ordered(r), (p, r))
            for f in (mark_newest_turn, mark_openrouter_system):
                q = p['messages']
                if f is mark_openrouter_system:
                    q = [{**m, 'role': rnd.choice(['system', 'user'])} for m in q]
                kept = copy.deepcopy(q)
                s = f(q)
                self.assertEqual(q, kept)
                self.assertIsNot(s, q)
                self.assertEqual(f(s), s)
                changed = [i for i, (x, y) in enumerate(zip(q, s)) if x is not y]
                self.assertLessEqual(len(changed), 1)
                self.assertEqual(len(marks({'messages': s})), len(marks({'messages': q})) + len(changed))


class Lists(unittest.TestCase):
    def test_loop_stays_clean(self):
        turns = [U('q')]
        for i in range(8):
            r = mark_newest_turn(turns)
            self.assertEqual(marks({'messages': r}), [M5])
            self.assertIn('cache_control', r[-1]['content'][-1])
            self.assertEqual(marks({'messages': turns}), [])
            self.assertTrue(all(x is y for x, y in zip(r[:-1], turns[:-1])))
            turns += [
                U([{'type': 'tool_use', 'id': str(i)}], 'assistant'),
                U([{'type': 'tool_result', 'content': [T('in')]}] * 3),
            ]

    def test_newest_edges(self):
        for q in ([], [U('a'), U('')], [U('a'), None], [U([T('a', H1)])], [U('a'), {'role': 'user'}]):
            r = mark_newest_turn(q)
            self.assertEqual(r, q)
            self.assertIsNot(r, q)

    def test_openrouter(self):
        q = [
            U('u'),
            U('', 'system'),
            U([T('l')], 'system'),
            {'name': 'n', 'role': 'system', 'content': ' s ', 'z': 1},
            U('t', 'system'),
            4,
        ]
        r = mark_openrouter_system(q)
        self.assertEqual(r[3], {**q[3], 'content': [T(' s ', M5)]})
        self.assertEqual(list(r[3]), list(q[3]))
        self.assertTrue(all(r[i] is q[i] for i in (0, 1, 2, 4, 5)))
        self.assertEqual(mark_openrouter_system(r), r)
        for q in ([], [U('a'), U('t', 'tool')], [U([T('l')], 'system')]):
            self.assertEqual(mark_openrouter_system(q), q)
            self.assertIsNot(mark_openrouter_system(q), q)

    def test_marks_not_shared(self):
        r = mark_chat_request({'system': 'S', 'messages': [U('a'), U('b')]})
        for a, b in itertools.combinations(marks(r), 2):
            self.assertIsNot(a, b)


if __name__ == '__main__':
    unittest.main()
