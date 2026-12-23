"""Custom API connector: call any HTTP API with a base address and a key.

Two tools (api_request, api_search), eight shared helpers (S-1 to S-8 in
cach-noi.md). Imports nothing from the host app: everything comes in through
Wiring and Connection.
"""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import re
import time
from dataclasses import dataclass, field
from email.utils import mktime_tz, parsedate_tz
from functools import cached_property
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Any, Awaitable, Callable, Iterable, Optional
from urllib.parse import (parse_qsl, quote, quote_plus, unquote, urlencode, urljoin, urlsplit,
                          urlunsplit)

AI_CHAR_LIMIT = 24_000
AI_READ_BYTES = 2 * 1024 * 1024
CODE_READ_BYTES = 3 * 1024 * 1024
TIMEOUT_SECONDS = 60
MAX_REDIRECTS = 5
SEARCH_DEFAULT, SEARCH_MAX, SEARCH_MIN = 10, 30, 1
NOTES_LIMIT = 1500
MASK = "***"
MASK_MIN_LENGTH = 4
ERROR_DETAIL_LIMIT = 300

READ_METHODS = ("GET", "HEAD", "OPTIONS")
METHODS = READ_METHODS + ("POST", "PUT", "PATCH", "DELETE")
BODY_FORMATS = ("json", "form", "raw")
EXAMPLE_BASE = "https://api.example.com/v1"

_DEFAULT_PORTS = {"http": 80, "https": 443}
_LOCAL_SUFFIXES = (".localhost", ".local", ".lan", ".internal", ".home.arpa")
_REDIRECT_CODES = (301, 302, 303, 307, 308)
_TRANSPORT_HEADERS = ("host", "content-length", "transfer-encoding", "connection")
_OVERRIDE_HEADERS = ("x-http-method-override", "x-http-method", "x-method-override")
_TEXT_MARKERS = ("json", "xml", "javascript", "x-www-form-urlencoded")
_HEADER_NAME = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_FULL_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://")
_PLACEHOLDER = re.compile(r"\{(?:api_)?key\}")
_PARAM_STYLE = re.compile(r"\??\s*([A-Za-z0-9_.\-\[\]]+)\s*=\s*(.*)")
_BASIC_STYLE = re.compile(r"(?i)basic\s")
_SHORT_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "\b": "b", "\f": "f", "\n": "n", "\r": "r", "\t": "t"}
_CHARSET = re.compile(r"charset\s*=\s*\"?([\w.:\-]+)", re.I)

Pick = Callable[[str, str], str]


class CustomApiError(Exception):
    """A refusal already worded for the owner, without the ERROR: prefix."""


class TransportTimeout(Exception):
    """Raised by a transport when the API did not answer in time."""


@dataclass
class Reply:
    """What a transport hands back. Header names are lower case.

    set_cookies holds one item per Set-Cookie header: joined with commas they
    could not be told apart from the comma inside an expiry date.
    """
    status: int
    headers: dict
    body: bytes = b""
    truncated: bool = False
    set_cookies: list = field(default_factory=list)


@dataclass
class SchemaHooks:
    """The five operations of the API map unit (M-1 to M-5). All may be slow."""
    auth_style: Callable[[str], str]
    count: Callable[[str], Optional[int]]
    search: Callable[[str, str, int], list]
    detail: Callable[[str, str], Optional[dict]]
    mark_verified: Callable[[str, str, str], Any]


@dataclass
class Connection:
    fields: dict
    connection_id: Optional[str] = None
    tool_prefix: str = ""


@dataclass
class Wiring:
    pick: Pick
    reader_is_code: Callable[[], bool]
    code_char_limit: Callable[[], int]
    schema: Optional[SchemaHooks] = None


@dataclass
class KeyPlacement:
    headers: dict
    params: dict
    secrets: list


# ---- S-8: the one replaceable network path -------------------------------

Transport = Callable[[str, str, dict, Optional[bytes], float, int], Awaitable[Reply]]
_transport: Optional[Transport] = None


def set_transport(transport: Optional[Transport] = None) -> Optional[Transport]:
    """S-8. Plug a fake network (None restores httpx). Returns the previous one."""
    global _transport
    previous, _transport = _transport, transport
    return previous


async def send(method: str, url: str, *, headers: Optional[dict] = None,
               content: Optional[bytes] = None, timeout: float = TIMEOUT_SECONDS,
               max_bytes: int = AI_READ_BYTES) -> Reply:
    """One HTTP exchange, no redirects followed, at most max_bytes of body."""
    transport = _transport or _httpx_transport
    return await transport(method, url, dict(headers or {}), content, timeout, max_bytes)


async def _httpx_transport(method, url, headers, content, timeout, max_bytes) -> Reply:
    import httpx  # late import: tests and other units run without it
    # httpx keeps no cookies of its own: it cannot re-send one with accents and would raise.
    no_cookies = CookieJar(DefaultCookiePolicy(allowed_domains=[]))
    try:
        async with httpx.AsyncClient(follow_redirects=False, timeout=timeout, cookies=no_cookies) as client:
            # UTF-8, so a cookie with accents goes back the way it came.
            sent = {k: v.encode("utf-8") for k, v in headers.items()}
            async with client.stream(method, url, headers=sent, content=content) as resp:
                data = bytearray()
                if method != "HEAD":
                    async for chunk in resp.aiter_bytes():
                        data += chunk
                        if len(data) > max_bytes:  # stop downloading, keep the head
                            break
                names = {k.lower(): v for k, v in resp.headers.items() if k.lower() != "set-cookie"}
                return Reply(resp.status_code, names, bytes(data[:max_bytes]), len(data) > max_bytes,
                             resp.headers.get_list("set-cookie"))
    except httpx.TimeoutException as exc:
        raise TransportTimeout(str(exc)) from exc


# ---- S-1, S-2: base address and origins ----------------------------------

def _field(fields: Any, name: str) -> str:
    value = fields.get(name) if isinstance(fields, dict) else None
    return str(value).strip() if value is not None else ""


def origin_of(url: str) -> tuple:
    """S-2. (scheme, lower-case host, port); the scheme's default port if none."""
    try:
        parts = urlsplit(str(url).strip())
        port = parts.port
    except ValueError:
        return ("", "", None)
    scheme = parts.scheme.lower()
    return (scheme, (parts.hostname or "").lower(), port or _DEFAULT_PORTS.get(scheme))


def is_local_host(host: str) -> bool:
    """True when plain http to this host cannot leave the machine or home network."""
    host = host.lower().strip("[]").rstrip(".")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if "." in host:
            return host.endswith(_LOCAL_SUFFIXES)
        # A lone number or 0x... is an IP in disguise, possibly a public one.
        return bool(re.fullmatch(r"(?!0x)[a-z0-9_\-]*[a-z][a-z0-9_\-]*", host))
    mapped = getattr(address, "ipv4_mapped", None)
    return not (mapped or address).is_global


def resolve_base(fields: dict, pick: Pick) -> tuple:
    """S-1. (base address ending in '/', without any login, its origin), or CustomApiError."""
    bad = CustomApiError(pick(
        f'Ô "Địa chỉ gốc (base URL) của API" chưa đúng. Ví dụ dạng đúng: {EXAMPLE_BASE}',
        f'"Base URL of the API" is not valid. A correct one looks like: {EXAMPLE_BASE}'))
    scheme, host, port = origin_of(_field(fields, "base_url"))
    if scheme not in _DEFAULT_PORTS or not host:
        raise bad
    if scheme == "http" and not is_local_host(host):
        raise CustomApiError(pick(
            "Địa chỉ http:// chỉ dùng được cho máy này và mạng nhà. Ra internet thì key sẽ đi "
            "không mã hoá, hãy dùng https://.",
            "http:// is accepted only for this machine and the home network. On the internet "
            "the key would travel unencrypted: use https://."))
    netloc = f"[{host}]" if ":" in host else host
    if port != _DEFAULT_PORTS[scheme]:
        netloc += f":{port}"
    path = urlsplit(_field(fields, "base_url")).path
    return f"{scheme}://{netloc}{path if path.endswith('/') else path + '/'}", (scheme, host, port)


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _base_login(fields: dict) -> tuple:
    """(password, base64 of 'name:password') from https://name:password@host, or ()."""
    try:
        parts = urlsplit(_field(fields, "base_url"))
        name, password = unquote(parts.username or ""), unquote(parts.password or "")
    except ValueError:
        return ()
    return (password, _b64(f"{name}:{password}")) if name or password else ()


# ---- S-3, S-4, S-7: where the key and the owner's headers go --------------

def is_header_name(name: Any) -> bool:
    """S-7. True for an HTTP token (RFC 9110 field name)."""
    return isinstance(name, str) and bool(_HEADER_NAME.fullmatch(name))


def _overlay(target: dict, layer: dict) -> None:
    """Put layer on top of target; header names clash without regard to case."""
    for name, value in layer.items():
        for old in [k for k in target if k.lower() == name.lower()]:
            del target[old]
        target[name] = value


def extra_headers(fields: dict) -> dict:
    """S-4. The owner's 'Name: value' lines; blank, # and broken lines are skipped."""
    found: dict = {}
    for line in _field(fields, "extra_headers").splitlines():
        name, colon, value = line.strip().partition(":")
        if colon and not name.startswith("#") and is_header_name(name.strip()):
            _overlay(found, {name.strip(): value.strip()})
    return found


def _place_key(style: str, key: str, pick: Pick) -> KeyPlacement:
    def placed(template: str) -> tuple:
        # Basic needs base64; a key without ':' was already encoded by the owner.
        value = _b64(key) if _BASIC_STYLE.match(template) and ":" in key else key
        return _PLACEHOLDER.sub(lambda _match: value, template), list(dict.fromkeys((key, value)))
    as_param = _PARAM_STYLE.fullmatch(style)
    if as_param and _PLACEHOLDER.search(as_param.group(2)):
        text, secrets = placed(as_param.group(2))
        return KeyPlacement({}, {as_param.group(1): text}, secrets)
    name, colon, template = (part.strip() for part in style.partition(":"))
    if is_header_name(name) and not colon:
        return KeyPlacement({name: key}, {}, [key])
    if is_header_name(name) and _PLACEHOLDER.search(template):
        text, secrets = placed(template)
        return KeyPlacement({name: text}, {}, secrets)
    raise CustomApiError(pick(
        'Ô "Cách gửi key" chưa đúng mẫu. Hai mẫu đúng: `X-API-Key: {key}` '
        "hoặc `?api_key={key}`.",
        '"Key format" does not match a known pattern. Two correct ones: '
        "`X-API-Key: {key}` or `?api_key={key}`."))


def key_placement(fields: dict, pick: Pick, doc_style: str = "") -> KeyPlacement:
    """S-3. Headers and query parameters carrying the key, plus values to mask.

    The owner's auth_style always wins; doc_style (M-1) only fills an empty field.
    A login inside the base address takes the Authorization header over any of them.
    """
    key = _field(fields, "api_key")
    if not key:
        raise CustomApiError(pick(
            'Ô "API key" còn trống. Hãy điền ở trang Kết nối.',
            '"API key" is missing. Fill it in on the Connections page.'))
    own = _field(fields, "auth_style")
    placement = _place_key(own or "Authorization: Bearer {key}", key, pick)
    if not own and isinstance(doc_style, str) and doc_style.strip():
        try:
            placement = _place_key(doc_style.strip(), key, pick)
        except CustomApiError:
            pass  # the owner did not write it, so a bad pattern is not theirs to fix
    login = _base_login(fields)
    if login:
        _overlay(placement.headers, {"Authorization": "Basic " + login[1]})
        placement.secrets += [v for v in login if v and v not in placement.secrets]
    return placement


# ---- S-5, S-6: masking ---------------------------------------------------

def secret_values(fields: dict, doc_style: str = "") -> list:
    """S-5. Key, its base64 form when one is sent, extra header values, base address login."""
    values = [_field(fields, "api_key")]
    try:
        values += key_placement(fields, lambda vi, en: en, doc_style).secrets
    except CustomApiError:
        pass
    values += [*extra_headers(fields).values(), *_base_login(fields)]
    return list(dict.fromkeys(v for v in values if v))


class _Form:
    """One spelling of a secret. Its JSON-escaped pattern is built only when needed."""

    def __init__(self, text: str) -> None:
        self.text = text

    @cached_property
    def escaped(self) -> re.Pattern:
        """Every character plain or JSON-escaped, each independently of its neighbours."""
        def one(ch: str) -> str:
            units = ch.encode("utf-16-be", "surrogatepass").hex()
            digits = "".join(f"[{d}{d.upper()}]" if d.isalpha() else d for d in units)
            ways = ["".join(r"\\u" + part for part in re.findall(r"(?:\[..\]|\d){4}", digits))]
            if ch in _SHORT_ESCAPES:
                ways.append(r"\\" + re.escape(_SHORT_ESCAPES[ch]))
            if ch != "\\":  # JSON never leaves a backslash bare, and two readings would backtrack
                ways.append(re.escape(ch))
            return f"(?:{'|'.join(ways)})"
        return re.compile("".join(map(one, self.text)))


def _mask_forms(secrets: Iterable) -> list:
    forms = set()
    for value in secrets:
        if isinstance(value, str) and len(value) >= MASK_MIN_LENGTH:
            forms.update((value, quote(value, safe=""), quote_plus(value, safe="")))
    # Long first, so no tail is left behind.
    return [_Form(text) for text in sorted(forms, key=len, reverse=True)]


def _apply(text: str, forms: list) -> str:
    for form in forms:
        if form.text in text:
            text = text.replace(form.text, MASK)
        if "\\" in text:  # maybe a piece of JSON that could not be parsed
            text = form.escaped.sub(MASK, text)
    return text


def redact(text: str, secrets: Iterable) -> str:
    """S-6. Replace every secret (plain, percent-, form- or JSON-escaped) with ***."""
    return _apply(str(text), _mask_forms(secrets))


def _scrub(value: Any, forms: list) -> Any:
    """Mask inside parsed data, so the result is still valid JSON afterwards."""
    if isinstance(value, str):
        return _apply(value, forms)
    if isinstance(value, dict):
        return {_apply(str(k), forms): _scrub(v, forms) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v, forms) for v in value]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        shown = json.dumps(value)
        masked = _apply(shown, forms)
        return value if masked == shown else masked
    return value


def _to_json(top: dict, forms: list) -> str:
    # Top-level names are ours and stay readable; everything under them is masked.
    scrubbed = {name: _scrub(value, forms) for name, value in top.items()}
    return json.dumps(scrubbed, ensure_ascii=False, default=str)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return (f"{text[:limit]}\n[... cut here: {len(text) - limit} more characters not shown. "
            "Ask for less: filter with query parameters or fetch page by page.]")


# ---- request building ----------------------------------------------------

def _is_blank(value: Any) -> bool:
    """Many models send every argument and leave the unused ones empty."""
    return value is None or value == [] or value == {} or (isinstance(value, str) and not value.strip())


def _has_control(text: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _plain(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _pairs(mapping: dict) -> list:
    return [(str(name), _plain(item)) for name, value in mapping.items()
            for item in (value if isinstance(value, (list, tuple)) else [value])]


def _pin(url: str, base: str) -> str:
    """Rebuild url on the base's own scheme and host: the key cannot go elsewhere."""
    root, target = urlsplit(base), urlsplit(url)
    return urlunsplit((root.scheme, root.netloc, target.path or "/", target.query, ""))


def _with_params(url: str, extra: list, auth: dict) -> str:
    """Append parameters; a parameter named like the key's is replaced by the key's."""
    parts = urlsplit(url)
    query = parts.query
    present = parse_qsl(query, keep_blank_values=True)
    if any(name in auth for name, _ in present):
        query = urlencode([(n, v) for n, v in present if n not in auth])
    added = urlencode([(n, v) for n, v in extra if n not in auth] + list(auth.items()))
    return urlunsplit(parts._replace(query="&".join(p for p in (query, added) if p)))


def _target_url(base: str, origin: tuple, path: str, pick: Pick) -> str:
    path = path.strip()
    refused = CustomApiError(pick(
        "Chỉ gọi được địa chỉ cùng giao thức, cùng máy, cùng cổng với địa chỉ gốc "
        f"({base}). Key không được gửi sang máy chủ khác.",
        "Only addresses on the same scheme, host and port as the base address "
        f"({base}) can be called. The key is never sent to another server."))
    if _has_control(path):
        raise CustomApiError(pick("`path` có ký tự xuống dòng hoặc ký tự điều khiển.",
                                  "`path` contains a line break or control character."))
    if path.startswith("//"):
        raise refused
    if _FULL_URL.match(path):
        if origin_of(path) != origin:
            raise refused
        return _pin(path, base)
    return _pin(base + path.lstrip("/"), base)


def _checked_headers(raw: Any, pick: Pick) -> dict:
    if _is_blank(raw):
        return {}
    if not isinstance(raw, dict):
        raise CustomApiError(pick("`headers` phải là một object tên và giá trị.",
                                  "`headers` must be an object of names and values."))
    checked: dict = {}
    for name, value in raw.items():
        text = _plain(value)
        if not is_header_name(name) or isinstance(value, (dict, list)) or _has_control(text):
            raise CustomApiError(pick(
                f"Header `{name}` sai dạng: tên phải là chữ, số, gạch; giá trị không được xuống dòng.",
                f"Header `{name}` is malformed: the name must be a plain token and the value "
                "must not contain a line break."))
        low = name.lower().replace("_", "-")
        if low in _OVERRIDE_HEADERS or "method-override" in low:
            raise CustomApiError(pick(
                f"Header `{name}` bị từ chối: nó đổi phương thức, biến lệnh đọc thành lệnh sửa, xoá. "
                "Hãy dùng đúng `method`.",
                f"Header `{name}` is refused: it overrides the HTTP method and would turn a read "
                "into a write or delete. Use the real `method` instead."))
        if low not in _TRANSPORT_HEADERS:
            _overlay(checked, {name: text})
    return checked


def _encode_body(method: str, body: Any, fmt: Any, pick: Pick) -> tuple:
    """(content bytes or None, default Content-Type or None)."""
    fmt = fmt.strip().lower() if isinstance(fmt, str) and fmt.strip() else None
    if fmt is not None and fmt not in BODY_FORMATS:
        raise CustomApiError(pick("`body_format` chỉ nhận json, form hoặc raw.",
                                  "`body_format` must be json, form or raw."))
    has_body = body is not None and body != ""
    if method in READ_METHODS:
        if has_body:
            raise CustomApiError(pick(
                f"Lệnh đọc ({method}) không được kèm `body`. Muốn gửi dữ liệu thì dùng phương thức ghi.",
                f"A read call ({method}) cannot carry a `body`. Use a write method to send data."))
        return None, None
    if not has_body or (fmt == "form" and _is_blank(body)):
        return None, None
    if fmt == "form":
        if not isinstance(body, dict):
            raise CustomApiError(pick("`body_format` là form thì `body` phải là object.",
                                      "With `body_format` form, `body` must be an object."))
        return urlencode(_pairs(body)).encode("utf-8"), "application/x-www-form-urlencoded"
    text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
    as_json = fmt == "json" or (fmt is None and not isinstance(body, str))
    return text.encode("utf-8"), ("application/json" if as_json else None)


def _map_path(url: str, base: str) -> str:
    """Name of an endpoint in the API map: path under the base, or the full address outside it."""
    path, root = urlsplit(url).path, urlsplit(base).path
    if path + "/" == root:
        return "/"
    if path.startswith(root):
        return "/" + path[len(root):]
    return urlunsplit(urlsplit(url)._replace(query="", fragment=""))  # url was pinned: already normal


class _CookieTrail:
    """Cookies set along one redirect chain (RFC 6265). Lives and dies with the call."""

    def __init__(self) -> None:
        self._kept: dict = {}  # (name, domain, path) -> (value, expiry or None, secure)

    def learn(self, url: str, lines: Iterable) -> None:
        host, now = origin_of(url)[1], time.time()
        for line in lines:
            pair, *rest = str(line).split(";")
            name, equals, value = (part.strip() for part in pair.partition("="))
            attrs = {k.strip().lower(): v.strip() for k, _, v in (item.partition("=") for item in rest)}
            domain = attrs.get("domain", "").lstrip(".").lower()
            foreign = domain and not f".{host}".endswith("." + domain)
            if not name or not equals or foreign or _has_control(pair):
                continue
            path = attrs.get("path", "")
            if not path.startswith("/"):
                path = urlsplit(url).path.rpartition("/")[0] or "/"
            expiry = _cookie_expiry(attrs, now)
            if expiry is not None and expiry <= now:
                self._kept.pop((name, domain, path), None)
            else:
                self._kept[(name, domain, path)] = (value, expiry, "secure" in attrs)

    def attach(self, url: str, headers: dict) -> dict:
        """Headers for this hop. A cookie already written by the owner stays and wins."""
        parts, now = urlsplit(url), time.time()
        name = next((k for k in headers if k.lower() == "cookie"), "Cookie")
        own = headers.get(name, "").strip().rstrip(";")
        taken = {pair.partition("=")[0].strip() for pair in own.split(";")}
        fits = [(path, f"{cookie}={value}") for (cookie, _, path), (value, expiry, secure) in self._kept.items()
                if cookie not in taken and (expiry is None or expiry > now)
                and (parts.scheme == "https" or not secure)
                and (parts.path == path or parts.path.startswith(path.rstrip("/") + "/"))]
        fits.sort(key=lambda fit: -len(fit[0]))  # the most specific path goes first
        return {**headers, name: "; ".join([own] * bool(own) + [pair for _, pair in fits])} if fits else headers


def _cookie_expiry(attrs: dict, now: float) -> Optional[float]:
    """When the cookie dies; None for the whole call. Max-Age beats Expires."""
    try:
        return int(now) + int(attrs["max-age"])
    except (KeyError, ValueError):
        pass
    try:
        return mktime_tz(parsedate_tz(attrs["expires"]))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


# ---- reading the answer --------------------------------------------------

def _decode(data: bytes, content_type: str) -> str:
    declared = _CHARSET.search(content_type)
    try:
        return data.decode(declared.group(1) if declared else "utf-8", errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _read_body(data: bytes, kind: str, content_type: str, forms: list) -> Any:
    if not data:
        return ""
    if kind and not kind.startswith("text/") and not any(m in kind for m in _TEXT_MARKERS):
        return f"[binary data: {len(data)} bytes, not shown]"
    text = _decode(data, content_type)
    if "json" in kind or text.lstrip()[:1] in ("{", "["):
        try:
            return _scrub(json.loads(text), forms)
        except (ValueError, RecursionError):
            pass
    return _apply(text, forms)


def _shape_reply(reply: Reply, method: str, url: str, location: str, read_cap: int,
                 forms: list) -> str:
    content_type = str(reply.headers.get("content-type") or "")
    kind = content_type.split(";")[0].strip().lower()
    data = b"" if method == "HEAD" else reply.body
    answer: dict = {"status": reply.status, "host": origin_of(url)[1], "url": url,
                    "content_type": kind, "body": _read_body(data, kind, content_type, forms)}
    if location:
        answer["location"] = location
    if reply.truncated:
        megabytes = read_cap // (1024 * 1024)
        answer["note"] = (f"Only the first {megabytes} MB of the response body was read; the rest "
                          "was not downloaded. Filter or paginate to get a smaller answer.")
    return _to_json(answer, forms)


# ---- the two tools -------------------------------------------------------

def _tool_names(conn: Connection) -> tuple:
    prefix = str(conn.tool_prefix or "").strip()
    return tuple(f"{prefix}__{name}" if prefix else name for name in ("api_request", "api_search"))


async def _quiet(default: Any, hook: Callable, *args: Any) -> Any:
    """Run a slow hook off the event loop; its failure never breaks the call."""
    try:
        return await asyncio.to_thread(hook, *args)
    except Exception:
        return default


class CustomApi:
    """The connector. Holds no state between calls beyond its wiring."""

    def __init__(self, wiring: Wiring) -> None:
        self.wiring = wiring

    async def _schema_size(self, conn: Connection) -> int:
        schema = self.wiring.schema
        if not schema or not conn.connection_id:
            return 0
        size = await _quiet(None, schema.count, conn.connection_id)
        return size if isinstance(size, int) and not isinstance(size, bool) and size > 0 else 0

    async def list_tools(self, conn: Connection) -> list:
        """MCP tool list. No network, works before the fields are valid."""
        fields = conn.fields if isinstance(conn.fields, dict) else {}
        request_name, search_name = _tool_names(conn)
        try:
            base = resolve_base(fields, lambda vi, en: en)[0]
        except CustomApiError:
            base = _field(fields, "base_url") or "(not set yet)"
            base = "(not valid)" if "@" in base else base  # may hold a login
        size = await self._schema_size(conn)
        docs, notes = _field(fields, "docs_url"), _field(fields, "notes")
        request_text = [
            f"Call the owner's HTTP API. Base address: {base} . `path` is joined under the base "
            "address; a full URL is accepted only on the same scheme, host and port.",
            "The API key and the owner's headers are attached automatically: never ask the "
            "owner for the key and never put a key in path, query, headers or body.",
            "GET, HEAD and OPTIONS only read. POST, PUT, PATCH and DELETE change real data in "
            "the owner's system and need the \"Can do everything\" permission level.",
            f"Find the right endpoint first with {search_name}.",
            "Returns JSON with status, host, url, content_type and body. HTTP 4xx and 5xx come "
            "back the same way, so read what the service says. Long answers are cut: filter "
            "or paginate.",
        ]
        if docs:
            request_text.append(f"API documentation: {docs}")
        if notes:
            cut = " [...]" if len(notes) > NOTES_LIMIT else ""
            request_text.append(f"Owner's notes: {notes[:NOTES_LIMIT]}{cut}")
        search_text = [
            f"Search this connection's API map for endpoints before calling {request_name}.",
            "Pass `query` (a few words; English terms usually match best) for a short list, or "
            "`detail` (\"METHOD /path\"; only a path means GET) for the full parameters and body of "
            "one endpoint.",
            f"`limit`: default {SEARCH_DEFAULT}, maximum {SEARCH_MAX}.",
            f"The API map has {size} endpoints." if size else
            "There is no API map for this connection yet.",
        ]
        forms = _mask_forms(secret_values(fields))
        any_object = {"type": "object", "additionalProperties": True}
        request_schema = {"type": "object", "required": ["path"], "properties": {
            "method": {"type": "string", "enum": list(METHODS), "default": "GET"},
            "path": {"type": "string", "description": "Path under the base address, e.g. /orders?page=1"},
            "query": dict(any_object, description="Query parameters"),
            "body": {"description": "Request body: object, list or text"},
            "body_format": {"type": "string", "enum": list(BODY_FORMATS)},
            "headers": dict(any_object, description="Extra request headers"),
        }}
        search_schema = {"type": "object", "properties": {
            "query": {"type": "string", "description": "Words describing what you need"},
            "limit": {"type": "integer", "minimum": SEARCH_MIN, "maximum": SEARCH_MAX,
                      "default": SEARCH_DEFAULT},
            "detail": {"type": "string", "description": "\"METHOD /path\" of one endpoint"},
        }}
        return [
            {"name": "api_request", "description": _apply(" ".join(request_text), forms),
             "inputSchema": request_schema},
            {"name": "api_search", "description": _apply(" ".join(search_text), forms),
             "inputSchema": search_schema},
        ]

    async def call_tool(self, name: str, arguments: Optional[dict], conn: Connection) -> str:
        """Run one tool. Always returns text; refusals start with 'ERROR: '."""
        pick = self.wiring.pick
        args = arguments if isinstance(arguments, dict) else {}
        fields = conn.fields if isinstance(conn.fields, dict) else {}
        forms = _mask_forms(secret_values(fields))
        for_code = bool(self.wiring.reader_is_code())
        limit = max(AI_CHAR_LIMIT, int(self.wiring.code_char_limit())) if for_code else AI_CHAR_LIMIT
        prefix = str(conn.tool_prefix or "").strip()
        tool = str(name or "")
        if prefix and tool.startswith(prefix + "__"):
            tool = tool[len(prefix) + 2:]
        try:
            if tool == "api_request":
                doc_style = ""
                if self.wiring.schema and conn.connection_id and not _field(fields, "auth_style"):
                    doc_style = await _quiet("", self.wiring.schema.auth_style, conn.connection_id)
                    doc_style = doc_style if isinstance(doc_style, str) else ""
                    forms = _mask_forms(secret_values(fields, doc_style))
                text = await self._request(args, conn, fields, doc_style, forms, for_code)
            elif tool == "api_search":
                text = await self._search(args, conn, fields, forms)
            else:
                raise CustomApiError(pick(
                    f"Không có công cụ `{tool}`. Kết nối này chỉ có api_request và api_search.",
                    f"There is no tool `{tool}`. This connection only has api_request and api_search."))
        except CustomApiError as exc:
            text = "ERROR: " + _apply(str(exc), forms)
        except Exception as exc:  # the caller always gets text back, never a traceback
            detail = _apply(str(exc), forms)[:ERROR_DETAIL_LIMIT]
            text = "ERROR: " + pick(f"Lỗi không lường trước ({type(exc).__name__}): {detail}",
                                    f"Unexpected failure ({type(exc).__name__}): {detail}")
        return _clip(text, limit)

    async def _request(self, args: dict, conn: Connection, fields: dict, doc_style: str,
                       forms: list, for_code: bool) -> str:
        pick = self.wiring.pick
        method = args.get("method")
        method = method.strip().upper() if isinstance(method, str) and method.strip() else "GET"
        if method not in METHODS:
            raise CustomApiError(pick(
                f"Phương thức `{method}` không được nhận. Chỉ nhận: {', '.join(METHODS)}.",
                f"Method `{method}` is not accepted. Use one of: {', '.join(METHODS)}."))
        base, origin = resolve_base(fields, pick)
        placement = key_placement(fields, pick, doc_style)
        path = args.get("path")
        if _is_blank(path):
            path = ""
        elif isinstance(path, (int, float)) and not isinstance(path, bool):
            path = str(path)
        if not isinstance(path, str):
            raise CustomApiError(pick("`path` phải là chữ. Để trống thì gọi chính địa chỉ gốc.",
                                      "`path` must be text. Leave it empty to call the base address."))
        query = {} if _is_blank(args.get("query")) else args["query"]
        if not isinstance(query, dict):
            raise CustomApiError(pick("`query` phải là một object tên và giá trị.",
                                      "`query` must be an object of names and values."))
        content, content_type = _encode_body(method, args.get("body"), args.get("body_format"), pick)
        headers: dict = {"Content-Type": content_type} if content_type else {}
        # Later layers win: the model, then the owner's headers, then the key.
        for layer in (_checked_headers(args.get("headers"), pick), extra_headers(fields),
                      placement.headers):
            _overlay(headers, layer)
        url = _with_params(_target_url(base, origin, path, pick), _pairs(query),
                           placement.params)
        first_url, verb, hops, cookies = url, method, 0, _CookieTrail()
        read_cap = CODE_READ_BYTES if for_code else AI_READ_BYTES
        while True:
            reply = await self._exchange(verb, url, cookies.attach(url, headers), content, read_cap, forms)
            location = str(reply.headers.get("location") or "") if reply.status in _REDIRECT_CODES else ""
            if not location:
                break
            try:
                location = urljoin(url, location)
            except ValueError:
                break
            if origin_of(location) != origin or hops >= MAX_REDIRECTS:
                break  # report where it wanted to go; the key stays here
            hops += 1
            cookies.learn(url, reply.set_cookies)
            if (reply.status == 303 and verb != "HEAD") or (reply.status in (301, 302) and verb == "POST"):
                verb, content = "GET", None
                headers = {k: v for k, v in headers.items() if k.lower() != "content-type"}
            url = _with_params(_pin(location, base), [], placement.params)
        # Parsing and masking megabytes would stall the shared loop.
        text = await asyncio.to_thread(_shape_reply, reply, verb, url, location, read_cap, forms)
        if 200 <= reply.status < 300 and self.wiring.schema and conn.connection_id:
            await _quiet(None, self.wiring.schema.mark_verified, conn.connection_id,
                         method, _map_path(first_url, base))
        return text

    async def _exchange(self, verb: str, url: str, headers: dict, content: Optional[bytes],
                        read_cap: int, forms: list) -> Reply:
        pick = self.wiring.pick
        try:
            return await send(verb, url, headers=headers, content=content,
                              timeout=TIMEOUT_SECONDS, max_bytes=read_cap)
        except (TransportTimeout, asyncio.TimeoutError, TimeoutError):
            raise CustomApiError(pick(
                f"API không trả lời sau {TIMEOUT_SECONDS} giây chờ. Thử lại, hoặc xin ít dữ liệu hơn.",
                f"The API did not answer within {TIMEOUT_SECONDS} seconds. Try again, or ask for "
                "less data.")) from None
        except Exception as exc:
            kind = type(exc).__name__
            detail = _apply(str(exc), forms)[:ERROR_DETAIL_LIMIT]
            raise CustomApiError(pick(f"Không nối được tới API ({kind}): {detail}",
                                      f"Could not reach the API ({kind}): {detail}")) from None

    async def _search(self, args: dict, conn: Connection, fields: dict, forms: list) -> str:
        pick = self.wiring.pick
        request_name, search_name = _tool_names(conn)
        query, detail = (v.strip() if isinstance(v, str) else ""
                         for v in (args.get("query"), args.get("detail")))
        if not query and not detail:
            raise CustomApiError(pick(
                "Cần `query` (vài từ để tìm) hoặc `detail` (\"PHƯƠNG_THỨC /đường_dẫn\").",
                "Pass `query` (a few words to search) or `detail` (\"METHOD /path\")."))
        if not await self._schema_size(conn):
            docs = _field(fields, "docs_url")
            if docs:
                return _apply(f"This connection has no API map yet. Read the documentation at {docs} "
                              f"with a web tool to learn the endpoints, then call {request_name}.", forms)
            return ("This connection has no API map yet. Ask the owner to refresh the API map or "
                    "add a documentation link on the Connections page.")
        schema, conn_id = self.wiring.schema, conn.connection_id
        try:
            if detail:
                verb, *rest = detail.split(None, 1)
                if "/" in verb:  # no method in front, only a path
                    verb, rest = "GET", [detail]
                operation = f"{verb.upper()} {''.join(rest)}"
                found = await asyncio.to_thread(schema.detail, conn_id, operation)
                if not found:
                    raise CustomApiError(pick(
                        f"Sơ đồ API không có lệnh `{operation}`. Tìm lệnh đúng bằng {search_name}.",
                        f"The API map has no endpoint `{operation}`. Find the right one with {search_name}."))
                return _to_json({"endpoint": found}, forms)
            limit = _search_limit(args.get("limit"))
            rows = list(await asyncio.to_thread(schema.search, conn_id, query, limit) or [])[:limit]
        except CustomApiError:
            raise
        except Exception as exc:
            raise CustomApiError(pick(f"Không đọc được sơ đồ API ({type(exc).__name__}).",
                                      f"The API map could not be read ({type(exc).__name__}).")) from None
        answer: dict = {"results": rows}
        if not rows:
            answer["note"] = ("Nothing matched. Try other words (English terms usually match best) "
                              "or a part of the path.")
        return _to_json(answer, forms)


def _search_limit(raw: Any) -> int:
    if isinstance(raw, bool):
        return SEARCH_DEFAULT
    try:
        number = int(float(raw))
    except (TypeError, ValueError, OverflowError):
        return SEARCH_DEFAULT
    return max(SEARCH_MIN, min(SEARCH_MAX, number))
