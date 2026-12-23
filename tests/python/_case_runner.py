"""Shared by every test file here: finds the code, registers cases, prints each, exits non-zero on red."""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "..", "server")
for folder in (SERVER, os.path.join(SERVER, "routes")):
    sys.path.insert(0, os.path.abspath(folder))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CASES = []


def case(codes):
    """Register a test; `codes` names the requirement it proves."""
    def keep(fn):
        CASES.append((codes, fn))
        return fn
    return keep


def run_cases():
    failed = 0
    for codes, fn in CASES:
        try:
            fn()
            print(f"ok    [{codes}] {fn.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL  [{codes}] {fn.__name__}\n{traceback.format_exc()}")
    print(f"{len(CASES) - failed}/{len(CASES)} passed")
    sys.exit(1 if failed else 0)


def raises(kind, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except kind as err:
        return err
    raise AssertionError(f"expected {kind.__name__}")
