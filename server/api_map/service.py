"""The API map of a custom connection: status, lookup, refresh."""
import asyncio
import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx

from .fetch import Fetcher, Limits, origin_text, probe_urls
from .spec import NOTE_REASON, NotASpec, SpecReader, TooLong, detect_kind
from .store import MAX_OPS, MapStore, op_key, same_op, valid_id
from .text import as_dict, as_list, plain, without_login

_YAML_HINT = re.compile(r"(?m)^[^\S\n]*[\"']?(openapi|swagger)[\"']?\s*:")
SENTENCE_MAX = 150   # imposed (L2-43): characters of an error sentence
ENDING_MAX = 3       # letters of 'com', 'net', 'gov' in 'com.vn'; see quyet-dinh.md
EMPTY_STATUS = {
    "exists": False, "operations": 0, "by_source": {}, "verified": 0, "kind": "", "title": "",
    "source_url": "", "truncated": False, "auth_style": "", "auth_applied": False, "auth_note": "",
    "auth_reason": "", "auth_owner": False, "host": "", "updated_at": 0}


@dataclass
class Deps:
    """Everything the unit receives from outside (mo-ta.md section 3 and 10.2)."""
    data_dir: Any
    pick: Callable[[str, str], str]
    get_fields: Callable[[str], dict]            # decrypted owner fields of a connection
    connection_exists: Callable[[str], bool]
    is_custom_api: Callable[[str], bool]
    is_public_url: Callable[[str], Any]          # async: https to a public machine
    load_yaml: Callable[[str], Any]
    resolve_base: Callable[[dict], tuple]        # S-1: (base url ending in "/", origin, error)
    origin_of: Callable[[str], Any]              # S-2: (scheme, host, port) or None
    auth_parts: Callable[[dict], tuple]          # S-3: (headers, query, secrets, error)
    extra_headers: Callable[[dict], dict]        # S-4
    secrets: Callable[[dict], list]              # S-5
    mask: Callable[[str, list], str]             # S-6
    valid_header: Callable[[str], bool]          # S-7
    transport: Any = None                        # S-8: callable returning an httpx transport


class MapError(Exception):
    """A failure with a sentence the owner can read."""


def short_host(host: str, room: int) -> str:
    """A host name in at most `room` characters: its first label and its domain are what the owner knows it by."""
    if len(host) <= room:
        return host
    labels, room = host.split("."), room - len("…")
    # 'kho.com.vn', not 'com.vn': a short word before the last one belongs to the ending
    domain = ".".join(labels[-3 if len(labels) > 2 and len(labels[-2]) <= ENDING_MAX else -2:])
    head = min(len(labels[0]), room // 2)
    tail = min(len(domain), room - head)
    return host[:room - tail] + "…" + host[-tail:]


def mask_tree(value, hide: Callable[[str], str], seen: set = None):
    """Hide secrets in every string and key, in place: a spec may carry a real key in an example.
    Parts that several operations share are visited once."""
    seen = set() if seen is None else seen
    if isinstance(value, str):
        return hide(value)
    if isinstance(value, (dict, list)) and id(value) not in seen:
        seen.add(id(value))
        if isinstance(value, list):
            value[:] = [mask_tree(item, hide, seen) for item in value]
        else:
            rows = [(hide(k) if isinstance(k, str) else k, mask_tree(v, hide, seen)) for k, v in value.items()]
            value.clear()
            value.update(rows)
    return value


class ApiMap:
    def __init__(self, deps: Deps, limits: Limits = None):
        self.deps = deps
        self.limits = limits or Limits()
        self.store = MapStore(deps.data_dir, lambda url: self.deps.origin_of(url))
        self.refreshing = set()      # connection ids with a reread running or queued
        self._turns = {}

    def _say(self, vi: str, en: str) -> str:
        return self.deps.pick(vi, en)

    def _fields(self, conn_id: str) -> dict:
        try:
            return as_dict(self.deps.get_fields(conn_id))
        except Exception:            # a broken vault counts as no fields
            return {}

    def _alive(self, conn_id: str) -> bool:
        try:
            return bool(self.deps.connection_exists(conn_id))
        except Exception:            # a vault that cannot answer must not cost the owner a map
            return True

    def _secrets(self, fields: dict) -> list:
        try:
            return [s for s in self.deps.secrets(fields) if s]
        except Exception:
            return []

    # ---- lookups used on every API call --------------------------------

    def auth_style(self, conn_id) -> str:
        """M-1: the guessed key style, only while it is switched on."""
        loaded = self.store.load(conn_id)
        auth = as_dict(loaded.data.get("auth")) if loaded else {}
        style = auth.get("style")
        return style if auth.get("apply") is True and isinstance(style, str) else ""

    def count(self, conn_id):
        """M-2: number of operations, None when there is no map."""
        loaded = self.store.load(conn_id)
        return len(loaded.ops) if loaded else None

    def search(self, conn_id, query, limit: int) -> list:
        """M-3: best matches first."""
        loaded = self.store.load(conn_id)
        if not loaded or not isinstance(limit, int) or limit <= 0:
            return []
        rows = []
        for pos in loaded.index.search(str(query or ""), limit):
            op = loaded.ops[pos]
            required = [str(as_dict(p).get("name")) for p in as_list(op.get("params"))
                        if as_dict(p).get("required")]
            if as_dict(op.get("body")).get("required"):
                required.append("body")
            rows.append({"op": " ".join(op_key(op)), "summary": plain(op.get("summary")),
                         "required": required, "source": plain(op.get("source")),
                         "verified": bool(op.get("verified"))})
        return rows

    def _locate(self, conn_id, method, path):
        loaded = self.store.load(conn_id)
        pos = loaded.index.lookup(method, path) if loaded else None
        return loaded, pos

    def find(self, conn_id, call):
        """M-4: a full copy of one operation; a bare path means GET."""
        head, _, rest = str(call or "").strip().partition(" ")
        method, path = (head, rest.strip()) if rest.strip() and head.isalpha() else ("GET", head + rest)
        loaded, pos = self._locate(conn_id, method, path)
        return json.loads(json.dumps(loaded.ops[pos])) if pos is not None else None   # shares nothing with the map

    def mark_verified(self, conn_id, method, path) -> bool:
        """M-5: True only when this very call set the mark."""
        with self.store.lock:
            loaded, pos = self._locate(conn_id, method, path)
            if pos is None or loaded.ops[pos].get("verified"):
                return False
            loaded.ops[pos]["verified"] = True
            try:
                self.store.write(conn_id, loaded.data, loaded.index)
            except OSError:
                loaded.ops[pos]["verified"] = False
                return False
            return True

    def drop_guess(self, conn_id) -> bool:
        """Stop applying the guessed key style; it stays visible as a hint."""
        with self.store.lock:
            loaded = self.store.load(conn_id)
            auth = as_dict(loaded.data.get("auth")) if loaded else {}
            if auth.get("apply") is not True:
                return False
            auth["apply"] = False
            self.store.write(conn_id, loaded.data, loaded.index)
            return True

    def delete(self, conn_id) -> bool:
        return self.store.delete(conn_id)

    # ---- status ----------------------------------------------------------

    def _host(self, fields: dict) -> str:
        raw = plain(fields.get("base_url"))
        try:
            origin = self.deps.origin_of(raw)
            if origin:
                return origin_text(origin).split("://", 1)[1].lower()
            raw = raw.rsplit("@", 1)[-1]                 # never show a name or password typed into the address
            return (urlsplit(raw if "//" in raw else "//" + raw).netloc or "").lower()
        except Exception:
            return ""

    def status(self, conn_id) -> dict:
        fields = self._fields(conn_id)
        status = dict(EMPTY_STATUS)
        status.update(self.store.summary(conn_id) or {})
        status["source_url"] = self.deps.mask(without_login(status["source_url"]), self._secrets(fields))
        status["auth_reason"] = NOTE_REASON.get(status["auth_note"], "")
        status["auth_owner"] = bool(plain(fields.get("auth_style")))
        status["host"] = self._host(fields)
        return status

    def _refuse(self, conn_id):
        if not valid_id(conn_id):
            return self._say("Mã kết nối không hợp lệ.", "The connection id is not valid.")
        try:
            custom = self.deps.is_custom_api(conn_id)
        except Exception:
            custom = False
        if not custom:
            return self._say("Kết nối này không phải loại API tuỳ chỉnh nên không có sơ đồ API.",
                             "This connection is not a custom API, so it has no API map.")
        return ""

    def route_status(self, conn_id) -> dict:
        """GET /connect/api-map?id="""
        problem = self._refuse(conn_id)
        return {"ok": False, "error": problem} if problem else {"ok": True, **self.status(conn_id)}

    async def route_refresh(self, conn_id) -> dict:
        """POST /connect/api-map/refresh {id}"""
        problem = self._refuse(conn_id)
        if problem:
            return {"ok": False, "error": problem}
        if conn_id in self.refreshing:
            return {"ok": False, "busy": True, "error": self._say(
                "Đang đọc sơ đồ API của kết nối này, chờ một chút rồi bấm lại.",
                "The API map of this connection is being read. Wait a moment and try again.")}
        return await self.reread(conn_id, False)

    def after_save(self, conn_id, old_fields, new_fields) -> str:
        """Call after a connection is added (old_fields None) or edited.
        'skip': nothing to do; 'reread': run reread(id, False); 'fresh': run reread(id, True)."""
        if self._refuse(conn_id):
            return "skip"
        if old_fields is None:
            return "fresh"
        old, new = as_dict(old_fields), as_dict(new_fields)
        before, after = ([plain(f.get(k)) for k in ("base_url", "docs_url")] for f in (old, new))
        if before == after:
            return "skip"
        if self.deps.origin_of(before[0]) == self.deps.origin_of(after[0]):
            return "reread"
        self.store.delete(conn_id)   # another server is another API: its map and guess go now
        return "fresh"

    # ---- reread ----------------------------------------------------------

    async def reread(self, conn_id, fresh: bool = False) -> dict:
        """Find, download, read and save the map. Never raises."""
        if not valid_id(conn_id):
            return {"ok": False, "error": self._refuse(conn_id)}
        turn = self._turns.setdefault(conn_id, [asyncio.Lock(), 0])
        turn[1] += 1
        self.refreshing.add(conn_id)
        try:
            async with turn[0]:      # rereads of one connection run one after another
                return await self._reread(conn_id, fresh)
        finally:
            turn[1] -= 1
            if not turn[1]:
                self._turns.pop(conn_id, None)
                self.refreshing.discard(conn_id)

    async def _reread(self, conn_id: str, fresh: bool) -> dict:
        deadline = time.monotonic() + self.limits.total_s
        try:
            fields, base_url, origin, known = await asyncio.to_thread(self._prepare, conn_id, fresh)
            found = await self._discover(fields, base_url, origin, known, deadline)
            status = await asyncio.wait_for(
                asyncio.to_thread(self._finish, conn_id, found, fields, fresh, deadline), deadline - time.monotonic())
            return {"ok": True, **status}
        except MapError as error:
            return {"ok": False, "error": str(error)}
        except asyncio.TimeoutError:
            return {"ok": False, "error": self._say(
                "Đọc file mô tả quá lâu nên đã dừng. Thử bấm Làm mới bản đồ API lại.",
                "Reading the description file took too long and was stopped. Try Refresh API map again.")}
        except Exception as error:   # L2-21: nothing may escape
            return {"ok": False, "error": self._unreadable(type(error).__name__)}

    def _prepare(self, conn_id: str, fresh: bool) -> tuple:
        """Everything that touches the disk or the vault before the network, in a worker thread."""
        problem = self._refuse(conn_id)
        if problem:
            raise MapError(problem)
        if fresh:
            self.store.delete(conn_id)
        if not self._alive(conn_id):
            raise MapError(self._gone())
        fields = self._fields(conn_id)
        base_url, origin, problem = self.deps.resolve_base(fields)
        if problem or not origin:
            raise MapError(problem or self._say("Địa chỉ gốc (base URL) của API không hợp lệ.",
                                                "The base URL of the API is not valid."))
        loaded = self.store.load(conn_id, keep=False)
        sources = as_list(loaded.data.get("sources")) if loaded else []
        known = [plain(as_dict(s).get("url")) for s in sources if as_dict(s).get("source") == "openapi"]
        return fields, base_url, origin, [u for u in known if "***" not in u and self.deps.origin_of(u) == origin][-1:]

    def _finish(self, conn_id: str, found: dict, fields: dict, fresh: bool, deadline: float) -> dict:
        self._commit(conn_id, found, fields, fresh, deadline)
        return self.status(conn_id)

    def _gone(self) -> str:
        return self._say("Kết nối đã bị xoá nên không lưu sơ đồ API.",
                         "The connection was deleted, so no API map was saved.")

    def _unreadable(self, reason: str) -> str:
        return self._say(f"Không đọc được file mô tả: {reason}", f"Could not read the description file: {reason}")

    def _read_text(self, text: str, reader_args: dict):
        """Runs in a worker thread. A parsed result, or 'page' / 'other' / 'long' / 'broken:<why>'."""
        head = text.lstrip()[:1]
        if head == "<":
            return "page"
        doc = None
        if head in ("{", "["):
            try:
                doc = json.loads(text)
            except (ValueError, RecursionError):
                doc = None
        if doc is None:
            if not _YAML_HINT.search(text):
                return "other"
            try:
                doc = self.deps.load_yaml(text)   # slow on megabytes, so only on a YAML spec
            except Exception as error:
                return f"broken:{type(error).__name__}"
        if not detect_kind(doc):
            return "other"
        try:
            return SpecReader(doc, **reader_args).read()
        except NotASpec:
            return "other"
        except TooLong:
            return "long"
        except TimeoutError:         # the reader saw that the time is up before the timer rang
            return "timeout"
        except Exception as error:   # a stranger wrote the file
            return f"broken:{type(error).__name__}"

    async def _discover(self, fields: dict, base_url: str, origin, known: list, deadline: float) -> dict:
        try:
            headers, query, secrets, auth_problem = self.deps.auth_parts(fields)
        except Exception:
            headers, query, secrets, auth_problem = {}, {}, [], "error"
        if auth_problem:                         # L2-15: still look, just without the key
            headers, query, secrets = {}, {}, []
        try:
            extra = dict(self.deps.extra_headers(fields) or {})
        except Exception:
            extra = {}
        own = self._secrets(fields)
        docs_url = plain(fields.get("docs_url"))
        fetcher = Fetcher(self.deps, self.limits, origin, self.deps.origin_of(docs_url) if docs_url else None,
                          headers or {}, query or {}, extra, list(secrets or []) + own, deadline)
        skip = [("header", n) for n in list(headers or {}) + list(extra)] + [("query", n) for n in (query or {})]
        reader_args = {
            "base_path": urlsplit(base_url).path, "origin_text": origin_text(origin), "host": origin[1], "skip": skip,
            "valid_header": self.deps.valid_header, "hide": (lambda text: self.deps.mask(text, own)) if own else None,
            "longest_key": max(map(len, own), default=0), "expired": lambda: time.monotonic() > deadline}
        first = [docs_url] if docs_url else []       # then where the present map came from, then the usual places
        urls = list(dict.fromkeys(first + known + probe_urls(base_url, origin)))[:self.limits.max_requests]
        docs_problem = ""
        make = self.deps.transport
        async with httpx.AsyncClient(transport=make() if make else None, timeout=None,
                                     follow_redirects=False) as client:
            for index, url in enumerate(urls):
                if fetcher.requests >= self.limits.max_requests:
                    break                            # redirects used up the rest
                text, problem = await fetcher.get(client, url, len(urls) - index)
                if text is not None:
                    left = max(deadline - time.monotonic(), 0)
                    result = await asyncio.wait_for(asyncio.to_thread(self._read_text, text, reader_args), left)
                    text = None                      # megabytes: not to be held while the next place answers
                    if isinstance(result, dict):
                        result["url"] = url
                        return result
                    problem = result
                if url == docs_url and index == 0 or problem == "long" and not docs_problem:
                    docs_problem = problem       # a description was there, wherever it was found
                if problem == "timeout":
                    raise asyncio.TimeoutError()
        raise MapError(self._not_found(docs_problem, origin))

    def _not_found(self, docs_problem: str, origin) -> str:
        """Every sentence fits 150 characters (L2-43). Saving the docs link rereads the map, so none asks for a refresh too."""
        paste = self._say(
            " Dán link file ở Kết nối lại (đăng nhập / đổi key), ô Link tài liệu hoặc file OpenAPI/Postman.",
            " Press Sign in again or change key, paste its link into Link to the docs or an OpenAPI/Postman file.")
        if docs_problem in ("page", "other"):
            return self._say("Link tài liệu là trang web, không phải file mô tả API.",
                             "The docs link is a web page, not an API file.") + paste
        if docs_problem == "large":
            return self._say("File mô tả ở link tài liệu lớn hơn 10 MB nên không đọc.",
                             "The description file at the docs link is larger than 10 MB, so it was not read.")
        if docs_problem == "long":
            return self._unreadable(self._say("mọi địa chỉ hay tên trong file đều quá dài.",
                                              "every address or name in it is too long."))
        if docs_problem.startswith("broken:"):
            return self._unreadable(docs_problem.split(":", 1)[1])
        if docs_problem:
            return self._say("Không tải được link tài liệu. Kiểm tra lại link rồi bấm Làm mới bản đồ API.",
                             "Could not download the docs link. Check the link, then press Refresh API map.")
        text = self._say("Không thấy file mô tả API ở {}.", "No API description at {}.") + paste
        port = origin_text(origin).split("://", 1)[1][len(origin[1]):]
        return text.format(short_host(origin[1], SENTENCE_MAX - len(text) + len("{}") - len(port)) + port)

    def _commit(self, conn_id: str, found: dict, fields: dict, fresh: bool, deadline: float) -> None:
        """Runs in a worker thread: mask, merge with what is stored, write."""
        secrets = self._secrets(fields)
        hide = lru_cache(maxsize=None)(lambda text: self.deps.mask(text, secrets) if secrets else text)   # names repeat a lot
        fresh_ops = mask_tree(found["operations"], hide) if secrets else found["operations"]
        key = lambda op: same_op(op, self.deps.origin_of)

        def in_time():
            if time.monotonic() > deadline:              # too late: keep what is stored
                raise asyncio.TimeoutError()
        now = int(time.time())       # one moment for the whole save, even when a second ends in the middle of it
        entry = {"kind": found["kind"], "source": "openapi", "url": hide(without_login(found["url"])), "fetched_at": now}
        with self.store.lock:        # same lock as delete: a map written just before a delete still goes
            if not self._alive(conn_id):
                raise MapError(self._gone())
            loaded = self.store.load(conn_id)
            old = loaded.data if loaded else {}
            old_ops = loaded.ops if loaded else []
            verified = {key(op) for op in old_ops if op.get("verified")}
            preset = [op for op in old_ops if op.get("source") == "preset"]
            taken = {key(op) for op in preset}
            fresh_ops = [op for op in fresh_ops if key(op) not in taken]
            taken |= {key(op) for op in fresh_ops}
            others = [op for op in old_ops if op.get("source") not in ("preset", "openapi")
                      and key(op) not in taken]
            for op in fresh_ops:
                op["verified"] = key(op) in verified
            ops = preset + fresh_ops + others            # priority order, so a cut drops the weakest
            style, old_auth = found["auth_style"], as_dict(old.get("auth"))
            owner_blank = not plain(fields.get("auth_style"))
            keep_on = old_auth.get("apply") is True and old_auth.get("style") == style
            data = {
                "version": 1, "title": hide(found["title"]), "kind": found["kind"],
                "sources": [s for s in as_list(old.get("sources"))
                            if as_dict(s).get("source") not in (None, "openapi")] + [entry],
                "truncated": found["spec_truncated"] or len(ops) > MAX_OPS,
                "auth": {"style": style, "note": found["auth_note"],
                         "apply": bool(style) and owner_blank and (fresh or keep_on)},
                "operations": ops[:MAX_OPS], "updated_at": now}
            if found["spec_truncated"]:
                data["spec_truncated"] = True
            self.store.write(conn_id, data, last_check=in_time)
