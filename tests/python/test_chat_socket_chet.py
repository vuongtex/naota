"""A socket that dies silently is noticed by the page and replaced, so "thinking" never counts forever.

    python tests/run.py chat_socket_chet      (offline)

Seen in real use: after a command Naota worked for a while and then went quiet, the
"Naota đang suy nghĩ..." chip kept counting up to five minutes, and only sending the command again
got things moving.

Cause: when the computer sleeps, Wi-Fi changes or the router drops the line, the browser can keep
the WebSocket in the OPEN state and never fire onclose. The turn still finishes on the server (jobs
do not belong to a socket), but the answer has no way back to the page. The old recovery code only
ran after the tab had been hidden for over 20 seconds, which a sleeping machine usually never
reports. Resending "worked" only because writing into the dead socket finally exposed it, and the
replacement socket then fetched the answer that was already waiting.

Pinned by this file: the server answers `ping` with `pong` inside the receive loop without touching
a running turn. The page's half runs in tests/js/test_chat_sending.js (a line that died silently is
replaced within a minute) and test_chat_races.js (M5: a leftover "thinking" chip goes; M21: Stop
also goes out over HTTP /stop).
"""

from _paths import main_family_source  # noqa: E402,F401
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

MAIN_PY = main_family_source()
SERVER_PING_LINE = '            if action == "ping":'
SERVER_STOP_LINE = '            if action == "stop":'

failures = []


def check(name, cond, detail=''):
    if cond:
        print('ok   ' + name)
        return
    print('FAIL ' + name + f'  [{detail!r}]')
    failures.append(name)


# --- the server side
ping_branch_at = MAIN_PY.index(SERVER_PING_LINE)
ping_branch = MAIN_PY[ping_branch_at : ping_branch_at + 400]
check(
    'the server answers ping with pong and keeps receiving',
    'await send_client({"type": "pong"})' in ping_branch
    and 'continue' in ping_branch
    and ping_branch_at < MAIN_PY.index(SERVER_STOP_LINE),
)

print()
if failures:
    print(f'ĐỎ {len(failures)} mục: ' + ', '.join(failures))
    sys.exit(1)
print('Tất cả xanh.')
