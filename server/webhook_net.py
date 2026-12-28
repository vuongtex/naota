"""Outgoing calls that cannot be tricked into the owner's own network."""
import asyncio
import json
import os
import re
import socket
from datetime import timezone
from email.utils import parsedate_to_datetime
from ipaddress import IPv6Address, ip_address, ip_network
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from webhook_words import detail

KEEP_TEXT = 600  # imposed
# Scripts of customers answer with whole tables, and up to 64 KB of that has always been read as a receipt.
# A receiver may also repeat all ten headers of 2000 before its own words, and those count only once the keys are hidden.
# JSON may write one character as six bytes (\u1ea1).
READ_BYTES = 64 * 1024 + 10 * 2000 + 6 * KEEP_TEXT
RETRY_AFTER_MAX_S = 86400  # imposed

_nets = lambda text: tuple(ip_network(n) for n in text.split())  # noqa: E731
ALWAYS = _nets("169.254.0.0/16 fe80::/10 fd00:ec2::254/128 100.100.100.200/32")
PRIVATE = _nets("10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 127.0.0.0/8 100.64.0.0/10 ::1/128 fc00::/7")
RESERVED = _nets("0.0.0.0/8 192.0.0.0/24 192.0.2.0/24 192.88.99.0/24 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24 "
                 "224.0.0.0/4 240.0.0.0/4 2001::/23 2001:db8::/32 3fff::/20")
_GLOBAL6 = ip_network("2000::/3")


def embedded_v4(ip):
    """IPv4 carried inside IPv6. The app hands in its own reader; this is the fallback."""
    if ip.ipv4_mapped or ip.sixtofour:
        return ip.ipv4_mapped or ip.sixtofour
    if ip.teredo:
        return ip.teredo[1]
    if ip in ip_network("64:ff9b::/96") or int(ip) >> 32 == 0 and int(ip) > 0xFFFF:
        return ip_address(int(ip) & 0xFFFFFFFF)
    return None


def _forms(address, unwrap):
    try:
        ip = ip_address(str(address).split("%")[0])
    except ValueError:
        return None
    if isinstance(ip, IPv6Address):
        inner = (unwrap or embedded_v4)(ip)
        return ip, ip_address(str(inner)) if inner else None
    return ip, None


def _within(ip, nets):
    return any(ip.version == net.version and ip in net for net in nets)


def always_blocked(address, unwrap=None):
    """Addresses that hand out cloud machine keys: never reachable, whatever the owner allows."""
    forms = _forms(address, unwrap)
    return forms is None or any(ip is not None and _within(ip, ALWAYS) for ip in forms)


def blocked_by_default(address, unwrap=None):
    """Everything that is not an ordinary public address."""
    forms = _forms(address, unwrap)
    if forms is None:
        return True
    ip, inner = forms
    if inner is not None:
        return blocked_by_default(inner)
    if ip.version == 6 and ip not in _GLOBAL6:
        return True
    return _within(ip, ALWAYS + PRIVATE + RESERVED)


def _private_only(address, unwrap):
    ip, inner = _forms(address, unwrap)
    return _within(inner or ip, PRIVATE)


class NotSent(Exception):
    """Certain that nothing left this machine. `status` is what the delivery becomes."""

    def __init__(self, status, text):
        super().__init__(text)
        self.status, self.text = status, text


def outside_calls_off():
    return os.environ.get("NAOTA_WH_NO_NETWORK", "") == "1"


def system_resolve(host, port):
    return list(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))


async def addresses_for(url, allow_private, resolve, unwrap=None):
    """Every address of the host, all checked. One bad address refuses the lot."""
    if outside_calls_off():
        raise NotSent("blocked", detail("no_network"))
    parts = urlsplit(url)
    host, port = parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)
    try:
        ip_address(host)
        found = [host]
    except ValueError:
        try:
            found = await resolve(host, port)
        except (OSError, UnicodeError):
            found = []
    if not found:
        raise NotSent("retry", detail("dns"))
    for address in found:
        if always_blocked(address, unwrap):
            raise NotSent("failed", detail("never", ip=address))
        if blocked_by_default(address, unwrap) and not (allow_private and _private_only(address, unwrap)):
            raise NotSent("failed", detail("private" if _private_only(address, unwrap) else "never", ip=address))
    return found


class Reply:
    def __init__(self, status, headers, body, complete):
        self.status, self.headers, self.body, self.complete = status, headers, body, complete

    @property
    def text(self):
        return self.body.decode("utf-8", "replace")


class Broken(Exception):
    """The connection failed. `sent` False means the request certainly never arrived."""

    def __init__(self, sent, kind):
        super().__init__(kind)
        self.sent, self.kind = sent, kind


async def call(method, url, addresses, headers, content, seconds, transport=None):
    """One request, straight to a checked address, with TLS still verified against the name."""
    import httpx
    parts = urlsplit(url)
    host = parts.hostname
    headers = {"host": parts.netloc, "accept-encoding": "identity", **headers}
    reached = False

    async def once(address):
        nonlocal reached
        shown = f"[{address}]" if ":" in address else address
        target = urlunsplit((parts.scheme, shown + (f":{parts.port}" if parts.port else ""), parts.path or "/", parts.query, ""))
        request = client.build_request(method, target, headers=headers, content=content, extensions={"sni_hostname": host})
        request.extensions["timeout"] = httpx.Timeout(seconds).as_dict()
        response = await client.send(request, stream=True)
        reached = True
        body, complete = b"", True
        try:
            # Raw bytes: an answer that unpacks to gigabytes is never unpacked. A fake network hands over a read answer.
            async for chunk in response.aiter_bytes() if response.is_closed else response.aiter_raw():
                body += chunk
                if len(body) >= READ_BYTES:
                    body = body[:READ_BYTES]
                    break
        except (httpx.HTTPError, httpx.StreamError):
            complete = False
        finally:
            await response.aclose()
        return Reply(response.status_code, response.headers, body, complete)

    async with httpx.AsyncClient(transport=transport, trust_env=False, follow_redirects=False, verify=True) as client:
        last = None
        for address in addresses[:4]:  # four waits of 15 s are the 60 s an action may take at most
            try:
                return await asyncio.wait_for(once(address), seconds + 1)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout, httpx.UnsupportedProtocol) as error:
                last = Broken(False, type(error).__name__)
            except (httpx.TimeoutException, asyncio.TimeoutError):
                raise Broken(True, "timeout") from None
            except httpx.HTTPError as error:
                raise Broken(True, type(error).__name__) from None
        raise last


def hide(text, secrets):
    """Remove our own keys from what a receiver echoes back."""
    for secret in secrets:
        pieces = [secret] + [p for p in secret.split(" ") if len(p) >= 8]
        for piece in pieces:
            for form in {piece, quote(piece, safe=""), json.dumps(piece)[1:-1]}:
                text = text.replace(form, "••••")
    return text


def retry_after(value, now):
    """Seconds from a Retry-After header, in either of its two forms; None when absent or unreadable."""
    value = (value or "").strip()
    if re.fullmatch(r"\d{1,9}", value, re.A):
        return min(int(value), RETRY_AFTER_MAX_S)
    try:
        at = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    return min(max(0, at.timestamp() - now), RETRY_AFTER_MAX_S)


def add_query(url, values):
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True) if parts.query else []
    extra = urlencode([(k, v) for k, v in values.items() if k not in dict(query)])
    return urlunsplit(parts._replace(query="&".join(p for p in (parts.query, extra) if p)))


def read_http(reply, safe, now, secrets=()):
    """What an answer from an ordinary receiver means."""
    code, text = reply.status, hide(reply.text, secrets)[:KEEP_TEXT]
    out = {"http_status": code, "receipt": {"status": code, "body": text}, "maybe_acted": False}
    if 200 <= code < 300:
        accepted = code == 202
        return {**out, "status": "accepted" if accepted else "completed", "maybe_acted": True,
                "detail": detail("http_accepted" if accepted else "http_ok", code=code)}
    if code == 429:
        return {**out, "status": "retry", "detail": detail("http_busy"), "retry_after": retry_after(reply.headers.get("retry-after"), now)}
    if code in (401, 403):
        return {**out, "status": "blocked", "detail": detail("http_auth", code=code)}
    if 400 <= code < 500:
        return {**out, "status": "failed", "detail": detail("http_refused", code=code)}
    if code >= 500:
        return {**out, "status": "retry" if safe else "unknown", "detail": detail("http_server", code=code), "maybe_acted": True}
    return {**out, "status": "unknown", "detail": detail("http_redirect", code=code), "maybe_acted": True}


def read_script(reply, own_id, secrets=(), followed=False):
    """What an Apps Script receipt means."""
    out = {"http_status": reply.status, "maybe_acted": True}
    try:
        receipt = json.loads(reply.text) if reply.complete and 200 <= reply.status < 300 else None
    except (ValueError, RecursionError):
        receipt = None
    if not isinstance(receipt, dict) or not ("ok" in receipt or "accepted" in receipt):
        if followed:
            return {**out, "status": "unknown", "detail": detail("script_lost")}
        return {**out, "status": "failed", "detail": detail("script_page"), "maybe_acted": False}
    kept = {k: hide(str(v), secrets)[:KEEP_TEXT] if isinstance(v, (str, dict, list)) else v
            for k, v in receipt.items()}
    out["receipt"] = kept
    if receipt.get("delivery_id") not in (None, "", own_id):
        return {**out, "status": "unknown", "detail": detail("script_other_id")}
    if receipt.get("ok") is True:
        return {**out, "status": "completed", "detail": detail("script_duplicate" if receipt.get("duplicate") else "script_ok")}
    if receipt.get("accepted") is True:
        return {**out, "status": "accepted", "detail": detail("http_accepted", code=reply.status)}
    error = hide(str(receipt.get("error") or "no reason given"), secrets)[:KEEP_TEXT]
    return {**out, "status": "failed", "detail": detail("script_error", error=error)}
