"""Print what failed lately in NAOTA. Works when the app is stopped or broken."""
import argparse
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True  # `server` is also the default state folder: leave nothing there
# Loaded by path: with `server` on sys.path its files could shadow the standard library.
_spec = importlib.util.spec_from_file_location("health_scan", os.path.join(ROOT, "server", "health_scan.py"))
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)


def folder(argument, variable, default):
    chosen = argument or os.environ.get(variable) or os.path.join(ROOT, default)
    return os.path.abspath(os.path.expanduser(chosen))


def is_inside(path, parent):
    path, parent = Path(os.path.realpath(path)), Path(os.path.realpath(parent))
    # samefile sees through what spelling hides: letter case, short names, mounts
    return any(one == parent or (one.exists() and parent.exists() and one.samefile(parent))
               for one in (path, *path.parents))


def save(target, texts):
    os.makedirs(target, exist_ok=True)
    for name, text in texts.items():
        # Replace, never write through: an old report.json could be a link to a ledger.
        with tempfile.TemporaryDirectory(prefix=".report-", dir=target) as draft:
            with open(os.path.join(draft, name), "w", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
            os.replace(os.path.join(draft, name), os.path.join(target, name))


def main(argv):
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Show what failed lately in NAOTA. Reads only.")
    parser.add_argument("--hours", type=float, default=24, help="how far back to look (default 24)")
    parser.add_argument("--state-dir", help="NAOTA's state folder (default: NAOTA_STATE_DIR, then server/ of the install)")
    parser.add_argument("--brains-dir", help="folder that holds the brains (default: BRAINS_DIR, then brains/ of the install)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--out", help="also save report.json and report.md in this folder, outside the state folder")
    if "--hours" in argv[:-1]:  # argparse would take a value such as -1e3 for an option
        at = argv.index("--hours")
        argv[at:at + 2] = ["--hours=" + argv[at + 1]]
    options = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # a file or a pipe can hold any letter, a screen may not
        piped = not stream.isatty() and not os.environ.get("PYTHONIOENCODING")
        stream.reconfigure(encoding="utf-8" if piped or options.json else None, errors="replace")
    state = folder(options.state_dir, "NAOTA_STATE_DIR", "server")
    brains = folder(options.brains_dir, "BRAINS_DIR", "brains")
    report = core.scan(state, lambda: core.find_brains(brains), options.hours)
    texts = {"report.json": json.dumps(report, ensure_ascii=False, indent=2) + "\n", "report.md": core.as_text(report)}
    if options.out:
        target = os.path.abspath(os.path.expanduser(options.out))
        try:
            if is_inside(target, state):
                raise OSError(f"--out must be outside the state folder ({state})")
            save(target, texts)
        except OSError as error:
            print(f"Not saved: {error}", file=sys.stderr)
    sys.stdout.write(texts["report.json" if options.json else "report.md"])


if __name__ == "__main__":
    main(sys.argv[1:])
