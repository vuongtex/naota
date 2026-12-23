"""Undo for engines that use NAOTA's own tools (hoan-tac-luot: H1-H19 server side, L3-1..L3-11)."""
import glob
import hashlib
import json
import os
import shutil
import threading
import time
import tokenize

from undo_files_kit import HERE, Room, Skip, case, en, has, lacks, link, main, raw, same, vi

import undo_scan
import undo_store
from undo import Undo, UndoError

LATER = 10      # seconds the tests push a file's time ahead of "the AI worked last"


class Shop:
    """The folder of section 10 with its own state folder."""

    def __init__(self, **kw):
        self.room = Room()
        self.ws, self.kw = self.room("cua-hang"), kw
        self.put("gia.csv", "ten,gia\nao,5\n")
        self.put("trang.html", "<p>\r\nchao\r\n</p>\r\n")
        self.put("anh/bia.png", b"\x89PNG\0\1")
        self.undo = Undo(self.room("state"), vi, **kw)

    def put(self, rel, data):
        return self.room.put("cua-hang/" + rel, data)

    def get(self, rel):
        return self.room.get("cua-hang/" + rel)

    def there(self, rel):
        return os.path.lexists(os.path.join(self.ws, rel))

    def again(self):
        """The server starts anew."""
        self.undo = Undo(self.room("state"), vi, **self.kw)

    def ai(self, *changes, sid="s", turn=True):
        """One turn: change files as the AI. None deletes; a bare name means a command changed it."""
        if turn:
            self.undo.new_turn(sid)
        same(self.undo.before_change(sid, self.ws, "sửa " + changes[0][0]), "")
        for rel, data in changes:
            if data is None:
                os.remove(os.path.join(self.ws, rel))
            else:
                self.put(rel, data)
            self.undo.note_activity(sid, os.path.join(self.ws, rel))
        return self.marks(sid)[0]["id"]

    def owner(self, rel, data):
        path = self.put(rel, data)
        os.utime(path, (time.time() + LATER, time.time() + LATER))

    def marks(self, sid="s"):
        return self.undo.list_marks(sid)["moc"]

    def back(self, mark, **kw):
        return self.undo.restore(kw.pop("sid", "s"), mark, **kw)

    def files(self, mark, sid="s"):
        return {f["file"]: f["trang_thai"] for f in self.undo.view(sid, mark)["file"]}


def shop(name, **kw):
    def wrap(fn):
        def run():
            s = Shop(**kw)
            try:
                fn(s)
            finally:
                s.room.close()
        return case(name)(run)
    return wrap


def fails(work, *parts):
    try:
        work()
    except UndoError as e:
        has(str(e), *parts)
        return str(e)
    raise AssertionError("no refusal")


@shop("H1 H8 one checkpoint per turn and folder; the list is newest first with time and first action")
def _(s):
    same(s.undo.list_marks("s"), {"moc": []})
    s.ai(("trang.html", "a"), ("gia.csv", "b"))
    s.undo.before_change("s", s.ws, "nữa")
    same(len(s.marks()), 1)
    s.ai(("trang.html", "c"))
    rows = s.marks()
    same([(r["luot"], r["ly_do"]) for r in rows], [(2, "sửa trang.html"), (1, "sửa trang.html")])
    same(sorted(rows[0]), ["id", "luc", "luot", "ly_do", "ws"])
    assert abs(rows[0]["luc"] - time.time()) < 30 and rows[0]["ws"] == s.ws
    s.again()
    s.ai(("trang.html", "d"))
    same(s.marks()[0]["luot"], 3, "numbers go on after a restart")


@shop("H1 the second change of a turn waits for the checkpoint")
def _(s):
    for i in range(300):
        s.put("nhieu/%d" % i, str(i))
    s.undo.new_turn("s")
    done = []

    def one():
        s.undo.before_change("s", s.ws, "x")
        done.append(len(s.undo.store.marks("s")))
    jobs = [threading.Thread(target=one) for _ in range(4)]
    [j.start() for j in jobs]
    [j.join() for j in jobs]
    same(done, [1, 1, 1, 1])


@shop("H9 H11 H12 H16 examples 1-3: AI's files go back, the owner's stay and are named; L3-8 undo of the undo")
def _(s):
    one = s.ai(("trang.html", "moi\n"), ("moi.js", "x"))
    s.ai(("gia.csv", None))
    s.owner("gia-moi.csv", "cua chu")
    same(s.files(one), {"gia-moi.csv": "A", "gia.csv": "D", "moi.js": "A", "trang.html": "M"})
    got = s.back(one)
    same((got["ok"], got["da_tra"]), (True, ["gia.csv", "moi.js", "trang.html"]))
    same(len(got["giu_nguyen"]), 1)
    has(got["giu_nguyen"][0], "gia-moi.csv (đã đổi sau lần cuối Naota làm việc, có thể do bạn sửa)")
    same(s.get("trang.html"), b"<p>\r\nchao\r\n</p>\r\n")
    assert not s.there("moi.js") and s.there("gia.csv") and s.there("gia-moi.csv")
    s.again()
    same(s.marks()[0]["id"], got["moc_truoc_khi_hoan_tac"])
    s.back(s.marks()[0]["id"])
    same(s.get("trang.html"), b"moi\n")
    assert s.there("moi.js") and not s.there("gia.csv") and s.there("gia-moi.csv")
    s.back(one)                                             # L3-10: what undo put back is NAOTA's
    assert not s.there("moi.js") and s.there("gia.csv")


@shop("H2 example 4: the owner's git is untouched, line ends come back exactly")
def _(s):
    import subprocess

    def git(*args):
        try:
            return subprocess.run(["git", "-C", s.ws, "-c", "user.name=a", "-c", "user.email=a@a", *args],
                                  capture_output=True, check=True).stdout
        except OSError:
            raise Skip("no git here") from None
    git("init", "-q")
    git("config", "core.autocrlf", "true")
    s.put(".gitattributes", "* text=auto\n")
    git("add", ".")
    git("commit", "-qm", "x")
    s.put("cho.txt", "dang cho")
    git("add", "cho.txt")
    before = {r: open(os.path.join(d, r), "rb").read() for d, _, n in os.walk(s.ws + "/.git") for r in n}
    mark = s.ai(("trang.html", "x"))
    s.back(mark)
    same(s.get("trang.html"), b"<p>\r\nchao\r\n</p>\r\n")
    same({r: open(os.path.join(d, r), "rb").read() for d, _, n in os.walk(s.ws + "/.git") for r in n}, before)


@shop("H3 what a checkpoint leaves out: libraries, ignored, heavy, links, state; nested git trees are in")
def _(s):
    s.put("node_modules/a.js", "x")
    s.put(".gitignore", "*.log\nrieng/\n!giu.log\n/goc.txt\nsau/**/kin.txt\n")
    for rel in ("a.log", "giu.log", "rieng/x", "goc.txt", "con/goc.txt", "sau/a/b/kin.txt", "con/.git/HEAD", "con/ma.py", "x.pyc"):
        s.put(rel, "x")
    s.put("nang.bin", b"x" * (20 * 1024 * 1024 + 1))
    s.put("vua.bin", b"x" * (20 * 1024 * 1024))
    link(s.room("state"), s.ws + "/tat", folder=True)
    s.ai(("trang.html", "x"))
    snap = s.undo.store.open_mark(s.undo.store.marks("s")[0])
    same(sorted(snap.files), [".gitignore", "anh/bia.png", "con/goc.txt", "con/ma.py", "gia.csv", "giu.log", "trang.html", "vua.bin"])
    same({k: v[0] for k, v in snap.left.items()}, {
        "node_modules/": "skipped", "a.log": "ignored", "rieng/": "ignored", "goc.txt": "ignored", "sau/a/b/kin.txt": "ignored",
        "con/.git/": "skipped", "x.pyc": "skipped", "nang.bin": "big", "tat": "link"})
    from undo_scan import SKIP_DIRS
    same(len(SKIP_DIRS), 15)


@shop("H3 a state folder that lies inside the working folder is not copied into itself")
def _(s):
    s.undo = Undo(s.ws + "/trang-thai", vi, private=[s.ws + "/rieng"])
    s.put("rieng/a", "x")
    s.ai(("trang.html", "x"))
    snap = s.undo.store.open_mark(s.undo.store.marks("s")[0])
    same(sorted(snap.files), ["anh/bia.png", "gia.csv", "trang.html"])


@shop("H3 state folder and working folder are one: only checkpoints/ and the private folders handed in stay out")
def _(s):
    s.undo = Undo(s.ws, vi, private=[s.ws + "/rieng"])
    for rel in ("server/main.py", "rieng/khoa", "checkpoints-cu/a.txt"):
        s.put(rel, "cu")
    mark = s.ai(("server/main.py", "hong"), ("server/moi.py", "x"))
    snap = s.undo.store.open_mark(s.undo.store.marks("s")[0])
    same(sorted(snap.files), ["anh/bia.png", "checkpoints-cu/a.txt", "gia.csv", "server/main.py", "trang.html"])
    same(snap.left, {"checkpoints/": ["skipped", 0, 0], "rieng/": ["skipped", 0, 0]})
    same(s.back(mark)["da_tra"], ["server/main.py", "server/moi.py"])
    same(s.get("server/main.py"), b"cu")
    s.back(s.marks()[0]["id"])
    same(s.get("server/main.py"), b"hong")


@shop("P2 undo brings back what stood in folders and files called con, aux or nul")
def _(s):
    names = ("src/con/b.py", "src/con/aux.txt", "nul/NUL")
    for rel in names:
        s.put(rel, "cu")
    s.undo.new_turn("s")
    same(s.undo.before_change("s", s.ws, "x"), "")
    shutil.rmtree(raw(s.ws + "/src"))
    s.put("nul/NUL", "hong")
    s.put("nul/com1.py", "them")
    for rel in names + ("nul/com1.py",):
        s.undo.note_activity("s", os.path.join(s.ws, rel))
    mark = s.marks()[0]["id"]
    same(s.files(mark), {"nul/NUL": "M", "nul/com1.py": "A", "src/con/aux.txt": "D", "src/con/b.py": "D"})
    has(s.undo.view("s", mark, "nul/NUL")["diff"], "-cu", "+hong")
    got = s.back(mark)
    same((got["da_tra"], got["giu_nguyen"]), (["nul/NUL", "nul/com1.py", "src/con/aux.txt", "src/con/b.py"], []))
    same([s.get(rel) for rel in names], [b"cu"] * 3)
    assert not os.path.lexists(raw(s.ws + "/nul/com1.py"))


@case("names in the code are English (stored keys and the chat's words are not names)")
def _():
    names = set()
    for path in glob.glob(os.path.join(HERE, "..", "..", "server", "undo*.py")):
        with tokenize.open(path) as f:
            names |= {t.string for t in tokenize.generate_tokens(f.readline) if t.type == tokenize.NAME}
    same([n for n in names if set(n.split("_")) & {"luot", "luc", "ly", "moc", "tra", "giu"}], [])


@shop("H4 H5 no checkpoint for a drive, the home folder, a missing folder or too many files: said once, never raised")
def _(s):
    s.undo.new_turn("s")
    same(s.undo.before_change("s", os.path.abspath(os.sep), "x"), "(Không tạo được mốc khôi phục trước thao tác này: thư mục làm việc là "
         "gốc ổ đĩa hoặc thư mục home. Hoàn tác sẽ không có mốc của lượt này.)")
    has(s.undo.before_change("s", os.path.expanduser("~"), "x"), "gốc ổ đĩa hoặc thư mục home")
    has(s.undo.before_change("s", s.ws + "/khong", "x"), "Không tạo được mốc")
    same(s.undo.before_change("s", os.path.expanduser("~"), "x"), "")
    same(undo_scan.MAX_FILES, 60_000, "imposed")
    try:
        undo_scan.scan(s.ws, max_files=2)
        raise AssertionError
    except undo_scan.TooMany:
        pass
    undo_scan.scan(s.ws, max_files=3)


@shop("H6 L3-9 at least 30 checkpoints stay (imposed), the oldest listed one still goes back")
def _(s):
    for i in range(undo_store.KEEP + 5):
        s.ai(("trang.html", "ban %d" % i))
    rows = s.marks()
    assert len(rows) == undo_store.KEEP >= 30
    s.back(rows[-1]["id"])
    same(s.get("trang.html"), b"ban 4")
    same(len(s.marks()), undo_store.KEEP + 1)


@shop("H6 a full store drops the oldest first, across chats, and keeps what the others need", cap=3_000_000)
def _(s):
    for i in range(6):
        s.ai(("to.bin", os.urandom(1_000_000)), sid="c%d" % i)
    left = [i for i in range(6) if s.marks("c%d" % i)]
    assert left and left == list(range(6))[-len(left):], left
    assert s.undo.store.size() <= 4_100_000, s.undo.store.size()
    same(undo_store.CAP, 1000 * 1024 * 1024, "imposed")
    s.back(s.marks("c5")[0]["id"], sid="c5")
    assert s.there("to.bin")


@shop("H6 the more room is needed the more goes, yet never over twice what had to; each time only the oldest")
def _(s):
    for need, most in ((1, 2), (4, 8), (10, 20)):
        store = undo_store.Store(s.room("kho%d" % need))
        for i in range(30):
            s.put("to.bin", os.urandom(1_000_000))
            store.publish(store.snapshot(s.ws), "s", i, "")
        store.cap = store.size()
        assert store.make_room(need * 1_000_000)
        left = [m["luot"] for m in store.marks()]
        same(left, list(range(30))[-len(left):])
        assert need <= 30 - len(left) <= most, (need, len(left))
    assert not store.make_room(store.cap + 1)


@shop("H7 deleting a chat removes its checkpoints, records and contents")
def _(s):
    s.ai(("bi-mat.txt", b"NOI DUNG RIENG"))
    s.ai(("trang.html", "x"))
    s.ai(("trang.html", "y"), sid="khac")
    s.undo.forget("s")
    same((s.marks(), len(s.marks("khac"))), ([], 1))
    same(len(os.listdir(s.room("state/checkpoints/activity"))), 1)
    s.undo.forget("khac")
    same(os.listdir(s.room("state/checkpoints/packs")), [])


@shop("H10 differences: text, no text, not kept, cut at 60,000 characters (imposed)")
def _(s):
    s.put("nang.bin", b"x" * (20 * 1024 * 1024 + 1))
    s.put("dai.txt", "".join("dong %d\n" % i for i in range(9000)))
    mark = s.ai(("trang.html", "<p>\r\nxin chao\r\n</p>\r\n"), ("anh/bia.png", b"\0\2"), ("rong.txt", ""),
                ("dai.txt", "".join("hang %d\n" % i for i in range(9000))))

    def diff(rel):
        return s.undo.view("s", mark, rel)["diff"]
    same(diff("trang.html"), "--- mốc/trang.html\n+++ hiện tại/trang.html\n@@ -1,3 +1,3 @@\n <p>\n-chao\n+xin chao\n </p>")
    same((diff("anh/bia.png"), diff("rong.txt")), ("", ""))
    same(diff("nang.bin"), "(không so được: quá lớn nên mốc không giữ nội dung)")
    head, _, last = diff("dai.txt").rpartition("\n")
    same(len(head), 60_000)
    whole = sum(len("%s %d" % (w, i)) + 2 for w in ("dong", "hang") for i in range(9000)) - 1 + len(
        "--- mốc/dai.txt\n+++ hiện tại/dai.txt\n@@ -1,9000 +1,9000 @@\n")
    same(last, "… [diff dài %d ký tự, đã cắt]" % whole)
    s.undo.pick = en
    has(diff("trang.html"), "--- point/trang.html", "+++ now/trang.html")
    has(diff("dai.txt"), "… [the diff has %d characters, cut here]" % (whole - 3))      # shorter names in the head
    same(diff("nang.bin"), "(cannot compare: too big, so this point does not hold its content)")
    # C4: the same text as the standard library makes, whatever the changes
    import difflib
    import random
    from line_diff import unified
    dice = random.Random(3)
    for _ in range(300):
        a = ["d%d" % i for i in range(dice.randrange(30))]      # no line twice, so there is only one shortest answer
        b = [x + "z" * (dice.random() < 0.1) for x in a if dice.random() > 0.1] + ["moi"] * dice.randrange(2)
        same(unified(a, b, "x", "y").split("\n") if a != b else [], list(difflib.unified_diff(a, b, "x", "y", lineterm="")))


@shop("C4 a file that cannot be read now: no difference, and the reason")
def _(s):
    import undo
    mark = s.ai(("trang.html", "x"))

    def closed(path, mode="r", *a, **k):
        raise PermissionError(13, "x")
    undo.open = closed      # stands in for a file another program holds
    try:
        same(s.undo.view("s", mark, "trang.html")["diff"], "(không so được: bản hiện tại đang không đọc được)")
    finally:
        del undo.open


@shop("H13 the present state is saved first; when that fails nothing changes")
def _(s):
    mark = s.ai(("trang.html", "moi"))
    real = s.undo.store.publish
    s.undo.store.publish = lambda *a, **k: (_ for _ in ()).throw(OSError(28, "x"))
    has(fails(lambda: s.back(mark)), "Chưa hoàn tác gì cả vì không cất được trạng thái hiện tại trước: ổ đĩa đã đầy")
    same(s.get("trang.html"), b"moi")
    s.undo.store.publish = real
    s.undo.store.cap = 1                                    # a full store does not stop an undo
    same(s.back(mark)["da_tra"], ["trang.html"])


@shop("H14 H15 one named file, or everything, also what the owner changed")
def _(s):
    mark = s.ai(("trang.html", "moi"))
    s.owner("gia.csv", "chu sua")
    s.owner("trang.html", "chu sua")
    same(s.back(mark)["da_tra"], [])
    same(s.back(mark, file="gia.csv")["da_tra"], ["gia.csv"])
    same(s.get("trang.html"), b"chu sua")
    same(s.back(mark, everything=True)["da_tra"], ["trang.html"])


@shop("H16b a file that changes during the undo is left alone, others go back")
def _(s):
    mark = s.ai(("trang.html", "moi"), ("gia.csv", "moi"))
    real = s.undo.publish_before_undo

    def meanwhile(*a):
        s.put("gia.csv", "chu dang go")
        return real(*a)
    s.undo.publish_before_undo = meanwhile
    got = s.back(mark)
    same((got["da_tra"], s.get("gia.csv")), (["trang.html"], b"chu dang go"))
    has(got["giu_nguyen"][0], "gia.csv (file vừa đổi trong lúc hoàn tác, hãy thử lại)")


@shop("H16c links and junctions are never followed, changed or removed")
def _(s):
    out = s.room.put("ngoai/a.txt", "ngoai")
    mark = s.ai(("thu/a.txt", "x"), ("dich.txt", "x"))
    os.remove(s.ws + "/thu/a.txt")
    os.rmdir(s.ws + "/thu")
    link(s.room("ngoai"), s.ws + "/thu", folder=True)
    try:
        link(s.ws + "/dich.txt", s.ws + "/noi")
        linked = True
    except Skip:
        linked = False
    got = s.back(mark, everything=True)
    assert os.path.exists(out) and s.there("thu/a.txt") and s.there("thu")
    if linked:
        assert s.there("dich.txt") and s.there("noi")
        has(" ".join(got["giu_nguyen"]), "đang có một liên kết trỏ tới file này")
    fails(lambda: s.undo.view("s", mark, "thu/a.txt"))


@shop("H16c a name that only changed its letter case comes back, content and all")
def _(s):
    mark = s.ai(("x.txt", "x"))
    os.rename(s.ws + "/trang.html", s.ws + "/TRANG.html")
    os.rename(s.ws + "/anh", s.ws + "/Anh")
    s.undo.note_activity("s")
    s.back(mark)
    same(sorted(os.listdir(s.ws)), ["anh", "gia.csv", "trang.html"] if os.path.exists(s.ws + "/ANH") else
         ["Anh", "anh", "gia.csv", "trang.html"])
    same((s.get("trang.html")[:3], s.get("anh/bia.png")[:4]), (b"<p>", b"\x89PNG"))


@shop("H12 L3-11 a file and a folder that changed places; empty folders go only when in the way")
def _(s):
    s.put("a", "file")
    s.put("b/c", "file")
    mark = s.ai(("moi/x", "1"))
    os.remove(s.ws + "/a")
    s.put("a/sau/x", "1")
    os.remove(s.ws + "/b/c")
    os.rmdir(s.ws + "/b")
    s.put("b", "1")
    s.undo.note_activity("s")
    s.back(mark)
    same((s.get("a"), s.get("b/c")), (b"file", b"file"))
    assert s.there("moi") and not s.there("moi/x")


@shop("H17 changes by a command are the AI's; changes between two turns are the owner's")
def _(s):
    one = s.ai(("x.txt", "x"))
    s.put("gia.csv", "lenh doi")
    s.undo.note_activity("s")
    same(s.back(one)["da_tra"], ["gia.csv", "x.txt"])
    one = s.ai(("x.txt", "x"))
    time.sleep(0.15)
    s.put("gia.csv", "chu doi giua hai luot")
    time.sleep(0.15)
    s.ai(("trang.html", "x"))
    got = s.back(one)
    same(got["da_tra"], ["trang.html", "x.txt"])
    has(got["giu_nguyen"][0], "gia.csv")


@shop("5 paths that lead out are refused, and marks of another chat")
def _(s):
    mark = s.ai(("trang.html", "x"))
    s.room.put("ngoai.txt", "bi mat")
    for rel in ("../ngoai.txt", s.room("ngoai.txt"), "/etc/hosts", "a/../../ngoai.txt", "a\0"):
        fails(lambda: s.undo.view("s", mark, rel), "đường dẫn nằm ngoài thư mục làm việc")
        fails(lambda: s.back(mark, file=rel), "đường dẫn nằm ngoài thư mục làm việc")
    fails(lambda: s.back(mark, sid="khac"), "không có mốc đó trong phiên này")
    for odd in ("la", "../../x", "", None):
        fails(lambda: s.undo.view("s", odd), "không có mốc")
    import shutil
    shutil.rmtree(s.ws)
    fails(lambda: s.undo.view("s", mark), "thư mục làm việc của mốc này không còn trên đĩa")


@shop("4 the record of who did what is lost: changed files stay, removed ones come back")
def _(s):
    mark = s.ai(("trang.html", "moi"), ("gia.csv", None))
    folder = s.room("state/checkpoints/activity")
    with open(os.path.join(folder, os.listdir(folder)[0]), "w") as f:
        f.write("{hong")
    s.again()
    got = s.back(mark)
    same(got["da_tra"], ["gia.csv"])
    has(got["giu_nguyen"][0], "trang.html", "không còn ghi chép")


@shop("4 a write that fails halfway leaves the file as it was")
def _(s):
    import undo_restore
    mark = s.ai(("trang.html", "ban moi dai hon mot chut"), ("gia.csv", None))
    real, calls = undo_restore._write_all, []

    def broken(f, data):
        calls.append(1)
        if len(calls) == 1:
            f.seek(0)
            f.write(b"@@")
            raise OSError(28, "x")
        return real(f, data)
    undo_restore._write_all = broken
    try:
        got = s.back(mark, file="trang.html")
        same((got["da_tra"], s.get("trang.html")), ([], b"ban moi dai hon mot chut"))
        same(got["giu_nguyen"], ["trang.html (lỗi: ổ đĩa đã đầy)"])
        undo_restore._write_all = lambda f, d: (_ for _ in ()).throw(OSError(28, "x"))
        got = s.back(mark, file="trang.html")
        has(got["giu_nguyen"][0], "trang.html (file đang ghi dở vì ổ đĩa đã đầy; bản trước khi hoàn tác nằm trong mốc an toàn)")
        same(s.back(mark, file="gia.csv")["da_tra"], [])
        assert not s.there("gia.csv")
    finally:
        undo_restore._write_all = real


@shop("4 stopped in the middle of an undo: the list says so, and that checkpoint gives whole files back")
def _(s):
    s.ai(("trang.html", "ban dep"))
    mark = s.ai(("x.txt", "x"))
    s.put("trang.html", "ban d")
    s.room.put("state/checkpoints/undoing/0123456789abcdef.json", "".join(json.dumps(
        {"sid": "s", "ws": s.ws, "moc": mark, "file": f}) + "\n" for f in ("", "trang.html")) + '{"sid": "s", "ws')
    os.utime(s.ws + "/trang.html", (time.time() + LATER,) * 2)
    s.again()
    row = next(r for r in s.marks() if r["id"] == mark)
    same(row["ly_do"], 'trước khi hoàn tác. Lần hoàn tác đó bị ngắt giữa chừng, file "trang.html" có thể đang ghi dở; mốc này giữ bản '
         'đầy đủ của nó')
    s.back(mark)
    same(s.get("trang.html"), b"ban dep")
    lacks(next(r for r in s.marks() if r["id"] == mark)["ly_do"], "bị ngắt")
    s.room.put("state/checkpoints/undoing/0123456789abcdef.json", json.dumps({"sid": "s", "ws": s.ws, "moc": mark, "file": ""}) + "\n")
    s.again()
    has(next(r for r in s.marks() if r["id"] == mark)["ly_do"], "nên mới trả lại một phần; mốc này giữ trạng thái ngay trước đó")


@shop("4 a damaged kept copy is kept again from disk; one that cannot be read leaves the file alone")
def _(s):
    s.ai(("a.txt", "x"))
    mark = s.ai(("trang.html", "hien tai la day"))
    s.ai(("gia.csv", "moi"))
    store = s.undo.store

    def spoil(text):
        at = store._table()[hashlib.sha256(text).digest()]
        with open(at[0], "r+b") as f:
            f.seek(at[1])
            f.write(b"\xff" * at[2])
    spoil(b"hien tai la day")
    got = s.back(mark)
    same(got["da_tra"], ["gia.csv", "trang.html"])
    s.back(got["moc_truoc_khi_hoan_tac"])
    same(s.get("trang.html"), b"hien tai la day")
    spoil(b"<p>\r\nchao\r\n</p>\r\n")
    got = s.back(mark)
    same((got["da_tra"], s.get("trang.html")), (["gia.csv"], b"hien tai la day"))
    has(got["giu_nguyen"][0], "bị hỏng")


@shop("L3-1 an existing file is written in place: open programs and rights stay")
def _(s):
    s.put("nhat.log", "mot\n")
    mark = s.ai(("nhat.log", "ai xoa het"))
    with open(s.ws + "/nhat.log", "ab") as f:
        inode = os.stat(s.ws + "/nhat.log").st_ino
        s.back(mark)
        f.write(b"hai\n")
    same((s.get("nhat.log"), os.stat(s.ws + "/nhat.log").st_ino), (b"mot\nhai\n", inode))


@shop("L3-2 a database in use is left whole with advice; closed it goes back")
def _(s):
    s.put("ban.db", "cu")
    mark = s.ai(("ban.db", "moi"), ("ban.db-wal", "dang ghi"), ("x.txt", "x"))
    got = s.back(mark)
    same(got["da_tra"], ["x.txt"])
    has(" ".join(got["giu_nguyen"]), "ban.db (", "ban.db-wal (", "tắt chương trình")
    os.remove(s.ws + "/ban.db-wal")
    same(s.back(mark)["da_tra"], ["ban.db"])


@shop("L3-3 L3-5 L3-7 rules that change, crowds of ignored files, build folders")
def _(s):
    s.put(".gitignore", "*.tmp\n")
    for i in range(undo_scan.CROWD + 1):
        s.put("dl/%d.tmp" % i, "x")
    s.put("le.tmp", "x")
    s.put("dist/a", "x")
    s.put("node_modules/a", "x")
    mark = s.ai((".gitignore", "trang.html\n"), ("trang.html", "moi"), ("dl/giu.txt", "x"))
    snap = s.undo.store.open_mark(s.undo.store.marks("s")[0])
    assert len(snap.left) < 10, "a crowd is one entry"
    same(s.files(mark), {".gitignore": "M", "trang.html": "M"})
    got = s.back(mark)
    same(got["da_tra"], [".gitignore", "trang.html"])
    assert s.there("le.tmp") and s.there("dl/7.tmp") and s.there("dl/giu.txt")
    same(s.get("trang.html")[:3], b"<p>")
    s.back(got["moc_truoc_khi_hoan_tac"])
    same(s.get("trang.html"), b"moi")
    s.back(mark)
    s.put("moi.tmp", "x")
    s.undo.note_activity("s")
    import shutil
    shutil.rmtree(s.ws + "/dist")
    shutil.rmtree(s.ws + "/node_modules")
    s.put("trang.html", "lai")
    s.undo.note_activity("s", s.ws + "/trang.html")
    said = " ".join(s.back(mark)["giu_nguyen"])
    has(said, "moi.tmp", "dist/")
    lacks(said, "node_modules")


@shop("L3-3 L3-7 a crowd of ignored files at the top, no longer ignored, is not new; a new file still is")
def _(s):
    s.put(".gitignore", "*.tmp\n")
    for i in range(undo_scan.CROWD + 1):
        s.put("%d.tmp" % i, "x")
    mark = s.ai(("moi.js", "x"))
    same(s.back(mark)["da_tra"], ["moi.js"])
    s.ai((".gitignore", ""), ("moi.js", "x"), ("con/moi.js", "x"))
    same(s.back(mark)["da_tra"], [".gitignore", "con/moi.js"])
    assert s.there("7.tmp") and s.there("%d.tmp" % undo_scan.CROWD)


@shop("L3-3 a rule with many stars, and a huge .gitignore, cannot hold up a checkpoint")
def _(s):
    s.put(".gitignore", "*a*a*a*a*a*a*b\n*.log\n" + "".join("rieng-%d/*.tmp\n" % i for i in range(60_000)))
    s.put("a" * 100, "x")
    s.put("x.log", "x")
    start = time.perf_counter()
    s.ai(("trang.html", "x"))
    assert time.perf_counter() - start < 5
    snap = s.undo.store.open_mark(s.undo.store.marks("s")[0])
    assert "a" * 100 in snap.files and snap.left["x.log"][0] == "ignored"


@shop("L3-4 heavy files: shrunk, grown, new or gone are named with a reason and never touched")
def _(s):
    heavy = b"x" * (20 * 1024 * 1024 + 1)
    for rel in ("nho-di.bin", "mat.bin", "yen.bin"):
        s.put(rel, heavy)
    mark = s.ai(("to-len.bin", b"x"), ("moi.bin", heavy))
    s.undo.new_turn("s")
    s.undo.before_change("s", s.ws, "x")
    two = s.marks()[0]["id"]
    s.put("nho-di.bin", "x")
    s.put("to-len.bin", heavy + b"y")
    os.remove(s.ws + "/mat.bin")
    s.undo.note_activity("s")
    rows = {f["file"]: (f["trang_thai"], bool(f.get("vi_sao"))) for f in s.undo.view("s", two)["file"]}
    same(rows, {"nho-di.bin": ("M", True), "mat.bin": ("D", True), "to-len.bin": ("M", True)})
    got = s.back(two, file="nho-di.bin")
    same((got["da_tra"], len(got["giu_nguyen"])), ([], 1))
    has(" ".join(s.back(mark, everything=True)["giu_nguyen"]), "moi.bin")
    assert s.there("moi.bin") and s.get("nho-di.bin") == b"x"


@shop("C1 H16b a file from before the checkpoint whose name only changed its letter case is never taken for a new one")
def _(s):
    if not os.path.exists(s.ws + "/GIA.CSV"):
        raise Skip("this disk tells letter cases apart")
    s.put(".gitignore", "*.rieng\n")
    s.put("Kho.zip", b"x" * (30 * 1024 * 1024))
    s.put("Thu/Nang.bin", b"x" * (20 * 1024 * 1024 + 1))
    s.put("Ma.rieng", "cua chu")
    s.put("nho.txt", "nho")
    mark = s.ai(("moi.js", "x"), (".gitignore", ""))
    os.rename(s.ws + "/Kho.zip", s.ws + "/KHO.zip")
    s.put("KHO.zip", b"0123456789")
    os.rename(s.ws + "/Thu", s.ws + "/THU")
    s.put("THU/Nang.bin", "be lai")
    os.rename(s.ws + "/Ma.rieng", s.ws + "/MA.rieng")
    s.put("MA.rieng", "da doi")
    os.rename(s.ws + "/nho.txt", s.ws + "/NHO.txt")
    s.put("NHO.txt", b"x" * (20 * 1024 * 1024 + 1))
    s.undo.note_activity("s")
    big = "quá lớn nên mốc không giữ nội dung"
    want = {"KHO.zip": big, "THU/Nang.bin": big, "MA.rieng": "nằm trong .gitignore nên mốc không giữ nội dung",
            "nho.txt": "bản hiện tại quá lớn để cất trước khi hoàn tác"}
    same({f["file"]: f["vi_sao"] for f in s.undo.view("s", mark)["file"] if "vi_sao" in f}, want)
    has(s.undo.view("s", mark, "KHO.zip")["diff"], big)
    for name in ("KHO.zip", "Kho.zip"):
        same(s.back(mark, file=name)["giu_nguyen"], ["KHO.zip (%s)" % big])
    said = ["%s (%s)" % row for row in want.items()]
    got = s.back(mark)
    same((got["da_tra"], sorted(got["giu_nguyen"])), ([".gitignore", "moi.js"], sorted(said)))
    s.back(got["moc_truoc_khi_hoan_tac"])
    got = s.back(mark, everything=True)
    same((got["da_tra"], sorted(got["giu_nguyen"])), ([".gitignore", "moi.js"], sorted(said)))
    same((s.get("KHO.zip"), s.get("THU/Nang.bin"), s.get("MA.rieng")), (b"0123456789", b"be lai", b"da doi"))


@shop("C1 H16 an ignored folder that changed its letter case is named; a file in it asked for by name gets its reason")
def _(s):
    if not os.path.exists(s.ws + "/GIA.CSV"):
        raise Skip("this disk tells letter cases apart")
    s.put(".gitignore", "Rieng/\n")
    s.put("Rieng/a.txt", "chu")
    s.put("Rieng/b.txt", "chu")
    mark = s.ai(("moi.js", "x"), (".gitignore", ""))
    os.rename(s.ws + "/Rieng", s.ws + "/rIENG")
    s.put("rIENG/a.txt", "da doi")
    s.undo.note_activity("s")
    why = " (nằm trong .gitignore nên mốc không giữ nội dung)"
    same(s.files(mark), {".gitignore": "M", "moi.js": "A"})
    same(s.back(mark, file="rIENG/a.txt")["giu_nguyen"], ["rIENG/a.txt" + why])
    got = s.back(mark)
    same((got["da_tra"], got["giu_nguyen"]), ([".gitignore", "moi.js"], ["rIENG/" + why]))
    s.back(got["moc_truoc_khi_hoan_tac"])
    same(s.back(mark, everything=True)["giu_nguyen"], ["rIENG/" + why])
    same(s.get("rIENG/a.txt"), b"da doi")
    same(s.back(mark, file="gia.csv")["giu_nguyen"], [])


@shop("C3 C5 the words of a point and of files left alone, in both languages")
def _(s):
    from undo_restore import REASONS
    want = {"big": "too big, so this point does not hold its content", "new_link": "new since this point, but a link to another place",
            "theirs": "changed after Naota last worked, possibly by you", "skipped": "restore points do not cover this folder",
            "unsure": "not certain whether Naota or you changed it", "in_way": "a folder with files is there now",
            "big_now": "the present version: too big to save before undoing", "damaged": "the saved copy of this file is damaged"}
    same({k: REASONS[k][1] for k in want}, want)
    s.put("yen.bin", b"x" * (20 * 1024 * 1024 + 1))
    s.undo.pick = en
    mark = s.ai(("trang.html", "x"))
    s.put("nang.bin", b"x" * (20 * 1024 * 1024 + 1))
    s.owner("gia.csv", "chu")
    got = s.back(mark)
    same(got["giu_nguyen"], ["gia.csv (changed after Naota last worked, possibly by you)",
                             "nang.bin (new since this point, but too big to save before undoing)"])
    same(s.marks()[0]["ly_do"], "before undoing")
    fails(lambda: s.back("la"), "this session has no such point")
    s.undo.store.cap = 3 * 1024 * 1024
    s.undo.new_turn("s")
    from undo_store import NoRoom
    same(s.undo._why(NoRoom("full")), "the store of restore points is over 3 MB")


@shop("L3-6 odd names go back exactly, and only they")
def _(s):
    names = ["gi\u00e1 b\u00e1n l\u1ebb.txt", "a[1].bin", "it's.txt"] + ([] if os.name == "nt" else [':a"b.txt', "a\\b"])
    for n in names + ["a1.bin"]:
        s.put(n, "cu")
    mark = s.ai(*[(n, "moi") for n in names])
    s.owner("a1.bin", "chu")
    same(s.back(mark)["da_tra"], sorted(names))
    same(s.get("a1.bin"), b"chu")
    s.put("a[1].bin", "x")
    same(s.back(mark, file="a[1].bin")["da_tra"], ["a[1].bin"])


@shop("6.5 imposed: 40 names of files left alone, then a number")
def _(s):
    mark = s.ai(("x.txt", "x"))
    for i in range(45):
        s.owner("c%02d.txt" % i, "x")
    said = s.back(mark)["giu_nguyen"]
    same(len(said), 41)
    has(said[-1], "… và 5 mục khác")


@shop("7 two chats at once; one long checkpoint does not hold up another folder")
def _(s):
    other = s.room("khac")
    s.room.put("khac/a.txt", "1")
    gate = threading.Event()
    real = s.undo._admit

    def slow(weight, need):
        if threading.current_thread().name == "cham":
            gate.wait(10)
        return real(weight, need)
    s.undo._admit = slow
    job = threading.Thread(target=lambda: s.undo.before_change("s", s.ws, "x"), name="cham")
    job.start()
    start = time.perf_counter()
    same(s.undo.before_change("k", other, "x"), "")
    s.undo.new_turn("s")
    assert time.perf_counter() - start < 3
    gate.set()
    job.join()
    same((len(s.marks("s")), len(s.marks("k"))), (1, 1))


@shop("clearing out never spoils a checkpoint in the making")
def _(s):
    s.ai(("a.bin", os.urandom(5000)))
    real = s.undo.store.publish

    def meanwhile(*a, **k):
        s.undo.store.clear_out()
        return real(*a, **k)
    s.undo.store.publish = meanwhile
    mark = s.ai(("a.bin", "x"))
    s.undo.store.publish = real
    s.back(mark)
    same(len(s.get("a.bin")), 5000)


@shop("both parts together: the file tools save the point and report, one press brings all back")
def _(s):
    import asyncio
    from file_tools import FULL, FileTools, Turn
    os.makedirs(s.room("nao"))
    save, told = s.undo.hooks("s", [s.ws])
    turn = Turn(brain=s.room("nao"), workspaces=[s.ws], session="s", level=FULL, is_bot=False, pick=vi, sealed=lambda p: "",
                secret=lambda p: False, protected=lambda r: False, checkpoint=save, touched=told)
    tools = FileTools()
    s.undo.new_turn("s")
    has(asyncio.run(tools.write_file(turn, {"path": "moi.js", "content": "x"})), "Đã ghi")
    has(asyncio.run(tools.edit_file(turn, {"path": "trang.html", "old_string": "chao", "new_string": "xin"})), "Đã sửa")
    same([m["ly_do"] for m in s.marks()], ["ghi moi.js"])
    same(s.back(s.marks()[0]["id"])["da_tra"], ["moi.js", "trang.html"])
    home = os.path.expanduser("~")
    save, told = s.undo.hooks("h", [home])
    has(save(os.path.join(home, "x.txt"), "ghi"), "thư mục home")


@shop("H3 very long paths are saved and go back")
def _(s):
    rel = "/".join(["thu-muc-ten-dai-%02d" % i + "x" * 30 for i in range(8)]) + "/a.txt"
    from fs_paths import long_path
    path = long_path(os.path.join(s.ws, rel.replace("/", os.sep)))

    def put(text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
    put("cu")
    mark = s.ai(("x.txt", "x"))
    put("moi")
    s.undo.note_activity("s")
    try:
        same(s.back(mark)["da_tra"], [rel, "x.txt"])
        with open(path) as f:
            same(f.read(), "cu")
    finally:
        import shutil
        shutil.rmtree(long_path(os.path.join(s.ws, rel.split("/")[0])) if os.name != "nt" else "\\\\?\\" + os.path.join(s.ws, rel.split("/")[0]))


@case("7 target: the second checkpoint of 10,000 files takes about a second")
def _():
    s = Shop()
    try:
        for i in range(10_000):
            s.put("d%03d/f%05d.txt" % (i % 200, i), "noi dung %d\n" % i)
        past = time.time() - 100
        for d, _, names in os.walk(s.ws):
            for n in names:
                os.utime(os.path.join(d, n), (past, past))
        times = []
        for _ in range(3):
            s.undo.new_turn("s")
            start = time.perf_counter()
            same(s.undo.before_change("s", s.ws, "x"), "")
            times.append(time.perf_counter() - start)
        print("      first %.2fs, then %.2fs and %.2fs" % tuple(times))
        assert min(times[1:]) < 3
    finally:
        s.room.close()


main()
