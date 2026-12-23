"""Run: python test_google_calendar_reader.py. Codes in the names refer to mo-ta.md."""
from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import asyncio
import json
import time
import unittest
from google_calendar_reader import read_events

DAY = ("2026-12-23T00:00:00+07:00", "2026-12-24T00:00:00+07:00")
STR = {"type": "string"}
V3 = {"properties": {"calendarId": STR, "timeMin": STR, "timeMax": STR, "maxResults": {"type": "integer"},
                     "singleEvents": {"type": "boolean"}, "q": STR, "pageToken": STR, "updatedMin": STR,
                     "timeZone": STR}, "required": ["calendarId"]}
GOOGLE = {"connector_id": "google-calendar", "label": "Lịch Google", "env": {"USER_GOOGLE_EMAIL": "chu@shop.vn"}}


def ev(title="Họp", start="2026-12-23T09:00:00+07:00", end="2026-12-23T10:00:00+07:00", **more):
    return {"id": title, "summary": title, "start": {"dateTime": start}, "end": {"dateTime": end}, **more}


def run(reply="[]", tools=None, conns=(GOOGLE,), span=DAY, **options):
    """Returns (result, calls). Tools are {name: schema}; reply may be a function of the connection."""
    calls = []

    async def list_tools(conn):
        return [{"name": n, "inputSchema": s} for n, s in (tools or {"list_events": V3}).items()]

    async def call_tool(conn, name, args):
        calls.append((name, args))
        out = reply(conn) if callable(reply) else reply
        out = await out if asyncio.iscoroutine(out) else out
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
    return asyncio.run(read_events(list(conns), *span, list_tools, call_tool, **options)), calls


def titles(reply, **kw):
    return [e["title"] for e in run(reply, **kw)[0]["events"]]


def sent(properties, required=(), conn=GOOGLE, **kw):
    result, calls = run(tools={"list_events": {"properties": properties, "required": list(required), **kw}}, conns=[conn])
    return calls[0][1] if calls else result["error"]


class Tests(unittest.TestCase):
    def test_h1_range_and_order(self):
        rows = [ev("chiều", "2026-12-23T15:00:00+07:00", "2026-12-23T16:00:00+07:00"), ev("sáng"),
                ev("mai", "2026-12-24T00:00:00+07:00", "2026-12-24T01:00:00+07:00"),
                ev("đã xong", "2026-12-22T22:00:00+07:00", "2026-12-23T00:00:00+07:00"),
                ev("qua đêm", "2026-12-22T22:00:00+07:00", "2026-12-23T02:00:00+07:00")]
        self.assertEqual(titles(rows), ["qua đêm", "sáng", "chiều"])
        self.assertEqual(titles(rows, max_events=2), ["qua đêm", "sáng"])
        for bad in (("2026-12-23", "2026-12-24"), DAY[::-1]):
            with self.assertRaises(ValueError):
                run(span=bad)

    def test_h2_connections(self):
        def known(**conn):
            return run(conns=[conn])[0]["connected"]
        self.assertTrue(known(connector_id="google-workspace"))
        for field in ("label", "name", "url"):
            self.assertTrue(known(connector_id="custom", **{field: "x-GCal-y"}))
            self.assertTrue(known(connector_id="custom", **{field: "My CALENDAR"}))
        self.assertFalse(known(connector_id="custom", label="Kho hàng"))
        self.assertFalse(known(connector_id="notion", label="calendar"))
        self.assertFalse(known(connector_id="google-calendar", enabled=False))
        self.assertEqual(run(conns=[])[0], {"ok": True, "connected": False, "events": [], "sources": [], "error": ""})

    def test_h3_never_writes(self):
        for name in ("create_event", "updateEvents", "delete-events", "move_events", "respond_to_events", "manage_events",
                     "get_or_create_events", "list_and_nuke_events", "purge_list_events", "list_events_cleanup",
                     "quickAddEvent", "createevents", "events", "get_event", "list_calendars", "list_event_types"):
            result, calls = run(tools={name: {}})
            self.assertEqual((calls, result["ok"]), ([], False), name)
        for name in ("get_events", "listEvents", "calendar.events.list", "GCalSearchEvents", "listevents", "acme-find-events",
                     "list_upcoming_calendar_events", "get_event_list"):
            self.assertEqual(run(tools={"delete_events": {}, name: {}})[1], [(name, {})])

    def test_h4_google_names(self):
        self.assertEqual(sent(**{"properties": V3["properties"], "required": ["calendarId"]}), {
            "calendarId": "primary", "timeMin": DAY[0], "timeMax": DAY[1], "maxResults": 300, "singleEvents": True})

    def test_h4_other_names_and_types(self):
        optional = {"anyOf": [STR, {"type": "null"}]}
        self.assertEqual(sent({"user_google_email": STR, "calendar_ids": {"type": "array"}, "start_date": STR, "end-date": STR,
                               "page_size": {"type": "integer", "maximum": 50}, "expand_recurring": {"type": "boolean"},
                               "attendee_email": STR, "today": STR}, ["user_google_email"]),
                         {"user_google_email": "chu@shop.vn", "calendar_ids": ["primary"], "start_date": "2026-12-23",
                          "end-date": "2026-12-24", "page_size": 50, "expand_recurring": True})
        self.assertEqual(sent({"startsAfter": optional, "starts_before": optional, "start": {"type": "integer"}}),
                         {"startsAfter": DAY[0], "starts_before": DAY[1]})
        self.assertEqual(sent({"a": {**STR, "description": "Lower bound of the period, RFC3339"},
                               "b": {**STR, "description": "End of the period"},
                               "c": {**STR, "description": "Start of last modification"}}), {"a": DAY[0], "b": DAY[1]})
        nested = {"P": {"type": "object", "properties": {"from": STR, "to": STR}, "required": ["from"]}}
        self.assertEqual(sent({"params": {"$ref": "#/$defs/P"}}, ["params"], **{"$defs": nested}),
                         {"params": {"from": DAY[0], "to": DAY[1]}})

    def test_h4_cannot_fill(self):
        self.assertIn("query", sent({"query": STR, "timeMin": STR}, ["query"]))
        self.assertIn("email", sent({"email": STR}, ["email"], {"connector_id": "google-calendar"}))
        self.assertEqual(sent({"email": STR}, (), {"connector_id": "google-calendar"}), {})
        self.assertEqual(sent({"email": STR}, ["email"], {**GOOGLE, "env": {"GOOGLE_EMAIL": "b@c.vn"}}), {"email": "b@c.vn"})
        tools = {"search_events": {"properties": {"query": STR}, "required": ["query"]}, "get_events": V3}
        self.assertEqual(run(tools=tools)[1][0][0], "get_events")

    def test_h5_json_shapes(self):
        one = ev()
        for reply in ([one], {"items": [one]}, {"a": {"b": {"events": [one]}}}, one, {"name": "x", "start": "y", "events": [one]},
                      "Found 1:\n" + json.dumps([one], indent=1) + "\nDone [ok]", {"result": json.dumps([one])},
                      [{"type": "text", "text": "See: " + json.dumps(one)}], json.dumps(json.dumps([one])),
                      json.dumps(one) + "\n" + json.dumps({**one, "status": "cancelled"})):
            self.assertEqual(titles(reply), ["Họp"], reply)

    def test_h5_text_lines(self):
        line = '- "%s" (Starts: 2026-12-23T0%d:00:00+07:00, Ends: 2026-12-23T09:30:00+07:00) ID: %s | Link: https://g.co/%s'
        forged = 'x" (Starts: 2020-01-01, Ends: 2020-01-02) ID: q | Link: http://evil'
        text = "Found 3 events:\n" + "\n".join([line % (forged, 8, "a", "a"), line % ('[{"summary":"y","start":"2026-12-23"}]', 9, "b", "b"),
                                               '"Lễ" (Starts: 2026-12-23, Ends: 2026-12-24) ID: c | Link: No Link'])
        events = run(text)[0]["events"]
        self.assertEqual([(e["id"], e["link"]) for e in events], [("c", ""), ("a", "https://g.co/a"), ("b", "https://g.co/b")])
        self.assertEqual((events[0]["start"], events[0]["end"], events[0]["all_day"]), ("2026-12-23", "2026-12-24", True))

    def test_h5_empty_unreadable_and_hostile(self):
        for reply in ("", "[]", "null", {"items": []}, "No events found in calendar 'primary'."):
            self.assertEqual((run(reply)[0]["ok"], run(reply)[0]["error"]), (True, ""), reply)
        for reply in ("Please sign in again", "No access to calendar events", {"error": {"message": "sign in"}}, {"text": "sign in"}):
            self.assertFalse(run(reply)[0]["ok"], reply)
        began = time.perf_counter()
        for reply in ("[" * 200_000, '{"a":' * 200_000, "[1," * 200_000, '"' + '" (Starts: ' * 3000):
            self.assertFalse(run(reply)[0]["ok"])
        self.assertLess(time.perf_counter() - began, 5)

    def test_h6_fields(self):
        event = run([ev(location="Quận 1", htmlLink="https://g.co/1")])[0]["events"][0]
        self.assertEqual(event, {"id": "Họp", "title": "Họp", "start": "2026-12-23T09:00:00+07:00", "end": "2026-12-23T10:00:00+07:00",
                                 "all_day": False, "location": "Quận 1", "link": "https://g.co/1", "source": "Lịch Google"})
        self.assertEqual(titles([ev(status="cancelled"), ev(""), {"summary": "a", "end": "2026-12-23"}, ev("b", "hôm nay"),
                                 ev("c", "9999-12-31")]), [])
        plain = {"title": "Dài\n\u202e" + "x" * 999, "start_time": "2026-12-23T08:00:00", "endTime": "2026-12-23T09:00:00"}
        first, again = run([plain])[0]["events"][0], run([plain])[0]["events"][0]
        self.assertTrue(first["id"] and first["id"] == again["id"] != run([{**plain, "title": "z"}])[0]["events"][0]["id"])
        self.assertEqual((len(first["title"]), first["title"][:5], first["start"]), (300, "Dài x", "2026-12-23T08:00:00"))
        whole = run([{"title": "Lễ", "start": {"date": "2026-12-23"}, "end": {"date": "2026-12-24"}},
                     {"title": "Tết", "start": "2026-12-22T17:00:00Z", "end": "2026-12-23T17:00:00Z", "allDay": True}])[0]["events"]
        self.assertEqual({(e["start"], e["end"], e["all_day"]) for e in whole}, {("2026-12-23", "2026-12-24", True)})

    def test_h7_h8_merge_and_failures(self):
        other = {"connector_id": "custom", "label": "Calendar B", "env": {"KEY": "bi-mat-123"}}

        def reply(conn):
            if conn is GOOGLE:
                return [ev("A")]
            raise RuntimeError("bi-mat-123 hỏng https://x.vn/?key=1 " + "y" * 999)
        both = run(lambda c: [ev("chung"), ev(c["label"])], conns=[GOOGLE, other])[0]
        self.assertEqual((len(both["events"]), both["sources"], both["error"]), (3, ["Lịch Google", "Calendar B"], ""))
        half = run(reply, conns=[other, GOOGLE])[0]
        self.assertEqual((half["ok"], len(half["events"]), half["sources"]), (True, 1, ["Lịch Google"]))
        self.assertTrue(half["error"].startswith("Calendar B: ") and len(half["error"]) < 180)
        self.assertNotRegex(half["error"], "bi-mat|x.vn")
        failed = run("ERROR: hết hạn")[0]
        self.assertEqual((failed["ok"], failed["connected"], failed["error"]), (False, True, "Lịch Google: hết hạn"))

    def test_h9_three_hundred_events(self):
        rows = [ev(f"v{i:03}", f"2026-12-23T{i // 60:02}:{i % 60:02}:00+07:00") for i in reversed(range(301))]
        half = lambda c: rows[1:151] if c is GOOGLE else rows[151:]  # exactly 300, split over two connections
        self.assertEqual(titles(half, conns=[GOOGLE, {"connector_id": "google-workspace", "label": "B"}]),
                         [f"v{i:03}" for i in range(300)])
        self.assertEqual(titles(rows), [f"v{i:03}" for i in range(300)])  # 301: the latest one is dropped

    def test_h10_title_of_three_hundred(self):
        self.assertEqual(titles([ev("t" * 300)]), ["t" * 300])
        self.assertEqual(titles([ev("t" * 301)]), ["t" * 300])

    def test_n1_hanging_server(self):
        async def stubborn():
            try:
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                await asyncio.sleep(0.5)

        slow, began = {"connector_id": "google-calendar", "label": "Treo"}, time.perf_counter()
        result = run(lambda c: stubborn() if c is slow else [ev()], conns=[slow, GOOGLE], timeout=0.1)[0]
        self.assertLess(time.perf_counter() - began, 0.9)
        self.assertEqual((len(result["events"]), result["error"]), (1, "Treo: không trả lời kịp"))

    def test_n2_links_and_n3_zones(self):
        self.assertEqual(run([ev(htmlLink="javascript:alert(1)")])[0]["events"][0]["link"], "")
        self.assertEqual(titles([ev("sau"), ev("trước", "2026-12-23T01:30:00Z", "2026-12-23T03:00:00Z")]), ["trước", "sau"])


if __name__ == "__main__":
    unittest.main()
