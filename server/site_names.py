"""Host names: what is a real one, and which hosts belong to one owner."""
import ipaddress
import re
from urllib.parse import urlsplit

# Every second level under .vn that is sold to many owners.
_VN = "ac ai biz com edu gov health id info int io name net org pro"
# Second levels shared by many owners under other country domains.
_ABROAD = {"ac", "co", "com", "edu", "go", "gob", "gouv", "gov", "mil", "ne", "net",
           "nom", "or", "org"}
_SHARED = {name + ".vn" for name in _VN.split()} | {
    "id.au", "asn.au", "ltd.uk", "me.uk", "nhs.uk", "plc.uk", "sch.uk", "web.id", "my.id",
    "sch.id", "biz.id", "in.th", "per.sg", "firm.in", "gen.in", "ind.in", "idv.tw", "idv.hk",
    # Hosting names where each customer gets a subdomain; browsers treat them the same way.
    "azurewebsites.net", "blogspot.com", "cloudfront.net", "firebaseapp.com", "github.io",
    "gitlab.io", "herokuapp.com", "myshopify.com", "netlify.app", "ngrok-free.app",
    "onrender.com", "pages.dev", "trycloudflare.com", "vercel.app", "web.app", "workers.dev"}
_LABEL = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\Z")


def is_ip(host):
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def clean_host(text):
    """Lower-case ASCII host name, or "" when it is not one."""
    host = str(text or "").strip().lower().rstrip(".")
    if host and not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            return ""
    if is_ip(host):
        return host
    if len(host) > 253 or not all(_LABEL.match(part) for part in host.split(".")):
        return ""
    # A dotted name ending in digits is a broken IP address, never a domain.
    return "" if host.rsplit(".", 1)[-1].isdigit() else host


def host_of(url):
    try:
        parts = urlsplit(str(url or "").strip())
        parts.port  # raises when the port is nonsense
        return clean_host(parts.hostname) if parts.scheme in ("http", "https") else ""
    except ValueError:
        return ""


def is_shared(host):
    """True for names such as com.vn that nobody owns alone."""
    if host in _SHARED:
        return True
    left, _, top = host.partition(".")
    return len(top) == 2 and top != "vn" and left in _ABROAD


def site_of(host):
    """The registrable name: what an owner means by "one site"."""
    host = clean_host(str(host or "").lstrip("."))
    if not host or is_ip(host) or "." not in host:
        return host
    parts = host.split(".")
    keep = 3 if is_shared(".".join(parts[-2:])) else 2
    return ".".join(parts[-keep:])


def web_address(text):
    """A http(s) address from what a person typed, or "" when it is not one."""
    text = str(text or "").strip()
    if not text or re.search(r"[\s\x00-\x1f\x7f\\]", text):
        return ""
    if not re.match(r"https?://", text, re.I):
        if "://" in text:
            return ""
        text = "https://" + text
    text = re.sub(r"^https?", lambda found: found.group().lower(), text, flags=re.I)
    host = host_of(text)
    return text if host and ("." in host or host == "localhost" or is_ip(host)) else ""
