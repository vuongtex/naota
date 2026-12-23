"""Tests for botcake_tools. Run: python tests/run.py botcake_tools (no network needed)."""
from _paths import SERVER  # noqa: F401  (puts server/ on the import path)
import asyncio
import functools
import json
import re
import sys

import botcake_tools as bt

B = "https://botcake.io/api/public_api/v1/pages/123"
CONN = {"page_id": "123", "api_key": "KEY-secret-1"}
# name: (method, url, arguments, body, read_only, required) copied by hand from mo-ta.md section 4
TABLE = {
    "botcake_customers": ("GET", B + "/customer?page=1", {}, None, True, []),
    "botcake_customer": ("GET", B + "/customer/77", {"psid": "77"}, None, True, ["psid"]),
    "botcake_customer_fields_get": ("GET", B + "/customer/77/customer_fields", {"psid": "77"}, None, True, ["psid"]),
    "botcake_customer_fields_set": ("POST", B + "/customer/77/customer_fields",
                                    {"psid": "77", "field_name": "city", "value": "Hue"},
                                    {"field_name": "city", "value": "Hue"}, False, ["psid", "field_name", "value"]),
    "botcake_custom_fields": ("GET", B + "/custom_fields", {}, None, True, []),
    "botcake_tags": ("GET", B + "/get_list_tag", {}, None, True, []),
    "botcake_tag_statistic": ("GET", B + "/get_tag_statistic", {}, None, True, []),
    "botcake_flows": ("GET", B + "/flows", {}, None, True, []),
    "botcake_flow_statistics": ("GET", B + "/flows/f9/statistics", {"flow_id": "f9"}, None, True, ["flow_id"]),
    "botcake_send_flow": ("POST", B + "/flows/send_flow", {"psid": "77", "flow_id": "f9"},
                          {"psid": "77", "flow_id": "f9"}, False, ["psid", "flow_id"]),
    "botcake_keywords": ("GET", B + "/keywords", {}, None, True, []),
    "botcake_sequences": ("GET", B + "/sequences/", {}, None, True, []),
    "botcake_message_templates": ("GET", B + "/message_templates", {}, None, True, []),
}


class Net:
    """Stand-in for the network: records calls, answers with a fixed reply."""

    def __init__(self, status=200, text='{"ok": true}', delay=0, error=None):
        self.status, self.text, self.delay, self.error, self.calls = status, text, delay, error, []

    async def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, body))
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.status, self.text


def run(name, args=None, conn=CONN, net=None, **kw):
    net = net or Net()
    return asyncio.run(bt.call_tool(name, args, conn, send=net, **kw)), net


def tools(**kw):
    return {t["name"]: t for t in asyncio.run(bt.list_tools(**kw))}


def refused(name, args, conn=CONN):
    out, net = run(name, args, conn)
    assert out.startswith("ERROR: ") and net.calls == [], out
    return out


def test_4_every_tool_calls_its_address_with_key_header():
    for name, (method, url, args, body, _ro, _req) in TABLE.items():
        out, net = run(name, args)
        assert net.calls == [(method, url, {"access-token": "KEY-secret-1", "accept": "application/json"}, body)], name
        assert out == '{"ok": true}'


def test_7_1_and_9_3_thirteen_tools_exact_names():
    assert list(tools()) == list(TABLE) == list(bt.TOOL_NAMES) and len(TABLE) == 13


def test_5_1_and_L2_12_descriptions_vietnamese_and_warn_about_real_messages():
    t = tools()
    send = t["botcake_send_flow"]["description"]
    assert "GỬI TIN THẬT tới người thật" in send and "chủ ra lệnh" in send
    assert "chưa được kiểm chứng đầy đủ" in send and "báo lại" in send
    assert "GHI dữ liệu thật" in t["botcake_customer_fields_set"]["description"]
    assert all("không gửi tin" in t[n]["description"] for n in TABLE if TABLE[n][4])
    assert "\u2014" not in json.dumps(asyncio.run(bt.list_tools()), ensure_ascii=False)


def test_L2_12_pick_slot_chooses_text_and_default_is_vietnamese():
    english = lambda vi, en: en
    assert "SENDS A REAL MESSAGE" in tools(pick=english)["botcake_send_flow"]["description"]
    out = asyncio.run(bt.call_tool("nope", None, CONN, pick=english, send=Net()))
    assert out.startswith("ERROR: There is no Botcake tool")
    assert refused("nope", None).startswith("ERROR: Không có công cụ")


def test_L2_1_and_L2_11_listing_needs_no_key_and_no_network():
    assert asyncio.iscoroutinefunction(bt.list_tools) and asyncio.iscoroutinefunction(bt.call_tool)
    assert len(tools()) == 13  # list_tools takes no connection at all
    for conn in ({}, None, {"page_id": "123"}, {"api_key": "k"}, {"page_id": "  ", "api_key": "k"}):
        assert "trang Kết nối" in refused("botcake_tags", {}, conn)
    assert len(tools()) == 13


def test_L2_2_mcp_schema_types_and_required():
    for name, tool in tools().items():
        schema = tool["inputSchema"]
        assert set(tool) >= {"name", "description", "inputSchema"} and schema["type"] == "object"
        assert schema["required"] == TABLE[name][5], name
        for arg, spec in schema["properties"].items():
            assert spec["type"] == ("integer" if arg == "page" else "string")
    assert list(tools()["botcake_customers"]["inputSchema"]["properties"]) == ["page"]


def test_L2_9_read_only_flag_matches_get_and_post():
    for name, row in TABLE.items():
        assert bt.is_read_only(name) is row[4] is (row[0] == "GET")
        assert tools()[name]["annotations"]["readOnlyHint"] is row[4]
    assert sum(bt.is_read_only(n) for n in TABLE) == 11


def test_L2_4_and_9_5_4_json_reply_is_returned_untouched():
    raw = '{"page_name": "Tiệm Bánh Hoà",\n  "tags": [ {"id": 1} ]}\n'
    out, _ = run("botcake_tags", {}, net=Net(text=raw))
    assert out == raw and json.loads(out)["page_name"] == "Tiệm Bánh Hoà"


def test_5_2_escaped_json_comes_back_with_vietnamese_written_directly():
    out, _ = run("botcake_tags", {}, net=Net(text='{"name": "Kh\\u00e1ch s\\u1ec9"}'))
    assert out == '{"name": "Khách sỉ"}'
    out, _ = run("botcake_tags", {}, net=Net(text="not json \\u00e1"))
    assert out == "not json \\u00e1"


def test_L2_5_non_json_passes_through_and_empty_is_said():
    assert run("botcake_flows", net=Net(text="<html>Bảo trì</html>"))[0] == "<html>Bảo trì</html>"
    for empty in ("", "  \n", None):
        out, _ = run("botcake_flows", net=Net(status=204, text=empty))
        assert "rỗng" in out and "204" in out and not out.startswith("ERROR: ")


def test_L2_6_and_9_3_reply_of_8000_whole_and_8001_cut_with_count():
    assert bt.FULL_REPLY_CHARS == 8000
    exact = "[" + "ă" * 7998 + "]"
    assert run("botcake_customers", net=Net(text=exact))[0] == exact
    for raw in ("[" + "7" * 7999 + "]", "x" * 8001, "Chữ thường. " * 1000):  # L2-13: JSON or not
        out, excerpt = shortened(raw)
        assert raw.startswith(excerpt) and out.startswith(excerpt) and len(excerpt) >= 7000


def shortened(raw, fields="", **kw):
    """Run, check size and counts against what is really shown; return (answer, excerpt)."""
    out, _ = run("botcake_customers", net=Net(text=raw), **kw)
    assert len(out) <= 8000 and not out.startswith("ERROR: "), len(out)
    shown, notice = out.rsplit("\n\n[", 1)
    total, cut, left = map(int, re.findall(r"\d+", notice))
    excerpt = shown[len(shown) - cut:]
    assert total == len(raw) and left == total - cut and excerpt in raw, notice
    assert re.match("CHƯA ĐỦ|INCOMPLETE", notice) and "\u2014" not in notice
    return out, excerpt


ROWS = [{"psid": str(10 ** 15 + n), "name": f"Khách {n}", "total": -n} for n in range(900)]
BOXES = {"total": 900, "page": 1, "has_next": True}


def test_L2_13_example_6_shared_fields_survive_wherever_they_stand():
    for tree, want in (
            ({"data": ROWS, **BOXES}, BOXES), ({**BOXES, "data": ROWS}, BOXES),
            ({"data": ROWS, "paging": BOXES}, {"paging": BOXES}),
            ({"result": {"meta": {"p": BOXES}, "rows": ROWS}, "next": "c[\"1"},
             {"result": {"meta": {"p": BOXES}}, "next": "c[\"1"}),
            ({"tags": [1], "mid": None, "data": ROWS, "ratio": 0.5}, {"mid": None, "ratio": 0.5}),
            ({"note": "n" * 280, "data": ROWS}, {"note": "n" * 280})):
        for style in ({}, {"indent": 2}, {"separators": (",", ":")}):
            for pick in (None, lambda vi, en: en):
                out, excerpt = shortened(json.dumps(tree, ensure_ascii=False, **style), pick=pick)
                assert json.loads(out.split("\n")[0]) == want  # names and values
                assert len(excerpt) >= 7000 and re.match(r'"\w+"\s*:\s*\[', excerpt), excerpt[:40]


dump = functools.partial(json.dumps, ensure_ascii=False)


def test_L2_13_long_text_box_is_shortened_and_the_rest_kept():
    out, excerpt = shortened(dump({"about": "d" * 9000, "cursor": "c" * 300, "data": ROWS, **BOXES}))
    first = json.loads(out.split("\n")[0])
    assert first == {"about": "d" * 300 + "...", "cursor": "c" * 300, **BOXES} and len(excerpt) >= 7000
    many = {f"t{n}": "w" * 299 for n in range(60)}  # too many texts: the numbers still survive
    first = json.loads(shortened(dump({**many, "data": ROWS, **BOXES}))[0].split("\n")[0])
    assert set(first) == {*many, *BOXES} and first["total"] == 900
    numbers = {str(n): n for n in range(2000)}  # impossible to keep all: top level wins
    out, _ = shortened(dump({"by_id": numbers, "data": ROWS, **BOXES}))
    assert json.loads(out.split("\n")[0]) == BOXES
    shortened(dump({**numbers, "data": ROWS}))
    assert json.loads(shortened(dump({"by_id": numbers, "total": 7}))[0].split("\n")[0]) == {"total": 7}
    assert '"id": 5' in shortened(dump({"html": "h" * 9000, "data": [{"id": 5}]}))[1]
    shortened('{"a": ' * 5000 + "[]" + "}" * 5000)  # nested too deep to parse


def test_L2_13_and_5_4_cut_inside_the_key_leaks_no_part_of_it():
    key = "QZ" * 20
    for status in (200, 404):
        for before in [*range(255, 305), *range(7700, 8001, 3)]:
            for raw in ("x" * before + key + "y" * 9000,
                        json.dumps({"note": "x" * before + key, "data": ROWS})):
                net = Net(status=status, text=raw)
                out, _ = run("botcake_tags", conn={"page_id": "1", "api_key": key}, net=net)
                assert "QZ" not in out and len(out) <= 8000, before


def test_L2_14_lost_reply_of_a_post_says_unknown_and_never_retry():
    again = re.compile("thử lại|try again|retry", re.I)
    cases = {"botcake_send_flow": (("Chưa rõ tin đã tới khách", "xem lại cuộc chat", "đừng gửi lại ngay"),
                                   ("unknown whether the message", "Check the chat", "do not send it again")),
             "botcake_customer_fields_set": (("Chưa rõ giá trị đã được ghi", "`botcake_customer_fields_get`", "đừng ghi lại"),
                                             ("unknown whether the value", "`botcake_customer_fields_get`", "do not write"))}
    for lost in ({"net": Net(error=OSError("cut"))}, {"net": Net(delay=5), "timeout": 0.02}):
        for lang, pick in enumerate((None, lambda vi, en: en)):
            head = ("ERROR: Botcake không phản hồi", "ERROR: Botcake did not respond")[lang]
            for name, row in TABLE.items():
                out, _ = run(name, row[2], pick=pick, **lost)
                assert out.startswith(head) and bool(again.search(out)) is row[4], out
                assert all(part in out for part in cases.get(name, ((), ()))[lang]), out
    for name in cases:  # Botcake did answer: L2-7 applies
        assert run(name, TABLE[name][2], net=Net(status=500, text="bad"))[0] == "ERROR: Botcake 500: bad"


def test_L2_15_error_words_are_readable_and_300_counts_readable_text():
    out, _ = run("botcake_tags", net=Net(status=404, text='{"message": "Kh\\u00f4ng t\\u00ecm th\\u1ea5y"}'))
    assert out == 'ERROR: Botcake 404: {"message": "Không tìm thấy"}'
    out, _ = run("botcake_tags", net=Net(status=404, text=json.dumps("ô" * 400)))
    assert out == 'ERROR: Botcake 404: "' + "ô" * 299 + "..."


def test_L2_3_and_5_3_error_prefix_exact_and_success_never_has_it():
    assert bt.ERROR_PREFIX == "ERROR: "
    for status in (400, 500):
        assert run("botcake_tags", net=Net(status=status, text="bad"))[0] == f"ERROR: Botcake {status}: bad"
    assert run("botcake_tags", net=Net(status=399, text="fine"))[0] == "fine"
    out, _ = run("botcake_tags", net=Net(text="ERROR: looks like one"))
    assert not out.startswith("ERROR: ") and "ERROR: looks like one" in out


def test_L2_7_and_6_2_and_9_5_3_error_keeps_300_chars_of_botcake_words():
    assert bt.ERROR_QUOTE_CHARS == 300
    out, _ = run("botcake_tags", net=Net(status=401, text='{"message": "Token không hợp lệ"}'))
    assert out == 'ERROR: Botcake 401: {"message": "Token không hợp lệ"}'
    out, _ = run("botcake_tags", net=Net(status=404, text="Không tìm thấy trang"))
    assert out == "ERROR: Botcake 404: Không tìm thấy trang"
    assert run("botcake_tags", net=Net(status=422, text="a" * 300))[0] == "ERROR: Botcake 422: " + "a" * 300
    out, _ = run("botcake_tags", net=Net(status=422, text="a" * 300 + "bbb"))
    assert out == "ERROR: Botcake 422: " + "a" * 300 + "..."
    assert run("botcake_tags", net=Net(status=502, text=""))[0].startswith("ERROR: Botcake 502: (")


def test_5_3_unreachable_says_botcake_did_not_respond():
    out, _ = run("botcake_tags", net=Net(error=OSError("dns KEY-secret-1")))
    assert out.startswith("ERROR: Botcake không phản hồi") and "KEY-secret-1" not in out


def test_5_4_and_9_1_deadline_and_key_never_in_answer():
    assert 20 <= bt.TIMEOUT_SECONDS <= 40  # "about half a minute"
    out, net = run("botcake_tags", net=Net(delay=5), timeout=0.05)
    assert out.startswith("ERROR: Botcake không phản hồi") and len(net.calls) == 1
    for net in (Net(text='{"echo": "KEY-secret-1"}'), Net(status=403, text="bad token KEY-secret-1")):
        assert "KEY-secret-1" not in run("botcake_tags", net=net)[0]


def test_5_3_unknown_tool_and_missing_arguments_do_not_call_out():
    assert "`botcake_delete`" in refused("botcake_delete", {})
    for name, (_m, _u, args, _b, _ro, required) in TABLE.items():
        for key in required:
            for bad in (None, "   "):
                broken = {**args, key: bad}
                if not (key == "value" and bad):  # blank text is a legitimate field value
                    assert f"`{key}`" in refused(name, broken), (name, key)
            assert f"`{key}`" in refused(name, {k: v for k, v in args.items() if k != key})
    assert "`psid`" in refused("botcake_customer", None)


def test_5_5_ids_from_the_ai_cannot_change_the_address():
    out, net = run("botcake_customer", {"psid": "../../other/9?x=1#frag"})
    assert net.calls[0][1] == B + "/customer/..%2F..%2Fother%2F9%3Fx%3D1%23frag"
    _, net = run("botcake_flow_statistics", {"flow_id": "a/b%2Fc d"})
    assert net.calls[0][1] == B + "/flows/a%2Fb%252Fc%20d/statistics"
    for dots in (".", ".."):
        refused("botcake_customer", {"psid": dots})
    _, net = run("botcake_send_flow", {"psid": "7/7", "flow_id": "f?9"})
    assert net.calls[0][1] == B + "/flows/send_flow" and net.calls[0][3] == {"psid": "7/7", "flow_id": "f?9"}


def test_L2_8_and_9_5_5_ids_trimmed_and_page_rules():
    _, net = run("botcake_send_flow", {"psid": " 77\n", "flow_id": "\tf9 "})
    assert net.calls[0][3] == {"psid": "77", "flow_id": "f9"}
    assert run("botcake_customer", {"psid": 77})[1].calls[0][1] == B + "/customer/77"
    for page, want in ((None, 1), ("", 1), ("  ", 1), (0, 1), ("0", 1), (1, 1), ("3", 3), (" 2 ", 2), (2, 2), (2.0, 2)):
        assert run("botcake_customers", {"page": page})[1].calls[0][1] == f"{B}/customer?page={want}", page
    for bad in ("hai", "2x", -1, 1.5, True, [2]):
        assert "`page` phải là số" in refused("botcake_customers", {"page": bad}), bad


def test_L2_10_value_is_sent_exactly_as_given():
    for value in ("42", 42, 4.5, 0, "", False, " hai chữ "):
        _, net = run("botcake_customer_fields_set", {"psid": "77", "field_name": "f", "value": value})
        sent = net.calls[0][3]["value"]
        assert sent == value and type(sent) is type(value), value


def test_6_1_tag_statistic_answers_which_tag_is_largest():
    reply = '{"data": [{"tag": "VIP", "count": 120}, {"tag": "Mới", "count": 45}]}'
    out, net = run("botcake_tag_statistic", net=Net(text=reply))
    assert out == reply and net.calls[0][:2] == ("GET", B + "/get_tag_statistic")


def test_9_4_and_7_1_connection_saved_by_earlier_version_still_works():
    # Hand-built as the connection store kept it: exactly two decrypted fields, nothing else.
    for old in ({"page_id": "104857600123456", "api_key": "abc123def456"},
                {"page_id": 104857600123456, "api_key": "abc123def456"},
                {"page_id": " 104857600123456\n", "api_key": " abc123def456 "}):
        out, net = run("botcake_tags", {}, conn=old)
        assert net.calls[0][1] == "https://botcake.io/api/public_api/v1/pages/104857600123456/get_list_tag"
        assert net.calls[0][2]["access-token"] == "abc123def456" and out == '{"ok": true}'


def test_9_1_concurrent_calls_for_different_pages_do_not_mix():
    async def both():
        nets = [Net(delay=0.02, text='"a"'), Net(text='"b"')]
        conns = [{"page_id": "1", "api_key": "key-one"}, {"page_id": "2", "api_key": "key-two"}]
        outs = await asyncio.gather(*(bt.call_tool("botcake_flows", None, c, send=n) for c, n in zip(conns, nets)))
        return outs, nets
    outs, nets = asyncio.run(both())
    assert outs == ['"a"', '"b"']
    assert [(n.calls[0][1].split("/")[-2], n.calls[0][2]["access-token"]) for n in nets] == [("1", "key-one"), ("2", "key-two")]


def test_8_default_httpx_path_sends_header_and_json_body():
    try:
        import httpx
    except ImportError:
        print("  (skipped: httpx not installed)")
        return
    seen = []

    def handler(request):
        seen.append((request.method, str(request.url), request.headers["access-token"], request.content))
        return httpx.Response(200, json={"success": True})
    real = httpx.AsyncClient
    httpx.AsyncClient = functools.partial(real, transport=httpx.MockTransport(handler))
    try:
        out = asyncio.run(bt.call_tool("botcake_send_flow", {"psid": "77", "flow_id": "f9"}, CONN))
        asyncio.run(bt.call_tool("botcake_customer", {"psid": "a/b"}, CONN))
    finally:
        httpx.AsyncClient = real
    assert json.loads(out) == {"success": True}
    assert seen[0][:3] == ("POST", B + "/flows/send_flow", "KEY-secret-1")
    assert json.loads(seen[0][3]) == {"psid": "77", "flow_id": "f9"}
    assert seen[1][:2] == ("GET", B + "/customer/a%2Fb") and seen[1][3] == b""


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")  # Windows consoles lack Vietnamese
    failed = 0
    cases = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for case_name, case in cases:
        try:
            case()
            print("ok  ", case_name)
        except Exception as problem:  # report every failing case, then exit non-zero
            failed += 1
            print("FAIL", case_name, repr(problem)[:300])
    print(f"{len(cases) - failed}/{len(cases)} passed")
    sys.exit(1 if failed else 0)
