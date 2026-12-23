"""Downloads: keep, list, delete, clean up, and the four addresses."""
import os
import subprocess
import threading
import time
import unicodedata
from datetime import date

from browser_kit import Skip, case, run_all

import browser_downloads
from browser_downloads import DownloadError, Downloads, clean_name
from browser_downloads_routes import make_router

DAY = date(2026, 12, 23)
STORE = Downloads(lambda: DAY)


def put(brain, path, data="x", days_old=0):
    full = os.path.join(brain, *path.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as out:
        out.write(data)
    if days_old:
        when = time.time() - days_old * 86400
        os.utime(full, (when, when))
    return full


def keep(brain, name, data="data"):
    return STORE.store(put(brain, "tmp-download", data), name, brain)


def names(brain, **more):
    return {f["name"]: f for f in STORE.listing(brain, **more)["files"]}


def link_folder(link, target):
    os.makedirs(os.path.dirname(link), exist_ok=True)
    if os.name == "nt":  # a junction needs no special right
        subprocess.run(["cmd", "/c", "mklink", "/J", os.path.normpath(link), target], check=True, capture_output=True)
    else:
        os.symlink(target, link)


@case("H1 stores under browser/<owner's day> of the existing attachments folder")
def _(brain):
    assert keep(brain, "a.csv")[0] == "attachments/browser/2026-12-23/a.csv"
    for style in ("05 - Attachments", "3_attachments", "2. attachments"):
        other = os.path.join(brain, "b" + style[0])
        os.makedirs(os.path.join(other, style))
        assert keep(other, "a.csv") == (f"{style}/browser/2026-12-23/a.csv", "a.csv", 4)
        assert not os.path.exists(os.path.join(other, "attachments"))


@case("H1 several attachments folders: store in the plain one, list and clean all")
def _(brain):
    put(brain, "1 - attachments/browser/2026-01-01/old.csv", days_old=99)
    os.makedirs(os.path.join(brain, "2 - attachments"))
    assert keep(brain, "a.csv")[0].startswith("1 - attachments/")
    os.makedirs(os.path.join(brain, "attachments"))
    assert keep(brain, "b.csv")[0].startswith("attachments/")
    assert set(names(brain)) == {"old.csv", "a.csv", "b.csv"}
    assert STORE.cleanup(brain, 90, dry_run=False)["deleted"] == 1


@case("H2 names: only the last part, legal, visible, with accents and ending")
def _(brain):
    table = {"../../a.sh": "a.sh", "C:\\x\\b.csv": "b.csv", ".env": "env", "": "download", "...": "download", None: "download",
             "CON": "_CON", "nul.txt": "_nul.txt", "Báo cáo: tuần?.xlsx": "Báo cáo_ tuần_.xlsx", "a. ": "a", "console.log": "console.log"}
    for raw, clean in table.items():
        assert clean_name(raw) == clean, (raw, clean_name(raw))
    assert clean_name(unicodedata.normalize("NFD", "tuần.csv")) == unicodedata.normalize("NFC", "tuần.csv")


@case("H2 contract: at least 150 characters kept, ending kept, writable when far too long")
def _(brain):
    name = "Báo cáo " + "b" * 142
    assert clean_name(name) == name and len(name) == 150
    for raw in ("ế" * 9000 + ".xlsx", "x" * 100_000 + ".tar.gz", "x" * 300 + ".searchconnector-ms", "😀" * 300 + ".csv"):
        path, kept, _size = keep(brain, raw)
        assert kept.endswith(raw[raw.index("."):]) and os.path.isfile(os.path.join(brain, *path.split("/")))
    deep = os.path.join(brain, *["d" * 40] * 4)
    os.makedirs(deep, exist_ok=True)
    kept = STORE.store(put(brain, "tmp-download"), "n" * 150, deep)[1]
    assert kept == "n" * 150
    assert [f["name"] for f in STORE.listing(deep)["files"]] == [kept]
    assert len(STORE.delete(deep, [STORE.listing(deep)["files"][0]["path"]])["deleted"]) == 1


@case("H2 equal names get a number and never overwrite, even at the same moment")
def _(brain):
    assert [keep(brain, "Báo cáo tuần.xlsx")[1] for _ in range(3)][1:] == ["Báo cáo tuần (1).xlsx", "Báo cáo tuần (2).xlsx"]
    temps = [put(brain, f"t{i}", f"content {i}") for i in range(12)]
    threads = [threading.Thread(target=STORE.store, args=(t, "same.tar.gz", brain)) for t in temps]
    [t.start() for t in threads], [t.join() for t in threads]
    folder = os.path.join(brain, "attachments/browser/2026-12-23")
    same = [n for n in os.listdir(folder) if n.startswith("same")]
    assert len(same) == 12 and "same (3).tar.gz" in same
    assert {open(os.path.join(folder, n)).read() for n in same} == {f"content {i}" for i in range(12)}


@case("storing fails: a reason, and no half file left")
def _(brain):
    try:
        STORE.store(os.path.join(brain, "missing"), "a.csv", brain)
        raise AssertionError("must fail")
    except DownloadError as error:
        assert error.code == "missing_file"
    real = browser_downloads._replace, browser_downloads.shutil.copyfile
    source = put(brain, "tmp-download", "four")

    def broken(*_a):
        raise OSError(28, "disk full")

    browser_downloads._replace = broken
    try:
        STORE.store(source, "a.csv", brain)
        raise AssertionError("must fail")
    except DownloadError as error:
        assert error.code == "cannot_store"
    assert STORE.listing(brain)["files"] == [] and os.path.exists(source)
    turns = []  # another disk: the first swap is refused, the copy is swapped in

    def other_disk(a, b):
        turns.append(a)
        return broken() if len(turns) == 1 else real[0](a, b)

    browser_downloads._replace = other_disk
    try:
        assert STORE.store(source, "a.csv", brain)[2] == 4 and not os.path.exists(source)
    finally:
        browser_downloads._replace = real[0]


@case("H3 the temp sweeper is told every browser folder, with a trailing separator")
def _(brain):
    os.makedirs(os.path.join(brain, "attachments"))
    os.makedirs(os.path.join(brain, "05 - Attachments"))
    assert set(STORE.spared(brain)) == {os.path.join(brain, n, "browser") + os.sep for n in ("attachments", "05 - Attachments")}


@case("H4 newest first, stable, forward slashes, totals, files lying straight in browser")
def _(brain):
    for name, age in (("a.csv", 2), ("b.csv", 1)):
        put(brain, f"attachments/browser/2026-12-01/{name}", "12345", age)
    put(brain, "attachments/browser/loose.txt", "1", 3)
    same = time.time() - 9000
    for name in ("z.csv", "y.csv"):
        os.utime(put(brain, f"attachments/browser/2026-12-02/{name}"), (same, same))
    result = STORE.listing(brain)
    assert [f["name"] for f in result["files"]] == ["y.csv", "z.csv", "b.csv", "a.csv", "loose.txt"]
    assert result["total_bytes"] == 13 and result["folder"] == "attachments/browser" and result["scan_complete"]
    assert result["files"][2]["path"] == "attachments/browser/2026-12-01/b.csv" and set(result["files"][0]) == {"path", "name", "size", "mtime", "in_use"}


@case("H5 in use: attached to a project, or mentioned in a note in any spelling")
def _(brain):
    for name in ("Nhúng.png", "Link tới.pdf", "Báo cáo tuần.xlsx", "chi viet ten.csv", "gan.csv", "bao_cao.csv", "bai.md", "quen.csv", "a&b.csv", "ta.csv"):
        keep(brain, name)
    put(brain, "don-hang.md", "![[nhúng.PNG]] [x](attachments/browser/link%20t%E1%BB%9Bi.pdf) xem Báo%20cáo%20tuần.xlsx, (CHI VIET TEN.csv) bao\\_cao.csv [[bai]] a&amp;b.csv data.csv")
    attached = [os.path.join(brain, "attachments\\browser/2026-12-23\\gan.csv"), "/no/such/file"]
    assert {n for n, f in names(brain, attached=attached).items() if not f["in_use"]} == {"ta.csv", "quen.csv"}
    assert keep(brain, "Báo cáo tuần.xlsx")[1] == "Báo cáo tuần (1).xlsx"
    assert not names(brain)["Báo cáo tuần (1).xlsx"]["in_use"]


@case("L3-5 a decomposed accent on disk equals the composed one in a note")
def _(brain):
    put(brain, "attachments/browser/2026-12-01/" + unicodedata.normalize("NFD", "tiếng.csv"))
    put(brain, "x.md", "xem " + unicodedata.normalize("NFC", "Tiếng.csv"))
    assert STORE.listing(brain)["files"][0]["in_use"]


@case("H6 chat logs, hidden and tool folders do not count; the rest of memory and Naota does")
def _(brain):
    silent = ["INBOX/a.md", "Memory/Conversations/hom-qua.md", "naota/loop-log/x.md", "Naota/learn-log/x.md", ".trash/x.md",
              "p/node_modules/x.md", "p/__pycache__/x.md", "attachments/x.md", "notes/x.txt"]
    loud = ["memory/facts/kho.md", "Naota/agents/x.md", "sub/inbox/x.MD"]
    for number, note in enumerate(silent + loud):
        keep(brain, f"file{number}.csv")
        put(brain, note, f"file{number}.csv")
    used = {n for n, f in names(brain).items() if f["in_use"]}
    assert used == {f"file{len(silent) + i}.csv" for i in range(len(loud))}, used


@case("H7 L3-4 a note that cannot be read: every file is in use and the answer says so")
def _(brain):
    keep(brain, "a.csv")
    note = put(brain, "x.md")
    real = browser_downloads._read_note
    browser_downloads._read_note = lambda path: None if path == note else real(path)
    try:
        result = STORE.listing(brain)
        assert result["files"][0]["in_use"] and not result["scan_complete"]
        assert STORE.cleanup(brain, 0, dry_run=False)["deleted"] == 0
    finally:
        browser_downloads._read_note = real


@case("H7 contract: 5,000 notes are read whole even when time is up; past that it gives up")
def _(brain):
    keep(brain, "last.csv")
    for i in range(5000):
        put(brain, f"n/{i // 500}/{i}.md", "last.csv" if i == 4999 else "")
    saved = browser_downloads.SCAN_SECONDS
    browser_downloads.SCAN_SECONDS = -1
    try:
        assert STORE.listing(brain)["scan_complete"] and names(brain)["last.csv"]["in_use"]
        for i in range(70):
            put(brain, f"m/{i}.md")
        assert not STORE.listing(brain)["scan_complete"]
    finally:
        browser_downloads.SCAN_SECONDS = saved


@case("H8 H9 delete is for good; the empty day folder goes, browser stays")
def _(brain):
    one, two = keep(brain, "a.csv")[0], keep(brain, "b.csv")[0]
    assert STORE.delete(brain, [one]) == {"deleted": [one], "freed_bytes": 4, "refused": []}
    assert os.path.isdir(os.path.join(brain, "attachments/browser/2026-12-23"))
    put(brain, "attachments/browser/2026-12-23/.DS_Store")
    STORE.delete(brain, [two.replace("/", "\\")])
    assert os.listdir(os.path.join(brain, "attachments/browser")) == []


@case("H10 H11 clean-up by age, all, and never a file in use")
def _(brain):
    for age in (1, 8, 31, 91):
        put(brain, f"attachments/browser/2026-01-01/{age}.csv", "12", age)
    put(brain, "x.md", "91.csv")
    counts = {days: (len(p["files"]), p["kept_in_use"], p["freed_bytes"]) for days in (7, 30, 90, 0) for p in [STORE.cleanup(brain, days)]}
    assert counts == {7: (2, 1, 4), 30: (1, 1, 2), 90: (0, 1, 0), 0: (3, 1, 6)}
    assert len(names(brain)) == 4 and "deleted" not in STORE.cleanup(brain, 0)
    done = STORE.cleanup(brain, 0, dry_run=False)
    assert (done["deleted"], done["freed_bytes"], set(names(brain))) == (3, 6, {"91.csv"})


@case("H12 only what the preview showed goes; the browser's list can only narrow")
def _(brain):
    shown, other = keep(brain, "a.csv")[0], keep(brain, "b.csv")[0]
    outside = put(brain, "secret.txt")
    keep(brain, "new.csv")
    put(brain, "x.md", "b.csv")
    done = STORE.cleanup(brain, 0, dry_run=False, only=[shown, other, "secret.txt", "../x", 7])
    assert done["deleted"] == 1 and set(names(brain)) == {"b.csv", "new.csv"} and os.path.exists(outside)
    assert STORE.cleanup(brain, 0, dry_run=False, only=[])["deleted"] == 0


@case("H14 the daily chore: zero is off, thirty follows the in-use rule, nothing to do reads no note")
def _(brain):
    put(brain, "attachments/browser/2026-01-01/old.csv", "123", 31)
    put(brain, "attachments/browser/2026-01-01/used.csv", "123", 31)
    attached = [os.path.join(brain, "attachments/browser/2026-01-01/used.csv")]
    assert STORE.clean_old(brain, 0, attached) == (0, 0)
    assert STORE.clean_old(brain, 30, attached) == (1, 3)
    real, browser_downloads._notes = browser_downloads._notes, None
    try:
        assert STORE.clean_old(brain, 60, []) == (0, 0)
    finally:
        browser_downloads._notes = real


@case("L3-3 2,600 files: listed whole, 700 old ones previewed and deleted whole")
def _(brain):
    for i in range(2600):
        put(brain, f"attachments/browser/2026-01-01/f{i}.csv", "1", 100 if i < 700 else 0)
    result = STORE.listing(brain)
    assert len(result["files"]) == 2600 == result["total_bytes"]
    preview = STORE.cleanup(brain, 90)
    assert len(preview["files"]) == 700
    assert STORE.cleanup(brain, 90, dry_run=False, only=[f["path"] for f in preview["files"]])["deleted"] == 700


@case("L3-6 a file already gone is neither deleted nor refused; a locked one is refused alone")
def _(brain):
    one, two = keep(brain, "a.csv")[0], keep(brain, "b.csv")[0]
    real = os.unlink

    def locked(path, *a, **k):
        if path.endswith("a.csv"):
            raise PermissionError(13, "in use")
        return real(path, *a, **k)

    os.unlink = locked
    try:
        done = STORE.delete(brain, [one, two, "attachments/browser/2026-12-23/gone.csv", "attachments/browser/2020-01-01/x"])
    finally:
        os.unlink = real
    assert done == {"deleted": [two], "freed_bytes": 4, "refused": [one]}


@case("safety: nothing outside browser, no absolute path, no drive, no dots")
def _(brain):
    os.makedirs(os.path.join(brain, "attachments/browser"))
    inside = put(brain, "attachments/khac/anh.png")
    bad = ["attachments/khac/anh.png", "../x", "attachments/browser/../khac/anh.png", inside, "C:\\Windows\\x", "attachments/browser",
           "attachments\\browser\\..\\khac\\anh.png", "", "notes/browser/x", "attachments/browser/a\0b"]
    assert STORE.delete(brain, bad)["refused"] == bad and os.path.exists(inside)


@case("safety L3-9: links and junctions are neither listed, followed nor deleted through")
def _(folder):
    brain, docs = os.path.join(folder, "brain"), os.path.join(folder, "docs")
    precious = put(docs, "luong.csv")
    keep(put(brain, "x.md") and brain, "a.csv")
    link_folder(os.path.join(brain, "attachments/browser/tai-lieu"), docs)
    link_folder(os.path.join(brain, "2 - attachments/browser"), docs)
    link_folder(os.path.join(brain, "3 - attachments"), docs)
    assert set(names(brain)) == {"a.csv"}
    paths = ["attachments/browser/tai-lieu/luong.csv", "2 - attachments/browser/luong.csv", "3 - attachments/browser/luong.csv"]
    assert STORE.delete(brain, paths)["refused"][:2] == paths[:2] and os.path.exists(precious)
    STORE.cleanup(brain, 0, dry_run=False)
    assert os.path.exists(precious)
    lonely = os.path.join(folder, "lonely")
    link_folder(os.path.join(lonely, "attachments"), docs)
    assert keep(lonely, "a.csv")[0] == "1 - attachments/browser/2026-12-23/a.csv" and len(names(lonely)) == 1


@case("no attachments folder yet: an empty list, no error, nothing created")
def _(brain):
    assert STORE.listing(brain) == {"files": [], "total_bytes": 0, "scan_complete": True, "folder": "attachments/browser"}
    assert STORE.delete(brain, ["attachments/browser/a"])["refused"] == [] and os.listdir(brain) == []


def client(brain, settings, session=True):
    try:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
    except Exception as error:
        raise Skip(f"no test client: {error}")
    app = FastAPI()
    app.include_router(make_router(
        downloads=STORE, is_session=lambda request: session, brain_dir=lambda b: {"brain": brain}[b], attached=lambda b: [],
        read_settings=lambda: settings, edit_settings=lambda change: change(settings), pick=lambda vi, en: en))
    return TestClient(app)


@case("contract: the four addresses, defaults and shapes")
def _(brain):
    settings = {"browser": {"other": 5, "auto_clean_days": "30"}, "x": 1}
    web = client(brain, settings)
    path = keep(brain, "a.csv")[0]
    shown = web.get("/browser/downloads").json()
    assert set(shown) == {"ok", "files", "total_bytes", "scan_complete", "auto_clean_days", "folder"} and shown["auto_clean_days"] == 0
    assert web.post("/browser/downloads/auto-clean", json={"days": 30}).json() == {"ok": True, "auto_clean_days": 30}
    assert settings == {"browser": {"other": 5, "auto_clean_days": 30}, "x": 1}
    preview = web.post("/browser/downloads/cleanup", json={"brain": "brain", "older_than_days": 0}).json()
    assert preview["files"] == [{"path": path, "name": "a.csv", "size": 4}] and "deleted" not in preview
    assert web.post("/browser/downloads/cleanup", json={}).json()["files"] == []  # missing days means thirty
    assert web.post("/browser/downloads/cleanup", json={"older_than_days": 0, "dry_run": "no"}).json().get("deleted") is None
    done = web.post("/browser/downloads/cleanup", json={"older_than_days": 0, "dry_run": False, "only": [path]}).json()
    assert done["deleted"] == 1 and done["freed_bytes"] == 4
    many = [f"attachments/browser/x{i}" for i in range(500)] + ["../y"]
    assert web.post("/browser/downloads/delete", json={"paths": many}).json() == {"ok": True, "deleted": [], "freed_bytes": 0, "refused": ["../y"]}


@case("contract: wrong requests are 400 with error and code; no session is 401")
def _(brain):
    web = client(brain, {})
    wrong = [("delete", {"paths": []}), ("delete", {}), ("delete", []), ("cleanup", {"older_than_days": -1}), ("cleanup", {"older_than_days": "7"}),
             ("cleanup", {"older_than_days": True}), ("cleanup", {"only": "x"}), ("auto-clean", {"days": 7}), ("auto-clean", {"days": False}),
             ("auto-clean", {}), ("cleanup", {"brain": "nope"})]
    for action, body in wrong:
        reply = web.post(f"/browser/downloads/{action}", json=body)
        assert reply.status_code == 400 and not reply.json()["ok"] and reply.json()["error"] and reply.json()["code"], (action, body)
        assert action != "auto-clean" or reply.json()["error"] == "Only 0 (off) or 30 days."
        assert "older_than_days" not in body or reply.json()["error"] == "Invalid number of days."
    stranger = client(brain, {}, session=False)
    refused = stranger.get("/browser/downloads")
    assert refused.status_code == 401 and refused.json()["error"] == "dashboard sign-in required"
    for action in ("delete", "cleanup", "auto-clean"):
        assert stranger.post(f"/browser/downloads/{action}", content="junk").status_code == 401


run_all()
