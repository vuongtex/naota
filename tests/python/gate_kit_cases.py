"""Tiny runner shared by the Python tests: python <file>, no pytest."""
import asyncio
import inspect
import json
import os
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "server"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
CASES, CLOSERS, USED = [], [], set()
APP_WORDS = {}
for _code in ("vi", "en"):
    with open(os.path.join(ROOT, "dashboard", "i18n", _code + ".json"), encoding="utf-8") as source:
        APP_WORDS[_code] = json.load(source)
SHELF = tempfile.TemporaryDirectory(prefix="gate-", ignore_cleanup_errors=True)


def folder():
    return tempfile.mkdtemp(dir=SHELF.name)


def case(codes):
    def keep(job):
        CASES.append((codes, job))
        return job
    return keep


def pick(vi, en):
    return en


def words(key):
    """The app's own words, English here, as `pick` above."""
    USED.add(key)
    return APP_WORDS["en"][key]


def until(check, seconds=60, why="condition"):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = check()
        if found:
            return found
        time.sleep(0.03)
    raise AssertionError("timed out waiting for " + why)


def run_all():
    bad, only = 0, sys.argv[1:]
    for codes, job in CASES:
        if only and not any(word in job.__name__ for word in only):
            continue
        begun = time.monotonic()
        try:
            asyncio.run(job()) if inspect.iscoroutinefunction(job) else job()
            print(f"ok    [{codes}] {job.__name__} {time.monotonic() - begun:.1f} s")
        except Exception:
            bad += 1
            print(f"FAIL  [{codes}] {job.__name__}")
            traceback.print_exc(file=sys.stdout)
    print(f"{len(CASES)} cases, {bad} failed")
    sys.stdout.flush()
    for close in CLOSERS:  # Windows cannot remove a file that is still open
        close()
    SHELF.cleanup()
    sys.exit(1 if bad else 0)
