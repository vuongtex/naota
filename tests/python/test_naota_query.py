"""naota_query: opening a reference, turning pages, reading, searching and calculating."""
import asyncio
import json
import os
import sys
import time
import tracemalloc

from small_harness import case, folder, run, seal, unseal

import dataset_pages
import dataset_sql
import naota_query_tool as query
import result_reader as reader
import result_shaping as shaping

BRAIN = folder()


class Shop:
    """A brain with one tool table; `calls` keeps what every source was asked."""

    def __init__(self, brain=BRAIN, key=True, env=None, **sources):
        self.unit = shaping.build(folder(), seal, unseal, lambda: key, dict, env={})
        self.calls, self.told, self.table, self.readers = [], [], {}, []
        for name, (function, properties) in sources.items():
            self.add("shop__" + name, function, properties)
        self.tool = query.QueryTool(self.unit, brain, lambda: self.table, lambda tool, args: tool.get("says"),
                                    lambda tool, args: "delete" in tool["name"], lambda *what: self.told.append(what), env or {})
        self.table["naota_query"] = self.tool.entry()

    def add(self, name, function, properties, **more):
        async def call(args):
            self.calls.append(args)
            self.readers.append(shaping.who_reads())
            found = function(args)
            return found if isinstance(found, str) else json.dumps(found, ensure_ascii=False)
        schema = {"type": "object", "properties": {key: {"type": "string"} for key in properties}}
        self.table[name] = {"name": name, "conn_id": "shop", "schema": schema, "call": call, **more}

    def keep(self, value):
        return self.unit.store.put(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False), BRAIN, "shop__x", "shop")

    def ask(self, **args):
        answer = asyncio.run(self.tool.call(args))
        limit = max(1000, min(30_000, args.get("max_chars", 7000) if isinstance(args.get("max_chars", 7000), int) else 7000))
        assert len(answer) <= limit or answer.startswith("ERROR"), (len(answer), answer[:300])
        return answer

    def data(self, **args):
        answer = self.ask(**args)
        assert not answer.startswith("ERROR"), answer
        return json.loads(answer)

    def sql(self, statement, **args):
        return self.data(sql=statement, **args)["rows"]


def bills(count):
    return [{"id": at, "khach": {"ten": "K%d" % (at % 7)}, "note": None, "mon": [{"ten": "phở", "sl": 2}, {"ten": "trà", "sl": at % 3}],
             "tien": at * 10} for at in range(1, count + 1)]


def paged(rows, size=10, first=1, **shape):
    """A source that turns pages by number. `shape` picks which marks it reports."""
    def source(args):
        page = int(args.get("page", first))
        part = rows[(page - first) * size:(page - first + 1) * size]
        marks = {"total": len(rows), "total_pages": -(-len(rows) // size), "page": page, "has_more": (page - first + 1) * size < len(rows)}
        return {"data": part, "paging": {key: marks[key] for key in shape.get("marks", marks)}}
    return source


def fails(answer, *words):
    assert answer.startswith("ERROR:"), answer[:200]
    for word in words:
        assert word in answer, (word, answer)


# --- Contract ---

@case("4 9 lời mô tả")
def description_is_short_and_complete():
    assert len(query.DESCRIPTION) <= 850
    entry = Shop().tool.entry()
    size = len(json.dumps({"description": entry["description"], "input_schema": entry["schema"]}, ensure_ascii=False))
    assert size <= 1400, size
    assert set(entry["schema"]["properties"]) == {"ref", "tool", "args", "pages", "page_param", "path", "sql", "fields", "offset",
                                                  "limit", "search", "describe", "max_chars"}
    assert "required" not in entry["schema"]


@case("5.1 L3-1")
def refs_and_missing_arguments():
    shop = Shop(list=(paged(bills(3)), ["page"]))
    ref = shop.keep(bills(3))
    fails(shop.ask(ref="tr_" + "0" * 24), "24 hours", "source tool")
    other = query.QueryTool(shop.unit, folder(), lambda: {}, None, None)
    assert asyncio.run(other.call({"ref": ref})) == shop.ask(ref="tr_" + "1" * 24) == shop.ask(ref="nonsense")
    fails(shop.ask(), "`ref`", "`tool`")
    fails(shop.ask(tool="shop__lis"), "exact name", "shop__list")
    fails(shop.ask(tool="naota_query"), "cannot call itself")
    assert shop.data(ref=ref, tool="shop__none")["naota_query"]["total_records"] == 3
    fails(asyncio.run(shop.tool.call("junk")))


@case("Q-1 L3-8 5.2-1 V3")
def only_proven_reads_are_repeated():
    def may(name, says=None, writes=False, conn="c", **tool):
        return dataset_pages.may_replay({"name": name, "conn_id": conn, **tool}, {}, lambda *_: says, lambda *_: writes)
    words = ("analytics browse check count describe export fetch find get history list lookup query read report search show stat "
             "statistic statistics stats summary view").split()
    for word in words:
        assert may("shop__%s_orders" % word) and may("shop__orders-%s" % word.upper()) and may("shop__a.%s.b" % word), word
    assert not may("shop__getaway") and not may("shop__huy_hoa_don") and not may("get_app__orders")
    assert not may("shop__get_x", writes=True) and may("shop__zap", says=True) and not may("shop__get", says=False)
    assert not may("get_file", conn="") and not may("shop__x", conn="") and not dataset_pages.may_replay(None, {}, None, None)
    assert not dataset_pages.may_replay({"name": "a__get", "conn_id": "c"}, {}, lambda *_: 1 / 0, None)
    shop = Shop(huy_hoa_don=(lambda args: [], []))
    fails(shop.ask(tool="shop__huy_hoa_don"), "directly", "tr_")
    assert shop.calls == []


# --- Pages ---

@case("V1 V2 5.2-3 5.2-5 L3-2 L3-4 5.2-8")
def turns_numbered_pages_to_the_end():
    rows = bills(612)
    shop = Shop(list=(paged(rows, 20), ["page", "ngay_tu"]))
    out = shop.data(tool="shop__list", args={"ngay_tu": "2026-10-01"}, pages=50, sql="select sum(tien), count(*) from records")
    assert out["rows"] == [[sum(row["tien"] for row in rows), 612]]
    source = out["naota_query"]["source"]
    assert source == {"source_tool": "shop__list", "pages_read": 31, "complete": True, "reported_total": 612, "note": ""}
    assert len(shop.calls) == 31 and shop.calls[0] == {"ngay_tu": "2026-10-01"}
    assert all(args["ngay_tu"] == "2026-10-01" for args in shop.calls) and shop.calls[-1]["page"] == 31
    assert set(shop.readers) == {shaping.FOLLOW_UP} and shaping.who_reads() == shaping.SOFTWARE
    out = shop.data(tool="shop__list", pages=20, sql="select count(*) from records")
    assert out["rows"] == [[400]] and out["naota_query"]["source"]["complete"] is False
    assert "more pages" in out["naota_query"]["source"]["note"]


@case("L3-3 5.2-3")
def pages_from_zero_offsets_and_cursors():
    rows = bills(35)
    for marks in (["total", "page"], ["total_pages", "page"], ["has_more", "page"], ["page"]):
        shop = Shop(list=(paged(rows, 10, first=0, marks=marks), ["page_no", "pageNumber", "page"][-1:]))
        out = shop.data(tool="shop__list", pages=9, fields=["id"], limit=100)
        assert [row["id"] for row in out["records"]] == list(range(1, 36)), marks
        assert out["naota_query"]["source"]["complete"] is True, marks
        assert len(shop.calls) == (5 if marks == ["page"] else 4), marks

    def by_offset(args):
        at = int(args.get("Offset", 0))
        return {"items": rows[at:at + 8], "meta": {"totalCount": "35"}}
    shop = Shop(list=(by_offset, ["Offset", "cursor"]))
    out = shop.data(tool="shop__list", pages=9, sql="select count(*), max(id) from records")
    assert out["rows"] == [[35, 35]] and out["naota_query"]["source"]["complete"] and len(shop.calls) == 5

    def by_cursor(args):
        at = int((args.get("page-token") or "c0")[1:])
        return {"result": {"rows": rows[at:at + 10], "info": {"nextPageToken": "c%d" % (at + 10) if at + 10 < 35 else None}}}
    shop = Shop(list=(by_cursor, ["page-token"]))
    out = shop.data(tool="shop__list", pages=9, sql="select count(*) from records")
    assert out["rows"] == [[35]] and out["naota_query"]["source"]["complete"] and len(shop.calls) == 4

    def nested(args):
        return paged(rows)({"page": (args.get("loc") or {}).get("trang", 1)})
    shop = Shop(list=(nested, ["loc"]))
    out = shop.data(tool="shop__list", args={"loc": {"kho": 1}}, pages=9, page_param="loc.trang", sql="select count(*) from records")
    assert out["rows"] == [[35]] and shop.calls[1] == {"loc": {"kho": 1, "trang": 2}}


@case("5.2-4 5.2-5 L3-4 L3-5")
def knows_when_it_is_not_complete():
    rows = bills(30)
    stuck = Shop(list=(lambda args: {"data": rows[:10]}, ["page"]))
    head = stuck.data(tool="shop__list", pages=9)["naota_query"]
    assert head["total_records"] == 10 and head["source"]["complete"] is False and "same records" in head["source"]["note"]
    assert len(stuck.calls) == 2
    # The source says "no more" but also reports more than arrived.
    short = Shop(list=(lambda args: {"data": rows, "total": 99, "has_more": False}, ["page"]))
    assert short.data(tool="shop__list", pages=9)["naota_query"]["source"]["complete"] is False
    silent = Shop(list=(lambda args: rows, []))
    head = silent.data(tool="shop__list", pages=5)["naota_query"]
    assert head["source"]["complete"] is False and "page_param" in head["source"]["note"]
    late = Shop(list=(paged(rows), ["page"]))
    assert late.data(tool="shop__list", args={"page": 2}, pages=9)["naota_query"]["source"]["complete"] is False
    # "total" that only counts this page must not end the reading.
    small = Shop(list=(lambda args: {"data": rows[int(args.get("page", 1)) * 10 - 10:][:10], "total": 10,
                                     "has_more": int(args.get("page", 1)) < 3}, ["page"]))
    assert small.data(tool="shop__list", pages=9)["naota_query"]["total_records"] == 30
    empty = Shop(list=(lambda args: {"data": [], "total": 0}, ["page"]))
    head = empty.data(tool="shop__list", pages=9)["naota_query"]
    assert head["total_records"] == 0 and head["source"]["complete"] is True and len(empty.calls) == 1


@case("LOI-NOI 3.2")
def a_document_with_an_empty_list_is_shown():
    def head_of(answer, **args):
        return Shop(get=(lambda _: answer, ["page"])).data(tool="shop__get", **args)
    for document in ({"title": "x", "body": "...", "tags": []}, {"id": 5, "tags": []}, {"id": "DH1", "khach": "Lan", "items": []},
                     {"post": {"title": "x"}, "tags": []}, {"tags": ["a"], "files": []}, {"total": "một", "tags": []},
                     {"body": "dài " * 50, "rows": []}, {"message": "Chào anh", "files": [], "links": []}):
        for args in ({}, {"pages": 3}):
            assert head_of(document, **args)["document"] == document, document
    for page in ({"data": [], "total": 0}, {"orders": []}, {"orders": [], "total": 0, "page": 1}, {"items": [], "tags": []},
                 {"success": True, "code": 0, "message": "Success", "orders": [], "paging": {"has_more": False, "next": None}},
                 {"data": [], "shop": "Huế"}, {"object": "list", "invoices": [], "limit": 10}):
        out = head_of(page, sql="select count(*) from records")
        assert out["rows"] == [[0]], page


@case("5.2-4 V7")
def failures_on_the_way():
    message = json.dumps({"success": False, "message": "hết hạn khoá"}, ensure_ascii=False)
    shop = Shop(list=(lambda args: message, ["page"]))
    assert shop.ask(tool="shop__list", pages=3) == message
    rows = bills(30)

    def third_fails(args):
        page = int(args.get("page", 1))
        return {"success": False, "message": "quá nhanh"} if page == 3 else {"data": rows[page * 10 - 10:page * 10]}
    shop = Shop(list=(third_fails, ["page"]))
    head = shop.data(tool="shop__list", pages=9)["naota_query"]
    assert head["total_records"] == 20 and head["source"]["complete"] is False and "quá nhanh" in head["source"]["note"]

    def explodes(args):
        raise ValueError("mất mạng")
    fails(Shop(list=(explodes, [])).ask(tool="shop__list"), "mất mạng")
    real, dataset_pages.SECONDS_MAX = dataset_pages.SECONDS_MAX, 0.2
    try:
        shop = Shop()

        async def slow(args):
            await asyncio.sleep(0 if not args.get("page") else 5)
            return json.dumps(rows[:10])
        shop.table["shop__list"] = {"name": "shop__list", "conn_id": "c", "schema": {"properties": {"page": {}}}, "call": slow}
        head = shop.data(tool="shop__list", pages=3)["naota_query"]
        assert head["total_records"] == 10 and "too long" in head["source"]["note"]
    finally:
        dataset_pages.SECONDS_MAX = real
    assert real == 240


@case("4 NAOTA_QUERY_MAX_PAGES 10.6")
def page_and_record_ceilings():
    endless = (lambda args: {"data": [{"n": int(args.get("page", 1))}]}, ["page"])
    shop = Shop(list=endless)
    assert shop.data(tool="shop__list", pages=9999)["naota_query"]["source"]["pages_read"] == 200
    for value, wanted in (("7", 7), ("9999", 500), ("0", 1), ("x", 200)):
        shop = Shop(env={"NAOTA_QUERY_MAX_PAGES": value}, list=endless)
        assert shop.data(tool="shop__list", pages=9999)["naota_query"]["source"]["pages_read"] == wanted
    assert (dataset_pages.RECORDS_MAX, dataset_pages.CHARS_MAX) == (250_000, 20_000_000)
    real, dataset_pages.RECORDS_MAX = dataset_pages.RECORDS_MAX, 3
    try:
        head = Shop(list=endless).data(tool="shop__list", pages=9)["naota_query"]
    finally:
        dataset_pages.RECORDS_MAX = real
    assert head["total_records"] == 3 and "Narrow" in head["source"]["note"]


@case("5.2-6 L3-6 L3-7")
def the_dataset_is_kept_for_the_next_question():
    shop = Shop(list=(paged(bills(30)), ["page"]))
    first = shop.data(tool="shop__list", pages=9)["naota_query"]
    calls = len(shop.calls)
    again = shop.data(ref=first["ref"], sql="select count(*), count(note) from records")
    assert again["rows"] == [[30, 0]] and again["naota_query"]["source"] == first["source"] and len(shop.calls) == calls
    assert shop.data(ref=first["ref"])["naota_query"]["source"] == first["source"]
    assert shop.data(ref=first["ref"], path="/data")["naota_query"]["total_records"] == 30
    bare = Shop(key=False, list=(paged(bills(30)), ["page"]))
    out = bare.data(tool="shop__list", pages=9, sql="select count(*) from records")
    assert out["rows"] == [[30]] and out["naota_query"]["ref"] is None and "again" in out["naota_query"]["ref_note"]


@case("10.7")
def datasets_of_earlier_versions_open():
    old = {"naota_dataset": {"source_tool": "shop__list", "pages_read": 4, "records": 2, "complete": False, "fetched_at": "2026-12-20T10:00:00",
                             "reported_total": 9, "note": "stopped early"}, "records": [{"a": 1}, {"a": 5}]}
    shop = Shop()
    ref = shop.keep(old)
    out = shop.data(ref=ref, sql="select sum(a) from records")
    assert out["rows"] == [[6]] and out["naota_query"]["source"]["pages_read"] == 4
    assert out["naota_query"]["source"]["complete"] is False and out["naota_query"]["source"]["note"] == "stopped early"
    assert shop.data(ref=ref)["records"] == old["records"] and shop.told[-1][0] == "shop__list"


@case("5.2-7 L3-9")
def tools_without_a_list():
    page = "Đầu trang\n" + "nội dung dài\n" * 300
    shop = Shop(get_page=(lambda args: page, []), get_doc=(lambda args: {"title": "x", "body": {"text": page, "n": 5}}, []))
    answer = shop.ask(tool="shop__get_page", search="đầu TRANG")
    assert "1: Đầu trang" in answer and "ref=tr_" in answer
    out = shop.data(tool="shop__get_doc")
    assert out["document"]["title"] == "x"
    assert shop.ask(tool="shop__get_doc", path="/body/text", limit=1).endswith("Đầu trang\n")
    assert shop.data(tool="shop__get_doc", path="/body")["document"]["n"] == 5
    fails(shop.ask(tool="shop__get_doc", path="/body/n"), "just 5")
    fails(shop.ask(tool="shop__get_doc", path="/zzz"), "without `path`")


# --- Reading ---

@case("5.3-1 5.3-3 L3-11 10.6")
def records_come_whole_and_in_order():
    rows = [{"id": at, "text": "x" * 200, "empty": ""} for at in range(300)]
    shop = Shop()
    ref = shop.keep({"meta": {"total": 300}, "rows": rows})
    out = shop.data(ref=ref)
    head = out["naota_query"]
    assert out["records"] == rows[:head["returned"]] and head["next_offset"] == head["returned"] and head["total_records"] == 300
    assert head["fields"] == ["id", "text", "empty"] and head["source"]["complete"] is True
    back, offset = [], 0
    while offset is not None:
        out = shop.data(ref=ref, offset=offset, limit=1000, max_chars=30_000)
        back += out["records"]
        offset = out["naota_query"].get("next_offset")
    assert back == rows
    small = shop.keep([{"i": at} for at in range(2000)])
    assert shop.data(ref=small)["naota_query"]["returned"] == 50
    assert shop.data(ref=small, limit=5000, max_chars=30_000)["naota_query"]["returned"] == 1000
    assert 1000 < len(shop.ask(ref=ref, max_chars=99_999)) <= 30_000 and len(shop.ask(ref=ref, max_chars=5)) <= 1000
    assert shop.data(ref=ref, offset=999)["records"] == []


@case("5.3-1 5.3-2 L3-10")
def fields_and_oversized_records():
    shop = Shop()
    big = {"id": 1, "khach": {"ten": "Lan"}, "a.b": 7, "body": {"k%d" % at: "x" * 200 for at in range(90)}}
    ref = shop.keep([big, {"id": 2}])
    out = shop.data(ref=ref)
    assert "fields" in out["naota_query"]["record_too_big"] and "body" in out["records"][0] and out["naota_query"]["next_offset"] == 1
    out = shop.data(ref=ref, fields=["id", "khach.ten", "a.b", "zzz"])
    assert out["records"] == [{"id": 1, "khach.ten": "Lan", "a.b": 7}, {"id": 2}]
    assert out["naota_query"]["unknown_fields"] == ["zzz"] and "khach" in out["naota_query"]["fields"]
    fails(shop.ask(ref=ref, fields=["zzz"]), "zzz", "khach")
    fails(shop.ask(ref=ref, fields="id"), "list")
    fails(shop.ask(ref=ref, fields=[1]), "list")
    fails(shop.ask(ref=ref, offset="two"), "`offset`")
    fails(shop.ask(ref=ref, limit=-1), "`limit`")
    assert shop.data(ref=ref, max_chars="lots")["naota_query"]["total_records"] == 2
    wide = shop.keep([{"column number %d" % at: at for at in range(2000)}])
    shop.data(ref=wide, max_chars=1000)
    shop.data(ref=wide, max_chars=1000, describe=True)


@case("5.5 L3-9 L3-18")
def text_search_and_lines():
    lines = ["dòng %d" % at for at in range(5000)]
    lines[70], lines[71], lines[4000] = "Lỗi KẾT NỐI kho", "sau lỗi", "kết nối lại xong, hết lỗi"
    shop = Shop()
    ref = shop.keep("\n".join(lines))
    answer = shop.ask(ref=ref, search="lỗi kết nối")
    assert "2 lines match" in answer and "71: Lỗi KẾT NỐI kho" in answer and "70- dòng 69" in answer
    assert "showing 2" in answer and "5000 lines" in answer
    answer = shop.ask(ref=ref, search="lỗi zebra")
    assert "PARTIAL" in answer and "sau lỗi" in answer
    assert "no line has" in shop.ask(ref=ref, search="zebra")
    many = shop.ask(ref=ref, search="dòng", limit=3)
    assert "4997 lines match" in many and "offset 3]" in many and "2: dòng 1" in many
    for text in ("\n".join(lines), "một dòng khổng lồ " * 3000):
        ref, back, offset = shop.keep(text), "", 0
        while offset is not None:
            head, _, body = shop.ask(ref=ref, offset=offset, limit=5000, max_chars=30_000).partition("\n")
            back += body
            offset = int(head.split("next offset ")[1][:-1]) if "next offset" in head else None
        assert back == text
    first = shop.ask(ref=ref, max_chars=1000)
    assert "lines 1-" in first and len(first) > 400
    fails(shop.ask(ref=ref, sql="select 1 from records"), "search")
    fails(shop.ask(ref=ref, fields=["a"]), "search")
    listing = shop.keep([{"a": 1}])
    fails(shop.ask(ref=listing, search="x"), "LIKE")
    doc = shop.keep({"long": "x" * 90_000, "b": {"c": 1}})
    assert "90000 chars" in shop.ask(ref=doc) and shop.data(ref=doc)["document"]["b"] == {"c": 1}
    fails(shop.ask(ref=doc, sql="select 1"), "path")


# --- Tables ---

@case("4 bảng V5 V6")
def tables_keep_their_names():
    shop = Shop()
    ref = shop.keep([{"khach": {"ten": "Lan"}, "khach_ten": "x", "mon": [{"sl": 2}], "mon_count": 9}])
    assert shop.sql("select khach_ten, khach_ten_2, mon_count, mon_count_2, _row from records", ref=ref) == [["x", "Lan", 9, 1, 1]]
    ref = shop.keep(bills(9))
    assert shop.sql("select ten, sum(sl) from records_mon group by ten order by 1", ref=ref) == [["phở", 18], ["trà", 9]]
    assert shop.sql("select r.id from records r join records_mon m on m._record = r._row group by 1 limit 1", ref=ref) == [[1]]
    deep = {"a": {"b": {"c": {"d": 1, "e": {"f": 2}}}}, "_id": "k", "Ngày bán": 3, "2x": 4, "$": 5, "l": [], "s": [1, 2], "t": True,
            "huge": 2 ** 70, "L": 6, "y" * 70: 8, "blank": "", "o": {"list": [{"q": 1}]}}
    ref = shop.keep([deep, {}])
    columns = shop.data(ref=ref, sql="select * from records")["columns"]
    for name in ("a_b_c_d", "a_b_c_e", "id", "Ng_y_b_n", "c_2x", "col", "l", "l_count", "s", "s_count", "L_2", "y" * 60, "o_list"):
        assert name in columns, (name, columns)
    row = shop.sql("select a_b_c_d, a_b_c_e, l, l_count, s, s_count, t, huge, typeof(huge), blank, o_list from records", ref=ref)[0]
    assert row == [1, '{"f":2}', None, 0, "[1,2]", 2, 1, str(2 ** 70), "text", "", '[{"q":1}]']
    tables = [table["table"] for table in shop.data(ref=ref, describe=True)["tables"]]
    assert tables == ["records"]
    ref = shop.keep({"n": [1, "a", None]})
    assert shop.sql("select value from records", ref=ref, path="/n") == [[1], ["a"], [None]]


@case("LOI-NOI B1")
def child_tables_clean_the_field_name_first():
    shop = Shop()
    ref = shop.keep([{"_id": [{"x": 1}], "1st": [{"x": 2}], "món ăn": [{"x": 3}], "$": [{"x": 4}], "id": [{"x": 5}] * 2, "d" * 70: [{"x": 6}]}])
    for table, value in (("records_c_1st", 2), ("records_m_n_n", 3), ("records_col", 4), ("records_id", 1), ("records_id_2", 5),
                         ("records_" + "d" * 52, 6)):
        assert shop.sql("select max(x) from " + table, ref=ref) == [[value]], table


@case("LOI-NOI 3.1")
def the_field_met_first_keeps_the_plain_name():
    def ask(rows, statement, answer):
        shop = Shop(list=(lambda args: {"data": rows, "total": len(rows)}, []))
        assert shop.sql(statement, ref=shop.keep(rows)) == answer
        out = shop.data(tool="shop__list", sql=statement)
        assert out["rows"] == answer
        assert shop.sql(statement, ref=out["naota_query"]["ref"]) == answer
    ask([{"_id": "a", "id": 1, "Giá": 5, "Gi": 6}], "select id, id_2, Gi, Gi_2 from records", [["a", 1, 5, 6]])
    ask([{"id": 1, "_id": "a", "ID": 3}], "select id, id_2, id_3 from records", [[1, "a", 3]])
    # Met first counts even when blank there, or blank everywhere.
    ask([{"_id": None, "id": 1}, {"_id": "a", "id": 2}], "select id, id_2 from records", [[None, 1], ["a", 2]])
    ask([{"Giá": None, "Gi": 6}], "select Gi, Gi_2 from records", [[None, 6]])
    # Joined and count names give way wherever they stand, and so does a number the source already uses.
    ask([{"a": {"b": 1}, "m": [7], "_a_b": 2, "a_b": 3, "m_count": 4}],
        "select a_b, a_b_2, a_b_3, m_count, m_count_2 from records", [[2, 3, 1, 4, 1]])
    ask([{"_id": 1, "id": 2, "id_2": 3}], "select id, id_2, id_3 from records", [[1, 3, 2]])
    # Columns of a child table, and names of child tables: met first, not largest first.
    ask([{"mon": [{"_id": 1, "id": 2}]}], "select id, id_2 from records_mon", [[1, 2]])
    ask([{"_mon": [], "mon": [{"x": 1}, {"x": 1}]}, {"_mon": [{"x": 2}]}],
        "select (select max(x) from records_mon), (select max(x) from records_mon_2)", [[2, 1]])
    shop = Shop()
    assert shop.sql("select Gi, Gi_2 from records", ref=shop.keep([["Giá", "Gi"], [5, 6], [7, 8]])) == [[5, 6], [7, 8]]


@case("LOI-NOI B2")
def an_unknown_count_is_null():
    rows = [{"i": 1, "mon": [{"a": 1}, {"a": 2}]}, {"i": 2, "mon": []}, {"i": 3}, {"i": 4, "mon": None}, {"i": 5, "mon": "hết"}]
    shop = Shop(list=(lambda args: {"data": rows, "total": 5}, []))
    question = "select mon_count from records order by i"
    assert shop.sql(question, ref=shop.keep(rows)) == [[2], [0], [None], [None], [None]]
    out = shop.data(tool="shop__list", sql=question)
    assert out["rows"] == [[2], [None], [None], [None], [None]]
    assert shop.sql(question, ref=out["naota_query"]["ref"]) == out["rows"]


@case("LOI-NOI B3")
def blank_text_stays_blank_text():
    rows = [{"i": 1, "ghi_chu": "", "kh": {"ten": ""}, "mon": [{"m": ""}]}, {"i": 2, "ghi_chu": None}, {"i": 3, "ghi_chu": "x"}]
    shop = Shop(list=(lambda args: {"data": rows, "total": 3}, []))
    ref = shop.keep(rows)
    assert shop.sql("select i from records where ghi_chu = ''", ref=ref) == [[1]]
    assert shop.sql("select (select kh_ten from records where i = 1), m from records_mon", ref=ref) == [["", ""]]
    assert shop.sql("select i from records where ghi_chu is null", ref=ref) == [[2]]
    wide = shop.keep([{**{"f%d" % at: at for at in range(302)}, "last": ""}])
    assert shop.sql("select json_extract(_extra, '$.last') from records", ref=wide) == [[""]]
    sheet = shop.keep([["Tên", "Tiền"], ["", 5], ["Lan", 6]])
    assert shop.sql("select T_n is null from records", ref=sheet) == [[1], [0]]
    assert shop.sql("select count(ghi_chu) from records", tool="shop__list") == [[1]]


@case("LOI-NOI B4")
def child_tables_hold_objects_only():
    shop = Shop()
    ref = shop.keep([{"mon": [{"ten": "phở"}, "trà", None, 5]}, {"mon": ["bún", "chả"]}, {"mon": [{"ten": "nem"}], "nhan": ["a"]}])
    assert shop.sql("select _record, ten from records_mon", ref=ref) == [[1, "phở"], [3, "nem"]]
    tables = shop.data(ref=ref, describe=True)["tables"]
    assert [(table["table"], table["columns"]) for table in tables[1:]] == [("records_mon", ["_record", "ten"])]
    assert shop.sql("select mon_count from records", ref=ref) == [[4], [2], [1]]


@case("LOI-NOI A1 đọc tiếp")
def the_path_of_a_shortened_field_opens():
    rows = [{"id": at, "tieu/de": "Bài %d" % at, "than/bai": "câu dài " * 3000} for at in range(10)]
    unit = Shop()
    text = json.dumps({"bai": rows}, ensure_ascii=False)

    async def go():
        with shaping.read_by(shaping.AI):
            return await unit.unit.deliver(text, "t", "c", "", BRAIN)
    got = asyncio.run(go())
    path = json.loads(got.value)["naota_stored_result"]["long_field_path"]
    assert path == "/bai/0/than~1bai" and "câu dài câu dài" in unit.ask(ref=got.ref, path=path)


@case("LOI-NOI C L3-11 max_chars")
def the_smallest_answers_hold_even_the_worst_heads():
    def source(args):
        page = int(args.get("page", 1))
        return {"success": False, "message": "m" * 900} if page == 2 else {
            "total": 250_000, "data": [{"bai": "chữ " * 9000, **{"cot_dai_ten_%03d" % at: "x" * 50 for at in range(400)}}]}
    shop = Shop(list=(source, ["page"]))
    first = shop.data(tool="shop__list", pages=9, max_chars=1000)["naota_query"]
    ask = dict(ref=first["ref"], max_chars=1000)
    shop.data(**ask, fields=["cot_dai_ten_001"] + ["la_%03d" % at for at in range(200)])
    shop.data(**ask, sql="select count(*) from records")
    shop.data(**ask, sql="select bai from records")
    many = ", ".join("1 as c%d" % at for at in range(300))
    fails(shop.ask(**ask, sql="select " + many), "too many")
    fails(shop.ask(**ask, sql="select " + many + " from records where 1 = 0"), "too many")
    text = shop.ask(**ask, path="/0/bai", search="chữ")
    assert "showing 1" in text and "chữ chữ" in text and len(text) <= 1000


@case("10.6 cột bảng con L3-15")
def many_columns_and_children():
    shop = Shop()
    wide = {"f%d" % at: at for at in range(305)}
    ref = shop.keep([wide])
    assert shop.sql("select f299, json_extract(_extra, '$.f304') from records", ref=ref) == [[299, 304]]
    lists = {"l%d" % at: [{"x": 1}] * (at + 1) for at in range(10)}
    ref = shop.keep([lists])
    tables = {table["table"]: table["rows"] for table in shop.data(ref=ref, describe=True)["tables"]}
    assert len(tables) == 9 and tables["records_l9"] == 10 and "records_l1" not in tables
    out = shop.data(ref=shop.keep([wide]), describe=True, max_chars=1000)["tables"][0]
    assert out["rows"] == 1 and out["more_columns"] + len(out["columns"]) == 302


@case("V8 L3-16 L3-17 5.4-9")
def sheets_and_their_header():
    shop = Shop()

    def names(rows):
        ref = shop.keep(rows)
        out = shop.data(ref=ref, sql="select * from records")
        return out["columns"][1:], len(out["rows"]), out["naota_query"]["header_row"]
    assert names([["Ngày", "Tiền"], ["1/12", 500], ["2/12", 700]])[:2] == (["Ng_y", "Ti_n"], 2)
    got = names([["Lan", "Huế"], ["Tú", "Vinh"]])
    assert got[:2] == (["c1", "c2"], 2) and "No header" in got[2]
    assert names([["a", "b"]])[1] == 1                                             # one row
    assert names([["a", "a"], [1, 2]])[0] == ["c1", "c2"]                          # not distinct
    assert names([["a", ""], [1, 2]])[0] == ["c1", "c2"]                           # blank cell
    assert names([["a", "b" * 61], [1, 2]])[0] == ["c1", "c2"] and names([["a", "b" * 60], [1, 2]])[1] == 1
    assert names([["a", "b", "c"], [1, 2, 3, 4, 5]])[0] == ["a", "b", "c", "c4", "c5"]  # exactly 60 %
    assert names([["a", "b"], [1, 2, 3, 4]])[0][0] == "c1"
    assert names([["a", "b"], ["x", 1], ["x", 2], ["x", 3], ["x", "-"], ["x", "?"]])[0] == ["a", "b"]
    assert names([["a", "b"], ["x", 1], ["x", "-"], ["x", "?"]])[0] == ["c1", "c2"]
    ref = shop.keep([["Ngày", "Tiền"], ["1/12", 500], ["2/12", ""]])
    assert shop.sql("select count(*), count(Ti_n) from records", ref=ref) == [[2, 1]]
    out = shop.data(ref=ref, fields=["Tiền"])
    assert out["naota_query"]["total_records"] == 2 and out["records"][0] == {"Tiền": 500}
    ref = shop.keep([[1, 2], [3, 4], {"x": 1}])
    assert shop.sql("select c1 from records", ref=ref)[2] == ['{"x":1}']


# --- SQL ---

@case("5.4-1 L3-12 V4 V9")
def only_one_reading_statement():
    shop = Shop()
    ref = shop.keep([{"a": 1, "ghi_chu": "x;y"}])
    for bad in ("delete from records", "update records set a=2", "insert into records(a) values (1)", "create table t(a)",
                "with x as (select 1) delete from records", "with x as (select 1) insert into records(a) select 1",
                "with x as (select 1) update records set a=3", "pragma query_only=off", "attach 'x.db' as y", "vacuum",
                "select load_extension('x')", "select readfile('/etc/passwd')", "select 1; select 2", "select 1; drop table records",
                "/* select */ delete from records", "", "explain select 1"):
        fails(shop.ask(ref=ref, sql=bad or " "))
    assert shop.sql("select a, count(*) from records", ref=ref) == [[1, 1]]
    fails(shop.ask(ref=ref, sql="delete from records"), "Only reading", "records")
    for good in ("select count(*) from records where ghi_chu like '%;%'", "select count(*) from records -- a;b", "SELECT 1;;  ",
                 "select /* ; */ 1;", "with x as (select a from records) select * from x"):
        assert shop.sql(good, ref=ref) == [[1]], good
    longest = "select length('%s')" % ("x" * 7983)
    assert len(longest) == 8000 and shop.sql(longest, ref=ref) == [[7983]]
    fails(shop.ask(ref=ref, sql=longest + " "), "8000")


@case("5.4-2 L3-12 10.6")
def heavy_statements_are_stopped():
    shop = Shop()
    ref = shop.keep([{"a": 1}])
    assert dataset_sql.SECONDS_MAX == 8
    real, dataset_sql.SECONDS_MAX = dataset_sql.SECONDS_MAX, 1
    million = "with x(s) as (select replace(printf('%1000000d', 1), ' ', 'a'))"
    try:
        for heavy in ("with recursive r(n) as (select 1 union all select n+1 from r) select count(*) from r",
                      million + ", r(n) as (select 1 union all select n+1 from r) select sum(length(upper(s) || n)) from x, r",
                      "with recursive r(s) as (select 'aaaaaaaa' union all select s||s from r) select max(length(s)) from r",
                      "select zeroblob(1000000000)", "select randomblob(1000000000)",
                      "select replace(replace(hex(printf('%900000d', 1)), '2', printf('%900000d', 1)), ' ', printf('%900000d', 1))",
                      million + ", r(n) as (select 1 union all select n+1 from r) select group_concat(s) from x, r"):
            started = time.time()
            fails(shop.ask(ref=ref, sql=heavy))
            assert time.time() - started < 3, heavy
    finally:
        dataset_sql.SECONDS_MAX = real
    assert shop.sql(million + " select length(s), instr(s, substr(s, 1, 400000) || 'b') from x", ref=ref) == [[1_000_000, 0]]


@case("L3-13 5.4-3")
def bare_dates_are_refused():
    shop = Shop()
    ref = shop.keep([{"ngay": "2026-10-05 10:00"}])
    fails(shop.ask(ref=ref, sql="select * from records where ngay = 2026-10-05"), "'2026-10-05'")
    for good in ("select count(*) from records where ngay >= '2026-10-05'", "select count(*) from records where ngay like '%2026-10-05%'",
                 "select count(*) from records -- since 2026-10-05", 'select count(*) as "2026-10-05" from records'):
        assert shop.sql(good, ref=ref) == [[1]]


@case("5.4-4 5.4-5 5.4-6 L3-14 L3-11")
def helpful_answers():
    shop = Shop()
    ref = shop.keep(bills(900))
    fails(shop.ask(ref=ref, sql="select nope from records"), "nope", "records_mon", "khach_ten")
    out = shop.data(ref=ref, sql="select id from records", max_chars=30_000)
    assert len(out["rows"]) == 500 and "500" in out["naota_query"]["cut"]
    out = shop.data(ref=ref, sql="select * from records", max_chars=2000)
    assert 0 < len(out["rows"]) < 500 and "Group" in out["naota_query"]["cut"]
    out = shop.data(ref=ref, sql="select group_concat(khach_ten) from records", max_chars=1000)
    assert "cut" in out["naota_query"]
    assert "check" in shop.data(ref=ref, sql="select id from records where khach_ten = 'LAN'")["naota_query"]
    assert "check" in shop.data(ref=ref, sql="select a.id from records a join records b on a.id = b.id + 9999")["naota_query"]
    assert "check" not in shop.data(ref=shop.keep({"r": []}), path="/r", sql="select * from records")["naota_query"]
    assert "check" not in shop.data(ref=ref, sql="select id from records limit 0")["naota_query"]


@case("10.2 4.4")
def every_answer_is_reported():
    shop = Shop(list=(paged(bills(30)), ["page"]))
    answer = shop.ask(tool="shop__list", pages=9)
    tool, size, args, ref = shop.told[0]
    assert (tool, size, args) == ("shop__list", len(answer), {"tool": "shop__list", "pages": 9}) and ref.startswith("tr_")
    shop.ask(ref=ref, sql="select 1 from records")
    assert shop.told[1][0] == "shop__list" and shop.told[1][3] == ref
    shop.tool._on_answer = lambda *what: 1 / 0
    assert shop.data(ref=ref)["naota_query"]["total_records"] == 30
    line = json.loads(open(shop.unit.sizes.path, encoding="utf-8").readlines()[0])
    assert (line["conn_id"], line["shape"], line["raw_chars"]) == ("naota-query", "query", 0)


# --- Size and time ---

@case("10.5 V1 6")
def a_month_of_pages():
    rows = [{"id": at, "khach": {"ten": "K%d" % at}, "mon": [{"ten": "phở", "sl": 1, "mo_ta": "x" * 400}] * 4, "tien": at} for at in range(2000)]
    shop = Shop(list=(paged(rows), ["page"]))
    started = time.time()
    answer = shop.ask(tool="shop__list", pages=200, sql="select sum(tien), count(*) from records")
    print("     200 pages in %.1fs, answer %d characters" % (time.time() - started, len(answer)))
    assert json.loads(answer)["rows"] == [[sum(range(2000)), 2000]] and len(answer) < 800 and time.time() - started < 120


@case("10.5 5.4-7")
def forty_thousand_records():
    rows = [{"id": at, "khach": {"ten": "Khách %d" % (at % 999), "sdt": "09%08d" % at}, "ghi_chu": "giao buổi sáng " * 4,
             "mon": [{"ten": "món %d" % (at % 50), "sl": at % 5, "gia": 1000}] * 2} for at in range(40_000)]
    text = json.dumps(rows, ensure_ascii=False)
    shop = Shop()
    ref = shop.keep(text)
    del rows
    started = time.time()
    got = shop.sql("select sum(sl * gia), count(*) from records_mon", ref=ref)
    first = time.time() - started
    assert got == [[sum(at % 5 for at in range(40_000)) * 2000, 80_000]] and first < 30
    started = time.time()
    assert shop.sql("select count(distinct khach_ten) from records", ref=ref) == [[999]]
    second = time.time() - started
    tracemalloc.start()
    tables = dataset_sql.Tables(reader.read(text).value)
    peak = tracemalloc.get_traced_memory()[1] + tables.db.execute("select 1").fetchone()[0]
    tracemalloc.stop()
    print("     %.1f MB: first %.1fs, second %.2fs, Python memory x%.1f" % (len(text) / 1e6, first, second, peak / len(text)))
    assert second < 1 and peak < 8 * len(text)


@case("10.5 trần giữ sẵn")
def the_cache_is_bounded_and_expires():
    clock = [0.0]
    cache = dataset_sql.TableCache(lambda: clock[0])
    for at in range(5):
        assert cache.put(at, "v%d" % at, dataset_sql.CACHE_CHARS // 4)
    assert cache.get(0) is None and cache.get(4) == "v4" and not cache.put("big", "x", dataset_sql.CACHE_CHARS + 1)
    clock[0] = dataset_sql.CACHE_SECONDS
    cache._tick()
    assert not cache._items and cache._timer is None


if __name__ == "__main__":
    run()
