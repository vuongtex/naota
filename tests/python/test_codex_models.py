"""Regression: model ChatGPT của Naota phải đến từ Codex app-server, không từ
list ghim cứng.

    python tests/run.py codex_models

Không chạy Codex thật và không chạm mạng."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import sys

import codex_models as cm  # noqa: E402


_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


class _Input:
    def __init__(self) -> None:
        self.lines = []

    def write(self, value) -> None:
        self.lines.append(value)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass


class _Output:
    def __init__(self, messages) -> None:
        self.lines = iter(json.dumps(xval) + '\n' for xval in messages)

    def readline(self):
        return next(self.lines, '')


class _Proc:
    def __init__(self, messages) -> None:
        self.stdin = _Input()
        self.stdout = _Output(messages)
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self) -> None:
        self.returncode = 0

    def wait(self, timeout=None):
        return self.returncode

    def kill(self) -> None:
        self.returncode = -9


spawned_val = {}


def _stub_popen(argv, **kwargs):
    spawned_val['argv'] = argv
    spawned_val['kwargs'] = kwargs
    process_handle = _Proc(
        [
            {'id': 0, 'result': {'userAgent': 'Codex/test'}},
            {'method': 'notice', 'params': {}},
            {
                'id': 1,
                'result': {
                    'data': [
                        {
                            'id': 'gpt-old',
                            'displayName': 'Old',
                            'hidden': False,
                            'isDefault': False,
                        },
                        {'id': 'gpt-hidden', 'hidden': True, 'isDefault': False},
                        {
                            'id': 'gpt-new',
                            'displayName': 'New',
                            'hidden': False,
                            'isDefault': True,
                            'defaultReasoningEffort': 'low',
                            'supportedReasoningEfforts': [
                                {'reasoningEffort': 'low'},
                                {'reasoningEffort': 'max'},
                            ],
                        },
                        {'id': 'gpt-new', 'hidden': False},
                    ],
                    'nextCursor': None,
                },
            },
        ]
    )
    spawned_val['proc'] = process_handle
    return process_handle


outcome = cm.list_models(timeout=2, cli_path='codex-test', popen_factory=_stub_popen)
verify('spawn đúng app-server', spawned_val['argv'] == ['codex-test', 'app-server'])
verify('default live được đưa lên đầu', outcome['models'] == ['gpt-new', 'gpt-old'])
verify('không lộ model hidden hoặc trùng', 'gpt-hidden' not in outcome['models'])
verify(
    'giữ metadata effort từ Codex',
    outcome['items'][0]['supported_reasoning_efforts'] == ['low', 'max'],
)
verify(
    'trả nguồn và default rõ ràng',
    outcome['source'] == 'codex-app-server' and outcome['default_model'] == 'gpt-new',
)

dispatched = [json.loads(xval) for xval in spawned_val['proc'].stdin.lines]
verify(
    'handshake initialize trước model/list',
    [xval.get('method') for xval in dispatched] == ['initialize', 'initialized', 'model/list'],
)
verify(
    'picker chỉ hỏi model đang hiển thị',
    dispatched[-1]['params']['includeHidden'] is False and dispatched[-1]['params']['limit'] == 100,
)
verify('subprocess luôn được dừng', spawned_val['proc'].returncode == 0)

broken = cm.list_models(
    timeout=2,
    cli_path='codex-test',
    popen_factory=lambda *a, **k: _Proc([{'id': 0, 'error': {'message': 'old CLI'}}]),
)
verify('CLI cũ/lỗi trả None để caller fallback', broken is None)

print()
if _breaks:
    print(f'{len(_breaks)} test HỎNG: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('Tất cả test codex_models đã qua.')
