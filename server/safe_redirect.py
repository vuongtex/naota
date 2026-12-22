"""Credential-safe redirects for stdlib urllib requests.

urllib's default redirect handler copies every request header, `Authorization` included, onto the
request it sends to whatever host a 3xx reply names. httpx already drops `Authorization` when a
redirect leaves the origin, so only the few urllib callers that carry a key need this.

`open_credentialed(req, timeout)` behaves like `urllib.request.urlopen` except that a redirect to
another origin keeps only harmless headers (Accept, User-Agent). The one exception is a plain
http -> https upgrade on the same host, which keeps its headers (httpx does the same).
"""

# NAOTA lets urllib build the redirected request as usual, then decides in one place whether the
# new address still belongs to the server the caller first asked. If it does not, the headers of
# the new request are rebuilt from an allow list, so a key can never ride along by accident.

from __future__ import annotations

import typing
import urllib.parse, urllib.request  # noqa: E401

SAFE_CROSS_ORIGIN_HEADERS = frozenset({'accept', 'user-agent'})
_PORT_WHEN_OMITTED = {'http': 80, 'https': 443}


class _Origin(typing.NamedTuple):
    scheme: str
    host: str
    port: typing.Optional[int]

    @classmethod
    def of(cls, url: str) -> '_Origin':
        """Lowercase scheme and host (trailing dot dropped), port filled in from the scheme when absent.
        A port that is not a number makes urllib raise ValueError, which callers treat as a refusal."""
        parts = urllib.parse.urlsplit(url)
        scheme = (parts.scheme or '').lower()
        host = (parts.hostname or '').lower().rstrip('.')
        explicit = parts.port
        return cls(scheme, host, _PORT_WHEN_OMITTED.get(scheme) if explicit is None else explicit)


def same_origin_or_upgrade(old_url: str, new_url: str) -> bool:
    """True when headers may follow: the same origin, or http -> https on the same host at default ports."""
    try:
        before = _Origin.of(old_url)
        after = _Origin.of(new_url)
    except ValueError:
        return False
    if before == after:
        return True
    if before.host != after.host:
        return False
    return (before.scheme, before.port) == ('http', 80) and (after.scheme, after.port) == ('https', 443)


def _keep_only_safe(headers: dict) -> dict:
    return {name: value for name, value in headers.items() if name.lower() in SAFE_CROSS_ORIGIN_HEADERS}


class _KeyGuardRedirect(urllib.request.HTTPRedirectHandler):
    """Follows redirects like urllib does, but strips sensitive headers once the target leaves home."""

    def __init__(self, home_url: str):
        self._home_url = home_url

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        follow_up = super().redirect_request(req, fp, code, msg, headers, newurl)
        if follow_up is not None:
            destination = urllib.parse.urljoin(req.full_url, newurl)
            if not same_origin_or_upgrade(self._home_url, destination):
                follow_up.headers = _keep_only_safe(follow_up.headers)
                follow_up.unredirected_hdrs = _keep_only_safe(follow_up.unredirected_hdrs)
        return follow_up


def build_credentialed_opener(original_url: str, *extra_handlers):
    return urllib.request.build_opener(_KeyGuardRedirect(original_url), *extra_handlers)


def open_credentialed(req: urllib.request.Request, timeout: float = None):
    """urlopen for a request that carries a key: the key never follows a redirect to another server."""
    opener = build_credentialed_opener(req.full_url)
    if timeout is None:
        return opener.open(req)
    return opener.open(req, timeout=timeout)
