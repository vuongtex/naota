"""Reading cookies, sending them to the right place, and spotting login screens."""
import json
import time

from gate_kit_cases import case, run_all

import login_cookies as jar
from login_signs import looks_signed_out
from site_names import host_of, site_of, web_address


def why(text, site=""):
    try:
        jar.read_paste(text, site)
    except jar.Unreadable as no:
        return no.reason
    return "read"


def one(**more):
    return jar.clean_cookie({"name": "a", "value": "1", "domain": "vidu.vn", **more})


@case("5.1 form 4, 5.4, example 1")
def header_line():
    for site in ("www.vidu.vn", "vidu.vn", "https://www.vidu.vn/a/b?c=1"):
        cookies, _ = jar.read_paste("Cookie: sid=abc; lang=vi", site)
        assert [(c["name"], c["domain"], c["secure"]) for c in cookies] == [
            ("sid", ".vidu.vn", True), ("lang", ".vidu.vn", True)]
    assert jar.cookie_line(cookies, "https://ban.vidu.vn/don") == "sid=abc; lang=vi"
    assert jar.cookie_line(cookies, "http://vidu.vn") == ""
    pinned, _ = jar.read_paste("__Host-s=1", "shop.vn")
    assert pinned[0]["domain"] == "shop.vn"


@case("5.1 form 1, 5.4, example 2")
def cookie_editor():
    soon = int(time.time()) + 900
    raws = [{"name": "tk", "value": "x", "domain": "app.vidu.vn", "hostOnly": True, "secure": True},
            {"name": "ms", "value": "x", "domain": ".vidu.vn", "expirationDate": soon * 1000, "sameSite": "no_restriction"},
            {"name": "s", "value": "x", "domain": ".vidu.vn", "expiry": soon, "sameSite": "STRICT"},
            {"name": "z", "value": "x", "domain": ".vidu.vn", "expires": 0},
            {"name": "y", "value": "x", "domain": ".vidu.vn", "expires": soon, "session": True},
            {"name": "w", "value": "x", "domain": ".vidu.vn", "expires": "soon", "sameSite": None}]
    cookies = {c["name"]: c for c in jar.read_paste("\ufeff" + json.dumps(raws))[0]}
    assert jar.cookie_line([cookies["tk"]], "https://app.vidu.vn/") == "tk=x"
    assert jar.cookie_line([cookies["tk"]], "https://ban.app.vidu.vn/") == ""
    assert cookies["ms"]["expires"] == soon == cookies["s"]["expires"]
    assert [cookies[name]["expires"] for name in "zyw"] == [-1, -1, -1]
    assert [cookies[n]["sameSite"] for n in ("ms", "s", "w")] == ["None", "Strict", "Lax"]


@case("5.1 form 2")
def playwright_state():
    state = {"cookies": [{"name": "a", "value": "1", "domain": "x.vn", "path": "/", "expires": -1}],
             "origins": [{"origin": "https://x.vn", "localStorage": [{"name": "k", "value": "v"}, 5]},
                         {"origin": "chrome://x", "localStorage": [{"name": "k", "value": "v"}]}]}
    cookies, origins = jar.read_paste(json.dumps(state))
    assert cookies[0]["domain"] == "x.vn"
    assert origins == [{"origin": "https://x.vn", "localStorage": [{"name": "k", "value": "v"}]}]


@case("5.1 form 3")
def netscape_file():
    text = ("\ufeff# Netscape HTTP Cookie File\r\n.x.vn\tTRUE\t/\tTRUE\t0\ta\t1\r\n"
            "#HttpOnly_y.vn\tFALSE\t/p\tFALSE\t4102444800\tb\tz=9\r\n# note\r\n.x.vn\tTRUE\t/\tFALSE\t0\tc\t")
    a, b, c = jar.read_paste(text)[0]
    assert (a["domain"], a["secure"], a["httpOnly"], a["expires"]) == (".x.vn", True, False, -1)
    assert (b["domain"], b["httpOnly"], b["path"], b["value"], b["expires"]) == ("y.vn", True, "/p", "z=9", 4102444800)
    assert c["value"] == ""


@case("5.1 rules, L3-1, L3-2")
def broken_cookies_are_dropped_alone():
    for bad in ({"name": ""}, {"name": "a;b"}, {"name": "a=b"}, {"value": "x\r\nX-Evil: 1"}, {"name": "a\tb"},
                {"domain": "localhost"}, {"domain": "bad domain.vn"}, {"domain": ".com.vn"}, {"domain": "id.vn"},
                {"domain": "co.uk"}, {"value": "x; admin=1"}):
        assert one(**bad) is None, bad
    kept = one(value="a=b=\u0111\u01a1n", path="don")
    assert kept["value"] == "a=b=\u0111\u01a1n" and kept["path"] == "/"
    mixed = json.dumps([{"name": "", "domain": "x.vn"}, {"name": "a", "value": "1", "domain": "x.vn"},
                        {"name": "a", "value": "2", "domain": "x.vn"}])
    assert [c["value"] for c in jar.read_paste(mixed)[0]] == ["2"]
    old = [{"name": "a", "value": "1", "domain": ".com.vn", "path": "/", "expires": -1}]
    assert jar.cookie_line(old, "https://shop.com.vn/") == ""


@case("5.1 limits, L3-3")
def refusals_have_their_own_reasons():
    many = [{"name": f"n{i}", "value": "1", "domain": "x.vn"} for i in range(601)]
    assert why(json.dumps(many[:600])) == "read" and why(json.dumps(many)) == "many"
    assert why("a=" + "x" * 400_000, "x.vn") == "read"
    assert why("a=" + "x" * jar.MAX_TEXT, "x.vn") == "long"
    assert [why(" \n"), why('[{"name":'), why("hello"), why("a=1"), why("a=1", "com.vn"), why("[]"), why("[" * 90000)] == [
        "empty", "json", "nothing", "site", "bad_site", "nothing", "json"]


@case("5.4, K-1")
def sending_rules():
    ban, root = one(path="/ban"), one(name="r")
    assert jar.cookie_line([root, ban], "https://vidu.vn/ban/don") == "a=1; r=1"
    assert jar.cookie_line([ban], "https://vidu.vn/ban") == "a=1"
    assert jar.cookie_line([ban], "https://vidu.vn/banhang") == ""
    assert jar.cookie_line([root], "https://la.vn/") == jar.cookie_line([root], "junk") == ""
    assert jar.cookie_line([one(domain=".vidu.vn")], "https://notvidu.vn/") == ""
    dying = one(expires=1000)
    assert jar.cookie_line([dying], "https://vidu.vn", now=999) == "a=1"
    assert jar.cookie_line([dying], "https://vidu.vn", now=1000) == ""


@case("4 Chromium")
def chromium_both_ways():
    wide = jar.to_chromium(one(domain=".vidu.vn", expires=5e9, sameSite="none"))
    assert wide["domain"] == ".vidu.vn" and wide["expires"] == 5e9 and wide["sameSite"] == "Lax" and "url" not in wide
    alone = jar.to_chromium(one(secure=True, sameSite="none"))
    assert alone["url"] == "https://vidu.vn/" and "domain" not in alone and "expires" not in alone
    assert alone["sameSite"] == "None"
    plain = jar.to_chromium(one(secure=False, path="/tk"))  # loi-noi 2, 12
    assert plain["url"] == "https://vidu.vn/tk" and plain["secure"] is False
    back = {"name": "a", "value": "1", "domain": ".vidu.vn", "path": "/", "expires": 5e9, "session": True}
    assert jar.from_chromium(back)["expires"] == -1
    assert jar.from_chromium({**back, "partitionKey": {"topLevelSite": "https://x.vn"}}) is None


@case("5.5 one site, example 9")
def sites():
    for host, site in {"ban.shopee.vn": "shopee.vn", "shopee.vn": "shopee.vn", "a.abc.com.vn": "abc.com.vn",
                       "y.co.uk": "y.co.uk", "b.y.co.uk": "y.co.uk", "localhost": "localhost",
                       "192.168.1.9": "192.168.1.9", "www.go.vn": "go.vn"}.items():
        assert site_of(host) == site, host
    for second in "ac ai biz com edu gov health id info int io name net org pro".split():
        assert site_of(f"a.moc.{second}.vn") == f"moc.{second}.vn"
    assert web_address("shopee.vn/a") == "https://shopee.vn/a" and host_of("https://A.vn:8443/x") == "a.vn"
    assert [web_address(bad) for bad in ("ftp://x.vn", "javascript:alert(1)", "khong phai", "abc")] == [""] * 4


OUT = [("https://www.facebook.com/checkpoint/1501/?next=x", ""), ("https://www.facebook.com/login.php?next=a", ""),
       ("https://accounts.google.com/ServiceLogin?x=1", ""), ("https://accounts.google.com/v3/signin/identifier", ""),
       ("https://shopee.vn/buyer/login?next=%2F", ""), ("https://vidu.vn/tai-khoan/dang-nhap?ve=/don", ""),
       ("https://a.vn/dangnhap.html", ""), ("https://a.vn/log-in", ""), ("https://a.vn/x/Login.aspx", ""),
       ("https://a.vn/sign-in/", ""), ("https://a.vn/signin", ""), ("https://a.vn/xac-minh", ""),
       ("https://a.vn/#/login", ""), ("https://a.vn/", "\u0110\u0103ng nh\u1eadp"), ("https://a.vn/", "Log in | Ti\u1ec7m G\u1ed1m"),
       ("https://a.vn/", "\u0110\u0103ng nh\u1eadp v\u00e0o t\u00e0i kho\u1ea3n"), ("https://github.com/", "Sign in to GitHub \u00b7 GitHub"),
       ("https://a.vn/", "Facebook \u2013 log in or sign up"), ("https://a.vn/", "Verify your identity"),
       ("https://a.vn/", "X\u00e1c minh t\u00e0i kho\u1ea3n | Shop")]
IN = [("https://vidu.vn/tin/meo-dang-nhap-an-toan", "N\u0103m m\u1eb9o \u0111\u0103ng nh\u1eadp an to\u00e0n cho ch\u1ee7 shop"),
      ("https://a.vn/", "N\u0103m c\u00e1ch \u0111\u0103ng nh\u1eadp nhanh h\u01a1n tr\u00ean \u0111i\u1ec7n tho\u1ea1i"), ("https://a.vn/don", "\u0110\u01a1n h\u00e0ng c\u1ee7a t\u00f4i"),
      ("https://login.vidu.vn/don", "\u0110\u01a1n"), ("https://a.vn/don?next=/login", "Orders"), ("https://a.vn/login-tips", "Login tips for shops"),
      ("https://a.vn/", "\u0110\u0103ng nh\u1eadp nhanh h\u01a1n tr\u00ean \u0111i\u1ec7n tho\u1ea1i"), ("https://a.vn/", "How to log in faster | Blog"),
      ("https://a.vn/game/checkpoint/3", "Level 3"), ("https://a.vn/bai#login", "B\u00e0i")]


@case("5.6, L3-8, example 4")
def login_screens():
    for url, title in OUT:
        assert looks_signed_out(url, title), (url, title)
    for url, title in IN:
        assert not looks_signed_out(url, title), (url, title)
    assert looks_signed_out("https://a.vn", "", 401) and looks_signed_out("https://a.vn", "", 403)
    assert not looks_signed_out("https://a.vn", "", 500)


@case("loi-noi A3")
def expired_from_chromium():
    raw = {"name": "a", "value": "1", "domain": ".vidu.vn", "path": "/", "secure": True}
    assert jar.from_chromium({**raw, "expires": 100}, now=100) is None
    assert jar.from_chromium({**raw, "expires": 5}) is None
    assert jar.from_chromium({**raw, "expires": 101}, now=100)["expires"] == 101
    assert jar.from_chromium({**raw, "expires": -1, "session": True})["expires"] == -1


run_all()
