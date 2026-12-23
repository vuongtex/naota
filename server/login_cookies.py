"""Reading pasted cookies, and deciding which cookie may go to which address."""
import json
import math
import re
import time
import unicodedata
from urllib.parse import urlsplit

from site_names import clean_host, host_of, is_ip, is_shared, site_of, web_address

MAX_COOKIES = 600
MAX_TEXT = 1_048_576  # the page accepts files up to 1 MB
_SAME_SITE = {"none": "None", "no_restriction": "None", "strict": "Strict"}


class Unreadable(Exception):
    """Why a paste was refused; the vault turns .reason into words."""

    def __init__(self, reason, count=0):
        super().__init__(reason)
        self.reason, self.count = reason, count


def _sendable(text):
    try:
        text.encode("utf-8")
    except UnicodeError:
        return False
    return not any(unicodedata.category(char) == "Cc" for char in text)


def _expiry(raw):
    """Seconds since 1970, or -1 for a session cookie."""
    try:
        when = float(raw) if not isinstance(raw, bool) else 0.0
    except (TypeError, ValueError, OverflowError):
        return -1
    if not math.isfinite(when) or when <= 0:
        return -1
    return when / 1000 if when > 1e11 else when


def clean_cookie(raw):
    """One cookie in stored form, or None when it is broken."""
    if not isinstance(raw, dict):
        return None
    name, value = raw.get("name"), raw.get("value")
    name = "" if name is None else str(name).strip()
    value = "" if value is None else str(value)
    if not name or ";" in name or "=" in name or ";" in value:
        return None
    if not _sendable(name) or not _sendable(value):
        return None
    typed = str(raw.get("domain") or "").strip()
    host = clean_host(typed.lstrip("."))
    if "." not in host or is_shared(host):
        return None
    only_host = raw.get("hostOnly")
    wide = not only_host if isinstance(only_host, bool) else typed.startswith(".")
    path = str(raw.get("path") or "")
    if not path.startswith("/") or not _sendable(path) or ";" in path:
        path = "/"
    when = next((raw[key] for key in ("expirationDate", "expires", "expiry")
                 if raw.get(key) is not None), None)
    return {"name": name, "value": value,
            "domain": "." + host if wide and not is_ip(host) else host, "path": path,
            "expires": -1 if raw.get("session") is True else _expiry(when),
            "httpOnly": raw.get("httpOnly") is True, "secure": raw.get("secure") is True,
            "sameSite": _SAME_SITE.get(str(raw.get("sameSite") or "").strip().lower(), "Lax")}


def clean_all(raws):
    """Good cookies only; a later duplicate wins, as in a browser."""
    kept = {}
    for raw in raws or ():
        cookie = clean_cookie(raw)
        if cookie:
            key = (cookie["name"], cookie["domain"], cookie["path"])
            kept.pop(key, None)
            kept[key] = cookie
    return list(kept.values())


def clean_origins(raws):
    kept = []
    for raw in raws if isinstance(raws, list) else ():
        if not isinstance(raw, dict) or not host_of(raw.get("origin")):
            continue
        parts = urlsplit(str(raw["origin"]).strip())
        items = raw.get("localStorage")
        items = [{"name": item["name"], "value": item["value"]}
                 for item in (items if isinstance(items, list) else ())
                 if isinstance(item, dict) and isinstance(item.get("name"), str)
                 and isinstance(item.get("value"), str)]
        if items:
            kept.append({"origin": f"{parts.scheme}://{parts.netloc}", "localStorage": items})
    return kept


def _from_json(text):
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise Unreadable("json") from None
    if isinstance(data, dict):
        if isinstance(data.get("cookies"), list):
            return data["cookies"], data.get("origins")
        data = [data]
    return data, None


def _columns(line):
    """The seven Netscape columns, or None when the line is something else."""
    parts = line.split("\t", 6)
    if len(parts) < 6:  # tabs often become spaces when copied from a screen
        parts = line.split(None, 6)
    flags = [part.strip().upper() for part in parts[1:4:2]]
    if len(parts) < 6 or len(flags) < 2 or not set(flags) <= {"TRUE", "FALSE"}:
        return None
    return parts + [""] * (7 - len(parts))


def _from_table(text):
    found = []
    for line in text.splitlines():
        http_only = line.startswith("#HttpOnly_")
        if http_only:
            line = line[len("#HttpOnly_"):]
        elif line.lstrip().startswith("#"):
            continue
        row = _columns(line)
        if row:
            found.append({"domain": row[0], "hostOnly": row[1].strip().upper() != "TRUE",
                          "path": row[2].strip(), "secure": row[3].strip().upper() == "TRUE",
                          "expires": row[4].strip(), "name": row[5], "value": row[6],
                          "httpOnly": http_only})
    return found


def _from_header(text, site):
    lines = [line for line in text.splitlines() if re.match(r"\s*cookie\s*:", line, re.I)]
    text = re.sub(r"^\s*cookie\s*:", "", lines[0] if lines else text, flags=re.I)
    pairs = [piece.split("=", 1) for piece in text.split(";") if "=" in piece]
    if not pairs or text.lstrip().startswith("#"):
        raise Unreadable("nothing")
    if not str(site or "").strip():
        raise Unreadable("site")
    host = host_of(web_address(site))
    if "." not in host or is_shared(host):
        raise Unreadable("bad_site")
    wide = host[4:] if host.startswith("www.") and "." in host[4:] else host
    # Browsers refuse a "__Host-" cookie that also covers subdomains.
    return [{"name": name, "value": value.strip(), "secure": True,
             "domain": host if name.strip().startswith("__Host-") else "." + wide}
            for name, value in pairs]


def read_paste(text, site=""):
    """(cookies, origins) from any of the four accepted forms."""
    text = str(text or "")
    if len(text) > MAX_TEXT:
        raise Unreadable("long")
    for mark in ("\ufeff", "\u00ef\u00bb\u00bf"):  # a BOM, read properly or as Latin-1
        text = text[len(mark):] if text.startswith(mark) else text
    if not text.strip():
        raise Unreadable("empty")
    origins = None
    if text.lstrip()[0] in "[{":
        raws, origins = _from_json(text)
    else:
        raws = _from_table(text) or _from_header(text, site)
    cookies = clean_all(raws)
    if not cookies:
        raise Unreadable("nothing")
    if len(cookies) > MAX_COOKIES:
        raise Unreadable("many", len(cookies))
    return cookies, clean_origins(origins)


def domains_of(cookies):
    return sorted({cookie["domain"].lstrip(".") for cookie in cookies})


def latest_expiry(cookies):
    return max((cookie["expires"] for cookie in cookies if cookie["expires"] > 0), default=0)


def covers(domains, host):
    """Cheap first look: could any of these plain domains concern this host?"""
    return any(host == name or host.endswith("." + name) for name in domains)


def matching(cookies, url, now=None):
    """Cookies a browser would send to url, most specific path first.
    now=0 ignores expiry, to ask whether a login is meant for an address at all."""
    host = host_of(url)
    if not host:
        return []
    now = time.time() if now is None else now
    parts = urlsplit(url.strip())
    path, found = parts.path or "/", []
    for cookie in cookies or ():
        name = str(cookie.get("domain") or "").lower()
        bare = name.lstrip(".")
        if is_shared(bare):
            continue
        if host != bare and not (name.startswith(".") and host.endswith("." + bare)
                                 and not is_ip(host)):
            continue
        if cookie.get("secure") and parts.scheme != "https":
            continue
        if 0 < (cookie.get("expires") or -1) <= now:
            continue
        scope = str(cookie.get("path") or "/")
        if path != scope and not path.startswith(scope if scope.endswith("/") else scope + "/"):
            continue
        found.append(cookie)
    return sorted(found, key=lambda cookie: -len(cookie.get("path") or "/"))


def cookie_line(cookies, url, now=None):
    """K-1: the Cookie header for one hop, "" when nothing may go there."""
    return "; ".join(f"{cookie['name']}={cookie['value']}"
                     for cookie in matching(cookies, url, now))


def in_sites(cookies, sites):
    return [cookie for cookie in cookies if site_of(cookie["domain"]) in sites]


def to_chromium(cookie):
    """Stored form to a CDP Network.CookieParam."""
    host = cookie["domain"]
    out = {key: cookie[key] for key in ("name", "value", "path", "secure", "httpOnly", "sameSite")}
    if out["sameSite"] == "None" and not out["secure"]:
        out["sameSite"] = "Lax"  # Chromium rejects the pair, and one reject can sink a batch
    if host.startswith("."):
        out["domain"] = host
    else:
        # Always https: from http Chromium refuses a cookie when a secure one has the same name.
        out["url"] = f"https://{host}{cookie['path']}"
    if cookie["expires"] > 0:
        out["expires"] = cookie["expires"]
    return out


def from_chromium(raw, now=None):
    """CDP Network.Cookie to stored form; None for partitioned, broken or expired ones."""
    if not isinstance(raw, dict) or raw.get("partitionKey"):
        return None
    cookie = clean_cookie(raw)
    if cookie and 0 < cookie["expires"] <= (time.time() if now is None else now):
        return None
    return cookie
