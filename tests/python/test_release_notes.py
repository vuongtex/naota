import ast
import threading
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

from account_room import ROOT, Clock, folder, run

import release_notes
from release_notes import ReleaseNotes, parse, plain
from release_notes_routes import make_router

LOCAL = """# Nhật ký
- lạc loài
## [1.9.0] - 2027-03-11
- ngoài nhóm
### Thêm mới
- Một **đậm** ở `a_b.py`
  nối dòng
* Hai
### Trống
## 1.2.0
## [Unreleased]
### Added
- không thuộc bản nào
"""


def compare(a, b):
    a, b = ([int(n) for n in v.split(".")] for v in (a, b))
    return (a > b) - (a < b)


class World:
    def __init__(self, current="1.9.0", languages=("src", "src", "en")):
        self.dir, self.clock, self.asked, self.languages = folder(), Clock(), [], languages
        self.web = {"CHANGELOG.md": (200, "## [1.10.0] - 2027-04-01\n### Sửa lỗi\n- Mới\n## [1.9.0]\n### Khác\n- từ mạng\n")}
        (self.dir / "CHANGELOG.md").write_text(LOCAL, encoding="utf-8")
        self.notes = ReleaseNotes(self.dir, lambda: current, compare, self.fetch,
                                  lambda: self.languages, self.clock)

    def fetch(self, name):
        self.asked.append(name)
        answer = self.web.get(name, (404, "Not found"))
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_parse_hand_written_file():
    one, two = parse(LOCAL)
    assert one == {"version": "1.9.0", "date": "2027-03-11", "sections": [
        {"title": "Thêm mới", "items": ["Một **đậm** ở `a_b.py` nối dòng", "Hai"]}]}
    assert two == {"version": "1.2.0", "date": "", "sections": []}
    assert parse("\ufeff## [2.0.1]\r\n### Fixed\r\n- a\r\n")[0]["sections"][0]["items"] == ["a"] and parse("") == []


def test_plain_text_of_an_item():
    assert plain("Sửa **lỗi in** ở `ban_in.py`, xem [bài này](https://a.b/c_d)") == "Sửa lỗi in ở ban_in.py, xem bài này"
    assert plain("**a `b*c*` d** *nghiêng* 2 * 3 __đậm__ x_y_z") == "a b*c* d nghiêng 2 * 3 đậm x_y_z"


def test_H24_union_newest_first_local_wins():
    page = World().notes.page()
    assert [r["version"] for r in page["releases"]] == ["1.10.0", "1.9.0", "1.2.0"]
    assert page["releases"][1]["sections"][0]["title"] == "Thêm mới"
    assert [(r["installed"], r["is_current"]) for r in page["releases"]] == [(False, False), (True, True), (True, False)]
    assert {k: page[k] for k in ("current", "latest", "update_available", "total", "error", "offset")} == {
        "current": "1.9.0", "latest": "1.10.0", "update_available": True, "total": 3, "error": "", "offset": 0}


def test_L3_3_trouble_keeps_the_last_good_list():
    world = World()
    world.notes.page()
    for trouble in (OSError("secret url"), (500, "x"), (404, "")):
        world.web["CHANGELOG.md"] = trouble
        page = world.notes.page(refresh=True)
        assert page["total"] == 3 and page["error"] and "secret" not in page["error"]
    (world.dir / "CHANGELOG.md").unlink()
    assert world.notes.page()["releases"][1]["sections"][0]["title"] == "Thêm mới"
    fresh = World()
    fresh.web["CHANGELOG.md"] = OSError()
    page = fresh.notes.page()
    assert page["total"] == 2 and page["error"] and not page["update_available"] and fresh.notes.github_age() is None


def test_H25_when_github_is_asked():
    world = World()
    for _ in range(5):
        world.notes.page()
    assert len(world.asked) == 1
    world.clock.now += 599
    assert world.notes.github_age() == 599 and world.notes.github_releases()[1] == "" and len(world.asked) == 1
    world.clock.now += 1
    world.notes.page()
    assert len(world.asked) == 2
    world.notes.page(refresh=True)
    assert len(world.asked) == 3
    world.web["CHANGELOG.md"] = (503, "")
    world.notes.github_releases(force=True)
    world.notes.page()
    assert len(world.asked) == 4  # not at every look, even while GitHub is down
    world.web["CHANGELOG.md"] = (200, "## 2.0.0\n### Added\n- x\n")
    world.clock.now += 30
    assert world.notes.page()["latest"] == "2.0.0" and world.notes.github_age() == 0
    (world.dir / "CHANGELOG.md").write_text(LOCAL + "## 3.0.0\n### Added\n- y\n", encoding="utf-8")
    assert world.notes.page()["latest"] == "3.0.0"


def test_H25_many_readers_one_question():
    world = World()
    real = world.fetch
    world.notes._fetch = lambda name: time.sleep(0.05) or real(name)
    seen = []
    threads = [threading.Thread(target=lambda: seen.append(world.notes.page()["latest"])) for _ in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert seen == ["1.10.0"] * 20 and len(world.asked) == 1


def test_H25_long_file_is_quick():
    world = World()
    text = "".join(f"## [0.{n}.0] - 2027-01-01\n### Thêm mới\n" + f"- {'chữ ' * 60}\n" * 6 for n in range(220))
    (world.dir / "CHANGELOG.md").write_text(text, encoding="utf-8")
    assert len(text) > 320_000 and world.notes.page()["total"] == 222
    start = time.perf_counter()
    for _ in range(20):
        world.notes.page()
    assert time.perf_counter() - start < 0.4  # all 20
    start = time.perf_counter()
    parse(text)
    assert time.perf_counter() - start < 0.5


def test_paging():
    world = World()
    (world.dir / "CHANGELOG.md").write_text("".join(f"## 0.{n}.0\n" for n in range(250)), encoding="utf-8")
    client = TestClient(app_with(world))
    first = client.get("/changelog").json()
    second = client.get("/changelog?offset=20").json()
    assert len(first["releases"]) == 20 and second["offset"] == 20 and second["latest"] == "1.10.0"
    assert second["total"] == 252 and second["update_available"] and second["releases"][0]["version"] == "0.231.0"
    assert len(client.get("/changelog?limit=999").json()["releases"]) == 200
    assert len(client.get("/changelog?limit=0").json()["releases"]) == 252
    assert client.get("/changelog?offset=9999").json()["releases"] == []
    assert len(client.get("/changelog?limit=x&offset=-5").json()["releases"]) == 20
    asked = len(world.asked)
    assert client.get("/changelog?refresh=1").headers["cache-control"] == "no-store" and len(world.asked) == asked + 1


def app_with(world):
    app = FastAPI()
    app.include_router(make_router(world.notes))
    return app


def test_H26_L3_4_translation_release_by_release():
    world = World(languages=("xx", "src", "en"))
    (world.dir / "CHANGELOG.xx.md").write_text("## 1.9.0\n### Added\n- old words\n## 9.9.9\n### Added\n- none\n", encoding="utf-8")
    world.web["CHANGELOG.xx.md"] = (200, "## 1.9.0 - 2027-01-01\n### Added\n- One\n")
    page = world.notes.page()
    assert [r.get("lang") for r in page["releases"]] == [None, "xx", None] and page["total"] == 3
    assert page["releases"][1]["sections"] == [{"title": "Added", "items": ["One"]}]
    assert page["releases"][0]["sections"][0]["title"] == "Sửa lỗi" and page["releases"][1]["is_current"]
    world.languages = ("src", "src", "en")
    page = world.notes.page()
    assert page["releases"][1]["sections"][0]["title"] == "Thêm mới" and "lang" not in page["releases"][1]


def test_H26_fallback_language():
    world = World(languages=("yy", "src", "en"))
    world.web["CHANGELOG.en.md"] = (200, "## 1.10.0\n### Fixed\n- New\n")
    page = world.notes.page()
    assert page["releases"][0]["lang"] == "en" and page["error"] == ""  # a missing file is no trouble
    world.languages = ("../../x", "src", "en")
    world.notes.page()
    assert set(world.asked) == {"CHANGELOG.md", "CHANGELOG.yy.md", "CHANGELOG.en.md"}
    down = World(languages=("yy", "src", "en"))
    down.web["CHANGELOG.md"] = OSError()
    down.notes.page()
    assert down.asked == ["CHANGELOG.md"]  # one wait, not three
    world.web["CHANGELOG.en.md"] = (500, "")
    page = world.notes.page(refresh=True)
    assert page["releases"][0]["lang"] == "en" and page["error"] == "HTTP 500"


def test_C3_server_part_cannot_update():
    for name in ("release_notes.py", "routes/release_notes_routes.py"):
        tree = ast.parse((ROOT / "server" / name).read_text(encoding="utf-8"))
        words = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert "/update" not in words and not imported & {"subprocess", "os", "httpx", "urllib", "sched"}
    paths = {(tuple(sorted(r.methods)), r.path) for r in make_router(World().notes).routes}
    assert paths == {(("GET",), "/changelog")}
    assert release_notes.PER_PAGE == 20 and release_notes.MOST == 200


run(globals())
