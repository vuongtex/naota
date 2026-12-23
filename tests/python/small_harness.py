"""Named cases, run with `python <file>`: prints each one, exits 1 when any is red."""
import base64
import os
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "server"))
CASES = []


def case(codes):
    def keep(function):
        CASES.append((codes, function))
        return function
    return keep


def folder():
    return tempfile.mkdtemp(prefix="naota-test-")


def seal(text):  # a stand-in for the app's cipher: not readable as it lies on disk
    return "S:" + base64.b16encode(text.encode()).decode()


def unseal(text):
    assert text.startswith("S:")
    return base64.b16decode(text[2:]).decode()


def run():
    red, only = 0, sys.argv[1:]
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    for codes, function in CASES:
        if only and not any(word in codes or word in function.__name__ for word in only):
            continue
        try:
            function()
            print("ok   %-22s %s" % (codes, function.__name__))
        except Exception:
            red += 1
            print("RED  %-22s %s" % (codes, function.__name__))
            traceback.print_exc()
    print("%d cases, %d red" % (len(CASES), red))
    sys.stdout.flush()
    os._exit(1 if red else 0)  # worker threads must not keep a finished run waiting
