"""Searching through the public tool (ai-sua-file: H24-H29, L3-15, L3-16, L3-18, L3-19)."""
import asyncio
import os
import time

from undo_files_kit import Room, case, has, lacks, link, main, same, vi

from file_search import SKIP_DIRS, expand_braces
from file_tools import FULL, FileTools, Turn

ROOM = Room()
TOOLS = FileTools()


def turn(**kw):
    return Turn(**{**dict(brain=ROOM("nao"), workspaces=[ROOM("duan")], session="s", level=FULL, is_bot=False, pick=vi,
                          sealed=lambda p: "", secret=lambda p: os.path.basename(p) == ".env", protected=lambda r: False), **kw})


def find(pattern, opts=None, **args):
    return asyncio.run(TOOLS.search_files(turn(**(opts or {})), {"pattern": pattern, **args}))


def rows(text):
    return [r for r in text.split("\n\n")[0].split("\n") if r]


@case("H24 H28 content: path:line:text, expression or plain text, path usable by the reader")
def _():
    ROOM.put("nao/n.md", "trong nao\n")
    ROOM.put("duan/don.py", 'a\n\n\n    s += d["gia"]\r\n')
    same(find(r'd\["gia"\]'), 'don.py:4:    s += d["gia"]')
    same(find('d["gia"'), 'don.py:4:    s += d["gia"]', "not an expression: found as plain text")
    ROOM.put("nao/trung.txt", "o nao")
    ROOM.put("duan/trung.txt", "o du an")
    path = find("o du an").split(":1:")[0]
    has(asyncio.run(TOOLS.read_file(turn(), {"path": path})), "o du an")


@case("H24 names: pattern or a piece of the name; L3-18 an unknown target means content")
def _():
    ROOM.put("duan/src/Gio.ts", "x")
    ROOM.put("duan/src/gio.css", "x")
    same(rows(find("*.ts", target="files")), ["src/Gio.ts"])
    same(rows(find("gio", target="files")), ["src/gio.css", "src/Gio.ts"])
    same(rows(find("src/*.css", target="files")), ["src/gio.css"])
    has(find("gia", target="gi-do"), "don.py:4:")
    has(find(""), "ERROR")


@case("H25 file filter, lines around, pages that join without a gap (L3-15)")
def _():
    ROOM.put("duan/dem/a.txt", "".join("so %d\n" % i for i in range(1, 121)))
    ROOM.put("duan/dem/b.md", "so 7\n")
    same(rows(find("so 7", path="dem", file_glob="*.{md,rst}")), ["dem/b.md:1:so 7"])
    same(rows(find("so 60$", path="dem", context=2)),
         ["dem/a.txt-58-so 58", "dem/a.txt-59-so 59", "dem/a.txt:60:so 60", "dem/a.txt-61-so 61", "dem/a.txt-62-so 62"])
    first = find("so", path="dem")
    same(len(rows(first)), 50, "imposed default")
    has(first, "offset=50")
    second = find("so", path="dem", offset=50, limit="50")
    third = find("so", path="dem", offset=100)
    same(rows(first) + rows(second) + rows(third), rows(find("so", path="dem", limit=500)))
    lacks(third, "offset=")
    has(find("so", path="dem", offset=121), "Hết kết quả")
    same(rows(find("so (1|3)$", path="dem", context=1)),
         ["dem/a.txt:1:so 1", "dem/a.txt-2-so 2", "dem/a.txt:3:so 3", "dem/a.txt-4-so 4"])


@case("H25 imposed: up to 500 results, up to 10 lines around")
def _():
    ROOM.put("duan/nhieu.txt", "z1\n" * 600)
    same(len(rows(find("z1", path="nhieu.txt", limit=900))), 500)
    ROOM.put("duan/quanh.txt", "".join("%d\n" % i for i in range(100)))
    same(len(rows(find("^50$", path="quanh.txt", context=99))), 21)


@case("H26 default place: the first working folder, else the brain; or one file")
def _():
    has(find("trong nao"), "Không thấy")
    has(find("trong nao", {"workspaces": []}), "n.md:1:")
    has(find("trong nao", path="n.md"), "n.md:1:")


@case("H27 libraries, caches, history, binaries and heavy files are skipped; hidden files are not")
def _():
    for name in sorted(SKIP_DIRS):
        ROOM.put("duan/%s/x.txt" % name, "kimcuong")
    ROOM.put("duan/nhi.bin", b"kimcuong\0")
    ROOM.put("duan/.an/x.txt", "kimcuong")
    ROOM.put("duan/bo-qua.txt", "kimcuong")
    ROOM.put("duan/.gitignore", "bo-qua.txt\n")
    ROOM.put("duan/vua.txt", b"kimcuong" + b"x" * (2 * 1024 * 1024 - 8))
    ROOM.put("duan/nang.txt", b"kimcuong" + b"x" * (2 * 1024 * 1024 - 7))
    said = find("kimcuong")
    same(sorted(r.split(":")[0] for r in rows(said)), [".an/x.txt", "bo-qua.txt", "vua.txt"])
    has(said, "nặng hơn 2 MB: nang.txt")
    same(len(SKIP_DIRS), 16)
    os.remove(ROOM("duan/vua.txt"))
    os.remove(ROOM("duan/nang.txt"))


@case("H27 links are not followed out of the allowed places")
def _():
    ROOM.put("ngoai/a.txt", "ngoai vung")
    link(ROOM("ngoai"), ROOM("duan/noi"), folder=True)
    has(find("ngoai vung"), "Không thấy")
    lacks(find("a.txt", target="files"), "noi")


@case("H29 nothing found is said")
def _():
    has(find("khong the co chuoi nay"), "Không thấy")


@case("L3-16 a long line loses its tail, never its path and number; at least 300 characters stay (imposed)")
def _():
    ROOM.put("duan/dai.txt", "moc" + "x" * 5000)
    said = rows(find("^moc"))[0]
    assert said.startswith("dai.txt:1:moc") and 300 <= len(said) < 500, len(said)


@case("L3-19 names with accents, spaces, brackets and a leading dash: read, edit, search")
def _():
    names = ["b\u1ea3ng gi\u00e1 [1].txt", "-rf.txt", "a[1].txt"] + ([] if os.name == "nt" else ["a:2:b.txt"])
    for name in names:
        ROOM.put("duan/ten/" + name, "vitcon\n")
        path = "ten/" + name
        has(asyncio.run(TOOLS.read_file(turn(), {"path": path})), "1|vitcon")
        has(asyncio.run(TOOLS.edit_file(turn(), {"path": path, "old_string": "vit", "new_string": "ngan"})), "Đã sửa")
        has(find("ngancon", path="ten"), path + ":1:ngancon")
        same(rows(find(name, target="files", path="ten")), [path])
        same(rows(find("ngancon", file_glob=name)), [path + ":1:ngancon"])


@case("ceiling 4: an expression that never ends is stopped on time, no process or thread stays")
def _():
    import threading
    import file_search
    ROOM.put("duan/xau/a.txt", "a" * 40 + "b\n")
    ROOM.put("duan/xau/0.txt", "aac\n")
    before = threading.active_count()
    start = time.perf_counter()
    got = file_search.search(ROOM("duan/xau"), [ROOM("duan")], r"^(a+)+c$", time_limit=2)
    spent = time.perf_counter() - start
    same((got.hits, got.cut), (1, True), "what was found is kept")
    assert spent < 4, spent
    assert threading.active_count() <= before + 1
    same(file_search.TIME_LIMIT, 30, "imposed")


@case("ceiling 7: the shared loop keeps running while a search works")
def _():
    async def go():
        beats, job = 0, asyncio.create_task(TOOLS.search_files(turn(), {"pattern": "^(a+)+c$", "path": "gay"}))
        while not job.done():
            await asyncio.sleep(0.01)
            beats += 1
        return beats
    ROOM.put("duan/gay/a.txt", "a" * 24 + "b\n")
    assert asyncio.run(go()) > 5


@case("a search over many files stays quick and full pages stop early (L3-15)")
def _():
    for i in range(3000):
        ROOM.put("duan/lon/d%02d/f%04d.txt" % (i % 50, i), "dong mot\nngoc trai %d\n" % i)
    start = time.perf_counter()
    find("ngoc trai", path="lon", limit=10)
    early = time.perf_counter() - start
    start = time.perf_counter()
    has(find("ngoc trai 2999$", path="lon"), "f2999.txt:2:")
    print("      page %.2fs, all %.2fs" % (early, time.perf_counter() - start))


@case("4 many pairs of braces cannot hold up a search")
def _():
    start = time.perf_counter()
    same(expand_braces("*.{ts,tsx}"), ["*.ts", "*.tsx"])
    same(expand_braces("{a,b}{c,d}"), ["ac", "ad", "bc", "bd"])
    find("x", file_glob="{a,b}" * 60)
    assert time.perf_counter() - start < 3


@case("no option can be smuggled into the child process (5.4)")
def _():
    ROOM.put("duan/tuy/a.txt", "--help\n")
    same(rows(find("--help", path="tuy")), ["tuy/a.txt:1:--help"])


main(ROOM.close)
