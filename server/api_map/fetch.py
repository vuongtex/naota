"""Download one candidate spec URL, hop by hop, never leaking the key."""
import asyncio
import codecs
import re
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

MAX_SPEC_BYTES = 10 * 1024 * 1024   # imposed (L2-12)
MAX_HOPS = 5                        # imposed (L2-12)
MAX_REQUESTS = 15                   # imposed (L2-37): for the whole search, redirects included
TOTAL_S = 90.0                      # imposed (10.7)
REDIRECTS = (301, 302, 303, 307, 308)
ACCEPT = "application/json, application/yaml, text/yaml, */*"
_CHARSET = re.compile(r"charset\s*=\s*\"?([\w.:-]+)", re.I)
# Where the API frameworks with the most users publish their description by default, best known first.
PROBES = (
    "openapi.json",                  # FastAPI, Hono; hand-written files
    "swagger.json",                  # Flask-RESTX, Swagger UI, drf-yasg
    "v3/api-docs",                   # Spring Boot with springdoc
    "openapi.yaml",                  # hand-written files, Connexion
    "swagger/v1/swagger.json",       # ASP.NET Core with Swashbuckle
    "openapi/v1.json",               # ASP.NET Core 9 and later
    "api-json",                      # NestJS with docs at /api
    "api/schema/",                   # Django REST framework with drf-spectacular
    "docs-json",                     # NestJS with docs at /docs
    "docs/api-docs.json",            # Laravel with L5-Swagger
    "api-docs.json",                 # Express with swagger-jsdoc
    "swagger/doc.json",              # Go with swaggo
    "api-docs/v1/swagger.yaml",      # Rails with rswag
    "api/openapi.json",              # Django Ninja
    "v2/api-docs",                   # Spring Boot with springfox
)
UNDER_BASE = 4                      # how many of them are also tried below a base URL with a path; see quyet-dinh.md


@dataclass
class Limits:
    total_s: float = TOTAL_S
    max_requests: int = MAX_REQUESTS
    max_spec_bytes: int = MAX_SPEC_BYTES
    max_hops: int = MAX_HOPS


def origin_text(origin) -> str:
    scheme, host, port = origin
    default = {"http": 80, "https": 443}.get(scheme)
    return f"{scheme}://{host}" + ("" if port == default else f":{port}")


def probe_urls(base_url: str, origin) -> list:
    """Candidates under the base URL first, then at the root of the same server."""
    base, top = base_url if base_url.endswith("/") else base_url + "/", origin_text(origin) + "/"
    under = [] if urlsplit(base).path == "/" else [urljoin(base, probe) for probe in PROBES[:UNDER_BASE]]
    return list(dict.fromkeys(under + [urljoin(top, probe) for probe in PROBES]))


def decode(raw: bytes, content_type) -> str:
    """Unknown charsets are read as UTF-8 (L2-13)."""
    named = _CHARSET.search(content_type or "")
    encoding = "utf-8"
    if named:
        try:
            encoding = codecs.lookup(named.group(1)).name
        except LookupError:
            pass
    return raw.decode(encoding, "replace").lstrip("\ufeff")


class Fetcher:
    def __init__(self, deps, limits: Limits, base_origin, docs_origin, auth_headers: dict,
                 auth_query: dict, extra_headers: dict, secrets: list, deadline: float):
        self.deps = deps
        self.limits = limits
        self.base_origin = base_origin
        self.known = {base_origin, docs_origin} - {None}
        self.headers = {**extra_headers, **auth_headers}
        self.query = dict(auth_query)
        self.secrets = [str(s) for s in secrets if s]
        self.deadline = deadline
        self.requests = 0
        self.dead = set()            # addresses that gave nothing: many places may redirect to one login page

    def _with_key(self, url: str) -> str:
        parts = urlsplit(url)
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        have = {name for name, _ in pairs}
        pairs += [(k, v) for k, v in self.query.items() if k not in have]
        return urlunsplit(parts._replace(query=urlencode(pairs)))

    def _leaks(self, url: str) -> bool:
        seen = (url, unquote(url))
        return any(form in text for s in self.secrets for form in (s, quote(s, safe="")) for text in seen)

    def _next(self, url: str, location) -> tuple:
        """Where a redirect leads, or (None, problem)."""
        try:
            target = urljoin(url, (location or "").strip())
            origin = self.deps.origin_of(target) if location else None
            if origin is None:
                return None, "missing"
            if origin != self.base_origin:           # the key stays with the base server
                parts = urlsplit(target)
                pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                         if k not in self.query]
                target = urlunsplit(parts._replace(query=urlencode(pairs)))
                if self._leaks(target):
                    return None, "unsafe"
            return target, ""
        except ValueError:
            return None, "missing"

    async def _body(self, response) -> tuple:
        declared = response.headers.get("content-length", "")
        plain = "content-encoding" not in response.headers
        if plain and declared.isdigit() and int(declared) > self.limits.max_spec_bytes:
            return None, "large"                     # refuse before reading megabytes
        chunks, size = [], 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > self.limits.max_spec_bytes:
                return None, "large"
            chunks.append(chunk)
        return decode(b"".join(chunks), response.headers.get("content-type")), ""

    async def get(self, client, url: str, attempts_left: int = 1) -> tuple:
        """(text, '') or (None, 'missing' | 'large' | 'unsafe' | 'timeout')."""
        try:
            return await self._get(client, url, max(attempts_left, 1))
        except asyncio.TimeoutError:
            return None, "timeout" if time.monotonic() >= self.deadline else "missing"
        except Exception:                            # network libraries raise many types
            return None, "missing"

    async def _get(self, client, url: str, attempts_left: int) -> tuple:
        on_base = True                               # false for good once the chain leaves the base server
        for _hop in range(self.limits.max_hops + 1):
            origin = self.deps.origin_of(url)
            if origin is None:
                return None, "missing"
            if origin not in self.known and not await self.deps.is_public_url(url):
                return None, "unsafe"
            on_base = on_base and origin == self.base_origin
            if self.requests >= self.limits.max_requests or (url, on_base) in self.dead:
                return None, "missing"
            self.requests += 1
            self.dead.add((url, on_base))
            left = self.deadline - time.monotonic()
            if left <= 0:
                return None, "timeout"
            request = client.build_request(
                "GET", self._with_key(url) if on_base else url,
                headers={"Accept": ACCEPT, **(self.headers if on_base else {})})
            # Waiting for the first answer gets a fair share; a body may use all that is left.
            # A timer may ring a moment before its time, so which one rang tells what is over, not the clock.
            try:
                response = await asyncio.wait_for(client.send(request, stream=True), left / attempts_left)
            except asyncio.TimeoutError:
                return None, "missing" if attempts_left > 1 else "timeout"
            try:
                if response.status_code in REDIRECTS:
                    url, problem = self._next(url, response.headers.get("location"))
                    if url is None:
                        return None, problem
                    continue
                if response.status_code != 200:
                    return None, "missing"
                try:
                    return await asyncio.wait_for(self._body(response), self.deadline - time.monotonic())
                except asyncio.TimeoutError:
                    return None, "timeout"
            finally:
                await response.aclose()
        return None, "missing"
