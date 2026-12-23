"""Shared by the test files: a tiny runner, a fake clock, fake requests."""
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "server" / "routes")]
for name in ("NAOTA_STATE_DIR", "NAOTA_SECURE_COOKIE", "NAOTA_ADMIN_PASSWORD", "NAOTA_RESET_2FA", "USER_NAME"):
    os.environ.pop(name, None)

import state_files  # noqa: E402

state_files.HELD_WAITS = (0.001, 0.002, 0.004)
START = 1_800_000_000.0


class Clock:
    def __init__(self, now=START):
        self.now = now

    def __call__(self):
        return self.now


def folder():
    return Path(tempfile.mkdtemp(prefix="naota-test-"))


def request(peer="203.0.113.10", cookies=None, **headers):
    headers = {k.replace("_", "-").lower(): v for k, v in headers.items()}
    return SimpleNamespace(client=SimpleNamespace(host=peer) if peer is not None else None,
                           headers=headers, cookies=cookies or {}, state=SimpleNamespace())


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def refused(action, status, name=None):
    from account_texts import Refused
    try:
        action()
    except Refused as no:
        assert no.status == status and name in (None, no.name), (no.status, no.name)
        return
    raise AssertionError("not refused")


def env(**values):
    """Set variables for one block."""
    from contextlib import contextmanager

    @contextmanager
    def block():
        os.environ.update(values)
        try:
            yield
        finally:
            for name in values:
                os.environ.pop(name, None)
    return block()


def run(cases):
    failed = 0
    for name, case in list(cases.items()):
        if name.startswith("test_") and callable(case):
            try:
                case()
                print("ok  ", name)
            except Exception:
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    print(f"{failed} failed")
    sys.stdout.flush()
    os._exit(1 if failed else 0)
