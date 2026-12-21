"""The update log page must stay light and be served from a cache.

Background: CHANGELOG.md reached about 939 KB over 680 releases. The old `changelog_index`
re-read and re-parsed the local copy on each call, fetched the same 939 KB from
raw.githubusercontent.com again, parsed that as well, and replied with roughly 923 KB of JSON,
with nothing cached. The Updates page asked twice in a row, so drawing 20 rows cost a local
machine about 2.2 seconds and 1.8 MB. On a VPS far from GitHub that was slow enough that people
took the page for broken, and no error ever showed.

This file holds three promises:
  1. `/changelog` comes in pages (20 releases unless asked otherwise) and `total` counts them all.
  2. Asking again inside the TTL stays off the network; only `refresh=1` forces a fetch.
  3. With GitHub out of reach the page is not empty: it lists the installed release's log.

Run it with `python tests/run.py nhat_ky_cap_nhat_nhanh`.
"""

import _paths  # noqa: F401  - puts server/ on sys.path
import asyncio
import contextlib
import json
import os
import sys
import tempfile
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-changelog-test-')

import main  # noqa: E402

INSTALLED_VERSION = '0.5.0'

failures = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def build_changelog(newest, oldest=1):
    """Fake CHANGELOG text holding releases 0.x.y, counted down from `newest` to `oldest`."""
    numbers = range(newest, oldest - 1, -1)
    return '\n'.join(
        f'## [0.{n // 10}.{n % 10}] - 2026-09-01\n### Sửa lỗi\n- việc số {n}\n' for n in numbers
    )


# Fifty releases are installed; GitHub also lists 0.5.1, which is not installed yet.
LOCAL_CHANGELOG = build_changelog(50)
REMOTE_CHANGELOG = build_changelog(51)

# A pretend network: counts every GET and can be switched off to play an outage.
network = {'count': 0, 'up': True}


async def fake_get(_url):
    network['count'] += 1
    if not network['up']:
        raise OSError('mạng hỏng')
    return SimpleNamespace(status_code=200, text=REMOTE_CHANGELOG)


@contextlib.asynccontextmanager
async def fake_async_client(*_args, **_kwargs):
    yield SimpleNamespace(get=fake_get)


# CI may have no internet, so the real httpx is never reached: main imports this one instead.
sys.modules['httpx'] = SimpleNamespace(AsyncClient=fake_async_client)
main._read_version = lambda: INSTALLED_VERSION
main._CL_LOCAL.update({'sig': ('gia',), 'releases': main._parse_changelog(LOCAL_CHANGELOG)})
main._cl_local_releases = lambda: main._CL_LOCAL['releases']


def forget_cached_lists():
    main._CL_REMOTE.update({'at': 0.0, 'releases': [], 'err': None})
    main._CL_MERGED.update({'key': None, 'data': None})
    network['count'] = 0


def json_size(data):
    return len(json.dumps(data, ensure_ascii=False).encode('utf-8'))


async def page(**query):
    return await main.changelog_index(**query)


async def check_paging():
    first = await page(limit=20, offset=0)
    first_rows = first['releases']
    expect('trang đầu chỉ trả 20 bản, không trả cả kho', len(first_rows) == 20)
    expect('total vẫn là số bản ĐẦY ĐỦ', first['total'] == 51)
    expect('bản mới nhất đứng đầu', first_rows[0]['version'] == '0.5.1')
    expect('latest tính trên danh sách đầy đủ', first['latest'] == '0.5.1')
    expect('biết là có bản mới chưa cài', first['update_available'] is True)
    expect('đánh dấu bản chưa cài', first_rows[0]['installed'] is False)
    expect('đánh dấu bản đang chạy', any(row.get('is_current') for row in first_rows))

    second = await page(limit=20, offset=20)
    second_rows = second['releases']
    expect(
        'trang hai lấy đúng đoạn tiếp theo',
        len(second_rows) == 20 and second_rows[0]['version'] != first_rows[0]['version'],
    )
    expect('trang hai vẫn báo đúng total', second['total'] == 51)
    expect('trang hai nhớ offset đã hỏi', second['offset'] == 20)

    whole = await page(limit=0)
    expect('limit=0 vẫn lấy được tất cả', len(whole['releases']) == 51)


async def check_cache():
    expect('lần đầu có ra mạng đúng một lần', network['count'] == 1)
    for _repeat in range(5):
        await page(limit=20)
    expect('gọi thêm 5 lần nữa KHÔNG ra mạng lần nào', network['count'] == 1)

    await page(limit=20, refresh=True)
    expect('refresh=True mới ép tải lại', network['count'] == 2)


async def check_payload_size():
    one_page = json_size(await page(limit=20))
    full_list = json_size(await page(limit=0))
    expect(
        f'một trang nhẹ hơn hẳn cả kho ({one_page} < {full_list})',
        one_page * 2 < full_list,
    )


async def run_online():
    forget_cached_lists()
    await check_paging()
    await check_cache()
    await check_payload_size()


async def run_offline():
    """GitHub down: the installed releases are still listed and the error is reported."""
    forget_cached_lists()
    network['up'] = False
    try:
        offline = await page(limit=20)
        expect('mất mạng vẫn trả nhật ký của bản đang cài', len(offline['releases']) == 20)
        expect('mất mạng thì nêu lỗi ra chứ không giấu', bool(offline['error']))
        expect('mất mạng thì không bịa ra bản mới', offline['update_available'] is False)
    finally:
        network['up'] = True


asyncio.run(run_online())
asyncio.run(run_offline())

print()
if failures:
    print('ĐỎ: ' + ', '.join(failures))
else:
    print('OK - test_nhat_ky_cap_nhat_nhanh: tất cả pass')
sys.exit(1 if failures else 0)
