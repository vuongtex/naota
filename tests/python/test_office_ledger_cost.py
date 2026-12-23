"""The Office page stays light on a long work ledger (server/office.py over work_log.py).

People leave this page open all day and it asks again every 30 seconds, on servers with 1 or 2 GB of
memory. With a full ledger it once took 10 seconds and 300 MB, because it went through every run each
time. This builds a throwaway ledger an eighth of a full one and goes red when the page
  - reads the whole ledger again to answer (compared with a bare loop over the same file, measured in
    the same process, so a slow machine does not matter), or
  - keeps the runs in memory, or takes them all in at once.

Run:
    python tests/python/test_office_ledger_cost.py
"""

import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2] / 'server'
SIZE = 11_750_000
MOST_MB = 20  # a page holding every run of this ledger takes twice that or more


def private_mb():
    """Memory of this process alone, in MB; None where the system does not tell."""
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD)] + [
                (f'n{i}', ctypes.c_size_t) for i in range(9)
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        read = ctypes.windll.psapi.GetProcessMemoryInfo
        read.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        read(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return counters.n8 / 1e6
    status = Path('/proc/self/status')
    if status.exists():
        for line in status.read_text().splitlines():
            if line.startswith('RssAnon:'):
                return int(line.split()[1]) / 1e3
    return None


def measure(brain: str) -> dict:
    """Runs in a process of its own: everything is loaded before the first memory reading."""
    sys.path.insert(0, str(SERVER))
    import _office_ledger_kit as kit
    import office

    office.build(Path(brain) / 'no-such-brain', kit.NOW, kit.VN)
    before = private_mb()
    peak, done = [before], threading.Event()

    def watch():
        while not done.wait(0.005):
            peak[0] = max(peak[0], private_mb())

    if before is not None:
        threading.Thread(target=watch, daemon=True).start()

    def timed(day):
        start = time.perf_counter()
        page = office.build(Path(brain), kit.NOW, kit.VN, day)
        return time.perf_counter() - start, page

    first, page = timed('')
    again = min(timed('')[0] for _ in range(3))
    old = min(timed('2025-11-07')[0] for _ in range(3))
    done.set()
    kept = None if before is None else private_mb() - before

    def bare_loop():
        start = time.perf_counter()
        with open(Path(brain) / 'Naota' / 'work-log.jsonl', 'rb') as ledger:
            for line in ledger:
                json.loads(line)
        return time.perf_counter() - start

    return {
        'first': first,
        'again': again,
        'old': old,
        'loop': min(bare_loop() for _ in range(3)),
        'kept': kept,
        'peak': None if before is None else peak[0] - before,
        'feed': len(page['feed']),
        'days': len(page['days']),
        'ran': sum(1 for job in page['jobs'] if job['last_run']),
    }


def main() -> int:
    import _office_ledger_kit as kit

    with tempfile.TemporaryDirectory() as folder:
        kit.busy_brain(folder, SIZE)
        child = subprocess.run(
            [sys.executable, __file__, '--measure', folder], capture_output=True, text=True, timeout=300
        )
    if child.returncode:
        print('FAIL the measuring process stopped\n' + child.stderr[-3000:])
        return 1
    got = json.loads(child.stdout.splitlines()[-1])
    print({key: round(value, 3) if isinstance(value, float) else value for key, value in got.items()})
    checks = [
        ('the page shows the ledger it was given', (got['feed'], got['days'], got['ran']) == (30, 30, 60)),
        ('opening it again does not read the ledger again', got['again'] < got['loop'] / 2),
        ('nor does opening a day of last year', got['old'] < got['loop'] / 2),
    ]
    if got['kept'] is None:
        print('skip memory: this system does not report it')
    else:
        checks.append(('the runs are not kept in memory', got['kept'] < MOST_MB))
        checks.append(('nor all taken in at once', got['peak'] < MOST_MB))
    for label, passed in checks:
        print(('ok   ' if passed else 'FAIL ') + label)
    return 0 if all(passed for _label, passed in checks) else 1


if __name__ == '__main__':
    if sys.argv[1:2] == ['--measure']:
        print(json.dumps(measure(sys.argv[2])))
    else:
        sys.exit(main())
