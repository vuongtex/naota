"""Gate timing: how long one call waits on Naota, and how long the outside AI is told to wait.

Run offline with: python tests/run.py gate_wait

Why: ChatGPT stopped waiting after about ten minutes, so the owner had to tell it by hand to
"check Naota results". One call now waits 45 s instead of 25 (fewer round trips on a long job)
and the advised patience went from 10 to 20 minutes. Each call still has to return inside the
~60 s that many MCP HTTP clients put up with.
"""

import _paths  # noqa: F401
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-gate-wait-'))

import chat_bridge as bridge  # noqa: E402

failed_checks = []


def check(label, passed, detail=''):
    if not passed:
        failed_checks.append(label)
        label += f'  [{detail}]' if detail else ''
    print(('ok   ' if passed else 'FAIL ') + label)


def all_tool_text():
    """Every bridge tool's description and schema joined into one searchable string."""
    return ' '.join(
        str(spec.get('description', '')) + str(spec.get('schema', ''))
        for spec in bridge.TOOLS.values()
    )


per_call = bridge.DEFAULT_WAIT_S
limit = bridge.MAX_WAIT_S
patience = bridge.ADVISED_WAIT_S

check('a single call waits 45 s unless told otherwise', per_call == 45, per_call)
check('the default wait is within the ceiling', per_call <= limit)
check('the ceiling is below the ~60 s an MCP client allows', limit < 60, limit)
check('the outside AI is advised to hold on for 20 minutes', patience == 1200, patience)

described = all_tool_text()
check(
    'tool descriptions mention the new figures',
    'default 45' in described and '20 minutes' in described,
)

if failed_checks:
    print(f'\n{len(failed_checks)} FAILED')
    raise SystemExit(1)
print('\nall ok')
