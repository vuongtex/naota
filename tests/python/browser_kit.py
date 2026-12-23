"""Tiny runner shared by the browser tests: name the case, run it, count the red ones."""
import asyncio
import inspect
import os
import shutil
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "server"))
sys.path.insert(1, os.path.join(ROOT, "server", "routes"))
SCRATCH = tempfile.mkdtemp(prefix="naota-browser-")  # its own folder: test files run side by side
CASES = []


def case(name):
    def keep(function):
        CASES.append((name, function))
        return function
    return keep


class Skip(Exception):
    pass


def run_all():
    red = 0
    os.makedirs(SCRATCH, exist_ok=True)
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, function in CASES:
        if only not in name:
            continue
        folder = os.path.realpath(tempfile.mkdtemp(prefix="t", dir=SCRATCH))
        try:
            result = function(folder)
            if inspect.isawaitable(result):
                asyncio.run(asyncio.wait_for(result, 60))
            print(f"ok    {name}", flush=True)
        except Skip as why:
            print(f"skip  {name}: {why}", flush=True)
        except BaseException:
            red += 1
            print(f"RED   {name}\n{traceback.format_exc()}", flush=True)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print(f"{red} red")
    sys.exit(1 if red else 0)
