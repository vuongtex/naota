"""Settings from the environment, and what the owner typed in the address bar."""
from __future__ import annotations

import ipaddress
import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Mapping
from urllib.parse import quote, quote_plus, urlsplit

GOOGLE = "https://www.google.com/search?q=%s"
ADDRESS_LIMIT = 4000
SLOW_FILE_SECONDS = 30.0  # the largest default file, 200 MB, written or read by a disk doing 7 MB a second
OFF = {"0", "off", "false", "no"}


@dataclass(frozen=True)
class Config:
    enabled: bool = True
    path: str = ""
    idle_min: int = 10
    max_tabs: int = 6
    max_download_mb: int = 200
    search: str = GOOGLE
    has_libs: bool = True

    @classmethod
    def read(cls, env: Mapping[str, str] | None = None) -> "Config":
        """Never raises: a wrong value falls back to its default."""
        env = os.environ if env is None else env

        def text(name: str) -> str:
            return str(env.get(name) or "").strip()

        def number(name: str, default: int, top: int) -> int:
            try:
                return min(top, max(1, int(float(text(name)))))
            except (ValueError, OverflowError):
                return default

        search = text("NAOTA_BROWSER_SEARCH")
        return cls(
            enabled=text("NAOTA_BROWSER").lower() not in OFF,
            path=text("NAOTA_BROWSER_PATH").strip('"'),
            idle_min=number("NAOTA_BROWSER_IDLE_MIN", cls.idle_min, 1440),
            max_tabs=number("NAOTA_BROWSER_MAX_TABS", cls.max_tabs, 30),
            max_download_mb=number("NAOTA_BROWSER_MAX_DOWNLOAD_MB", cls.max_download_mb, 10_000),
            search=search if re.match(r"https?://[^\s/]+", search, re.I) and "%s" in search else GOOGLE,
            has_libs=text("NAOTA_BROWSER_DEPS").lower() not in OFF,
        )


# Schemes that must be refused, never searched for. Page schemes of every
# Chromium flavour share a prefix, so prefixes are listed as well.
SCHEMES = {"file", "javascript", "data", "blob", "filesystem", "vbscript", "ftp", "ws", "wss", "about", "mailto", "tel",
           "sms", "intent", "content", "jar", "resource"}
SCHEME_PREFIXES = ("chrome", "edge", "view-source", "devtools", "isolated-app", "ms-", "moz-", "brave", "opera", "vivaldi")
SCHEME = re.compile(r"([a-z][a-z0-9+.\-]*):(.*)", re.I | re.S)
HOST = re.compile(r"[^\s/?#\\<>^|%\"'(){}\[\],;=!*$&+`~@:]+")


def resolve_address(typed: object, search: str = GOOGLE) -> str | None:
    """The address to open for what was typed, or None when it must be refused."""
    if not isinstance(typed, str) or len(typed) > ADDRESS_LIMIT:
        return None
    # Invisible characters are how a forbidden scheme hides from a plain look.
    text = "".join(c for c in typed if c in "\t\n\r" or unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    text = " ".join(re.split(r"\s+", text)).strip()
    squeezed = text.replace(" ", "")
    if not squeezed:
        return None
    match = SCHEME.fullmatch(squeezed)
    if match:
        scheme, rest = match[1].lower(), match[2]
        if scheme in ("http", "https"):
            return _web_address(scheme, SCHEME.fullmatch(text)[2] if SCHEME.fullmatch(text) else rest)
        if scheme in SCHEMES or scheme.startswith(SCHEME_PREFIXES) or rest.startswith("//"):
            return None
    if text.startswith("//"):
        return _web_address("https", text)
    host_part = re.split(r"[/?#\\]", text, maxsplit=1)[0]
    if " " not in host_part and "@" not in host_part:
        scheme = _guess_scheme(host_part)
        if scheme:
            return _web_address(scheme, "//" + text)
    return search.replace("%s", quote_plus(text))


def _guess_scheme(host_port: str) -> str:
    """`https` for a site, `http` for this machine and bare numbers, empty when it is just words."""
    if host_port.startswith("["):
        return "http" if _split_host(host_port) else ""
    host, _, port = host_port.partition(":")
    if port and not (port.isascii() and port.isdigit() and int(port) < 65536):
        return ""
    bare = host.lower().removesuffix(".")
    if bare == "localhost" or bare.endswith(".localhost") or _is_ip(bare):
        return "http"
    labels = bare.split(".")
    if len(labels) == 1:  # `nas:8080` can only be an address
        return "http" if port and HOST.fullmatch(bare) else ""
    if all(labels) and HOST.fullmatch(bare) and not labels[-1].isdigit():
        return "https"
    return ""


def _is_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


def _split_host(host_port: str) -> str:
    """The host, or empty when host and port do not make sense."""
    match = re.fullmatch(r"(\[[0-9a-f:.]+\]|[^:\[\]]+)(?::(\d*))?", host_port, re.I)
    if not match or (match[2] and int(match[2]) > 65535):
        return ""
    host = match[1]
    if host.startswith("["):
        return host if _is_ip(host[1:-1]) else ""
    return host if HOST.fullmatch(host) and host.strip(".") else ""


def _web_address(scheme: str, rest: str) -> str | None:
    match = re.fullmatch(r"\s*(?:[/\\]{2})?([^/\\?#]*)(.*)", rest, re.S)
    user, _, host_port = match[1].strip().rpartition("@")
    if not _split_host(host_port):
        return None
    tail = quote(match[2], safe="%/:=&?~#+!$,;'@()*[]\\|{}^`\"<>") if " " in match[2] else match[2]
    return f"{scheme}://{user + '@' if user else ''}{host_port}{tail or '/'}"


def is_web_address(url: object) -> bool:
    return isinstance(url, str) and url.lower().startswith(("http://", "https://")) and bool(urlsplit_host(url))


def urlsplit_host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").rstrip(".")
    except ValueError:
        return ""
