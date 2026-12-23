"""Load one web page as text, checking every redirect like a new address."""
import asyncio
import codecs
import contextvars
import re
import ssl
import zlib
from concurrent.futures import ThreadPoolExecutor

import httpx

import page_text
import web_address
from web_address import BadAddress, PageError, refusal

PAGE_BYTES = 2_097_152      # imposed: watched pages were stored from exactly this much
ANSWER_SECONDS = 30         # imposed: a page that slow still loads
WHOLE_SECONDS = 115         # imposed two minutes, less the time to close down
MAX_REDIRECTS = 8
LANGUAGE = "vi,en;q=0.8"    # imposed, as is the shape of HONEST_AGENT
HONEST_AGENT = "Mozilla/5.0 (compatible; NAOTA-PageReader/1.0; +https://github.com/vuongtex/naota)"
ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
BROWSER = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/150.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1", "Upgrade-Insecure-Requests": "1"}

# A name lookup cannot be cancelled; its own pool keeps slow ones away from everything else.
_lookups = ThreadPoolExecutor(16, thread_name_prefix="page-lookup")


def _no_cookies(_bundle, _url):
    return ""


cookie_line = _no_cookies             # handed in: (cookie bundle, address) -> Cookie header


def configure(*, cookies_for):
    global cookie_line
    cookie_line = cookies_for


def _failed(vi, en):
    return refusal("ww.e.load", why=web_address.pick(vi, en))


async def approve_async(address):
    here = contextvars.copy_context()     # it knows the language of whoever is asking
    return await asyncio.get_running_loop().run_in_executor(_lookups, here.run, web_address.approve, address)


async def load_page(address, cookies=None):
    """{"url", "title", "text"} of a page, or PageError. cookies is a bundle of the login store."""
    try:
        return await asyncio.wait_for(_load(address, cookies), WHOLE_SECONDS)
    except PageError:
        raise
    except (asyncio.TimeoutError, httpx.TimeoutException):
        raise _failed("quá giờ", "timed out") from None
    except httpx.HTTPError as err:
        raise _failed(*_reason(err)) from None
    except Exception as err:
        raise _failed(type(err).__name__, type(err).__name__) from None


def _reason(err):
    cause = err
    while cause is not None:
        if isinstance(cause, ssl.SSLError) or "CERTIFICATE_VERIFY" in str(cause):
            return "chứng chỉ bảo mật sai", "bad security certificate"
        cause = cause.__cause__ or cause.__context__
    if isinstance(err, httpx.ConnectError):
        return "không nối được", "no connection"
    return "đứt giữa chừng", "connection lost"


async def _load(address, cookies):
    jar = {}                          # host -> {name: (value, https only)}, for this load alone
    auth_host, auth, secure = "", "", False
    async with httpx.AsyncClient(follow_redirects=False, limits=httpx.Limits(max_keepalive_connections=0)) as client:
        for hop in range(MAX_REDIRECTS + 1):
            try:
                route = await approve_async(address)
            except BadAddress as err:
                raise (_unreadable() if hop else err) from None
            https = route.address.scheme == "https"
            if route.auth:
                auth_host, auth, secure = route.host, route.auth, https
            elif auth and route.host == auth_host and (https or not secure):
                route.auth = auth
            response = await _ask(client, route, _headers(route, cookies, jar.get(route.host, {}), https))
            try:
                _keep_cookies(jar.setdefault(route.host, {}), response)
                if response.status_code in (301, 302, 303, 307, 308):
                    address = _next_address(route, response)
                    continue
                if response.status_code >= 400:
                    raise refusal("ww.e.status", response.status_code, code=response.status_code)
                body = await _read(response)
            finally:
                await response.aclose()
            title, text = await asyncio.to_thread(_to_text, body, response.charset_encoding)
            return {"url": route.url, "title": title, "text": text}
    raise refusal("ww.e.loops")


def _headers(route, cookies, own, https):
    headers = {"User-Agent": HONEST_AGENT, "Accept": ACCEPT}
    line = ""
    if cookies:
        headers = dict(BROWSER)
        line = re.sub(r"[\x00-\x1f\x7f]", "", cookie_line(cookies, route.url) or "")
    pairs = [p.strip() for p in line.split(";") if p.strip() and p.split("=")[0].strip() not in own]
    pairs += [f"{name}={value}" for name, (value, secure) in own.items() if https or not secure]
    headers.update({"Accept-Language": LANGUAGE, "Accept-Encoding": "gzip, deflate"})
    if pairs:
        headers["Cookie"] = "; ".join(pairs)
    return headers


async def _ask(client, route, headers):
    """The response of the first approved machine that takes the connection."""
    for n in range(len(route.ips)):
        where = route.request(n)
        every = {**where["headers"], **headers}
        # Built by hand: the client would add cookies of whatever other name shares this IP.
        request = httpx.Request("GET", where["url"], headers=[(k.encode(), v.encode()) for k, v in every.items()],
                                extensions={**where["extensions"], "timeout": httpx.Timeout(ANSWER_SECONDS).as_dict()})
        try:
            return await client.send(request, stream=True)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            if n + 1 == len(route.ips):
                raise


def _keep_cookies(own, response):
    for line in response.headers.get_list("set-cookie"):
        first, *rest = line.split(";")
        name, equals, value = first.partition("=")
        name, traits = name.strip(), ";".join(rest).lower().replace(" ", "")
        if not name or not equals:
            continue
        if re.search(r"max-age=(?:0|-)|expires=[^;]*1970", traits):
            own.pop(name, None)
        else:
            own[name] = (re.sub(r"[\x00-\x1f\x7f]", "", value.strip()), "secure" in traits.split(";"))


def _unreadable():
    return PageError(web_address.pick("Trang này chuyển sang một địa chỉ không đọc được.",
                                      "This page redirects to an address that cannot be read."))


def _next_address(route, response):
    where = response.headers.get("location", "").strip()
    if not where:
        raise refusal("ww.e.nowhere")
    try:
        if re.search(r"[\\\x00-\x1f\x7f]", where):
            raise ValueError
        return str(route.address.join(where))
    except (ValueError, httpx.InvalidURL):
        raise _unreadable() from None


async def _read(response):
    """The first PAGE_BYTES of the unpacked body, never holding much more than that."""
    if response.is_stream_consumed:   # a transport may hand over a body that is already read
        return response.content[:PAGE_BYTES]
    names = [n.strip().lower() for n in response.headers.get("content-encoding", "").split(",")]
    names = [n for n in names if n not in ("", "identity")]
    if names not in ([], ["gzip"], ["x-gzip"], ["deflate"]):
        raise _failed("kiểu nén lạ", "unknown compression")
    unpack = _Unpacker(names[0]) if names else None
    body = bytearray()
    async for chunk in response.aiter_raw():
        room = PAGE_BYTES - len(body)
        body += unpack.feed(chunk, room) if unpack else chunk[:room]
        if len(body) >= PAGE_BYTES:
            return bytes(body)
    if unpack and unpack.unfinished:
        raise _failed("đứt giữa chừng", "connection lost")
    return bytes(body)


class _Unpacker:
    """gzip or deflate with a ceiling on what one block may expand to."""

    def __init__(self, name):
        self.gzip = name != "deflate"
        self.codec = zlib.decompressobj(31 if self.gzip else 15)
        self.unfinished = False
        self.head = b""

    def feed(self, data, room):
        out = b""
        while data and len(out) < room:
            if self.codec.eof:
                # gzip allows several members in a row; anything else after the end is padding.
                if not (self.gzip and data.startswith(b"\x1f\x8b")):
                    break
                self.codec = zlib.decompressobj(31)
            first, self.unfinished = not self.unfinished, True
            try:
                out += self.codec.decompress(data, room - len(out))
            except zlib.error:
                if self.gzip or not first:
                    raise
                self.codec = zlib.decompressobj(-15)   # some servers send deflate without its wrapper
                out += self.codec.decompress(data, room - len(out))
            data = self.codec.unused_data if self.codec.eof else self.codec.unconsumed_tail
            self.unfinished = not self.codec.eof
        return out


def _to_text(body, charset):
    try:
        name = codecs.lookup(charset or "utf-8").name
        # These two are not page encodings, and one takes hours on a long page.
        page = body.decode("utf-8" if name in ("punycode", "idna") else name, "replace")
    except Exception:
        page = body.decode("utf-8", "replace")
    # utf-7 and friends can produce halves of characters that no database accepts.
    return page_text.read_page(page.encode("utf-8", "replace").decode("utf-8"))
