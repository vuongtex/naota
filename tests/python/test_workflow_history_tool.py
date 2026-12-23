"""The bundled tool naota_workflow (unit g12 cong-cu-xem-quy-trinh). Codes in names point at its spec."""
from _paths import ROOT
import asyncio
import importlib.util
import inspect
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

PLUGIN_DIR = ROOT / 'system' / 'plugins' / 'naota-workflow'
sys.path.append(str(PLUGIN_DIR))
import run_history as plugin  # noqa: E402

HANOI, HOUR = timezone(timedelta(hours=7)), 3600
NOW = datetime(2026, 5, 20, 1, 30, tzinfo=HANOI).timestamp()  # still May 19 in UTC


def run(id, brain="A", ago=1, **more):
    record = dict(id=id, brain=brain, slug="viet-bai", name="Viết bài", source="lich", input="Viết bài về trà",
                  status="done", nhan="Đã xong", started_at=NOW - ago * HOUR, finished_at=NOW - ago * HOUR + 600,
                  output="Bài đã xong", error="", steps=[])
    return {**record, **more}


def step(i, **more):
    return {**dict(i=i, agent=f"tro-ly-{i}", task=f"giao {i}", output=f"ra {i}", verified=None, error=""), **more}


class Store:
    def __init__(self, *records):
        self.records, self.asked = records, []

    def list_runs(self, brain, slug, limit):
        self.asked.append((brain, slug, limit))
        rows = [r for r in self.records if r["brain"] == brain and slug in ("", r["slug"])]
        return [{**{k: v for k, v in r.items() if k not in ("output", "steps", "input")},
                 "output_tom_tat": r["output"]} for r in rows][:limit]

    def get_run(self, run_id):
        return next((r for r in self.records if r["id"] == run_id), None)


def call(store, brain="A", lang="vi", **args):
    plugin.connect(plugin.Ports(store.list_runs, store.get_run, lambda: HANOI, lambda: lang, now=lambda: NOW))
    text = asyncio.run(plugin.naota_workflow(args, SimpleNamespace(vault_root=brain)))
    assert len(text) < 8000, len(text)
    return text


def ids(text):
    return re.findall(r"mã: (\S+)", text)


def plain(value):
    if isinstance(value, dict):
        return all(isinstance(k, str) and plain(v) for k, v in value.items())
    return all(map(plain, value)) if isinstance(value, (list, tuple)) else (
        value is None or isinstance(value, (str, int)) or isinstance(value, float) and abs(value) < float("inf"))


def functions(owner, module, prefix=""):
    for name, value in vars(owner).items():
        if inspect.isclass(value) and value.__module__ == module.__name__:
            yield from functions(value, module, f"{prefix}{name}.")
        yield from ((prefix + name, f) for f in (value, getattr(value, "__func__", None)) if inspect.isfunction(f))


def snapshot(text):  # gives the loaded module and the names of functions the app would refuse
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder, "run_history.py"))  # its name in the app
        Path(path).write_text(text, "utf-8")
        spec = importlib.util.spec_from_file_location("any_name", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    codes = [compile(text, path, "exec", dont_inherit=True)]
    for code in codes:  # grows while walking, so nested code is reached too
        codes.extend(c for c in code.co_consts if inspect.iscode(c))
    return module, {n for n, f in functions(module, module) if f.__closure__ or f.__code__ not in codes
                    or f.__code__.co_filename != path or not plain([f.__defaults__, f.__kwdefaults__])}


class Tests(unittest.TestCase):
    def test_h1_newest_first_with_every_field(self):
        text = call(Store(run("old", ago=9), run("new", error="Hết hạn mức"), run("mid", ago=5)), op="runs")
        self.assertEqual(ids(text), ["new", "mid", "old"])
        for part in ("20/05/2026 00:30", "Viết bài", "Đã xong (done)", "lich", "Lỗi: Hết hạn mức", "Bài đã xong"):
            self.assertIn(part, text)

    def test_h1_waiting_run_that_has_not_started_comes_first(self):
        text = call(Store(run("a"), run("cho", started_at=0, nhan="Chờ duyệt")), op="runs")
        self.assertEqual(ids(text)[0], "cho")
        self.assertIn("chưa bắt đầu", text)

    def test_h1_slug_filter(self):
        self.assertEqual(ids(call(Store(run("a"), run("b", slug="bao-cao")), op="runs", slug="bao-cao")), ["b"])

    def test_h1_limit_default_and_ceiling(self):
        store = Store(*(run(f"r{n}", ago=n + 1) for n in range(50)))
        for limit, count in ((None, 10), (3, 3), ("4", 4), (0, 10), (-2, 10), ("abc", 10), (float("inf"), 10), (999, 20)):  # the ceiling of 1.177.0
            text = call(store, op="runs", limit=limit)
            self.assertEqual(len(ids(text)), count, limit)
            self.assertIn("Còn lần cũ hơn", text)
        self.assertNotIn("Còn lần cũ hơn", call(Store(run("a")), op="runs"))

    def test_h7_no_limit_gives_ten_newest_or_all_when_fewer(self):
        store = Store(*(run(f"r{n}", ago=n + 1, output="câu dài " * 400) for n in range(12)))
        for args in ({}, {"limit": None}):
            self.assertEqual(ids(call(store, op="runs", **args)), [f"r{n}" for n in range(10)])
        self.assertEqual(ids(call(store, op="runs", limit=11)), [f"r{n}" for n in range(11)])
        self.assertEqual(len(ids(call(Store(*store.records[:9]), op="runs"))), 9)
        about, options = [], {}
        plugin.register(SimpleNamespace(register_tool=lambda *a, **k: (about.append(a[1]), options.update(k))))
        self.assertIn("default 10,", options["schema"]["properties"]["limit"]["description"])

    def test_h2_show_everything(self):
        steps = [step(0, verified=True), step(1, verified=False, error="Mất mạng"), step(2)]
        text = call(Store(run("a", steps=steps, error="Dừng ở bước 2")), op="show", id="a")
        for part in ("Viết bài về trà", "Bước 1 | tro-ly-0 | soi đạt", "Bước 2 | tro-ly-1 | soi chưa đạt",
                     "Bước 3 | tro-ly-2 | không soi", "giao 1", "ra 2", "Lỗi: Mất mạng", "Dừng ở bước 2", "Bài đã xong"):
            self.assertIn(part, text)
        self.assertNotIn("cắt", text)

    def test_h2_running_run(self):
        text = call(Store(run("a", finished_at=0, output="")), op="show", id="a")
        self.assertIn("Kết thúc: chưa xong", text)
        self.assertTrue(text.endswith("(trống)"))

    def test_h3_unknown_brain(self):
        store = Store(run("a"))
        for brain in (None, ""):
            self.assertIn("ERROR: Không biết đang ở bộ não nào", call(store, brain, op="runs"))
            self.assertTrue(call(store, brain, op="show", id="a").startswith("ERROR:"))
        self.assertEqual(store.asked, [])

    def test_h3_list_stays_in_this_brain(self):
        self.assertEqual(ids(call(Store(run("a"), run("b", brain="B")), op="runs")), ["a"])

    def test_h4_owner_time_zone(self):
        self.assertIn("Bây giờ là 20/05/2026 01:30", call(Store(run("a")), op="runs"))
        shown = call(Store(run("a")), op="show", id="a")
        self.assertIn("Bắt đầu: 20/05/2026 00:30\nKết thúc: 20/05/2026 00:40", shown)

    def test_h5_long_list_keeps_every_row_and_marks_cuts(self):
        store = Store(*(run(f"r{n}", ago=n + 1, name="Tên dài " * 30, output="câu dài " * 200) for n in range(20)))
        text = call(store, op="runs", limit=20)
        self.assertEqual(len(ids(text)), 20)
        rows = re.findall(r"Kết quả: (.*) \[cắt \d+ ký tự\]", text)
        self.assertEqual(len(rows), 20)
        self.assertGreater(min(map(len, rows)), 60)

    def test_h5_many_steps_says_how_many_are_left_and_keeps_failures(self):
        steps = [step(i, task="việc " * 200, output="chữ " * 500) for i in range(36)]
        steps[4]["error"], steps[20]["verified"] = "Hỏng ở đây", False
        text = call(Store(run("a", steps=steps, input="đề " * 3000)), op="show", id="a")
        shown = [int(n) for n in re.findall(r"^Bước (\d+)", text, re.M)]
        self.assertTrue({5, 21, 36} <= set(shown))
        self.assertEqual(shown, sorted(shown))
        self.assertIn(f"Còn {36 - len(shown)} bước không hiện vì quá dài, trong đó 0 bước lỗi", text)
        self.assertIn("Các bước đã ghi: 36", text)
        self.assertIn("Hỏng ở đây", text)

    def test_h5_cut_count_is_exact(self):
        text = call(Store(run("a", output="x" * 20000)), op="show", id="a")
        body = re.search(r"(x+) \[cắt (\d+) ký tự\]$", text)
        self.assertEqual(len(body[1]) + int(body[2]), 20000)
        self.assertGreater(len(text), 7900)  # the room is really used

    def test_h5_every_field_huge(self):
        huge, big = "y" * 50000, [step(i, agent="z" * 9000, task="t" * 9000, error="e" * 9000) for i in range(90)]
        record = run("a", name=huge, slug=huge, source=huge, status=huge, nhan=huge, input=huge, error=huge,
                     output=huge, steps=big)
        for lang in ("vi", "en"):
            self.assertRegex(call(Store(record), lang=lang, op="show", id="a"), r"không hiện|left out")
            self.assertRegex(call(Store(record), lang=lang, op="runs"), r"cắt|cut")

    def test_h6_nothing_wrong_id_unknown_op(self):
        store = Store()
        self.assertIn("chưa có lần chạy", call(store, op="runs"))
        self.assertIn("'viet-bai'", call(store, op="runs", slug="viet-bai"))
        self.assertIn("ERROR: Không có lần chạy nào mang mã 'zz'", call(store, op="show", id="zz"))
        self.assertTrue(call(store, op="show").startswith("ERROR: Cần mã"))
        self.assertIn("ERROR: Không có thao tác 'xoa'", call(store, op="xoa"))
        self.assertTrue(call(store).startswith("ERROR:"))
        self.assertTrue(call(store, op="k" * 9000).startswith("ERROR:"))

    def test_h6_broken_store_and_not_connected(self):
        self.assertIn("ERROR: Không đọc được", call(SimpleNamespace(list_runs=lambda *_: 1 / 0, get_run=None), op="runs"))
        plugin.connect(None)
        self.assertTrue(asyncio.run(plugin.naota_workflow({}, None)).startswith("ERROR:"))

    def test_n1_other_brain_looks_like_a_missing_id(self):
        self.assertEqual(call(Store(run("a", brain="B")), op="show", id="a"), call(Store(), op="show", id="a"))

    def test_n2_final_result_survives_while_steps_shrink(self):
        final = "kết quả " * 600  # about 4,800 characters
        steps = [step(i, output="chữ " * 900) for i in range(36)]
        text = call(Store(run("a", output=final, steps=steps)), op="show", id="a")
        self.assertTrue(text.endswith(final.strip()))
        self.assertIn("Bước 36", text)

    def test_h8_every_function_can_be_snapshotted(self):
        module, bad = snapshot(Path(plugin.__file__).read_text("utf-8"))
        module.register(SimpleNamespace(register_tool=lambda *a, **k: setattr(module, "seen", (a, k))))
        self.assertIs(module.seen[0][2], dict(functions(module, module))["naota_workflow"])
        self.assertEqual((bad, plain([module.seen[0][:2], module.seen[1]])), (set(), True))

    def test_h8_the_check_catches_bad_functions(self):
        _, bad = snapshot("from dataclasses import dataclass\n@dataclass\nclass Made:\n    x: int\n"
                          "def outer(n): return lambda: n\nkept = outer(1)\ndef odd(key=len): pass\n")
        self.assertLessEqual({"Made.__init__", "kept", "odd"}, bad)

    def test_h8_optional_ports_by_name_or_order(self):
        ports = plugin.Ports(1, 2, 3, 4)
        self.assertEqual((ports.brain_of(Path("A")), round(ports.now() - datetime.now().timestamp())), ("A", 0))
        self.assertEqual(list(vars(plugin.Ports(1, 2, 3, 4, len, max)).values()), [1, 2, 3, 4, len, max])

    def test_both_languages(self):
        self.assertEqual(plugin.VI.keys(), plugin.EN.keys())
        for key, words in plugin.VI.items():
            self.assertEqual(*(set(re.findall(r"{(\w+)}", w)) for w in (words, plugin.EN[key])), key)
        self.assertIn("Final result:", call(Store(run("a")), lang="en", op="show", id="a"))

    def test_contract_registration_and_manifest(self):
        seen = []
        plugin.register(SimpleNamespace(register_tool=lambda *a, **k: seen.append((a, k))))
        (name, about, handler), options = seen[0]
        self.assertEqual((name, options["min_mode"]), ("naota_workflow", "readonly"))
        self.assertEqual(set(options["schema"]["properties"]), {"op", "slug", "limit", "id"})
        self.assertIn("wf:", about)
        folder = PLUGIN_DIR
        manifest = dict(x.split(": ", 1) for x in (folder / "plugin.yaml").read_text("utf-8").splitlines())
        self.assertEqual(set(manifest), set("slug name name_en version author min_mode enabled tools description "
                                            "description_en".split()))
        self.assertEqual((manifest["slug"], manifest["enabled"]), ("naota-workflow", "true"))
        self.assertNotRegex((folder / "plugin.yaml").read_text("utf-8"), r"(?ms): *[&*]|: *\d{4}-\d|^(\w+:).*^\1")  # H8
        for file in folder.glob("plugin.*"):
            self.assertNotRegex(file.read_text("utf-8"), "[\u2013\u2014]")


if __name__ == "__main__":
    unittest.main()
