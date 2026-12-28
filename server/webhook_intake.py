"""The door `POST /hooks/{id}`: who may come in, how much, and the promise behind a 202."""
import asyncio
import hashlib
import hmac
import time
from collections import OrderedDict, deque
from ipaddress import ip_address

from webhook_config import DEFAULT_TOKEN_HEADER, KEPT_HEADERS, limits_of
from webhook_signatures import BadSignature, check, event_block, signature_header
from webhook_store import ConfigError, StoreError
from webhook_vault import VaultError

MAX_MISSES, MISS_WINDOW_S = 30, 60  # imposed
MAX_ADDRESSES = 20000
BODY_S = 60  # 2 MB over a slow phone line


class Misses:
    """Wrong attempts per address. Bounded, and an address that is still trying is never the one forgotten."""

    def __init__(self, clock, size=MAX_ADDRESSES):
        self._clock, self._size = clock, size
        self._few, self._many = OrderedDict(), OrderedDict()  # below and at the limit, oldest activity first

    @staticmethod
    def _key(address):
        try:
            ip = ip_address(address)
        except ValueError:
            return address
        return str(ip) if ip.version == 4 else ip.exploded[:19]  # one IPv6 customer holds a whole /64

    def blocked(self, address):
        times = self._many.get(self._key(address))
        return bool(times) and times[0] > self._clock() - MISS_WINDOW_S

    def add(self, address):
        key, now = self._key(address), self._clock()
        times = self._many.pop(key, None) or self._few.pop(key, None) or deque(maxlen=MAX_MISSES)
        times.append(now)
        full = len(times) == MAX_MISSES and times[0] > now - MISS_WINDOW_S
        (self._many if full else self._few)[key] = times
        for table in (self._few, self._many):
            while table and next(iter(table.values()))[-1] <= now - MISS_WINDOW_S:
                table.popitem(last=False)
        while len(self._few) + len(self._many) > self._size:
            (self._few or self._many).popitem(last=False)


def caller_address(peer, forwarded):
    """The real caller. X-Forwarded-For counts only when it comes from a proxy inside the house."""
    try:
        ip = ip_address(peer or "")
        inside = ip.is_loopback or ip.is_private
    except ValueError:
        inside = False
    last = (forwarded or "").split(",")[-1].strip()
    if inside and last:
        try:
            return str(ip_address(last))
        except ValueError:
            pass
    return peer or "unknown"


class Answer:
    def __init__(self, status, body, retry_after=0):
        self.status, self.body, self.headers = status, body, {}
        if retry_after:
            self.body["retry_after"] = retry_after
            self.headers["Retry-After"] = str(retry_after)


def _unauthorized():
    return Answer(401, {"ok": False, "error": "unauthorized"})


def _temporary(code):
    error = "signature check unavailable, retry later" if code == "secret_unavailable" else "temporarily unavailable, retry later"
    return Answer(503, {"ok": False, "error": error, "code": code}, 30)


def previous_secret(verify, now):
    """The reference of the key before the last change while it is still accepted, else None."""
    old = verify.get("previous_secret")
    try:
        return old if isinstance(old, dict) and float(verify.get("previous_until") or 0) > now else None
    except (TypeError, ValueError):
        return None


class Door:
    def __init__(self, hub):
        self.hub = hub
        self.misses = Misses(time.monotonic)

    async def receive(self, hook_id, *, headers, token, peer, chunks):
        """`headers` has lower-case names; `chunks` is an async iterator over the body."""
        started = time.perf_counter()
        try:
            answer = await self._receive(hook_id, headers, token, caller_address(peer, headers.get("x-forwarded-for")), chunks)
        except StoreError as error:
            answer = _temporary(error.code)
        except ConfigError:
            answer = _temporary("store_unavailable")
        except VaultError:
            answer = _temporary("secret_unavailable")
        except (asyncio.CancelledError, ConnectionError):
            raise
        except Exception as error:  # a sender may give up for good on a 500
            self.hub.log("webhook door failed: %s", type(error).__name__)
            answer = _temporary("store_unavailable")
        if answer.status == 202:
            self.hub.ack_ms.append((self.hub.deps.clock(), hook_id, (time.perf_counter() - started) * 1000))
        return answer

    @staticmethod
    def _has_token(hook, config, headers, query_token):
        offered = [headers.get(DEFAULT_TOKEN_HEADER.lower(), "")]
        bearer = headers.get("authorization", "")
        if bearer[:7].lower() == "bearer ":
            offered.append(bearer[7:].strip())
        if config.get("token_header"):
            offered.append(headers.get(str(config["token_header"]).lower(), ""))
        if hook and hook["legacy"]:
            offered.append(query_token or "")
        want, good = (hook["token_hash"] if hook else "0" * 64).encode(), False
        for token in offered:  # every candidate is compared, so timing tells nothing
            digest = hashlib.sha256(token.encode("utf-8", "surrogateescape")).hexdigest().encode()
            good |= hmac.compare_digest(digest, want) and bool(token)
        return good and hook is not None

    async def _receive(self, hook_id, headers, query_token, address, chunks):
        hub = self.hub
        store = await hub.ready()
        hook = await hub.db(store.hook, hook_id, lane="door")
        if hook and hook["cfg"] is None:
            raise ConfigError("saved settings are not readable")
        config = hook["cfg"] if hook else {}
        verify = config.get("verify") if isinstance(config.get("verify"), dict) else {}
        signed = verify.get("provider", "none") != "none" and bool(hook["enabled"])
        if not signed:
            good = self._has_token(hook, config, headers, query_token)
            if not good:
                return self._refuse(address, _unauthorized())
            if not hook["enabled"]:
                return _unauthorized()
        elif self.misses.blocked(address):  # not counted: nothing shows this call is wrong, and a provider keeps calling
            return Answer(429, {"ok": False, "error": "too many failed attempts, retry later"}, MISS_WINDOW_S)
        elif not headers.get(signature_header(verify)):
            return self._refuse(address, Answer(401, {"ok": False, "error": "bad signature"}))
        limit = limits_of(config)["body_kb"] * 1024
        try:
            body = None if _says_more(headers, limit) else await asyncio.wait_for(_read(chunks, limit), BODY_S)
        except asyncio.TimeoutError:
            return Answer(408, {"ok": False, "error": "the body took too long to arrive"})
        if body is None:
            return Answer(413, {"ok": False, "error": f"body larger than {limit} bytes"})
        facts = await hub.db(self._facts, hook_id, verify, headers, body, hub.deps.clock(), lane="door") if signed else {}
        if facts is None:
            return self._refuse(address, Answer(401, {"ok": False, "error": "bad signature"}))
        provider_id = facts.get("provider_id", "")
        key = headers.get("idempotency-key") or (headers.get("x-request-id") if hook["legacy"] else "") or ""
        idem = f"p:{verify['provider']}:{provider_id}" if provider_id else f"h:{key}" if key else ""
        done = await hub.db(lambda: store.admit(
            hook_id, body=body, content_type=headers.get("content-type", ""), idem=idem, headers=kept_headers(headers),
            token_hash=None if signed else hook["token_hash"], **facts), lane="door")
        answer = answer_for(done)
        if answer.status == 202:
            hub.wake()
        return answer

    def _refuse(self, address, answer):
        blocked = self.misses.blocked(address)
        self.misses.add(address)
        if blocked:
            return Answer(429, {"ok": False, "error": "too many failed attempts, retry later"}, MISS_WINDOW_S)
        return answer

    def _facts(self, hook_id, verify, headers, body, now):
        """What a good signature proves, or None. Opens the vault, so it runs beside the loop."""
        keys = [("current", self.hub.vault.own(verify.get("secret"), hook_id))]
        old = previous_secret(verify, now)
        if old:
            try:
                keys.append(("previous", self.hub.vault.own(old, hook_id)))
            except VaultError:
                pass  # the current key still decides
        try:
            version, form = check(verify, keys, headers, body, now)
        except BadSignature:
            return None
        block = event_block(verify["provider"], headers, body, headers.get("content-type", ""), form) or {}
        trace = {"event": {k: v for k, v in block.items() if k != "contact"}}  # who bought is not for the log
        return {"verified_at": now, "key_version": version, "provider_id": block.get("id", ""), "trace": trace}


def _says_more(headers, limit):
    """Does the sender itself announce too large a body? Then nothing of it is read."""
    said = headers.get("content-length", "").strip().lstrip("0")
    return said.isascii() and said.isdigit() and (len(said) > 15 or int(said) > limit)  # more digits than any real file has


async def _read(chunks, limit):
    """The body, or None as soon as it is larger than allowed. A small Content-Length is not trusted: every byte is counted."""
    parts, size = [], 0
    async for chunk in chunks:
        size += len(chunk)
        if size > limit:
            return None
        parts.append(chunk)
    return b"".join(parts)


def kept_headers(headers):
    return {name: headers[name][:300] for name in KEPT_HEADERS if headers.get(name)}


def answer_for(done):
    if done.get("gone"):
        return _unauthorized()
    if done.get("limited"):
        return Answer(429, {"ok": False, "error": done["error"], "code": done["limited"]}, done["retry_after"])
    event_id = done["event_id"]
    if done.get("duplicate"):
        return Answer(200, {"ok": True, "duplicate": True, "event_id": event_id, "run_id": event_id})
    return Answer(202, {"ok": True, "accepted": True, "event_id": event_id, "state": "received", "run_id": event_id})

