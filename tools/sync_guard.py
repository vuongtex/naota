# Embeds docker/guard.py in the two compose files, which customers paste whole.
#   python tools/sync_guard.py            write
#   python tools/sync_guard.py --check    only compare
# Exit codes: 0 in step, 1 --check found drift, 2 refused (nothing written).
import argparse
import ast
import io
import json
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = "docker/guard.py"
HOSTINGER = "docker-compose.hostinger.yml"
FILES = ("docker-compose.yml", HOSTINGER)
FILE_LIMIT = 30720  # what the Hostinger panel takes, less room for the owner
CODE_LIMIT = 15096  # the guard's own share of it
INDENT = " " * 8
HEADER = "# NAOTA container guard. Made from docker/guard.py, do not edit here."
SPOT = re.compile(
    r'^    entrypoint: \["python", "-u", "-c"\](\r?\n)'
    r"    command:\r?\n"
    r"      - \|(\r?\n|\Z)", re.M)


class Refused(Exception):
    pass


def shrink(source):
    """Drop comments and blank lines and indent by one space.

    Whole lines and names stay, so the owner can still read what runs.
    """
    lines = source.split("\n")
    cut, level, verbatim = {}, {}, set()
    depth = inside = 0
    skip = (tokenize.NL, tokenize.ENDMARKER)
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        row, col = tok.start
        if tok.type == tokenize.COMMENT:
            cut[row] = col
        elif tok.type == tokenize.INDENT:
            depth += 1
        elif tok.type == tokenize.DEDENT:
            depth -= 1
        elif tok.type == tokenize.NEWLINE:
            inside = 0
        elif tok.type not in skip:
            level.setdefault(row, depth + inside)
            inside = 1
            # The inside of a multi-line string is data, not layout.
            verbatim.update(range(row + 1, tok.end[0] + 1))
    out = [HEADER]
    for row, line in enumerate(lines, 1):
        if row in verbatim:
            out.append(line)
        elif row in level:
            out.append(" " * level[row] + line[:cut.get(row)].strip())
    code = "\n".join(out)
    if ast.dump(ast.parse(code)) != ast.dump(ast.parse(source)):
        raise Refused(f"the embedded copy would not be the same program as {SOURCE}")
    return code


def embed(name, text, code):
    """The compose text with the guard's code replaced, all else untouched."""
    spots = list(SPOT.finditer(text))
    if len(spots) != 1:
        raise Refused(f"{name}: found {len(spots)} places to embed, need exactly one")
    spot = spots[0]
    services = re.findall(r"^  ([^\s#][^:\n]*):", text[:spot.start()], re.M)
    if not services or services[-1].strip("\"'") != "guard":
        raise Refused(f"{name}: the place to embed is not in the service guard")
    eol = spot[1]
    lead = "" if spot[2] else eol
    # The old code ends at its last line with text; blank lines after it stay.
    start = end = pos = spot.end()
    for line in text[start:].split("\n"):
        if line.strip():
            if not line.startswith(INDENT):
                break
            end = pos + len(line.rstrip("\r"))
        pos += len(line) + 1
    tail = eol if end == start else ""
    block = eol.join(INDENT + line if line else "" for line in code.split("\n"))
    return text[:start] + lead + block + tail + text[end:]


def b64(size):
    return (size + 2) // 3 * 4


def sizes(text):
    """The ways the Hostinger panel might be counting; it does not say which."""
    lf = text.replace("\r\n", "\n")
    return {
        "characters": len(text),
        "UTF-8 bytes": len(text.encode()),
        "JSON length": len(json.dumps(text, ensure_ascii=False)) - 2,
        "escaped JSON length": len(json.dumps(text)) - 2 + text.count("/"),
        "base64 length": b64(len(text.encode())),
        "base64 length with CR LF": b64(len(lf.encode()) + lf.count("\n")),
    }


def problems(code, hostinger):
    for row, line in enumerate(code.split("\n"), 1):
        if not line.isascii():
            yield f"embedded guard, line {row}: not ASCII: {line.strip()}"
        if "$" in line:
            yield f"embedded guard, line {row}: Compose would eat the dollar sign: {line.strip()}"
    for row, line in enumerate(hostinger.split("\n"), 1):
        if not line.isascii():
            yield f"{HOSTINGER}, line {row}: not ASCII"
    for what, size in sizes(hostinger).items():
        if size > FILE_LIMIT:
            yield f"{HOSTINGER}: {what} is {size}, {size - FILE_LIMIT} over the limit of {FILE_LIMIT}"


def say(text):
    print(text.encode("ascii", "backslashreplace").decode())


def run(check):
    code = shrink((ROOT / SOURCE).read_bytes().decode("utf-8").replace("\r\n", "\n"))
    size = sum(len(INDENT) + len(line.encode()) + 2 for line in code.split("\n"))
    room = CODE_LIMIT - size
    say(f"embedded guard: {size} bytes, "
        + (f"{room} to spare" if room >= 0 else f"{-room} OVER the budget of {CODE_LIMIT}"))
    # Bytes in, bytes out: the line endings and the encoding are the file's own.
    old = {name: (ROOT / name).read_bytes().decode("utf-8") for name in FILES}
    new = {name: embed(name, old[name], code) for name in FILES}
    found = list(problems(code, new[HOSTINGER]))
    if found:
        raise Refused("\n".join(found))
    changed = [n for n in FILES if old[n].replace("\r\n", "\n") != new[n].replace("\r\n", "\n")]
    for name in changed:
        if check:
            say(f"{name} is out of step, run: python tools/sync_guard.py")
        else:
            (ROOT / name).write_bytes(new[name].encode("utf-8"))
            say(f"updated {name}")
    if not changed:
        say("both compose files are in step")
    return 1 if check and changed else 0


def main():
    parser = argparse.ArgumentParser(description="Embed docker/guard.py in the compose files.")
    parser.add_argument("--check", action="store_true", help="only compare, write nothing")
    try:
        return run(parser.parse_args().check)
    except (Refused, UnicodeDecodeError, SyntaxError, tokenize.TokenError) as e:
        say(f"stopped, no file was changed:\n{e}")
        return 2
    except OSError as e:
        say(f"stopped: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
