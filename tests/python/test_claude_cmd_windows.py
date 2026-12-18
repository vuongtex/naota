"""Windows: the Claude Agent SDK must never be handed npm's claude.cmd shim. Run
by hand / CI:

    python tests/run.py claude_cmd_windows

Owner report 2026-11-10: after an update every Claude turn died with
"CLIConnectionError: Refusing to execute batch script '...\\npm\\claude.CMD'".
The SDK (which now updates itself inside the 0.2.x series) refuses to spawn a
.cmd/.bat as the CLI, and Naota passed it whatever PATH resolved, which on an
`npm install -g` machine is the shim.

Covers: the native claude.exe is found from the shim (shim text, npm package
layout, native installer), the placeholder stub is skipped, a shim-only machine
lets the SDK use its bundled binary, nothing changes off Windows, and both SDK
call sites go through the one helper.

Touches no network."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-cmdwin-')
os.environ.pop('NAOTA_CLAUDE_CLI', None)
os.environ.pop('NAOTA_CLAUDE_BIN', None)

import claude_cli as cc  # noqa: E402

_breaks = []


def verify(label, good) -> None:
    print(('  ok   ' if good else '  FAIL ') + label)
    if not good:
        _breaks.append(label)


def big_fn(location: Path) -> Path:
    location.parent.mkdir(parents=True, exist_ok=True)
    with open(location, 'wb') as handle:
        handle.truncate(cc._NATIVE_EXE_MIN_BYTES + 10)
    return location


def shim_fn(
    directory: Path, content: str = '@ECHO off\r\nnode cli.js %*\r\n', label: str = 'claude.CMD'
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    pth = directory / label
    pth.write_text(content, encoding='utf-8')
    return pth


_retain = (
    cc._is_windows,
    cc._home_dir,
    cc.tim_binary,
    cc._duong_dan_tim_binary,
    os.environ.get('PATH'),
)
base_dir = Path(tempfile.mkdtemp(prefix='naota-home-'))
cc._home_dir = lambda: base_dir
cc._duong_dan_tim_binary = lambda: ''
os.environ['PATH'] = ''
try:
    # == off Windows nothing changes ==
    cc._is_windows = lambda: False
    s0 = shim_fn(Path(tempfile.mkdtemp()) / 'npm')
    big_fn(s0.parent / 'claude.exe')
    verify(
        'off Windows a .cmd path is returned untouched', cc.native_claude_exe(str(s0)) == str(s0)
    )

    cc._is_windows = lambda: True
    verify(
        'is_batch_script: .CMD from PATHEXT, .bat, trailing dot',
        all(
            cc.is_batch_script(xval) for xval in (r'C:\a\claude.CMD', 'claude.bat', 'claude.cmd. ')
        ),
    )
    verify('is_batch_script: an .exe is not one', not cc.is_batch_script(r'C:\a\claude.exe'))
    verify(
        'a native path passes through',
        cc.native_claude_exe(r'C:\x\claude.exe') == r'C:\x\claude.exe',
    )
    verify('None stays None', cc.native_claude_exe(None) is None)

    # == the shim names the executable (npm's current layout) ==
    d1 = Path(tempfile.mkdtemp()) / 'npm'
    s1_val = shim_fn(
        d1,
        '@ECHO off\r\nSETLOCAL\r\n"%dp0%\\node_modules\\@anthropic-ai\\claude-code\\bin\\claude.exe"   %*\r\n',
    )
    e1_val = big_fn(d1 / 'node_modules' / '@anthropic-ai' / 'claude-code' / 'bin' / 'claude.exe')
    verify(
        'executable named inside the shim is used', cc.native_claude_exe(str(s1_val)) == str(e1_val)
    )

    # == old shim (node cli.js) but the platform package sits beside it ==
    d2 = Path(tempfile.mkdtemp()) / 'npm'
    s2 = shim_fn(
        d2,
        '@ECHO off\r\n"%dp0%\\node.exe" "%dp0%\\node_modules\\@anthropic-ai\\claude-code\\cli.js" %*\r\n',
    )
    big_fn(d2 / 'node.exe')
    e2 = big_fn(d2 / 'node_modules' / '@anthropic-ai' / 'claude-code-win32-x64' / 'claude.exe')
    verify(
        'node.exe in the shim is never mistaken for the CLI; platform package is found',
        cc.native_claude_exe(str(s2)) == str(e2),
    )

    # == placeholder stub is skipped, native installer copy is taken ==
    d3_val = Path(tempfile.mkdtemp()) / 'npm'
    s3_val = shim_fn(d3_val)
    stub_val = d3_val / 'node_modules' / '@anthropic-ai' / 'claude-code' / 'bin' / 'claude.exe'
    stub_val.parent.mkdir(parents=True)
    stub_val.write_bytes(b'MZ stub')
    verify(
        'shim only (stub exe): the shim is returned so direct spawns keep working',
        cc.native_claude_exe(str(s3_val)) == str(s3_val),
    )
    e3_val = big_fn(base_dir / '.local' / 'bin' / 'claude.exe')
    verify(
        "native installer's ~/.local/bin/claude.exe wins over the shim",
        cc.native_claude_exe(str(s3_val)) == str(e3_val),
    )

    # == what the SDK receives ==
    cc.tim_binary = lambda ten: str(s3_val)
    verify('SDK gets the native exe, never the shim', cc.claude_cli_for_sdk() == str(e3_val))
    e3_val.unlink()
    verify(
        'shim-only machine: SDK gets no cli_path and falls back to its bundled claude.exe',
        cc.claude_cli_for_sdk() == '',
    )
    cc.tim_binary = lambda ten: str(s1_val)
    verify(
        'find_claude_cli also prefers the native exe',
        cc.find_claude_cli() == str(e1_val) and cc.claude_cli_for_sdk() == str(e1_val),
    )
    os.environ['NAOTA_CLAUDE_CLI'] = str(s1_val)
    verify(
        'NAOTA_CLAUDE_CLI pointing at a shim is upgraded too',
        cc.claude_cli_for_sdk() == str(e1_val),
    )
    os.environ['NAOTA_CLAUDE_CLI'] = r'C:\py\claude_agent_sdk\_bundled\claude.exe'
    verify("the SDK's own _bundled binary is never passed back", cc.claude_cli_for_sdk() == '')
    os.environ.pop('NAOTA_CLAUDE_CLI')
    cc.tim_binary = lambda ten: None
    verify('no CLI at all gives an empty cli_path', cc.claude_cli_for_sdk() == '')

    # == the pinned engine reads NAOTA_CLAUDE_CLI first: that is where the fix reaches it ==
    def driver_cli_location():
        """Exactly what the pinned ClaudeSDK._options does with cli_path."""
        cc.use_native_claude_for_sdk()
        ch = (os.environ.get('NAOTA_CLAUDE_CLI') or '').strip() or (cc.tim_binary('claude') or '')
        return ch if ch and '_bundled' not in ch.replace('\\', '/') else ''

    _bund_val = cc._sdk_bundled_claude
    try:
        cc.tim_binary = lambda ten: str(s1_val)
        verify('engine gets the native exe, not the shim', driver_cli_location() == str(e1_val))
        verify("it is Naota's own value in the env", cc._SDK_CLI_ENV['set'] == str(e1_val))
        cc.tim_binary = lambda ten: str(e1_val)
        verify(
            'PATH resolves a real exe again: Naota removes its own override',
            driver_cli_location() == str(e1_val) and 'NAOTA_CLAUDE_CLI' not in os.environ,
        )
        cc.tim_binary = lambda ten: str(s3_val)
        stub_bundled = str(
            big_fn(Path(tempfile.mkdtemp()) / 'claude_agent_sdk' / '_bundled' / 'claude.exe')
        )
        cc._sdk_bundled_claude = lambda: stub_bundled
        verify(
            'shim only: engine passes no cli_path, so the SDK runs its bundled claude.exe',
            driver_cli_location() == '' and os.environ.get('NAOTA_CLAUDE_CLI') == stub_bundled,
        )
        os.environ.pop('NAOTA_CLAUDE_CLI', None)
        cc._SDK_CLI_ENV['set'] = ''
        cc._sdk_bundled_claude = lambda: None
        verify(
            'shim only and no bundled exe: nothing is invented (the SDK explains how to fix it)',
            driver_cli_location() == str(s3_val) and 'NAOTA_CLAUDE_CLI' not in os.environ,
        )
        os.environ['NAOTA_CLAUDE_CLI'] = r'D:\tools\claude.exe'
        verify(
            "a user's own NAOTA_CLAUDE_CLI executable is left alone",
            driver_cli_location() == r'D:\tools\claude.exe' and cc._SDK_CLI_ENV['set'] == '',
        )
        os.environ['NAOTA_CLAUDE_CLI'] = str(s1_val)
        verify(
            "a user's NAOTA_CLAUDE_CLI naming a shim is upgraded",
            driver_cli_location() == str(e1_val),
        )
        os.environ.pop('NAOTA_CLAUDE_CLI', None)
        cc._SDK_CLI_ENV['set'] = ''
        cc._is_windows = lambda: False
        cc.tim_binary = lambda ten: str(s1_val)
        verify(
            'off Windows the env is never touched',
            driver_cli_location() == str(s1_val) and 'NAOTA_CLAUDE_CLI' not in os.environ,
        )
        cc._is_windows = lambda: True
    finally:
        cc._sdk_bundled_claude = _bund_val
        os.environ.pop('NAOTA_CLAUDE_CLI', None)
        cc._SDK_CLI_ENV['set'] = ''

    # == the real SDK agrees: what we hand over is not a batch script to it ==
    try:
        from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport as T
        import platform

        _sys_val = platform.system
        platform.system = lambda: 'Windows'
        try:
            cc.tim_binary = lambda ten: str(s1_val)
            verify(
                'SDK refuses the raw shim (the bug) and accepts what Naota now passes',
                T._is_windows_batch_cli(str(s1_val))
                and not T._is_windows_batch_cli(cc.claude_cli_for_sdk()),
            )
        finally:
            platform.system = _sys_val
    except ImportError:
        print('  skip SDK cross-check (claude-agent-sdk too old or absent)')
finally:
    cc._is_windows, cc._home_dir, cc.tim_binary, cc._duong_dan_tim_binary = _retain[:4]
    os.environ['PATH'] = _retain[4] or ''

# == both SDK call sites use the helper ==
driver_name = (SERVER / 'claude_sdk_engine.py').read_text(encoding='utf-8')
speech = (SERVER / 'voice_brain.py').read_text(encoding='utf-8')
code_text = (SERVER / 'claude_cli.py').read_text(encoding='utf-8')
verify(
    'chat engine (pinned source) reads NAOTA_CLAUDE_CLI before PATH',
    'os.environ.get("NAOTA_CLAUDE_CLI")' in driver_name and '"_bundled" not in' in driver_name,
)
verify(
    'the one factory that builds ClaudeSDK applies the fix first',
    'use_native_claude_for_sdk()' in code_text.split('eng = ClaudeSDK(')[0][-600:],
)
verify('voice brain asks claude_cli_for_sdk', 'claude_cli_for_sdk()' in speech)

if _breaks:
    print(f'\nFAIL {len(_breaks)}: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('\nOK - test_claude_cmd_windows: all pass')
