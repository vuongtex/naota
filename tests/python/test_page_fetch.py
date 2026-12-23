"""The address fence and the page loader (safe loading H1-H14, L3-1 to L3-9). No outside network."""
import asyncio
import gzip
import ipaddress
import logging
import socket
import ssl
import time
import tracemalloc
import zlib

import httpx
import watch_room as room

import page_fetch
import web_address
from web_address import PageError

GOOD, GOOD6 = "93.184.216.34", "2606:2800:220:1::1"
NAMES = {}                    # host -> list of IPs, or a function giving one
SENT = []                     # every request that reached the network


def public(ip):
    address = ipaddress.ip_address(ip)
    inner = getattr(address, "ipv4_mapped", None) or getattr(address, "sixtofour", None)
    if ip.startswith("64:ff9b::"):
        inner = ipaddress.ip_address(int(address) & 0xFFFFFFFF)
    return (inner or address).is_global


def resolve(host, port, **_):
    ips = NAMES.get(host, [GOOD])
    ips = ips() if callable(ips) else ips
    if not ips:
        raise socket.gaierror("no such host")
    return [(2, 1, 6, "", (ip, port)) for ip in ips]


def net(answer, names=None):
    """Replace the wire: answer(request, host) gives the response of every machine."""
    NAMES.clear()
    NAMES.update(names or {})
    SENT.clear()

    async def handle(request):
        SENT.append(request)
        result = answer(request, request.headers["host"])
        return await result if asyncio.iscoroutine(result) else result
    page_fetch.httpx.AsyncClient = lambda **kw: REAL(transport=httpx.MockTransport(handle), **kw)


REAL = httpx.AsyncClient
socket.getaddrinfo, REAL_LOOKUP = resolve, socket.getaddrinfo
web_address.configure(public_check=public, chooser=room.vi, words=room.words)


def page(text="<title>Tựa</title><p>chào", **kw):
    return httpx.Response(200, content=text.encode(), **kw)


def go(url, status=302):
    return httpx.Response(status, headers={"location": url} if url is not None else {})


async def refused(url, cookies=None):
    try:
        await page_fetch.load_page(url, cookies)
    except PageError as err:
        return err
    raise AssertionError(f"{url} was loaded")


def why(url):
    try:
        web_address.approve(url)
    except PageError as err:
        return str(err)
    return ""


def test_h1_h2_wrong_addresses():
    NAMES.clear()
    NAMES["mat.example"] = []
    assert "http://" in why("ftp://kho.example/bang-gia") and "http://" in why("shop.example")
    assert "sai cổng" in why("https://shop.example:8443/") and not why("http://shop.example:443/")
    assert "mat.example" in why("https://mat.example/")
    for url in ("http://x.example:99999/", "http://x.example:abc/", "http://[::1", "http:///a", "http://a..b/",
                "http://" + "a" * 64 + ".example/", "http://" + "a." * 200 + "vn/", "http://☃\u2028.example/"):
        assert "không đúng" in why(url), url
    assert why(None) == why("  ") == "cần http://"
    assert not why("  https://shop.example/a  ")


def test_fix_1_sentences_of_the_word_files():
    NAMES.clear()
    NAMES["mat.example"] = []
    for url, said in (("", "cần http://"), ("ftp://a.example/", "cần http://"), ("https://a.example:22/", "sai cổng"),
                      ("https://mat.example/", "không thấy máy mat.example"), ("http://127.0.0.1/", "vào mạng nội bộ")):
        assert why(url) == said, url
    old, web_address.pick = web_address.pick, lambda vi, en: "{why} {code}"
    try:
        assert str(page_fetch._failed("a", "b")) == "không tải được: {why} {code}", "braces in a value stay as they are"
    finally:
        web_address.pick = old


async def test_fix_4_spaces_inside_an_address():
    net(lambda *_: page())
    got = await page_fetch.load_page(" https://shop.vn/ao thun nam?mau=do den%20x#phan hai ")
    assert SENT[0].url.raw_path == b"/ao%20thun%20nam?mau=do%20den%20x"
    assert got["url"] == "https://shop.vn/ao%20thun%20nam?mau=do%20den%20x"
    assert not why("https://shop.vn?mau=do den")
    for url in ("https://shop .vn/a", "https:// shop.vn/a", "https://shop.vn /a", "https://shop.vn/a\tb", "https://shop.vn/a\nb",
                "https://shop.vn/a\\b", "https://a b@shop.vn/"):
        assert "không đúng" in why(url), url


async def test_h3_l3_1_l3_2_nothing_reaches_the_inside():
    net(lambda *_: page(), {"evil.example": ["127.0.0.1"], "two.example": [GOOD, "10.0.0.9"]})
    for url in ("localhost", "LOCALHOST", "localhost.", "a.localhost", "evil.example", "2130706434", "0x7f000002", "0177.0.0.2",
                "127.2", "0", "１２７.0.0.1", "169.254.169.254", "127.0.0.1.", "[::1]", "[::]", "[fe80::5]", "[fe80::5%25eth0]",
                "[fd00::8]", "[::ffff:10.0.0.9]", "[::ffff:a9fe:a9fe]", "[64:ff9b::a00:9]", "[2002:a00:9::1]",
                "shop.example@10.0.0.9", "shop.example\\@10.0.0.9", "shop.example\n.evil", "shop .example", "two.example"):
        said = str(await refused(f"http://{url}/"))
        assert "mạng nội bộ" in said or "không đúng" in said, (url, said)
    assert SENT == []
    web_address.is_public = lambda ip: 1 / 0
    assert "mạng nội bộ" in why("https://shop.example/")
    web_address.is_public = public


async def test_h4_h5_goes_to_the_approved_address():
    answers = {}

    def flip():
        answers["n"] = answers.get("n", 0) + 1
        return [GOOD] if answers["n"] % 2 else ["169.254.169.254"]
    net(lambda *_: page(), {"doi.example": flip})
    results = await asyncio.gather(*[page_fetch.load_page("https://doi.example/a/b?q=1&x=%20") for _ in range(8)],
                                   return_exceptions=True)
    assert any(isinstance(r, dict) for r in results) and any(isinstance(r, PageError) for r in results)
    for request in SENT:
        assert request.url.host == GOOD and request.headers["host"] == "doi.example"
        assert request.extensions["sni_hostname"] == "doi.example"
        assert request.url.raw_path == b"/a/b?q=1&x=%20"


async def test_h6_h7_addresses_by_number_and_ipv6():
    net(lambda *_: page(), {"sau.example": [GOOD6]})
    for url in (f"https://{GOOD}/x", f"https://[{GOOD6}]/x"):
        got = await page_fetch.load_page(url)
        assert got == {"url": url, "title": "Tựa", "text": "Tựa\nchào"}
        assert "sni_hostname" not in SENT[-1].extensions
    assert (await page_fetch.load_page("https://sau.example/"))["url"] == "https://sau.example/"
    assert SENT[-1].url.host == GOOD6


def test_t3_route_for_other_readers():
    NAMES.clear()
    parts = web_address.approve("http://u:p@shop.example/a?b=1").request()
    assert str(parts["url"]) == f"http://{GOOD}/a?b=1" and parts["headers"]["Host"] == "shop.example"
    assert parts["headers"]["Authorization"].startswith("Basic ")


async def test_l3_4_next_approved_address():
    def answer(request, _):
        if request.url.host == GOOD6:
            raise httpx.ConnectError("no route")
        return page()
    net(answer, {"hai.example": [GOOD6, GOOD]})
    assert (await page_fetch.load_page("https://hai.example/"))["title"] == "Tựa"


async def test_h8_redirects():
    hops = {"/1": go("/2", 301), "/2": go("//m.example/3", 303), "/3": go("https://n.example/4", 307), "/4": go("5", 308)}
    net(lambda r, _: hops.get(r.url.path) or page())
    assert (await page_fetch.load_page("https://shop.example/1"))["url"] == "https://n.example/5"
    for target, word in (("http://10.0.0.5/", "mạng nội bộ"), ("https://x.example:22/", "cổng"), ("file:///etc/passwd", "http"),
                         (None, "không nói đi đâu"), ("https://a\\@b/", "không đọc được"),
                         ("https://x.example:99999/", "không đọc được"), ("/lai", "quá nhiều lần")):
        net(lambda *_, target=target: go(target))
        said = str(await refused("https://shop.example/b"))
        assert word in said, (target, said)


async def test_h9_l3_5_l3_9_cookies_stay_home():
    page_fetch.configure(cookies_for=lambda bundle, url: bundle.get(httpx.URL(url).host, ""))

    def answer(request, host):
        if host == "shop.example" and "da_nhan=1" not in request.headers.get("cookie", ""):
            return httpx.Response(302, headers=[("location", "/"), ("set-cookie", "da_nhan=1; Path=/"), ("set-cookie", "a=moi")])
        return go("https://khac.example/") if host == "shop.example" else page()
    net(answer)
    await page_fetch.load_page("https://shop.example/", {"shop.example": "a=cu; tên=Hà"})
    first, second, other = SENT
    assert "a=cu; tên=Hà".encode() in dict(first.headers.raw)[b"Cookie"]
    assert dict(second.headers.raw)[b"Cookie"].decode() == "tên=Hà; da_nhan=1; a=moi"
    assert "cookie" not in other.headers
    await page_fetch.load_page("https://khac.example/")
    assert "cookie" not in SENT[-1].headers, "nothing survives the load"


async def test_l3_6_password_in_the_address():
    heard = []
    handler = logging.Handler()
    handler.emit = lambda record: heard.append(record.getMessage())
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    net(lambda r, host: go("/2") if r.url.path == "/1" else go("https://khac.example/3") if r.url.path == "/2"
        else httpx.Response(500))
    said = str(await refused("https://chu:matkhau9@shop.example/1"))
    logging.getLogger().removeHandler(handler)
    assert [("authorization" in r.headers) for r in SENT] == [True, True, False]
    assert "matkhau9" not in said + "".join(heard)
    assert web_address.without_password("https://a:b@x.example/@y") == "https://x.example/@y"


async def test_h10_h11_errors():
    net(lambda *_: httpx.Response(403, content=b"no"))
    err = await refused("https://shop.example/")
    assert err.status == 403 and "403" in str(err)

    def broken(error):
        def answer(*_):
            raise error
        return answer
    bad = httpx.ConnectError("x")
    bad.__cause__ = ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED")
    for error, word in ((httpx.ConnectError("x"), "không nối được"), (httpx.ReadTimeout("x"), "quá giờ"), (bad, "chứng chỉ"),
                        (httpx.RemoteProtocolError("x"), "đứt giữa chừng"), (RuntimeError("bí mật"), "RuntimeError")):
        net(broken(error))
        err = await refused("https://shop.example/")
        assert err.status == 0 and "không tải được" in str(err) and word in str(err) and "bí mật" not in str(err)


class Stream(httpx.AsyncByteStream):
    def __init__(self, chunk, count, pause=0.0):
        self.chunk, self.count, self.pause, self.closed = chunk, count, pause, False

    async def __aiter__(self):
        for _ in range(self.count):
            await asyncio.sleep(self.pause)
            yield self.chunk

    async def aclose(self):
        self.closed = True


async def test_h12_exactly_the_first_two_mebibytes():
    net(lambda *_: httpx.Response(200, stream=Stream(b"a" * 1000, 10 ** 9)))
    assert len((await page_fetch.load_page("https://to.example/"))["text"]) == 2_097_152
    whole = b"b" * 3_000_000
    for name, packed in (("gzip", gzip.compress(whole)), ("deflate", zlib.compress(whole)), ("deflate", zlib.compress(whole)[2:-4]),
                         ("gzip", gzip.compress(whole[:10]) + gzip.compress(whole[10:]))):
        net(lambda *_, n=name, p=packed: httpx.Response(200, headers={"content-encoding": n}, stream=Stream(p, 1)))
        assert len((await page_fetch.load_page("https://to.example/"))["text"]) == 2_097_152
    net(lambda *_: httpx.Response(200, headers={"content-encoding": "gzip"}, stream=Stream(gzip.compress(b"nho nho " * 9)[:-12], 1)))
    assert "đứt" in str(await refused("https://to.example/"))


async def test_l3_7_a_small_bomb_stays_small():
    packer = zlib.compressobj(9, zlib.DEFLATED, 31)
    bomb = b"".join(packer.compress(b"\0" * 2 ** 20) for _ in range(300)) + packer.flush()
    net(lambda *_: httpx.Response(200, headers={"content-encoding": "gzip"}, stream=Stream(bomb, 1)))
    tracemalloc.start()
    await page_fetch.load_page("https://bom.example/")
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 30_000_000, peak


async def test_l3_8_drip_and_cancel():
    assert page_fetch.ANSWER_SECONDS >= 30 and page_fetch.WHOLE_SECONDS <= 120
    slow = Stream(b"a", 10 ** 6, 0.02)
    net(lambda *_: httpx.Response(200, stream=slow))
    page_fetch.WHOLE_SECONDS = 0.3
    try:
        start = time.perf_counter()
        assert "quá giờ" in str(await refused("https://giot.example/"))
        assert time.perf_counter() - start < 2 and slow.closed
        NAMES["ngu.example"] = lambda: time.sleep(1) or [GOOD]
        assert "quá giờ" in str(await refused("https://ngu.example/"))
    finally:
        page_fetch.WHOLE_SECONDS = 115
    slow.closed = False
    task = asyncio.ensure_future(page_fetch.load_page("https://giot.example/"))
    await asyncio.sleep(0.2)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert slow.closed


async def test_h13_character_sets():
    for kind, body, text in (("text/html; charset=windows-1258", "Gi\xe1".encode("latin-1"), "Giá"), ("text/html", "Giá".encode(), "Giá"),
                             ("text/html; charset=la-lam", "Giá".encode(), "Giá"), ("text/html; charset=punycode", b"ab", "ab"),
                             ("text/html", b'<meta charset="latin1">Gi\xe1', "Gi\ufffd"), ("text/html; charset=hex", b"zz", "zz")):
        net(lambda *_, k=kind, b=body: httpx.Response(200, headers={"content-type": k}, content=b))
        assert (await page_fetch.load_page("https://chu.example/"))["text"] == text, kind


async def test_h14_who_we_say_we_are():
    net(lambda *_: page())
    await page_fetch.load_page("https://shop.example/")
    sent = SENT[-1].headers
    assert sent["user-agent"].startswith("Mozilla/5.0 (compatible; NAOTA") and sent["user-agent"].endswith(
        "; +https://github.com/vuongtex/naota)")
    assert sent["accept-language"] == "vi,en;q=0.8" and not [k for k in sent if k.startswith("sec-")]
    page_fetch.configure(cookies_for=lambda *_: "a=1")
    await page_fetch.load_page("https://shop.example/", {"any": 1})
    sent = SENT[-1].headers
    assert "Chrome/" in sent["user-agent"] and "Windows NT" in sent["user-agent"] and sent["accept-language"] == "vi,en;q=0.8"
    for key, value in {"sec-fetch-dest": "document", "sec-fetch-mode": "navigate", "sec-fetch-site": "none", "sec-fetch-user": "?1",
                       "upgrade-insecure-requests": "1"}.items():
        assert sent[key] == value
    assert sent["accept"].startswith("text/html")


async def test_real_sockets():
    """The same through a real server: the name is only a label, the approved IP is where it goes."""
    seen = []

    async def serve(reader, writer):
        seen.append((await reader.readuntil(b"\r\n\r\n")).decode())
        length = 9 if "/that" in seen[-1] else 99
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\nhang that" % length)
        await writer.drain()
        writer.close()
    socket.getaddrinfo = REAL_LOOKUP
    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    socket.getaddrinfo, page_fetch.httpx.AsyncClient = resolve, REAL
    NAMES["that.example"] = ["127.0.0.1"]
    web_address.is_public, web_address.PORTS["http"] = (lambda _: True), port
    try:
        got = await page_fetch.load_page(f"http://that.example:{port}/that")
        assert got["text"] == "hang that" and f"Host: that.example:{port}" in seen[0]
        assert "đứt giữa chừng" in str(await refused(f"http://that.example:{port}/dut"))
    finally:
        web_address.is_public, web_address.PORTS["http"] = public, 80
        server.close()


if __name__ == "__main__":
    room.run(globals())
