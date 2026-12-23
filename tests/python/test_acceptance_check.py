"""The pure checker and the check of a whole contract."""
import importlib.util
import os
import subprocess
import sys
import tracemalloc
import unicodedata

from team_world import ROOT, Room, refused, run

import acceptance_check as check
import acceptance_run as runs

GOOD = {"kind": "file_exists", "path": "a.md"}


def one(root, criterion, **more):
    got = check.check_one(root, check.clean_criteria([criterion])[0], **more)
    return got["verdict"], got["evidence"]


def test_cleaning():  # N7
    clean = check.clean_criteria
    assert clean([{"kind": "owner_confirm", "label": " Xem "}]) == [
        {"kind": "owner_confirm", "label": "Xem", "target": "message"}]
    assert clean([{"kind": "file_contains", "path": "a", "min_chars": "600",
                   "must_contain": "giảm giá"}])[0]["must_contain"] == ["giảm giá"]
    assert clean([{"kind": "json_keys", "path": "a", "keys": ["x", " ", "y"]}])[0]["keys"] == [
        "x", "y"]
    for bad in (None, [], "x", [1], [{"kind": "lạ"}], [{}], [{"kind": "file_exists"}],
                [{"kind": "command_ok", "command": " "}], [{"kind": "json_keys", "path": "a"}],
                [{"kind": "file_contains", "path": "a"}], [{**GOOD, "label": 5}],
                [{"kind": "file_contains", "path": "a", "min_chars": "nhiều"}],
                [{"kind": "file_contains", "path": "a", "min_chars": True}],
                [{"kind": "owner_confirm", "target": "sao"}]):
        error = refused(clean, bad)
        assert isinstance(error, ValueError) and str(error), bad
    assert "Item 2" in refused(clean, [GOOD, {"kind": "x"}]).text(lambda vi, en: en)


def test_sizes_that_must_fit():  # L3-N1
    full = [{**GOOD, "label": "l" * 200, "path": "p" * 400}] * 11 + [
        {"kind": "file_contains", "path": "a", "must_contain": ["c" * 200] * 10 + ["", " "]}]
    clean = check.clean_criteria(full)
    assert len(clean) == 12 and len(clean[11]["must_contain"]) == 10
    check.clean_criteria([{"kind": "json_keys", "path": "a", "keys": ["k" * 100] * 20},
                          {"kind": "command_ok", "command": "c" * 400}])
    for bad, top in (([GOOD] * 13, "12"), ([{**GOOD, "label": "l" * 201}], "200"),
                     ([{**GOOD, "path": "p" * 401}], "400"),
                     ([{"kind": "command_ok", "command": "c" * 401}], "400"),
                     ([{"kind": "file_contains", "path": "a", "must_contain": ["a"] * 11}], "10"),
                     ([{"kind": "json_keys", "path": "a", "keys": ["k"] * 21}], "20"),
                     ([{"kind": "json_keys", "path": "a", "keys": ["k" * 101]}], "100")):
        assert top in str(refused(check.clean_criteria, bad))
    assert len(check.clean_refs([{"path": "a"}] * 12, "what.sources")) == 12
    refused(check.clean_refs, [{"path": "a"}] * 13, "what.sources")
    refused(check.clean_refs, [{"target": "message"}], "what.sources")
    assert check.clean_refs([{"target": "message"}], "what.outputs", True) == [
        {"target": "message"}]


def test_rounds():  # N8
    got = [check.clean_rounds(value) for value in (None, 0, 5, 9, -3, "4", 2.9)]
    assert got == [2, 0, 5, 5, 0, 4, 2]
    for bad in ("hai", True, float("nan"), float("inf"), [1]):
        refused(check.clean_rounds, bad)


def test_paths_stay_inside():  # N9, example 4
    for bad in ("../a", "..\\a", "a/../../b", "a\\..\\b", "a/..", "/etc/x", "\\x", "\\\\may\\o",
                "//may/o", "C:x", "C:/x", "c:\\x", "\\\\?\\C:\\x", "\\\\.\\COM1", "a\0b", "", " ",
                ".", "./", "a/.. /b", "bao-cao/../../ngoai.txt"):
        refused(check.safe_path, bad)
        with Room() as room:
            verdict = check.check_one(room.world.brain, {"kind": "file_exists", "path": bad})
            assert verdict["verdict"] in ("fail", "unknown") and "sha256" not in verdict[
                "evidence"], bad
    assert check.safe_path("bai\\tet.md") == "bai\\tet.md" and check.safe_path("a..b/.c")
    with Room() as room:
        room.world.path("bai/tet.md").write_text("x")
        assert one(room.world.brain, {"kind": "file_exists", "path": "bai\\tet.md"})[0] == "pass"


def test_link_out_of_the_brain():  # N9, N10
    with Room() as room:
        outside = room.folder / "ngoai"
        outside.mkdir()
        (outside / "mat.txt").write_text("bí mật")
        link = room.world.path("lien-ket")
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                           check=True, capture_output=True)
        else:
            os.symlink(outside, link)
        verdict, evidence = one(room.world.brain, {"kind": "file_contains",
                                                   "path": "lien-ket/mat.txt", "min_chars": 1})
        assert verdict == "fail" and "sha256" not in evidence and "chars" not in evidence
        os.rmdir(link) if os.name == "nt" else os.unlink(link)


def test_file_verdicts():  # N10, N11, L3-N2, example 1
    with Room() as room:
        brain, path = room.world.brain, room.world.path("bai/tet.md")
        need = {"kind": "file_contains", "path": "bai/tet.md", "min_chars": 6,
                "must_contain": ["GIẢM giá", "quà"]}
        assert one(brain, need)[0] == "fail"
        path.write_bytes(b"\xef\xbb\xbf" + unicodedata.normalize(
            "NFD", "  Giảm Giá, quà \n").encode())
        verdict, evidence = one(brain, need)
        assert verdict == "pass" and evidence["chars"] == 13 and len(evidence["sha256"]) == 64
        verdict, evidence = one(brain, {**need, "min_chars": 14, "must_contain": "voucher"})
        assert verdict == "fail" and "voucher" in evidence["detail"]
        assert "13" in evidence["detail"] and "14" in evidence["detail"]
        born = path.stat().st_mtime
        assert one(brain, GOOD | {"path": "bai/tet.md"}, born=born + 1.9)[0] == "pass"  # L3-N4
        verdict, evidence = one(brain, need, born=born + 2.1)  # example 2
        assert verdict == "unknown" and evidence["older_than_job"]
        path.write_bytes(b"\xff\xfe\x00")
        assert one(brain, need)[0] == "unknown"
        assert one(brain, {"kind": "file_exists", "path": "bai"})[0] == "fail"
        assert one(brain, {"kind": "owner_confirm", "path": "khong.md"})[0] == "fail"
        assert one(brain, {"kind": "owner_confirm", "path": "bai/tet.md"})[0] == "unknown"
        assert one(str(room.folder / "mat-o-mang"), GOOD)[0] == "unknown"  # L3-N5


def test_json_verdicts():  # N10
    with Room() as room:
        path = room.world.path("a.json")
        need = {"kind": "json_keys", "path": "a.json", "keys": ["giá", "b"]}
        for text, verdict in (('{"giá": 1, "b": {}}', "pass"), ('{"giá": 1}', "fail"),
                              ("[1]", "fail"), ("{", "fail"), ("[" * 100000, "fail")):
            path.write_text(text, encoding="utf-8")
            got, evidence = one(room.world.brain, need)
            assert got == verdict, text[:20]
            assert got == "pass" or evidence["detail"]
        path.write_text('{"giá": {"b": 1}}', encoding="utf-8")
        assert "b" in one(room.world.brain, need)[1]["detail"]


def test_locked_and_large_files():  # N10, L3-N12
    with Room() as room:
        path = room.world.path("a.md")
        path.write_text("đ" * 1_000_000, encoding="utf-8")
        need = {"kind": "file_contains", "path": "a.md", "min_chars": 1_000_000}
        assert path.stat().st_size == 2_000_000 and one(room.world.brain, need)[0] == "pass"
        path.write_bytes(b"a" * 2_000_001)
        verdict, evidence = one(room.world.brain, need)
        assert verdict == "unknown" and evidence["too_big"] and evidence["sha256"]
        real, check.HASH_BYTES = check.HASH_BYTES, 1000
        assert real >= 200 * 1024 * 1024
        verdict, evidence = one(room.world.brain, GOOD)
        assert verdict == "unknown" and evidence["too_big"] and "sha256" not in evidence
        check.HASH_BYTES = real

        def locked(*_a, **_k):
            raise PermissionError
        check.open = locked
        assert one(room.world.brain, GOOD)[0] == "unknown"
        del check.open


def test_200_mb_keeps_memory_low():  # L3-N12
    with Room() as room:
        path = room.world.path("a.md")
        with open(path, "wb") as file:
            for _ in range(200):
                file.write(b"x" * (1 << 20))
        tracemalloc.start()
        assert one(room.world.brain, GOOD)[0] == "pass"
        assert tracemalloc.get_traced_memory()[1] < 32 << 20
        tracemalloc.stop()


def test_alone():  # L3-N8
    spec = importlib.util.spec_from_file_location("lab_check", ROOT / "server/acceptance_check.py")
    lab = importlib.util.module_from_spec(spec)
    before = set(sys.modules)
    spec.loader.exec_module(lab)
    assert not {name for name in set(sys.modules) - before if "team" in name}
    text = (ROOT / "server/acceptance_check.py").read_text(encoding="utf-8")
    assert "dataclass" not in text and "team_" not in text
    with Room() as room:
        folder = room.folder / "thu"
        folder.mkdir()
        (folder / "a.md").write_text("xin chào", encoding="utf-8")
        refused(lab.clean_criteria, [{"kind": "x"}])
        need = lab.clean_criteria([{"kind": "file_contains", "path": "a.md", "min_chars": 3}])[0]
        first = lab.check_one(folder, need)
        assert first == lab.check_one(folder, need) and first["evidence"]["chars"] == 8
        need["min_chars"] = 30
        assert "ký tự" in lab.check_one(folder, need)["evidence"]["detail"]
        assert os.listdir(folder) == ["a.md"]


def test_finding_the_script():  # N12, L3-N3
    with Room() as room:
        brain = room.world.brain
        room.world.path("tools/kiem.py").write_text("1")
        room.world.path("co cach/k.py").write_text("2")
        room.world.path("data.csv").write_text("3")
        find = runs.find_script
        for command, script in {
                "python tools/kiem.py": "tools/kiem.py", "python tools\\kiem.py x": "tools/kiem.py",
                "python \"tools\\kiem.py\"": "tools/kiem.py", "python 'co cach/k.py'":
                "co cach/k.py", "type data.csv && python ./tools/kiem.py;": "./tools/kiem.py",
                "python -m tools.kiem": "tools/kiem.py", "exit 0": None,
                "python ../x.py": None}.items():
            assert find(brain, command) == script, command
        assert find(brain, f'python "{os.path.join(brain, "tools", "kiem.py")}"') == "tools/kiem.py"


def verify(room, criteria, runner=None, isolate=False, outputs=(), sources=(), message="xong",
           born=0, pinned=True):
    contract = {"criteria": check.clean_criteria(criteria), "expected_outputs": list(outputs),
                "source_refs": list(sources)}
    if pinned:
        runs.pin(room.world.brain, contract)
    if callable(message):
        message()
        message = "xong"
    return runs.verify(room.world.brain, contract, 7, message and {"content": message}, born,
                       isolate, runner, None)


def test_commands():  # N10, N12, N13, N16
    with Room() as room:
        script = room.world.path("k.py")
        script.write_text("1")
        need = [{"kind": "command_ok", "command": "python k.py"}]
        asked = []

        def runner(answer):
            return lambda *a: asked.append(a) or answer

        def verdict(answer, **more):
            row = verify(room, need, answer and runner(answer), **more)["rows"][0]
            return row["verdict"], row["evidence"]
        got, evidence = verdict({"exit": 0, "output": "đầu" + "x" * 900})
        assert got == "pass" and evidence["script"] == "k.py" and evidence["exit"] == 0
        assert len(evidence["script_sha256"]) == 64 and 300 <= len(evidence["output"]) <= 900
        assert asked == [(room.world.brain, "python k.py", 120)]
        assert verdict({"exit": 3})[0] == "fail"
        got, evidence = verdict({"exit": 0, "timed_out": True})
        assert got == "fail" and evidence["exit"] == 124
        assert verdict({"exit": None, "error": "không có python"})[0] == "unknown"
        assert verdict(None)[0] == "unknown"
        assert runs.run_command(lambda *a: 1 / 0, ".", "x")["ran"] is False
        asked.clear()
        assert verdict({"exit": 0}, message=lambda: script.write_text("2"))[0] == "unknown"
        got, evidence = verdict({"exit": 0}, isolate=True)
        assert got == "unknown" and evidence["reason"] == "checker_isolation_unavailable"
        assert asked == []

        def rewrites(*_):
            script.write_text("3")
            return {"exit": 0}
        assert verify(room, need, rewrites)["rows"][0]["verdict"] == "unknown"
        row = verify(room, [{"kind": "command_ok", "command": "exit 0"}], runner({"exit": 0}))
        assert row["rows"][0]["verdict"] == "pass"
        assert row["rows"][0]["evidence"]["script_sha256"] == "unavailable"


def test_outputs_sources_message():  # N10, N14
    with Room() as room:
        room.world.path("a.md").write_text("a")
        source = room.world.path("nguon.txt")
        source.write_text("1")
        outputs = [{"path": "a.md"}, {"path": "them.md", "required": False},
                   {"target": "message"}]
        got = verify(room, [GOOD], outputs=outputs, sources=[{"path": "nguon.txt"}])
        assert [(r["idx"], r["kind"], r["verdict"]) for r in got["rows"]] == [
            (0, "file_exists", "pass"), (1, "file_exists", "pass"),
            (2, "expected_message", "pass"), (3, "source_snapshot", "pass")]
        assert [entry["target"] for entry in got["manifest"]] == ["file", "file", "message"]
        got = verify(room, [GOOD], sources=[{"path": "nguon.txt"}],
                     message=lambda: source.write_text("2"))
        assert got["rows"][-1]["verdict"] == "unknown"
        assert verify(room, [GOOD], sources=[{"path": "mat.txt"}])["rows"][-1][
            "verdict"] == "unknown"
        assert verify(room, [GOOD], outputs=[{"path": "a.md", "sha256": "0"}])["rows"][1][
            "verdict"] == "fail"
        assert verify(room, [{"kind": "owner_confirm"}], message=None)["rows"][0][
            "verdict"] == "unknown"
        assert verify(room, [GOOD], message=None)["rows"][1]["verdict"] == "unknown"


def test_product_changes_during_the_check():  # N15
    with Room() as room:
        path = room.world.path("a.md")
        path.write_text("a")

        def rewrites(*_):
            path.write_text("khác")
            return {"exit": 0}
        got = verify(room, [GOOD, {"kind": "command_ok", "command": "exit 0"}], rewrites)
        assert [row["verdict"] for row in got["rows"]] == ["unknown", "pass"]


def shell(root, command, seconds):
    done = subprocess.run(command.replace("python", f'"{sys.executable}"', 1), cwd=root,
                          shell=True, capture_output=True, text=True, timeout=seconds)
    return {"exit": done.returncode, "output": done.stdout, "error": done.stderr}


def test_command_about_a_product_to_come():  # LN4
    def checked(command, later, before=(), runner=shell):
        with Room() as room:
            for name in before:
                room.world.path(name).write_text("{}")
            asked = []

            def work():
                for name, text in later.items():
                    room.world.path(name).write_text(text)
            row, = verify(room, [{"kind": "command_ok", "command": command}],
                          lambda *a: asked.append(a) or runner(*a), message=work)["rows"]
            return row["verdict"], len(asked), row["evidence"]
    tidy = "python -m json.tool data.json"
    got, ran, evidence = checked(tidy, {"data.json": '{"a": 1}'})
    assert (got, ran, evidence["script_sha256"]) == ("pass", 1, "unavailable")
    assert "script" not in evidence
    assert checked(tidy, {"data.json": "{hỏng"})[:2] == ("fail", 1)
    assert checked(tidy, {})[:2] == ("fail", 1)

    def fine(*_):
        return {"exit": 0}
    # there when the criteria were set, changed since
    assert checked(tidy, {"data.json": "[]"}, ["data.json"], fine)[:2] == ("unknown", 0)
    assert checked("python kiem.py", {"kiem.py": "1"}, ["kiem.py"], fine)[:2] == ("unknown", 0)
    # the program itself came later
    for command in ("python kiem.py", "python -X utf8 kiem.py x.json", "cd . && python kiem.py",
                    "python -m kiem", "./kiem.py", "uv run kiem.py", "cmd /c kiem.py",
                    "timeout 20 python3.11 kiem.py x.json"):
        late = {"kiem.py": "1", "x.json": "{}"}
        assert checked(command, late, (), fine)[:2] == ("unknown", 0), command
        assert checked(command, late, ["x.json"], fine)[:2] == ("unknown", 0), command
    # a script that was there keeps its pin while the product appears, whatever its ending
    for command in ("python kiem.py out.py", "python kiem out.py", "node --check out.py kiem.py"):
        assert checked(command, {"out.py": "1"}, ["kiem.py", "kiem"], fine)[:2] == ("pass", 1)
    # the command itself makes the product
    with Room() as room:
        def makes(*_):
            room.world.path("out.json").write_text("{}")
            return {"exit": 0}
        need = [{"kind": "command_ok", "command": "npx build out.json"}]
        assert verify(room, need, makes)["rows"][0]["verdict"] == "pass"


if __name__ == "__main__":
    run(globals())
