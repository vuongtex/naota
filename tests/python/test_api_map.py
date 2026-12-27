"""Tests of the API map unit. Run: python test_api_map.py (no network, no NAOTA imports).
Each case names the behaviour codes of mo-ta.md it covers."""
import _paths  # noqa: F401  - puts server/ on sys.path
import ast
import asyncio
import base64
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote, quote_plus, urlsplit

import httpx

from api_map import ApiMap, Deps, Limits, fetch, service, spec, store
from api_map.spec import SpecReader
from api_map.text import words
from api_map_samples import (BASE_LENGTH, GROWING, KINDS, LIBRARY_MANY, LIBRARY_QUESTIONS, OWN_MANY, OWN_QUESTIONS, SHOP_MANY, bad_map, chain,
                        filled, grows_too_fast, growth, kept, library_map, long_files, many, missing, own_map, ranks, shop_map,
                        shop_questions, shop_ranks, steps, swelling_spec, too_slow, traced, vietnamese_map, whole_questions)

KEY = "sk-that-123456"
BASE = "https://thu.kholanh.vn/api/v2"
ROOT = "https://thu.kholanh.vn"
DOCS = "https://tai-lieu.vn/kho/openapi.json"
CASES = []
QUESTIONS = json.loads((Path(__file__).parent / "api_map_questions.json").read_text(encoding="utf-8"))


def case(*codes):
    def wrap(fn):
        CASES.append((codes, fn))
        return fn
    return wrap


def quickest(action):
    """Seconds of the quickest of three runs: what the code needs, not what else the machine was doing."""
    took = []
    for _ in range(3):
        started = time.perf_counter()
        action()
        took.append(time.perf_counter() - started)
    return min(took)


def origin_of(url):
    try:
        parts = urlsplit(str(url))
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return parts.scheme, parts.hostname.lower(), port or (443 if parts.scheme == "https" else 80)


def login_of(fields):
    """The 'name:password' typed into the base URL, or ''."""
    netloc = urlsplit(str(fields.get("base_url") or "").strip()).netloc
    return netloc.rsplit("@", 1)[0] if "@" in netloc else ""


def resolve_base(fields):
    base = str(fields.get("base_url") or "").strip()
    if not origin_of(base):
        return "", None, "base url is not valid"
    login = login_of(fields)
    return (base.replace(login + "@", "", 1) if login else base).rstrip("/") + "/", origin_of(base), ""


def basic(login):
    return base64.b64encode(login.encode()).decode()


def auth_parts(fields):
    if login_of(fields):
        return {"Authorization": "Basic " + basic(login_of(fields))}, {}, [login_of(fields).split(":")[1]], ""
    style, key = fields.get("auth_style") or "Authorization: Bearer {key}", fields.get("api_key", "")
    if "{key}" not in style:
        return {}, {}, [], "bad key style"
    if style.startswith("?"):
        return {}, {style[1:].split("=")[0]: key}, [key], ""
    name, _, value = style.partition(":")
    return {name.strip(): value.strip().replace("{key}", key)}, {}, [key], ""


def all_secrets(fields):
    login = login_of(fields)
    return [fields.get("api_key", "")] + list((fields.get("extra_headers") or {}).values()) + (
        [login.split(":")[1], basic(login)] if login else [])


def mask(text, secrets):
    """S-6: the value itself, percent and form encoded, and escaped the way JSON may write it."""
    for secret in filter(None, secrets):
        escaped = json.dumps(secret)[1:-1]
        for form in (secret, quote(secret, safe=""), quote_plus(secret), escaped, escaped.replace("/", "\\/"),
                     escaped.replace("/", "\\u002f")):
            text = text.replace(form, "***")
    return text


class World:
    """Everything outside the unit, faked: vault, api-tuy-chinh helpers, network."""

    made = []

    def __init__(self, **limits):
        self.dir = tempfile.mkdtemp(prefix="api_map_test_")
        World.made.append(self.dir)
        self.fields, self.custom, self.routes, self.seen = {}, set(), {}, []
        self.threads, self.private, self.alive_calls = set(), {"10.0.0.5", "nha.lan"}, []
        self.deps = Deps(
            data_dir=self.dir, pick=lambda vi, en: en,
            get_fields=lambda cid: self.fields[cid],
            connection_exists=self.exists, is_custom_api=lambda cid: cid in self.custom,
            is_public_url=self.is_public, load_yaml=self.load_yaml, resolve_base=resolve_base,
            origin_of=origin_of, auth_parts=auth_parts,
            extra_headers=lambda f: dict(f.get("extra_headers") or {}),
            secrets=all_secrets,
            mask=self.mask, valid_header=lambda name: name.replace("-", "").isalnum(),
            transport=lambda: httpx.MockTransport(self.handle))
        self.maps = ApiMap(self.deps, Limits(**limits))

    def exists(self, cid):
        self.alive_calls.append(cid)
        self.threads.add(threading.get_ident())
        return cid in self.fields

    def mask(self, text, secrets):
        if KEY in text:
            self.threads.add(threading.get_ident())
        return mask(text, secrets)

    async def is_public(self, url):
        origin = origin_of(url)
        return bool(origin) and origin[0] == "https" and origin[1] not in self.private

    def load_yaml(self, text):
        """Stand-in for the YAML reader: the fixture carries its meaning on a '#json:' line."""
        self.threads.add(threading.get_ident())
        line = next((ln for ln in text.splitlines() if ln.startswith("#json:")), None)
        if line is None:
            raise ValueError("bad yaml")
        return json.loads(line[len("#json:"):])

    def connect(self, cid="kho", base=BASE, **more):
        self.fields[cid] = {"base_url": base, "api_key": KEY, **more}
        self.custom.add(cid)
        return cid

    def serve(self, url, body, status=200, headers=None):
        self.routes[url] = (status, headers or {}, body)

    async def handle(self, request):
        self.seen.append(request)
        route = self.routes.get(str(request.url).split("?")[0])
        if callable(route):
            route = await route(request)
        if route is None:
            return httpx.Response(404, text="not here")
        status, headers, body = route
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        return httpx.Response(status, headers=headers, content=body)

    def file(self, cid="kho"):
        return Path(self.dir) / "api_maps" / f"{cid}.json"

    def stored(self, cid="kho"):
        return json.loads(self.file(cid).read_text(encoding="utf-8"))

    def put(self, cid, data):
        self.file(cid).parent.mkdir(parents=True, exist_ok=True)
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        self.file(cid).write_text(text, encoding="utf-8")

    def refresh(self, cid="kho", fresh=False):
        return asyncio.run(self.maps.reread(cid, fresh))

    def sent_to(self, host):
        return [r for r in self.seen if r.url.host == host]

    def leftovers(self):
        folder = Path(self.dir) / "api_maps"
        return [p.name for p in folder.iterdir() if not p.name.endswith(".json")] if folder.exists() else []


def oas(paths, **top):
    """An OpenAPI 3 file served under the owner's base path unless a case says otherwise."""
    return {"openapi": "3.0.3", "info": {"title": "Kho lạnh"}, "servers": [{"url": "/api/v2"}], "paths": paths, **top}


def read(doc, base_path="/api/v2", skip=()):
    reader = SpecReader(doc, base_path, ROOT, "thu.kholanh.vn", skip, lambda n: n.replace("-", "").isalnum())
    return reader.read()


def op_row(method, path, source="openapi", verified=False, **more):
    return {"method": method, "path": path, "operation_id": "", "summary": "", "tags": [], "params": [],
            "body": None, "source": source, "verified": verified, **more}


def old_map(ops, **top):
    return {"version": 1, "title": "Kho", "kind": "openapi3",
            "sources": [{"kind": "openapi3", "source": "openapi", "url": DOCS, "fetched_at": 1700000000}],
            "truncated": False, "auth": {"style": "", "note": "", "apply": False},
            "operations": ops, "updated_at": 1700000000, **top}


def paths_of(result):
    return [f"{op['method']} {op['path']}" for op in result["operations"]]


# ---- 4. contract ---------------------------------------------------------

@case("4.1", "L2-2", "L2-4", "7-1")
def file_shape(w):
    w.connect(docs_url=DOCS)
    w.serve(DOCS, oas({"/phieu": {"get": {"summary": "Xem phiếu"}}}, servers=[{"url": "https://kholanh.vn/api/v2"}]))
    before = int(time.time())
    assert w.refresh()["ok"] is True
    data = w.stored()
    assert set(data) == {"version", "title", "kind", "sources", "truncated", "auth", "operations", "updated_at"}
    assert data["version"] == 1 and data["kind"] == "openapi3" and data["title"] == "Kho lạnh"
    assert data["auth"] == {"style": "", "note": "", "apply": False} and data["truncated"] is False
    assert data["sources"] == [{"kind": "openapi3", "source": "openapi", "url": DOCS, "fetched_at": data["updated_at"]}]
    assert before <= data["updated_at"] <= int(time.time()) and isinstance(data["updated_at"], int)
    assert data["operations"] == [op_row("GET", "/phieu", summary="Xem phiếu")]     # example 1
    assert "Xem phiếu".encode("utf-8") in w.file().read_bytes() and w.leftovers() == []


@case("4.2", "L2-11")
def status_shape(w):
    w.connect(base="https://THU.KhoLanh.vn:8443/api")
    empty = w.maps.route_status("kho")
    assert empty == {"ok": True, "exists": False, "operations": 0, "by_source": {}, "verified": 0, "kind": "",
                     "title": "", "source_url": "", "truncated": False, "auth_style": "", "auth_applied": False,
                     "auth_note": "", "auth_reason": "", "auth_owner": False, "host": "thu.kholanh.vn:8443",
                     "updated_at": 0}
    w.put("kho", old_map([op_row("GET", "/a", verified=True), op_row("GET", "/b", "learned"), "rubbish"],
                         auth={"style": "X-Kho-Key: {key}", "note": "", "apply": True}, truncated=True))
    full = w.maps.route_status("kho")
    assert (full["exists"], full["operations"], full["verified"]) == (True, 2, 1)
    assert full["by_source"] == {"openapi": 1, "learned": 1} and full["truncated"] is True
    assert (full["auth_style"], full["auth_applied"], full["kind"]) == ("X-Kho-Key: {key}", True, "openapi3")
    assert full["source_url"] == DOCS and full["updated_at"] == 1700000000 and full["title"] == "Kho"
    assert set(w.maps.status("kho")) == set(full) - {"ok"}


@case("4.2", "L2-11")
def status_reasons_and_owner(w):
    w.connect(auth_style="X-Rieng: co-dinh {key}")
    for note, reason in (("several auth schemes declared", "several"), ("unsupported auth scheme", "unsupported"),
                         ("needs a ready-made pack (token exchange)", "pack"), ("", ""), ("something else", "")):
        w.put("kho", old_map([], auth={"style": "", "note": note, "apply": False}, updated_at=len(note)))
        status = w.maps.status("kho")
        assert (status["auth_reason"], status["auth_note"]) == (reason, note)
    assert status["auth_owner"] is True and "co-dinh" not in json.dumps(status)


@case("4.2", "L2-25")
def routes_refuse_other_kinds(w):
    w.fields["zalo"] = {"base_url": BASE}
    for answer in (w.maps.route_status("zalo"), asyncio.run(w.maps.route_refresh("zalo"))):
        assert answer["ok"] is False and answer["error"] and "busy" not in answer
    assert w.refresh("zalo")["ok"] is False and w.seen == []
    assert w.maps.after_save("zalo", None, {"base_url": BASE}) == "skip"


@case("4.3", "L2-19", "10.9-6")
def key_styles(w):
    def guess(schemes, kind="openapi3"):
        doc = oas({}, components={"securitySchemes": schemes})
        if kind == "swagger2":
            doc = {"swagger": "2.0", "paths": {}, "securityDefinitions": schemes}
        result = read(doc)
        return result["auth_style"], spec.NOTE_REASON.get(result["auth_note"], result["auth_note"])
    kho = {"type": "apiKey", "in": "header", "name": "X-Kho-Key"}
    assert guess({"a": kho}) == ("X-Kho-Key: {key}", "")
    assert guess({"a": {"type": "apiKey", "in": "query", "name": "api_key"}}) == ("?api_key={key}", "")
    assert guess({"a": {"type": "http", "scheme": "Bearer"}}) == ("Authorization: Bearer {key}", "")
    assert guess({"a": {"type": "http", "scheme": "basic"}}) == ("Authorization: Basic {key}", "")
    assert guess({"a": {"type": "basic"}}, "swagger2") == ("Authorization: Basic {key}", "")
    assert guess({"a": {"type": "oauth2", "flows": {}}}) == ("", "pack")
    assert guess({"a": {"type": "openIdConnect"}}) == ("", "pack")
    assert guess({"a": kho, "b": {"type": "http", "scheme": "bearer"}}) == ("", "several")
    for odd in ({"type": "http", "scheme": "digest"}, {"type": "apiKey", "in": "cookie", "name": "sid"},
                {"type": "mutualTLS"}, {"type": "apiKey", "in": "header", "name": "bad name"}, 7):
        assert guess({"a": odd}) == ("", "unsupported")
    assert guess({}) == ("", "") and guess([]) == ("", "")
    assert set(spec.NOTE_REASON) == {"several auth schemes declared", "needs a ready-made pack (token exchange)",
                                     "unsupported auth scheme"}


@case("L2-19", "L2-17")
def postman_key_styles(w):
    def guess(auth):
        doc = {"info": {"name": "K", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
               "item": [], "auth": auth}
        result = read(doc)
        return result["auth_style"], spec.NOTE_REASON.get(result["auth_note"], "")
    pairs = [{"key": "key", "value": "X-Kho-Key"}, {"key": "value", "value": "{{khoa}}"}]
    assert guess({"type": "apikey", "apikey": pairs}) == ("X-Kho-Key: {key}", "")
    assert guess({"type": "apikey", "apikey": pairs + [{"key": "in", "value": "query"}]}) == ("?X-Kho-Key={key}", "")
    assert guess({"type": "bearer"}) == ("Authorization: Bearer {key}", "")
    assert guess({"type": "oauth2"}) == ("", "pack") and guess({"type": "awsv4"}) == ("", "unsupported")
    assert guess({"type": "noauth"}) == ("", "") and guess(None) == ("", "")


# ---- 5.1 finding and downloading -----------------------------------------

@case("5.1-1", "L2-18")
def docs_link_first_then_usual_places(w):
    w.connect(docs_url=DOCS)
    w.serve(DOCS, oas({"/tu-link": {"get": {}}}))
    w.serve(BASE + "/openapi.json", oas({"/tu-may-chu": {"get": {}}}))
    assert w.refresh()["ok"] and paths_of(w.stored()) == ["GET /tu-link"]
    assert str(w.seen[0].url) == DOCS and len(w.seen) == 1
    del w.routes[DOCS]                                   # the link stops working: look on the server
    assert w.refresh()["ok"] and paths_of(w.stored()) == ["GET /tu-may-chu"]


@case("5.1-1")
def spec_at_server_root_when_base_has_a_path(w):
    w.connect()
    w.serve(ROOT + "/swagger/v1/swagger.json", {"swagger": "2.0", "basePath": "/api/v2", "paths": {"/phieu": {"get": {}}}})
    result = w.refresh()
    assert result["ok"] and result["kind"] == "swagger2" and paths_of(w.stored()) == ["GET /phieu"]
    asked = [r.url.path for r in w.seen]
    assert "/api/v2/openapi.json" in asked and asked.index("/api/v2/openapi.json") < asked.index("/openapi.json")
    assert len(asked) == len(set(asked)) and len(fetch.PROBES) == len(set(fetch.PROBES))


@case("5.1-2")
def key_only_goes_to_the_base_server(w):
    w.connect(docs_url=DOCS, extra_headers={"X-Shop": "shop-bi-mat"})
    w.serve(BASE + "/v3/api-docs", oas({"/a": {"get": {}}}))
    assert w.refresh()["ok"]
    for request in w.sent_to("tai-lieu.vn"):
        assert "authorization" not in request.headers and "x-shop" not in request.headers
    base_requests = w.sent_to("thu.kholanh.vn")
    assert base_requests and all(r.headers["authorization"] == f"Bearer {KEY}" for r in base_requests)
    assert all(r.headers["x-shop"] == "shop-bi-mat" for r in base_requests)


@case("5.1-2", "L2-14")
def redirect_away_drops_the_key(w):
    w.connect(auth_style="?token={key}")
    w.serve(BASE + "/openapi.json", "", 302, {"location": f"https://tai-lieu.vn/kho/openapi.json?token={KEY}&v=2"})
    w.serve(DOCS, oas({"/a": {"get": {}}}))
    assert w.refresh()["ok"]
    assert w.seen[0].url.params["token"] == KEY                     # the base server does get the key
    (away,) = w.sent_to("tai-lieu.vn")
    assert KEY not in str(away.url) and away.url.params["v"] == "2" and "authorization" not in away.headers
    assert w.stored()["sources"][-1]["url"] == BASE + "/openapi.json"


@case("L2-14")
def redirect_with_key_in_path_is_not_followed(w):
    w.connect(extra_headers={"X-Shop": "shop-bi-mat"})
    w.serve(BASE + "/openapi.json", "", 302, {"location": f"https://tai-lieu.vn/{KEY}/openapi.json"})
    w.serve(BASE + "/swagger.json", "", 302, {"location": "https://tai-lieu.vn/x?shop=shop-bi-mat"})
    assert w.refresh()["ok"] is False and w.sent_to("tai-lieu.vn") == []


@case("5.1-3", "L2-14")
def redirects_reach_only_public_https_or_known_places(w):
    w.connect(base="http://10.0.0.5:8080/api", docs_url="https://tai-lieu.vn/a.json")
    w.serve("https://tai-lieu.vn/a.json", "", 302, {"location": "http://10.0.0.5:9000/private.json"})
    w.serve("http://10.0.0.5:9000/private.json", oas({"/lo": {"get": {}}}))
    w.serve("http://10.0.0.5:8080/api/openapi.json", "", 301, {"location": "http://tai-lieu.vn/plain.json"})
    w.serve("http://10.0.0.5:8080/api/swagger.json", "", 301, {"location": "https://nha.lan/spec.json"})
    w.serve("http://10.0.0.5:8080/api/v3/api-docs", "", 307, {"location": "/api/moi/openapi.json"})
    w.serve("http://10.0.0.5:8080/api/moi/openapi.json", oas({"/trong-nha": {"get": {}}}))
    assert w.refresh()["ok"] and paths_of(w.stored()) == ["GET /v2/trong-nha"]
    asked = {str(r.url).split("?")[0] for r in w.seen}
    assert not asked & {"http://10.0.0.5:9000/private.json", "http://tai-lieu.vn/plain.json", "https://nha.lan/spec.json"}
    inner = [r for r in w.seen if r.url.path == "/api/moi/openapi.json"][0]
    assert inner.headers["authorization"] == f"Bearer {KEY}"         # inside the home network: fine


@case("L2-12")
def five_redirect_hops_are_followed(w):
    w.connect(docs_url="https://tai-lieu.vn/h0")
    for hop in range(7):
        w.serve(f"https://tai-lieu.vn/h{hop}", "", 302, {"location": f"/h{hop + 1}"})
    w.serve("https://tai-lieu.vn/h5", oas({"/nam-chang": {"get": {}}}))
    assert fetch.MAX_HOPS == 5 and w.refresh()["ok"] and paths_of(w.stored()) == ["GET /nam-chang"]
    w.serve("https://tai-lieu.vn/h5", "", 302, {"location": "/h6"})
    w.serve("https://tai-lieu.vn/h6", oas({"/sau-chang": {"get": {}}}))
    assert w.refresh()["ok"] is False


@case("L2-12", "10.7", "5.1-4", "5.1-5")
def ten_megabytes_is_the_size_limit(w):
    w.connect(docs_url=DOCS)
    text = json.dumps(oas({"/to": {"get": {}}}))
    assert fetch.MAX_SPEC_BYTES == 10 * 1024 * 1024
    w.serve(DOCS, text + " " * (fetch.MAX_SPEC_BYTES - len(text)))
    assert w.refresh()["ok"] and paths_of(w.stored()) == ["GET /to"]
    w.serve(DOCS, text + " " * (fetch.MAX_SPEC_BYTES - len(text) + 1))
    answer = w.refresh()
    assert answer["ok"] is False and "larger than 10 MB" in answer["error"]
    assert paths_of(w.stored()) == ["GET /to"]

    async def unsized(request):                          # no Content-Length: counted while it arrives
        async def parts():
            for _ in range(11):
                yield b" " * (1024 * 1024)
        return 200, {}, parts()
    w.routes[DOCS] = unsized
    assert "larger than 10 MB" in w.refresh()["error"]


@case("5.1-4", "10.7")
def slow_drip_is_cut_by_the_time_limit(w):
    w = World(total_s=0.4)
    w.connect(docs_url=DOCS)

    async def drip(request):
        async def parts():
            for _ in range(200):                         # ten seconds of drops
                await asyncio.sleep(0.05)
                drops.append(1)
                yield b" "
        return 200, {}, parts()
    w.routes[DOCS], drops = drip, []
    answer = w.refresh()
    assert answer["ok"] is False and "too long" in answer["error"] and len(drops) < 100
    real, stopped = fetch.time, time.monotonic()         # a timer may ring just before the clock shows the deadline
    fetch.time = type("Clock", (), {"monotonic": staticmethod(lambda: stopped)})
    try:
        assert w.refresh() == answer
    finally:
        fetch.time = real
    limits = Limits()
    assert limits.total_s == 90


@case("5.1-4")
def silent_server_gets_only_its_share_of_time(w):
    w = World(total_s=8.0)
    w.connect(docs_url=DOCS)
    left_early = []

    async def silent(request):
        try:
            await asyncio.sleep(8)                       # waiting for it to the end would use up everything
        except asyncio.CancelledError:
            left_early.append(True)
            raise
    w.routes[DOCS] = silent
    w.serve(BASE + "/openapi.json", oas({"/api/v2/a": {"get": {}}}))
    assert w.refresh()["ok"] and left_early == [True]


@case("5.1-5", "L2-16")
def not_found_messages(w):
    w.connect()
    answer = w.refresh()
    assert answer == {"ok": False, "error": "No API description at thu.kholanh.vn. Press Sign in again or change key, "
                      "paste its link into Link to the docs or an OpenAPI/Postman file."} and len(w.seen) == 15
    w.fields["kho"]["docs_url"] = DOCS
    w.serve(DOCS, "<!doctype html><html><body>Tài liệu</body></html>", headers={"content-type": "text/html"})
    assert "is a web page" in w.refresh()["error"] and not w.file().exists()
    w.serve(DOCS, {"hello": "world"})
    assert "is a web page" in w.refresh()["error"] and not w.file().exists()
    w.serve(DOCS, "gone", 500)
    assert "Could not download the docs link" in w.refresh()["error"]
    w.deps.pick = lambda vi, en: vi
    assert "Không tải được link tài liệu" in w.refresh()["error"]


@case("L2-13")
def odd_charset_and_broken_location(w):
    w.connect()
    w.serve(BASE + "/openapi.json", "", 302, {"location": "http://[bad"})
    w.serve(BASE + "/swagger.json", "", 302, {})
    w.serve(BASE + "/openapi.yaml", "", 302, {"location": "ftp://thu.kholanh.vn/spec"})
    body = json.dumps(oas({"/phiếu": {"get": {"summary": "Xem phiếu"}}}), ensure_ascii=False).encode("utf-8")
    w.serve(BASE + "/v3/api-docs", b"\xef\xbb\xbf" + body, headers={"content-type": "application/json; charset=x-la-lung"})
    assert w.refresh()["ok"] and w.stored()["operations"][0]["summary"] == "Xem phiếu"
    assert w.stored()["operations"][0]["path"] == "/phiếu"


@case("L2-15")
def bad_owner_key_style_still_looks_without_key(w):
    w.connect(auth_style="khong co mau")
    w.serve(BASE + "/openapi.json", oas({"/a": {"get": {}}}))
    assert w.refresh()["ok"] and all("authorization" not in r.headers for r in w.seen)


# ---- 5.2 reading ---------------------------------------------------------

@case("5.2-1", "L2-17")
def three_kinds_json_and_yaml(w):
    w.connect(docs_url=DOCS)
    swagger = {"swagger": "2.0", "info": {"title": "S"}, "basePath": "/api/v2", "paths": {"/a": {"post": {}}}}
    w.serve(DOCS, "swagger: '2.0'\n#json:" + json.dumps(swagger), headers={"content-type": "text/yaml"})
    answer = w.refresh()
    assert answer["ok"] and answer["kind"] == "swagger2" and paths_of(w.stored()) == ["POST /a"]
    w.serve(DOCS, "openapi: 3.0.0\n  bad: [")
    assert "Could not read the description file: ValueError" == w.refresh()["error"]
    postman = {"info": {"name": "P", "_postman_id": "1"}, "item": [{"name": "A", "request": "https://kholanh.vn/api/v2/a"}]}
    for doc in (postman, {"collection": postman}):
        w.serve(DOCS, doc)
        answer = w.refresh()
        assert answer["kind"] == "postman" and answer["title"] == "P" and paths_of(w.stored()) == ["GET /a"]
    assert {op["source"] for kind in (swagger, postman, oas({"/a": {"get": {}}})) for op in read(kind)["operations"]} == {"openapi"}


@case("5.2-1", "L2-21")
def wrong_types_do_not_crash(w):
    doc = oas({"/api/v2/a": {"get": {"tags": [7, None, {"x": 1}, "kho"], "summary": 12, "operationId": ["x"],
                                     "parameters": [{"name": 5, "in": "query", "required": "yes", "description": {"a": 1}},
                                                    "junk", {"in": "query"}, {"$ref": "#/nowhere"}, {"$ref": 9}],
                                     "requestBody": [1, 2]},
                             "post": "not an operation", "parameters": {"not": "a list"}},
               "/b": ["list instead of object"],
               9: {"get": {"requestBody": {"content": {"application/json": {"schema": 5}}}}}},
              servers={"url": 1}, components=[1])
    result = read(doc)
    assert paths_of(result) == ["GET /a", "GET /9"]
    first = result["operations"][0]
    assert first["tags"] == ["7", "kho"] and first["summary"] == "12" and first["operation_id"] == ""
    assert first["params"] == [{"name": "5", "in": "query", "required": False, "type": "string", "description": ""}]
    assert first["body"] is None and result["operations"][1]["body"] == {"content_type": "application/json", "schema": {}}
    odd_postman = {"info": {"_postman_id": 1, "name": 3}, "item": [5, {"name": 8, "request": {
        "url": {"raw": 4}, "method": 6, "header": "x", "body": []}}, {"item": [{"request": None}]}], "auth": "none"}
    assert paths_of(read(odd_postman)) == ["GET /"]
    for junk in ({}, [], "text", {"openapi": 2}, {"swagger": "1.2"}, {"item": []}, None):
        try:
            read(junk)
            raise AssertionError(f"accepted {junk!r}")
        except spec.NotASpec:
            pass


@case("L2-21")
def strange_failure_becomes_an_error_answer(w):
    w.connect(docs_url=DOCS)
    w.put("kho", old_map([op_row("GET", "/cu")]))
    w.deps.valid_header = lambda name: 1 / 0
    w.serve(DOCS, oas({"/a": {"get": {}}}, components={"securitySchemes": {"a": {"type": "apiKey", "in": "header", "name": "X"}}}))
    assert w.refresh() == {"ok": False, "error": "Could not read the description file: ZeroDivisionError"}
    w.deps.mask = lambda text, secrets: [][1]
    w.serve(DOCS, oas({"/a": {"get": {}}}))
    assert w.refresh() == {"ok": False, "error": "Could not read the description file: IndexError"}
    assert paths_of(json.loads(w.file().read_text(encoding="utf-8"))) == ["GET /cu"]


@case("5.2-2", "7-1", "L2-18")
def paths_relative_to_owner_base(w):
    def stored(servers, path="/phieu", base="/api/v2"):
        return paths_of(read(oas({path: {"get": {}}}, servers=servers), base))
    assert stored([{"url": "https://kholanh.vn/api/v2"}]) == ["GET /phieu"]            # example 1
    assert stored([], "/api/v2/phieu") == ["GET /phieu"]
    assert stored([], "/v1/v1/x", "/v1") == ["GET /v1/x"] and stored([], "/v1/x", "/v1") == ["GET /x"]
    assert stored([{"url": "https://kholanh.vn/api/v3"}]) == ["GET https://thu.kholanh.vn/api/v3/phieu"]
    assert stored([], "/phieu", "/") == ["GET /phieu"] and stored([], "/api/v2") == ["GET /"]
    assert stored([{"url": "https://kholanh.vn/cu"}, {"url": "https://THU.kholanh.vn/api/v2/"}]) == ["GET /phieu"]
    assert stored([{"url": "/api/v2"}]) == ["GET /phieu"] and stored([{"url": "api/v2"}]) == ["GET /phieu"]
    variable = {"url": "https://{vung}.kholanh.vn/api/{ban}", "variables": {"vung": {"default": "sg"}, "ban": {"default": "v2"}}}
    assert stored([{"url": "https://khac.vn/x"}, variable]) == ["GET /phieu"]
    assert stored([{"url": "https://{vung}.kholanh.vn/{ban}"}]) == ["GET https://thu.kholanh.vn/phieu"]
    swagger = {"swagger": "2.0", "host": "kholanh.vn", "basePath": "/api/v2/", "paths": {"/phieu/": {"get": {}}}}
    assert paths_of(read(swagger)) == ["GET /phieu/"]


@case("L2-18")
def path_level_parameters_apply_to_every_operation(w):
    shared = [{"name": "ma", "in": "path", "schema": {"type": "integer"}}, {"name": "trang", "in": "query", "type": "integer"}]
    doc = oas({"/api/v2/phieu/{ma}": {"parameters": shared, "get": {}, "put": {"parameters": [
        {"name": "trang", "in": "query", "required": True, "description": "ghi đè"}, {"$ref": "#/components/parameters/Loc"}]}}},
              components={"parameters": {"Loc": {"name": "loc", "in": "query", "schema": {"type": ["null", "string"]}}}})
    get, put = read(doc)["operations"]
    assert get["params"] == [{"name": "ma", "in": "path", "required": True, "type": "integer", "description": ""},
                             {"name": "trang", "in": "query", "required": False, "type": "integer", "description": ""}]
    assert [(p["name"], p["required"], p["description"], p["type"]) for p in put["params"]] == [
        ("ma", True, "", "integer"), ("trang", True, "ghi đè", "string"), ("loc", False, "", "string")]


@case("5.2-3")
def key_parameters_are_not_listed(w):
    params = [{"name": n, "in": place} for n, place in (
        ("Authorization", "header"), ("X-Kho-Key", "header"), ("x-shop", "header"), ("token", "query"),
        ("api_key", "query"), ("phien", "cookie"), ("trang", "query"), ("X-Khac", "header"))]
    doc = oas({"/a": {"get": {"parameters": params}}},
              components={"securitySchemes": {"a": {"type": "apiKey", "in": "header", "name": "X-Kho-Key"},
                                              "b": {"type": "apiKey", "in": "query", "name": "api_key"}}})
    result = read(doc, skip=[("header", "X-Shop"), ("query", "token")])
    assert [p["name"] for p in result["operations"][0]["params"]] == ["trang", "X-Khac"]
    postman = {"info": {"_postman_id": "1"}, "item": [{"request": {"url": "{{u}}/a?token=1&trang=2", "header": [
        {"key": "Authorization", "value": "Bearer x"}, {"key": "Content-Type"}, {"key": "X-Khac"}]}}]}
    assert [p["name"] for p in read(postman, skip=[("query", "token")])["operations"][0]["params"]] == ["trang", "X-Khac"]


@case("5.2-4", "L2-20")
def body_keeps_three_tiers_and_cuts_loops(w):
    ref = "#/components/schemas/"
    schemas = {
        "Phieu": {"type": "object", "required": ["ma", "kho", "thua"], "description": "m" * 301, "properties": {
            "ma": {"type": "string", "enum": list(range(21))},
            "kho": {"$ref": ref + "Kho"}, "cha": {"$ref": ref + "Phieu"},
            "ngoai": {"$ref": "https://khac.vn/s.json#/Ngoai"}, "dong": {"type": "array", "items": {"$ref": ref + "Dong"}}}},
        "Kho": {"properties": {"ke": {"properties": {"o": {"properties": {"hop": {"type": "string"}}}, "ten": {"type": "string"}}}}},
        "Dong": {"allOf": [{"$ref": ref + "Goc"}, {"properties": {"sl": {"type": "integer"}}, "required": ["sl"]}]},
        "Goc": {"type": "object", "properties": {"id": {"type": "string"}, "sau": {"$ref": ref + "Kho"}}}}
    body = {"required": True, "content": {"application/xml": {}, "application/json": {"schema": {"$ref": ref + "Phieu"}}}}
    result = read(oas({"/phieu": {"post": {"requestBody": body}}}, components={"schemas": schemas}))
    got = result["operations"][0]["body"]
    assert got["content_type"] == "application/json" and got["required"] is True
    root = got["schema"]
    assert root["type"] == "object" and root["required"] == ["ma", "kho"] and root["description"] == "m" * 300
    assert root["properties"]["ma"]["enum"] == list(range(20))                           # 20 values kept, the 21st cut
    assert root["properties"]["cha"] == {"$ref": "Phieu"} and root["properties"]["ngoai"] == {"$ref": "Ngoai"}
    tier3 = root["properties"]["kho"]["properties"]["ke"]["properties"]
    assert tier3 == {"o": {"type": "object"}, "ten": {"type": "string"}}                 # tier 3 kept, tier 4 cut
    row = root["properties"]["dong"]["items"]
    assert row["required"] == ["sl"] and row["properties"]["sl"] == {"type": "integer"}
    assert row["properties"]["sau"] == {"$ref": "Kho"} and row["properties"]["id"] == {"type": "string"}
    text = read(oas({"/t": {"post": {"requestBody": {"content": {"text/plain": {"example": "xin chào"}}}}}}))
    assert text["operations"][0]["body"] == {"content_type": "text/plain", "example": "xin chào"}
    form = {"swagger": "2.0", "consumes": ["multipart/form-data"], "paths": {"/f": {"post": {"parameters": [
        {"name": "tep", "in": "formData", "type": "file", "required": True}]}}, "/b": {"put": {"parameters": [
            {"in": "body", "name": "b", "required": True, "schema": {"type": "object", "properties": {"a": {"type": "string"}}}}]}}}}
    f, b = read(form)["operations"]
    assert f["body"] == {"content_type": "multipart/form-data", "required": True,
                         "schema": {"type": "object", "properties": {"tep": {"type": "file"}}, "required": ["tep"]}}
    assert b["body"]["schema"]["properties"] == {"a": {"type": "string"}} and b["body"]["required"] is True


@case("5.2-4")
def bloated_file_is_cut_not_hung(w):
    shared = {"schemas": {"Rong": {"type": "object", "properties": {
        f"f{i}": {"$ref": "#/components/schemas/Rong"} for i in range(400)}}},
        "parameters": {f"P{i}": {"name": f"p{i}", "in": "query"} for i in range(150)}}
    one = {"post": {"requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Rong"}}}},
                    "parameters": [{"$ref": f"#/components/parameters/P{i}"} for i in range(150)]}}
    built = []
    assert quickest(lambda: built.append(read(oas({f"/p{i}": one for i in range(2000)}, components=shared)))) < 30
    result = built[0]
    assert len(result["operations"]) == 2000

    def nodes(schema):
        return 1 + sum(nodes(s) for s in schema.get("properties", {}).values())
    size = sum(len(store.encode(op)) for op in result["operations"])
    assert size < 2 * store.MAX_FILE_BYTES and result["spec_truncated"] is True        # bounded by what a map can hold
    alone = read(oas({"/p": one}, components=shared))["operations"][0]
    assert nodes(alone["body"]["schema"]) == 401 and len(alone["params"]) == 100


@case("L2-20", "10.7")
def detail_floors(w):
    params = [{"name": f"p{i}", "in": "query", "description": "d" * 301} for i in range(101)]
    doc = oas({"/a": {"get": {"summary": "s" * 301, "tags": [f"t{i}" for i in range(6)], "parameters": params}}})
    op = read(doc)["operations"][0]
    assert len(op["summary"]) == 300 and op["tags"] == ["t0", "t1", "t2", "t3", "t4"]
    assert len(op["params"]) == 100 and len(op["params"][0]["description"]) == 300
    assert (spec.TEXT_MAX, spec.BODY_TIERS, spec.PARAMS_MAX, spec.ENUM_MAX, spec.TAGS_MAX) == (300, 3, 100, 20, 5)


@case("5.2-5", "L2-5", "L2-6", "10.7")
def five_thousand_operations(w):
    w.connect(docs_url=DOCS, base=ROOT)
    w.serve(DOCS, oas({f"/muc{i}": {"get": {}} for i in range(5000)}))
    answer = w.refresh()
    assert answer["operations"] == 5000 and answer["truncated"] is False and "spec_truncated" not in w.stored()
    w.serve(DOCS, oas({f"/muc{i}": {"get": {}} for i in range(5001)}))
    answer = w.refresh()
    assert answer["operations"] == 5000 and answer["truncated"] is True and w.stored()["spec_truncated"] is True
    assert w.maps.count("kho") == 5000 == store.MAX_OPS
    w.serve(DOCS, oas({"/it": {"get": {}}}))
    assert w.refresh()["truncated"] is False and "spec_truncated" not in w.stored()     # a full read clears the flag


@case("L2-17", "10.9-5")
def postman_details(w):
    doc = {"info": {"name": "Kho", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"}, "item": [
        {"name": "Kho", "item": [
            {"name": "Xem phiếu", "request": {"method": "GET", "url": "{{may_chu}}/phieu/:ma?kem=chi-tiet"}},
            {"name": "Trong", "item": [{"name": "Tạo", "request": {
                "method": "post", "header": [{"key": "X-Lan", "description": {"content": "số lần"}}],
                "url": {"raw": "https://kholanh.vn/api/v2/phieu/{{loai}}/dong", "path": ["api", "v2", "phieu", "{{loai}}", "dong"],
                        "query": [{"key": "nhap", "description": "nháp"}], "variable": [{"key": "loai", "description": "loại"}]},
                "body": {"mode": "raw", "raw": json.dumps({"ten": "a", "sl": 2, "dong": [{"gia": 1.5, "ok": True}]})}}}]}]},
        {"name": "Form", "request": {"method": "PUT", "url": "{{u}}/f", "body": {"mode": "urlencoded", "urlencoded": [{"key": "a"}]}}},
        {"name": "Chữ", "request": {"method": "PATCH", "url": "{{u}}/t", "body": {"mode": "raw", "raw": "không phải json"}}}]}
    xem, tao, form, chu = read(doc)["operations"]
    assert (xem["method"], xem["path"], xem["tags"], xem["summary"]) == ("GET", "/phieu/{ma}", ["Kho"], "Xem phiếu")
    assert [(p["name"], p["in"], p["required"]) for p in xem["params"]] == [("ma", "path", True), ("kem", "query", False)]
    assert (tao["method"], tao["path"], tao["tags"]) == ("POST", "/phieu/{loai}/dong", ["Kho", "Trong"])
    assert [(p["name"], p["in"], p["description"]) for p in tao["params"]] == [
        ("loai", "path", "loại"), ("nhap", "query", "nháp"), ("X-Lan", "header", "số lần")]
    assert tao["body"] == {"content_type": "application/json", "schema": {"type": "object", "properties": {
        "ten": {"type": "string"}, "sl": {"type": "integer"},
        "dong": {"type": "array", "items": {"type": "object", "properties": {"gia": {"type": "number"}, "ok": {"type": "boolean"}}}}}}}
    assert form["body"] == {"content_type": "application/x-www-form-urlencoded",
                            "schema": {"type": "object", "properties": {"a": {"type": "string"}}}}
    assert chu["body"] == {"content_type": "text/plain", "example": "không phải json"}


@case("4.1", "7-2")
def real_key_in_a_spec_is_masked(w):
    w.connect(docs_url=DOCS + "?khoa=" + KEY)
    doc = {"info": {"name": f"Kho {KEY}", "_postman_id": "1"}, "item": [{"name": f"Gọi với {KEY}", "request": {
        "method": "POST", "url": "{{u}}/a", "header": [{"key": "X-Mau", "description": f"ví dụ {KEY}"}],
        "body": {"mode": "raw", "raw": f"token={KEY}"}}}]}
    w.serve(DOCS, doc)
    answer = w.refresh()
    raw = w.file().read_text(encoding="utf-8")
    assert answer["ok"] and KEY not in raw and raw.count("***") == 5 and KEY not in json.dumps(answer)
    assert answer["source_url"] == DOCS + "?khoa=***"
    w.put("kho", old_map([], sources=[{"kind": "openapi3", "source": "openapi", "url": f"https://x.vn/?k={KEY}", "fetched_at": 1}]))
    assert w.maps.status("kho")["source_url"] == "https://x.vn/?k=***"                  # L2-2: masked when shown too


# ---- 5.3 storing ---------------------------------------------------------

def facts(data):
    return [(op["method"], op["path"], op["source"], op["verified"]) for op in data["operations"]]


@case("5.3-1", "10.9-7", "10.8", "L2-2", "8")
def refresh_keeps_marks_and_other_sources(w):
    w.connect(docs_url=DOCS)
    w.put("kho", old_map([op_row("GET", f"/l{i}", verified=i < 6) for i in range(40)]))
    w.serve(DOCS, oas({f"/l{i}": {"get": {}} for i in range(1, 39)}))
    answer = w.refresh()
    assert (answer["operations"], answer["verified"]) == (38, 5)                         # example 7
    mixed = [op_row("GET", "/a", "preset", summary="tay"), op_row("GET", "/b", "learned", True),
             op_row("GET", "/c", "learned"), op_row("GET", "/d", "openapi", True), op_row("POST", "/x", "preset")]
    w.put("kho", old_map(mixed, sources=[{"kind": "goi", "source": "preset", "url": "goi-san", "fetched_at": 5},
                                         {"kind": "swagger2", "source": "openapi", "url": "https://cu.vn", "fetched_at": 6}]))
    w.serve(DOCS, oas({"/a": {"get": {"summary": "file"}}, "/b": {"get": {}}, "/moi": {"get": {}}}))
    assert w.refresh()["by_source"] == {"preset": 2, "openapi": 2, "learned": 1}
    data = w.stored()
    assert facts(data) == [("GET", "/a", "preset", False), ("POST", "/x", "preset", False), ("GET", "/b", "openapi", True),
                           ("GET", "/moi", "openapi", False), ("GET", "/c", "learned", False)]
    assert data["operations"][0]["summary"] == "tay"                                     # preset beats the file
    assert [(s["source"], s["url"]) for s in data["sources"]] == [("preset", "goi-san"), ("openapi", DOCS)]
    assert data["sources"][0]["fetched_at"] == 5 and data["sources"][1]["fetched_at"] > 6


@case("L2-5")
def over_the_cap_the_weakest_source_goes_first(w):
    w.connect(docs_url=DOCS)
    w.put("kho", old_map([op_row("GET", "/hoc", "learned"), op_row("GET", "/san1", "preset"), op_row("GET", "/san2", "preset")]))
    w.serve(DOCS, oas({f"/m{i}": {"get": {}} for i in range(4999)}))
    answer = w.refresh()
    assert answer["by_source"] == {"preset": 2, "openapi": 4998} and answer["truncated"] is True


@case("5.3-2", "L2-4")
def busy_file_on_windows_is_retried(w):
    w.connect()
    w.put("kho", old_map([op_row("GET", "/a"), op_row("GET", "/b")]))
    real, clock, fails = store.os.replace, store.time, [2]
    waits, now = [], [0.0]

    def tick():
        now[0] += 0.001                           # every look at the clock, and so every try, takes a moment
        return now[0]

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    def flaky(src, dst):
        if fails[0] > 0:
            fails[0] -= 1
            raise PermissionError("held by another program")
        return real(src, dst)
    store.os.replace, store.time = flaky, type("Clock", (), {"perf_counter": staticmethod(tick), "sleep": staticmethod(sleep)})
    try:
        assert w.maps.mark_verified("kho", "GET", "/a") is True and w.stored()["operations"][0]["verified"] is True
        assert len(waits) == 2 and sum(waits) < 0.01     # a short hold costs little
        waits.clear()
        fails[0] = 10 ** 9                        # held longer than every retry
        assert w.maps.mark_verified("kho", "GET", "/b") is False
        assert store.BUSY_TOTAL_S == 3 and 2.9 < sum(waits) <= 3 and len(waits) < 20
    finally:
        store.os.replace, store.time = real, clock
    assert w.leftovers() == [] and facts(w.stored())[1][3] is False
    assert w.maps.find("kho", "GET /b")["verified"] is False


@case("5.3-2")
def refresh_and_marks_do_not_lose_each_other(w):
    w.connect(docs_url=DOCS)
    w.serve(DOCS, oas({f"/l{i}": {"get": {}} for i in range(300)}))
    assert w.refresh()["ok"]
    marked = []

    def marker():
        for i in range(300):
            if w.maps.mark_verified("kho", "get", f"l{i}"):
                marked.append(f"/l{i}")
    thread = threading.Thread(target=marker)
    thread.start()
    while thread.is_alive():
        assert w.refresh()["ok"]
    thread.join()
    data = w.stored()
    assert len(marked) == 300 and {op["path"] for op in data["operations"] if op["verified"]} == set(marked)
    assert len(data["operations"]) == 300 and w.leftovers() == []


@case("5.3-3", "L2-24", "10.9-8")
def deleted_while_reading_leaves_no_map(w):
    w.connect(docs_url=DOCS)
    w.put("kho", old_map([op_row("GET", "/cu")]))

    async def slow(request):
        del w.fields["kho"]                              # the app deletes the connection first, its map after
        assert w.maps.delete("kho") is True
        return 200, {}, json.dumps(oas({"/moi": {"get": {}}}))
    w.routes[DOCS] = slow
    answer = w.refresh()
    assert answer == {"ok": False, "error": "The connection was deleted, so no API map was saved."}
    assert not w.file().exists() and w.leftovers() == []
    assert w.refresh() == answer and w.seen[-1].url == DOCS      # already gone: said before any request


@case("L2-24")
def liveness_check_and_write_share_the_delete_lock(w):
    w.connect(docs_url=DOCS)
    w.serve(DOCS, oas({"/a": {"get": {}}}))
    held = []

    def exists(cid):
        def probe():
            free = w.maps.store.lock.acquire(blocking=False)
            held.append(not free)
            if free:
                w.maps.store.lock.release()
        other = threading.Thread(target=probe)
        other.start()
        other.join()
        return True
    w.deps.connection_exists = exists
    assert w.refresh()["ok"] and held[-1] is True        # a delete arriving now waits, then removes the new map
    w.deps.connection_exists = lambda cid: 1 / 0         # a vault that cannot answer counts as "still there"
    assert w.refresh()["ok"]
    w.deps.get_fields = lambda cid: 1 / 0                # a broken vault counts as no fields at all
    assert w.maps.status("kho")["host"] == "" and w.refresh()["ok"] is False


@case("5.3-4", "L2-6", "10.7")
def file_ceiling_trims_detail_before_operations(w):
    assert store.MAX_FILE_BYTES == 8 * 1024 * 1024
    w.connect(docs_url=DOCS)
    shared = {"parameters": {f"P{i}": {"name": f"p{i}", "in": "query", "description": "d" * 300} for i in range(100)}}
    one = {"get": {"summary": "s" * 300, "parameters": [{"$ref": f"#/components/parameters/P{i}"} for i in range(100)]}}
    w.serve(DOCS, oas({f"/m{i}": one for i in range(1500)}, components=shared))
    answer = w.refresh()
    data = w.stored()
    assert answer["ok"] and answer["truncated"] is True and answer["operations"] == 1500 == len(data["operations"])
    assert w.file().stat().st_size <= store.MAX_FILE_BYTES and len(data["operations"][0]["summary"]) == 300
    assert data["operations"][0]["params"][0] == {"name": "p0", "in": "query", "required": False, "type": "string", "description": ""}
    w.serve(DOCS, oas({"/it": {"get": {}}}))
    assert w.refresh()["truncated"] is False             # the next read fits: flag off


@case("5.3-4", "L2-5", "10.7")
def at_the_ceiling_exactly_and_one_byte_over(w):
    w.connect()
    body = {"content_type": "application/json", "required": True, "schema": {"type": "object", "required": ["a"], "properties": {
        "a": {"type": "object", "description": "d" * 300, "properties": {"sau": {"type": "string"}}}}}}
    ops = [op_row("GET", "/hoc", "learned", summary="x" * 300), op_row("POST", "/file", body=body, summary="y" * 300),
           op_row("GET", "/san", "preset", summary="z" * 300, params=[{"name": "p", "in": "query", "description": "d" * 300}])]
    exact = len(store.encode(old_map([{**ops[0], "verified": True}] + ops[1:])))     # size once the mark is set
    for ceiling, cut in ((exact, False), (exact - 2, True)):      # "true" itself saves the first byte
        w.maps.store.max_file_bytes = ceiling
        w.put("kho", old_map(ops))
        assert w.maps.mark_verified("kho", "GET", "/hoc") is True
        data = w.stored()
        assert data["truncated"] is cut and len(data["operations"]) == 3 and w.file().stat().st_size <= ceiling
    assert data["operations"][1]["body"]["schema"] == {"type": "object", "required": ["a"], "properties": {
        "a": {"type": "object", "properties": {"sau": {"type": "string"}}}}}      # words go before fields
    assert data["operations"][2]["params"][0]["description"] == "d" * 300       # first step only touches bodies
    w.maps.store.max_file_bytes = 1300                   # detail alone cannot do it: operations go, weakest source first
    w.put("kho", old_map(ops))
    assert w.maps.mark_verified("kho", "POST", "/file") is True
    assert facts(w.stored()) == [("POST", "/file", "openapi", True), ("GET", "/san", "preset", False)]
    assert w.stored()["truncated"] is True and w.maps.count("kho") == 2


# ---- 5.4 when the map is read --------------------------------------------

@case("5.4-1", "5.4-2", "L2-25", "7-4")
def after_save_decides(w):
    w.connect()
    w.put("kho", old_map([op_row("GET", "/cu")], auth={"style": "X: {key}", "note": "", "apply": True}))
    fields, plan = dict(w.fields["kho"]), w.maps.after_save
    assert plan("moi", None, fields) == "skip"                                  # not a custom API connection
    w.connect("moi")
    assert plan("moi", None, fields) == "fresh"                                 # just connected
    assert plan("kho", fields, {**fields, "name": "Tên khác", "api_key": "k2", "auth_style": "X: {key}"}) == "skip"
    assert plan("kho", fields, {**fields, "base_url": f"  {BASE} ", "docs_url": " "}) == "skip"
    assert plan("kho", fields, {**fields, "docs_url": DOCS}) == "reread" and w.file().exists()
    assert plan("kho", fields, {**fields, "base_url": ROOT + "/api/v3"}) == "reread" and w.maps.auth_style("kho") == "X: {key}"
    assert plan("kho", fields, {**fields, "base_url": "https://phan-mem-khac.vn/api"}) == "fresh"
    assert not w.file().exists() and w.maps.auth_style("kho") == "" and w.maps.count("kho") is None    # example 4


@case("L2-22", "5.4-2")
def fresh_reread_drops_the_old_map_even_when_it_fails(w):
    w.connect()
    w.put("kho", old_map([op_row("GET", "/cu")]))
    assert w.refresh()["ok"] is False and paths_of(w.stored()) == ["GET /cu"]   # plain refresh failed: old map intact
    assert w.refresh(fresh=True)["ok"] is False and not w.file().exists()


@case("5.4-4", "7-3", "8", "M-1")
def guessed_key_style_switches_on_only_for_new_connections(w):
    def serve(name):
        w.serve(DOCS, oas({"/a": {"get": {}}}, components={"securitySchemes": {"k": {"type": "apiKey", "in": "header", "name": name}}}))
    w.connect(docs_url=DOCS)
    serve("X-Api-Key")
    w.put("kho", old_map([]))                            # an older connection, running on its Bearer default
    answer = w.refresh()
    assert (answer["auth_style"], answer["auth_applied"]) == ("X-Api-Key: {key}", False) and w.maps.auth_style("kho") == ""
    answer = w.refresh(fresh=True)                       # a new connection with the field left blank
    assert answer["auth_applied"] is True and w.maps.auth_style("kho") == "X-Api-Key: {key}"
    assert w.refresh()["auth_applied"] is True           # same guess again: stays on
    serve("X-Khac")
    answer = w.refresh()
    assert (answer["auth_style"], answer["auth_applied"]) == ("X-Khac: {key}", False) and w.maps.auth_style("kho") == ""
    w.fields["kho"]["auth_style"] = "X-Rieng: {key}"     # the owner chose: never switched on, shown as owner's
    answer = w.refresh(fresh=True)
    assert (answer["auth_applied"], answer["auth_owner"], answer["auth_style"]) == (False, True, "X-Khac: {key}")
    w.fields["kho"]["auth_style"] = ""
    assert w.refresh(fresh=True)["auth_applied"] is True and w.maps.drop_guess("kho") is True
    status = w.maps.status("kho")
    assert (status["auth_style"], status["auth_applied"]) == ("X-Khac: {key}", False)
    assert w.maps.auth_style("kho") == "" and w.maps.drop_guess("kho") is False and w.maps.drop_guess("nope") is False


@case("5.4-3", "L2-23", "4.2")
def refresh_route_and_busy(w):
    w.connect(docs_url=DOCS)
    running = {"now": 0, "most": 0}

    async def slow(request):
        running["now"] += 1
        running["most"] = max(running["most"], running["now"])
        running["asked"].set()
        await running["gate"].wait()
        running["now"] -= 1
        return 200, {}, json.dumps(oas({"/a": {"get": {}}}))
    w.routes[DOCS] = slow

    async def scene():
        running["gate"], running["asked"] = asyncio.Event(), asyncio.Event()
        first = asyncio.create_task(w.maps.route_refresh("kho"))
        await running["asked"].wait()
        assert w.maps.refreshing == {"kho"}
        busy = await w.maps.route_refresh("kho")
        queued = asyncio.create_task(w.maps.reread("kho"))       # the background job waits for its turn
        await asyncio.sleep(0)                                   # enough for it to start and queue up
        running["gate"].set()
        return await first, busy, await queued
    real, service.time.time = time.time, lambda: 1_800_000_000.0     # the two reads may end in different seconds
    try:
        first, busy, queued = asyncio.run(scene())
    finally:
        service.time.time = real
    assert first["ok"] is True and first["operations"] == 1 and first == w.maps.route_status("kho") == queued
    assert busy["ok"] is False and busy["busy"] is True and busy["error"] and set(busy) == {"ok", "busy", "error"}
    assert queued["ok"] and running["most"] == 1 and w.maps.refreshing == set()


@case("L2-26", "6")
def heavy_work_runs_off_the_event_loop(w):
    w.connect(docs_url=DOCS)
    w.serve(DOCS, "openapi: 3.0.0\n#json:" + json.dumps(oas({"/a": {"get": {"summary": KEY}}})))
    loop_thread = []

    async def scene():
        loop_thread.append(threading.get_ident())
        return await w.maps.reread("kho")
    assert asyncio.run(scene())["ok"] and len(w.threads) >= 1 and loop_thread[0] not in w.threads


# ---- 5.5 search and lookup, 10.3 outward face ----------------------------

@case("5.5-1", "L2-10", "M-3")
def search(w):
    w.connect()
    need = {"name": "ma_khach", "in": "query", "required": True}
    ops = [op_row("GET", "/invoices", operation_id="listInvoices", summary="Danh sách hoá đơn", tags=["Kế toán"]),
           op_row("POST", "/invoices", summary="Tạo hoá đơn mới", params=[need, {"name": "ghi_chu", "in": "query"}],
                  body={"content_type": "application/json", "schema": {}, "required": True}),
           op_row("GET", "/khachhang/{id}", "learned", True, summary="Xem khách", params=[{"name": "id", "in": "path", "required": True}]),
           op_row("DELETE", "/kho/{id}", summary="Xoá kho"), 7]
    w.put("kho", old_map(ops))

    def find(query, limit=10):
        return [row["op"] for row in w.maps.search("kho", query, limit)]
    both = ["GET /invoices", "POST /invoices"]
    assert find("hoá đơn") == both == find("hoa don") == find("HOÁ  ĐƠN") == find("invoice") == find("invoices")
    assert find("list invoice") == both and find("listInvoices")[0] == "GET /invoices"   # camelCase splits in two words
    assert words("listInvoices") == ["list", "invoice"] == words("list invoices")
    assert find("ke toan") == ["GET /invoices"] and find("ma_khach")[0] == "POST /invoices"
    assert find("khach") == ["GET /khachhang/{id}", "POST /invoices"] and find("khachhang/{id}")[0] == "GET /khachhang/{id}"
    assert find("delete") == ["DELETE /kho/{id}"] and find("khong co gi") == []
    assert find("hoa don", 1) == ["GET /invoices"] and find("hoa don", 0) == [] and find("") == both + ["GET /khachhang/{id}", "DELETE /kho/{id}"]
    rows = w.maps.search("kho", "invoice khach", 10)
    assert rows == w.maps.search("kho", "invoice khach", 10) and rows[0] == {
        "op": "POST /invoices", "summary": "Tạo hoá đơn mới", "required": ["ma_khach", "body"], "source": "openapi", "verified": False}
    assert rows[2] == {"op": "GET /khachhang/{id}", "summary": "Xem khách", "required": ["id"], "source": "learned", "verified": True}
    assert w.maps.search("nope", "a", 5) == []


@case("5.5-2", "L2-7", "L2-8", "L2-9", "10.9-9", "M-4", "M-5")
def lookup_and_mark(w):
    w.connect()
    ops = [op_row("GET", "/khach/{id}", summary="một"), op_row("GET", "/khach/moi"), op_row("GET", "/phieu/{ma}"),
           op_row("GET", "/phieu/{ma}/dong/{so}"), op_row("POST", "/khach/{id}"), op_row("GET", "/{loai}/{id}"),
           op_row("GET", "/tep/{ten}.json"), op_row("GET", "https://thu.kholanh.vn/ngoai/{id}"), op_row("GET", "/")]
    w.put("kho", old_map(ops))

    def find(call):
        return (w.maps.find("kho", call) or {}).get("path")
    assert find("GET /khach/15") == "/khach/{id}" and find("GET /khach/moi") == "/khach/moi"
    assert find("get phieu/12/?trang=2") == "/phieu/{ma}"                              # example 9
    assert find("GET /phieu/12/dong/3#cuoi") == "/phieu/{ma}/dong/{so}" and find("GET /phieu/12/dong") is None
    assert find("/khach/15") == "/khach/{id}" and find("khach/moi?x=1") == "/khach/moi"  # no method means GET
    assert w.maps.find("kho", "post /khach/15")["method"] == "POST" and find("DELETE /khach/15") is None
    assert find("GET /kho/15") == "/{loai}/{id}" and find("GET /khach/{id}") == "/khach/{id}"
    assert find("GET /tep/bao-cao.json") == "/tep/{ten}.json" and find("GET /tep/bao-cao.txt") == "/{loai}/{id}"
    assert find("GET https://THU.kholanh.vn/ngoai/7?x=1") == "https://thu.kholanh.vn/ngoai/{id}"
    assert find("GET /") == "/" and find("") == "/" and find("GET /a/b/c") is None and w.maps.find("nope", "GET /") is None
    copied = w.maps.find("kho", "GET /khach/15")
    assert copied == ops[0]
    copied["summary"] = "đổi"
    assert w.maps.find("kho", "GET /khach/15")["summary"] == "một"
    assert w.maps.mark_verified("kho", "get", "khach/15/?a=1#b") is True and w.stored()["operations"][0]["verified"] is True
    before = w.file().read_bytes(), w.file().stat().st_mtime_ns
    assert w.maps.mark_verified("kho", "GET", "/khach/16") is False                    # already marked
    assert w.maps.mark_verified("kho", "PUT", "/khach/16") is False and w.maps.mark_verified("kho", "GET", "/a/b/c") is False
    assert before == (w.file().read_bytes(), w.file().stat().st_mtime_ns) and w.maps.status("kho")["verified"] == 1


@case("L2-1", "10.7")
def connection_id_is_1_to_64_safe_characters(w):
    for cid in ("a", "A_b-9", "x" * 64):
        w.connect(cid)
        w.put(cid, old_map([op_row("GET", "/a")]))
        assert w.maps.count(cid) == 1 and w.maps.status(cid)["exists"] is True
    for cid in ("", "x" * 65, "a/b", "../kho", "a.b", "kho json", "khó", None, 5):
        w.custom.add(cid)
        assert w.maps.count(cid) is None and w.maps.search(cid, "a", 5) == [] and w.maps.find(cid, "GET /a") is None
        assert w.maps.mark_verified(cid, "GET", "/a") is False and w.maps.auth_style(cid) == ""
        assert w.maps.delete(cid) is False and w.maps.status(cid)["exists"] is False and w.maps.drop_guess(cid) is False
        assert w.refresh(cid) == {"ok": False, "error": "The connection id is not valid."}
        assert w.maps.route_status(cid)["ok"] is False and w.maps.after_save(cid, None, {}) == "skip"
    assert w.seen == [] and w.maps.refreshing == set()   # refused before any network call


@case("L2-3")
def broken_files_count_as_no_map(w):
    w.connect()
    for junk in ("{not json", "[1, 2]", '{"operations": {"a": 1}}', '"text"', "", '{"version": 1}'):
        w.put("kho", junk)
        assert w.maps.count("kho") is None and w.maps.status("kho")["exists"] is False
        assert w.maps.search("kho", "a", 5) == [] and w.maps.find("kho", "GET /a") is None
        assert w.maps.mark_verified("kho", "GET", "/a") is False and w.maps.auth_style("kho") == ""
    w.put("kho", '{"operations": [3, null, "x", {"method": "get", "path": "/a"}, [1]], "auth": 5, "sources": "x"}')
    assert w.maps.count("kho") == 1 and w.maps.find("kho", "GET /a") == {"method": "get", "path": "/a"}
    assert w.maps.search("kho", "a", 5) == [{"op": "GET /a", "summary": "", "required": [], "source": "", "verified": False}]
    assert w.maps.status("kho")["operations"] == 1 and w.maps.status("kho")["by_source"] == {"openapi": 1}


@case("L2-4", "M-2")
def delete_removes_map_and_leftover_temp_file(w):
    w.connect()
    w.put("kho", old_map([op_row("GET", "/a")]))
    leftover = w.file().with_name("kho.json.tmp")
    leftover.write_text("{", encoding="utf-8")           # an earlier version crashed half-way
    assert w.maps.count("kho") == 1 and w.maps.delete("kho") is True
    assert not w.file().exists() and not leftover.exists() and w.maps.count("kho") is None
    leftover.write_text("{", encoding="utf-8")
    assert w.maps.delete("kho") is False and not leftover.exists() and w.maps.delete("chua-co") is False


@case("10.8", "8", "M-1", "4.1")
def file_written_by_version_1_175_reads_whole(w):
    w.connect()
    rich = op_row("POST", "/phieu", operation_id="taoPhieu", summary="Tạo phiếu", tags=["Kho"], verified=True,
                  params=[{"name": "kho", "in": "query", "required": True, "type": "string", "description": "mã kho"}],
                  body={"content_type": "application/json", "required": True, "schema": {
                      "type": "object", "properties": {"dong": {"type": "array", "items": {"$ref": "Dong"}}}}})
    plain = op_row("PUT", "/ghi-chu", body={"content_type": "text/plain", "example": "ghi chú"})
    original = old_map([rich, plain, op_row("GET", "/hoc", "learned")], spec_truncated=True, truncated=True,
                       auth={"style": "X-Kho-Key: {key}", "note": "", "apply": True})
    w.put("kho", json.dumps(original, indent=2, ensure_ascii=True))      # older writer: indented, escaped
    assert w.maps.auth_style("kho") == "X-Kho-Key: {key}" and w.maps.count("kho") == 3
    assert w.maps.find("kho", "POST /phieu") == rich and w.maps.find("kho", "PUT /ghi-chu") == plain
    status = w.maps.status("kho")
    assert (status["verified"], status["auth_applied"], status["truncated"]) == (1, True, True)
    assert w.maps.search("kho", "tạo phiếu", 3)[0]["required"] == ["kho", "body"]
    assert w.maps.mark_verified("kho", "PUT", "/ghi-chu") is True
    plain["verified"] = True
    assert w.stored() == original and "Tạo phiếu" in w.file().read_text(encoding="utf-8")


@case("10.7", "10.1", "5.5-3", "L2-5")
def old_file_over_8_mb_with_5000_operations(w):
    w.connect()
    params = [{"name": f"p{j}", "in": "query", "required": False, "type": "string", "description": "mô tả " * 10} for j in range(5)]
    ops = [op_row("GET", f"/nhom{i % 40}/muc{i}/{{id}}", summary=f"Xem mục {i}", verified=i % 2 == 0, params=params)
           for i in range(5000)]
    text = json.dumps(old_map(ops), indent=1)
    assert 8_000_000 <= len(text.encode("utf-8")) <= store.MAX_FILE_BYTES, len(text)   # "up to 8 MB", old layout
    w.put("kho", text)
    assert w.maps.count("kho") == 5000 and w.maps.status("kho")["verified"] == 2500
    assert w.maps.find("kho", "GET /nhom7/muc4967/15")["summary"] == "Xem mục 4967"      # first use may be slow

    def thousand_calls():
        for i in range(1000):
            assert w.maps.find("kho", f"GET /nhom{i % 40}/muc{i}/99?x=1")["path"] == f"/nhom{i % 40}/muc{i}/{{id}}"
            assert w.maps.status("kho")["operations"] == 5000 and w.maps.auth_style("kho") == ""
        assert w.maps.search("kho", "xem muc 4321", 3)[0]["op"] == "GET /nhom1/muc4321/{id}"
    assert quickest(thousand_calls) < 5                  # every API call does this: about 1 ms each here
    assert w.maps.mark_verified("kho", "GET", "/nhom1/muc1/5") is True
    data = w.stored()
    assert len(data["operations"]) == 5000 and sum(op["verified"] for op in data["operations"]) == 2501
    assert data["truncated"] is False and w.file().stat().st_size <= store.MAX_FILE_BYTES


@case("10.1")
def only_a_few_maps_stay_in_memory(w):
    for n in range(5):
        w.connect(f"k{n}")
        w.put(f"k{n}", old_map([op_row("GET", f"/a{n}")]))
        assert w.maps.find(f"k{n}", f"GET /a{n}") and w.maps.status(f"k{n}")["operations"] == 1
    assert len(w.maps.store._cache) == store.CACHE_MAPS == 2
    assert [w.maps.count(f"k{n}") for n in range(5)] == [1] * 5 and len(w.maps.store._cache) == 2
    for n in range(5):                                   # the menu does not push maps out of memory
        assert w.maps.status(f"k{n}")["exists"] is True
    assert list(w.maps.store._cache) == ["k3", "k4"]


# ---- corrections of loi-noi.md, one or more cases per item ---------------

PM = {"name": "P", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"}


def postman(*requests):
    return {"info": PM, "item": [{"name": f"R{i}", "request": r} for i, r in enumerate(requests)]}


@case("L2-18", "item 1")
def file_without_a_server_lies_under_the_base_url(w):
    def stored(path, **top):
        return paths_of(read({"openapi": "3.0.0", "paths": {path: {"get": {}}}, **top}))
    for top in ({}, {"servers": []}, {"servers": [{}]}, {"servers": [{"description": "x"}, 5]}):
        assert stored("/phieu", **top) == ["GET /phieu"] == stored("/api/v2/phieu", **top)
        assert stored("/api/v20/phieu", **top) == ["GET /api/v20/phieu"] and stored("/api/v2", **top) == ["GET /"]
    swagger = {"swagger": "2.0", "paths": {"/phieu": {"get": {}}, "/api/v2/don": {"get": {}}}}
    assert paths_of(read(swagger)) == ["GET /phieu", "GET /don"]
    assert paths_of(read({**swagger, "host": "kholanh.vn"})) == [f"GET {ROOT}/phieu", "GET /don"]      # declared: outside
    w.connect()
    w.serve(BASE + "/openapi.json", {"openapi": "3.0.0", "paths": {"/phieu": {"get": {}}}})
    assert w.refresh()["ok"] and w.maps.find("kho", "GET /phieu/")["path"] == "/phieu"


@case("L2-17", "item 2")
def postman_base_path_is_never_repeated(w):
    same = ["{{may}}/api/v2/phieu", "{{giao_thuc}}://{{may}}/api/v2/phieu", "thu.kholanh.vn/api/v2/phieu",
            {"host": ["thu", "kholanh", "vn"], "path": ["api", "v2", "phieu"]}, {"host": ["{{may}}"], "path": ["api", "v2", "phieu"]},
            {"host": "thu.kholanh.vn", "path": "/api/v2/phieu"}, "{{may}}/phieu", "https://{{may}}/phieu", "{{may}}phieu",
            "{{may}}:8080/api/v2/phieu", "thu.kholanh.vn:443/api/v2/phieu", "https://kholanh.vn/api/v2/phieu", "/phieu",
            {"raw": "{{may}}/api/v2/phieu", "host": ["{{may}}"], "path": ["api", "v2", "phieu"]}]
    for url in same:
        assert paths_of(read(postman({"url": url}))) == ["GET /phieu"], url
    assert paths_of(read(postman({"url": "{{may}}/api/v20/phieu"}))) == ["GET /api/v20/phieu"]
    assert paths_of(read(postman({"url": "thu.kholanh.vn/khac/phieu"}))) == [f"GET {ROOT}/khac/phieu"]


@case("L2-18", "item 3")
def servers_of_one_path_win(w):
    own = [{"url": "https://khac.vn/x"}, {"url": "https://THU.kholanh.vn/bao-cao"}]
    doc = oas({"/ngay": {"servers": own, "get": {}, "post": {}}, "/phieu": {"get": {}}, "/trong": {"servers": [], "get": {}},
               "/tuong-doi": {"servers": [{"url": "/api/v2/con"}], "get": {}}})
    assert paths_of(read(doc)) == [f"GET {ROOT}/bao-cao/ngay", f"POST {ROOT}/bao-cao/ngay", "GET /phieu", "GET /trong",
                                   "GET /con/tuong-doi"]


@case("L2-34", "L2-20", "item 4")
def allowed_values_of_a_parameter_are_visible(w):
    def described(param, kind="openapi3", **parts):
        doc = oas({"/a": {"get": {"parameters": [param]}}}, components={"schemas": parts})
        if kind == "swagger2":
            doc = {"swagger": "2.0", "basePath": "/api/v2", "paths": {"/a": {"get": {"parameters": [param]}}}}
        (row,) = read(doc)["operations"][0]["params"]
        assert set(row) == {"name", "in", "required", "type", "description"}
        return row["description"]
    base, two = {"name": "tt", "in": "query"}, {"type": "string", "enum": ["moi", "da_duyet"]}
    assert described({**base, "schema": two, "description": "Trạng\n thái"}) == "Allowed values: moi | da_duyet. Trạng thái"
    assert described({**base, **two}, "swagger2") == "Allowed values: moi | da_duyet."
    assert described({**base, "type": "array", "items": two}, "swagger2") == "Allowed values: moi | da_duyet."
    long = described({**base, "schema": two, "description": "d" * 5000})
    assert "moi | da_duyet" in long and long.count("d" * 300) == 1
    ref = {"$ref": "#/components/schemas/TT"}
    for schema in (ref, {"allOf": [ref]}, {"anyOf": [ref, {"type": "null"}]}, {"type": "array", "items": ref}):
        assert described({**base, "schema": schema}, TT=two).startswith("Allowed values: moi | da_duyet")
    values = described({**base, "schema": {"enum": [None, True] + [f"g{i}" for i in range(1, 25)]}})
    assert "true | g1 |" in values and "g19." in values and "g20" not in values and "first 20" in values
    exactly = described({**base, "schema": {"enum": list(range(20))}})
    assert exactly.startswith("Allowed values: 0 | 1 |") and exactly.endswith("| 19.")
    w.connect()
    w.serve(BASE + "/openapi.json", oas({"/a": {"get": {"parameters": [{**base, "schema": two}]}}}))
    assert w.refresh()["ok"] and "da_duyet" in w.maps.find("kho", "GET /a")["params"][0]["description"]


@case("L2-35", "item 5")
def postman_body_with_bare_variables_is_json(w):
    def body(raw):
        return read(postman({"method": "POST", "url": "{{u}}/a", "body": {"mode": "raw", "raw": raw}}))["operations"][0]["body"]
    good = body('{"ma": {{ma_phieu}}, "ten": "{{ten}}", "dong": [{"sl": {{sl}}}], "chu": "a \\" {{x}} b"}')
    assert good["content_type"] == "application/json" and list(good["schema"]["properties"]) == ["ma", "ten", "dong", "chu"]
    assert list(good["schema"]["properties"]["dong"]["items"]["properties"]) == ["sl"]
    for text in ("{{ca_than}}", "xin chào {{ten}}", '{"ma": {{ma}'):
        assert body(text) == {"content_type": "text/plain", "example": text}


@case("L2-35", "L2-17", "item 6")
def postman_forms_and_switched_off_rows(w):
    off = {"key": "tat", "disabled": True}
    rows = [{"key": "ten", "type": "text", "description": "Tên\n phiếu"}, {"key": "tep", "type": "file", "description": {"content": "Ảnh"}},
            {"key": "bat", "disabled": False}, off]
    form, coded = (read(postman({"method": "POST", "url": {"raw": "{{u}}/a?tat=1&b=2", "path": ["a"], "query": [{"key": "b"}, off]},
                                 "header": [{"key": "X-B"}, off], "body": {"mode": mode, mode: rows}}))["operations"][0]
                   for mode in ("formdata", "urlencoded"))
    assert form["body"]["schema"]["properties"] == {"ten": {"type": "string", "description": "Tên phiếu"},
                                                    "tep": {"type": "file", "description": "Ảnh"}, "bat": {"type": "string"}}
    assert list(coded["body"]["schema"]["properties"]) == ["ten", "tep", "bat"]
    assert [p["name"] for p in form["params"]] == ["b", "X-B"]


@case("L2-35", "item 7")
def words_stay_on_one_line(w):
    messy = "  Xem \r\n\t một   phiếu\u2028ngay "
    doc = oas({"/a": {"get": {"summary": messy, "parameters": [{"name": "p", "in": "query", "description": messy}]},
                      "post": {"description": "\n ---\n\n Tạo   phiếu \nBài dài", "requestBody": {"content": {"application/json": {
                          "schema": {"type": "object", "description": messy, "properties": {"x": {"description": messy}}}}}}},
                      "put": {"summary": " \n", "description": "Sửa"}}})
    get, put, post = read(doc)["operations"]
    clean = "Xem một phiếu ngay"
    assert get["summary"] == clean == get["params"][0]["description"] and (post["summary"], put["summary"]) == ("Tạo phiếu", "Sửa")
    schema = post["body"]["schema"]
    assert schema["description"] == clean == schema["properties"]["x"]["description"]
    pm = read({"info": PM, "item": [{"name": messy, "request": "{{u}}/a"}, {"request": {"url": "{{u}}/b", "description": "Một\nHai"}}]})
    assert [op["summary"] for op in pm["operations"]] == [clean, "Một"]


@case("L2-35", "item 8")
def only_methods_the_api_tool_can_send(w):
    item = {m: {} for m in ("get", "head", "options", "post", "put", "patch", "delete", "trace", "query")}
    allowed = {"GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"}
    for doc in (oas({"/a": item}), {"swagger": "2.0", "paths": {"/a": item}},
                postman(*({"method": m, "url": "{{u}}/a"} for m in [*item, "PURGE", "COPY", "{{m}}"]))):
        assert {op["method"] for op in read(doc)["operations"]} == allowed
    assert paths_of(read(postman({"url": "{{u}}/a"}, {"method": "", "url": "{{u}}/b"}))) == ["GET /a", "GET /b"]


@case("L2-35", "item 9")
def percent_encoded_references_are_followed(w):
    parts = {"Phieu Nhap": {"type": "object", "properties": {"ma": {"type": "string"}, "cha": {"$ref": "#/components/schemas/Phieu%20Nhap"}}},
             "a/b~c": {"type": "integer"}, "Giu%20Nguyen": {"type": "boolean"}}
    refs = {"a": "Phieu%20Nhap", "b": "a~1b~0c", "c": "Giu%20Nguyen", "d": "a%2Fb%7Ec"}
    body = {"type": "object", "properties": {k: {"$ref": "#/components/schemas/" + v} for k, v in refs.items()}}
    doc = oas({"/a": {"post": {"requestBody": {"content": {"application/json": {"schema": body}}}}}}, components={"schemas": parts})
    got = read(doc)["operations"][0]["body"]["schema"]["properties"]
    assert got["a"]["properties"] == {"ma": {"type": "string"}, "cha": {"$ref": "Phieu Nhap"}}
    assert got["b"] == {"type": "integer"} and got["c"] == {"type": "boolean"}


@case("L2-36", "5.5-1", "10.1", "item 10")
def questions_written_as_sentences(w):
    ops = shop_map()
    w.connect()
    w.put("kho", old_map(ops))
    assert len(KINDS) == 30 and w.maps.count("kho") == 1350
    index = store.Index(ops)
    for name, questions in shop_questions().items():
        assert ranks(index, ops, questions) == [1] * 30, name
    row = w.maps.search("kho", "I want to delete the order with this id", 5)[0]
    assert row["op"] == "DELETE /admin/orders/{order_id}"

    def thirty_questions():
        for kind in KINDS:
            assert w.maps.search("kho", f"deleted {kind}", 10)[0]["op"] == f"DELETE /admin/{many(kind)}/{{{kind}_id}}"
    assert quickest(thirty_questions) < 3
    ops = own_map()                                      # other words, Vietnamese too; before this change 8 of 18
    index = store.Index(ops)
    assert ranks(index, ops, OWN_QUESTIONS).count(1) >= 17
    for query in ("xoá cửa hàng", "xoa cua hang", "deleting the cửa hàng"):
        assert ranks(index, ops, [(query, "DELETE /cua-hang/{id}")]) == [1], query
    assert index.search("tôi muốn", 5) == [] and index.search("", 2) == [0, 1]


@case("L2-26", "item 11")
def disk_work_and_status_stay_off_the_event_loop(w):
    w.connect(docs_url=DOCS)
    w.put("kho", old_map([op_row("GET", "/cu")]))
    w.serve(DOCS, oas({"/a": {"get": {}}}))
    where = {}
    for name in ("delete", "load", "write", "summary"):
        def spy(*args, _real=getattr(w.maps.store, name), _name=name, **kwargs):
            where.setdefault(_name, set()).add(threading.get_ident())
            return _real(*args, **kwargs)
        setattr(w.maps.store, name, spy)

    async def scene():
        return threading.get_ident(), await w.maps.reread("kho", True)
    loop_thread, answer = asyncio.run(scene())
    assert answer["ok"] and answer["operations"] == 1 and set(where) == {"delete", "load", "write", "summary"}
    assert loop_thread not in set().union(*where.values()) | w.threads


@case("L2-37", "item 12")
def service_without_a_description_costs_little(w):
    async def nothing(request):
        w.seen.append(request)
        return httpx.Response(404, text="no")
    w.handle = nothing
    w.connect()
    own_time = quickest(w.refresh)                       # the 0.3 s an answer takes is counted, not waited for
    w.seen.clear()
    assert "No API description" in w.refresh()["error"] and len(w.seen) == 15 and own_time + len(w.seen) * 0.3 < 5
    asked = [str(r.url) for r in w.seen]
    for place in ("openapi.json", "swagger.json", "v3/api-docs", "swagger/v1/swagger.json"):
        assert f"{ROOT}/{place}" in asked, place
    w = World()                                          # a docs link and an old place count too, and so do redirects
    w.connect(docs_url=DOCS)
    w.put("kho", old_map([], sources=[{"kind": "openapi3", "source": "openapi", "url": BASE + "/rieng.json", "fetched_at": 1}]))
    assert not w.refresh()["ok"] and len(w.seen) == 15 and BASE + "/rieng.json" in [str(r.url) for r in w.seen]

    async def login(request):
        return (200, {}, "<html>") if request.url.path == "/login" else (302, {"location": f"/login?next={request.url.path}"}, "")
    w.routes = type("Everywhere", (dict,), {"get": lambda self, url: login})()
    w.seen.clear()
    assert not w.refresh()["ok"] and len(w.seen) <= 15


@case("L2-37", "5.1-1", "item 12")
def refresh_still_knows_where_the_map_came_from(w):
    w.connect()
    place = ROOT + "/tai-lieu/rieng.json"
    w.serve(place, oas({"/a": {"get": {}}}))

    def source(url, kind="openapi"):
        w.seen.clear()
        w.put("kho", old_map([], sources=[{"kind": "openapi3", "source": kind, "url": url, "fetched_at": 1},
                                          {"kind": "x", "source": "learned", "url": "hoc", "fetched_at": 2}]))
        return w.refresh()["ok"], {str(r.url) for r in w.seen}
    assert source(place)[0] is True
    for url in ("https://khac.vn/rieng.json", ROOT + "/tai-lieu/***.json", ""):        # another server, or a hidden key
        ok, asked = source(url)
        assert not ok and url not in asked and len(asked) == 15
    assert source(place, "preset")[0] is False


@case("L2-38", "item 13", "5.3-4")
def small_file_that_swells_stays_small_in_memory(w):
    for shape in ("flat", "wrapped"):
        w = World()
        w.connect(docs_url=DOCS, base=ROOT)
        text = json.dumps(swelling_spec(shape))
        assert len(text) < 1_000_000
        w.serve(DOCS, text)
        answer, peak = traced(w.refresh)
        assert answer["ok"] and peak < 60_000_000, (shape, peak)
        assert answer["operations"] == 600 and answer["truncated"] is True
        for op in w.stored()["operations"]:
            schema = op["body"]["schema"]
            fields = schema["properties"] if shape == "flat" else next(iter(schema["properties"].values()))["properties"]
            assert len(fields) == 400 and fields["truong_399"] == {"type": "string"}        # every field, only words went


@case("L2-20", "5.3-4", "item 13")
def ordinary_files_lose_nothing_and_cuts_are_marked(w):
    def body(*widths):
        node = {"type": "string", "description": "mô tả", "enum": ["a", "b"]}
        for width in reversed(widths):
            node = {"type": "object", "properties": {f"t{i}": node for i in range(width)}, "required": ["t0"]}
        return {"content": {"application/json": {"schema": node}}}
    w.connect(docs_url=DOCS, base=ROOT)
    w.serve(DOCS, oas({f"/m{i}": {"post": {"requestBody": body(10, 10, 10)}} for i in range(40)}, servers=[]))
    answer = w.refresh()
    schema = w.maps.find("kho", "POST /m39")["body"]["schema"]
    leaf = schema["properties"]["t9"]["properties"]["t9"]["properties"]["t9"]
    assert answer["truncated"] is False and leaf == {"type": "string", "description": "mô tả", "enum": ["a", "b"]}
    assert spec.BODY_NODES == 1 + 10 + 100 + 1000
    w.serve(DOCS, oas({"/m": {"post": {"requestBody": body(1110)}}}, servers=[]))
    assert w.refresh()["truncated"] is False
    w.serve(DOCS, oas({"/m": {"post": {"requestBody": body(1111)}}}, servers=[]))
    assert w.refresh()["truncated"] is True


@case("M-4", "item 13")
def looked_up_operation_shares_nothing_with_the_map(w):
    w.connect(docs_url=DOCS, base=ROOT)
    w.serve(DOCS, swelling_spec("flat", 2, 3))
    assert w.refresh()["ok"]
    first = w.maps.find("kho", "POST /muc0")["body"]["schema"]["properties"]
    first["truong_0"]["type"] = "đổi"
    assert first["truong_1"]["type"] == "string" == w.maps.find("kho", "POST /muc1")["body"]["schema"]["properties"]["truong_0"]["type"]


@case("L2-40", "5.6", "item 17")
def server_sentences_use_the_names_on_the_page(w):
    seen = []
    for file in Path(spec.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "_say":
                seen.append(ast.unparse(node.args[0]))
    vietnamese = " ".join(seen).lower()
    assert len(seen) >= 10 and "khoá" not in vietnamese and "khóa" not in vietnamese
    w.connect()
    w.deps.pick = lambda vi, en: vi
    error = w.refresh()["error"]
    assert "Kết nối lại (đăng nhập / đổi key)" in error and "Link tài liệu hoặc file OpenAPI/Postman" in error
    assert "làm mới bản đồ api" in vietnamese


@case("M-5", "M-4", "L2-7", "5.2-2", "item 18")
def full_addresses_are_compared_by_origin(w):
    w.connect(base="https://api.kholanh.vn/v2", docs_url=DOCS)
    for written in ("https://api.kholanh.vn/bao-cao", "https://API.kholanh.vn:443/bao-cao"):     # the second: an old file
        w.put("kho", old_map([op_row("GET", written), op_row("GET", "https://api.kholanh.vn/bao-cao/{nam}")]))
        assert w.maps.find("kho", "GET https://api.kholanh.vn/bao-cao")["path"] == written
        assert w.maps.find("kho", "GET https://Api.kholanh.vn:443/bao-cao/2026?x=1")["path"].endswith("{nam}")
        assert w.maps.find("kho", "GET /bao-cao") is None and w.maps.find("kho", "GET https://api.kholanh.vn:8443/bao-cao") is None
        assert w.maps.mark_verified("kho", "GET", "https://api.kholanh.vn/bao-cao") is True
        assert w.maps.mark_verified("kho", "GET", "https://api.kholanh.vn/bao-cao") is False
    w.serve(DOCS, oas({"/bao-cao": {"get": {}}}, servers=[{"url": "https://ten:mat@API.kholanh.vn:443/"}]))
    assert w.refresh()["ok"] and facts(w.stored()) == [("GET", "https://api.kholanh.vn/bao-cao", "openapi", True)]


@case("L2-41", "L2-2", "item 18")
def login_in_an_address_goes_nowhere_but_to_its_server(w):
    login, docs_login = "ten-chu:mat-khau-goc", "doc-gia:mat-tai-lieu"
    words_never = [*login.split(":"), basic(login), *docs_login.split(":"), basic(docs_login)]
    w.connect(base=f"https://{login}@thu.kholanh.vn/api/v2", docs_url=DOCS.replace("//", f"//{docs_login}@"))

    async def guarded(request):
        good = request.headers.get("authorization") == "Basic " + basic(docs_login)
        return (200, {}, json.dumps(oas({"/a": {"get": {"summary": f"mẫu {login} {basic(login)}".replace("ten-chu:", "")}}}))) if good else (401, {}, "")
    w.routes[DOCS] = guarded

    def clean(answer):
        text = json.dumps(answer, ensure_ascii=False) + (w.file().read_text(encoding="utf-8") if w.file().exists() else "")
        return not [word for word in words_never if word in text]

    async def strip(request):                            # routes are written without the login
        key = str(request.url).split("?")[0].replace(f"{docs_login}@", "")
        w.seen.append(request)
        route = w.routes.get(key)
        if callable(route):
            status, headers, body = await route(request)
            return httpx.Response(status, headers=headers, content=body)
        return httpx.Response(404)
    w.handle = strip
    answer = w.refresh()
    assert answer["ok"] and clean(answer) and answer["host"] == "thu.kholanh.vn" and answer["source_url"] == DOCS
    assert w.stored()["sources"][-1]["url"] == DOCS
    w.put("kho", old_map([], sources=[{"kind": "x", "source": "openapi", "url": DOCS.replace("//", f"//{docs_login}@")}]))
    assert w.maps.status("kho")["source_url"] == DOCS                  # an older file may still carry it
    del w.routes[DOCS]
    w.seen.clear()
    w.maps.delete("kho")
    answer = w.refresh()
    assert not answer["ok"] and clean(answer)
    assert all(r.headers["authorization"] == "Basic " + basic(login) for r in w.sent_to("thu.kholanh.vn"))
    assert "Basic " + basic(login) not in [r.headers.get("authorization") for r in w.sent_to("tai-lieu.vn")]
    w.fields["kho"]["base_url"] = f"https://{login}/x@hong"           # not an address at all
    assert clean(w.maps.status("kho")) and clean(w.refresh())


@case("4.1", "7-2", "item 18")
def escaped_forms_of_a_key_are_masked(w):
    key = 'kl/9c"x y'
    w.connect(docs_url=DOCS, api_key=key)
    forms = [key, quote(key, safe=""), quote_plus(key), json.dumps(key)[1:-1], json.dumps(key)[1:-1].replace("/", "\\/")]
    w.serve(DOCS, oas({f"/a{i}": {"get": {"summary": f"mẫu {form} hết"}} for i, form in enumerate(forms)}))
    assert w.refresh()["ok"] and [op["summary"] for op in w.stored()["operations"]] == ["mẫu *** hết"] * len(forms)


def shared_text_files(text, count, part=1):
    """Files in which `count` paths use one long text, or a `part` of it where several places need it."""
    some, here = text[:len(text) // part], {"$ref": "#/x/a"}

    def file(op, method="get", kind=("openapi", "3.0.0"), **parts):
        return {kind[0]: kind[1], "paths": {f"/p{i}": here for i in range(count)}, "x": {"a": {method: op}, **parts}}
    yield file({"summary": text})
    yield file({"description": text})
    yield file({"tags": [text]})
    yield file({"parameters": [{"$ref": "#/x/p"}]}, p={"name": "a", "in": "query", "description": text})
    listed = file({}, e={"enum": [text, "b"]})
    listed["paths"] = {f"/p{i}": {"get": {"parameters": [{"name": "a", "in": "query", "schema": {"$ref": "#/x/e"}}]}} for i in range(count)}
    yield listed
    yield file({"requestBody": {"content": {"application/json": {"schema": {
        "type": "object", "description": some, "properties": {"a": {"description": some, "enum": [some]}}}}}}}, "post")
    yield file({"description": some, "tags": [some], "parameters": [{"name": "a", "in": "formData", "description": some}]},
               "post", ("swagger", "2.0"))
    yield {"info": PM, "item": [{"name": text, "item": [{"name": "a", "request": f"{{{{u}}}}/p{i}"} for i in range(count)]}]}


@case("L2-42", "L2-35", "10.7", "item 20")
def long_shared_texts_are_read_once(w):
    size = 5 * 1024 * 1024
    for text in ("Tao phieu " * (size // 10), " " * size + "Xem phieu", "\n" * (size // 2 - 20) + "Xem phieu\nhai"):
        for number, doc in enumerate(shared_text_files(text, 5000, 3)):
            w.connect(docs_url=DOCS, base=ROOT)
            w.serve(DOCS, json.dumps(doc))
            took = quickest(w.refresh)
            assert took < 3 and w.maps.count("kho") == 5000, (text[:10], number, took)
            assert w.maps.delete("kho")
    w.serve(DOCS, list(shared_text_files("\n" * 2_000_000 + " -- \n Xem   phieu \nhai", 2))[1])
    assert w.refresh()["ok"] and w.maps.find("kho", "GET /p1")["summary"] == "Xem phieu"     # still the first line that says something


@case("L2-42", "4.1", "7-2", "item 20")
def key_across_the_cut_leaves_nothing_behind(w):
    key = 'kl/9c"x-😀-bi-mat'
    w.connect(docs_url=DOCS, api_key=key, base=ROOT)
    forms = [key, quote(key, safe=""), json.dumps(key)[1:-1].replace("/", "\\u002f")]
    for form in forms:
        for start in (300 - len(form), 301 - len(form), 290, 299, 300):
            text = "".join(chr(97 + i % 26) for i in range(start)) + form + " phan sau" * 50
            wanted = (text[:start] + "***")[:300] if start < 300 else text[:300]
            for number, doc in enumerate(shared_text_files(text, 1)):
                w.serve(DOCS, doc)
                assert w.refresh()["ok"]
                (op,) = w.stored()["operations"]
                raw = json.dumps(op, ensure_ascii=False)
                assert wanted in raw and form[:3] not in raw.replace(wanted, ""), (form, start, number, raw)
    early = f"mau {key} " + "d" * 400                    # a key wholly before the cut: stored as it always was
    w.serve(DOCS, next(shared_text_files(early, 1)))
    assert w.refresh()["ok"] and w.stored()["operations"][0]["summary"] == early[:300].replace(key, "***")


@case("L2-26", "10.7", "5.1-4")
def reading_stops_when_nobody_waits_any_more(w):
    looks = []
    reader = SpecReader(oas({f"/p{i}": {"get": {}} for i in range(50)}), "/", ROOT, "thu.kholanh.vn",
                        expired=lambda: looks.append(1) or len(looks) > 10)
    try:
        reader.read()
        raise AssertionError("read to the end")
    except TimeoutError:
        assert len(reader.ops) == 10


@case("L2-36", "5.5-1", "10.1", "item 21")
def questions_for_a_whole_list_find_it(w):
    ops = shop_map()
    index = store.Index(ops)
    for row in QUESTIONS["cua_hang"]:
        got = shop_ranks(index, ops, row["cau"], row["dung"])
        assert got.count(1) >= row["san_dung_dau"] and 30 - got.count(0) >= max(row["san_trong_10"], row.get("dich_trong_10", 0)), row
    ops = library_map()
    index = store.Index(ops)
    for row in QUESTIONS["so_do_hai"]:
        (got,) = ranks(index, ops, [(row["cau"], row["dung"])])
        assert 0 < got <= row["san_hang"], row
    assert [(q, r) for (q, _), r in zip(LIBRARY_QUESTIONS, ranks(index, ops, LIBRARY_QUESTIONS)) if r != 1] == []
    rows = [op_row("GET", "/lists"), op_row("GET", "/lists/{id}"), op_row("POST", "/lists")]      # lists as things
    assert [ranks(store.Index(rows), rows, [(q, "GET /lists")]) for q in ("get all lists", "show me the list")] == [[1], [1]]


@case("L2-43", "5.1-5", "L2-40", "item 22")
def error_sentences_fit_a_phone(w):
    host = "api.kho-lanh-mien-nam.vn"
    assert len(host) == 24
    for number, pick in enumerate((lambda vi, en: vi, lambda vi, en: en)):
        w.deps.pick = pick
        button, field = (("Kết nối lại (đăng nhập / đổi key)", "Link tài liệu hoặc file OpenAPI/Postman"),
                         ("Sign in again or change key", "Link to the docs or an OpenAPI/Postman file"))[number]
        w.connect(base=f"https://{host}/v1")
        none = w.refresh()["error"]
        assert host in none and button in none and field in none and len(none) <= 150, (len(none), none)
        w.fields["kho"]["docs_url"] = DOCS
        said = {none}
        for body, status, word in (("<html>", 200, field), (" " * (fetch.MAX_SPEC_BYTES + 1), 200, "10 MB"), ("", 404, "link")):
            w.serve(DOCS, body, status)
            error = w.refresh()["error"]
            assert word in error and len(error) <= 150, (len(error), error)
            said.add(error)
        assert len(said) == 4                            # each trouble has its own sentence


@case("L2-43", "L2-40", "4.2", "item 27")
def long_host_names_are_shortened_in_sentences_only(w):
    longest = ".".join(["api-rat-dai" + "x" * 52, "m" * 63, "n" * 63, "o" * 50, "kholanh.vn"])
    assert len(longest) == 253
    for pick in (lambda vi, en: vi, lambda vi, en: en):
        w.deps.pick = pick
        for host in ("a.vn", "api.kho-lanh-mien-nam.vn", "api.kho-lanh-mien-nam-1.vn", "thu." + "z" * 40 + ".kholanh.com.vn", longest):
            for port in ("", ":65535"):
                w.connect(base=f"https://{host}{port}/v1")
                said = w.refresh()["error"]
                assert len(said) <= 150 and pick("Kết nối lại (đăng nhập / đổi key)", "Sign in again or change key") in said, (len(said), said)
                assert pick("Link tài liệu hoặc file OpenAPI/Postman", "Link to the docs or an OpenAPI/Postman file") in said
                assert w.maps.status("kho")["host"] == host + port and ("…" in said or host + port in said and len(host + port) <= 27)
                if "…" in said:
                    head, tail = said[:said.index(port + ". ")].split()[-1].split("…")      # 27: what the longer sentence leaves
                    assert len(host + port) > 27 and host.startswith(head) and len(head) >= 3 and tail.endswith(host[-10:]), said


@case("L2-44", "10.7", "item 25")
def addresses_up_to_8000_bytes_stay_whole_and_longer_ones_go(w):
    for size in (8000, 8001, 100_000):
        for place, doc, wanted in long_files(size, 3):
            if place.startswith(("server", "basePath", "one path")):
                count, cut, paths = kept(doc)
                whole = max(BASE_LENGTH + len(path) for path in paths)
                assert count == wanted + (place == "one path" and size == 8000) and whole <= 8000, (place, size, count)
                assert "host" in place or cut is (size > 8000) and (size > 8000 or whole == 8000), (place, size, whole)
        for url in ("{{u}}/%s", "https://a.vn/%s", {"path": ["%s"]}, {"raw": "{{u}}/%s?a=1", "path": "%s"}):
            long = "b" * (size - BASE_LENGTH - 1)
            paths = ["/" + long, "/ngan"] if size == 8000 else ["/ngan"]
            assert kept(postman({"url": json.loads(json.dumps(url).replace("%s", long))}, {"url": "{{u}}/ngan"})) == (
                len(paths), size > 8000, paths)
    assert kept({"openapi": "3.0.0", "paths": {"/" + "ạ" * n: {"get": {}} for n in (2662, 2663)}})[:2] == (1, True)     # 3 bytes each
    w.connect()
    w.put("kho", old_map([op_row("GET", "/cu")]))
    for place in (BASE + "/openapi.json", DOCS):                     # found on the server itself, then behind the docs link
        w.serve(place, oas({"/" + "a" * 9000: {"get": {}}}))
        error = w.refresh()["error"]
        assert "Could not read the description file" in error and "aaa" not in error and paths_of(w.stored()) == ["GET /cu"]
        w.routes.clear()
        w.fields["kho"]["docs_url"] = DOCS


@case("L2-44", "L2-20", "item 25")
def names_up_to_300_characters_stay_whole_and_longer_ones_go(w):
    for name in ("t" * 300, "t" * 301):
        fits, stays = len(name) == 300, [n for n in (name, "b") if len(n) <= 300]

        def fields(op):
            return list(((op["body"] or {}).get("schema") or {}).get("properties", {}))
        for place in ("query", "header", "formData", "path"):
            for needed in (False, True):
                rows = [{"name": name, "in": place, "required": needed}, {"name": "b", "in": place}]
                result = read({"swagger": "2.0", "paths": {"/a": {"post": {"parameters": rows}}, "/con": {"get": {}}}})
                gone, op = not fits and (needed or place == "path"), result["operations"][0]
                assert paths_of(result) == ["POST /a", "GET /con"][gone:] and result["spec_truncated"] is not fits, (place, needed)
                assert gone or [p["name"] for p in op["params"]] + fields(op) == stays, (place, needed)
        body = {"type": "object", "required": [name, "b"], "properties": {name: {"type": "string"}, "b": {"$ref": "#/x/" + name}}}
        result = read(oas({"/a": {"post": {"requestBody": {"content": {"application/json": {"schema": body}}}}}}))
        schema = result["operations"][0]["body"]["schema"]
        assert list(schema["properties"]) == stays == schema["required"] and schema["properties"]["b"] == ({"$ref": name} if fits else {})
        rows = [{"key": name}, {"key": "b"}]
        result = read(postman({"method": "POST", "url": {"raw": "{{u}}/a", "query": rows}, "header": rows,
                               "body": {"mode": "formdata", "formdata": rows}}, {"url": "{{u}}/:" + name}))
        op = result["operations"][0]
        assert [p["name"] for p in op["params"]] == stays * 2 and fields(op) == stays and len(result["operations"]) == 1 + fits


@case("L2-44", "L2-5", "10.7", "item 25")
def files_with_very_long_addresses_stay_light(w):
    w.connect(docs_url=DOCS, base="https://a.vn")
    for size, unit in ((8000, "a"), (100_000, "a"), (5_000_000, "a"), (100_000, "/"), (3_000_000, "{a}")):
        for place, doc, wanted in long_files(size, 5000, unit):
            if place in ("servers", "variable used 200 times", "one path", "Postman raw", "shared body field"):
                w.serve(DOCS, json.dumps(doc))
                took, (answer, peak) = quickest(w.refresh), traced(w.refresh)
                assert took < 3 and peak < 60_000_000, (size, unit, place, took, peak)
                assert size == 8000 or not wanted or answer["operations"] == wanted, (size, unit, place, answer)
    needs = {"get": {"parameters": [{"name": "a" * 301, "in": "query", "required": True}]}}
    for bad, item, others in (("a" * 9_000_000, {"get": {}}, 4999), ("bo", needs, 5000)):      # the others do not suffer
        w.serve(DOCS, oas({"/" + bad: item, **{f"/p{i}": {"get": {}} for i in range(others)}}, servers=[]))
        assert w.refresh()["operations"] == others and w.stored()["truncated"] is True


@case("L2-36", "5.5-1", "item 26")
def questions_about_many_find_the_list_and_orders_stay_orders(w):
    ops = shop_map()
    index = store.Index(ops)
    for text, right in SHOP_MANY:
        got = shop_ranks(index, ops, text, right)
        assert 0 not in got and (got == [1] * 30 or text == "everything about the {ten}"), (text, got)
    for ops, asked, most in ((library_map(), LIBRARY_MANY, 3), (own_map(), OWN_MANY, 1)):
        assert all(0 < place <= most for place in ranks(store.Index(ops), ops, asked))
    assert ranks(store.Index(ops), ops, [("which rooms were cleaned", "GET /v1/rooms")]) == [2]    # the state's own operation is first


@case("L2-36", "item 28")
def orders_with_unknown_verbs_find_their_operation(w):
    for lang, ops in (("viet", vietnamese_map()), ("anh", shop_map())):
        index = store.Index(ops)
        for row in QUESTIONS[f"bao_lam_{lang}"]:
            texts = filled(row["cau"], lang == "viet")
            got = ranks(index, ops, list(zip(texts, filled(row["dung"], lang == "viet"))))
            assert len(got) - got.count(0) >= max(row["san_trong_10"], row.get("dich_trong_10", 0)), (row, got)
            guessed, real = [set(index.search(text, 10)) for text in texts], store.asked_words
            store.asked_words = lambda *args: (real(*args)[0], [])           # no guess at what the question wants
            try:
                assert [set(index.search(text, 10)) for text in texts] == guessed, row      # it orders, it never removes
            finally:
                store.asked_words = real


@case("L2-36", "item 28")
def a_named_kind_is_whole_in_the_first_ten(w):
    for lang, ops in (("viet", vietnamese_map()), ("anh", shop_map())):
        index = store.Index(ops)
        five = list(zip(*[filled(one, lang == "viet") for one in QUESTIONS["du_bo"][f"bo_{lang}"]]))
        for row in QUESTIONS["du_bo"][lang]:
            asked = list(zip(filled(row["cau"], lang == "viet"), five))
            assert len(asked) - len(missing(index, ops, asked)) >= row["dich_du_bo"], (row, missing(index, ops, asked))
            assert ranks(index, ops, [(text, want[0]) for text, want in asked]).count(1) >= row.get("san_danh_sach_dau", 0), row
    for ops, asked in whole_questions():                 # other maps: missing operations, bare summaries, verbs in paths
        assert missing(store.Index(ops), ops, asked) == []
    assert len(store.Index(ops).search("blorf the order", 3)) == 3


@case("L2-36", "item 28")
def a_kind_named_in_full_beats_a_shared_word(w):
    ops = vietnamese_map()                               # it has 'phiếu nhập' and 'ghi chú' as well
    index = store.Index(ops)
    for text, slug in (("nhập đơn hàng", "don-hang"), ("nhap san pham hom nay", "san-pham"), ("ghi hoá đơn", "hoa-don"),
                       ("ghi hoá đơn cho khách", "hoa-don"), ("lập đơn hàng mới cho khách", "don-hang"), ("nhập phiếu nhập", "phieu-nhap")):
        wanted = [f"{m} /{slug}{tail}" for m, tail in (("GET", ""), ("POST", ""), ("GET", "/{id}"), ("PUT", "/{id}"), ("DELETE", "/{id}"))]
        assert missing(index, ops, [(text, wanted)]) == [], text
        assert all(ops[pos]["path"].startswith("/" + slug) for pos in index.search(text, 10)), text
    ops = [op_row("GET", "/order"), op_row("GET", "/the", summary="Danh sách thẻ"), op_row("POST", "/the")]
    index = store.Index(ops)
    assert index.search("blorf the order", 10)[0] == 0 and set(index.search("zưng thẻ", 10)) == {1, 2}      # 'the' is no 'thẻ'


@case("L2-45", "item 29")
def badly_made_maps_are_searched_in_time(w):             # each in a process of its own that is stopped when it hangs
    for which in ("chain of one word, 500", "50 chains of 100", "5,000 kinds of one name", "8 MB of paths, new words", "everything 300 long",
                  "a segment of 1,000 own words", "one segment, 2,600 holes", "a word of 7,900 vowels"):
        tries = (bad_map(which, patience=20) for _ in range(3))
        assert any(not too_slow(which, got) for got in tries), which         # also: a typed path comes first, lookups are right


@case("L2-45", "item 29")
def work_grows_with_the_length_of_paths_not_its_square(w):
    for shape in GROWING:
        got = growth(shape)
        assert not grows_too_fast(shape, got), (shape, got)
    slow, fair = lambda n: sum(1 for _ in range(n) for _ in range(n)), lambda n: sum(1 for _ in range(n))
    for work, bad in ((slow, True), (fair, False)):      # the count itself: right from a function's first run, and it sees a square
        first, again, twice = (steps(lambda: work(n)) for n in (100, 100, 200))
        assert first / again == 1 and grows_too_fast("30 paths of one word", [twice / first]) is bad, (first, again, twice)


@case("L2-45", "item 29")
def far_words_may_go_but_no_operation_does(w):
    ops = chain(5000, lambda i: f"tu{i}") + [op_row("GET", "/tep/{ten}-{so}.json", summary="tệp " * 74 + "cuối")]
    index, last = store.Index(ops), len(ops) - 1
    assert index.size == len(ops) and sum(len(op["path"]) for op in ops) > store.READ_MAX
    for pos in (0, 700, last - 1):
        path = ops[pos]["path"]
        assert index.lookup("GET", path + "/?x=1") == pos and index.lookup("GET", path + "/a") in (None, pos + 1)
        assert index.search("GET " + path, 3)[0] == index.search(path, 1)[0] == pos
    assert index.search(f"tu{last - 1}", 1) == [last - 1] and index.search("cuối", 1) == [last]      # a path is read from its end
    assert index.lookup("GET", "/tep/a-b-1.json") == last and index.lookup("GET", "/tep/a-.json") is None
    assert index.lookup("GET", "/tep/-1.json") is None and index.lookup("GET", "/tep/a-1.jso") is None


def main():
    failed = 0
    for codes, fn in CASES:
        try:
            fn(World())
            print(f"ok    {fn.__name__}  [{' '.join(codes)}]")
        except Exception:
            failed += 1
            print(f"FAIL  {fn.__name__}  [{' '.join(codes)}]")
            import traceback
            traceback.print_exc()
        finally:
            while World.made:
                shutil.rmtree(World.made.pop(), ignore_errors=True)
    print(f"{len(CASES) - failed}/{len(CASES)} cases passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
