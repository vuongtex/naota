"""The one GitHub account of this Naota: connect, keep signed in, say who it is."""
import hashlib
import re
import threading
import time

from github_api import ANSWER_S, CONNECT_S, GitHubApi
from github_common import FRESH_S, GitHubError, HubError, number
from github_git import NETWORK_S

_CLASSIC = re.compile(r"(ghp_|gho_).+|[0-9a-f]{40}")
_NEEDED = ("repo", "workflow")
RENEW_BEFORE = NETWORK_S             # s: a token handed out now outlives the longest git command that carries it
RETRY_RENEW = CONNECT_S + ANSWER_S   # s without asking again after a failed call, so parallel ones do not queue up


def options_from_env(env):
    return {"api_url": env.get("NAOTA_GITHUB_API") or "https://api.github.com",
            "web_url": env.get("NAOTA_GITHUB_WEB") or "https://github.com",
            "client_id": env.get("NAOTA_GITHUB_CLIENT_ID") or "",
            "app_slug": env.get("NAOTA_GITHUB_APP_SLUG") or "naota"}


def is_classic(token):
    """Only classic tokens carry a list of permissions worth reading."""
    return bool(_CLASSIC.fullmatch(token or ""))


class GitHubAccount:
    """load() and save(block) read and write the `github` settings block in clear text."""

    def __init__(self, load, save, backup_token, pick, has_git=lambda: True, log=None, on_connected=None,
                 api_url="https://api.github.com", web_url="https://github.com", client_id="",
                 app_slug="naota", transport=None, clock=time.time):
        self._load, self._save, self._backup = load, save, backup_token
        self._pick, self._has_git, self._log = pick, has_git, log
        self._on_connected, self._clock = on_connected, clock
        self._web, self._client_id = web_url.rstrip("/"), client_id
        self._install_url = f"{self._web}/apps/{app_slug or 'naota'}/installations/new"
        self.api = GitHubApi(self.token, pick, api_url, transport)
        self._lock = threading.RLock()          # guards the stored block and the pending sign-in
        self._renewing = threading.Lock()       # one renewal at a time
        self._counting = threading.Lock()
        self._renew_failed_at = None
        self._installs = None                   # (count, asked at)
        self._pending = None
        self._backup_seen = None

    # what is stored
    def _block(self):
        try:
            block = self._load()
        except Exception:
            block = None
        return dict(block) if isinstance(block, dict) else {}

    def _backup_value(self):
        try:
            return str(self._backup() or "").strip()
        except Exception:
            return ""

    @staticmethod
    def _source(block):
        return block.get("source") if block.get("source") in ("own", "app", "backup") else ""

    def _stored_token(self, block):
        source = self._source(block)
        if source == "backup":
            return self._backup_value()
        token = block.get("token")
        return token if source and isinstance(token, str) else ""

    # TK1
    def token(self):
        try:
            block = self._block()
            token = self._stored_token(block)
            due = number(block.get("expires_at"))
            if not token or self._source(block) != "app" or not due or self._clock() < due - RENEW_BEFORE:
                return token
            with self._renewing:
                return self._renew()
        except Exception:
            return ""

    def _renew(self):
        block = self._block()                   # another thread may have renewed while we waited
        token, due, now = self._stored_token(block), number(block.get("expires_at")), self._clock()
        if self._source(block) != "app" or not token or now < due - RENEW_BEFORE:
            return token
        still_good = token if now < due else ""
        old = block.get("refresh_token") or ""
        if self._renew_failed_at is not None and 0 <= now - self._renew_failed_at < RETRY_RENEW:
            return still_good
        fresh, refused = {}, not old
        if old:
            try:
                fresh = self._web_post("/login/oauth/access_token", client_id=self._client_id,
                                       grant_type="refresh_token", refresh_token=old)
                refused = bool(fresh.get("error"))
            except GitHubError:
                pass
        if not refused and not fresh.get("access_token"):
            self._renew_failed_at = now
            return still_good
        self._renew_failed_at = None
        with self._lock:
            current = self._block()
            if self._source(current) != "app" or (current.get("refresh_token") or "") != old:
                return self._stored_token(current)      # the owner chose something else meanwhile
            if refused:
                current.update(token="", refresh_token="", expires_at=0)
            else:
                current.update(self._grant(fresh, old))
            self._save(current)
            return current["token"]

    def _grant(self, data, old_refresh=""):
        life = number(data.get("expires_in"))
        return {"token": data["access_token"], "refresh_token": data.get("refresh_token") or old_refresh,
                "expires_at": int(self._clock() + life) if life else 0}

    # TK2
    def account(self):
        block = self._block()
        if not self._stored_token(block):
            return "", 0
        return str(block.get("login") or ""), int(number(block.get("user_id")))

    # TK3
    def status(self, refresh=False):
        out = {"connected": False, "login": "", "source": "", "missing": [], "backup_token": False,
               "has_git": False, "install_url": self._install_url, "app_signin": bool(self._client_id),
               "installs": -1}
        try:
            out["has_git"] = bool(self._has_git())
        except Exception:
            pass
        try:
            out["backup_token"] = bool(self._backup_value())
            token = self.token()
            block = self._follow_backup(self._block(), token)
            out.update(connected=bool(token), login=str(block.get("login") or ""), source=self._source(block))
            if token and is_classic(token) and isinstance(block.get("missing"), list):
                out["missing"] = [str(m) for m in block["missing"]]
            if token and out["source"] == "app":
                out["installs"] = self._count_installs(token, refresh)
        except Exception:
            pass
        return out

    def _follow_backup(self, block, token):
        """The backup token can be swapped for another account's: notice it and learn the new name."""
        if self._source(block) != "backup" or not token:
            return block
        mark = hashlib.sha256(token.encode()).hexdigest()
        if self._backup_seen is None or self._backup_seen == mark:
            self._backup_seen = mark
            return block
        self._backup_seen = mark
        try:
            user, missing = self._whoami(token, CONNECT_S)
        except HubError:
            return block
        self._store("backup", user, {}, missing, None)
        return self._block()

    def _count_installs(self, token, refresh):
        with self._counting:
            now, kept = self._clock(), self._installs
            if kept and not refresh and 0 <= now - kept[1] < FRESH_S:
                return kept[0]
            try:
                body = self.api.send("GET", "/user/installations", token, params={"per_page": 1}, timeout=CONNECT_S).json()
                count = int(body["total_count"])
            except Exception:
                count = -1
            self._installs = (count, self._clock())
            return count

    # connecting
    def _whoami(self, token, timeout=None):
        try:
            response = self.api.send("GET", "/user", token, timeout=timeout)
            user = response.json()
            if not user.get("login"):
                raise ValueError
        except GitHubError as exc:
            if exc.status == 401:
                raise HubError(self._pick("Mã truy cập sai hoặc đã hết hạn. Tạo mã mới rồi dán lại.",
                                          "The token is wrong or has expired. Create a new one and paste it."),
                               "bad_token") from exc
            raise HubError(exc.message, "unreachable" if exc.status == 0 or exc.status >= 500 else "refused") from exc
        except (ValueError, AttributeError) as exc:
            raise HubError(self._pick("GitHub trả lời không như mong đợi. Thử lại sau.",
                                      "GitHub gave an unexpected answer. Try again later."), "unreachable") from exc
        scopes = response.headers.get("x-oauth-scopes")
        have = {s.strip() for s in (scopes or "").split(",")}
        missing = [n for n in _NEEDED if n not in have] if is_classic(token) and scopes is not None else []
        return user, missing

    def _store(self, source, user, secret, missing, who):
        with self._lock:
            old = self._block()
            self._save({"source": source, "token": "", "refresh_token": "", "expires_at": 0,
                        "login": str(user["login"]), "user_id": int(number(user.get("id"))), "missing": missing,
                        "connected_at": int(self._clock()), **secret})
            self._pending = None
            self._installs = self._renew_failed_at = None
        before, after = (self._source(old), old.get("login") or ""), (source, str(user["login"]))
        if not before[0]:
            self._record("github_connected", who, f"@{after[1]} ({source})")
        elif before != after:
            self._record("github_changed", who, f"@{before[1]} ({before[0]}) -> @{after[1]} ({source})")

    def _record(self, event, who, detail):
        try:
            if self._log:
                self._log(event, dict(who or {"source": "internal"}), detail)
        except Exception:
            pass                                # a full disk must not stop the owner from disconnecting

    def _announce(self):
        try:
            if self._on_connected:
                self._on_connected()
        except Exception:
            pass

    def connect(self, token="", use_backup=False, who=None):
        value = self._backup_value() if use_backup else "".join(str(token or "").split())
        if not value or not value.isascii():
            raise HubError(self._pick("Chưa có mã truy cập hợp lệ.", "There is no usable token."), "bad_token")
        user, missing = self._whoami(value)
        self._store("backup" if use_backup else "own", user, {} if use_backup else {"token": value}, missing, who)
        if use_backup:
            self._backup_seen = hashlib.sha256(value.encode()).hexdigest()
        self._announce()
        return self.status()

    def disconnect(self, who=None):
        with self._lock:
            old = self._block()
            self._pending = self._installs = None
            if self._source(old):
                self._save({})
        if self._source(old):
            self._record("github_disconnected", who, f"@{old.get('login') or ''} ({old['source']})")
        return self.status()

    # signing in through the app
    def _web_post(self, path, **form):
        response = self.api.send("POST", self._web + path, "", form=form)
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise GitHubError(0, "unexpected answer")
        return body

    def _signin_error(self, code, fallback=""):
        pick = self._pick
        words = {
            "access_denied": pick("Bạn đã từ chối trên GitHub. Đổi ý thì bấm Lấy mã mới.",
                                  "You declined on GitHub. Press Get a new code if you change your mind."),
            "expired_token": pick("Mã đã hết hạn. Bấm Lấy mã mới.",
                                  "The code has expired. Press Get a new code."),
            "device_flow_disabled": pick("Ứng dụng GitHub này chưa bật kiểu đăng nhập bằng mã. Hãy dán token.",
                                         "This GitHub app does not allow sign-in by code. Paste a token instead."),
            "incorrect_client_credentials": pick("Mã ứng dụng GitHub của bản cài này không đúng. Hãy dán token.",
                                                 "This install has a wrong GitHub app id. Paste a token instead."),
            "not_started": pick("Lần đăng nhập này đã đóng. Bấm Lấy mã mới.",
                                "This sign-in is closed. Press Get a new code."),
            "off": pick("Bản cài này chưa bật đăng nhập bằng ứng dụng GitHub. Hãy dán token.",
                        "This install has no GitHub app sign-in. Paste a token instead.")}
        return words.get(code) or pick("GitHub không cho đăng nhập: ", "GitHub refused the sign-in: ") + (fallback or code)

    def signin_start(self):
        if not self._client_id:
            raise HubError(self._signin_error("off"), "app_signin_off")
        try:
            body = self._web_post("/login/device/code", client_id=self._client_id)
        except GitHubError as exc:
            code = "incorrect_client_credentials" if exc.status == 404 else ""
            raise HubError(self._signin_error(code) if code else exc.message, code) from exc
        if body.get("error") or not body.get("device_code") or not body.get("user_code"):
            code = str(body.get("error") or "")
            raise HubError(self._signin_error(code, str(body.get("error_description") or "")), code)
        beat, life = number(body.get("interval")) or 5, number(body.get("expires_in")) or 900
        now = self._clock()
        with self._lock:
            self._pending = {"device": body["device_code"], "interval": beat, "next": now + beat,
                             "until": now + life, "grant": None}
        return {"user_code": body["user_code"], "interval": beat, "expires_in": life,
                "verification_uri": str(body.get("verification_uri") or self._web + "/login/device")}

    def signin_cancel(self):
        with self._lock:
            self._pending = None
        return {}

    def _signin_failed(self, pending, code, text=""):
        with self._lock:
            if self._pending is pending:
                self._pending = None
        return {"ok": False, "status": "error", "error": text or self._signin_error(code)}

    def signin_poll(self, who=None):
        with self._lock:
            pending, now = self._pending, self._clock()
            if not pending:
                return self._signin_failed(None, "not_started")
            if now >= pending["until"] and not pending["grant"]:
                return self._signin_failed(pending, "expired_token")
            if now < pending["next"]:
                return {"status": "pending"}
            pending["next"] = now + pending["interval"]     # claimed: a second page asking now gets "pending"
        try:
            if not pending["grant"]:
                body = self._web_post("/login/oauth/access_token", client_id=self._client_id,
                                      device_code=pending["device"],
                                      grant_type="urn:ietf:params:oauth:grant-type:device_code")
                code = body.get("error")
                if code == "slow_down":
                    pending["interval"] = max(pending["interval"] + 5, number(body.get("interval")))
                    pending["next"] = self._clock() + pending["interval"]
                if code in ("authorization_pending", "slow_down"):
                    return {"status": "pending"}
                if code or not body.get("access_token"):
                    return self._signin_failed(pending, str(code or ""), "" if code in (
                        "access_denied", "expired_token", "device_flow_disabled", "incorrect_client_credentials")
                        else self._signin_error("", str(body.get("error_description") or code or "?")))
                pending["grant"] = body         # the code is spent now: keep the token if the next step fails
            user, _none = self._whoami(pending["grant"]["access_token"])
        except GitHubError as exc:
            if exc.status == 0 or exc.status >= 500 or exc.status == 429:
                return {"status": "pending"}
            return self._signin_failed(pending, "", self._signin_error("", exc.message))
        except HubError as exc:
            return {"status": "pending"} if exc.code == "unreachable" else self._signin_failed(pending, "", str(exc))
        with self._lock:
            if self._pending is not pending:    # closed or restarted while we were asking
                return self._signin_failed(None, "not_started")
            self._store("app", user, self._grant(pending["grant"]), [], who)
        self._announce()
        return {"status": "connected", **self.status()}
