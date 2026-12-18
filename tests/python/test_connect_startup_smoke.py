"""After a restart or an update, Naota pings every connection once and tells the
owner what is broken.

    python tests/run.py connect_startup_smoke      (no network; spawns small Python servers)

Case: a connector broke during a container rebuild and nobody knew for three and
a half days. The periodic health sweep only colours the Connections page, which
nobody opens right after an update.

Locked here: one notice listing only the sources that still fail after a second
chance; a source that was merely slow to start (first download) is not reported;
nothing is sent when all is well; a source still starting reads as "starting",
not as an error; Node's MODULE_NOT_FOUND reads as a broken install that Check
repairs, not as a generic start failure."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile
from pathlib import Path

_scratch = Path(tempfile.mkdtemp(prefix='naota-smoke-'))
os.environ['NAOTA_STATE_DIR'] = str(_scratch / 'state')
os.environ['HOME'] = str(_scratch / 'home')
for _entry in ('state', 'home'):
    (_scratch / _entry).mkdir(parents=True, exist_ok=True)

import connect_health  # noqa: E402
import mcp_client  # noqa: E402
import mcp_store  # noqa: E402

HELPER = str(Path(__file__).resolve().parent / '_slow_start_mcp_server.py')
breaks = []


def verify(label2, predicate, specifics='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label2
        + (f'  [{specifics}]' if specifics and not predicate else '')
    )
    if not predicate:
        breaks.append(label2)


def link(cid_val, caption, delay_val=0.0, command_val=None):
    marker_val = _scratch / f'm-{cid_val}'
    marker_val.mkdir(exist_ok=True)
    return {
        'id': cid_val,
        'connector_id': 'custom',
        'label': caption,
        'transport': 'stdio',
        'url': '',
        'command': command_val or sys.executable,
        'args': [HELPER, '--delay', str(delay_val), '--marker', str(marker_val)],
        'headers': {},
        'env': {},
        'secrets': {},
        'config': {},
        'perm': 'readonly',
        'deny_tools': [],
        'enabled': True,
        'auth': None,
    }


notices_val = []


async def alert(text) -> None:
    notices_val.append(text)


connect_health.on_connections_down = alert
connect_health._CHECK_TIMEOUT = 0.5  # one ping; the slow source needs more than that


async def main() -> None:
    good_val = link('good', 'Good source')
    sluggish = link('slow', 'Slow first start', delay_val=1.2)
    broken_val = link('broken', 'Broken source', command_val=str(_scratch / 'no-such-binary'))

    # == one broken, one slow on its first start, one fine ==
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [
        dict(good_val),
        dict(sluggish),
        dict(broken_val),
    ]
    initial = await connect_health.check_one(dict(sluggish))
    verify(
        "first ping of a source still starting reads as 'starting', not as an error",
        initial.get('kind') == 'starting' and not initial.get('ok'),
        initial,
    )
    summary = await connect_health.startup_smoke('9.9.9', retry_after=1.5)
    verify('smoke test checked every enabled source', summary.get('checked') == 3, summary)
    verify(
        'the slow first start got a second chance and is not reported',
        [handle['id'] for handle in summary.get('failed', [])] == ['broken'],
        summary.get('failed'),
    )
    verify('exactly one notice to the owner', len(notices_val) == 1, notices_val)
    text = notices_val[0] if notices_val else ''
    verify(
        'the notice names the broken source and the version',
        'Broken source' in text and '9.9.9' in text and 'Slow first start' not in text,
        text,
    )
    verify(
        'last_smoke() keeps the report for the Connections page',
        connect_health.last_smoke().get('failed') == summary.get('failed'),
    )
    await mcp_client.pool.close_all()

    # == everything fine: no notice at all ==
    notices_val.clear()
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val)]
    summary = await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify(
        'all sources up: no notice',
        summary.get('ok') == 1 and not summary.get('failed') and notices_val == [],
        (summary, notices_val),
    )
    await mcp_client.pool.close_all()

    # == the same failure on two restarts in a row: one notice, not one per restart ==
    notices_val.clear()
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val), dict(broken_val)]
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify('broken after a restart that was clean: reported', len(notices_val) == 1, notices_val)
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify(
        'still the same broken source after the next restart: not reported again',
        len(notices_val) == 1,
        notices_val,
    )
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val)]
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val), dict(broken_val)]
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify('fixed, then broken again: reported again', len(notices_val) == 2, notices_val)
    await mcp_client.pool.close_all()

    # == no dedicated hook: the notice goes through the owner hook main.py already wires ==
    driver_notices = []

    async def driver_alert(text) -> None:
        driver_notices.append(text)

    connect_health.on_connections_down = None
    connect_health.on_engine_down = driver_alert
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val)]
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val), dict(broken_val)]
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify(
        'without a dedicated hook the notice uses the owner hook (on_engine_down)',
        len(driver_notices) == 1 and 'Broken source' in driver_notices[0],
        driver_notices,
    )
    connect_health.on_connections_down = alert
    await mcp_client.pool.close_all()

    # == no notifier wired yet: the failure set is not remembered as told, so a later restart ==
    notices_val.clear()
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val)]
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)  # clean start resets the state
    stored_callback, stored_driver = (
        connect_health.on_connections_down,
        connect_health.on_engine_down,
    )
    connect_health.on_connections_down = None
    connect_health.on_engine_down = None
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val), dict(broken_val)]
    summary = await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify(
        'no notifier wired: the report says nothing was sent',
        summary.get('notified') is False,
        summary,
    )
    verify(
        'and the failure set is not saved as already reported',
        connect_health._last_notified() == [],
        connect_health._last_notified(),
    )
    connect_health.on_connections_down, connect_health.on_engine_down = (
        stored_callback,
        stored_driver,
    )
    summary = await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify(
        'next restart with a notifier: the same failure set is reported after all',
        len(notices_val) == 1
        and 'Broken source' in notices_val[0]
        and summary.get('notified') is True,
        (notices_val, summary.get('notified')),
    )
    verify(
        'and only then is it saved as reported',
        connect_health._last_notified() == ['broken:spawn'],
        connect_health._last_notified(),
    )

    # == a notice that fails to send is not saved as reported either ==
    notices_val.clear()
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val)]
    await connect_health.startup_smoke('9.9.9', retry_after=0.1)

    async def breaking_alert(text) -> None:
        raise RuntimeError('channel down')

    connect_health.on_connections_down = breaking_alert
    mcp_store.resolved = lambda enabled_only=True, *a, **k: [dict(good_val), dict(broken_val)]
    summary = await connect_health.startup_smoke('9.9.9', retry_after=0.1)
    verify(
        'a notice that failed is not saved as reported',
        summary.get('notified') is False and connect_health._last_notified() == [],
        (summary.get('notified'), connect_health._last_notified()),
    )
    connect_health.on_connections_down = alert
    await mcp_client.pool.close_all()

    # == the error text ==
    failure2 = "RuntimeError: process đóng stdout (Error: Cannot find module 'ajv' | code: 'MODULE_NOT_FOUND')"
    npx_link = {'command': 'npx', 'args': ['-y', 'mcp-server-gsc@latest']}
    category, note = connect_health.classify_error(failure2, npx_link)
    verify(
        'MODULE_NOT_FOUND on an npx connector reads as a broken install that Check repairs',
        category == 'install' and 'Kiểm tra' in note,
        (category, note),
    )
    verify('and it has an English text for English screens', note in connect_health._EN)
    # npx_cache leaves a folder touched in the last QUIET_SECONDS alone, so a
    # Check right away would repair nothing: the text says to wait first.
    verify(
        'it tells the user to wait about two minutes before Check (the npx quiet window)',
        'hai phút' in note and 'two minutes' in connect_health._EN.get(note, ''),
        note,
    )
    kind2, _ = connect_health.classify_error(failure2, {'command': 'node', 'args': ['/srv/x.js']})
    verify(
        'not an npx connector: Check cannot repair it, so no such promise',
        kind2 != 'install',
        kind2,
    )


asyncio.run(main())

print()
if breaks:
    print(f'RED {len(breaks)}: ' + '; '.join(breaks[:4]))
    raise SystemExit(1)
print('All green.')
