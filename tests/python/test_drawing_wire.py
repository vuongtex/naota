"""The picture request and its streamed answer (server/drawing_wire.py).

Run with: python tests/run.py drawing_wire     (no network)
"""

import asyncio
import copy
import json
import time
import unittest

from _paths import SERVER  # noqa: E402
import drawing_wire as dw  # noqa: E402

DEPTH = 100_000


def call(result, **extra):
    return {'type': 'image_generation_call', 'result': result, **extra}


def item(result):
    return {'type': 'response.output_item.done', 'item': call(result)}


def sse(event):
    return 'data: ' + json.dumps(event)


class Source:
    """Async line source that records reads and can hang or raise at the end."""

    def __init__(self, lines, end=None):
        self.lines, self.end, self.reads = list(lines), end, 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        self.reads += 1
        if self.lines:
            return self.lines.pop(0)
        if self.end == 'hang':
            await asyncio.sleep(3600)
        if isinstance(self.end, BaseException):
            raise self.end
        raise StopAsyncIteration


def follow(lines, end=None, unfinished=lambda kind: f'generic {kind}'):
    source = Source(lines, end)

    async def run():
        return await asyncio.wait_for(dw.follow_drawing(source, unfinished), 5)

    return asyncio.run(run()), source


class Request(unittest.TestCase):
    def test_brief(self):
        self.assertTrue(dw.DRAWING_BRIEF.isascii())
        self.assertTrue(40 <= len(dw.DRAWING_BRIEF) <= 400)
        self.assertIn('image_generation', dw.DRAWING_BRIEF)

    def test_options(self):
        sizes = {'square': '1024x1024', 'portrait': '1024x1536', 'landscape': '1536x1024'}
        for name, size in sizes.items():
            self.assertEqual(dw.frame_for(f' \t{name.upper()}\n'), (name, size))
        for level in ('low', 'medium', 'high'):
            self.assertEqual(dw.effort_for(f' {level.title()} '), level)
        for odd in (None, '', '  ', 'wide', 3, 0, [], ['low'], {}, {'a': 1}, True, b'low'):
            self.assertEqual(dw.frame_for(odd), ('square', '1024x1024'))
            self.assertEqual(dw.effort_for(odd), 'medium')

    def test_body(self):
        photos = ['data:b', 'data:a', 'data:b']
        body = dw.drawing_request(' p\n', 'S', 'Q', photos, host_model='H', image_model='I')
        self.assertEqual(
            json.loads(json.dumps(body)),
            {
                'model': 'H',
                'store': False,
                'stream': True,
                'instructions': dw.DRAWING_BRIEF,
                'input': [
                    {
                        'type': 'message',
                        'role': 'user',
                        'content': [
                            {'type': 'input_text', 'text': ' p\n'},
                            {'type': 'input_image', 'image_url': 'data:b'},
                            {'type': 'input_image', 'image_url': 'data:a'},
                            {'type': 'input_image', 'image_url': 'data:b'},
                        ],
                    }
                ],
                'tools': [
                    {
                        'type': 'image_generation',
                        'model': 'I',
                        'size': 'S',
                        'quality': 'Q',
                        'output_format': 'png',
                        'background': 'opaque',
                        'partial_images': 1,
                    }
                ],
                'tool_choice': {
                    'type': 'allowed_tools',
                    'mode': 'required',
                    'tools': [{'type': 'image_generation'}],
                },
            },
        )
        self.assertIs(type(body['tools'][0]['partial_images']), int)
        self.assertIs(body['store'], False)
        self.assertEqual(photos, ['data:b', 'data:a', 'data:b'])

    def test_body_is_fresh(self):
        def make(photos=None):
            return dw.drawing_request('p', 's', 'q', photos, host_model='h', image_model='i')

        first = make()
        want = copy.deepcopy(first)
        first['tools'][0].clear()
        first['tool_choice']['tools'][0].clear()
        first['input'][0]['content'].clear()
        self.assertEqual(make(), want)
        self.assertEqual(make([]), want)
        self.assertEqual(len(want['input'][0]['content']), 1)


class Picture(unittest.TestCase):
    def test_places(self):
        for event, want in [
            (item('A'), 'A'),
            ({'type': 'response.completed', 'response': {'output': [call('A'), {}, call('B')]}}, 'B'),
            ([[{'new': {'wrap': call(' A \n')}}]], ' A \n'),
            ({'b': call('A'), 'a': call('B')}, 'B'),
            (call('OUT', inner=call('IN')), 'IN'),
            ({'inner': [call('IN')], **call('OUT')}, 'IN'),
            ([call('A', x=call('B')), call('')], 'B'),
            ({'type': call('T')}, 'T'),
            ({'type': [call('T')], 'result': 'no'}, 'T'),
            (call({'deep': call('X')}), 'X'),
            (call([call('X')]), 'X'),
        ]:
            before = copy.deepcopy(event)
            self.assertEqual(dw.finished_picture(event), want)
            self.assertEqual(event, before)

    def test_none(self):
        for event in (
            None,
            1,
            True,
            'image_generation_call',
            [],
            {},
            call(None),
            call(''),
            call(7),
            call([]),
            call({}),
            {'type': 'image_generation_call'},
            {'type': 'Image_generation_call', 'result': 'A'},
            {'result': 'A'},
            call(None, partial_image_b64='P'),
            {'type': 'response.image_generation_call.partial_image', 'partial_image_b64': 'P'},
        ):
            self.assertIsNone(dw.finished_picture(event))

    def test_deep_and_heavy(self):
        for wrap in (lambda n: [n], lambda n: {'type': n}, lambda n: call(n)):
            node = call('DEEP')
            for _ in range(DEPTH):
                node = wrap(node)
            self.assertEqual(dw.finished_picture(node), 'DEEP')
        big = 'A' * 20_000_000
        started = time.perf_counter()
        self.assertIs(dw.finished_picture(item(big)), big)
        self.assertLess(time.perf_counter() - started, 1)
        wide = [call(str(n)) for n in range(200_000)]
        self.assertEqual(dw.finished_picture(wide), '199999')


class Stream(unittest.TestCase):
    def test_noise(self):
        lines = [
            None,
            '',
            ': ping',
            'event: x',
            'id: 1',
            'DATA: ' + json.dumps(item('no')),
            'data:',
            'data: {bad',
            'data: 5',
            'data: null',
            'data: ' + json.dumps([call('no')]),
            'data: ' + '[' * DEPTH + ']' * DEPTH,
            'data: {"n":' + '9' * 5000 + '}',
            '  data:' + json.dumps(item('A')) + '  ',
            sse({'type': 'response.image_generation_call.partial_image', 'partial_image_b64': 'P'}),
            sse({'type': {'a': 1}}),
            sse({'type': [1]}),
            sse({}),
        ]
        self.assertEqual(follow(lines)[0], ('A', None))

    def test_latest_wins_without_type(self):
        lines = [sse(item('A')), sse({'type': ['odd'], 'x': call('B')}), sse({'y': call('C')})]
        self.assertEqual(follow(lines)[0], ('C', None))

    def test_preview_only_and_empty(self):
        preview = {'type': 'response.image_generation_call.partial_image', 'partial_image_b64': 'P'}
        self.assertEqual(follow([sse(preview)])[0], (None, None))
        self.assertEqual(follow([])[0], (None, None))

    def test_stops_reading(self):
        done = {'type': 'response.completed', 'response': {'output': [call('B')]}}
        for last, want in [
            ('data: [DONE]', ('A', None)),
            ('data:[DONE]', ('A', None)),
            (sse(done), ('B', None)),
            (sse({'type': 'response.completed'}), ('A', None)),
            (sse({'type': 'error', 'message': 'm', 'x': call('no')}), ('A', 'm')),
        ]:
            got, source = follow([sse(item('A')), last], 'hang')
            self.assertEqual(got, want)
            self.assertEqual(source.reads, 2)

    def test_source_errors_pass(self):
        for error in (OSError('cut'), ValueError('v'), RecursionError('r'), asyncio.CancelledError()):
            with self.assertRaises(type(error)):
                follow([sse(item('A'))], error)

    def test_cancel(self):
        async def run():
            task = asyncio.create_task(dw.follow_drawing(Source([], 'hang'), str))
            await asyncio.sleep(0.01)
            task.cancel()
            await task

        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(run())

    def test_error_text(self):
        for kind in ('response.failed', 'response.incomplete', 'response.error', 'error'):
            generic = f'generic {kind}'
            for fields, want in [
                ({'response': {'error': {'message': ' a '}}, 'error': 'b', 'message': 'c'}, ' a '),
                ({'response': {'error': 'a'}}, 'a'),
                ({'response': {'error': {'code': 'x'}}, 'error': {'message': 'b'}}, 'b'),
                ({'response': {'error': {'code': 'x'}}, 'message': 'c'}, 'c'),
                ({'response': {'error': {'message': ' '}}, 'error': '\t', 'message': 'c'}, 'c'),
                ({'response': 'text', 'error': {'message': None}, 'message': 'c'}, 'c'),
                ({'code': 'x', 'message': 'c', 'param': None}, 'c'),
                ({'error': 7}, '7'),
                ({'error': ['x']}, "['x']"),
                ({'error': {'message': {'k': 1}}}, "{'k': 1}"),
                ({'message': True}, 'True'),
                ({'error': 0, 'message': []}, generic),
                ({'response': {'error': {}}, 'error': False, 'message': {}}, generic),
                ({'response': ['x'], 'message': '  '}, generic),
                ({}, generic),
            ]:
                got, _ = follow([sse({'type': kind, **fields})], 'hang')
                self.assertEqual(got, (None, want))
                self.assertIs(type(got[1]), str)

    def test_deep_error_values(self):
        for depth in range(100, 6000, 100):
            for text in ('[' * depth + ']' * depth, '{"a":' * depth + '1' + '}' * depth):
                got, _ = follow(['data: {"type":"error","error":' + text + ',"message":"m"}'])
                self.assertTrue(got == (None, None) or isinstance(got[1], str))


if __name__ == '__main__':
    unittest.main()
