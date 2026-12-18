"""GET /brains: the note count is CAPPED, runs off the event loop, and skips system folders.

    python tests/run.py brains_dem     (no network)

Background: list_brains() used `p.rglob("*.md")` for EVERY brain, walking the whole tree with no
cap and no offload. It measured 136 ms per request on 4 brains / 837 files, growing linearly with
the vault, and the dashboard calls it at BOOT. The same bug had already been diagnosed for
/viec/all and noted in a main.py comment, but /brains was left untouched ever since.

The most important test here is "the event loop still breathes": that is what made the VPS answer
404 for the whole site (a heavy request starved the healthcheck, Docker marked the container
unhealthy, Traefik removed the route)."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

_STATE = tempfile.mkdtemp(prefix='naota-braindem-')
os.environ.setdefault('NAOTA_STATE_DIR', _STATE)
_BRAINS_DIR = tempfile.mkdtemp(prefix='naota-braindem-brains-')
os.environ['BRAINS_DIR'] = _BRAINS_DIR

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import main  # noqa: E402

_failures = []


def record(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _failures.append(name)


BRAINS_ROOT = Path(main.BRAINS_DIR)


if BRAINS_ROOT.resolve() != Path(_BRAINS_DIR).resolve():
    print(
        f'FAIL BRAINS_DIR không trỏ vào thư mục tạm: {BRAINS_ROOT}\n'
        f'     (mong đợi {_BRAINS_DIR}). DỪNG để khỏi ghi rác vào brain thật.'
    )
    sys.exit(1)

BRAINS_ROOT.mkdir(parents=True, exist_ok=True)


def build_brain(brain_name, note_total, n_an=0, sau=0):
    brain_dir = BRAINS_ROOT / brain_name
    (brain_dir / 'notes').mkdir(parents=True, exist_ok=True)
    for idx in range(note_total):
        (brain_dir / 'notes' / f'note-{idx}.md').write_text(f'# ghi chú {idx}\n', encoding='utf-8')
    for idx in range(n_an):
        skill_dir = brain_dir / '.claude' / 'skills' / f'sk-{idx}'
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / 'SKILL.md').write_text('---\nname: x\n---\n', encoding='utf-8')
    if sau:
        skill_dir = brain_dir
        for k in range(sau):
            skill_dir = skill_dir / f'tang{k}'
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / 'that-sau.md').write_text('sâu\n', encoding='utf-8')
    return brain_dir


build_brain('Brain A', 12, n_an=5)
build_brain('Brain B', 3, sau=12)
(BRAINS_ROOT / '.an-di').mkdir(exist_ok=True)


def fetch_brains():
    return asyncio.run(main.list_brains())


def drop_count_cache():
    kept_counts = getattr(main, '_brain_note_counts', None)
    if kept_counts is not None:
        kept_counts.clear()


r = fetch_brains()
brain_name = {brain_row['name']: brain_row for brain_row in r['brains']}

record(
    f'liệt kê 2 brain vừa dựng + Brain Default tự sinh, bỏ qua thư mục ẩn ({sorted(brain_name)})',
    sorted(brain_name) == ['Brain A', 'Brain B', 'Brain Default'],
)
record("thư mục ẩn '.an-di' KHÔNG lọt vào danh sách brain", '.an-di' not in brain_name)
record(
    'đúng một brain được đánh dấu mặc định',
    sum(1 for brain_row in r['brains'] if brain_row['is_default']) == 1,
)


record(
    f"Brain A đếm 12 note, KHÔNG cộng 5 file trong .claude (được {brain_name['Brain A']['notes']})",
    brain_name['Brain A']['notes'] == 12,
)
tat_ca = len(list((BRAINS_ROOT / 'Brain A').rglob('*.md')))
record(f'đối chiếu: rglob đếm tất cả là {tat_ca}, tức đã loại đúng 5 file hệ thống', tat_ca == 17)


record(
    f"Brain B đếm 3 note, file ở tầng 12 nằm ngoài trần độ sâu (được {brain_name['Brain B']['notes']})",
    brain_name['Brain B']['notes'] == 3,
)


that = main._BRAINS_MD_CAP
try:
    main._BRAINS_MD_CAP = 5
    r2 = fetch_brains()
    a = [brain_row for brain_row in r2['brains'] if brain_row['name'] == 'Brain A'][0]
    brain_row = [brain_row for brain_row in r2['brains'] if brain_row['name'] == 'Brain B'][0]
    record(f"chạm trần thì dừng đúng ở trần (được {a['notes']}, trần 5)", a['notes'] == 5)
    record('chạm trần thì gắn cờ notes_capped=True', a['notes_capped'] is True)
    record('chưa chạm trần thì notes_capped=False', brain_row['notes_capped'] is False)
finally:
    main._BRAINS_MD_CAP = that


_count_that = main._count_md
DO_TRE_GIA = 0.15


def _count_capped(scan_root, cap):
    time.sleep(DO_TRE_GIA)
    return _count_that(scan_root, cap)


async def do_do_tre(chay):
    tre = []

    async def nhip():
        while True:
            t = time.perf_counter()
            await asyncio.sleep(0.005)
            tre.append((time.perf_counter() - t) * 1000)

    t_nhip = asyncio.create_task(nhip())
    await asyncio.sleep(0.05)
    await chay()

    await asyncio.sleep(0.02)
    t_nhip.cancel()
    try:
        await t_nhip
    except asyncio.CancelledError:
        pass
    return max(tre) if tre else 0.0


async def _duong_that():
    return await main.list_brains()


async def _duong_dong_bo():
    return main._list_brains_sync()


try:
    main._count_md = _count_capped
    drop_count_cache()
    tre_async = asyncio.run(do_do_tre(_duong_that))
    drop_count_cache()
    tre_sync = asyncio.run(do_do_tre(_duong_dong_bo))
finally:
    main._count_md = _count_that

limit_ms = DO_TRE_GIA * 1000
print(
    f'     (mỗi brain đếm mất {limit_ms:.0f} ms | độ trễ nhịp tim: qua to_thread '
    f'{tre_async:.0f} ms, gọi thẳng trên loop {tre_sync:.0f} ms)'
)


record(
    f'phép đo có răng: gọi thẳng trên loop khoá loop >= {limit_ms:.0f} ms ({tre_sync:.0f} ms)',
    tre_sync >= limit_ms,
)
record(
    f'đường thật KHÔNG khoá loop dù mỗi brain đếm mất {limit_ms:.0f} ms ({tre_async:.0f} ms)',
    tre_async < limit_ms / 2,
)


real_count = main._count_md


def _count_no(scan_root, cap):
    if 'Brain A' in str(scan_root):
        raise OSError('giả lập ổ đĩa lỗi')
    return real_count(scan_root, cap)


try:
    main._count_md = _count_no
    drop_count_cache()
    r3 = fetch_brains()
    ten3 = {brain_row['name']: brain_row for brain_row in r3['brains']}
    record(
        'một brain lỗi khi đếm vẫn được liệt kê (notes=0)',
        'Brain A' in ten3 and ten3['Brain A']['notes'] == 0,
    )
    record('các brain khác vẫn đếm bình thường', ten3['Brain B']['notes'] == 3)
finally:
    main._count_md = real_count


call_log = []


def _count_spy(scan_root, cap):
    call_log.append(str(scan_root))
    return real_count(scan_root, cap)


def note_count_of(result, name):
    return next(brain_row for brain_row in result['brains'] if brain_row['name'] == name)['notes']


try:
    main._count_md = _count_spy
    drop_count_cache()
    first = fetch_brains()
    first_calls = len(call_log)
    record(
        f"a first read counts every brain once ({first_calls} counts for {len(first['brains'])} brains)",
        first_calls == len(first['brains']),
    )
    second = fetch_brains()
    record(
        f'a second read within the fresh window counts nothing ({len(call_log) - first_calls} more counts)',
        len(call_log) == first_calls,
    )
    record(
        'and returns the same numbers',
        [brain_row['notes'] for brain_row in second['brains']]
        == [brain_row['notes'] for brain_row in first['brains']],
    )

    build_brain('Brain C', 4)
    before = len(call_log)
    third = fetch_brains()
    record(
        'a brain that just appeared is listed with its real count',
        note_count_of(third, 'Brain C') == 4,
    )
    record(
        f'and only that one was counted ({len(call_log) - before} counts)',
        len(call_log) - before == 1,
    )

    (BRAINS_ROOT / 'Brain C' / 'notes' / 'extra.md').write_text('# new\n', encoding='utf-8')
    record(
        'inside the window the kept number is served', note_count_of(fetch_brains(), 'Brain C') == 4
    )
    ttl_seconds = getattr(main, '_BRAIN_NOTE_COUNT_TTL_S', None)
    record(
        f'the window is at most one minute ({ttl_seconds})',
        isinstance(ttl_seconds, (int, float)) and 0 < ttl_seconds <= 60,
    )
    real_monotonic = time.monotonic
    try:
        main.time.monotonic = lambda: real_monotonic() + float(ttl_seconds or 0) + 1
        record(
            'after the window the brain is counted again and shows the new note',
            note_count_of(fetch_brains(), 'Brain C') == 5,
        )
    finally:
        main.time.monotonic = real_monotonic

    def _count_fail_once(scan_root, cap):
        raise OSError('disk hiccup')

    drop_count_cache()
    main._count_md = _count_fail_once
    record('a failed count lists the brain with 0', note_count_of(fetch_brains(), 'Brain A') == 0)
    main._count_md = _count_spy
    record('and the next read counts it for real', note_count_of(fetch_brains(), 'Brain A') == 12)

    import shutil

    shutil.rmtree(BRAINS_ROOT / 'Brain C')
    fetch_brains()
    kept_paths = {k[0] for k in getattr(main, '_brain_note_counts', {})}
    record(
        'a deleted brain is dropped from the count memory',
        str(BRAINS_ROOT / 'Brain C') not in kept_paths,
    )
finally:
    main._count_md = real_count

print()
if _failures:
    print(f'FAIL {len(_failures)} test: ' + ', '.join(_failures))
    sys.exit(1)
print('TẤT CẢ PASS')
