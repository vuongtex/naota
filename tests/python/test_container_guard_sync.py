"""tools/sync_guard.py on made-up compose files.    python tests/run.py container_guard_sync"""
import ast, base64, contextlib, io, json, shutil, subprocess, sys, tempfile  # noqa: E401
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(ROOT / "tools")]
import sync_guard as tool  # noqa: E402
from _fake_docker import play  # noqa: E402

MAIN, HOST = tool.FILES
SOURCE = (ROOT / "docker" / "guard.py").read_text(encoding="utf-8")
SPOT = '    entrypoint: ["python", "-u", "-c"]\n    command:\n      - |\n'
HEAD = ('# %s\nservices:\n  naota:\n    image: x\n    entrypoint: ["sh", "-c"]\n    command:\n      - |\n'
        "        echo hi\n\n  guard:\n    image: python:3.12-alpine\n    # a remark\n    depends_on: [naota]\n" + SPOT)
OLD = "        print('another')\n\n        if 1:\n            pass\n"
TAILS = ("\n  # a remark\n  web:\n    command:\n      - |\n        echo\n", "\n  web:\n    image: y\n",
         "\nvolumes:\n  guard-data:\n", "")


class Repo:
    def __init__(self, main=OLD + TAILS[0], host=OLD + TAILS[2], guard=SOURCE, eol="\n"):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "docker").mkdir()
        texts = {MAIN: HEAD % "ti\u1ebfng Vi\u1ec7t" + main, HOST: HEAD % "plain" + host, "docker/guard.py": guard}
        for name, text in texts.items():
            (self.root / name).write_bytes(text.replace("\n", eol).encode())
        self.start = self.read()

    def read(self): return [(self.root / name).read_bytes().decode() for name in (MAIN, HOST)]

    def run(self, *args):
        tool.ROOT, sys.argv, out = self.root, ["sync_guard.py", *args], io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main()
        assert out.getvalue().isascii()
        return code, out.getvalue()

    def refuses(self, *words):
        for args in ((), ("--check",)):
            code, said = self.run(*args)
            assert code == 2 and all(w in said for w in words), said
            assert self.read() == self.start


def block(guard=SOURCE): return "".join("        " + line + "\n" for line in tool.shrink(guard).split("\n"))


def h22_replaces_the_code_and_nothing_else():
    for old in (OLD, "", block()):
        for tail in TAILS:
            for eol in ("\n", "\r\n"):
                r = Repo(old + tail, old + tail, eol=eol)
                code, said = r.run("--check")
                assert r.read() == r.start and code == (old != block()), said
                assert code == 0 or MAIN in said and HOST in said and "run: python tools/sync_guard.py" in said
                assert r.run()[0] == 0
                want = [(HEAD % t + block() + tail).replace("\n", eol) for t in ("ti\u1ebfng Vi\u1ec7t", "plain")]
                assert r.read() == want
                assert r.run()[0] == 0 and r.read() == want and "in step" in r.run("--check")[1]


def h22_refuses_when_there_is_not_one_place():
    twice = "\n  more:\n" + SPOT + "        pass\n"
    Repo(main=OLD + twice).refuses(MAIN, "found 2")
    Repo(host=OLD + twice).refuses(HOST, "found 2")
    for name in (MAIN, HOST):
        for a, b, word in (("      - |\n        print", "      - >\n        print", "found 0"),
                           ("  guard:", "  other:", "not in the service guard")):
            r = Repo()
            text = (r.root / name).read_text(encoding="utf-8").replace(a, b)
            (r.root / name).write_text(text, encoding="utf-8", newline="\n")
            r.start = r.read()
            r.refuses(name, word)


def h23_characters_that_break_the_paste():
    Repo(guard=SOURCE + 'print("\u0111")\n').refuses("not ASCII", "line ")
    Repo(guard=SOURCE + 'print("%s")\n' % chr(36)).refuses("dollar")
    Repo(host=OLD + "\n# \u0111\n").refuses(HOST, "not ASCII")
    assert Repo(guard=SOURCE + "# \u0111 %s in a comment\n" % chr(36)).run()[0] == 0


def measures(text):  # R1, counted here on its own
    b64, crlf = (lambda t: len(base64.b64encode(t.encode()))), text.replace("\n", "\r\n")
    return [len(text), len(text.encode()), len(json.dumps(text, ensure_ascii=False)) - 2,
            len(json.dumps(text)) - 2 + text.count("/"), b64(text), b64(crlf)]


def h23_size_of_the_hostinger_file():
    # Plain text runs out by count 6 first, slashes by count 4; the others never do.
    for pad, which, over in (("x", 5, 30724), ("/", 3, 30722)):
        base = HEAD % "plain" + block() + "\n#"
        n = next(n for n in range(30000) if measures(base + pad * n)[which] > 30720)
        full = measures(base + pad * n)
        assert full[which] == max(full) == over and max(measures(base + pad * (n - 1))) <= 30720
        assert Repo(host=OLD + "\n#" + pad * (n - 1)).run()[0] == 0
        Repo(host=OLD + "\n#" + pad * n).refuses(HOST, str(over), "%d over" % (over - 30720))
    said = Repo(host=OLD + "\n#" + '"\u0111/' * 20000).run()[1]  # all six over: all six told
    full = measures(HEAD % "plain" + block() + "\n#" + '"\u0111/' * 20000)
    assert all(" is %d," % size in said for size in full), (said, full)
    assert Repo(main=OLD + "\n#" + "x" * 99999).run()[0] == 0  # R6: only Hostinger counts


def h24_n4_n5_the_copy_is_the_same_program():
    code = tool.shrink(SOURCE)
    size = sum(len(line) + 10 for line in code.split("\n"))
    assert code.isascii() and chr(36) not in code and "\t" not in code and size <= 15096
    assert ast.dump(ast.parse(code)) == ast.dump(ast.parse(SOURCE))
    assert "%d bytes, %d to spare" % (size, 15096 - size) in Repo().run()[1]
    odd = 'x = """a\n   # kept\n\n  b"""  # gone\ndef f(\n        a):  # c\n    return "# no", a\n'
    space = {}
    exec(tool.shrink(odd), space)
    assert space["x"] == "a\n   # kept\n\n  b" and space["f"](1) == ("# no", 1)
    real, tool.HEADER = tool.HEADER, "extra = 1"  # a copy that differs is refused
    Repo().refuses("same program")
    tool.HEADER = real
    big = SOURCE + "a = 1\n" * 200
    assert "%d OVER" % (size + 3000 - 15096) in Repo(guard=big).run()[1]
    text = HEAD % "plain" + block() + TAILS[2]
    print("     embedded guard %d bytes; made-up Hostinger file %d by count 6" % (size, measures(text)[5]))


def h22_from_the_command_line_anywhere():
    r = Repo()
    (r.root / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "sync_guard.py", r.root / "tools")
    for args, want in ((["--check"], 1), ([], 0), (["--check"], 0)):
        call = [sys.executable, str(r.root / "tools" / "sync_guard.py"), *args]
        assert subprocess.run(call, cwd=HERE, capture_output=True).returncode == want


if __name__ == "__main__": sys.exit(bool(play(globals())))
