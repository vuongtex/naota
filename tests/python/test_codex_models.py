"""The ChatGPT model list comes live from the Codex app-server, never from a fixed table.

    python tests/run.py codex_models

A fake process plays the app-server, so no real Codex starts and no network is touched.
"""

import _paths  # noqa: F401
import io
import json
import sys

import codex_models as cm  # noqa: E402

failures = []

DEFAULT_MODEL = {
    'id': 'gpt-new',
    'displayName': 'New',
    'hidden': False,
    'isDefault': True,
    'defaultReasoningEffort': 'low',
    'supportedReasoningEfforts': [{'reasoningEffort': level} for level in ('low', 'max')],
}
# The model/list reply used below: one older model, one hidden model, the default
# model, then a second copy of the default.
LISTED_MODELS = [
    {'id': 'gpt-old', 'displayName': 'Old', 'hidden': False, 'isDefault': False},
    {'id': 'gpt-hidden', 'hidden': True, 'isDefault': False},
    DEFAULT_MODEL,
    {'id': 'gpt-new', 'hidden': False},
]
HAPPY_TRANSCRIPT = [
    {'id': 0, 'result': {'userAgent': 'Codex/test'}},
    {'method': 'notice', 'params': {}},
    {'id': 1, 'result': {'data': LISTED_MODELS, 'nextCursor': None}},
]


def check(label, passed) -> None:
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


class UnclosableStdin(io.StringIO):
    """Ignores close() so the test can still read back every request the code wrote."""

    def close(self) -> None:
        return None


class FakeAppServer:
    """Just enough of a Popen object for codex_models: stdin, stdout and an exit status."""

    def __init__(self, transcript) -> None:
        self.stdin = UnclosableStdin()
        self.stdout = io.StringIO(''.join(f'{json.dumps(message)}\n' for message in transcript))
        self.returncode = None

    def written(self):
        """Every JSON request the client sent, in order."""
        return [json.loads(line) for line in self.stdin.getvalue().splitlines()]

    def _status(self, *_args, **_kwargs):
        return self.returncode

    poll = _status
    wait = _status

    def _stop(self, code) -> None:
        self.returncode = code

    def terminate(self) -> None:
        self._stop(0)

    def kill(self) -> None:
        self._stop(-9)


class RecordingFactory:
    """Stands in for popen_factory: keeps the argv it got and returns one fake server."""

    def __init__(self, fake) -> None:
        self.server = fake
        self.argv = None

    def __call__(self, argv, **_kwargs):
        self.argv = argv
        return self.server


def fetch(factory):
    return cm.list_models(timeout=2, cli_path='codex-test', popen_factory=factory)


factory = RecordingFactory(FakeAppServer(HAPPY_TRANSCRIPT))
listing = fetch(factory)
check('the app-server subcommand is the one started', factory.argv == ['codex-test', 'app-server'])
check('the live default model comes first', listing['models'] == ['gpt-new', 'gpt-old'])
check('hidden and repeated models are left out', 'gpt-hidden' not in listing['models'])
check(
    'reasoning effort details from Codex are kept',
    listing['items'][0]['supported_reasoning_efforts'] == ['low', 'max'],
)
check(
    'source and default model are reported',
    listing['source'] == 'codex-app-server' and listing['default_model'] == 'gpt-new',
)

sent = factory.server.written()
check(
    'initialize happens before model/list',
    [message.get('method') for message in sent] == ['initialize', 'initialized', 'model/list'],
)
list_params = sent[-1]['params']
check(
    'the picker asks only for visible models',
    list_params['includeHidden'] is False and list_params['limit'] == 100,
)
check('the process is always stopped afterwards', factory.server.returncode == 0)

# A CLI too old (or broken) rejects initialize; the caller then falls back to its own list.
rejecting = FakeAppServer([{'id': 0, 'error': {'message': 'old CLI'}}])
check(
    'an old or broken CLI gives None so the caller can fall back',
    fetch(RecordingFactory(rejecting)) is None,
)

if failures:
    print(f'\n{len(failures)} test HỎNG: ' + ', '.join(failures))
    sys.exit(1)
print('\nTất cả test codex_models đã qua.')
