"""Send a urllib request that holds a key so that only the server it is meant for sees the key.

Plain `urllib.request.urlopen` copies every header onto a redirected request, wherever it points,
and sends a request for 127.0.0.1 through `http_proxy` when that is set. Here headers follow a
redirect only within one origin, and a loopback destination is always reached directly.
"""

import ipaddress
import urllib.error
import urllib.parse
import urllib.request

_PORT_WHEN_UNSAID = {'http': 80, 'https': 443}
# They say what kind of answer NAOTA can read and which program asks. That is the same for every
# server and holds no key, and some sites refuse a request without them. Any other header may be
# private.
_HARMLESS_HEADERS = {'accept', 'user-agent'}
# A followed redirect never carries a body, so headers about one would be wrong.
_BODY_HEADERS = {'transfer-encoding', 'expect', 'trailer'}


def _origin(url):
    """(scheme, host, port) of an http(s) address, or None when it cannot be read without doubt."""
    # urlsplit silently drops some control characters that other parsers keep. Never guess there.
    if not isinstance(url, str) or any(c <= ' ' or c in '\x7f\\' for c in url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if parts.scheme not in _PORT_WHEN_UNSAID or not host or port == 0:
        return None
    if '%' in host and ':' not in host:
        return None  # urllib decodes it before connecting; only an IPv6 scope id needs the sign
    host = host.removesuffix('.')
    return (parts.scheme, host, port or _PORT_WHEN_UNSAID[parts.scheme]) if host else None


def same_origin_or_upgrade(old_url, new_url) -> bool:
    """May headers sent to the first address also go to the second?"""
    old, new = _origin(old_url), _origin(new_url)
    if old is None or new is None:
        return False
    return old == new or (old == ('http', old[1], 80) and new == ('https', old[1], 443))


def _is_loopback(host) -> bool:
    if host == 'localhost' or host.endswith('.localhost'):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (getattr(ip, 'ipv4_mapped', None) or ip).is_loopback


def _require_target(url):
    """Refuse a bad address before anything is opened, without quoting it: it may hold a login."""
    if _origin(url) is None:
        raise urllib.error.URLError('the address is not a valid http or https address')
    if '@' in urllib.parse.urlsplit(url).netloc:
        raise urllib.error.URLError('an address with a user name or password in it is not opened')


class _Proxies(urllib.request.ProxyHandler):
    """The proxies of the environment, except for this machine: a proxy would see the key."""

    def proxy_open(self, req, proxy, type):
        if _is_loopback(_origin(req.full_url)[1]):
            return None  # the next handler connects directly
        return super().proxy_open(req, proxy, type)


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows redirects for one call and remembers which headers may still be sent."""

    def __init__(self, headers):
        self.headers = headers

    # Python 3.10 has no handler for 308.
    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        method = req.get_method()
        followed = method in ('GET', 'HEAD') or (method == 'POST' and code in (301, 302, 303))
        if not followed or urllib.parse.urlsplit(newurl).scheme not in _PORT_WHEN_UNSAID:
            raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)
        try:
            _require_target(newurl)
        except urllib.error.URLError:
            fp.close()
            raise

        # Assigned, not just filtered for this hop: once the chain left the origin, coming back to
        # it is the other server's idea, so the key stays out for the rest of the chain.
        if not same_origin_or_upgrade(req.full_url, newurl):
            self.headers = {k: v for k, v in self.headers.items() if k.lower() in _HARMLESS_HEADERS}
        kept = {
            name: value
            for name, value in self.headers.items()
            if name.lower() not in _BODY_HEADERS and not name.lower().startswith('content-')
        }
        return urllib.request.Request(
            newurl,
            headers=kept,
            origin_req_host=req.origin_req_host,
            unverifiable=True,
            method='HEAD' if method == 'HEAD' else 'GET',
        )


def open_credentialed(req, timeout=None):
    """Like `urllib.request.urlopen(req)`, but its headers stay with the server they are for."""
    _require_target(req.full_url)
    # Same precedence as urllib. Proxy-Authorization is left out: a destination must never see it,
    # and the proxy handler adds the proxy's own login to exactly the hops that use a proxy.
    headers = {
        name: value
        for name, value in {**req.headers, **req.unredirected_hdrs}.items()
        if name.lower() != 'proxy-authorization'
    }
    # urllib writes into the request it sends, so the caller's object is copied.
    first = urllib.request.Request(
        req.full_url,
        data=req.data,
        headers=headers,
        origin_req_host=req.origin_req_host,
        unverifiable=req.unverifiable,
        method=req.get_method(),
    )
    # A new opener for each call: it holds this call's headers, so threads do not share anything. It
    # has no handler for file, ftp or data addresses at all.
    opener = urllib.request.OpenerDirector()
    for handler in (
        _Proxies(),
        urllib.request.HTTPHandler(),
        urllib.request.HTTPSHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        _Redirects(headers),
        urllib.request.HTTPErrorProcessor(),
    ):
        opener.add_handler(handler)
    return opener.open(first) if timeout is None else opener.open(first, timeout=timeout)
