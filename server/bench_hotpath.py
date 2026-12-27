"""Hand-run stopwatch for the code paths that once blocked the event loop (compare before/after stage 1).

    cd server && python bench_hotpath.py                  # default brain
    cd server && python bench_hotpath.py "D:\\path\\brain" # a specific brain

These numbers are the yardstick for the server restructuring (tai-cau-truc-server). Stage 1 counts as
done once build_system_prompt runs under 40 ms, GET /brains under 10 ms and import main under 1400 ms.

Nothing here passes or fails, so it is deliberately not named test_* and CI never collects it.
Launch it yourself whenever the figures are wanted.

The figures only mean something against real data (leave NAOTA_STATE_DIR unset). All of it reads,
apart from build_system_prompt letting system_sync mirror skills into .claude/skills, which every chat
turn already does, so the bench adds no side effect of its own."""

import contextlib
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

HERE = str(Path(__file__).absolute().parent)
sys.path.insert(0, HERE)

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

REPEAT = 5
_COL = 42


def _ms_since(t0: float) -> float:
    return (perf_counter() - t0) * 1000


def _row(label: str, rest: str) -> None:
    print(f'  {label:<{_COL}} {rest}')


def _timed(fn) -> float:
    t0 = perf_counter()
    fn()
    return _ms_since(t0)


def bench(label, fn, repeat=REPEAT) -> float | None:
    """One untimed warm-up pass (OS cache), then `repeat` timed passes; prints and returns the median.
    Any exception aborts the measurement and gives None."""
    timings = []
    try:
        _timed(fn)
        for _ in range(repeat):
            timings.append(_timed(fn))
    except Exception as exc:
        _row(label, f'LỖI: {type(exc).__name__}: {exc}')
        return None
    mid = median(timings)
    _row(label, f'{mid:8.1f} ms   (min {min(timings):.1f} / max {max(timings):.1f})')
    return mid


def _spawn_ms(snippet: str) -> float:
    return _timed(
        lambda: subprocess.run([sys.executable, '-c', snippet], cwd=HERE, capture_output=True)
    )


def bench_import_main() -> float:
    """Runs in fresh child processes (this one already holds main) and subtracts a bare interpreter
    start, leaving only what `import main` itself costs."""
    bare = median(_spawn_ms('pass') for _ in range(3))
    full = median(_spawn_ms('import main') for _ in range(3))
    _row(
        'import main (trừ khởi động interpreter)',
        f'{full - bare:8.1f} ms   (interpreter trần {bare:.0f} ms)',
    )
    return full - bare


def _print_size(root, skill_router) -> None:
    try:
        md_count = sum(1 for _ in Path(root).rglob('*.md'))
        skill_count = len(skill_router.list_skills(root))
    except Exception as exc:
        print(f'Quy mô: không đếm được ({exc})\n')
    else:
        print(f'Quy mô: {md_count} file .md, {skill_count} skill\n')


_BASELINE_NOTE = (
    '  Số dưới đây là thời gian CPU/đĩa của từng hàm. Với các hàm đã chuyển sang',
    '  to_thread thì con số này KHÔNG còn là thời gian chặn event loop - phần đó',
    '  được đo riêng bằng độ trễ nhịp tim trong test_brains_dem và test_kanban_snapshot.',
)


def _print_baseline(prompt_ms) -> None:
    print('\n== Đối chiếu với baseline giai đoạn 1 (brain 623 md / 30 skill) ==')
    print('\n'.join(_BASELINE_NOTE))
    print(
        '  build_system_prompt: không đo được'
        if prompt_ms is None
        else f'  build_system_prompt   baseline 150,8 ms -> nay {prompt_ms:.1f} ms   (đích < 60)'
    )
    print('  GET /brains           baseline 136,1 ms  (nay chạy trong thread)')
    print('  import main           baseline 2.263 ms  (đích < 1.400)')


def _main() -> None:
    brain_name = sys.argv[1] if len(sys.argv) > 1 else 'brain'

    print('Nạp main...', flush=True)
    t0 = perf_counter()
    import main
    import plugins_host
    import skill_router
    import usage_store

    print(f'  (lần nạp trong tiến trình này: {_ms_since(t0):.0f} ms)\n')

    brain_dir = main._brain_root(brain_name)
    print(f'Brain: {brain_dir}')
    _print_size(brain_dir, skill_router)

    print(
        '== Đường nóng system prompt (chạy mỗi lượt chat, mỗi task, mỗi nhắc hẹn, mỗi tick loop) =='
    )
    prompt_ms = bench('build_system_prompt()', lambda: main.build_system_prompt(brain_name))
    for label, step in (
        ('  skill_router.list_skills()', lambda: skill_router.list_skills(brain_dir)),
        ('  plugins_host.describe()', lambda: plugins_host.describe(str(brain_dir))),
        ('  _gather_capabilities()', lambda: main._gather_capabilities(brain_dir)),
        ('  _naota_capability_summary()', lambda: main._naota_capability_summary(brain_name)),
        ('  _skill_router_block()', lambda: main._skill_router_block(brain_name, brain_dir)),
    ):
        bench(label, step)

    print('\n== Endpoint dashboard gọi lúc boot ==')
    # Time the plain core rather than the route handler: the handler only wraps
    # `await to_thread(core)`, so going through it would fold loop set-up and a thread hop into the
    # figure and revive the call-the-handler-directly habit that test_handler_khong_goi_truc_tiep guards.
    bench('GET /brains (_list_brains_sync)', lambda: main._list_brains_sync())

    print('\n== Truy vấn usage (chạy trong to_thread, KHÔNG còn chặn loop) ==')
    bench('usage summary', lambda: usage_store.service().reports.summary())
    bench('usage insights', lambda: usage_store.service().reports.insights())

    print('\n== Chi phí khởi động ==')
    bench_import_main()

    _print_baseline(prompt_ms)


if __name__ == '__main__':
    _main()
