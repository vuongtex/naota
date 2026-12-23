"""Shaping of long results: shared readings K-1..K-15, store, size log, what the AI receives."""
import asyncio
import datetime
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import tracemalloc

from small_harness import ROOT, case, folder, run, seal, unseal

import result_reader as reader
import result_shaping as shaping
from brain_path import canonical_brain
from result_stats import SizeLog
from result_store import ResultStore, valid_ref

BRAIN = folder()


def shaper(env=None, settings=None, key=True, home=None, **more):
    return shaping.build(home or folder(), seal, unseal, lambda: key, lambda: settings or {}, env=env or {}, **more)


def ai(unit, result, **more):
    async def go():
        with shaping.read_by(shaping.AI):
            return await unit.deliver(result, "shop__list", "shop", "Shop", BRAIN, **more)
    return asyncio.run(go())


def rows_back(answer):
    """Rebuild the records from the compact form, the way its advice describes it."""
    def item(row, fields):
        out = {}
        for at, field in enumerate(fields):
            cell = row[at] if at < len(row) else None
            if cell is None:
                continue
            if isinstance(field, dict):
                (name, inner), = field.items()
                nested = isinstance(inner[0], list) if inner else False
                out[name] = [item(one, inner[0]) for one in cell] if nested else item(cell, inner)
            else:
                out[field] = cell
        return out
    if "records" in answer:
        return answer["records"]
    return [item(row, answer["fields"]) for row in answer["rows"]]


def orders(count):
    return [{"id": at, "customer": {"name": "Khách %d" % at, "phone": "09%08d" % at}, "note": "",
             "lines": [{"sku": "A%d" % at, "qty": 2, "tag": None}, {"sku": "B", "qty": at}], "tags": ["a", None],
             "paid": False, "total": at * 1000} for at in range(count)]


# --- Shared readings ---

@case("K-1 5.2-luôn-3")
def reads_lead_and_many():
    got = reader.read('Found 2 [draft] items:\n{"a": 1}')
    assert (got.lead, got.value, got.many) == ("Found 2 [draft] items:", {"a": 1}, False)
    got = reader.read('{"a":1}\n{"a":2} [3]')
    assert got.many and got.value == [{"a": 1}, {"a": 2}, [3]] and got.lead == ""
    for text in ("hello", '{"a":1} bye', '{"a": {"b": 1}', "12", '"x"', "", '{"a": [1, 2]'):
        assert reader.read(text) is None, text
    assert reader.read("x" * 240 + '{"a":1}') and reader.read("x" * 241 + '{"a":1}') is None
    assert reader.read('{"a":1}\n' * 5000).many and reader.read('{"a":1}\n' * 5001) is None
    assert reader.read('{"a": 1e999, "b": NaN}').value == {"a": "1e999", "b": "NaN"}
    assert reader.read("[" * 200_000 + "]" * 200_000) is None


@case("K-2")
def finds_the_largest_list():
    small, big = [{"a": 1}], [{"a": "x" * 50}]
    assert reader.find_records({"s": small, "d": {"in/ner": big}}) == ("/d/in~1ner", big)
    assert reader.find_records({"one": small, "two": [{"a": 1}]})[0] == "/one"
    assert reader.find_records([[1, 2], [3]]) == ("", [[1, 2], [3]])
    assert reader.find_records({"a": [1, 2], "b": [], "c": [1, {"x": 2}]})[0] == "/c"
    assert reader.find_records({"a": {"b": {"c": {"d": small}}}})[0] == "/a/b/c/d"
    assert reader.find_records({"a": [1, 2], "b": []}) is None


@case("K-3")
def follows_pointers():
    doc = {"a": [{"b": 1}, 5], "x/y": {"~": 2}}
    assert reader.follow(doc, "") is doc and reader.follow(doc, "/a/0/b") == 1
    assert reader.follow(doc, "/x~1y/~0") == 2
    for path in ("/a/2", "/a/-1", "/a/01", "/none", "a", "/a/1/b"):
        assert reader.follow(doc, path) is reader.MISSING, path


@case("K-4")
def outlines_within_the_limit():
    doc = {"field%d" % at: {"text": "y" * 500, "n": at, "list": list(range(50))} for at in range(60)}
    for room in (2, 40, 200, 1000, 5000, 100_000):
        assert len(reader.dump(reader.outline(doc, room))) <= room, room
    text = reader.dump(reader.outline(doc, 5000))
    assert all('"field%d"' % at in text for at in range(60)) and "[text, 500 chars]" in text
    assert "more fields]" in reader.dump(reader.outline(doc, 1000))
    assert reader.outline({"a": 1, "b": ["x"]}, 100) == {"a": 1, "b": ["x"]}


@case("K-5")
def drops_blanks_only_in_records():
    doc = {"data": [], "next": None, "r": [{"a": None, "b": "", "c": [], "d": {}, "e": 0, "f": False,
                                            "g": {"h": None}, "i": [None, "", {"j": None}]}, None]}
    assert reader.drop_empty(doc) == {"data": [], "next": None, "r": [{"e": 0, "f": False, "i": [None, "", {}]}, None]}


@case("K-6")
def names_in_order():
    assert reader.field_names([{"b": 1}, {"a": 1, "b": 2}, 5, {"c": 1}], 2) == (["b", "a"], 1)


@case("K-7")
def breaks_lines_losslessly():
    long = "từ " * 1000 + "z" * 2000
    text = "one\r\n\n" + long + "\nlast\u2028line"
    lines = reader.split_lines(text)
    assert lines[:2] == ["one\r", ""] and lines[-1] == "last\u2028line"
    assert "".join(lines[2:-1]) == long and max(map(len, lines)) <= reader.PIECE_MAX
    assert lines[2].endswith(" ") and "".join(reader.split_lines(text, True)) == text
    assert reader.split_lines("a\nb\n") == ["a", "b"]
    started = time.time()
    assert len(reader.split_lines("chữ " * 5_000_000)) > 40_000 and time.time() - started < 3


@case("K-8 5.2-1 V5")
def tells_errors_from_data():
    for text in ("  ERROR: x", '{"isError": true}', '{"success": false}', '{"successful": false}', '{"error": "x"}',
                 '{"errors": [1]}', '{"status": "FAILED"}', '{"a": {"status": "failure"}}', '{"status_code": 400}',
                 'Oops: {"status": "error"}'):
        assert reader.is_error(text), text
    for text in ('{"r": [{"status": "failed"}]}', '[{"error": "x"}]', '{"error": null, "errors": []}', '{"status": "ok"}',
                 '{"status_code": 399}', '{"success": true}', "all good ERROR:"):
        assert not reader.is_error(text), text


@case("K-9 L3-9 4.1")
def switches_and_limits():
    assert tuple(shaper().gate()) == (True, 8000, 6000)
    off = {"context_runtime": {"preset_choice": {"source": "user", "level": "off"}}}
    assert not shaper(settings=off).gate().on
    assert shaper(settings={"context_runtime": {"preset_choice": {"source": "app", "level": "off"}}}).gate().on
    assert shaper(settings={**off, "mcp": {"result_shaping": True}}).gate().on
    assert not shaper(settings={"mcp": {"result_shaping": False}}).gate().on
    assert shaper(env={"NAOTA_TOOL_RESULT_SHAPING": "1"}, settings={"mcp": {"result_shaping": False}}).gate().on
    assert not shaper(env={"NAOTA_TOOL_RESULT_SHAPING": "0"}).gate().on
    assert shaper(env={"NAOTA_TOOL_RESULT_SHAPING": "huh"}, settings={"mcp": {"result_shaping": "??"}}).gate().on
    names = "NAOTA_TOOL_RESULT_INLINE_CHARS", "NAOTA_TOOL_RESULT_PREVIEW_CHARS"
    for given, wanted in ((("1", "1"), (2000, 1500)), (("999999", "999999"), (200_000, 100_000)),
                          (("x", "y"), (8000, 6000)), (("2000", "9000"), (2000, 1999))):
        assert tuple(shaper(env=dict(zip(names, given))).gate())[1:] == wanted
    limits = shaping.store_limits
    assert limits({}) == (24, 256)
    assert limits({"NAOTA_TOOL_RESULT_TTL_HOURS": "0.5", "NAOTA_TOOL_RESULT_STORE_MB": "1"}) == (1, 8)
    assert limits({"NAOTA_TOOL_RESULT_TTL_HOURS": "999", "NAOTA_TOOL_RESULT_STORE_MB": "99999"}) == (336, 8192)

    def broken():
        raise OSError
    unit = shaping.build(folder(), seal, unseal, lambda: True, broken, env={})
    assert unit.gate().on


@case("4.1 hiệu lực vài giây")
def settings_change_without_restart():
    clock, settings = [0.0], {}
    unit = shaping.ResultShaper(None, None, lambda: json.loads(json.dumps(settings)), {}, lambda: clock[0])
    assert unit.gate().on
    settings["mcp"] = {"result_shaping": False}
    clock[0] = 2
    assert not unit.gate().on


# --- Store ---

@case("K-10 K-11 K-12 L3-5 5.3-1 5.3-2 4.2")
def store_keeps_exact_and_separate():
    home, clock = folder(), [1000.0]
    store = ResultStore(home, seal, unseal, lambda: True, lambda: (2, 8), lambda: clock[0])
    text = '{ "tên": "Lan",\n\t"x": null, "bad": "\ud83d" }'
    ref = store.put(text, BRAIN, "tool", "conn", "json")
    assert valid_ref(ref) and store.hours() == 2
    assert tuple(store.get(ref, BRAIN)) == (text, "tool", "conn", "json", 1000.0, 1000.0 + 7200)
    assert store.get(ref, folder()) is None and store.get("tr_" + "0" * 24, BRAIN) is None
    assert store.get("tr_XYZ", BRAIN) is None and store.get(None, BRAIN) is None
    raw = open(store.path, "rb").read()
    assert b"Lan" not in raw and b"conn" not in raw
    if os.name != "nt":
        assert os.stat(store.path).st_mode & 0o777 == 0o600
    broken = ResultStore(home, seal, lambda sealed: 1 / 0, lambda: True, lambda: (2, 8), lambda: clock[0])
    assert broken.get(ref, BRAIN) is None
    clock[0] += 7200
    assert store.get(ref, BRAIN) is None
    store.sweep()
    db = sqlite3.connect(store.path)
    assert db.execute("select count(*) from results").fetchone()[0] == 0
    db.close()
    ref = store.put("y", BRAIN)
    store.drop(ref)
    assert store.get(ref, BRAIN) is None
    assert store.put("z" * 24_000_001, BRAIN) == ""
    assert len(store.get(store.put("z" * 24_000_000, BRAIN), BRAIN).text) == 24_000_000


@case("5.3-1 5.2-luôn-5 V4")
def without_a_key_nothing_is_kept():
    for key, encrypt in ((False, seal), (True, lambda text: text), (True, lambda text: 1 / 0)):
        home = folder()
        unit = shaping.build(home, encrypt, unseal, lambda: key, dict, env={})
        text = json.dumps({"rows": orders(300)}, indent=1)
        got = ai(unit, text)
        assert got.value is text and not got.changed and got.ref == ""
        for name in os.listdir(home):
            assert b"090000" not in open(os.path.join(home, name), "rb").read()


@case("K-13 5.3-2")
def one_brain_many_spellings():
    base = folder()
    assert canonical_brain(base) == canonical_brain(base + os.sep) == canonical_brain(os.path.join(base, "x", ".."))
    if os.name == "nt":
        assert canonical_brain(base.upper()) == canonical_brain(base.replace("\\", "/"))
    assert canonical_brain("") == ""


@case("5.3-3 10.5")
def store_stays_under_its_cap():
    home, clock = folder(), [0.0]
    store = ResultStore(home, seal, unseal, lambda: True, lambda: (24, 8), lambda: clock[0])
    refs = []
    for _ in range(30):
        clock[0] += 1
        refs.append(store.put(os.urandom(300_000).hex(), BRAIN))
    assert all(refs) and store.get(refs[-1], BRAIN) and store.get(refs[0], BRAIN) is None
    assert os.path.getsize(store.path) <= 8 * 1024 * 1024
    assert sum(store.get(ref, BRAIN) is not None for ref in refs) >= 5
    assert store.put(os.urandom(6_000_000).hex(), BRAIN) == "" and store.get(refs[-1], BRAIN)
    text = json.dumps(orders(2500))[:400_000]
    started = time.time()
    ref = store.put(text, BRAIN)
    middle = time.time()
    assert store.get(ref, BRAIN).text == text
    assert middle - started < 0.4 and time.time() - middle < 0.2


@case("4.2 10.7")
def older_and_damaged_files_are_replaced():
    for kind in ("old", "text", "cut"):
        home = folder()
        path = os.path.join(home, "tool_results.sqlite3")
        if kind == "old":
            db = sqlite3.connect(path)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE results(ref TEXT PRIMARY KEY, brain TEXT, payload TEXT)")
            db.execute("INSERT INTO results VALUES ('tr_x', 'b', 'OLD-SECRET')")
            db.commit()
            db.close()
            open(path + "-wal", "wb").write(b"OLD-SECRET")
        else:
            good = ResultStore(home, seal, unseal, lambda: True)
            good.put(os.urandom(50_000).hex(), BRAIN)
            data = open(path, "rb").read()
            open(path, "wb").write(b"not a database at all" * 99 if kind == "text" else data[:5000])
        store = ResultStore(home, seal, unseal, lambda: True)
        store.sweep()
        ref = store.put("new", BRAIN)
        assert ref and store.get(ref, BRAIN).text == "new", kind
        for name in os.listdir(home):
            assert b"OLD-SECRET" not in open(os.path.join(home, name), "rb").read()


@case("10.2 K-11")
def store_from_many_threads():
    store, good = ResultStore(folder(), seal, unseal, lambda: True), []

    def one(at):
        ref = store.put("text %d" % at, BRAIN)
        good.append(store.get(ref, BRAIN).text == "text %d" % at)
    threads = [threading.Thread(target=one, args=(at,)) for at in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert good == [True] * 16


# --- Who reads ---

@case("K-14 5.1-1 5.1-2 V3 V7")
def readers_nest_and_travel():
    unit, text = shaper(), json.dumps(orders(600), indent=1)

    async def go():
        assert (await unit.deliver(text)).value is text
        with shaping.read_by(shaping.AI):
            for who in (shaping.SOFTWARE, shaping.FOLLOW_UP):
                with shaping.read_by(who):
                    assert (await unit.deliver(text)).value is text
            try:
                with shaping.read_by(shaping.SOFTWARE):
                    raise KeyError
            except KeyError:
                pass
            assert (await asyncio.to_thread(shaping.who_reads)) == shaping.AI
            seen = []
            thread = threading.Thread(target=shaping.carry(lambda: seen.append(shaping.who_reads())))
            thread.start()
            thread.join()
            assert seen == [shaping.AI]
            assert (await unit.deliver(text)).changed
        assert shaping.who_reads() == shaping.SOFTWARE
    asyncio.run(go())


# --- What the AI receives ---

@case("5.2-1")
def errors_stay_word_for_word():
    unit = shaper()
    long = "ERROR: " + "x" * 50_000
    assert ai(unit, long).value is long
    fits = json.dumps({"success": False, "message": "hết hạn khoá", "pad": "x" * 2000}, indent=4)
    assert ai(unit, fits).value is fits
    big = json.dumps({"success": False, "message": "hết hạn khoá", "pad": {str(at): "x" * 90 for at in range(400)}},
                     ensure_ascii=False)
    got = ai(unit, big)
    assert got.ref and "hết hạn khoá" in got.value and len(got.value) <= 8000
    data = json.dumps({"don": [{"ma": at, "status": "failed", "t": "x" * 40} for at in range(900)]})
    assert "first " in ai(unit, data).value[:200]


@case("5.2-2 L3-2")
def fitting_results_arrive_whole():
    unit = shaper()
    text = json.dumps({"rows": [{"a": None, "b": 1.1, "c": "x  y"}] * 100}, indent=4).replace("1.1", "1.10")
    got = ai(unit, text)
    assert got.changed and not got.ref and "1.10" in got.value and '"a":null' in got.value and "x  y" in got.value
    assert json.loads(got.value) == json.loads(text)
    tight = got.value
    assert ai(unit, tight).value is tight
    short = json.dumps({"a": 1}, indent=1180)
    assert 1180 < len(short) < 1200 and ai(unit, short).value is short
    longer = json.dumps({"a": 1}, indent=1200)
    assert ai(unit, longer).value == '{"a":1}'
    edge = '{"a":"%s"}' % ("x" * 7992)
    assert len(edge) == 8000 and ai(unit, edge).value is edge
    assert ai(unit, '{"a":"%s"}' % ("x" * 7993)).ref


@case("5.2-3 L3-3 L3-4 L3-5 V1")
def compact_form_is_lossless():
    unit = shaper()
    records = orders(60)
    records[3]["customer"] = "walk-in"                  # scalar here, object elsewhere
    records[4]["lines.sku"] = "dotted"                  # looks like a nested name
    doc = {"data": {"orders": records}, "total": 60, "next": None, "empty": []}
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    assert len(reader.minify(text)) > 8000
    got = ai(unit, text)
    answer = json.loads(got.value)
    head = answer["naota_stored_result"]
    assert head["showing"] == "all 60 records" and head["blank_fields_removed"] and head["original_chars"] == len(text)
    assert rows_back(answer) == reader.drop_empty(records)
    assert answer["envelope"]["total"] == 60 and answer["envelope"]["next"] is None and answer["envelope"]["empty"] == []
    assert unit.store.get(got.ref, BRAIN).text == text and got.ref == head["ref"] and len(got.value) <= 8000


@case("5.2-4 L3-8 V2 4.3 9 lời dặn")
def partial_lists_show_whole_records():
    unit = shaper()
    days = [{"ngay": "2026-%02d-%02d" % (at // 28 % 12 + 1, at % 28 + 1), "don": at, "tien": at * 1000, "kenh": "web"}
            for at in range(3000)]
    got = ai(unit, json.dumps({"total": 3000, "paging": {"next_cursor": "abc"}, "rows": days}))
    answer = json.loads(got.value)
    back = rows_back(answer)
    assert len(back) >= 100 and back == days[:len(back)]
    assert "naota_stored_result" in got.value[:600] and got.ref in got.value[:600]
    assert answer["envelope"]["total"] == 3000 and answer["envelope"]["paging"]["next_cursor"] == "abc"
    how = answer["naota_stored_result"]["how"]
    assert '"offset":%d' % len(back) in how and '"sql"' in how and "do not call the source again" in how
    ref = "tr_" + "0" * 24
    for advice in (shaping.HOW_ROWS + shaping.HOW_PART % (ref, 250_000), shaping.HOW_ROWS + shaping.HOW_ALL % ref,
                   shaping.HOW_OUTLINE % ref):
        assert len(advice) <= shaping.HOW_MAX
    late = days + [{"only_late": 1}]
    assert "only_late" in json.loads(ai(unit, json.dumps(late)).value)["fields_not_shown"]


@case("5.2-4 dấu lật trang")
def paging_marks_survive_a_heavy_envelope():
    doc = {"meta": {"k%d" % at: "x" * 60 for at in range(200)}, "rows": orders(400), "total_count": 812, "has_more": True}
    answer = json.loads(ai(shaper(), json.dumps(doc)).value)
    assert answer["source_reports"] == {"total": 812, "has_more": True}


@case("5.2-5")
def huge_records_and_documents_get_an_outline():
    unit = shaper()
    got = ai(unit, json.dumps({"rows": [{"id": 1, "body": {"p%d" % at: "x" * 100 for at in range(200)}}]}))
    head = json.loads(got.value)["naota_stored_result"]
    assert head["showing"] == "outline" and head["record_count"] == 1 and "body" in got.value and len(got.value) <= 8000
    got = ai(unit, json.dumps({"title": "Trang", "sections": {"mở đầu": "x" * 9000, "giá": {"a": 1}}}))
    assert "mở đầu" in got.value and "giá" in got.value and got.ref
    assert ai(unit, json.dumps(list(range(9000)))).ref


def posts(count, body):
    return [{"id": at, "title": {"rendered": "Bài số %d: %s" % (at, "t" * 85)}, "link": "https://shop.vn/%d/%s" % (at, "l" * 100),
             "content": "nội dung " * (body // 9), "tags": [], "views": at * 3} for at in range(count)]


@case("LOI-NOI A1 5.2-4 5.2-5")
def long_records_are_all_shown_shortened():
    unit = shaper()
    got = ai(unit, json.dumps({"total": 10, "posts": posts(10, 23_000)}, ensure_ascii=False))
    answer = json.loads(got.value)
    head, back = answer["naota_stored_result"], rows_back(answer)
    assert head["showing"] == "all 10 records, SHORTENED" and "[brackets]" in head["how"] and got.ref in head["how"]
    assert head["long_field_path"] == "/posts/0/content" and head["blank_fields_removed"] and answer["envelope"]["total"] == 10
    for short, full in zip(back, posts(10, 23_000)):
        assert short.pop("content").endswith("... [text, %d chars]" % len(full.pop("content")))
        full.pop("tags")
        assert short == full  # every short field, title and link included, is whole
    assert len(back) == 10 and 5000 < len(got.value) <= 6000 and "Records are whole" not in head["how"]
    # Not all fit: as many as can, and where to go on.
    head = json.loads(ai(unit, json.dumps(posts(90, 5000))).value)["naota_stored_result"]
    count = int(head["showing"].split()[1])
    assert head["showing"] == "first %d of 90 records, SHORTENED" % count and count >= 10 and '"offset":%d' % count in head["how"]
    assert head["long_field_path"] == "/0/content"
    big = [{"ma": at, "mon": [{"ten": "phở", "sl": k} for k in range(900)], "kh": {"ten": "Lan", "ghi": "g" * 9000}} for at in range(6)]
    back = rows_back(json.loads(ai(unit, json.dumps(big, ensure_ascii=False)).value))
    assert [one["ma"] for one in back] == list(range(6)) and "more items]" in back[5]["mon"][-1] and back[0]["kh"]["ten"] == "Lan"
    assert len(json.loads(ai(unit, json.dumps([[at, "x" * 5000, "y"] for at in range(8)])).value)["records"]) == 8
    ref = "tr_" + "0" * 24
    assert len(shaping.HOW_ROWS + shaping.HOW_SHORT % (ref, 250_000)) <= shaping.HOW_MAX


@case("LOI-NOI A1 bản ghi vừa")
def medium_records_choose_what_tells_more():
    def showing(count, body):
        return json.loads(ai(shaper(), json.dumps(posts(count, body), ensure_ascii=False)).value)["naota_stored_result"]["showing"]
    assert showing(9, 2100) == "all 9 records, SHORTENED"     # two would fit whole
    assert showing(40, 1200) == "first 3 of 40 records"       # three whole ones are enough
    assert showing(3, 2500) == "first 2 of 3 records"         # one record more is not worth shortening all


@case("LOI-NOI A2")
def always_blank_fields_are_only_counted():
    rows = [{"ma": at, "ten": "x" * 40, **{"truong_trong_%02d" % k: [None, "", [], {"a": None}][k % 4] for k in range(50)}} for at in range(400)]
    rows[399]["truong_trong_07"] = "có"
    text = ai(shaper(), json.dumps(rows)).value
    answer = json.loads(text)
    assert answer["fields_not_shown"] == ["truong_trong_07"] and answer["fields_always_blank"] == 49
    assert text.count("truong_trong") == 1
    few = json.loads(ai(shaper(), json.dumps([{**row, "ten": "x" * 25} for row in rows[:120]])).value)
    assert few["naota_stored_result"]["showing"] == "all 120 records" and "fields_not_shown" not in few and few["fields_always_blank"] == 50
    doc = json.loads(ai(shaper(), json.dumps([{"a": {"k%d" % k: "x" * 90 for k in range(200)}, "b": None}])).value)
    assert doc["record_fields"] == ["a"] and doc["fields_always_blank"] == 1


@case("LOI-NOI C danh sách tên, đoạn cắt")
def shared_cutting_fits_exactly():
    names = ["tên_%d" % at for at in range(500)]
    for room in (20, 100, 1000):
        out = reader.names_within(names, room)
        assert len(reader.dump(out)) <= room and out[-1] == "[%d more]" % (500 - len(out) + 1)
    assert reader.names_within(names[:3], 100) == names[:3] and reader.names_within([], 5) == []
    assert reader.cut("x" * 140, 140) == "x" * 140 and len(reader.cut("x" * 141, 140)) == 140
    asked = []
    assert reader.most(lambda n: asked.append(n) or "x" * n, 700, 1, 10 ** 9) == (700, "x" * 700) and len(asked) < 25
    assert reader.most(lambda n: "xxx", 2, 1, 5) == (0, "")


@case("5.2-6 K-15 V6")
def long_text_keeps_both_ends():
    unit = shaper()
    text = "\n".join("dòng %d" % at for at in range(1, 9000)) + "\nTổng: 4 lỗi"
    got = ai(unit, text)
    assert "9000 lines" in got.value and got.value.endswith("Tổng: 4 lỗi") and "dòng 1\n" in got.value
    assert "[lines 1-" in got.value and "naota_stored_result" in got.value[:600] and len(got.value) <= 6000
    one = "chữ " * 20_000
    form = shaping.text_form(one, "tr_" + "0" * 24, 1500)
    assert 0 < len(form) <= 1500 and form.endswith("chữ ") and "not shown" in form
    assert shaping.text_form(one, "tr_" + "0" * 24, 300) == ""


@case("L3-6 L3-7 5.2-luôn-3")
def many_documents_and_a_lead():
    unit = shaper()
    text = "Kết quả tìm kiếm:\n" + "\n".join(json.dumps(item, ensure_ascii=False) for item in orders(400))
    answer = json.loads(ai(unit, text).value)
    assert answer["text_before"] == "Kết quả tìm kiếm:" and " of 400 records" in answer["naota_stored_result"]["showing"]
    small = 'Kết quả:\n' + json.dumps({"a": [1] * 500}, indent=2)
    assert ai(unit, small).value.startswith("Kết quả:\n{")


@case("5.2-luôn-4")
def without_naota_query_only_spaces_go():
    unit, text = shaper(), json.dumps({"rows": orders(300)}, indent=2)
    got = ai(unit, text, can_query=False)
    assert json.loads(got.value) == json.loads(text) and got.changed and not got.ref
    prose = "chữ\n" * 9000
    assert ai(unit, prose, can_query=False).value is prose


@case("L3-1")
def never_longer_than_the_limit():
    shapes = [orders(2000), {"rows": [[at, "x" * 30, None] for at in range(9000)]}, [{"f%d" % at: 1 for at in range(5000)}],
              {"a": {"b": "y" * 300_000}}, [{"k%d_%d" % (at, k): k for k in range(9)} for at in range(900)]]
    for env in ({}, {"NAOTA_TOOL_RESULT_INLINE_CHARS": "2000", "NAOTA_TOOL_RESULT_PREVIEW_CHARS": "1500"}):
        unit = shaper(env)
        for shape in shapes:
            got = ai(unit, "Lời đầu " * 25 + "\n" + json.dumps(shape))
            assert got.ref and len(got.value) <= unit.gate().inline, len(got.value)
            json.loads(got.value)
    unit = shaper()
    real, shaping._make = shaping._make, lambda *_: 1 / 0
    try:
        got = ai(unit, json.dumps(shapes[0], indent=1))
    finally:
        shaping._make = real
    assert not got.ref and json.loads(got.value) == shapes[0] and not os.path.exists(unit.store.path)


@case("L3-9 L3-10 L3-11")
def off_switch_objects_and_what_the_caller_learns():
    text = json.dumps(orders(500), indent=2)
    got = ai(shaper(settings={"mcp": {"result_shaping": False}}), text)
    assert got.value is text and got.to_ai and got.ref == ""
    unit, small, big = shaper(), {"a": 1}, {"rows": orders(500)}
    assert ai(unit, small).value is small and ai(unit, None).value is None
    got = ai(unit, big)
    assert isinstance(got.value, str) and got.changed and valid_ref(got.ref) and got.to_ai


@case("10.2 xem một phần")
def a_view_counts_as_a_follow_up():
    unit = shaper()
    ai(unit, "word " * 400, as_answer=True)
    line = json.loads(open(unit.sizes.path, encoding="utf-8").read())
    assert (line["conn_id"], line["shape"], line["raw_chars"], line["sent_chars"]) == ("naota-query", "query", 0, 2000)


# --- Size log ---

@case("4.4 L3-12 L3-13 L3-15")
def sizes_add_up():
    unit = shaper()
    text = json.dumps(orders(500))
    ai(unit, "tiny")
    ai(unit, "tiny")
    assert not os.path.exists(unit.sizes.path) and unit.sizes.summary()["calls"] == 2
    got = ai(unit, text)

    async def follow():
        with shaping.read_by(shaping.FOLLOW_UP):
            await unit.deliver(text, "shop__list", "shop", "")
    asyncio.run(follow())
    lines = [json.loads(line) for line in open(unit.sizes.path, encoding="utf-8")]
    assert lines[0]["small_calls"] == 2 and lines[0]["small_chars"] == 8 and lines[0]["label"] == "Shop"
    assert lines[1]["sent_chars"] == 0 and "Khách" not in open(unit.sizes.path, encoding="utf-8").read()
    out = unit.sizes.summary(7, True)
    assert out["calls"] == 4 and out["raw_chars"] == 2 * len(text) + 8 and out["sent_chars"] == len(got.value) + 8
    assert out["stored"] == 1 and out["over_cap"] == 2 and out["saved_chars"] == out["raw_chars"] - out["sent_chars"]
    assert out["saved_pct"] == round(100 * out["saved_chars"] / out["raw_chars"], 1)
    assert out["saved_tokens_est"] == out["saved_chars"] // 3 and out["since"] == lines[0]["ts"]
    assert [row["source"] for row in out["by_tool"]] == ["shop", "Shop"]
    assert set(out) == {"days", "since", "calls", "raw_chars", "sent_chars", "stored", "over_cap", "saved_chars", "saved_pct",
                        "saved_tokens_est", "shaping_on", "by_tool"}


@case("4.4 10.7 L3-14")
def old_lines_count():
    home, now = folder(), datetime.datetime(2026, 12, 23, 8, 15)
    log = SizeLog(home, lambda word: (word == "ancient_kept", word == "ancient_kept"), lambda: now)
    empty = log.summary()
    assert empty["since"] == "" and empty["saved_pct"] == 0 and empty["calls"] == 0

    def old(ts, sent, shape):
        return {"ts": ts, "conn_id": "c", "tool": "t", "raw_chars": 9000, "sent_chars": sent, "shape": shape}
    lines = [old("2026-12-20T08:15:00", 1000, "ancient_kept"), old("2026-12-20T08:15:00", 9000, "program"),
             old("2026-11-01T08:15:00", 1, "repeat")]
    with open(log.path + ".1", "w", encoding="utf-8") as out:
        out.write("\n".join(map(json.dumps, lines)) + '\n{"ts": "2026-12-2')
    log.add("u", 100, 300, "query", "naota-query")
    assert json.loads(open(log.path).read())["ts"] == "2026-12-23T08:15:00"
    week, all_time = log.summary(7), log.summary(999)
    assert week["calls"] == 2 and week["stored"] == 1 and week["saved_chars"] == 7800
    assert week["since"] == "2026-12-20T08:15:00"
    assert all_time["days"] == 90 and all_time["calls"] == 3 and log.summary(0)["days"] == 1


@case("L3-14 L3-15")
def log_rotates_and_names_the_heaviest():
    log = SizeLog(folder())
    log.add("a", 20_000, 20_000, "whole", "heavy")
    for at in range(12):
        log.add("a", 100, 100, "whole", "c%d" % at)
    out = log.summary(1, shaping_on=False)
    assert out["by_tool"][0]["source"] == "heavy" and len(out["by_tool"]) == 10 and not out["shaping_on"]
    with open(log.path, "a") as grow:
        grow.write("x" * (5_000_000 - os.path.getsize(log.path) - 200))
    log.add("a", 1, 1, "whole")  # still fits
    assert 4_999_900 < os.path.getsize(log.path) <= 5_000_000 and not os.path.exists(log.path + ".1")
    log.add("a", 1, 1, "whole")
    log.add("a", 1, 1, "whole")
    with open(log.path + ".1", "a") as grow:
        grow.write("\n")
    log.add("a", 1, 1, "whole")
    assert os.path.getsize(log.path) < 1000 and os.path.getsize(log.path + ".1") > 4_999_900
    assert log.summary(1)["calls"] >= 14
    broken = SizeLog(os.path.join(folder(), "missing"))
    broken.add("a", 1, 1, "whole")
    broken.small(5)


# --- Size and time ---

@case("10.5 6-1 6-2")
def big_results_stay_affordable():
    unit = shaper()
    text = json.dumps({"rows": orders(16_000)}, indent=2)
    assert len(text) > 5_500_000
    started = time.time()
    got = ai(unit, text)
    spent = time.time() - started
    assert got.ref and spent < 6
    tracemalloc.start()
    ai(unit, text)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    print("     %.1f MB in %.2fs, memory x%.1f" % (len(text) / 1e6, spent, peak / len(text)))
    assert peak < 14 * len(text)


@case("10.5 vòng xử lý chung")
def many_at_once_leave_the_loop_free():
    unit, text = shaper(), json.dumps({"rows": orders(420)}, indent=2)
    assert len(text) > 145_000

    async def go():
        gaps, done = [], asyncio.Event()

        async def beat():
            while not done.is_set():
                before = time.perf_counter()
                await asyncio.sleep(0.01)
                gaps.append(time.perf_counter() - before)
        pulse = asyncio.create_task(beat())
        with shaping.read_by(shaping.AI):
            got = await asyncio.gather(*(unit.deliver(text, "t", "c", "", BRAIN) for _ in range(24)))
        done.set()
        await pulse
        return got, max(gaps)
    started = time.time()
    got, worst = asyncio.run(go())
    print("     24 results in %.2fs, longest hold %.3fs" % (time.time() - started, worst))
    assert all(one.ref for one in got) and time.time() - started < 30 and worst < 0.25


@case("9")
def modules_load_alone_without_side_effects():
    names = ["brain_path", "result_reader", "result_stats", "result_store", "result_shaping",
             "dataset_pages", "dataset_sql", "naota_query_tool"]
    for name in names:
        source = open(os.path.join(ROOT, "server", name + ".py"), encoding="utf-8").read()
        assert "\u2014" not in source and "dataclass" not in source, name
    # Opening a file or starting a thread while loading would show up in the audit log.
    probe = ("import sys, threading, json, sqlite3, asyncio, concurrent.futures.thread, tempfile\nseen = []\n"
             "sys.addaudithook(lambda what, how: seen.append((what, how[0])) if what in ('open', 'sqlite3.connect') else None)\n"
             "for name in %r: __import__(name)\n"
             "bad = [x for x in seen if not str(x[1]).endswith(('.py', '.pyc')) and '.pyc.' not in str(x[1])]\n"
             "assert not bad and threading.active_count() == 1, bad" % names)
    subprocess.run([sys.executable, "-c", probe], cwd=os.path.join(ROOT, "server"), check=True)


if __name__ == "__main__":
    run()
