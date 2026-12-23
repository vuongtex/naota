"""Checkpoints saved by earlier releases (hoan-tac-luot 6.2), built by hand from the description with git."""
import hashlib
import json
import os
import subprocess
import time

from undo_files_kit import Room, Skip, case, has, main, same, vi

from undo import Undo, UndoError

ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_CONFIG_NOSYSTEM": "1",
       "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "n", "GIT_AUTHOR_EMAIL": "n@n", "GIT_COMMITTER_NAME": "n",
       "GIT_COMMITTER_EMAIL": "n@n"}


class Past:
    """A state folder as an earlier release left it."""

    def __init__(self):
        self.room = Room()
        self.ws, self.points = self.room("cua-hang"), self.room("state/checkpoints")
        os.makedirs(self.ws)
        os.makedirs(self.points)
        self.git("init", "-q", "--bare", self.points + "/store", bare=False)
        self.rows = []

    def git(self, *args, data=None, bare=True):
        try:
            return subprocess.run(["git", *(["--git-dir=" + self.points + "/store"] if bare else []), *args], input=data, env=ENV,
                                  capture_output=True, check=True).stdout.decode().strip()
        except OSError:
            raise Skip("no git here") from None

    def mark(self, files, left=None, when=1000.5, reason="s\u1eeda file"):
        """files: {name: bytes}; left: the naota-left-out record, or None for releases that had none."""
        tree = {}
        for rel, data in files.items():
            at = tree
            for part in rel.split("/")[:-1]:
                at = at.setdefault(part, {})
            at[rel.rsplit("/", 1)[-1]] = data

        def build(node):
            rows = b""
            for name, v in node.items():
                kind = ("040000 tree " + build(v)) if isinstance(v, dict) else \
                    "100644 blob " + self.git("hash-object", "-w", "--stdin", data=v)
                rows += ("%s\t%s" % (kind, name)).encode() + b"\0"
            return self.git("mktree", "-z", data=rows)
        text = "moc" + ("\n\nnaota-left-out: " + json.dumps(left) if left is not None else "")
        commit = self.git("commit-tree", build(tree), data=text.encode())
        i = "20261201-08%02d00-a1b2c3" % len(self.rows)
        ref = "refs/naota/%s/%s" % (hashlib.sha256(b"s").hexdigest()[:16], i)
        self.git("update-ref", ref, commit)
        self.rows.append({"id": i, "ws": self.ws, "ref": ref, "commit": commit, "luc": when + len(self.rows), "luot": len(self.rows) + 1,
                          "ly_do": reason})
        return i

    def save(self, book="so-2.json", activity=None):
        self.room.put("state/checkpoints/" + book, json.dumps({"s": self.rows}))
        if activity:
            self.room.put("state/checkpoints/activity/%s.json" % hashlib.sha256(b"s").hexdigest()[:32], json.dumps(activity))
        return Undo(self.room("state"), vi)

    def put(self, rel, data):
        return self.room.put("cua-hang/" + rel, data)

    def get(self, rel):
        return self.room.get("cua-hang/" + rel)


def past(name):
    def wrap(fn):
        def run():
            p = Past()
            try:
                fn(p)
            finally:
                p.room.close()
        return case(name)(run)
    return wrap


def sha(data):
    return hashlib.sha256(data).hexdigest()


@past("6.2 a checkpoint with its left-out record: list, view, differences, go back and forth")
def _(p):
    stat = [30_000_000, 5]
    i = p.mark({"trang.html": b"cu\r\n", "anh/b\u00eca.png": b"\0\1", "mat.txt": b"mat"}, {"phim.mov": ["big", *stat], "rieng/": ["ignored", 0, 0]})
    a, moi, chu = p.put("trang.html", "moi"), p.put("moi.js", "x"), p.put("chu.txt", "cua chu")
    p.put("anh/b\u00eca.png", b"\0\1")
    p.put("rieng/k", "x")
    undo = p.save(activity={"active": time.time() - 500, "written": {a: sha(b"moi"), moi: sha(b"x")}, "not_ours": {chu: sha(b"cua chu")}})
    same([(m["id"], m["luc"], m["luot"], m["ly_do"]) for m in undo.list_marks("s")["moc"]], [(i, 1000.5, 1, "s\u1eeda file")])
    rows = {f["file"]: f["trang_thai"] for f in undo.view("s", i)["file"]}
    same(rows, {"trang.html": "M", "moi.js": "A", "chu.txt": "A", "mat.txt": "D", "phim.mov": "D"})
    has(undo.view("s", i, "trang.html")["diff"], "@@ -1 +1 @@\n-cu\n+moi")
    got = undo.restore("s", i)
    same(got["da_tra"], ["mat.txt", "moi.js", "trang.html"])
    has(" ".join(got["giu_nguyen"]), "chu.txt (không chắc do Naota hay bạn sửa)", "phim.mov (quá lớn")
    same((p.get("trang.html"), p.get("mat.txt")), (b"cu\r\n", b"mat"))
    undo.restore("s", got["moc_truoc_khi_hoan_tac"])
    same((p.get("trang.html"), p.get("moi.js")), (b"moi", b"x"))


@past("6.2 older ones without that record: unknown age stays, CRLF alone is no change, LFS pointers stay")
def _(p):
    i = p.mark({"dong.txt": b"mot\nhai\n", "doi.txt": b"mot\n", "to.psd": b"version https://git-lfs.github.com/spec/v1\noid x\n"})
    p.put("dong.txt", b"mot\r\nhai\r\n")
    d = p.put("doi.txt", b"khac\r\n")
    p.put("to.psd", b"noi dung that")
    p.put("la.txt", b"x")
    undo = p.save(activity={"active": time.time() + 100, "written": {d: sha(b"khac\r\n")}})
    rows = {f["file"]: (f["trang_thai"], "vi_sao" in f) for f in undo.view("s", i)["file"]}
    same(rows, {"doi.txt": ("M", False), "to.psd": ("M", True), "la.txt": ("A", True)})
    same(undo.view("s", i, "to.psd")["diff"], "(không so được: mốc cũ chỉ giữ con trỏ Git LFS, không giữ nội dung thật)")     # C4
    got = undo.restore("s", i, everything=True)
    same((got["da_tra"], p.get("doi.txt")), (["doi.txt"], b"mot\n"))
    has(" ".join(got["giu_nguyen"]), "LFS", "la.txt (")
    assert p.get("la.txt") == b"x" and p.get("to.psd") == b"noi dung that"


@past("6.2 so.json is read only while there is no so-2.json, and never written")
def _(p):
    i = p.mark({"a.txt": b"cu"})
    a = p.put("a.txt", "moi")
    undo = p.save("so.json", {"active": 1, "written": {a: sha(b"moi")}})
    before = p.room.get("state/checkpoints/so.json")
    same(len(undo.list_marks("s")["moc"]), 1)
    undo.before_change("s", p.ws, "x")
    same(undo.restore("s", i)["da_tra"], ["a.txt"])
    undo.forget("s")
    same(undo.list_marks("s")["moc"], [])
    same(p.room.get("state/checkpoints/so.json"), before)
    p.room.put("state/checkpoints/so-2.json", "{}")
    same(Undo(p.room("state"), vi).list_marks("s")["moc"], [])


@past("6.2 a damaged book is put aside, not overwritten; one that cannot be read is an error, not an empty list")
def _(p):
    p.mark({"a.txt": b"cu"})
    undo = p.save()
    p.room.put("state/checkpoints/so-2.json", '{"s": [')
    same(undo.list_marks("s")["moc"], [])
    aside = [n for n in os.listdir(p.points) if "hong" in n]
    same(p.room.get("state/checkpoints/" + aside[0]), b'{"s": [')
    try:
        os.remove(p.points + "/so-2.json")
    except OSError:
        pass
    os.makedirs(p.points + "/so-2.json")        # opening a folder fails like a locked file does
    try:
        undo.list_marks("s")
        raise AssertionError
    except UndoError as e:
        has(str(e), "giữ")
    p.put("a.txt", "x")
    has(undo.before_change("s", p.ws, "x"), "Không tạo được mốc khôi phục", "bị chương trình khác giữ")
    same(undo.store.marks("s"), [])


@past("6.2 the old store: gone with its last checkpoint; an unknown commit or no git is said")
def _(p):
    i = p.mark({"a.txt": b"cu"})
    p.put("a.txt", "x")
    undo = p.save()
    path = os.environ["PATH"]
    os.environ["PATH"] = ""
    try:
        undo.view("s", i)
        raise AssertionError
    except UndoError as e:
        has(str(e), "git")
    finally:
        os.environ["PATH"] = path
    assert undo.store.size() > 0
    undo.forget("s")
    assert not os.path.exists(p.points + "/store")


@past("6.2 GIT_ variables of the server do not lead to another store")
def _(p):
    i = p.mark({"a.txt": b"cu"})
    p.put("a.txt", "x")
    undo = p.save()
    os.environ["GIT_DIR"] = os.environ["GIT_OBJECT_DIRECTORY"] = p.room("khong")
    try:
        same(len(undo.view("s", i)["file"]), 1)
    finally:
        del os.environ["GIT_DIR"], os.environ["GIT_OBJECT_DIRECTORY"]


main()
