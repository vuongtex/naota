"""The five tools through their public face (ai-sua-file: H1-H31, P1-P5, S1-S2, G1-G5, L3-8..L3-19)."""
import asyncio
import os
import time

from undo_files_kit import Room, Skip, case, has, lacks, link, main, same, vi

import file_tools
from file_tools import DRAFT, FULL, READ_ONLY, FileTools, Turn

DON = 'def tong(ds):\n    s = 0\n    for d in ds:\n        s += d["gia"]\n    return s\n'


class World:
    """A brain, two working folders, an attachment folder, and guards that write down what they were asked."""

    def __init__(self):
        self.room, self.tools, self.log = Room(), FileTools(), []
        for name in ("nao", "duan", "hai", "dinhkem", "ngoai"):
            os.makedirs(self.room(name))
        self.opts = dict(brain=self.room("nao"), workspaces=[self.room("duan"), self.room("hai")], session="s1", level=FULL,
                         is_bot=False, uploads=self.room("dinhkem"), pick=vi, sealed=self.sealed, secret=self.secret,
                         protected=self.protected, note_sealed=lambda *a: self.log.append(("sealed",) + a),
                         checkpoint=self.checkpoint, touched=lambda p: self.log.append(("touched", os.path.basename(p))),
                         memory_files=("cong-tac.json", "da-quen.json"))
        self.warning = ""

    def sealed(self, path):
        return "KHOÁ: file kín" if os.path.basename(path) == "khoa.key" else ""

    def secret(self, path):
        return os.path.basename(path) in (".env", "khoa.key")

    def protected(self, rel):
        parts = rel.lower().split("/")
        return parts[0] in ("plugins", "naota") or ".git" in parts or ".claude" in parts

    def checkpoint(self, path, reason):
        self.log.append(("checkpoint", os.path.basename(path)))
        self.reason = reason
        return self.warning

    def __call__(self, tool, args, **opts):
        turn = Turn(**{**self.opts, **opts})
        got = asyncio.run(self.tools.call("naota_" + tool, turn, args))
        assert isinstance(got, str)
        return got

    def read(self, path, **kw):
        turn = {k: kw.pop(k) for k in list(kw) if k not in ("offset", "limit")}
        return self("read_file", {"path": path, **kw}, **turn)

    def edit(self, path, old, new, **turn):
        every = turn.pop("every", False)
        return self("edit_file", {"path": path, "old_string": old, "new_string": new, "replace_all": every}, **turn)

    def write(self, path, content, **turn):
        return self("write_file", {"path": path, "content": content}, **turn)

    def find(self, pattern, **kw):
        turn = {k: kw.pop(k) for k in list(kw) if k not in ("target", "path", "file_glob", "limit", "offset", "context")}
        return self("search_files", {"pattern": pattern, **kw}, **turn)


def world(name):
    def wrap(fn):
        def run():
            w = World()
            try:
                fn(w)
            finally:
                w.room.close()
        return case(name)(run)
    return wrap


def refused(text):
    assert text.startswith("ERROR"), text
    return text


# ------------------------------------------------------------------ reading

@world("H1 P1 where reading is allowed, and what a refusal says")
def _(w):
    w.room.put("nao/a.md", "mot")
    w.room.put("duan/b.py", "hai")
    out = w.room.put("ngoai/c.txt", "bimat")
    w.room.put("nao-phu/d.txt", "bimat")
    same(w.read("a.md"), "mot")
    has(w.read("b.py"), "1|hai")
    has(w.read(w.room("duan/b.py")), "1|hai")
    for path in (out, "../ngoai/c.txt", "../nao-phu/d.txt", w.room("nao-phu/d.txt")):
        said = refused(w.read(path))
        has(said, "ngoài các chỗ được phép", "duan", "hai")
        lacks(said, "bimat")
    lacks(refused(w.read("khong-co.md")), "ngoài các chỗ")
    if os.name == "nt":
        same(w.read(w.room("nao").replace("\\", "/") + "\\a.md"), "mot")


@world("P1 links that lead outside are closed, links inside are open")
def _(w):
    w.room.put("ngoai/c.txt", "bimat")
    w.room.put("nao/that/a.md", "mot")
    link(w.room("ngoai"), w.room("nao/ra"), folder=True)
    link(w.room("nao/that"), w.room("nao/vao"), folder=True)
    refused(w.read("ra/c.txt"))
    refused(w.write("ra/moi.txt", "x"))
    os.makedirs(w.room("hai/ra"))
    has(w.write("ra/moi.txt", "x"), "Đã ghi")
    assert os.path.exists(w.room("hai/ra/moi.txt"))
    os.remove(w.room("hai/ra/moi.txt"))
    os.rmdir(w.room("hai/ra"))
    refused(w("list_dir", {"path": "ra"}))
    refused(w.find("bimat", path="ra"))
    lacks(w.find("bimat", path=w.room("nao")), "c.txt")
    same(w.read("vao/a.md"), "mot")
    assert not os.path.exists(w.room("ngoai/moi.txt"))


@world("P2 paths this machine cannot use are refused in words")
def _(w):
    paths = ["a\0b"] + (["NUL", "con.txt", "a:b", "x/aux", "\\\\may-khac\\chung\\a.txt", "C:a", "\\\\.\\NUL"] if os.name == "nt" else [])
    for path in paths:
        start = time.perf_counter()
        refused(w.read(path))
        refused(w.write(path, "x"))
        assert time.perf_counter() - start < 3, path
    refused(w("read_file", {"path": ["a"]}))
    refused(w("read_file", {}))


@world("P2 a real folder or file called con, aux, nul is ordinary; new ones, and devices, are refused")
def _(w):
    w.room.put("duan/src/con/b.py", "x = 1\n")
    w.room.put("duan/src/aux.txt", "phu\n")
    w.room.put("duan/src/nul/trong/NUL", "that\n")
    same(w("list_dir", {"path": "src"}), "con/\nnul/\naux.txt")
    same(w("list_dir", {"path": "src/con"}), "b.py")
    has(w.read("src/con/b.py"), "1|x = 1")
    has(w.read(w.room("duan/src/con/b.py")), "1|x = 1")
    has(w.read("src/nul/trong/NUL"), "1|that")
    for path in ("src/con", "src", None):
        has(w.find("x = 1", path=path), "src/con/b.py:1:x = 1")
    same(w.find("that", path="src/nul"), "src/nul/trong/NUL:1:that")
    has(w.find("NUL", target="files"), "src/nul/trong/NUL")
    has(w.edit("src/con/b.py", "x = 1", "x = 2"), "Đã sửa 1 chỗ trong src/con/b.py")
    has(w.edit("src/aux.txt", "phu", "chinh"), "src/aux.txt")
    same(w.room.get("duan/src/aux.txt"), b"chinh\n")
    has(w.edit("src/nul/trong/NUL", "that", "moi"), "src/nul/trong/NUL")
    has(w.write("src/con/moi/c.py", "y\n"), "Đã ghi src/con/moi/c.py")
    has(w.write("src/nul/d.py", "z\n"), "Đã ghi src/nul/d.py")
    same((w.room.get("duan/src/con/b.py"), w.room.get("duan/src/con/moi/c.py"), w.room.get("duan/src/nul/d.py")), (b"x = 2\n", b"y\n", b"z\n"))
    link(w.room("duan/src/con"), w.room("duan/tat"), folder=True)
    has(w.read("tat/b.py"), "x = 2")
    refused(w.write("src/con/b.py", "x", level=DRAFT, protected=lambda rel: rel == "src/con/b.py"))
    if os.name != "nt":
        return
    for path in ("NUL", "src/CON", "src/con/aux", "src/con/COM1", "src/con/nul.txt", "COM1", "lpt1/a.txt", "CONIN$", w.room("duan/PRN")):
        if path == "src/CON":       # the folder itself, whatever the case
            has(refused(w.read(path)), "naota_list_dir")
            continue
        for said in (w.read(path), w.write(path, "x"), w.edit(path, "x", "y"), w.find("x", path=path), w("list_dir", {"path": path})):
            has(refused(said), "không hiểu được đường dẫn")
    same(sorted(os.listdir(w.room("duan/src/con"))), ["b.py", "moi"])
    same(os.listdir(w.room("nao")), [])


@world("P3 one relative path, several roots")
def _(w):
    for root in ("nao", "duan"):
        w.room.put(root + "/ghi/cu.txt", root)
    same(w.read("ghi/cu.txt"), "nao")
    w.write("ghi/moi.txt", "x")
    assert os.path.exists(w.room("duan/ghi/moi.txt"))
    os.makedirs(w.room("nao/rieng"))
    w.write("rieng/a.txt", "x")
    assert os.path.exists(w.room("nao/rieng/a.txt"))
    w.write("chua/co/a.txt", "x")
    assert os.path.exists(w.room("nao/chua/co/a.txt"))
    w.write("moi.py", "x")
    assert os.path.exists(w.room("duan/moi.py")), "new code does not land in the brain"


@world("P4 P5 attachments: read only, only when allowed, brain first")
def _(w):
    full = w.room.put("dinhkem/bao-gia.txt", "gia")
    refused(w.read(full))
    refused(w.read("bao-gia.txt"))
    has(w.read(full, allow_uploads=True), "gia")
    has(w.read("bao-gia.txt", allow_uploads=True), "gia")
    for path in (w.room("dinhkem"), w.room("dinhkem/../ngoai/x"), w.room("dinhkem/khong.txt"), "..", "../dinhkem/bao-gia.txt"):
        refused(w.read(path, allow_uploads=True))
    refused(w.write(full, "x", allow_uploads=True))
    refused(w.edit(full, "gia", "x", allow_uploads=True))
    refused(w.find("gia", path=full, allow_uploads=True))
    refused(w("list_dir", {"path": w.room("dinhkem")}, allow_uploads=True))
    w.room.put("nao/bao-gia.txt", "cua nao")
    same(w.read("bao-gia.txt", allow_uploads=True), "cua nao")


@world("H2 a note comes back as it is; a long one stops at a whole line and says how to go on")
def _(w):
    w.room.put("nao/a.md", "mot\r\nhai\n")
    same(w.read("a.md"), "mot\nhai\n", "Windows line ends come out as plain ones")
    same(w.room.get("nao/a.md"), b"mot\r\nhai\n")
    w.room.put("nao/day.md", "x\r\n" * 25_000)
    same(w.read("day.md"), "x\n" * 25_000, "the ceiling counts what is given out")
    w.room.put("nao/dai.md", "".join("dong %05d\n" % i for i in range(1, 10_001)))
    said = w.read("dai.md")
    assert 55_000 < len(said) <= 60_000, len(said)
    body = said.split("\n\n")[0].split("\n")
    same(body[-1], "dong %05d" % len(body))
    has(said, "10000 dòng", "offset=%d" % (len(body) + 1))
    w.room.put("nao/vua.md", "x" * 59_999 + "\n")
    same(len(w.read("vua.md")), 60_000, "imposed ceiling, filled exactly")
    assert len(w.read("dai.md", answer_cap=100_000)) > 90_000


@world("H3 numbered pages: 2,000 lines or 50,000 characters (imposed), never a cut line")
def _(w):
    w.room.put("duan/a.py", "x\n" * 2_001)
    said = w.read("a.py")
    has(said, "2000|x", "trên tổng 2001", "offset=2001")
    lacks(said, "2001|x")
    said = w.read("a.py", offset="2001")
    has(said, "2001|x")
    lacks(said, "offset=")
    w.room.put("duan/b.py", ("y" * 95 + "\n") * 1_000)
    page = w.read("b.py").split("\n\n")[0]
    assert 49_800 < len(page) <= 50_000 and page.endswith("y" * 95), len(page)
    has(w.read("a.py", offset=2, limit=2), "2|x\n3|x\n", "offset=4")
    has(w.read("a.py", offset=9_999), "2001 dòng")
    has(w.read("a.py", offset="abc", limit=True), "1|x")
    w.room.put("nao/r.md", "")
    has(w.read("r.md"), "rỗng")
    w.room.put("nao/c.md", "a\nb\n")
    has(w.read("c.md", offset=2), "2|b")
    w.room.put("duan/d.js", "z" * 70_000 + "\nngan\n")
    has(w.read("d.js"), "70000 ký tự", "offset=2")


@world("H3 a file of 60 MB is read in part, and reading it all in turn counts as read")
def _(w):
    w.room.put("duan/to.log", b"dong nhat ky dai chung sau muoi ky tu de cho du nang nhe em\n" * 1_100_000)
    start = time.perf_counter()
    has(w.read("to.log", offset=1_099_999), "1100000|dong", "1100000 dòng")
    assert time.perf_counter() - start < 15


@world("H4 documents become text, images point to the image tool, binaries say so")
def _(w):
    w.room.put("nao/anh/ban.jpg", b"\xff\xd8\0\0")
    has(w.read("anh/ban.jpg"), "naota_describe_image", 'images=["anh/ban.jpg"]', "![](anh/ban.jpg)")
    w.room.put("nao/b.pdf", b"%PDF\0")
    same(w.read("b.pdf", read_document=lambda p: "chu trong pdf"), "chu trong pdf")

    def broken(path):
        raise ValueError("x")
    refused(w.read("b.pdf", read_document=broken))
    has(refused(w.read("b.pdf")), "nhị phân")
    w.room.put("nao/cu.txt", "caf\u00e9".encode("cp1252"))
    has(w.read("cu.txt"), "caf\u00e9", "UTF-8")


@world("H6 listing: marks folders, stable, 300 entries (imposed)")
def _(w):
    w.room.put("nao/b.md")
    w.room.put("nao/A/x")
    same(w("list_dir", {}), "A/\nb.md")
    os.makedirs(w.room("nao/trong"))
    has(w("list_dir", {"path": "trong"}), "trống")
    refused(w("list_dir", {"path": "khong"}))
    for i in range(302):
        w.room.put("nao/n/%03d" % i)
    said = w("list_dir", {"path": "n"})
    has(said, "299", "còn 2 mục")
    lacks(said, "\n300")


# ------------------------------------------------------------------ writing

@world("H7 writing: exact text, parent folders, count, mode, nothing left behind")
def _(w):
    has(w.write("moi/sau/a.md", "mot\r\nhai\n"), "2 dòng", "9 ký tự")
    same(w.room.get("nao/moi/sau/a.md"), b"mot\r\nhai\n")
    same(os.listdir(w.room("nao/moi/sau")), ["a.md"])
    refused(w.write("a.md", "x\ud800"))
    refused(w("write_file", {"path": "a.md"}))
    refused(w.write("moi", "x"))
    refused(w.write("b/", "x"))


@world("H8 G5 read-only: nothing is touched, and the answer says it is the owner's limit")
def _(w):
    w.room.put("duan/a.py", "x = 1\n")
    for level in (READ_ONLY, "la"):
        for said in (w.write("moi/a.md", "x", level=level), w.edit("a.py", "1", "2", level=level)):
            has(refused(said), "mức chỉ đọc", "không phải lỗi ổ đĩa", "không phải lỗi sandbox", "Đừng thử ghi lại", "trọn nội dung", "trang Việc", "Viết nháp")
    has(w.write("a", "x", level=READ_ONLY, pick=lambda a, b: b), "read-only", "neither a disk error nor a sandbox error", "Do not try to write")
    same(w.room.get("duan/a.py"), b"x = 1\n")
    assert not os.path.exists(w.room("nao/moi")) and not w.log


@world("H9 a project file must be read in full, by this chat, and unchanged")
def _(w):
    w.room.put("duan/don.py", DON)
    has(refused(w.write("don.py", "x")), "chưa đọc")
    w.read("don.py", limit=2)
    has(refused(w.write("don.py", "x")), "thiếu 3 dòng", "offset=3")
    w.read("don.py", offset=4)
    has(refused(w.write("don.py", "x")), "offset=3")            # skipping does not count
    w.read("don.py", offset=3, limit=1)
    w.read("don.py", offset=4)
    has(refused(w.write("don.py", "x", session="s2")), "chưa đọc")
    w.room.put("duan/don.py", DON + "# tay\n")
    has(refused(w.write("don.py", "x")), "đã đổi")
    assert not w.log, "refused before a checkpoint is saved"
    w.read("don.py")
    has(w.write("don.py", "y\n"), "Đã ghi")
    has(w.write("don.py", "z\n"), "Đã ghi")                     # just written: known
    w.edit("don.py", "z", "t")
    has(w.write("don.py", "u\n"), "Đã ghi")
    w.room.put("nao/ghi.md", "cu")
    has(w.write("ghi.md", "moi"), "Đã ghi")                     # the brain has no such rule
    w.room.put("duan/khac.py", "a")
    has(w.write("khac.py", "b", session=""), "Đã ghi")          # L3-17


@world("H10 text that still carries line numbers is refused for project files")
def _(w):
    has(refused(w.write("a.py", "1|x = 1\n2|y = 2\n")), "số dòng")
    assert not os.path.exists(w.room("duan/a.py"))
    has(w.write("b.csv", "ten|gia\n1|5\n"), "Đã ghi")
    w.room.put("duan/c.txt", "1|An\n2|Ba\n")
    w.read("c.txt")
    has(w.write("c.txt", "1|An\n2|Em\n"), "Đã ghi")


@world("H14 editing keeps mode, BOM, line ends; L3-9 a link stays a link")
def _(w):
    path = w.room.put("duan/a.sh", b"\xef\xbb\xbfa=1\r\nb=2\r\n")
    if os.name != "nt":
        os.chmod(path, 0o751)
    has(w.edit("a.sh", "a=1\nb=2", "a=1\nb=3\nc=4"), "Đã sửa 1 chỗ")
    same(w.room.get("duan/a.sh"), b"\xef\xbb\xbfa=1\r\nb=3\r\nc=4\r\n")
    if os.name != "nt":
        same(os.stat(path).st_mode & 0o777, 0o751)
    same(os.listdir(w.room("duan")), ["a.sh"])
    link(path, w.room("duan/l.sh"))
    has(w.edit("l.sh", "c=4", "c=5"), "Đã sửa")
    assert os.path.islink(w.room("duan/l.sh"))
    has(w.room.get("duan/a.sh").decode("utf-8-sig"), "c=5")


@world("H7 paths around the length where Windows needs a prefix")
def _(w):
    base = w.room("nao")
    for total in range(234, 262):
        name = "a" * (total - len(base) - 1)
        if 0 < len(name) < 250:
            has(w.write(name[:-2] + "/b" if len(name) > 3 else name, "x"), "Đã ghi")


@world("H14 a file that cannot be replaced stays whole, no temporary file remains")
def _(w):
    path = w.room.put("duan/a.py", "x = 1\n")
    os.chmod(path, 0o444)
    if os.access(path, os.W_OK):
        raise Skip("this user may write anything")
    refused(w.edit("a.py", "1", "2"))
    same(w.room.get("duan/a.py"), b"x = 1\n")
    same(os.listdir(w.room("duan")), ["a.py"])


@world("H19 after the third failure in a row (imposed) the advice is to read again; success resets")
def _(w):
    w.room.put("duan/a.py", DON)
    advice = "Đã hỏng nhiều lần"
    said = [w.edit("a.py", "khong co %d" % i, "x") for i in range(3)]
    lacks(said[0], advice)
    has(said[2], advice)
    w.edit("a.py", "s = 0", "s = 1")
    lacks(w.edit("a.py", "khong co", "x"), advice)


@world("H20 L3-7 L3-8 the same edit sent again is recognised, only in this chat, only while it holds")
def _(w):
    path = w.room.put("duan/a.py", "a = 1\nb = 2\n")
    args = ("a.py", "a = 1\n", "a = 1\nmoi = 1\n")
    has(w.edit(*args), "Đã sửa")
    before = os.stat(path).st_mtime_ns
    has(w.edit(*args), "đã có sẵn")
    same((w.room.get("duan/a.py"), os.stat(path).st_mtime_ns), (b"a = 1\nmoi = 1\nb = 2\n", before))
    w.edit("a.py", "b = 2", "b = 3")
    before = os.stat(path).st_mtime_ns
    has(w.edit(*args), "đã có sẵn")
    for chat in ("s2", ""):                                     # A1: whoever made it, it is there
        has(w.edit(*args, session=chat), "đã có sẵn")
    same(os.stat(path).st_mtime_ns, before)
    w.room.put("duan/e.py", "def a():\n    pass")
    del w.log[:]
    has(w.edit("e.py", "def a():", "def a():\n    pass", session="moi"), "đã có sẵn")
    same((w.room.get("duan/e.py"), w.log), (b"def a():\n    pass", []))
    w.room.put("duan/b.py", "a = 1\n")
    has(w.edit("b.py", "a = 1", "a = 2"), "Đã sửa")
    w.room.put("duan/b.py", "a = 2\na = 1\n")
    has(w.edit("b.py", "a = 1", "a = 2"), "Đã sửa")
    same(w.room.get("duan/b.py"), b"a = 2\na = 2\n")
    w.room.put("duan/c.py", "x foo y foo\n")
    w.edit("c.py", "foo", "foobar", every=True)
    has(w.edit("c.py", "foo", "foobar", every=True), "đã có sẵn")
    w.room.put("duan/d.py", "a\nb\nc\n")
    w.edit("d.py", "b\n", "")
    has(w.edit("d.py", "b\n", ""), "đã có sẵn")
    w.room.put("duan/d.py", "a\nkhac\nc\n")
    refused(w.edit("d.py", "b\n", ""))


@world("H22 a syntax warning in the answer")
def _(w):
    w.room.put("duan/a.py", DON)
    has(w.edit("a.py", 's += d["gia"]', 's += (d["gia"]'), "CẢNH BÁO", "dòng 4")
    lacks(w.edit("a.py", "return s", "return 1"), "CẢNH BÁO")


@world("H23 one reason per refusal; 5 MB (imposed) can still be edited")
def _(w):
    has(refused(w.edit("co.py", "a", "b")), "naota_write_file")
    w.room.put("duan/a.txt", "caf\u00e9".encode("cp1252"))
    has(refused(w.edit("a.txt", "caf", "b")), "UTF-8")
    line = b"x" * 1023 + b"\n"
    w.room.put("duan/n.txt", line * (5 * 1024 - 1) + b"cuoi" + b"x" * 1020)
    has(w.edit("n.txt", "cuoi", "het!"), "Đã sửa")
    w.room.put("duan/n.txt", line * (5 * 1024) + b"c")
    has(refused(w.edit("n.txt", "c", "d")), "quá nặng")
    has(refused(w.edit("n2.txt", "", "d")), "naota_write_file")


@world("ceiling 4: two edits of one file at once, none is lost")
def _(w):
    w.room.put("duan/a.txt", "".join("dong%02d=0\n" % i for i in range(20)))

    async def go():
        turn = Turn(**w.opts)
        return await asyncio.gather(*[w.tools.edit_file(turn, {
            "path": "a.txt", "old_string": "dong%02d=0" % i, "new_string": "dong%02d=1" % i}) for i in range(20)])
    for said in asyncio.run(go()):
        has(said, "Đã sửa")
    same(w.room.get("duan/a.txt").count(b"=1"), 20)


@world("ceiling 4: a file that never stops changing is left alone, in words")
def _(w):
    w.room.put("duan/a.txt", "a=0\n")

    def busy(path, data, expect=None):
        raise file_tools.Changed
    swap, wait = file_tools.write_replacing, file_tools.EDIT_TIME
    same(wait, 15, "imposed")
    file_tools.write_replacing, file_tools.EDIT_TIME = busy, 0.05
    try:
        has(refused(w.edit("a.txt", "a=0", "a=1")), "đổi liên tục")
    finally:
        file_tools.write_replacing, file_tools.EDIT_TIME = swap, wait
    same(w.room.get("duan/a.txt"), b"a=0\n")


# ------------------------------------------------------------------ closed files and places

@world("S1 closed files: every tool refuses in the guard's words, and it is written down")
def _(w):
    w.room.put("nao/khoa.key", "bimat")
    for said in (w.read("khoa.key"), w.write("khoa.key", "x"), w.edit("khoa.key", "bimat", "x"), w.find("bimat", path="khoa.key")):
        same(said, "KHOÁ: file kín")
    same(w.log, [("sealed", "naota_" + t, "khoa.key", "khoa.key") for t in ("read_file", "write_file", "edit_file", "search_files")])
    same(w.room.get("nao/khoa.key"), b"bimat")
    w.room.put("nao/a.md", "ngo")
    same(w.read("a.md"), "ngo")

    def broken(path):
        raise ValueError
    refused(w.read("a.md", sealed=broken))


@world("S2 files holding keys: owner reads, a bot does not; search names them; an edit quotes nothing")
def _(w):
    w.room.put("duan/kho/.env", "PIN=4711\nCHE_DO=thu\n")
    w.room.put("duan/kho/a.py", "PIN = lay()\n")
    has(w.read("kho/.env"), "PIN=4711")
    lacks(refused(w.read("kho/.env", is_bot=True)), "4711")
    said = w.find("PIN", path="kho")
    has(said, "kho/a.py:1:PIN", "Đã bỏ qua", "kho/.env")
    lacks(said, "4711")
    lacks(w.find("PIN", path="kho", file_glob="*.py"), "Đã bỏ qua")
    has(w.find("env", path="kho", target="files"), "kho/.env")
    said = w.edit("kho/.env", "CHE_DO=thu", "CHE_DO=that")
    has(said, "Đã sửa", "không trích")
    lacks(said, "CHE_DO", "PIN")
    said = refused(w.edit("kho/.env", "PIN=4712", "x"))
    has(said, "không trích")
    lacks(said, "4711")


@world("S2 every answer goes through the mask")
def _(w):
    w.room.put("duan/a.py", "ma = 'TOKEN1'\n")
    mask = {"mask": lambda s: s.replace("TOKEN1", "***")}
    for said in (w.read("a.py", **mask), w.find("ma", **mask), w.edit("a.py", "ma", "mb", **mask),
                 w.edit("a.py", "mc = 'TOKEN'", "x", **mask), w("list_dir", {"path": "TOKEN1"}, **mask)):
        has(said, "***")
        lacks(said, "TOKEN1")


@world("G1 G2 places with running code: only the owner at full level; notes stay open")
def _(w):
    w.room.put("nao/.git/config", "x")
    os.makedirs(w.room("nao/plugins/x"))
    for path in ("plugins/x/p.py", ".git/config", w.room("duan/ben/.git/hooks/h"), ".claude/s.json"):
        for turn in ({"level": DRAFT}, {"is_bot": True}, {"is_bot": True, "level": DRAFT}):
            has(refused(w.write(path, "x", **turn)), "rào bảo mật", "không phải lỗi ổ đĩa", "`drafts/`")
    refused(w.edit(".git/config", "x", "y", level=DRAFT))
    assert not os.path.exists(w.room("duan/ben"))
    has(w.write("plugins/x/p.py", "x"), "Đã ghi")
    has(w.write("ghi.md", "x", level=DRAFT), "Đã ghi")
    # reached through a harmless looking link
    link(w.room("nao/plugins"), w.room("nao/hien"), folder=True)
    refused(w.write("hien/x/q.py", "x", level=DRAFT))
    # a working folder pinned inside such a place is still that place
    refused(w.write("r.py", "x", level=DRAFT, workspaces=[w.room("nao/plugins/x")]))
    refused(w.write("ghi2.md", "x", level=DRAFT, protected=None))


@world("G3 groups that need approval: asked for those places and outside, not for ordinary files")
def _(w):
    asked = []

    def ask(answer):
        def approve(tool, args, action):
            asked.append((tool, action))
            time.sleep(0.05)
            return answer
        return {"approve": approve, "level": DRAFT}
    has(w.write("ghi.md", "x", **ask((True, ""))), "Đã ghi")
    same(asked, [])
    has(refused(w.write("plugins/a.py", "x", **ask((False, "chủ không cho")))), "chủ không cho")
    assert not os.path.exists(w.room("nao/plugins"))
    has(w.write("plugins/a.py", "x", **ask((True, "đã duyệt"))), "Đã ghi", "đã duyệt")
    has(w.write(w.room("ngoai/b.txt"), "x", **ask((True, ""))), "Đã ghi")
    same(len(asked), 3)
    refused(w.write(w.room("dinhkem/b.txt"), "x", **ask((True, ""))))
    refused(w.write("plugins/b.py", "x", **{**ask((True, "")), "level": READ_ONLY}))

    async def later(tool, args, action):
        return True, ""
    has(w.write("plugins/c.py", "x", approve=later, level=DRAFT), "Đã ghi")


@world("G4 the owner's memory switch and forgotten list; memory turned off")
def _(w):
    w.room.put("nao/memory/cong-tac.json", "{}")
    for path in ("memory/cong-tac.json", "memory/da-quen.json", "memory/x/../cong-tac.json"):
        has(refused(w.write(path, "x")), "chủ tự giữ")
    refused(w.edit("memory/cong-tac.json", "{}", "x"))
    has(w.write("memory/a.md", "x"), "Đã ghi")
    has(refused(w.write("memory/b.md", "x", memory_off=True)), "tắt ghi nhớ", "Naota Core > Trí nhớ")
    refused(w.edit("memory/a.md", "x", "y", memory_off=True))
    has(w.write("b.md", "x", memory_off=True), "Đã ghi")
    assert not os.path.exists(w.room("nao/memory/b.md"))


@world("H30 checkpoint before, report after; refused calls report nothing; warning passed on")
def _(w):
    w.room.put("duan/a.py", DON)
    w.warning = "LUU Y khong co moc"
    refused(w.edit("a.py", "khong co", "x"))
    same(w.log, [])
    has(w.edit("a.py", "s = 0", "s = 1"), "LUU Y")
    has(w.write("b.py", "x"), "LUU Y")
    same(w.log, [("checkpoint", "a.py"), ("touched", "a.py"), ("checkpoint", "b.py"), ("touched", "b.py")])
    w.write("sau/../b.py", "y")
    same(w.reason, "ghi sau/../b.py", "B3: the path as the AI typed it")
    w.edit(w.room("duan/b.py"), "y", "z")
    same(w.reason, "sửa " + w.room("duan/b.py"))
    del w.log[:]
    w.write("ghi/x.md", "x")
    w.edit("a.py", "s = 1", "s = 2", session="")
    same(w.log, [], "brain files and turns without a chat")


@world("H31 nothing is thrown, whatever is handed in")
def _(w):
    def boom(*a):
        raise RuntimeError
    w.room.put("duan/a.py", "x")
    for name in [t[0] for t in file_tools.TOOLS] + ["la"]:
        for args in (None, {}, {"path": 5}, {"path": "a.py", "old_string": 1}, {"pattern": 3}, {"path": "a.py", "content": {}}):
            assert isinstance(asyncio.run(w.tools.call(name, Turn(**w.opts), args)), str)
    has(w.edit("a.py", "x", "y", checkpoint=boom, touched=boom), "Đã sửa", "mốc")
    refused(w.read("a.py", secret=boom, is_bot=True))


@case("ceiling 6: names, parameters, and descriptions of at most 1,500 characters (imposed)")
def _():
    want = {"naota_edit_file": (True, "path old_string new_string replace_all", 3), "naota_list_dir": (False, "path", 0),
            "naota_read_file": (False, "path offset limit", 1),
            "naota_search_files": (False, "pattern target path file_glob limit offset context", 1),
            "naota_write_file": (True, "path content", 2)}
    same({t[0]: (t[1], " ".join(t[3]["properties"]), len(t[3]["required"])) for t in file_tools.TOOLS}, want)
    assert sum(len(t[2]) for t in file_tools.TOOLS) <= 1500


main()
