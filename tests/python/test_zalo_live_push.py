"""Personal Zalo accounts are read when naota-zalo says a message came in, not on a timer.

Run it alone with: python tests/run.py zalo_live_push   (offline; the MCP is a fake)

Asked for on 10/11/2026: "when a message arrives, send it over; do not scan on a timer, some
days there is no message at all." From naota-zalo 1.10.0 on, the MCP POSTs a wake-up to
/zalo/push. The read loop read_times the moment one comes in, and an account that pushes and has
nothing waiting is left entirely alone.

What must hold:
  1. zalo_push gives every connection two variables and a token that is fixed for the process,
     and reports `active` only for the MCP session that is alive right now.
  2. An account that has never pushed is still read on every tick, like before.
  3. A pushing account with nothing waiting is NOT read, and the loop stops ticking: it sleeps
     until woken. Only a held turn (released by time) keeps it ticking, and only while held.
  4. A wake-up is read at once (far inside one tick). One that arrives during a read causes
     exactly one extra read.
  5. When a pushing account's process exits, the exit listener wakes the loop and the next read
     brings naota-zalo back. A bot taking or leaving its post, and a saved connection, wake it too.
  6. /zalo/push only takes local calls carrying this process's bearer; an unknown connection
     leaves nothing behind.
  7. `NAOTA_ZALO_PUSH=0` switches all of it off.
"""

from _paths import ROOT
import asyncio
import json
import os
import sys
import tempfile
import time
import types

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-zpush-')
os.environ.pop('NAOTA_ZALO_PUSH', None)
os.environ['NAOTA_PORT'] = '7791'
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import mcp_client  # noqa: E402
import mcp_store  # noqa: E402
import zalo_push  # noqa: E402
import zalo_personal_channel as channel  # noqa: E402

failed_labels = []


def report(label, passed, seen=None):
    """Print an ok/FAIL line; a failure also shows what was observed, in brackets."""
    suffix = f'  [{seen}]' if not passed and seen is not None else ''
    print(f'{"ok  " if passed else "FAIL"} {label}{suffix}')
    if not passed:
        failed_labels.append(label)


def check_push_module():
    """Part 1, zalo_push on its own. Gives back this process's token for the route part."""
    env = zalo_push.env_for('zalo 1/a')
    report(
        'the URL targets this machine and carries the connection, escaped',
        env.get('NAOTA_ZALO_PUSH_URL') == 'http://127.0.0.1:7791/zalo/push?conn=zalo%201%2Fa',
        env,
    )
    report(
        'the token is long and the same on every call (the session identity must not move)',
        len(env.get('NAOTA_ZALO_PUSH_TOKEN', '')) >= 32 and zalo_push.env_for('zalo 1/a') == env,
    )
    report('an empty connection id gives no variables', zalo_push.env_for('') == {})
    token = env['NAOTA_ZALO_PUSH_TOKEN']
    report(
        "this process's bearer passes, in either case",
        zalo_push.token_ok('Bearer ' + token) and zalo_push.token_ok('bearer ' + token),
    )
    rejected = ('Bearer nope', '', token)
    report(
        'a wrong token, an empty one and a token without Bearer are all refused',
        not any(zalo_push.token_ok(header) for header in rejected),
    )

    zalo_push.forget()
    report(
        'before any wake-up: not active and nothing pending',
        not zalo_push.active('c1', 5) and not zalo_push.pending('c1') and not zalo_push.take('c1'),
    )
    wake = {'events': ['ready', 'bogus'], 'version': '1.10.0', 'connected': True}
    stored = zalo_push.note('c1', wake, epoch=5)
    report(
        "the wake-up is stored under the live session's epoch",
        stored['epoch'] == 5
        and stored['events'] == ['ready']
        and stored['version'] == '1.10.0'
        and stored['connected'] is True
        and stored['pending'],
    )
    report(
        'it counts as active for that one session only',
        zalo_push.active('c1', 5)
        and not zalo_push.active('c1', 6)
        and not zalo_push.active('c1', 0)
        and not zalo_push.active('other', 5),
    )
    report(
        'take returns the pending wake-up a single time',
        zalo_push.take('c1') and not zalo_push.take('c1') and not zalo_push.pending('c1'),
    )
    os.environ['NAOTA_ZALO_PUSH'] = '0'
    report(
        'NAOTA_ZALO_PUSH=0: no variables and never active',
        zalo_push.env_for('c1') == {} and not zalo_push.active('c1', 5),
    )
    os.environ.pop('NAOTA_ZALO_PUSH')

    # mcp_store must add the variables at the single place every caller resolves a connection.
    resolver = (ROOT / 'server' / 'mcp_store.py').read_text(encoding='utf-8')
    report(
        'the variables are added where every caller resolves a connection (stdio zalo only)',
        "if conn.get('connector_id') == 'zalo' and (conn.get('transport') or 'http') == 'stdio':\n"
        '        _add_zalo_push_env(env, conn)'
        in resolver
        and "zalo_push.env_for(conn['id'])" in resolver,
    )
    return token


push_token = check_push_module()

# ---- Parts 2 to 5: the real read loop, with very short ticks ---------------------------------
ACCOUNT = {'id': 'zalo-1', 'label': 'Zalo một', 'connector_id': 'zalo'}
TICK = 0.2
# Short waits, all well under TICK / 2 unless noted, named by what they give the loop time for.
READ_DURATION = 0.01  # how long one fake read takes
NUDGE = 0.05  # the loop task reacting to a wake call
READ_WINDOW = 0.08  # a woken read starting and finishing
SETTLE = 0.1
LONG_SETTLE = 0.15  # also covers a read plus the extra read it triggers
HOLD_WINDOW = 0.3  # more than one tick, enough for several flush_counts of a held turn

read_times = []
flush_counts = {'khach': 0, 'chu': 0}
NO_FLUSHES = {'khach': 0, 'chu': 0}
mcp_session = {'alive': True, 'epoch': 3, 'during_read': None}
loop_passes = {'count': 0}


async def let_ticks_pass(count):
    await asyncio.sleep(TICK * count)


async def recording_read(conn):
    """Stands in for doc_mot_lan: logs the time and runs a one-shot hook set by a test."""
    read_times.append(time.time())
    hook, mcp_session['during_read'] = mcp_session['during_read'], None
    if hook:
        hook()
    await asyncio.sleep(READ_DURATION)
    return {'moi': 0, 'trung': 0}


def settings_counting_passes():
    # The loop loads its settings exactly once per pass, so this doubles as a pass counter.
    loop_passes['count'] += 1
    return {'zalo-1': True}


def counting_flush(kind):
    def flush(cid, luc=None):
        flush_counts[kind] += 1
        return 0

    return flush


def push_active_for_fake_session(cid):
    return mcp_session['alive'] and zalo_push.active(cid, mcp_session['epoch'])


STUBS = {
    'doc_mot_lan': recording_read,
    '_ket_noi': lambda: [dict(ACCOUNT)],
    '_cau_hinh': settings_counting_passes,
    'push_active': push_active_for_fake_session,
    '_epoch': lambda conn: mcp_session['epoch'] if mcp_session['alive'] else 0,
    '_history_turn': lambda conn, tt, now=None: None,
    '_soi_tranh_phien': lambda conn: None,
    '_nhan_loi_moi': lambda conn: None,
    'xa_hang_cho': counting_flush('khach'),
    'xa_cho_chu': counting_flush('chu'),
    'NHIP': TICK,
    'NHIP_NHANH': 0.05,
}
originals = {name: getattr(channel, name) for name in STUBS}
genuine_push_active = channel.push_active
for name, stub in STUBS.items():
    setattr(channel, name, stub)


def counters():
    return len(read_times), loop_passes['count']


async def from_timer_to_push():
    # Part 2: an account that has never sent a wake-up is read on the plain timer.
    await let_ticks_pass(4.5)
    timer_reads = len(read_times)
    report('an account that never pushes is read on every tick', 4 <= timer_reads <= 7, timer_reads)
    report(
        'on the timer the read releases held turns, the idle pass does not',
        flush_counts == NO_FLUSHES,
        flush_counts,
    )

    # Parts 3 and 4: its first wake-up ("ready") turns it into a pushing account: one read, then
    # nothing until the next wake-up.
    woken_at = time.time()
    reply = channel.on_push('zalo-1', {'events': ['ready'], 'version': '1.10.0', 'connected': True})
    report(
        'a wake-up for a known connection is accepted', reply == {'ok': True, 'known': True}, reply
    )
    await asyncio.sleep(READ_WINDOW)
    report(
        'that wake-up is read immediately, well inside one tick',
        len(read_times) == timer_reads + 1 and read_times[-1] - woken_at < TICK / 2,
        (len(read_times) - timer_reads, read_times[-1] - woken_at),
    )
    reads_before, passes_before = counters()
    await let_ticks_pass(6)
    report(
        'a pushing account with nothing pending is never read',
        len(read_times) == reads_before,
        len(read_times) - reads_before,
    )
    report(
        'and the loop does not even run: no tick without work',
        loop_passes['count'] == passes_before,
        loop_passes['count'] - passes_before,
    )
    report('nothing on hold, so nothing is flushed', flush_counts == NO_FLUSHES, flush_counts)

    woken_at = time.time()
    channel.on_push('zalo-1', {'events': ['messages'], 'cursor': 9})
    await asyncio.sleep(READ_WINDOW)
    report(
        'a message wake-up causes one immediate read',
        len(read_times) == reads_before + 1 and read_times[-1] - woken_at < TICK / 2,
        (len(read_times) - reads_before, read_times[-1] - woken_at),
    )

    # A wake-up arriving WHILE a read runs must not be lost: it earns exactly one more read.
    reads_before = len(read_times)
    mcp_session['during_read'] = lambda: channel.on_push(
        'zalo-1', {'events': ['messages'], 'cursor': 10}
    )
    channel.on_push('zalo-1', {'events': ['messages'], 'cursor': 9})
    await asyncio.sleep(LONG_SETTLE)
    report(
        'a wake-up during a read is followed by exactly one extra read',
        len(read_times) == reads_before + 2,
        len(read_times) - reads_before,
    )
    passes_before = loop_passes['count']
    await let_ticks_pass(3)
    report(
        'afterwards the loop sleeps again',
        len(read_times) == reads_before + 2 and loop_passes['count'] == passes_before,
        (len(read_times) - reads_before, loop_passes['count'] - passes_before),
    )


async def held_turns_keep_ticking():
    # A turn held from outside the loop keeps it ticking, but only until that turn is released.
    reads_before = len(read_times)
    channel._xep_cho('zalo-1', {'external_chat_id': 'u9', 'created_at': time.time(), 'text': 'alo'})
    report('the held turn is in the queue', ('zalo-1', 'u9') in channel._GOM)
    await asyncio.sleep(HOLD_WINDOW)
    report(
        'a held turn makes the loop tick and flush without reading',
        flush_counts['khach'] >= 2 and len(read_times) == reads_before,
        (flush_counts, len(read_times) - reads_before),
    )
    channel._GOM.clear()  # release the held turn
    await asyncio.sleep(LONG_SETTLE)
    passes_before = loop_passes['count']
    flushes_before = dict(flush_counts)
    await let_ticks_pass(3)
    report(
        'with the turn released the loop goes back to sleep',
        loop_passes['count'] == passes_before and flush_counts == flushes_before,
        (loop_passes['count'] - passes_before, flush_counts),
    )

    channel._giu_cho_chu(
        'zalo-1', {'external_chat_id': 'u7', 'created_at': time.time(), 'text': 'anh ơi'}
    )
    await let_ticks_pass(2.5)
    report(
        'a turn held for the owner keeps the loop ticking at the normal interval',
        flush_counts['chu'] > flushes_before['chu'],
        flush_counts,
    )
    channel._CHO_CHU.clear()
    await let_ticks_pass(1.5)


def fire_save_hooks():
    """What the Connections page triggers after a save."""
    for on_save in list(mcp_store.ON_SAVE):
        on_save()


async def other_wake_ups():
    # Whatever gives the loop new work has to wake it right away.
    triggers = (
        ('a bot taking its post', lambda: channel.dang_ky_bot('zalo-9', object())),
        ('a bot leaving its post', lambda: channel.huy_dang_ky_bot('zalo-9')),
        ('a connection saved on the Connections page', fire_save_hooks),
    )
    for label, trigger in triggers:
        await asyncio.sleep(NUDGE)
        passes_before = loop_passes['count']
        trigger()
        await asyncio.sleep(NUDGE)
        report(
            f'{label} wakes the loop',
            loop_passes['count'] > passes_before,
            loop_passes['count'] - passes_before,
        )
    report(
        'the loop listens for saved connections and for MCP processes that exit',
        channel.wake in mcp_store.ON_SAVE
        and channel._on_mcp_exit in mcp_client.STDIO_EXIT_LISTENERS,
    )


async def process_ends_and_restarts():
    # Part 5: the exit listener wakes the loop; its immediate read is what restarts naota-zalo.
    await asyncio.sleep(SETTLE)
    reads_before = len(read_times)
    mcp_session['alive'] = False
    ended_at = time.time()
    for listener in list(mcp_client.STDIO_EXIT_LISTENERS):
        listener('zalo-1')
    await asyncio.sleep(READ_WINDOW)
    report(
        'a pushing account whose process ended is read at once rather than on a tick',
        len(read_times) >= reads_before + 1 and read_times[reads_before] - ended_at < TICK / 2,
        (len(read_times) - reads_before, read_times[-1] - ended_at),
    )
    passes_before = loop_passes['count']
    channel._on_mcp_exit('some-other-mcp')
    await asyncio.sleep(NUDGE)
    report(
        'the exit of some other MCP process leaves the Zalo loop asleep',
        loop_passes['count'] == passes_before,
        loop_passes['count'] - passes_before,
    )
    # naota-zalo is back: a fresh session that has not pushed anything so far.
    mcp_session['alive'] = True
    mcp_session['epoch'] = 4
    reads_before = len(read_times)
    await let_ticks_pass(2.5)
    report(
        'the restarted process is read on the timer until it sends its own wake-up',
        len(read_times) >= reads_before + 2,
        len(read_times) - reads_before,
    )
    channel.on_push('zalo-1', {'events': ['ready']})
    await asyncio.sleep(SETTLE)
    reads_before, passes_before = counters()
    await let_ticks_pass(3)
    report(
        'after that wake-up it is a pushing account again: no reads, no ticks',
        len(read_times) == reads_before and loop_passes['count'] == passes_before,
        (len(read_times) - reads_before, loop_passes['count'] - passes_before),
    )

    reply = channel.on_push('no-such-conn', {'events': ['messages']})
    report(
        'a wake-up for an unknown connection stores nothing',
        reply == {'ok': True, 'known': False} and zalo_push.state('no-such-conn') == {},
        (reply, zalo_push.state('no-such-conn')),
    )


async def run_read_loop_parts():
    zalo_push.forget()
    channel._TT.clear()
    channel._GOM.clear()
    channel._CHO_CHU.clear()
    channel.start()
    try:
        await from_timer_to_push()
        await held_turns_keep_ticking()
        await other_wake_ups()
        await process_ends_and_restarts()
    finally:
        channel.stop()
        channel._GOM.clear()
        channel._CHO_CHU.clear()
        channel._BOTS.pop('zalo-9', None)


asyncio.run(run_read_loop_parts())
for name, value in originals.items():
    setattr(channel, name, value)

report(
    "without a live MCP session no account is 'pushing' (the genuine check)",
    genuine_push_active('zalo-1') is False,
)

# ---- Part 6: the HTTP route ----------------------------------------------------------------------
import main  # noqa: E402


class WakeRequest:
    """The parts of a Starlette request the /zalo/push handler reads."""

    def __init__(self, host='127.0.0.1', auth='', body=b'{}', headers=None):
        self.client = types.SimpleNamespace(host=host)
        self.headers = {'authorization': auth, **(headers or {})}
        self._raw_body = body

    async def body(self):
        return self._raw_body


delivered = []
genuine_on_push = channel.on_push


def record_delivery(conn, body):
    delivered.append((conn, body))
    return {'ok': True, 'known': True}


channel.on_push = record_delivery


def call_route(conn='zalo-1', **request_fields):
    """Call the handler directly; a plain dict reply means 200."""
    reply = asyncio.run(main.zalo_push_wake(WakeRequest(**request_fields), conn=conn))
    return getattr(reply, 'status_code', 200), reply


def route_status(**request_fields):
    return call_route(**request_fields)[0]


bearer = 'Bearer ' + push_token
try:
    wake = {'events': ['messages'], 'cursor': 3}
    status, reply = call_route(auth=bearer, body=json.dumps(wake).encode())
    report(
        "a local call with this process's bearer reaches the loop",
        status == 200
        and reply == {'ok': True, 'known': True}
        and delivered == [('zalo-1', {'events': ['messages'], 'cursor': 3})],
        (status, delivered),
    )
    delivered.clear()
    report(
        'without the right bearer: 401 and nothing delivered',
        route_status(auth='') == 401 and route_status(auth='Bearer wrong') == 401 and not delivered,
    )
    report(
        'from another machine: 403 whatever the bearer',
        route_status(host='203.0.113.9', auth=bearer) == 403 and not delivered,
    )
    report(
        'via a tunnel or proxy on this machine: 403',
        route_status(auth=bearer, headers={'x-forwarded-for': '203.0.113.9'}) == 403
        and not delivered,
    )
    report(
        'a body above the size limit is refused',
        route_status(auth=bearer, body=b'x' * (main.ZALO_PUSH_MAX_BODY + 1)) == 413
        and not delivered,
    )
    status = route_status(auth=bearer, body=b'not json')
    report(
        'a body that is not JSON is treated as an empty wake-up',
        status == 200 and delivered == [('zalo-1', {})],
        delivered,
    )
finally:
    channel.on_push = genuine_on_push
report(
    'the route needs no session cookie because it checks callers itself',
    '/zalo/push' in main._AUTH_PUBLIC_EXACT,
)

print()
if failed_labels:
    print(f'{len(failed_labels)} FAIL')
    sys.exit(1)
print('ALL PASS')
