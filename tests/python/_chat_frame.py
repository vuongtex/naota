"""Runs a case for the real chat frame (dashboard/chat-*.js) from a Python test.

The page and the server around it are the ones of tests/js/chat_frame_kit.js. `run_case(body)`
takes the body of an async function that may use `assert`, `eq`, `openTab`, `Event`, `load` and
`wiredTab` (the frame joined to the page by the real chat-wiring.js), and returns '' when it went
through, else what went wrong. Without node the case is skipped, as the other Python tests that
need node do.
"""

import shutil
import subprocess

from _paths import ROOT

_HEAD = """
const { assert, openTab, Event, load } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const eq = assert.deepEqual;
(async () => {
"""
_TAIL = """
})().then(() => process.exit(0), (error) => { console.error(error.stack); process.exit(1); });
"""


def run_case(body: str) -> str:
    if not shutil.which('node'):
        print('skipped: this machine has no node')
        return ''
    done = subprocess.run(
        ['node', '-'],
        input=_HEAD + body + _TAIL,
        cwd=ROOT / 'tests' / 'js',
        capture_output=True,
        text=True,
        encoding='utf-8',
        timeout=60,
    )
    return '' if done.returncode == 0 else (done.stderr or done.stdout or 'no output')[-1500:]
