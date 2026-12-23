"""The fence between NAOTA and the network it runs in.

An address may come from an AI or a stranger. It is only used when every machine it
points to is public, and the connection then goes to exactly the address approved here,
because a hostile name can answer differently the second time it is looked up.
"""
import ipaddress
import re
import socket
from base64 import b64encode
from urllib.parse import urlsplit

import httpx

from fill_text import fill

PORTS = {"http": 80, "https": 443}


class PageError(Exception):
    """A sentence for the owner. status is the HTTP code of the page, 0 when there is none."""

    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status


class BadAddress(PageError):
    """The address itself cannot be read."""


class Route:
    """An approved address: where to connect, and what to say on arrival.

    request(n) gives the httpx arguments for the n-th approved machine. A client using them
    must not follow redirects by itself nor keep connections alive for another name."""

    def __init__(self, url, ips):
        self.host = url.raw_host.decode("ascii")
        self.auth = ""
        if url.userinfo:
            self.auth = "Basic " + b64encode(f"{url.username}:{url.password}".encode()).decode()
        self.address = url.copy_with(username=None, password=None, fragment=None)
        self.url, self.ips = str(self.address), ips

    def request(self, n=0):
        headers = {"Host": self.address.netloc.decode("ascii")}
        if self.auth:
            headers["Authorization"] = self.auth
        named = not _is_ip(self.host)
        return {"url": self.address.copy_with(host=self.ips[n]), "headers": headers,
                "extensions": {"sni_hostname": self.host.rstrip(".")} if named else {}}


def _forbid_all(_ip):
    return False


is_public = _forbid_all               # handed in: is this IP on the public internet?
pick = (lambda vi, en: vi)            # handed in: the sentence in the owner's language
sentence_of = (lambda key: key)       # handed in: the sentence the word files keep under a key


def configure(*, public_check, chooser, words):
    global is_public, pick, sentence_of
    is_public, pick, sentence_of = public_check, chooser, words


def refusal(key, status=0, **values):
    """The error whose sentence is kept in the word files."""
    return PageError(fill(sentence_of(key), **values), status)


def _is_ip(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _broken():
    return BadAddress(pick("Địa chỉ này không đúng. Hãy chép lại cả địa chỉ từ trình duyệt.",
                           "This address is not valid. Copy the whole address from your browser."))


def _inside():
    return refusal("ww.e.inside")


def _parse(typed):
    text = str(typed or "").strip()
    # Browsers show "%20" as a space, so copied addresses have them. A machine name never does.
    machine = re.match(r"[^/?#]*//[^/?#]*", text)
    start = machine.end() if machine else 0
    text = text[:start] + text[start:].replace(" ", "%20")
    if re.search(r"[\s\\\x00-\x1f\x7f]", text):
        raise _broken()
    try:
        parts = urlsplit(text)
        if parts.scheme not in PORTS:
            raise refusal("ww.e.scheme")
        url = httpx.URL(text)
        host = url.raw_host.decode("ascii")
        # Two readers must see one machine, or the one checked is not the one visited.
        agreed = parts.hostname and httpx.URL(scheme="http", host=parts.hostname).raw_host == url.raw_host
        ports = {parts.port or PORTS[parts.scheme] if parts.port != 0 else 0, url.port or PORTS[parts.scheme]}
    except PageError:
        raise
    except (ValueError, TypeError, httpx.InvalidURL):
        raise _broken() from None
    if not agreed or url.scheme != parts.scheme or len(ports) != 1:
        raise _broken()
    if ports - set(PORTS.values()):
        raise refusal("ww.e.port")
    return url, host


def _look_up(host, port):
    """Every IP of a host, in the order the system prefers them."""
    bare = host.rstrip(".")
    if bare == "localhost" or bare.endswith(".localhost") or "%" in host:
        raise _inside()
    if _is_ip(bare):
        return [bare]
    labels = bare.split(".")
    # "2130706433", "0x7f.1", "0177.0.0.1": numbers some resolvers read as an IP.
    odd = re.fullmatch(r"[0-9]+|0x[0-9a-f]*", labels[-1])
    if odd or len(bare) > 253 or not all(re.fullmatch(r"[a-z0-9_-]{1,63}", part) for part in labels):
        raise _broken()
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        found = []
    ips = list(dict.fromkeys(entry[4][0] for entry in found))
    if not ips:
        raise refusal("ww.e.host", host=bare)
    return ips


def approve(typed):
    """Check an address and return its Route, or raise PageError. Looks the name up, so it may wait."""
    url, host = _parse(typed)
    ips = _look_up(host, url.port or PORTS[url.scheme])
    for ip in ips:
        try:
            public = "%" not in ip and is_public(ip)
        except Exception:
            public = False
        if not public:
            raise _inside()
    return Route(url, ips)


def without_password(url):
    """An address fit for messages and logs."""
    return re.sub(r"(?<=//)[^/?#]*@", "", str(url or ""))
