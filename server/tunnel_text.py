"""Pure text work for the remote tunnel: tokens, addresses, and what cloudflared prints."""
import base64
import ipaddress
import json
import re
from urllib.parse import urlsplit

_TOKEN = re.compile(r"eyJ[A-Za-z0-9_+/-]*={0,2}")
_SECRETISH = re.compile(r"eyJ[A-Za-z0-9_+/=-]*")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_QUICK = re.compile(r"https://((?:[a-z0-9-]+\.)+trycloudflare\.com)\b", re.I)
_PREFIX = re.compile(r"^\S*\d{4}-\d\d-\d\d[T ]\S+\s+(?:[A-Z]{3}\s+)?")
_REJECTED = re.compile(r"invalid tunnel secret|provided tunnel token is not valid", re.I)


def read_token(text):
    """(token, tunnel id) found in anything Cloudflare tells people to paste, or ("", "")."""
    for found in _TOKEN.findall(str(text or "")):
        plain = found.rstrip("=").replace("-", "+").replace("_", "/")
        try:
            data = json.loads(base64.b64decode(plain + "=" * (-len(plain) % 4), validate=True))
        except (ValueError, RecursionError):
            continue
        if isinstance(data, dict) and all(isinstance(data.get(key), str) and data[key] for key in "ats"):
            return found, data["t"]
    return "", ""


def make_mask(token):
    """A function that hides the tunnel token in a line of output."""
    hidden = [token, token.rstrip("=")] if token else []

    def mask(line):
        for secret in hidden:
            line = line.replace(secret, "[token]")
        return _SECRETISH.sub("[token]", line)
    return mask


def plain_line(line):
    return _ANSI.sub("", line).strip()


def last_words(lines, limit=300):
    """The last thing a program said, without its timestamp."""
    said = [_PREFIX.sub("", line) for line in lines if line.strip()]
    return said[-1][:limit] if said else ""


def app_address(env):
    """Where this app really listens, as a service address."""
    host = str(env.get("NAOTA_HOST") or "").strip().strip("[]") or "127.0.0.1"
    try:
        port = int(str(env.get("NAOTA_PORT") or "").strip() or 7777)
    except ValueError:
        port = 7777
    port = port if 0 < port < 65536 else 7777
    try:
        address = ipaddress.ip_address(host)
        if address.is_unspecified:
            host = "127.0.0.1"
        elif address.version == 6:
            host = f"[{host}]"
    except ValueError:
        host = "127.0.0.1" if host == "*" else host
    return f"http://{host}:{port}"


def is_this_app(service, target, own_names=()):
    """Does a service address set at Cloudflare lead to this app?"""
    try:
        theirs, ours = urlsplit(service), urlsplit(target)
        host, port = (theirs.hostname or "").rstrip("."), theirs.port or 80
    except ValueError:
        return False
    if theirs.scheme.lower() != "http" or port != ours.port:
        return False
    try:
        address = ipaddress.ip_address(host)
        if address.is_loopback or address.is_unspecified:
            return True
    except ValueError:
        pass
    return host in {"localhost", ours.hostname} | {name.lower().rstrip(".") for name in own_names}


def quick_link(line):
    """The random public link; the address of Cloudflare's own API is not one."""
    for host in _QUICK.findall(line):
        if host.lower() != "api.trycloudflare.com":
            return "https://" + host.lower()
    return ""


def is_connected(line):
    low = line.lower()
    return "registered tunnel connection" in low.replace("unregistered", "") \
        or "connection registered" in low


def is_rejected(line, connected):
    if _REJECTED.search(line):
        return True
    low = line.lower()
    # While traffic flows, "unauthorized" may simply describe a visitor's request.
    return "unauthorized" in low and (not connected or "regist" in low)


def quick_refused(line):
    low = line.lower()
    return "failed to request quick tunnel" in low or "failed to unmarshal quick tunnel" in low


def read_ingress(line):
    """[(hostname, service)] from a configuration line, or None for any other line."""
    if "updated to new configuration" not in line.lower():
        return None
    decoder = json.JSONDecoder()
    for text in (line, line.replace('\\"', '"').replace("\\\\", "\\")):
        for start in re.finditer(r"\{", text):
            try:
                data, _ = decoder.raw_decode(text, start.start())
            except (ValueError, RecursionError):
                continue
            if isinstance(data, dict) and isinstance(data.get("ingress"), list):
                return [(rule["hostname"].lower(), str(rule.get("service") or ""))
                        for rule in data["ingress"]
                        if isinstance(rule, dict) and isinstance(rule.get("hostname"), str)
                        and rule["hostname"]]
    return None
