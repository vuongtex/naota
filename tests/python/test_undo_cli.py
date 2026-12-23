"""Undo for engines with their own tools (hoan-tac-luot: H20-H26, 6.3), and the HTTP addresses (6.1)."""
import asyncio
import json
import os
import time

from undo_files_kit import Room, Skip, case, en, has, lacks, main, same, vi

import undo_cli
from undo import Undo


NO_POINT = "⚠ Lượt này không hoàn tác được."
TOO_HEAVY = "⚠ Thư mục quá nặng, chat này không hoàn tác được."


class Shop:
    def __init__(self, **kw):
        self.room = Room()
        self.ws = self.room("cua-hang")
        for rel, data in (("gia.csv", "ten,gia\n"), ("trang.html", "cu\n"), ("anh/bia.png", b"\0png"), ("a.txt", "1"), ("b.txt", "2")):
            self.put(rel, data)
        old = time.time() - 3600
        for rel in ("gia.csv", "trang.html", "anh/bia.png", "a.txt", "b.txt"):
            os.utime(self.path(rel), (old, old))
        self.log = []
        self.undo = Undo(self.room("state"), vi, log=self.log.append, **kw)

    def path(self, rel):
        return os.path.join(self.ws, rel)

    def put(self, rel, data):
        return self.room.put("cua-hang/" + rel, data)

    def get(self, rel):
        return self.room.get("cua-hang/" + rel)

    def turn(self, *steps, sid="s", folders=None, warn=""):
        """Run one turn. A step is ("tool", name, args), ("edited", changes), ("done",) or a function."""
        async def go():
            said = await self.undo.cli_before(sid, [self.ws] if folders is None else folders)
            same(said, warn)
            for step in steps:
                if callable(step):
                    await asyncio.sleep(0.06)       # keeps the moments apart, as real work does
                    step()
                    await asyncio.sleep(0.06)
                else:
                    await {"tool": self.undo.cli_tool, "edited": self.undo.cli_edited, "done": self.undo.cli_done}[step[0]](
                        sid, *step[1:])
            await self.undo.cli_after(sid)
        asyncio.run(go())
        return self.marks(sid)

    def edit(self, rel, data, tool="Edit", **args):
        """An engine's own edit: call, change, result."""
        return [("tool", tool, args or {"file_path": self.path(rel)}), lambda: self.put(rel, data), ("done",)]

    def run(self, command, work, tool="Bash", key="command"):
        return [("tool", tool, {key: command}), work, ("done",)]

    def marks(self, sid="s"):
        return self.undo.list_marks(sid)["moc"]

    def back(self, **kw):
        return self.undo.restore("s", self.marks()[0]["id"], **kw)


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


@shop("H23 example 8: edits and commands of the engine go back, the owner's typing stays and is named")
def _(s):
    def move():
        os.rename(s.path("anh/bia.png"), s.path("anh/cu.png"))
    rows = s.turn(*s.edit("trang.html", "moi\n"), lambda: s.put("gia.csv", "chu go them\n"),
                  *s.run("mv anh/bia.png anh/cu.png", move))
    same(len(rows), 1)
    same(rows[0]["ly_do"], "trước lượt này")
    got = s.back()
    same(got["da_tra"], ["anh/bia.png", "anh/cu.png", "trang.html"])
    same((s.get("trang.html"), s.get("anh/bia.png"), s.get("gia.csv")), (b"cu\n", b"\0png", b"chu go them\n"))
    same(got["giu_nguyen"], ["gia.csv (không chắc do Naota hay bạn sửa)"])
    s.undo.restore("s", got["moc_truoc_khi_hoan_tac"])
    same(s.get("trang.html"), b"moi\n")
    got = s.undo.restore("s", rows[0]["id"], file="gia.csv")        # H14
    same(got["da_tra"], ["gia.csv"])


@shop("H23 the owner goes on with a file the engine edited, in the same turn: left alone; H15 still brings it back")
def _(s):
    s.turn(*s.edit("trang.html", "moi\n"), lambda: s.put("trang.html", "moi, chu sua tiep\n"))
    same(s.back()["da_tra"], [])
    same(s.undo.restore("s", s.marks()[-1]["id"], everything=True)["da_tra"], ["trang.html"])


@shop("H23 commands: by name, by folder, by pattern; not by a name that is only alike")
def _(s):
    def write(*rels):
        return lambda: [s.put(r, "x") for r in rels]
    s.turn(*s.run("sed -i s/1/x/ *.txt", write("a.txt", "b.txt")), *s.run("convert 'anh' -all", write("anh/bia.png")),
           *s.run("echo gia.csv.bak trang.htm", write("gia.csv", "trang.html")))
    got = s.back()
    same(got["da_tra"], ["a.txt", "anh/bia.png", "b.txt"])
    same(len(got["giu_nguyen"]), 2)
    s.turn(*s.run("rm " + s.path("a.txt").replace("\\", "/"), lambda: os.remove(s.path("a.txt"))),
           *s.run("cd anh && ls", write("gia.csv")))
    same(s.back()["da_tra"], ["a.txt"])


@shop("H23 a change made before the command began, or after it ended, is not the command's")
def _(s):
    s.turn(lambda: s.put("a.txt", "chu"), *s.run("cat a.txt b.txt", lambda: None), lambda: s.put("b.txt", "chu"))
    same(s.back()["da_tra"], [])


@shop("6.3 every engine's way of telling")
def _(s):
    s.turn(*s.edit("a.txt", "x", "replace_file_content", TargetFile=s.path("a.txt")),
           *s.edit("b.txt", "x", "str_replace", path="b.txt", command="str_replace"),
           *s.edit("anh/bia.png", "x", "NotebookEdit", notebook_path=s.path("anh/bia.png")),
           lambda: s.put("gia.csv", "x"), ("edited", [{"path": "gia.csv"}]),
           *s.run(["bash", "-lc", "echo x > trang.html"], lambda: s.put("trang.html", "x"), "run_command", "CommandLine"))
    same(len(s.back()["da_tra"]), 5)
    s.turn(("tool", "mcp__kho__sua_la", json.dumps({"noi": {"tep": "a.txt"}})), lambda: s.put("a.txt", "y"), ("done",))
    same(s.back()["da_tra"], ["a.txt"])
    s.turn(("tool", "apply_patch", {"input": "*** Begin Patch\n*** Update File: b.txt\n@@\n"}), lambda: s.put("b.txt", "y"), ("done",))
    same(s.back()["da_tra"], ["b.txt"])
    same(s.marks()[0]["ly_do"], "trước khi hoàn tác")


@shop("6.3 tools that only look never count as an edit, whatever their letter case")
def _(s):
    names = ("cat codebase_search ExitPlanMode file_search Glob google_web_search Grep grep_search list list_dir list_files LS Read "
             "read_file TodoWrite ToolSearch update_plan view view_file WebFetch WebSearch web_fetch web_search").split()
    same(set(n.lower() for n in names) - undo_cli.VIEWERS, set())
    s.turn(*s.edit("a.txt", "chu", "READ"), *s.edit("b.txt", "chu", "str_replace_editor", command="view", path="b.txt"))
    same(s.back()["da_tra"], [])


@shop("H23 calls made side by side are each judged by their own result")
def _(s):
    s.turn(("tool", "Edit", {"file_path": "a.txt"}), ("tool", "Edit", {"file_path": "b.txt"}), lambda: s.put("a.txt", "x"),
           ("done",), lambda: s.put("b.txt", "x"), ("done",), ("done",))
    same(s.back()["da_tra"], ["a.txt", "b.txt"])


@shop("H20 H24 no pinned folder, read-only, or nothing changed: no checkpoint, and older ones stay")
def _(s):
    same(s.turn(*s.edit("a.txt", "x"), folders=[]), [])
    assert not os.path.exists(s.room("state/checkpoints/packs"))
    asyncio.run(s.undo.cli_before("s", [s.ws], read_only=True))
    same(s.marks(), [])
    s.turn(*s.edit("a.txt", "y"))
    for _ in range(3):
        same(len(s.turn(*s.run("date", lambda: None))), 1)


@shop("H21 a copy that is too slow: the turn goes on within 5 seconds and the late copy never shows")
def _(s):
    real, s.undo.store.snapshot = s.undo.store.snapshot, None

    def slow(*a, **k):
        if k.get("keep", True):
            time.sleep(6)
        return real(*a, **k)
    s.undo.store.snapshot = slow
    start = time.perf_counter()
    said = asyncio.run(s.undo.cli_before("s", [s.ws]))
    assert time.perf_counter() - start < 5, "imposed"
    same(said, NO_POINT)
    has(s.log[0], "cua-hang", "5 giây")
    s.put("a.txt", "x")
    asyncio.run(s.undo.cli_after("s"))
    time.sleep(2)
    same((s.marks(), len(s.undo.store._live)), ([], 0))
    same(undo_cli.WAIT, 5.0)


@shop("H22 over 300 MB (imposed) is refused before anything is copied; another pinned folder is still saved")
def _(s):
    heavy = s.room("nang")
    os.makedirs(heavy)
    for i in range(16):
        with open(heavy + "/%d" % i, "wb") as f:
            f.truncate(19 * 1024 * 1024)
    s.turn(*s.edit("a.txt", "x"), folders=[heavy, s.ws], warn=TOO_HEAVY)
    has(s.log[0], "nặng hơn 300 MB", heavy)
    same([m["ws"] for m in s.marks()], [s.ws])
    assert s.undo.store.size() < 1_000_000
    s.turn(folders=[os.path.expanduser("~")], warn=NO_POINT)
    has(s.log[1], "thư mục home")
    s.turn(folders=[heavy])                                         # C2: said once for each chat, also after a restart
    s.undo = Undo(s.room("state"), en)
    s.turn(folders=[heavy])
    s.turn(folders=[heavy, os.path.expanduser("~")], warn="⚠ This turn cannot be undone.")
    s.turn(folders=[heavy], sid="khac", warn="⚠ The folder is too large, this chat cannot be undone.")
    os.remove(heavy + "/0")
    s.undo._cli.clear()
    same(undo_cli.FOLDER_CAP, 300 * 1024 * 1024)


@shop("H25 a full store: this turn has none and says so; room is made afterwards, and only if something changed", cap=2_000_000)
def _(s):
    s.put("to.bin", os.urandom(1_500_000))
    s.turn(*s.edit("a.txt", "x"), sid="cu")
    s.put("to.bin", os.urandom(1_500_000))
    s.turn(*s.run("ls", lambda: None), warn=NO_POINT)
    has(s.log[0], "kho mốc đã quá 1 MB")
    time.sleep(0.5)
    same(len(s.marks("cu")), 1, "nothing changed, nothing dropped")
    s.turn(*s.edit("a.txt", "y"), warn=NO_POINT)
    s.undo.cli_settle("s")
    same(s.marks("cu"), [])
    same(len(s.turn(*s.edit("a.txt", "z"))), 1)


@shop("H26 what was weighed is known after a restart; nobody waits for the weighing")
def _(s):
    async def go():
        await s.undo.cli_before("s", [s.ws])
        await s.undo.cli_tool("s", "Edit", {"file_path": s.path("a.txt")})
        s.put("a.txt", "x")
        await s.undo.cli_done("s")
        s.put("b.txt", "chu")
        start = time.perf_counter()
        await s.undo.cli_after("s")
        return time.perf_counter() - start
    assert asyncio.run(go()) < 0.1
    s.undo.cli_settle("s")
    s.undo = Undo(s.room("state"), vi)
    got = s.back()
    same(got["da_tra"], ["a.txt"])
    has(got["giu_nguyen"][0], "b.txt", "không chắc")


@shop("4 two turns at once in one chat, and events nobody asked for, break nothing")
def _(s):
    async def go():
        await asyncio.gather(s.undo.cli_before("s", [s.ws]), s.undo.cli_before("s", [s.ws]))
        for odd in (None, 5, "{", {"a": None}, ["x"]):
            await s.undo.cli_tool("s", odd, odd)
            await s.undo.cli_edited("s", odd if isinstance(odd, list) else None)
        await s.undo.cli_tool("la", "Edit", {})
        await s.undo.cli_after("la")
        s.put("a.txt", "x")
        await s.undo.cli_after("s")
        await s.undo.cli_after("s")
    asyncio.run(go())
    same(len(s.marks()), 1)


@shop("6.1 the three addresses: shapes, the owner only, 400 with a sentence")
def _(s):
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(undo_cli.__file__), "routes"))
    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.testclient import TestClient
    except Exception:
        raise Skip("FastAPI or its test client is not installed") from None
    from undo_routes import undo_router
    inside = [True]

    def owner():
        if not inside[0]:
            raise HTTPException(401)
    app = FastAPI()
    app.include_router(undo_router(s.undo, owner))
    web = TestClient(app)
    s.turn(*s.edit("a.txt", "x"))
    base = "/coding/session/s/undo"
    row = web.get(base).json()["moc"][0]
    same(sorted(row), ["id", "luc", "luot", "ly_do", "ws"])
    same(web.get(base + "/" + row["id"]).json(), {"ws": s.ws, "file": [{"trang_thai": "M", "file": "a.txt"}]})
    has(web.get(base + "/" + row["id"], params={"file": "a.txt"}).json()["diff"], "@@ -1 +1 @@\n-1\n+x")
    bad = web.get(base + "/khong-co")
    same((bad.status_code, bad.json()["ok"]), (400, False))
    assert bad.json()["error"]
    got = web.post(base + "/" + row["id"], data={"tat_ca": "1"}).json()
    same((got["ok"], got["da_tra"], sorted(got)), (True, ["a.txt"], ["da_tra", "giu_nguyen", "moc_truoc_khi_hoan_tac", "ok"]))
    same(web.post(base + "/" + row["id"], data={"file": "../x"}).status_code, 400)
    inside[0] = False
    same([web.get(base).status_code, web.get(base + "/x").status_code, web.post(base + "/x").status_code], [401] * 3)
    lacks(web.get(base).text, "moc")


main()
