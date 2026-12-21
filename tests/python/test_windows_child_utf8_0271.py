"""Child processes that Naota launches on Windows write their output as UTF-8.

Run it with: python tests/python/test_windows_child_utf8_0271.py

A Team member on Windows hit this: a one-line Python script that printed Vietnamese sheet names
died with UnicodeEncodeError (cp1252). Each engine CLI takes over the server's environment, so
on Windows importing config adds PYTHONUTF8 and PYTHONIOENCODING to it, while leaving alone any
value the user had already set.
"""

from _paths import SERVER  # noqa: E402
import os
import subprocess
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-utf8-'))

from config import child_utf8_env  # noqa: E402

SAMPLE = 'Tổng hợp - Chi tiết - Đánh giá'
wrong = []


def check(label, passed, detail=''):
    if passed:
        print('ok   ' + label)
        return
    print('FAIL ' + label + (f'  [{detail}]' if detail else ''))
    wrong.append(label)


def check_env_rules():
    added = child_utf8_env({}, os_name='nt')
    check(
        'a Windows child is given UTF-8 mode and UTF-8 for its streams',
        added.get('PYTHONUTF8') == '1' and added.get('PYTHONIOENCODING') == 'utf-8',
        added,
    )
    chosen = {'PYTHONUTF8': '0', 'PYTHONIOENCODING': 'cp1258'}
    after = child_utf8_env(dict(chosen), os_name='nt')
    check('on Windows whatever the user set is left untouched', after == chosen, after)
    check(
        'outside Windows the environment gets nothing extra',
        child_utf8_env({}, os_name='posix') == {},
    )
    text = (SERVER / 'config.py').read_text(encoding='utf-8')
    check(
        'the call happens on import and once more inside apply_tool_env',
        '\nchild_utf8_env()\n' in text and '    child_utf8_env()\n' in text,
    )


def print_sample(env):
    command = [sys.executable, '-c', f"print('{SAMPLE}')"]
    return subprocess.run(command, capture_output=True, env=env)


def check_real_child():
    # The actual symptom: a child Python writing Vietnamese to a pipe whose encoding is cp1252.
    base = {key: val for key, val in os.environ.items() if not key.startswith('PYTHON')}
    broken = print_sample(dict(base, PYTHONIOENCODING='cp1252'))
    fixed = print_sample(child_utf8_env(dict(base, PYTHONIOENCODING=''), os_name='nt'))
    check(
        'with cp1252 the Vietnamese print does crash, just as reported',
        broken.returncode != 0 and b'UnicodeEncodeError' in broken.stderr,
        broken.stderr[-200:],
    )
    check(
        'with the child environment applied the same print comes out as UTF-8',
        fixed.returncode == 0 and fixed.stdout.decode('utf-8').strip() == SAMPLE,
        fixed.stderr[-200:],
    )


check_env_rules()
check_real_child()

if wrong:
    print(f'\nFAIL - {len(wrong)} check(s)')
    raise SystemExit(1)
print('\nOK - test_windows_child_utf8_0271: all pass')
