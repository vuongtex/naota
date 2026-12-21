"""The agy and grok lookups search the folders that the official Windows installers write to.

Run it with: python tests/run.py windows_brain_paths

Caught by the desktop installer smoke test on a clean windows-latest box. Antigravity lands in
%LOCALAPPDATA%\\agy\\bin\\agy.exe and Grok in %USERPROFILE%\\.grok\\bin\\grok.exe, and each one only
adds its folder to the USER PATH stored in the registry. A Naota launched straight after setup
(through the "Open now" button, or from an Explorer window that was already open) keeps the old
PATH. The lookups never searched those two folders, so the Models page reported both brains as
not installed.

The test drops both executables into a disposable home folder, points PATH at nothing, and lets
the server's own lookup functions try to find them.
"""

from _paths import ROOT  # noqa: E402
import os
import sys
import tempfile
from pathlib import Path

not_passed = []


def expect(label, passed, shown=''):
    if passed:
        print('ok   ' + label)
        return
    print('FAIL ' + label + (f'  [{shown}]' if shown else ''))
    not_passed.append(label)


def fake_install(base):
    """Put both installed executables below `base` and point the environment at that layout."""
    home = base / 'home'
    appdata_local = home / 'AppData' / 'Local'
    agy_exe = appdata_local / 'agy' / 'bin' / 'agy.exe'
    grok_exe = home / '.grok' / 'bin' / 'grok.exe'
    for target in (agy_exe, grok_exe):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'MZ')

    state_dir = base / 'state'
    state_dir.mkdir()
    os.environ.update(
        USERPROFILE=str(home),
        HOME=str(home),
        LOCALAPPDATA=str(appdata_local),
        PATH=str(base / 'empty'),  # a folder that is never made
        NAOTA_STATE_DIR=str(state_dir),
    )
    # A pinned binary, or APPDATA, would let a lookup succeed without the folder search we test.
    for variable in ('NAOTA_AGY_BIN', 'NAOTA_GROK_BIN', 'APPDATA'):
        os.environ.pop(variable, None)
    return agy_exe, grok_exe


agy_exe, grok_exe = fake_install(Path(tempfile.mkdtemp()))

# Imported only now, once the environment above is in place.
from antigravity_cli import find_antigravity_cli  # noqa: E402
from claude_cli import _THU_MUC_BIN_WINDOWS  # noqa: E402
from grok_cli import find_grok_cli  # noqa: E402

found_agy = find_antigravity_cli()
# The two labels below are kept word for word: on Windows these checks are red already
# (the lookup returns agy.EXE / grok.EXE), and the red output should stay recognisable.
expect(
    'agy.exe is located under %LOCALAPPDATA%\\agy\\bin although PATH lacks it',
    found_agy == str(agy_exe),
    found_agy,
)
found_grok = find_grok_cli()
expect(
    'grok.exe is located under %USERPROFILE%\\.grok\\bin although PATH lacks it',
    found_grok == str(grok_exe),
    found_grok,
)
expect(
    'the shared Windows folder list that every lookup uses contains both folders',
    r'%LOCALAPPDATA%\agy\bin' in _THU_MUC_BIN_WINDOWS
    and r'%USERPROFILE%\.grok\bin' in _THU_MUC_BIN_WINDOWS,
)
ps1 = (ROOT / 'install.ps1').read_text(encoding='utf-8')
expect(
    'the summary at the end of install.ps1 looks at the same two folders',
    '"agy\\bin"' in ps1 and '".grok\\bin"' in ps1,
)

if not_passed:
    print(f'\n{len(not_passed)} FAILED: ' + ', '.join(not_passed))
    sys.exit(1)
print('\nAll windows_brain_paths checks passed.')
