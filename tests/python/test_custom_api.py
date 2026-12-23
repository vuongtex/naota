"""Tests for custom_api: python test_custom_api.py (no network). Codes: 5.2-3 is line 3 of
section 5.2; L2-n 10.4; S-n 10.2; M-n 10.3; E-n examples (7 and 10.7); V-n rows of 10.5."""
import _paths  # noqa: F401  - puts server/ on sys.path
import asyncio
import base64
import json
import sys
import threading
import time

import custom_api as ca

EN = lambda vi, en: en
VI = lambda vi, en: vi
KEY = "kl_9c2e71aa"
BASE = "https://api.kholanh.vn/v2"
FIELDS = {"base_url": BASE, "api_key": KEY}
CASES = []
REQUIRED = (
    [f"4.1-{n}" for n in range(1, 8)] + [f"4.2-{n}" for n in range(1, 5)] + [f"5.1-{n}" for n in range(1, 6)]
    + [f"5.2-{n}" for n in range(1, 4)] + [f"5.3-{n}" for n in range(1, 5)] + [f"10.1-{n}" for n in range(1, 6)]
    + ["5.4-1", "5.5-1", "5.5-2", "5.6-1", "6-1", "6-2", "8-1", "10.6-2"] + [f"L2-{n}" for n in range(1, 29)]
    + [f"S-{n}" for n in range(1, 9)] + [f"M-{n}" for n in range(1, 6)] + [f"E-{n}" for n in range(1, 10)]
    + [f"V-{n}" for n in range(1, 10)]
)


def case(codes):
    def register(fn):
        CASES.append((fn, codes.split()))
        return fn
    return register


def reply(status=200, body=b"", ctype="application/json", **headers):
    if not isinstance(body, bytes):
        body = json.dumps(body).encode()
    names = {k.replace("_", "-"): v for k, v in headers.items()}
    if ctype:
        names["content-type"] = ctype
    return ca.Reply(status, names, body)


class Net:
    """Fake network: records every exchange, answers through a handler."""

    def __init__(self, handler=None):
        self.calls = []
        self.handler = handler or (lambda call: reply(200, {"ok": True}))

    async def __call__(self, method, url, headers, content, timeout, max_bytes):
        call = dict(method=method, url=url, headers=headers, content=content,
                    timeout=timeout, max_bytes=max_bytes)
        self.calls.append(call)
        out = self.handler(call)
        if isinstance(out, Exception):
            raise out
        return out


class Map:
    """Fake API map (M-1 to M-5): records calls and the thread they ran on."""

    def __init__(self, size=3, style="", rows=(), endpoint=None, broken=()):
        self.size, self.style, self.rows, self.endpoint = size, style, list(rows), endpoint
        self.broken, self.calls = broken, []

    def _note(self, name, *args):
        self.calls.append((name, args, threading.get_ident()))
        if name in self.broken:
            raise RuntimeError("map is broken " + KEY)

    def named(self, name):
        return [args for hook, args, _ in self.calls if hook == name]

    def hooks(self):
        def hook(name, result):
            def run(*args):
                self._note(name, *args)
                return result(*args)
            return run
        return ca.SchemaHooks(hook("auth_style", lambda c: self.style), hook("count", lambda c: self.size),
                              hook("search", lambda c, q, n: self.rows[:n]), hook("detail", lambda c, op: self.endpoint),
                              hook("mark", lambda *a: None))


def make(fields=None, cid=None, prefix="", pick=EN, schema=None, code=False, code_limit=3_000_000):
    wiring = ca.Wiring(pick, lambda: code, lambda: code_limit, schema.hooks() if schema else None)
    return ca.CustomApi(wiring), ca.Connection(dict(FIELDS if fields is None else fields), cid, prefix)


def call(tool, args=None, net=None, **kw):
    net = net or Net()
    ca.set_transport(net)
    api, conn = make(**kw)
    return asyncio.run(api.call_tool(tool, args, conn)), net


def tools(**kw):
    net = Net()
    ca.set_transport(net)
    api, conn = make(**kw)
    listed = asyncio.run(api.list_tools(conn))
    assert not net.calls, "listing tools must not touch the network"
    return listed


def fails(fn, *args):
    try:
        fn(*args)
    except ca.CustomApiError as exc:
        return str(exc)
    raise AssertionError("expected CustomApiError")


def refused(out, net, *words):
    assert out.startswith("ERROR: "), out
    assert not net.calls, "a refused call must not reach the network"
    for word in words:
        assert word in out, (word, out)



@case("S-1 L2-7 L2-6 5.1-3 E-5 S-2")
def test_base_address_http_rule_and_origin():
    for raw in (BASE, BASE + "/", "  HTTPS://API.KhoLanh.VN/v2  "):
        assert ca.resolve_base({"base_url": raw}, EN) == (BASE + "/", ("https", "api.kholanh.vn", 443))
    assert ca.resolve_base({"base_url": "https://a.vn"}, EN)[0] == "https://a.vn/"
    assert ca.resolve_base({"base_url": "https://a.vn:8443/x?y=1#z"}, EN) == (
        "https://a.vn:8443/x/", ("https", "a.vn", 8443))
    assert ca.resolve_base({"base_url": "https://u:p@a.vn/x"}, EN)[0] == "https://a.vn/x/"
    for raw in ("", "api.kholanh.vn/v2", "ftp://a.vn", "https://", "https:///v1", "https://a.vn:99999"):
        assert ca.EXAMPLE_BASE in fails(ca.resolve_base, {"base_url": raw}, EN), raw
    assert "Ví dụ" in fails(ca.resolve_base, {}, VI)
    allowed = ("http://10.0.3.7:9000", "http://192.168.1.5", "http://172.16.0.9", "http://127.0.0.1:8080",
               "http://[::1]:3000", "http://localhost", "http://nas", "http://may.localhost",
               "http://kho.local", "http://kho.lan", "http://kho.internal", "http://kho.home.arpa",
               "http://100.64.0.1", "http://[fd00::1]")
    for raw in allowed:
        assert ca.resolve_base({"base_url": raw}, EN)[1][0] == "http", raw
    for raw in ("http://api.kholanh.vn", "http://8.8.8.8", "http://134744072", "http://0x8080808",
                "http://kho.local.vn", "http://[2001:4860:4860::8888]", "http://[::ffff:8.8.8.8]"):
        message = fails(ca.resolve_base, {"base_url": raw}, EN)
        assert "unencrypted" in message and "https://" in message, raw
    assert "không mã hoá" in fails(ca.resolve_base, {"base_url": "http://api.kholanh.vn"}, VI)
    out, net = call("api_request", {"path": "/x"}, fields={"base_url": "http://api.kholanh.vn", "api_key": KEY})
    refused(out, net, "unencrypted")
    out, net = call("api_request", {"path": "/x"}, fields={"base_url": "http://10.0.3.7:9000", "api_key": KEY})
    assert net.calls[0]["url"] == "http://10.0.3.7:9000/x"
    assert ca.origin_of("https://API.Kholanh.VN/v2") == ("https", "api.kholanh.vn", 443)
    assert ca.origin_of("http://a.vn") == ("http", "a.vn", 80)
    assert ca.origin_of("https://a.vn:443/x") == ca.origin_of("HTTPS://A.VN")
    assert ca.origin_of("https://a.vn:8443") == ("https", "a.vn", 8443)
    assert ca.origin_of("https://a.vn") != ca.origin_of("http://a.vn")
    assert ca.origin_of("https://a.vn") != ca.origin_of("https://b.a.vn")
    assert ca.origin_of("https://a.vn:bad") == ("", "", None)


@case("S-3 5.4-1 L2-21 4.1-2 4.1-3 4.1-7")
def test_key_placement():
    def place(style, key=KEY, doc=""):
        return ca.key_placement({"api_key": key, "auth_style": style}, EN, doc)
    assert place("").headers == {"Authorization": "Bearer " + KEY} and place("").params == {}
    assert place("X-API-Key: {key}").headers == {"X-API-Key": KEY}
    assert place("Ten-Header: Token {api_key}").headers == {"Ten-Header": "Token " + KEY}
    assert place("X-Token").headers == {"X-Token": KEY}
    for style, name in (("?api_key={key}", "api_key"), ("ten={key}", "ten"), ("?a.b-c_d[e]={api_key}", "a.b-c_d[e]")):
        found = place(style)
        assert found.params == {name: KEY} and found.headers == {}, style
    basic = place("Authorization: Basic {key}", "ten:matkhau")
    encoded = base64.b64encode(b"ten:matkhau").decode()
    assert basic.headers == {"Authorization": "Basic " + encoded}
    assert basic.secrets == ["ten:matkhau", encoded]
    for style, want in (("X-Cong: Basic {key}", "Basic " + encoded), ("X-Cong: basic {api_key} them", f"basic {encoded} them"),
                        ("Authorization: Basic {key} them", f"Basic {encoded} them"), ("X-Cong: Token {key}", "Token ten:matkhau")):
        assert list(place(style, "ten:matkhau").headers.values()) == [want], style
    assert encoded in place("X-Cong: Basic {key} them", "ten:matkhau").secrets
    assert place("X-Cong: Basic {key} them", "daMaHoa").headers == {"X-Cong": "Basic daMaHoa them"}
    for spaced in ("? ma_truy_cap = {key}", "ma_truy_cap = {key}", "ma_truy_cap= {key}", " ?ma_truy_cap ={key} "):
        assert place(spaced).params == {"ma_truy_cap": KEY}, spaced
    assert place("Authorization: Basic {key}", "daMaHoa").headers == {"Authorization": "Basic daMaHoa"}
    for wrong in ("X-API-Key: abc", "Bearer {key}", "?api key={key}", "X Token", "?api_key="):
        message = fails(place, wrong)
        assert "X-API-Key: {key}" in message and "?api_key={key}" in message, wrong
    assert '"API key"' in fails(ca.key_placement, {"api_key": "  "}, EN)
    assert '"API key" còn trống' in fails(ca.key_placement, {}, VI)
    assert place("", doc="X-Doc: {key}").headers == {"X-Doc": KEY}
    assert place("X-Own: {key}", doc="X-Doc: {key}").headers == {"X-Own": KEY}
    assert place("", doc="nonsense here").headers == {"Authorization": "Bearer " + KEY}


@case("S-4 4.1-4 S-5")
def test_extra_headers_and_secret_values():
    text = "X-Kho: 07\n\n# ghi chu: bo qua\n#X-An: 1\ndong sai\nTen Sai: 1\n: rong\n  X-Vung :  mien nam  \nx-kho: 08\nX-Url: https://a.vn/x"
    assert ca.extra_headers({"extra_headers": text}) == {"X-Vung": "mien nam", "x-kho": "08", "X-Url": "https://a.vn/x"}
    assert ca.extra_headers({}) == {} and ca.extra_headers({"extra_headers": None}) == {}
    fields = {"api_key": "u:pw12", "auth_style": "Authorization: Basic {key}",
              "extra_headers": "X-Kho: 07\nX-Ma: u:pw12\nX-Ten: cuahang"}
    assert ca.secret_values(fields) == ["u:pw12", base64.b64encode(b"u:pw12").decode(), "07", "cuahang"]
    assert ca.secret_values({"api_key": KEY, "auth_style": "sai mau"}) == [KEY]
    assert ca.secret_values({"extra_headers": "X-A: abcd"}) == ["abcd"]
    assert ca.secret_values({"api_key": "a:b"}, "Authorization: Basic {key}")[1] == "YTpi"


@case("S-6 L2-18 V-7 V-8 S-7 5.2-3")
def test_redact_and_header_names():
    assert ca.MASK == "***"
    assert ca.redact("ma abc va abcd", ["abc"]) == "ma abc va abcd"      # 3 characters: kept
    assert ca.redact("ma abc va abcd", ["abcd"]) == "ma abc va ***"      # 4 characters: masked
    secret = "a b/c+d"
    text = "raw a b/c+d pct a%20b%2Fc%2Bd form a+b%2Fc%2Bd"
    assert ca.redact(text, [secret]) == "raw *** pct *** form ***"
    assert ca.redact("khoa-dai-hon va khoa", ["khoa", "khoa-dai-hon"]) == "*** va ***"
    assert ca.redact("khong co gi", [KEY, "", None]) == "khong co gi"
    for good in ("X-API-Key", "x_token", "A1", "!#$%&'*+-.^_`|~"):
        assert ca.is_header_name(good), good
    for bad in ("", "X Key", "X:Key", "Tên", "X\nY", "X(1)", "X/Y", None, 5):
        assert not ca.is_header_name(bad), bad


@case("S-8 L2-13 V-3")
def test_transport_seam():
    net = Net()
    assert ca.set_transport(net) is not net
    got = asyncio.run(ca.send("GET", "https://a.vn/x", headers={"A": "1"}))
    assert got.status == 200 and net.calls[0]["headers"] == {"A": "1"}
    assert net.calls[0]["timeout"] == 60 and net.calls[0]["max_bytes"] == 2 * 1024 * 1024
    assert ca.set_transport(None) is net and ca.set_transport(net) is None



@case("5.1-1 L2-6 E-1 4.1-1 4.2-1 L2-23")
def test_url_under_base():
    out, net = call("api_request", {"path": "/phieu?ngay=2026-12-01"})
    assert net.calls[0]["url"] == BASE + "/phieu?ngay=2026-12-01" and net.calls[0]["method"] == "GET"
    assert net.calls[0]["headers"]["Authorization"] == "Bearer " + KEY
    for base in (BASE, BASE + "/"):
        for path, want in (("", BASE + "/"), ("phieu", BASE + "/phieu"), ("/phieu/7", BASE + "/phieu/7"),
                           ("  /phieu ", BASE + "/phieu"), (BASE + "/phieu", BASE + "/phieu"),
                           ("HTTPS://API.KHOLANH.VN:443/khac?a=1", "https://api.kholanh.vn/khac?a=1")):
            out, net = call("api_request", {"path": path}, fields={"base_url": base, "api_key": KEY})
            assert net.calls[0]["url"] == want, (base, path, net.calls[0]["url"])
    for path in ("//may-khac.example/x", "https://khac.example/v2/phieu", "http://api.kholanh.vn/v2/phieu",
                 "https://api.kholanh.vn:8443/v2", "https://api.kholanh.vn.khac.example/", "https://x@khac.example/"):
        out, net = call("api_request", {"path": path})
        refused(out, net, "never sent to another server")
    out, net = call("api_request", {"path": "@khac.example/x"})
    assert net.calls[0]["url"] == BASE + "/@khac.example/x"
    refused(*call("api_request", {"path": "/a\r\nHost: khac.example"}))
    for args, want in (({}, "/"), ({"path": None}, "/"), ({"path": []}, "/"), ({"path": 12}, "/12"), ({"path": 0}, "/0")):
        assert call("api_request", args)[1].calls[0]["url"] == BASE + want, args
    for path in (["a"], {"a": 1}, True):
        refused(*call("api_request", {"path": path}), "`path`")


def redirecting(steps, final=None):
    """Handler: the n-th exchange answers steps[n], then the final reply."""
    def handler(call_):
        index = handler.seen
        handler.seen += 1
        if index < len(steps):
            status, where = steps[index]
            return reply(status, b"", "", location=where)
        return final or reply(200, {"xong": True})
    handler.seen = 0
    return handler


@case("5.1-2 E-2 L2-8")
def test_redirect_to_other_origin_stops():
    for where in ("https://khac.example/tai-ve", "//khac.example/tai-ve", "http://api.kholanh.vn/v2/x",
                  "https://api.kholanh.vn:444/x"):
        out, net = call("api_request", {"path": "/tai"}, Net(redirecting([(302, where)])))
        data = json.loads(out)
        assert len(net.calls) == 1 and data["status"] == 302, where
        assert data["url"] == BASE + "/tai" and "khac.example" not in data["url"]
        assert data["location"].endswith(where.lstrip("/").split("//")[-1]), data["location"]
    out, net = call("api_request", {"path": "/tai"},
                    Net(redirecting([(302, "https://khac.example/x?k=" + KEY)])))
    assert json.loads(out)["location"] == "https://khac.example/x?k=***"


@case("5.1-2 L2-15 V-4")
def test_redirect_same_origin_followed_up_to_five():
    five = [(302, f"/v2/chang{n}") for n in range(1, 6)]
    out, net = call("api_request", {"path": "/dau", "query": {"trang": 2}}, Net(redirecting(five)))
    data = json.loads(out)
    assert len(net.calls) == 6 and data["status"] == 200 and "location" not in data
    assert data["url"] == BASE + "/chang5" and net.calls[0]["url"] == BASE + "/dau?trang=2"
    for hop in net.calls:
        assert hop["headers"]["Authorization"] == "Bearer " + KEY
    assert all("trang" not in hop["url"] for hop in net.calls[1:])
    six = five + [(302, "/v2/chang6")]
    out, net = call("api_request", {"path": "/dau"}, Net(redirecting(six)))
    data = json.loads(out)
    assert len(net.calls) == 6 and data["status"] == 302   # the sixth redirect is not followed
    assert data["location"] == BASE + "/chang6" and data["url"] == BASE + "/chang5"


@case("L2-15 E-7 M-5 L2-16")
def test_redirect_method_rules():
    def run(method, status, body={"a": 1}, **kw):
        args = {"method": method, "path": "/don", "body": body} if body is not None else {"method": method, "path": "/don"}
        return call("api_request", args, Net(redirecting([(status, "/v2/don/88")])), **kw)
    for method, status in (("POST", 303), ("PUT", 303), ("DELETE", 303), ("POST", 301), ("POST", 302)):
        out, net = run(method, status)
        second = net.calls[1]
        assert (second["method"], second["content"]) == ("GET", None), (method, status)
        assert "Content-Type" not in second["headers"] and second["headers"]["Authorization"]
        assert net.calls[0]["content"] == b'{"a": 1}'
    for method, status in (("POST", 307), ("POST", 308), ("PUT", 301), ("PUT", 302), ("PATCH", 307), ("DELETE", 302)):
        out, net = run(method, status)
        second = net.calls[1]
        assert (second["method"], second["content"]) == (method, b'{"a": 1}'), (method, status)
        assert second["headers"]["Content-Type"] == "application/json"
    out, net = run("HEAD", 303, body=None)
    assert net.calls[1]["method"] == "HEAD"
    schema = Map()
    out, net = run("POST", 303, schema=schema, cid="c1")
    assert net.calls[1]["url"] == BASE + "/don/88" and json.loads(out)["status"] == 200
    assert schema.named("mark") == [("c1", "POST", "/don")]
    fields = dict(FIELDS, auth_style="?api_key={key}")
    out, net = call("api_request", {"path": "/a", "query": {"x": 1}}, fields=fields,
                    net=Net(redirecting([(302, "/v2/b?y=2&api_key=gia")])))
    assert net.calls[0]["url"] == BASE + "/a?x=1&api_key=" + KEY
    assert net.calls[1]["url"] == BASE + "/b?y=2&api_key=" + KEY
    assert json.loads(out)["url"] == BASE + "/b?y=2&api_key=***"


@case("5.1-4 E-3 E-6 V-7 V-8 8-1")
def test_secrets_never_come_back():
    fields = dict(FIELDS, extra_headers="X-Kho: 07\nX-Ma-Cua-Hang: cuahang-112")
    body = {"kho": "07", "khoa": KEY, "loi": f"sai khoa {KEY}!", "cuahang-112": [KEY, 7], "so": 1}
    out, net = call("api_request", {"path": "/loi"}, Net(lambda c: reply(401, body)), fields=fields)
    data = json.loads(out)
    assert data["status"] == 401 and KEY not in out and "cuahang-112" not in out
    assert data["body"] == {"kho": "07", "khoa": "***", "loi": "sai khoa ***!", "***": ["***", 7], "so": 1}
    assert net.calls[0]["headers"]["X-Kho"] == "07"
    fields = dict(FIELDS, extra_headers="X-Ma: 4321")
    out, _ = call("api_request", {"path": "/"}, Net(lambda c: reply(200, {"ma": 4321, "khac": 432})), fields=fields)
    assert json.loads(out)["body"] == {"ma": "***", "khac": 432}
    out, _ = call("api_request", {"path": "/"}, Net(lambda c: reply(500, f"<b>{KEY}</b>".encode(), "text/html")))
    assert json.loads(out)["body"] == "<b>***</b>"
    odd = "k y/1+2"
    fields = {"base_url": BASE, "api_key": odd, "auth_style": "?token={key}"}
    echo = lambda c: reply(200, {"u": c["url"], "pct": "k%20y%2F1%2B2"})
    out, net = call("api_request", {"path": "/x"}, Net(echo), fields=fields)
    assert net.calls[0]["url"] == BASE + "/x?token=k+y%2F1%2B2"
    assert odd not in out and "k+y" not in out and "k%20y" not in out
    assert json.loads(out)["url"] == BASE + "/x?token=***"
    basic = {"base_url": BASE, "api_key": "ten:matkhau", "auth_style": "Authorization: Basic {key}"}
    encoded = base64.b64encode(b"ten:matkhau").decode()
    out, net = call("api_request", {"path": "/x"}, Net(lambda c: reply(200, {"h": c["headers"]["Authorization"]})), fields=basic)
    assert net.calls[0]["headers"]["Authorization"] == "Basic " + encoded
    assert json.loads(out)["body"] == {"h": "Basic ***"}


@case("5.1-5")
def test_owner_side_wins_silently():
    fields = dict(FIELDS, extra_headers="X-Kho: 07\nAccept: application/json")
    args = {"path": "/x", "headers": {"authorization": "Bearer gia", "x-kho": "99", "Accept": "text/csv",
                                      "X-Them": "ok", "Host": "khac.example", "content-length": "1",
                                      "Transfer-Encoding": "chunked", "CONNECTION": "close"}}
    out, net = call("api_request", args, fields=fields)
    assert net.calls[0]["headers"] == {"X-Them": "ok", "X-Kho": "07", "Accept": "application/json",
                                       "Authorization": "Bearer " + KEY}
    assert json.loads(out)["status"] == 200
    fields = dict(FIELDS, auth_style="?api_key={key}")
    out, net = call("api_request", {"path": "/x?api_key=gia1&a=1", "query": {"api_key": "gia2", "b": 2}}, fields=fields)
    assert net.calls[0]["url"] == BASE + "/x?a=1&b=2&api_key=" + KEY
    assert "Authorization" not in net.calls[0]["headers"]
    out, net = call("api_request", {"method": "POST", "path": "/x", "body": {"a": 1}, "headers": {"content-type": "application/vnd.x+json"}})
    assert net.calls[0]["headers"]["content-type"] == "application/vnd.x+json" and "Content-Type" not in net.calls[0]["headers"]



@case("5.2-1 4.2-1")
def test_read_methods_carry_no_body():
    for method in ("GET", "HEAD", "OPTIONS", "get"):
        for body in ({"a": 1}, "x", [1], {}, 0):
            refused(*call("api_request", {"method": method, "path": "/x", "body": body}), method.upper())
        out, net = call("api_request", {"method": method, "path": "/x", "body": None})
        assert net.calls[0]["content"] is None and net.calls[0]["method"] == method.upper()
    assert "Lệnh đọc" in call("api_request", {"path": "/x", "body": "a"}, pick=VI)[0]
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        out, net = call("api_request", {"method": method, "path": "/x", "body": {"a": 1}})
        assert net.calls[0]["method"] == method and net.calls[0]["content"] == b'{"a": 1}'


@case("5.2-2 E-4")
def test_method_override_headers_refused():
    for name in ("X-HTTP-Method-Override", "x-http-method-override", "X-HTTP-Method", "X-Method-Override",
                 "X_HTTP_METHOD_OVERRIDE", "Http-Method-Override"):
        for method in ("GET", "POST"):
            refused(*call("api_request", {"method": method, "path": "/x", "headers": {name: "DELETE"}}), name)


@case("5.2-3 4.2-1 L2-5 10.1-2")
def test_malformed_input_and_method_spelling():
    for headers in ({"X Sai": "1"}, {"": "1"}, {"X-A": "1\r\nX-B: 2"}, {"X-A": "a\nb"}, {"X-A": {"b": 1}},
                    {"X-A": [1]}, "X-A: 1", ["X-A"], 5):
        refused(*call("api_request", {"path": "/x", "headers": headers}))
    for query in ("a=1", ["a"], 3):
        refused(*call("api_request", {"path": "/x", "query": query}), "`query`")
    for method in ("TRACE", "CONNECT", "XOA"):
        refused(*call("api_request", {"method": method, "path": "/x"}), method, "DELETE")
    refused(*call("api_request", {"method": "POST", "path": "/x", "body": "a", "body_format": "xml"}), "body_format")
    for raw, want in (("get", "GET"), (" Post ", "POST"), ("dElEtE", "DELETE"), ("", "GET"), ("  ", "GET"),
                      (None, "GET"), (7, "GET"), (["POST"], "GET")):
        out, net = call("api_request", {"method": raw, "path": "/x"})
        assert net.calls[0]["method"] == want, raw
    out, net = call("api_request", {"path": "/x"})
    assert net.calls[0]["method"] == "GET"


@case("4.2-1")
def test_body_formats_and_nulls():
    def sent(body, fmt=None):
        args = {"method": "POST", "path": "/x", "body": body}
        if fmt:
            args["body_format"] = fmt
        out, net = call("api_request", args)
        return net.calls[0]["content"], net.calls[0]["headers"].get("Content-Type")
    assert sent("chữ nguyên") == ("chữ nguyên".encode(), None)
    assert sent({"a": "ấ"}) == ('{"a": "ấ"}'.encode(), "application/json")
    assert sent([1, 2]) == (b"[1, 2]", "application/json")
    assert sent('{"a":1}', "json") == (b'{"a":1}', "application/json")
    assert sent({"a": 1}, "json") == (b'{"a": 1}', "application/json")
    assert sent("a=1", "raw") == (b"a=1", None)
    assert sent({"a": None, "b": "x y", "c": [1, 2], "d": True}, "form") == (
        b"a=&b=x+y&c=1&c=2&d=true", "application/x-www-form-urlencoded")
    for body in ("a=1", [1], 5):
        refused(*call("api_request", {"method": "POST", "path": "/x", "body": body, "body_format": "form"}), "form")
    out, net = call("api_request", {"path": "/x?c=3", "query": {"a": None, "b": 2, "t": ["x", "y"]}, "headers": {"X-Rong": None}})
    assert net.calls[0]["url"] == BASE + "/x?c=3&a=&b=2&t=x&t=y" and net.calls[0]["headers"]["X-Rong"] == ""
    out, net = call("api_request", {"method": "POST", "path": "/x"})
    assert net.calls[0]["content"] is None and "Content-Type" not in net.calls[0]["headers"]



@case("4.2-3 L2-8 4.2-4")
def test_answer_envelope():
    out, net = call("api_request", {"path": "/phieu"}, Net(lambda c: reply(200, {"n": 1}, "Application/JSON; charset=utf-8")),
                    fields={"base_url": "https://API.KhoLanh.VN/v2", "api_key": KEY})
    assert json.loads(out) == {"status": 200, "host": "api.kholanh.vn", "url": BASE + "/phieu",
                               "content_type": "application/json", "body": {"n": 1}}
    assert out.startswith("{") and out.endswith("}")
    for status in (400, 404, 422, 500, 503):
        out, _ = call("api_request", {"path": "/x"}, Net(lambda c: reply(status, {"error": "sai"})))
        assert not out.startswith("ERROR") and json.loads(out)["status"] == status
        assert json.loads(out)["body"] == {"error": "sai"}


@case("L2-9 L2-10 E-9 5.3-2")
def test_body_kinds():
    def body_of(data, ctype):
        out, _ = call("api_request", {"path": "/x"}, Net(lambda c: reply(200, data, ctype)))
        return json.loads(out)["body"], json.loads(out)["content_type"]
    assert body_of(b'{"a": 1}', "application/json") == ({"a": 1}, "application/json")
    assert body_of(b'  [1, "x"]', "") == ([1, "x"], "")
    assert body_of(b'{"a": 1}', "text/plain") == ({"a": 1}, "text/plain")
    assert body_of(b"{khong phai json", "application/json")[0] == "{khong phai json"
    assert body_of(b"chao", "")[0] == "chao" and body_of(b"12", "text/plain")[0] == "12"
    for ctype in ("text/csv", "application/xml", "application/problem+json", "application/javascript",
                  "application/x-www-form-urlencoded", "image/svg+xml"):
        assert body_of(b"a=1", ctype)[0] == "a=1", ctype
    assert body_of(b"", "application/json")[0] == "" and body_of(b"", "image/png")[0] == ""
    png = b"\x89PNG" + bytes(48209)
    body, kind = body_of(png, "image/png")
    assert kind == "image/png" and "48213 bytes" in body and "binary" in body and "PNG" not in body
    assert "3 bytes" in body_of(b"\x00\x01\x02", "application/octet-stream")[0]
    assert body_of("giá trị".encode("utf-8"), "text/plain")[0] == "giá trị"
    assert body_of("café".encode("latin-1"), "text/plain; charset=ISO-8859-1")[0] == "café"
    assert body_of('{"a": "né"}'.encode("utf-16"), 'application/json; charset="utf-16"')[0] == {"a": "né"}
    assert body_of("giá".encode("utf-8"), "text/plain; charset=khong-co")[0] == "giá"
    out, net = call("api_request", {"method": "HEAD", "path": "/x"}, Net(lambda c: reply(200, b"khong doc", "text/plain")))
    assert net.calls[0]["method"] == "HEAD" and json.loads(out)["body"] == ""


def envelope_overhead(**kw):
    out, _ = call("api_request", {"path": "/x"}, Net(lambda c: reply(200, b"", "text/plain")), **kw)
    return len(out)


@case("5.3-1 L2-11 V-1 V-9 10.1-4 L2-12 V-2")
def test_answer_and_read_limits():
    room = 24_000 - envelope_overhead()
    text = lambda n: Net(lambda c: reply(200, b"x" * n, "text/plain"))
    out, _ = call("api_request", {"path": "/x"}, text(room))
    assert len(out) == 24_000 and json.loads(out)["body"] == "x" * room
    out, _ = call("api_request", {"path": "/x"}, text(room + 1))
    assert out[:24_000].endswith('x"') and "1 more characters" in out[24_000:]
    assert "filter" in out[24_000:] and "page" in out[24_000:]
    out, _ = call("api_request", {"path": "/x"}, text(room + 5_000))
    assert "5000 more characters" in out and len(out) < 24_300
    # A naota_code snippet gets up to the ceiling the wiring gives, not a number of ours.
    for limit in (30_000, 3_000_000):
        room = limit - envelope_overhead(code=True, code_limit=limit)
        out, _ = call("api_request", {"path": "/x"}, text(room), code=True, code_limit=limit)
        assert len(out) == limit and json.loads(out)["body"] == "x" * room
        out, _ = call("api_request", {"path": "/x"}, text(room + 1), code=True, code_limit=limit)
        assert "1 more characters" in out[limit:]
    out, _ = call("api_request", {"path": "/x"}, text(40_000), code=True, code_limit=100)
    assert "more characters" in out[24_000:]   # code never gets less than the model
    def cut(c):
        answer = reply(200, b"x" * 100, "text/plain")
        answer.truncated = True
        return answer
    out, net = call("api_request", {"path": "/x"}, Net(cut))
    assert net.calls[0]["max_bytes"] == 2 * 1024 * 1024
    assert "first 2 MB" in json.loads(out)["note"]
    out, net = call("api_request", {"path": "/x"}, Net(cut), code=True)
    assert net.calls[0]["max_bytes"] == 3 * 1024 * 1024 and "first 3 MB" in json.loads(out)["note"]
    out, _ = call("api_request", {"path": "/x"})
    assert "note" not in json.loads(out)


@case("5.3-3 L2-13 L2-14 L2-22 V-3")
def test_timeout_and_connection_failure():
    for error in (ca.TransportTimeout("read"), asyncio.TimeoutError(), TimeoutError()):
        out, net = call("api_request", {"path": "/x"}, Net(lambda c: error))
        assert out.startswith("ERROR: ") and "60 seconds" in out and net.calls[0]["timeout"] == 60
    out, _ = call("api_request", {"path": "/x"}, Net(lambda c: ca.TransportTimeout()), pick=VI)
    assert out.startswith("ERROR: API không trả lời sau 60 giây")
    boom = ConnectionRefusedError(f"cannot connect with Bearer {KEY} " + "z" * 500)
    out, _ = call("api_request", {"path": "/x"}, Net(lambda c: boom))
    assert out.startswith("ERROR: Could not reach the API (ConnectionRefusedError): cannot connect with Bearer ***")
    assert KEY not in out and out.count("z") == 300 - len("cannot connect with Bearer *** ")
    out, _ = call("api_request", {"path": "/x"}, Net(lambda c: boom), pick=VI)
    assert out.startswith("ERROR: Không nối được tới API (ConnectionRefusedError)") and KEY not in out


@case("5.3-4 L2-16 M-5 6-1")
def test_success_is_reported_to_the_api_map():
    main = threading.get_ident()

    def marks(args, status=200, cid="c9", fields=None, **kw):
        schema = Map(**kw)
        out, _ = call("api_request", args, Net(lambda c: reply(status, {"ok": 1})), schema=schema, cid=cid, fields=fields)
        assert json.loads(out)["status"] == status
        assert all(thread != main for _, _, thread in schema.calls)   # never on the shared loop
        return schema.named("mark")
    assert marks({"path": "/phieu/7?trang=2", "query": {"a": 1}}) == [("c9", "GET", "/phieu/7")]
    assert marks({"method": "post", "path": BASE + "/don", "body": {}}) == [("c9", "POST", "/don")]
    assert marks({"path": ""}) == [("c9", "GET", "/")]
    assert marks({"path": "/x"}, status=299) == [("c9", "GET", "/x")]
    for asked in ("https://api.kholanh.vn/bao-cao", "HTTPS://u:p@API.KhoLanh.vn:443/bao-cao?a=1#b"):
        assert marks({"path": asked}) == [("c9", "GET", "https://api.kholanh.vn/bao-cao")], asked
    assert marks({"path": "https://api.kholanh.vn/v20/x"}) == [("c9", "GET", "https://api.kholanh.vn/v20/x")]
    assert marks({"path": BASE}) == [("c9", "GET", "/")]
    assert marks({"path": "http://NAS:9000/khac"}, fields={"base_url": "http://nas:9000/v2", "api_key": KEY}) == [
        ("c9", "GET", "http://nas:9000/khac")]
    assert marks({"path": "https://api.kholanh.vn/bao-cao"}, status=404) == []
    for status in (199, 300, 400, 404, 500):
        assert marks({"path": "/x"}, status=status) == [], status
    assert marks({"path": "/x"}, cid=None) == [] and marks({"path": "/x"}, cid="") == []
    assert marks({"path": "/x"}, broken=("mark",)) == [("c9", "GET", "/x")]   # failure is swallowed


@case("5.4-1 L2-17 M-1 4.1-3")
def test_key_style_source():
    def headers(style="", doc="", cid="c1", **kw):
        schema = Map(style=doc, **kw)
        out, net = call("api_request", {"path": "/x"}, fields=dict(FIELDS, auth_style=style), schema=schema, cid=cid)
        return net.calls[0]["headers"], schema.named("auth_style"), out
    assert headers(doc="X-Doc: {key}")[:2] == ({"X-Doc": KEY}, [("c1",)])
    assert headers(style="X-Own: {key}", doc="X-Doc: {key}")[:2] == ({"X-Own": KEY}, [])   # owner first, map not asked
    assert headers(doc="X-Doc: {key}", cid=None)[:2] == ({"Authorization": "Bearer " + KEY}, [])
    assert headers(doc="")[0] == {"Authorization": "Bearer " + KEY}
    assert headers(doc="X-Doc: {key}", broken=("auth_style",))[0] == {"Authorization": "Bearer " + KEY}
    assert headers(doc=None)[0] == {"Authorization": "Bearer " + KEY}
    out, net = call("api_request", {"path": "/x"}, fields=dict(FIELDS, auth_style="sai mau"), pick=VI)
    refused(out, net, "X-API-Key: {key}", "?api_key={key}")
    echo = Net(lambda c: reply(200, {"h": c["headers"]["Authorization"]}))
    out, _ = call("api_request", {"path": "/x"}, echo, fields={"base_url": BASE, "api_key": "ten:mk12"},
                  schema=Map(style="Authorization: Basic {key}"), cid="c1")
    assert json.loads(out)["body"] == {"h": "Basic ***"}


@case("L2-7 L2-22")
def test_missing_key_or_base():
    refused(*call("api_request", {"path": "/x"}, fields={"base_url": BASE}), '"API key"')
    refused(*call("api_request", {"path": "/x"}, fields={"base_url": BASE, "api_key": ""}, pick=VI), 'Ô "API key" còn trống')
    for base in ("", "kholanh.vn", "ftp://kholanh.vn"):
        refused(*call("api_request", {"path": "/x"}, fields={"base_url": base, "api_key": KEY}), "https://api.example.com/v1")
    out, _ = call("api_request", {"path": "/x"}, fields={"api_key": KEY}, pick=VI)
    assert out.startswith('ERROR: Ô "Địa chỉ gốc (base URL) của API"') and out[:7] == "ERROR: "



ROWS = [{"op": f"GET /phieu/{n}", "summary": f"Phieu {n}", "required": ["id", "body"], "source": "openapi",
         "verified": n == 0} for n in range(40)]


@case("5.5-1 4.2-2 L2-19 M-2 M-3 V-5 6-1")
def test_search_results_and_limit():
    main = threading.get_ident()
    for args in ({}, None, {"query": "  ", "detail": ""}, {"query": 5}, {"limit": 3}):
        out, _ = call("api_search", args, schema=Map(rows=ROWS), cid="c1")
        assert out.startswith("ERROR: ") and "`query`" in out and "`detail`" in out
    for raw, want in ((None, 10), ("nhieu", 10), (True, 10), ([3], 10), (1, 1), (0, 1), (-5, 1), (30, 30),
                      (31, 30), (999, 30), (7.9, 7), ("5", 5)):
        schema = Map(rows=ROWS)
        out, net = call("api_search", {"query": " phieu ", "limit": raw}, schema=schema, cid="c1")
        assert schema.named("search") == [("c1", "phieu", want)], raw
        assert json.loads(out) == {"results": ROWS[:want]} and not net.calls
        assert all(thread != main for _, _, thread in schema.calls)
    out, _ = call("api_search", {"query": "phieu"}, schema=Map(rows=ROWS), cid="c1")
    assert set(json.loads(out)["results"][0]) == {"op", "summary", "required", "source", "verified"}
    out, _ = call("api_search", {"query": "khong co"}, schema=Map(rows=[]), cid="c1")
    data = json.loads(out)
    assert data["results"] == [] and "English" in data["note"] and "other words" in data["note"]
    out, _ = call("api_search", {"query": "x"}, schema=Map(broken=("search",)), cid="c1")
    assert out.startswith("ERROR: ") and "RuntimeError" in out and KEY not in out


@case("5.5-1 L2-19 M-4 L2-3 5.5-2 E-8 M-2 L2-22")
def test_search_detail_and_missing_map():
    endpoint = {"method": "GET", "path": "/phieu/{id}", "operation_id": "xemPhieu", "summary": "Xem",
                "tags": ["phieu"], "params": [{"name": "id", "in": "path", "required": True}], "body": None,
                "source": "openapi", "verified": True}
    schema = Map(endpoint=endpoint)
    out, _ = call("api_search", {"detail": " get   /phieu/{id} ", "query": "bo qua"}, schema=schema, cid="c1")
    assert json.loads(out) == {"endpoint": endpoint} and schema.named("detail") == [("c1", "GET /phieu/{id}")]
    assert not schema.named("search")
    for asked, want in (("/phieu/12", "GET /phieu/12"), ("post /phieu/12", "POST /phieu/12"),
                        ("https://api.kholanh.vn/bao-cao", "GET https://api.kholanh.vn/bao-cao")):
        schema = Map(endpoint=endpoint)
        call("api_search", {"detail": asked}, schema=schema, cid="c1")
        assert schema.named("detail") == [("c1", want)], asked
    for prefix, name in (("kho", "kho__api_search"), ("", "api_search")):
        out, _ = call("api_search", {"detail": "DELETE /khong-co"}, schema=Map(endpoint=None), cid="c1", prefix=prefix)
        assert out.startswith("ERROR: ") and "DELETE /khong-co" in out and f"with {name}." in out
    out, _ = call("api_search", {"detail": "GET /x"}, schema=Map(endpoint=None), cid="c1", pick=VI)
    assert out.startswith("ERROR: Sơ đồ API không có lệnh")
    docs = dict(FIELDS, docs_url="https://tailieu.kholanh.vn")
    for kw in (dict(schema=Map(size=None), cid="c1"), dict(schema=Map(size=0), cid="c1"), dict(schema=Map(), cid=None),
               dict(schema=None, cid="c1"), dict(schema=Map(broken=("count",)), cid="c1")):
        out, _ = call("api_search", {"query": "phieu"}, fields=docs, prefix="kho", pick=VI, **kw)
        assert not out.startswith("ERROR") and "https://tailieu.kholanh.vn" in out
        assert "web tool" in out and "kho__api_request" in out and "no API map" in out   # English even for a Vietnamese owner
        out, _ = call("api_search", {"detail": "GET /x"}, **kw)
        assert not out.startswith("ERROR") and "refresh the API map" in out and "Connections page" in out


@case("L2-19 5.1-4 5.3-1 V-1")
def test_search_answers_are_masked_and_cut():
    rows = [{"op": "GET /a", "summary": f"dung khoa {KEY}", "required": [], "source": "docs", "verified": False}]
    out, _ = call("api_search", {"query": "a"}, schema=Map(rows=rows), cid="c1")
    assert KEY not in out and json.loads(out)["results"][0]["summary"] == "dung khoa ***"
    out, _ = call("api_search", {"detail": "GET /a"}, schema=Map(endpoint={"summary": "s" * 30_000}), cid="c1")
    assert out[:24_000].endswith("s") and "more characters" in out[24_000:]
    out, _ = call("api_search", {"detail": "GET /a"}, schema=Map(endpoint={"summary": "s" * 30_000}), cid="c1", code=True)
    assert len(json.loads(out)["endpoint"]["summary"]) == 30_000
    out, _ = call("api_search", {"query": "a"}, fields=dict(FIELDS, docs_url="https://d.vn/?k=" + KEY))
    assert KEY not in out and "https://d.vn/?k=***" in out



@case("L2-1 L2-2 10.1-1")
def test_tool_list_shape():
    for fields in (FIELDS, {}, {"base_url": "sai", "auth_style": "sai mau"}):
        listed = tools(fields=fields)
        assert [t["name"] for t in listed] == ["api_request", "api_search"]
        assert all(set(t) == {"name", "description", "inputSchema"} and t["description"] for t in listed)
    request, search = (t["inputSchema"] for t in tools())
    assert request["type"] == "object" and request["required"] == ["path"]
    assert request["properties"]["method"]["enum"] == ["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"]
    assert request["properties"]["body_format"]["enum"] == ["json", "form", "raw"]
    assert set(request["properties"]) == {"method", "path", "query", "body", "body_format", "headers"}
    assert set(search["properties"]) == {"query", "limit", "detail"} and not search.get("required")
    assert asyncio.iscoroutinefunction(ca.CustomApi.list_tools) and asyncio.iscoroutinefunction(ca.CustomApi.call_tool)


@case("5.6-1 L2-3 L2-4 L2-22 V-5 V-6 4.1-5 4.1-6")
def test_descriptions_teach_the_model():
    fields = dict(FIELDS, docs_url="https://tailieu.kholanh.vn", notes=f"Kho lanh mien Nam. Khoa la {KEY}.",
                  extra_headers="X-Ma-Cua-Hang: cuahang-112")
    request, search = (t["description"] for t in tools(fields=fields, prefix="kho", pick=VI, schema=Map(size=412), cid="c1"))
    for word in (BASE + "/", "attached automatically", "never ask", "POST, PUT, PATCH and DELETE change real data",
                 'need the "Can do everything" permission level', "kho__api_search", "https://tailieu.kholanh.vn", "Kho lanh mien Nam"):
        assert word in request, word
    assert "default 10" in search and "maximum 30" in search and "kho__api_request" in search and "412 endpoints" in search
    assert KEY not in json.dumps(tools(fields=fields)) and "cuahang-112" not in json.dumps(tools(fields=fields))
    plain = tools(fields=fields)
    assert "Find the right endpoint first with api_search." in plain[0]["description"] and "__" not in plain[0]["description"]
    assert "no API map" in plain[1]["description"]
    for size, shown, cut in ((1500, 1500, False), (1501, 1500, True)):
        text = tools(fields=dict(FIELDS, notes="~" * size))[0]["description"]
        assert text.count("~") == shown and ("[...]" in text) == cut
    assert "documentation" not in tools()[0]["description"] and "notes" not in tools()[0]["description"]



@case("L2-23 L2-24 4.2-1")
def test_empty_arguments_mean_absent():
    for blank in ("", " ", [], {}, None):
        out, net = call("api_request", {"path": "/x", "query": blank, "headers": blank, "body_format": blank, "body": ""})
        assert net.calls[0]["url"] == BASE + "/x" and net.calls[0]["headers"] == {"Authorization": "Bearer " + KEY}, blank
    for method in ("GET", "POST", "DELETE"):
        for body in ("", None):
            out, net = call("api_request", {"method": method, "path": "/x", "body": body})
            assert net.calls[0]["content"] is None and "Content-Type" not in net.calls[0]["headers"]
    for fmt in ("", "json"):
        for body, raw in (([], b"[]"), ({}, b"{}")):
            out, net = call("api_request", {"method": "POST", "path": "/x", "body": body, "body_format": fmt})
            assert net.calls[0]["content"] == raw and net.calls[0]["headers"]["Content-Type"] == "application/json"
    for body in ("", [], {}, None):   # a form action with nothing to send
        out, net = call("api_request", {"method": "POST", "path": "/phieu/9/duyet", "body": body, "body_format": "form"})
        assert net.calls[0]["content"] is None and "Content-Type" not in net.calls[0]["headers"], body
    out, net = call("api_request", {"method": "POST", "path": "/phieu/9/duyet", "body_format": "form"})
    assert net.calls[0]["content"] is None and json.loads(out)["status"] == 200


def cookie_hops(*steps, fields=None, args=None):
    """Each step is (where to go next, Set-Cookie lines). Returns the Cookie header of every hop."""
    left = list(steps)

    def handler(_call):
        if not left:
            return reply(200, {"xong": 1})
        where, lines = left.pop(0)
        answer = reply(302, b"", "", location=where)
        answer.set_cookies = lines
        return answer
    out, net = call("api_request", args or {"path": "/a/dau"}, Net(handler), fields=fields)
    assert json.loads(out)["status"] == 200, out
    return [hop["headers"].get("Cookie") for hop in net.calls], out


@case("L2-25 S-8")
def test_cookies_follow_one_redirect_chain():
    def gate(c):   # sends the caller back to the same address until it shows the cookie
        if "phien=p1" in c["headers"].get("Cookie", ""):
            return reply(200, {"phien": "p1-cua-dich-vu"})
        return ca.Reply(302, {"location": c["url"]}, set_cookies=["phien=p1; HttpOnly"])
    for _ in range(2):   # the second call starts with no cookie again
        out, net = call("api_request", {"path": "/x"}, Net(gate))
        assert [c["headers"].get("Cookie") for c in net.calls] == [None, "phien=p1"]
        assert json.loads(out)["body"] == {"phien": "p1-cua-dich-vu"} and "HttpOnly" not in out
    late, past = "Fri, 31 Dec 2100 00:00:00 GMT", "Thu, 01 Jan 1970 00:00:00 GMT"
    seen, _ = cookie_hops(("/v2/a/b", [f"a=1; Expires={late}; Path=/", f"b=2; expires={late}", "c==x=; Max-Age=60"]))
    assert seen[1] == "b=2; c==x=; a=1"   # deeper path first
    for gone in (f"a=; Expires={past}", "a=; Max-Age=0", f"a=; Max-Age=-1; Expires={late}", "a=; Expires=Mon, 01-Jan-1601 00:00:00 GMT"):
        seen, _ = cookie_hops(("/v2/a/b", ["a=1", "b=2"]), ("/v2/a/c", [gone]))
        assert seen == [None, "a=1; b=2", "b=2"], gone
    seen, _ = cookie_hops(("/v2/a", ["sau=1", "goc=1; Path=/v2/a", "xien=1; Path=/v2/a/", "khac=1; Path=/v3", "tat=1; Path=/"]),
                          ("/v2/ab", []), ("/v2/a/x/y", []))
    assert seen[1:] == ["sau=1; goc=1; tat=1", "tat=1", "xien=1; sau=1; goc=1; tat=1"]


@case("L2-25 5.1-5")
def test_cookie_owner_part_domain_and_secure():
    owner = dict(FIELDS, extra_headers="cookie: kho=07; phien=cua-chu;")

    def sent(lines, fields):
        seen = []

        def handler(c):
            seen.append({k.lower(): v for k, v in c["headers"].items()}.get("cookie"))
            return reply(200) if len(seen) > 1 else ca.Reply(302, {"location": c["url"]}, set_cookies=lines)
        call("api_request", {"path": "/x"}, Net(handler), fields=fields)
        return seen
    assert sent(["phien=moi", "them=1"], owner) == ["kho=07; phien=cua-chu;", "kho=07; phien=cua-chu; them=1"]
    assert sent([], owner)[1] == "kho=07; phien=cua-chu;"
    assert sent(["a=1; Domain=kholanh.vn", "b=1; Domain=.API.kholanh.vn", "c=1; Domain=khac.vn", "d=1; Domain=anh.vn", "hong", "=1"],
                FIELDS)[1] == "a=1; b=1"
    assert sent(["a=1; Secure"], FIELDS)[1] == "a=1"
    nas = {"base_url": "http://nas:9000", "api_key": KEY}
    assert sent(["a=1; Secure", "b=1; Domain=nas", "c=1; Expires=khong ro"], nas)[1] == "b=1; c=1"


@case("L2-27 S-1 S-2 S-3 S-5 4.1-1")
def test_login_inside_the_base_address():
    pair = lambda text: base64.b64encode(text.encode()).decode()
    fields = {"base_url": "https://quan%40ly:mat%3Akhau%40@API.kholanh.vn/v2", "api_key": KEY}
    basic = pair("quan@ly:mat:khau@")
    assert ca.resolve_base(fields, EN) == (BASE + "/", ("https", "api.kholanh.vn", 443))
    assert ca.origin_of(fields["base_url"]) == ca.origin_of(BASE)
    placed = ca.key_placement(fields, EN)
    assert placed.headers == {"Authorization": "Basic " + basic} and placed.secrets == [KEY, "mat:khau@", basic]
    assert set(ca.secret_values(fields)) == {KEY, "mat:khau@", basic}
    assert set(ca.secret_values({"base_url": fields["base_url"]})) == {"mat:khau@", basic}   # key still missing
    assert ca.key_placement(dict(fields, base_url="https://quanly@a.vn"), EN).headers["Authorization"] == "Basic " + pair("quanly:")
    for style, header, url in (("Authorization: Token {key}", {}, BASE + "/x"), ("X-Token", {"X-Token": KEY}, BASE + "/x"),
                               ("?k={key}", {}, BASE + "/x?k=" + KEY)):
        full = dict(fields, auth_style=style, extra_headers="authorization: Bearer cua-chu")
        net = Net(lambda c: ca.Reply(307, {"location": "/v2/x"}) if len(net.calls) == 1 else
                  reply(200, {"h": c["headers"]["Authorization"], "p": "mat:khau@"}))
        out, _ = call("api_request", {"path": "/x", "headers": {"AUTHORIZATION": "gia"}}, net, fields=full)
        assert len(net.calls) == 2
        for hop in net.calls:
            assert hop["headers"] == {**header, "Authorization": "Basic " + basic} and hop["url"] == url, style
        assert json.loads(out)["body"] == {"h": "Basic ***", "p": "***"} and "quan" not in out
    refused(*call("api_request", {"path": "/x"}, fields={"base_url": fields["base_url"]}), '"API key"')
    out, _ = call("api_request", {"path": "/x"}, Net(lambda c: OSError("khong toi " + c["url"])), fields=fields)
    assert out.startswith("ERROR: ") and "quan" not in out and "khau" not in out
    for base in (fields["base_url"], "ftp://quanly:mk@kholanh.vn", "http://quanly:mk@kholanh.vn"):
        shown = json.dumps(tools(fields=dict(fields, base_url=base)))
        assert "quan" not in shown and "mk@" not in shown and "khau" not in shown, base


@case("L2-28 L2-18 S-6")
def test_json_escaped_secrets_are_masked():
    for text in ("kl\\/9c", "kl\\u002f9c", "kl\\u002F9c", "kl/9c", "\\u006bl\\/9\\u0063", "k\\u006C/\\u0039c",
                 "\\u006b\\u006c\\u002f\\u0039\\u0063"):
        assert ca.redact(f'{{"k": "{text}", "n": "a\\/b', ["kl/9c"]) == '{"k": "***", "n": "a\\/b', text
    odd = 'a"b\\c\td\u1ea1\U0001f511'
    for text in (odd, json.dumps(odd)[1:-1], json.dumps(odd, ensure_ascii=False)[1:-1]):
        assert ca.redact(text, [odd]) == "***", text
    assert ca.redact("x khoa\\/dai khoa", ["khoa", "khoa/dai"]) == "x *** ***"   # no tail left behind
    assert ca.redact("k?a\\u002Bb%2Fc", ["a b/c"]) == "k?***"   # form-encoded, then JSON-escaped
    assert ca.redact("a\\/b kl\\/9d", ["a/b", "kl/9c"]) == "a\\/b kl\\/9d"   # too short, or another value
    fields = {"base_url": BASE, "api_key": "kl/9c"}
    cut = reply(200, b'[{"k": "kl\\/9c"}, {"k": "kl\\u002f9c"}, {"k')
    cut.truncated = True
    out, _ = call("api_request", {"path": "/x"}, Net(lambda c: cut), fields=fields)
    assert json.loads(out)["body"] == '[{"k": "***"}, {"k": "***"}, {"k'
    big = '{"url": "https:\\/\\/a.vn", "k": "kl\\/9c"}, ' * (3 * 1024 * 1024 // 41)
    start = time.perf_counter()
    assert "9c" not in ca.redact(big, ["kl/9c", "cuahang-112"])
    assert time.perf_counter() - start < 1


@case("L2-26 L2-22 L2-7")
def test_messages_use_the_names_on_screen():
    bad = ({"api_key": KEY}, {"base_url": "http://a.vn", "api_key": KEY}, {"base_url": BASE}, dict(FIELDS, auth_style="sai mau"))
    vi, en = ([call("api_request", {"path": "/x"}, fields=f, pick=p)[0] for f in bad] for p in (VI, EN))
    vi.append(call("api_request", {"path": "https://khac.example/"}, pick=VI)[0])
    assert "Địa chỉ gốc (base URL) của API" in vi[0] and "API key" in vi[2] and "Cách gửi key" in vi[3]
    assert "Base URL of the API" in en[0] and "API key" in en[2] and "Key format" in en[3]
    assert "key sẽ đi không mã hoá" in vi[1] and "Key không được gửi" in vi[4]
    for text in vi + en:
        assert text.startswith("ERROR: ") and "khoá" not in text.lower() and "auth_style" not in text and "base_url" not in text


@case("L2-20 10.1-2 L2-22 10.1-3 L2-6 L2-8")
def test_unknown_tool_names_and_check_button():
    for name in ("api_delete", "", None, "kho__api_request"):
        refused(*call(name, {"path": "/x"}), "api_request")
    assert call("api_xoa", None, pick=VI)[0].startswith("ERROR: Không có công cụ")
    out, net = call("kho__api_request", {"path": "/x"}, prefix="kho")
    assert len(net.calls) == 1 and json.loads(out)["status"] == 200
    assert isinstance(call("api_request", None)[0], str)   # arguments may be None: the base address is called
    schema = Map()
    out, net = call("api_request", {"method": "GET", "path": ""}, schema=schema, cid=None,
                    fields={"base_url": "https://API.KhoLanh.vn/v2", "api_key": KEY})
    assert net.calls[0]["url"] == BASE + "/" and json.loads(out)["host"] == "api.kholanh.vn"
    assert schema.calls == []   # no connection id yet: the API map is left alone
    out, _ = call("api_request", {"method": "GET", "path": ""}, Net(lambda c: reply(401, {"error": "bad key"})))
    assert json.loads(out)["host"] == "api.kholanh.vn"


@case("6-2 10.1-5")
def test_parallel_calls_share_nothing():
    net = Net(lambda c: reply(200, {"who": c["headers"].get("Authorization", c["url"])}))
    ca.set_transport(net)

    async def many():
        jobs = []
        for n in range(20):
            api, conn = make(fields={"base_url": f"https://api{n}.vn/v1", "api_key": f"khoa-rieng-{n:02d}"}, code=n % 2 == 0)
            jobs.append(api.call_tool("api_request", {"path": f"/x{n}"}, conn))
        return await asyncio.gather(*jobs)
    for n, out in enumerate(asyncio.run(many())):
        data = json.loads(out)
        assert data["host"] == f"api{n}.vn" and data["url"] == f"https://api{n}.vn/v1/x{n}"
        assert data["body"] == {"who": "Bearer ***"}
    sent = {c["url"]: c["headers"]["Authorization"] for c in net.calls}
    assert all(sent[f"https://api{n}.vn/v1/x{n}"] == f"Bearer khoa-rieng-{n:02d}" for n in range(20))


@case("10.6-2 8-1 4.1-1 4.1-2 4.1-3 4.1-4 4.1-5 4.1-6")
def test_connection_saved_by_an_earlier_version():
    # Built by hand from section 4.1: six text fields, exactly as the store keeps them.
    stored = {
        "base_url": "https://api.kholanh.vn/v2/",
        "api_key": "kl_9c2e71aa\n",
        "auth_style": "",
        "extra_headers": "X-Kho: 07\r\n# ma cua hang\r\n\r\nX-Shop-Id: shop-5521\r\nsai dong\r\n",
        "docs_url": "https://tailieu.kholanh.vn",
        "notes": "Chi doc phieu nhap.",
    }
    echo = Net(lambda c: reply(200, {"kho": "07", "khoa": KEY, "shop": "shop-5521"}))
    out, net = call("api_request", {"path": "/phieu", "query": {"ngay": "2026-12-01"}}, echo, fields=stored, cid="cu-1", schema=Map())
    assert net.calls[0]["url"] == BASE + "/phieu?ngay=2026-12-01"
    assert net.calls[0]["headers"] == {"X-Kho": "07", "X-Shop-Id": "shop-5521", "Authorization": "Bearer " + KEY}
    assert json.loads(out)["body"] == {"kho": "07", "khoa": "***", "shop": "***"}
    for style, where in (("X-API-Key: {key}", "X-API-Key"), ("X-Token", "X-Token")):
        out, net = call("api_request", {"path": "/phieu"}, fields=dict(stored, auth_style=style))
        assert net.calls[0]["headers"][where] == KEY and "Authorization" not in net.calls[0]["headers"]
    out, net = call("api_request", {"path": "/phieu"}, fields=dict(stored, auth_style="?api_key={key}"))
    assert net.calls[0]["url"] == BASE + "/phieu?api_key=" + KEY
    listed = tools(fields=stored)
    assert "Chi doc phieu nhap." in listed[0]["description"] and "https://tailieu.kholanh.vn" in listed[0]["description"]
    # Fields missing altogether (older rows had fewer keys) behave like empty ones.
    out, net = call("api_request", {"path": "/phieu"}, fields={"base_url": BASE, "api_key": KEY})
    assert net.calls[0]["headers"] == {"Authorization": "Bearer " + KEY}


def main():
    failed = 0
    for fn, codes in CASES:
        try:
            fn()
            print(f"ok    {fn.__name__}  [{' '.join(codes)}]")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {fn.__name__}: {type(exc).__name__}: {exc}")
    covered = {code for _, codes in CASES for code in codes}
    missing = [code for code in REQUIRED if code not in covered]
    print(f"{len(CASES) - failed}/{len(CASES)} cases passed; codes without a case: {missing or 'none'}")
    ca.set_transport(None)
    return 1 if failed or missing else 0


if __name__ == "__main__":
    sys.exit(main())
