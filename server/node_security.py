"""Warn the owner when the Node.js on this machine predates the newest Node.js security release.

One Node.js hole hits Claude Code, Codex and every MCP server launched through npx at once, since
all of them run on the machine's own Node.js. Our Docker image pins a fixed release, but a native
or Windows install uses whatever Node.js the owner installed, and Naota cannot upgrade it (that
takes sudo, Homebrew or winget). So this module checks ``node --version`` against the first fixed
release of each supported line and builds a single News item that says what to do.

When the next Node.js security release lands, update ``PATCHED``, the ``ADVISORY_*`` constants and
the Dockerfile pin together; tests/python/test_node_security.py fails if they drift apart."""

from __future__ import annotations

import re
import shutil
import subprocess
import time

import localefmt
from winproc import kwargs_no_window

# Release of 2026-10-21: 10 CVEs fixed, among them CVE-2026-111497, an out-of-bounds write in the
# Brotli decoder that fetch() and zlib can reach, enough for remote code execution.
ADVISORY_ID = 'security-nodejs-2026-10'
ADVISORY_DATE = '2026-10-21'
ADVISORY_URL = 'https://nodejs.org/en/blog/vulnerability/october-2026-security-releases'

# Lowest fixed version per supported major. A major missing here that is not newer than every
# listed one (older lines, odd non-LTS lines) is end of life and will never get the fix.
PATCHED = {22: (22, 23, 4), 24: (24, 22, 1), 26: (26, 12, 1)}

_CACHE_SECONDS = 600
_seen = {'checked_at': 0.0, 'version': None}
_TRIPLE = re.compile(r'v?(\d+)\.(\d+)\.(\d+)')

# What to do about it, by install kind, as (Vietnamese, English). Unknown kinds get 'native'.
_FIX_ADVICE = dict(
    docker=(
        'Cập nhật Naota lên bản mới nhất (trang Cài đặt, mục Cập nhật, hoặc chạy ./update.sh trên VPS). '
        'Ảnh Docker mới đã có Node.js 22.23.4.',
        'Update Naota to the latest version (Settings, Updates, or ./update.sh on the VPS). '
        'The new Docker image ships Node.js 22.23.4.',
    ),
    windows=(
        'Mở PowerShell và chạy: winget upgrade OpenJS.NodeJS.LTS (hoặc tải bản LTS ở nodejs.org). '
        'Xong thì khởi động lại Naota.',
        'Open PowerShell and run: winget upgrade OpenJS.NodeJS.LTS (or download the LTS from nodejs.org). '
        'Then restart Naota.',
    ),
    native=(
        'Cài Node.js 22.23.4, 24.22.1, 26.12.1 hoặc mới hơn, ví dụ: brew upgrade node (Mac), '
        'sudo apt-get install --only-upgrade nodejs (Ubuntu dùng NodeSource), nvm install 22 (nvm). '
        'Hoặc chạy lại install.sh. Xong thì khởi động lại Naota.',
        'Install Node.js 22.23.4, 24.22.1, 26.12.1 or newer, for example: brew upgrade node (Mac), '
        'sudo apt-get install --only-upgrade nodejs (Ubuntu with NodeSource), nvm install 22 (nvm). '
        'Or run install.sh again. Then restart Naota.',
    ),
)
# One summary sentence per status; {v} becomes the installed version.
_SUMMARIES = dict(
    eol=(
        'Máy đang chạy Node.js {v}. Dòng này đã hết hỗ trợ nên không có bản vá cho 10 lỗ hổng '
        'công bố ngày 21/10/2026, trong đó có lỗi Brotli cho phép chạy mã từ xa.',
        'This machine runs Node.js {v}. That line is end of life and gets no fix for the 10 '
        'vulnerabilities published on 2026-10-21, including a Brotli flaw that allows remote code execution.',
    ),
    outdated=(
        'Máy đang chạy Node.js {v}, chưa có bản vá ngày 21/10/2026 cho 10 lỗ hổng, trong đó có '
        'lỗi Brotli cho phép chạy mã từ xa.',
        'This machine runs Node.js {v}, without the 2026-10-21 fix for 10 vulnerabilities, '
        'including a Brotli flaw that allows remote code execution.',
    ),
)
_WHO_USES_IT = (
    'Claude Code, Codex và các MCP chạy bằng npx đều dùng Node.js này. ',
    'Claude Code, Codex and npx-based MCP servers all run on this Node.js. ',
)


def parse_version(text: str):
    """Turn a Node.js version line into numbers: 'v22.12.0' becomes (22, 12, 0), anything else None."""
    match = _TRIPLE.search(str(text or ''))
    return tuple(int(part) for part in match.groups()) if match else None


def classify(version) -> str:
    """Return 'ok', 'outdated' (supported line, fix missing) or 'eol' (line that never gets a fix)."""
    line = version[0] if version else None
    if line is None or line > max(PATCHED):
        return 'ok'
    fixed = PATCHED.get(line)
    if fixed is None:
        return 'eol'
    return 'outdated' if tuple(version) < fixed else 'ok'


def _ask_node():
    binary = shutil.which('node')
    output = ''
    if binary:
        try:
            output = subprocess.run(
                [binary, '--version'],
                capture_output=True,
                text=True,
                timeout=5,
                **kwargs_no_window(),
            ).stdout
        except (OSError, subprocess.SubprocessError):
            pass
    return parse_version(output)


def node_version():
    """Version of the ``node`` found on PATH, cached for ten minutes; None if absent or mute.

    A subprocess is spawned here, so async code has to go through asyncio.to_thread."""
    moment = time.monotonic()
    last = _seen['checked_at']
    if last and moment - last < _CACHE_SECONDS:
        return _seen['version']
    found = _ask_node()
    _seen.update(checked_at=moment, version=found)
    return found


def _fix_steps(mode: str) -> str:
    return localefmt.chu(*_FIX_ADVICE.get(mode, _FIX_ADVICE['native']))


def _news_item(state: str, version, mode: str) -> dict:
    tag = 'v' + '.'.join(str(part) for part in version)
    lead_vi, lead_en = _SUMMARIES[state]
    title = localefmt.chu(
        'Node.js trên máy cần cập nhật bản vá bảo mật',
        'Node.js on this machine needs a security update',
    )
    link_text = localefmt.chu('Xem thông báo của Node.js →', 'Read the Node.js advisory →')
    return dict(
        id=f'{ADVISORY_ID}:{tag}',
        kind='security',
        title=title,
        summary=localefmt.chu(lead_vi, lead_en, v=tag),
        body=localefmt.chu(*_WHO_USES_IT) + _fix_steps(mode),
        published_at=ADVISORY_DATE,
        expires_at='',
        priority='high',
        cta=dict(label=link_text, url=ADVISORY_URL),
    )


def notice(version, mode: str):
    """News item for this machine; None when Node.js is already fixed or not installed at all."""
    state = classify(version)
    return None if state == 'ok' else _news_item(state, version, mode)
