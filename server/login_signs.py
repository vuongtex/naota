"""Telling a login screen from an ordinary page by its final address and title."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from site_names import host_of

_LOGIN = {"dang-nhap", "dangnhap", "log-in", "login", "sign-in", "signin", "servicelogin",
          "interactivelogin", "accountchooser", "wp-login", "loginform"}
# Common words elsewhere, so they only count as the page itself.
_VERIFY_LAST = {"2fa", "captcha", "checkpoint", "mfa", "otp", "two-factor", "verify",
                "xac-minh", "xac-thuc"}
# Places whose own verification addresses are known.
_VERIFY_AT = {
    "facebook.com": {"checkpoint", "two-step-verification", "two-factor", "recover"},
    "instagram.com": {"challenge", "checkpoint", "two-factor"},
    "linkedin.com": {"checkpoint", "authwall", "uas"},
    "accounts.google.com": {"challenge"},
    "shopee.vn": {"verify"},
    "tiktok.com": {"verify"}}
_LOGIN_HOSTS = {"login.live.com", "login.microsoftonline.com", "id.zalo.me"}

_PHRASE = re.compile(r"(?:vui long |hay |ban can |please |you must |you need to )?"
                     r"(dang nhap|log in|login|sign in|signin)\b")
# Words that may follow the phrase on a real login screen.
_FILLER = set("""vao he thong tai khoan quan tri vien trang cua ban hoac dang ky de tiep tuc
    khach hang nguoi thanh voi bang
    to into your account or sign up signup register page with continue the portal form required
    admin customer member seller us dashboard now""".split())
_VERIFY_TITLES = {
    "xac minh", "xac minh tai khoan", "xac minh danh tinh", "xac minh bao mat", "xac minh 2 buoc",
    "xac minh hai buoc", "xac thuc hai yeu to", "xac thuc 2 yeu to", "xac thuc tai khoan",
    "nhap ma xac minh", "kiem tra bao mat", "phien dang nhap da het han",
    "security check", "security verification", "verify your identity", "verify your account",
    "verify it s you", "verify its you", "two factor authentication", "2 step verification",
    "two step verification", "enter verification code", "session expired"}


def _plain(text):
    """Lower case without accents, words separated by single spaces."""
    text = unicodedata.normalize("NFD", str(text or "").replace("\u0111", "d").replace("\u0110", "D"))
    text = "".join(char for char in text if unicodedata.category(char) != "Mn").casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _segments(url):
    parts = urlsplit(url)
    path = parts.path
    if parts.fragment.startswith(("/", "!/")):  # single-page apps keep their route here
        path += "/" + parts.fragment.lstrip("!").split("?", 1)[0]
    for piece in path.split("/"):
        piece = re.sub(r"\.[A-Za-z]{2,5}$", "", unquote(piece).split(";", 1)[0])
        if piece.strip():
            yield _plain(piece).replace(" ", "-")


def _login_address(url, host):
    if host in _LOGIN_HOSTS:
        return True
    parts = list(_segments(url))
    if any(part in _LOGIN for part in parts) or (parts and parts[-1] in _VERIFY_LAST):
        return True
    return any((host == home or host.endswith("." + home)) and any(part in words for part in parts)
               for home, words in _VERIFY_AT.items())


def _login_words(part, host):
    if part in _VERIFY_TITLES:
        return True
    found = _PHRASE.match(part)
    # "Log in to GitHub" is a login screen at github.com; "Log in faster" is an article.
    return bool(found) and all(word in _FILLER or (len(word) > 1 and word in host)
                               for word in part[found.end():].split())


def _login_title(title, host):
    parts = [_plain(part) for part in re.split(r"\s[-|\u2013\u2014\u00b7\u2022\u00bb]\s|\|",
                                               str(title or ""))]
    parts = [part for part in parts if part]
    if not parts:
        return False
    if _login_words(parts[0], host):
        return True
    # "Facebook - log in or sign up": the brand first, so the rest must be a brand.
    return (len(parts) > 1 and _login_words(parts[-1], host)
            and all(len(part.split()) <= 4 for part in parts[:-1]))


def looks_signed_out(final_url, title="", status=0):
    if status in (401, 403):
        return True
    host = host_of(final_url)
    try:
        return bool(host and _login_address(final_url, host)) or _login_title(title, host)
    except ValueError:
        return False
